"""
assistente.py
=============
Módulo de lógica central do Assistente de Manutenção Industrial.

Responsabilidades:
    - Orquestrar o fluxo completo de consulta: entrada → busca → formatação → saída
    - Formatar e rankear resultados para exibição ao técnico
    - Registrar novas soluções no banco (aprendizado contínuo)
    - Expor interface de texto simples (CLI) para testes sem interface gráfica

Posição na arquitetura:
    preprocessamento → embeddings → banco_vetorial → [assistente.py] → app.py (Streamlit)

Uso (linha de comando — modo interativo):
    python assistente.py --interativo

Uso (consulta única):
    python assistente.py --consulta "motor não parte após energização"

Uso (como módulo pelo app.py):
    from assistente import Assistente
    ass = Assistente()
    resposta = ass.consultar("motor vibrando muito no eixo")
    print(resposta.formatar_terminal())
"""

import json
import logging
import argparse
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime

# ─────────────────────────────────────────────────────────────────────────────
log = logging.getLogger(__name__)

DIR_EMBEDDINGS_DEFAULT = Path("dados/embeddings")


# ─────────────────────────────────────────────────────────────────────────────
# Estrutura de resposta do assistente
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class RespostaAssistente:
    """
    Encapsula a resposta completa gerada pelo assistente para uma consulta.

    Attributes:
        consulta:          Texto original informado pelo técnico.
        consulta_limpa:    Texto após normalização.
        resultados:        Lista de ResultadoBusca ordenada por confiança.
        filtros_aplicados: Dicionário com filtros usados na busca.
        total_encontrados: Número de casos retornados.
        timestamp:         Momento da consulta (ISO format).
        aviso:             Mensagem de alerta quando confiança é baixa.
    """
    consulta:          str
    consulta_limpa:    str
    resultados:        list
    filtros_aplicados: dict = field(default_factory=dict)
    total_encontrados: int = 0
    timestamp:         str = field(default_factory=lambda: datetime.now().isoformat())
    aviso:             str = ""

    # Limiares de confiança — base para o texto de aviso ao técnico
    LIMIAR_ALTO:  float = 60.0  # ≥ 60%: correspondência forte
    LIMIAR_MEDIO: float = 30.0  # 30–59%: sugestão razoável
    # < 30%: confiança baixa, técnico deve avaliar com cuidado

    def __post_init__(self):
        self.total_encontrados = len(self.resultados)
        if self.resultados:
            melhor = self.resultados[0].confianca_pct
            if melhor >= self.LIMIAR_ALTO:
                self.aviso = ""
            elif melhor >= self.LIMIAR_MEDIO:
                self.aviso = (
                    "⚠️  Correspondência moderada. Os casos abaixo são os mais "
                    "próximos encontrados, mas o problema pode ter variações. "
                    "Avalie com critério antes de aplicar a solução."
                )
            else:
                self.aviso = (
                    "⚠️  Confiança baixa — nenhum caso histórico similar foi encontrado. "
                    "Este pode ser um problema novo. Documente a solução após a resolução "
                    "para enriquecer a base de conhecimento."
                )
        else:
            self.aviso = (
                "❌  Nenhum caso encontrado. Verifique os filtros aplicados "
                "ou tente uma descrição diferente."
            )

    def melhor_resultado(self):
        """Retorna o caso com maior confiança ou None se não houver resultados."""
        return self.resultados[0] if self.resultados else None

    def formatar_terminal(self) -> str:
        """
        Formata a resposta para exibição em terminal (CLI).

        Returns:
            String multilinha com todos os resultados formatados.
        """
        linhas = []
        sep = "═" * 72

        linhas.append(f"\n{sep}")
        linhas.append("  ASSISTENTE DE MANUTENÇÃO INDUSTRIAL")
        linhas.append(sep)
        linhas.append(f"  Consulta  : {self.consulta}")
        linhas.append(f"  Timestamp : {self.timestamp}")
        if self.filtros_aplicados:
            filtros_str = " | ".join(
                f"{k}: {v}" for k, v in self.filtros_aplicados.items() if v
            )
            linhas.append(f"  Filtros   : {filtros_str}")
        linhas.append(f"  Resultados: {self.total_encontrados} caso(s) encontrado(s)")
        linhas.append(sep)

        if self.aviso:
            linhas.append(f"\n{self.aviso}\n")

        if not self.resultados:
            linhas.append("  Nenhum resultado para exibir.")
            return "\n".join(linhas)

        for r in self.resultados:
            # Barra de confiança visual
            barra = _barra_confianca(r.confianca_pct)
            linhas.append(f"\n  #{r.rank}  {barra}  {r.confianca_pct}% de confiança")
            linhas.append(f"  {'─'*68}")
            linhas.append(f"  OS          : {r.id}  |  Data: {r.data}")
            linhas.append(f"  Equipamento : {r.equipamento}  [{r.tipo_falha}]")
            linhas.append(f"  Severidade  : {r.severidade}  |  "
                          f"Tempo de parada: {r.tempo_parado}h")
            linhas.append(f"  Técnico     : {r.tecnico}")
            linhas.append("")
            linhas.append(f"  SINTOMA REGISTRADO:")
            linhas.append(f"    {r.sintoma}")
            linhas.append("")
            for linha in r.texto_resposta.split("\n"):
                linhas.append(f"  {linha}")

        linhas.append(f"\n{sep}")
        linhas.append(
            "  Ação: Se este caso se aplica, aplique a solução e registre o resultado."
        )
        linhas.append(sep)
        return "\n".join(linhas)

    def para_dict(self) -> dict:
        """Serializa a resposta completa para dicionário (uso pelo app.py)."""
        return {
            "consulta":          self.consulta,
            "consulta_limpa":    self.consulta_limpa,
            "timestamp":         self.timestamp,
            "total_encontrados": self.total_encontrados,
            "aviso":             self.aviso,
            "filtros":           self.filtros_aplicados,
            "resultados":        [r.para_dict() for r in self.resultados],
        }


