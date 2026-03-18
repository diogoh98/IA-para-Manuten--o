"""
banco_vetorial.py
=================
Camada de acesso ao índice vetorial do Assistente de Manutenção Industrial.

Responsabilidades:
    - Carregar e manter o índice vetorial em memória (singleton)
    - Aplicar filtros por metadados (equipamento, tipo de falha, severidade)
    - Executar busca por similaridade com pós-filtragem
    - Adicionar novos registros ao índice sem retreinar (aprendizado contínuo)
    - Persistir o índice atualizado em disco

Relação com os outros módulos:
    preprocessamento.py → embeddings.py → [banco_vetorial.py] → assistente.py

Uso (como módulo):
    from banco_vetorial import BancoVetorial
    banco = BancoVetorial()
    banco.carregar()
    resultados = banco.buscar("motor vibração eixo", top_k=5)
    banco.adicionar_registro(novo_caso)

Uso (linha de comando — diagnóstico):
    python banco_vetorial.py --consulta "bomba hidráulica ruído" --tipo Hidráulica
"""

import json
import logging
import argparse
from pathlib import Path

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

# ─────────────────────────────────────────────────────────────────────────────
log = logging.getLogger(__name__)

# Caminhos padrão (relativos ao diretório de execução)
DIR_EMBEDDINGS_DEFAULT = Path("dados/embeddings")
DIR_PROCESSADOS_DEFAULT = Path("dados/relatorios_processados.json")


# ─────────────────────────────────────────────────────────────────────────────
# Estrutura de resultado de busca
# ─────────────────────────────────────────────────────────────────────────────

class ResultadoBusca:
    """
    Encapsula um único resultado de busca com seus metadados e score.

    Attributes:
        id:            Código da Ordem de Serviço (ex: OS-2024-001).
        equipamento:   Nome do equipamento.
        tipo_falha:    Categoria da falha (Mecânica, Elétrica, etc.).
        severidade:    Grau de severidade (Alta / Média / Baixa).
        sintoma:       Sintoma original registrado.
        causa_raiz:    Causa raiz identificada.
        solucao:       Solução aplicada.
        pecas:         Peças substituídas.
        texto_resposta: Texto formatado para exibição ao técnico.
        similaridade:  Score de similaridade coseno (0.0 a 1.0).
        confianca_pct: Score convertido em porcentagem (0.0 a 100.0).
        rank:          Posição no ranking (1 = mais similar).
    """

    def __init__(self, registro: dict, score: float, rank: int) -> None:
        self.id            = registro.get("id", "")
        self.data          = registro.get("data", "")
        self.equipamento   = registro.get("equipamento", "")
        self.tag           = registro.get("tag", "")
        self.setor         = registro.get("setor", "")
        self.tipo_falha    = registro.get("tipo_falha", "")
        self.severidade    = registro.get("severidade", "")
        self.sintoma       = registro.get("sintoma", "")
        self.descricao     = registro.get("descricao", "")
        self.causa_raiz    = registro.get("causa_raiz", "")
        self.solucao       = registro.get("solucao", "")
        self.pecas         = registro.get("pecas", "")
        self.tecnico       = registro.get("tecnico", "")
        self.tempo_parado  = registro.get("tempo_parado", "")
        self.status        = registro.get("status", "")
        self.texto_resposta = registro.get("texto_resposta", "")
        self.similaridade  = round(float(score), 4)
        self.confianca_pct = round(float(score) * 100, 1)
        self.rank          = rank
        # Campos de recorrência — preenchidos pelo método _deduplicar()
        self.recorrencias:    int  = 1     # quantas vezes este padrão ocorreu no banco
        self.historico_datas: list = []    # todas as datas em que ocorreu (ordenadas)

    def __repr__(self) -> str:
        return (
            f"ResultadoBusca(rank={self.rank}, "
            f"confianca={self.confianca_pct}%, "
            f"id={self.id}, "
            f"equipamento={self.equipamento})"
        )

    def para_dict(self) -> dict:
        """Serializa o resultado para dicionário (útil para JSON/Streamlit)."""
        return {
            "rank":            self.rank,
            "confianca_pct":   self.confianca_pct,
            "similaridade":    self.similaridade,
            "id":              self.id,
            "data":            self.data,
            "equipamento":     self.equipamento,
            "setor":           self.setor,
            "tipo_falha":      self.tipo_falha,
            "severidade":      self.severidade,
            "sintoma":         self.sintoma,
            "causa_raiz":      self.causa_raiz,
            "solucao":         self.solucao,
            "pecas":           self.pecas,
            "tecnico":         self.tecnico,
            "tempo_parado":    self.tempo_parado,
            "texto_resposta":  self.texto_resposta,
            "recorrencias":    self.recorrencias,
            "historico_datas": self.historico_datas,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Banco Vetorial
# ─────────────────────────────────────────────────────────────────────────────

class BancoVetorial:
    """
    Gerencia o índice vetorial: carregamento, busca, filtragem e atualização.

    O banco é carregado uma única vez em memória e pode ser consultado
    múltiplas vezes sem I/O adicional — importante para a interface Streamlit.

    Args:
        dir_embeddings:  Diretório com embeddings.npy, metadados.json e manifesto.json.
        backend:         Backend usado na geração ("sbert" ou "tfidf").
                         Necessário para vetorizar novas consultas.

    Example:
        >>> banco = BancoVetorial()
        >>> banco.carregar()
        >>> resultados = banco.buscar("vibração rolamento eixo", top_k=3)
        >>> for r in resultados:
        ...     print(r.confianca_pct, r.causa_raiz)
    """

    def __init__(
        self,
        dir_embeddings: str | Path = DIR_EMBEDDINGS_DEFAULT,
        backend: str = "tfidf",
    ) -> None:
        self._dir = Path(dir_embeddings)
        self._backend_nome = backend
        self._vetores: np.ndarray | None = None
        self._registros: list[dict] = []
        self._backend = None
        self._carregado = False

    # ── Carregamento ──────────────────────────────────────────────────────

    def carregar(self) -> None:
        """
        Carrega vetores e metadados do disco e inicializa o backend de consulta.

        Deve ser chamado uma vez antes de qualquer busca.
        Verificações:
            - Existência dos arquivos obrigatórios
            - Coerência entre número de vetores e registros
            - Versão do manifesto (backend deve coincidir)
        """
        arq_vetores  = self._dir / "embeddings.npy"
        arq_meta     = self._dir / "metadados.json"
        arq_manifesto = self._dir / "manifesto.json"

        for arq in [arq_vetores, arq_meta, arq_manifesto]:
            if not arq.exists():
                raise FileNotFoundError(
                    f"Arquivo não encontrado: {arq}\n"
                    "Execute embeddings.py para gerar o índice."
                )

        log.info(f"Carregando índice de: {self._dir}")
        self._vetores = np.load(arq_vetores)

        with open(arq_meta, encoding="utf-8") as f:
            self._registros = json.load(f)

        with open(arq_manifesto) as f:
            manifesto = json.load(f)

        # Verifica coerência
        if len(self._registros) != self._vetores.shape[0]:
            raise ValueError(
                f"Inconsistência: {len(self._registros)} registros vs "
                f"{self._vetores.shape[0]} vetores."
            )

        # Inicializa o backend para vetorizar novas consultas
        self._backend = self._inicializar_backend(manifesto["backend"])
        self._carregado = True

        log.info(
            f"  Índice carregado: {len(self._registros)} registros | "
            f"vetores {self._vetores.shape} | backend: {manifesto['backend']}"
        )

    def _inicializar_backend(self, nome_backend: str):
        """Carrega o backend salvo para vetorizar consultas novas."""
        from embeddings import BackendTFIDF, BackendSBERT

        if nome_backend == "tfidf":
            backend = BackendTFIDF()
            arq_modelo = self._dir / "modelo_tfidf.pkl"
            if arq_modelo.exists():
                backend.carregar_modelo(arq_modelo)
            else:
                # Fallback: retreina com os textos do corpus
                log.warning("modelo_tfidf.pkl não encontrado — retreinando com corpus.")
                textos = [r["texto_embedding"] for r in self._registros]
                backend.fit(textos)
            return backend

        elif nome_backend.startswith("sbert"):
            backend = BackendSBERT()
            backend.fit([])  # SBERT não precisa de fit real
            return backend

        else:
            raise ValueError(f"Backend '{nome_backend}' não suportado.")

    # ── Vetorização de consulta ───────────────────────────────────────────

    def _vetorizar_consulta(self, texto: str) -> np.ndarray:
        """
        Converte o texto da consulta no mesmo espaço vetorial do corpus.

        Aplica a mesma limpeza do preprocessamento para garantir consistência.
        """
        # Importa a função de limpeza do preprocessamento para consistência
        import sys
        sys.path.insert(0, str(Path(__file__).parent))
        from preprocessamento import limpar_texto

        texto_limpo = limpar_texto(texto, remover_stopwords=True)
        return self._backend.transformar([texto_limpo])

    # ── Busca principal ───────────────────────────────────────────────────

    # Tolerância para considerar dois scores como "empate".
    # Scores dentro desta margem são tratados como iguais e passam
    # para o desempate por metadados.
    # Justificativa: diferenças menores que 0.5% no TF-IDF são ruído numérico,
    # não diferença semântica real.
    TOLERANCIA_EMPATE: float = 0.005

    def buscar(
        self,
        consulta: str,
        top_k: int = 5,
        filtro_tipo_falha: str | None = None,
        filtro_equipamento: str | None = None,
        filtro_severidade: str | None = None,
        score_minimo: float = 0.05,
    ) -> list[ResultadoBusca]:
        """
        Busca os casos mais similares à consulta com filtragem e desempate.

        Fluxo:
            1. Vetorizar a consulta
            2. Calcular similaridade coseno com TODOS os vetores
            3. Aplicar filtros por metadados (pós-filtragem)
            4. Desempatar casos com score igual usando critérios secundários
            5. Retornar top_k resultados acima do score mínimo

        Critérios de desempate (aplicados em sequência quando scores são iguais):
            1. Data mais recente (o caso mais novo aparece primeiro)
            2. Mesmo tipo de falha que o contexto da consulta (bônus de relevância)
            3. Severidade mais alta (Alta > Média > Baixa)
            4. Menor tempo de parada registrado (caso resolvido mais rápido)

        Args:
            consulta:           Descrição do problema pelo técnico.
            top_k:              Número máximo de resultados a retornar.
            filtro_tipo_falha:  Restringe busca a um tipo (ex: "Mecânica").
            filtro_equipamento: Restringe busca a um equipamento (busca parcial).
            filtro_severidade:  Restringe busca a severidade (ex: "Alta").
            score_minimo:       Descarta resultados abaixo desse score (0–1).

        Returns:
            Lista de ResultadoBusca ordenada por score + desempate.

        Raises:
            RuntimeError: Se carregar() não foi chamado antes.
        """
        if not self._carregado:
            raise RuntimeError("Chame carregar() antes de buscar().")

        vetor_consulta = self._vetorizar_consulta(consulta)

        # ── 1. Similaridade coseno: (1, D) × (N, D)ᵀ → (N,) ─────────────
        scores = cosine_similarity(vetor_consulta, self._vetores)[0]

        # ── 2. Filtros por metadados ──────────────────────────────────────
        candidatos = []
        for idx, score in enumerate(scores):
            if float(score) < score_minimo:
                continue

            registro = self._registros[idx]

            if filtro_tipo_falha and \
               filtro_tipo_falha.lower() not in registro.get("tipo_falha", "").lower():
                continue
            if filtro_equipamento and \
               filtro_equipamento.lower() not in registro.get("equipamento", "").lower():
                continue
            if filtro_severidade and \
               filtro_severidade.lower() not in registro.get("severidade", "").lower():
                continue

            candidatos.append((idx, float(score), registro))

        # ── 3. Ordenação com desempate ────────────────────────────────────
        # Calcula score de desempate para cada candidato.
        # Só é usado quando a diferença de similaridade coseno é menor que
        # TOLERANCIA_EMPATE — ou seja, casos semanticamente indistinguíveis.
        candidatos_ordenados = sorted(
            candidatos,
            key=lambda item: self._chave_ordenacao(item[1], item[2], consulta),
            reverse=True,  # maior score = melhor
        )

        # ── 4. Monta lista de resultados com rank definitivo ──────────────
        resultados = []
        for rank, (idx, score, registro) in enumerate(candidatos_ordenados[:top_k * 3], start=1):
            resultados.append(ResultadoBusca(registro, score, rank))

        # ── 5. Deduplica por padrão de falha e conta recorrências ─────────
        resultados = self._deduplicar(resultados, top_k)

        if not resultados:
            log.warning(
                f"Nenhum resultado encontrado para '{consulta}' "
                f"(score_minimo={score_minimo}, filtros aplicados)."
            )

        return resultados

    # ── Desempate ─────────────────────────────────────────────────────────

    def _chave_ordenacao(self, score: float, registro: dict, consulta: str) -> tuple:
        """
        Gera a chave de ordenação composta para um candidato.

        Retorna uma tupla comparada elemento a elemento pelo sorted():
            (score_primario, score_data, bonus_tipo, bonus_severidade, bonus_tempo)

        Quando score_primario é idêntico (empate dentro de TOLERANCIA_EMPATE),
        os critérios secundários decidem a ordem.

        Critérios (em ordem de prioridade):
            1. Score coseno arredondado pela tolerância de empate
            2. Data mais recente (caso mais novo sobe)
            3. Tipo de falha mencionado na consulta (bônus de relevância)
            4. Severidade mais alta (Alta > Média > Baixa)
            5. Menor tempo de parada registrado (solução mais rápida)
        """
        # 1. Score primário — arredonda pela tolerância
        # Scores dentro de 0.5% viram o mesmo número e passam ao desempate
        score_primario = round(score / self.TOLERANCIA_EMPATE) * self.TOLERANCIA_EMPATE

        # 2. Data mais recente
        # "2024-03-15" → 20240315.0; datas inválidas → 0.0
        data_str = str(registro.get("data", "") or "").replace("-", "")
        try:
            score_data = float(data_str) if data_str.isdigit() else 0.0
        except ValueError:
            score_data = 0.0
        # Normaliza para 0–1 (2000 = 0, 2099 = 1)
        score_data_norm = (score_data - 20000101) / (20991231 - 20000101)
        score_data_norm = max(0.0, min(1.0, score_data_norm))

        # 3. Bônus se tipo de falha está mencionado na consulta
        tipo = registro.get("tipo_falha", "").lower()
        bonus_tipo = 1.0 if tipo and tipo in consulta.lower() else 0.0

        # 4. Severidade: Alta=1.0, Média=0.67, Baixa=0.33
        mapa_sev = {"alta": 3, "média": 2, "media": 2, "baixa": 1}
        sev = registro.get("severidade", "").lower().strip()
        bonus_severidade = mapa_sev.get(sev, 0) / 3.0

        # 5. Menor tempo de parada (invertido: 0h→1.0, 24h→0.0)
        try:
            tempo = float(str(registro.get("tempo_parado", 24) or 24))
        except (ValueError, TypeError):
            tempo = 24.0
        bonus_tempo = max(0.0, 1.0 - (tempo / 24.0))

        return (score_primario, score_data_norm, bonus_tipo, bonus_severidade, bonus_tempo)

    # ── Deduplicação com contagem de recorrências ─────────────────────────

    def _deduplicar(
        self,
        resultados: list,
        top_k: int,
    ) -> list:
        """
        Remove resultados duplicados e enriquece cada um com contagem de
        recorrências e histórico de datas.

        Dois resultados são considerados o mesmo padrão quando compartilham
        a mesma causa_raiz (normalizada). O representante do grupo é sempre
        o caso mais recente (já garantido pelo _chave_ordenacao). Os demais
        são descartados da exibição, mas suas datas são registradas no campo
        historico_datas para o badge de recorrência na interface.

        Exemplo:
            5 resultados com causa_raiz "Rolamento SKF 6205 desgastado"
            → 1 resultado exibido, com recorrencias=5 e
              historico_datas=["2025-09-02", "2025-04-01", ..., "2024-01-08"]

        Args:
            resultados: Lista já ordenada por _chave_ordenacao.
            top_k:      Número máximo de resultados únicos a retornar.

        Returns:
            Lista deduplicada com no máximo top_k itens, ranks reajustados.
        """
        vistos: dict[str, ResultadoBusca] = {}  # chave → resultado representante

        for r in resultados:
            # Chave de deduplicação: causa raiz normalizada
            # Remove pontuação, caixa e espaços extras para comparação robusta
            chave = self._normalizar_chave(r.causa_raiz)

            if chave not in vistos:
                # Primeiro caso deste padrão — vira o representante
                r.historico_datas = [r.data] if r.data else []
                vistos[chave] = r
            else:
                # Padrão já visto — acumula data no representante
                rep = vistos[chave]
                rep.recorrencias += 1
                if r.data and r.data not in rep.historico_datas:
                    rep.historico_datas.append(r.data)

        # Reajusta os ranks após deduplicação
        deduplicados = list(vistos.values())[:top_k]
        for novo_rank, r in enumerate(deduplicados, start=1):
            r.rank = novo_rank
            # Ordena datas do histórico (mais recente primeiro)
            r.historico_datas = sorted(
                [d for d in r.historico_datas if d],
                reverse=True,
            )

        return deduplicados

    @staticmethod
    def _normalizar_chave(texto: str) -> str:
        """
        Normaliza um texto para uso como chave de deduplicação.

        Remove acentos, pontuação, converte para minúsculas e colapsa espaços.
        Dois textos semanticamente idênticos com grafias diferentes produzem
        a mesma chave.

        Exemplo:
            "Rolamento SKF 6205 desgastado por lubrificação insuficiente"
            → "rolamento skf 6205 desgastado por lubrificacao insuficiente"
        """
        import unicodedata
        import re
        sem_acento = "".join(
            c for c in unicodedata.normalize("NFD", texto.lower())
            if unicodedata.category(c) != "Mn"
        )
        return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", sem_acento)).strip()

    # ── Aprendizado contínuo — adicionar novo caso ────────────────────────

    def adicionar_registro(self, novo_registro: dict) -> None:
        """
        Adiciona um novo caso resolvido ao índice sem retreinar o modelo.

        Esta é a funcionalidade central de aprendizado contínuo:
        novos casos são vetorizados e inseridos no índice imediatamente,
        tornando-se disponíveis para buscas futuras.

        Args:
            novo_registro: Dicionário com os campos do caso resolvido.
                           Deve conter ao menos: id, equipamento, tipo_falha,
                           sintoma, descricao, causa_raiz, solucao.

        Campos obrigatórios:
            id, equipamento, tipo_falha, sintoma, descricao, causa_raiz, solucao

        Example:
            >>> banco.adicionar_registro({
            ...     "id": "OS-2026-099",
            ...     "equipamento": "Motor Elétrico ME-07",
            ...     "tipo_falha": "Elétrica",
            ...     "sintoma": "motor aquecendo acima de 80 graus",
            ...     "descricao": "Temperatura medida 95°C com termopar de contato",
            ...     "causa_raiz": "Ventilador de refrigeração com pá quebrada",
            ...     "solucao": "Substituição do ventilador e limpeza das aletas",
            ...     "pecas": "Ventilador 200mm 4 pás",
            ...     "severidade": "Alta",
            ... })
        """
        if not self._carregado:
            raise RuntimeError("Chame carregar() antes de adicionar_registro().")

        # Importa pipeline de processamento para garantir consistência
        import sys
        sys.path.insert(0, str(Path(__file__).parent))
        from preprocessamento import (
            construir_texto_embedding,
            construir_texto_resposta,
            limpar_texto,
        )

        import pandas as pd
        row = pd.Series(novo_registro)

        # Gera campos calculados com o mesmo pipeline do preprocessamento
        novo_registro["texto_embedding"] = construir_texto_embedding(row)
        novo_registro["texto_resposta"]  = construir_texto_resposta(row)
        novo_registro["equipamento_norm"] = limpar_texto(
            novo_registro.get("equipamento", ""), remover_stopwords=False
        )
        novo_registro["tipo_falha_norm"] = limpar_texto(
            novo_registro.get("tipo_falha", ""), remover_stopwords=False
        )

        # Vetoriza o novo texto
        vetor_novo = self._backend.transformar([novo_registro["texto_embedding"]])

        # Adiciona à matriz de vetores e à lista de registros
        self._vetores = np.vstack([self._vetores, vetor_novo])
        self._registros.append(novo_registro)

        log.info(
            f"Registro '{novo_registro.get('id', 'SEM_ID')}' adicionado. "
            f"Total no índice: {len(self._registros)}"
        )

    def salvar(self) -> None:
        """
        Persiste o índice atualizado em disco.

        Deve ser chamado após adicionar_registro() para que as atualizações
        sobrevivam ao próximo carregamento.
        """
        if not self._carregado:
            raise RuntimeError("Nada para salvar — índice não foi carregado.")

        np.save(self._dir / "embeddings.npy", self._vetores)

        with open(self._dir / "metadados.json", "w", encoding="utf-8") as f:
            json.dump(self._registros, f, ensure_ascii=False, indent=2)

        # Atualiza o manifesto com o novo total de registros
        arq_manifesto = self._dir / "manifesto.json"
        with open(arq_manifesto) as f:
            manifesto = json.load(f)
        manifesto["n_registros"] = len(self._registros)
        with open(arq_manifesto, "w") as f:
            json.dump(manifesto, f, indent=2)

        log.info(f"Índice salvo: {len(self._registros)} registros em {self._dir}")

    # ── Utilitários de consulta ───────────────────────────────────────────

    def listar_tipos_falha(self) -> list[str]:
        """Retorna lista única e ordenada dos tipos de falha no índice."""
        return sorted({r.get("tipo_falha", "") for r in self._registros if r.get("tipo_falha")})

    def listar_equipamentos(self) -> list[str]:
        """Retorna lista única e ordenada dos equipamentos no índice."""
        return sorted({r.get("equipamento", "") for r in self._registros if r.get("equipamento")})

    def listar_severidades(self) -> list[str]:
        """Retorna níveis de severidade disponíveis."""
        return ["Alta", "Média", "Baixa"]

    @property
    def total_registros(self) -> int:
        """Número total de casos no índice."""
        return len(self._registros)

    @property
    def carregado(self) -> bool:
        return self._carregado


# ─────────────────────────────────────────────────────────────────────────────
# Entrada CLI — diagnóstico e teste
# ─────────────────────────────────────────────────────────────────────────────

def _parse_args():
    p = argparse.ArgumentParser(description="Diagnóstico do banco vetorial.")
    p.add_argument("--consulta", "-q", required=True,
                   help="Texto de consulta para testar a busca")
    p.add_argument("--top-k", "-k", type=int, default=5,
                   help="Número de resultados (padrão: 5)")
    p.add_argument("--tipo", "-t", default=None,
                   help="Filtrar por tipo de falha (ex: Mecânica)")
    p.add_argument("--severidade", "-s", default=None,
                   help="Filtrar por severidade (Alta/Média/Baixa)")
    p.add_argument("--dir", "-d", default="dados/embeddings",
                   help="Diretório do índice vetorial")
    return p.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    args = _parse_args()

    banco = BancoVetorial(dir_embeddings=args.dir)
    banco.carregar()

    print(f"\n{'═'*70}")
    print(f"BANCO VETORIAL  |  {banco.total_registros} registros indexados")
    print(f"Tipos de falha : {banco.listar_tipos_falha()}")
    print(f"{'═'*70}")
    print(f"CONSULTA: \"{args.consulta}\"")
    if args.tipo:       print(f"Filtro tipo    : {args.tipo}")
    if args.severidade: print(f"Filtro sev.    : {args.severidade}")
    print(f"{'═'*70}")

    resultados = banco.buscar(
        consulta=args.consulta,
        top_k=args.top_k,
        filtro_tipo_falha=args.tipo,
        filtro_severidade=args.severidade,
    )

    if not resultados:
        print("Nenhum resultado encontrado com os filtros aplicados.")
    else:
        for r in resultados:
            print(f"\n{'─'*70}")
            print(f"#{r.rank}  ▌ Confiança: {r.confianca_pct}%  │  ID: {r.id}  │  {r.data}")
            print(f"    Equipamento : {r.equipamento}  [{r.tipo_falha}]  Severidade: {r.severidade}")
            print(f"    Técnico     : {r.tecnico}  |  Parada: {r.tempo_parado}h")
            print()
            print(f"    SINTOMA     : {r.sintoma}")
            print()
            for linha in r.texto_resposta.split("\n"):
                print(f"    {linha}")