def _barra_confianca(pct: float, largura: int = 20) -> str:
    """Gera barra de progresso ASCII proporcional à confiança."""
    preenchidos = int((pct / 100) * largura)
    barra = "█" * preenchidos + "░" * (largura - preenchidos)
    return f"[{barra}]"


# ─────────────────────────────────────────────────────────────────────────────
# Classe principal do Assistente
# ─────────────────────────────────────────────────────────────────────────────

class Assistente:
    """
    Orquestra todo o fluxo do assistente de manutenção.

    Inicializa o banco vetorial uma única vez e expõe métodos simples
    para consulta e registro de novos casos.

    Args:
        dir_embeddings: Diretório com o índice vetorial gerado por embeddings.py.
        top_k_default:  Número padrão de sugestões retornadas por consulta.

    Example:
        >>> ass = Assistente()
        >>> resposta = ass.consultar("motor elétrico não parte")
        >>> print(resposta.formatar_terminal())
    """

    def __init__(
        self,
        dir_embeddings: str | Path = DIR_EMBEDDINGS_DEFAULT,
        top_k_default: int = 5,
    ) -> None:
        self._top_k = top_k_default
        self._banco = None
        self._dir_embeddings = Path(dir_embeddings)
        self._inicializado = False

    def inicializar(self) -> None:
        """
        Carrega o banco vetorial em memória.

        Deve ser chamado uma vez antes do primeiro uso.
        No Streamlit, use st.cache_resource para chamar apenas uma vez.
        """
        from banco_vetorial import BancoVetorial
        log.info("Inicializando Assistente de Manutenção...")
        self._banco = BancoVetorial(dir_embeddings=self._dir_embeddings)
        self._banco.carregar()
        self._inicializado = True
        log.info(
            f"Assistente pronto — {self._banco.total_registros} casos no banco."
        )

    def _checar_inicializado(self) -> None:
        if not self._inicializado:
            raise RuntimeError("Chame inicializar() antes de usar o assistente.")

    # ── Consulta principal ────────────────────────────────────────────────

    def consultar(
        self,
        texto: str,
        top_k: int | None = None,
        filtro_tipo_falha: str | None = None,
        filtro_equipamento: str | None = None,
        filtro_severidade: str | None = None,
    ) -> RespostaAssistente:
        """
        Processa uma consulta e retorna os casos mais similares.

        Args:
            texto:              Descrição do problema pelo técnico.
            top_k:              Sobrescreve o padrão de resultados.
            filtro_tipo_falha:  Ex: "Mecânica", "Elétrica".
            filtro_equipamento: Parte do nome do equipamento.
            filtro_severidade:  "Alta", "Média" ou "Baixa".

        Returns:
            RespostaAssistente com resultados formatados e metadados.

        Example:
            >>> r = ass.consultar("correia dentada rompida",
            ...                   filtro_tipo_falha="Mecânica")
            >>> print(r.melhor_resultado().solucao)
        """
        self._checar_inicializado()

        if not texto or not texto.strip():
            raise ValueError("O texto da consulta não pode ser vazio.")

        k = top_k or self._top_k

        from preprocessamento import limpar_texto
        consulta_limpa = limpar_texto(texto, remover_stopwords=True)

        filtros = {
            "tipo_falha":  filtro_tipo_falha,
            "equipamento": filtro_equipamento,
            "severidade":  filtro_severidade,
        }

        resultados = self._banco.buscar(
            consulta=texto,
            top_k=k,
            filtro_tipo_falha=filtro_tipo_falha,
            filtro_equipamento=filtro_equipamento,
            filtro_severidade=filtro_severidade,
        )

        return RespostaAssistente(
            consulta=texto,
            consulta_limpa=consulta_limpa,
            resultados=resultados,
            filtros_aplicados={k: v for k, v in filtros.items() if v},
        )

    # ── Registro de novo caso ─────────────────────────────────────────────

    def registrar_caso(self, caso: dict, salvar: bool = True) -> None:
        """
        Registra um caso recém-resolvido no banco de conhecimento.

        O caso fica disponível para buscas imediatamente após o registro.
        Se salvar=True, o índice é persistido em disco.

        Args:
            caso:   Dicionário com os campos do novo caso resolvido.
                    Campos mínimos: id, equipamento, tipo_falha, sintoma,
                                    descricao, causa_raiz, solucao.
            salvar: Se True, persiste no disco (padrão: True).

        Raises:
            ValueError: Se campos obrigatórios estiverem ausentes.
        """
        self._checar_inicializado()

        campos_obrigatorios = [
            "id", "equipamento", "tipo_falha", "sintoma", "descricao",
            "causa_raiz", "solucao",
        ]
        ausentes = [c for c in campos_obrigatorios if not caso.get(c)]
        if ausentes:
            raise ValueError(f"Campos obrigatórios ausentes: {ausentes}")

        self._banco.adicionar_registro(caso)

        if salvar:
            self._banco.salvar()

        log.info(f"Caso '{caso['id']}' registrado no banco de conhecimento.")

    # ── Informações do banco ──────────────────────────────────────────────

    def info(self) -> dict:
        """Retorna informações sobre o estado atual do banco."""
        self._checar_inicializado()
        return {
            "total_registros":  self._banco.total_registros,
            "tipos_falha":      self._banco.listar_tipos_falha(),
            "equipamentos":     self._banco.listar_equipamentos(),
            "severidades":      self._banco.listar_severidades(),
        }


# ─────────────────────────────────────────────────────────────────────────────
# Modo interativo CLI
# ─────────────────────────────────────────────────────────────────────────────

def _modo_interativo(assistente: Assistente) -> None:
    """Loop de consultas interativas no terminal."""
    info = assistente.info()
    print(f"\n{'═'*72}")
    print("  ASSISTENTE DE MANUTENÇÃO INDUSTRIAL — MODO INTERATIVO")
    print(f"  {info['total_registros']} casos na base | "
          f"Tipos: {', '.join(info['tipos_falha'])}")
    print("  Digite 'sair' para encerrar | 'info' para ver detalhes do banco")
    print(f"{'═'*72}\n")

    while True:
        try:
            texto = input("Descreva o problema: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nEncerrando.")
            break

        if not texto:
            continue
        if texto.lower() == "sair":
            print("Encerrando assistente.")
            break
        if texto.lower() == "info":
            print(json.dumps(assistente.info(), ensure_ascii=False, indent=2))
            continue

        # Filtros opcionais
        tipo_input = input(
            f"Tipo de falha (Enter para todos) [{', '.join(info['tipos_falha'])}]: "
        ).strip() or None

        resposta = assistente.consultar(texto, filtro_tipo_falha=tipo_input)
        print(resposta.formatar_terminal())

        # Opção de registrar novo caso
        registrar = input("\nEste problema foi resolvido? Registrar novo caso? [s/N]: ")
        if registrar.lower() == "s":
            _coletar_e_registrar(assistente)


def _coletar_e_registrar(assistente: Assistente) -> None:
    """Coleta dados de um novo caso via input e o registra no banco."""
    print("\n--- REGISTRAR NOVO CASO ---")
    try:
        caso = {
            "id":          input("ID (ex: OS-2026-099): ").strip(),
            "data":        datetime.now().strftime("%Y-%m-%d"),
            "equipamento": input("Equipamento: ").strip(),
            "tipo_falha":  input("Tipo de falha: ").strip(),
            "sintoma":     input("Sintoma observado: ").strip(),
            "descricao":   input("Descrição detalhada: ").strip(),
            "causa_raiz":  input("Causa raiz identificada: ").strip(),
            "solucao":     input("Solução aplicada: ").strip(),
            "pecas":       input("Peças substituídas (Enter para pular): ").strip(),
            "severidade":  input("Severidade [Alta/Média/Baixa]: ").strip(),
            "tecnico":     input("Técnico responsável: ").strip(),
            "tempo_parado": input("Tempo de parada (horas): ").strip(),
            "status":      "Concluído",
        }
        assistente.registrar_caso(caso, salvar=True)
        print(f"\n✅  Caso '{caso['id']}' registrado com sucesso!")
    except ValueError as e:
        print(f"Erro ao registrar: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Entrada CLI
# ─────────────────────────────────────────────────────────────────────────────

def _parse_args():
    p = argparse.ArgumentParser(
        description="Assistente de Manutenção Industrial — interface CLI."
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--consulta", "-q",
                       help="Consulta única (não interativo)")
    group.add_argument("--interativo", "-i", action="store_true",
                       help="Modo interativo com loop de consultas")
    p.add_argument("--tipo", "-t", default=None,
                   help="Filtrar por tipo de falha")
    p.add_argument("--top-k", "-k", type=int, default=5,
                   help="Número de sugestões (padrão: 5)")
    p.add_argument("--dir", "-d", default="dados/embeddings",
                   help="Diretório do índice vetorial")
    return p.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    args = _parse_args()

    assistente = Assistente(dir_embeddings=args.dir, top_k_default=args.top_k)
    assistente.inicializar()

    if args.interativo:
        _modo_interativo(assistente)
    else:
        resposta = assistente.consultar(args.consulta, filtro_tipo_falha=args.tipo)
        print(resposta.formatar_terminal())
