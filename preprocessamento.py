"""
preprocessamento.py
====================
Módulo de pré-processamento de texto para o Assistente de Manutenção Industrial.

Responsabilidades:
    - Carregar os relatórios de manutenção a partir de arquivo Excel (.xlsx)
    - Normalizar e limpar os campos textuais (remoção de ruído, acentos, stopwords)
    - Construir o campo 'texto_embedding' — texto concatenado que será vetorizado
    - Construir o campo 'texto_resposta'  — texto formatado exibido ao técnico
    - Exportar o DataFrame processado em CSV e JSON prontos para a etapa de embeddings

Uso (linha de comando):
    python preprocessamento.py --entrada dados/relatorios.xlsx
                                --saida   dados/relatorios_processados.csv

Uso (como módulo):
    from preprocessamento import carregar_e_processar
    df = carregar_e_processar("dados/relatorios.xlsx")

Requisitos (stdlib — sem instalação adicional):
    pandas, openpyxl, re, unicodedata, json, pathlib, logging, argparse

Requisitos opcionais (melhoria das stopwords):
    pip install nltk spacy
    python -m spacy download pt_core_news_sm
"""

# ─────────────────────────────────────────────────────────────────────────────
# Importações
# ─────────────────────────────────────────────────────────────────────────────
import re
import json
import unicodedata
import logging
import argparse
from pathlib import Path

import pandas as pd

# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constantes — mapeamento de colunas do Excel
# ─────────────────────────────────────────────────────────────────────────────
# Chave: nome canônico interno | Valor: nome exato no cabeçalho do Excel
COLUNAS_ESPERADAS: dict[str, str] = {
    "id":                  "ID",
    "data":                "Data",
    "equipamento":         "Equipamento",
    "tag":                 "Tag/Patrimônio",
    "setor":               "Setor/Linha",
    "tipo_falha":          "Tipo Falha",
    "sintoma":             "Sintoma Observado",
    "descricao":           "Descrição do Problema",
    "causa_raiz":          "Causa Raiz",
    "solucao":             "Solução Aplicada",
    "pecas":               "Peças Substituídas",
    "tempo_parado":        "Tempo Parado (h)",
    "tecnico":             "Técnico Responsável",
    "severidade":          "Grau Severidade",
    "status":              "Status",
}

# Campos que compõem o vetor semântico (input do modelo de embedding)
CAMPOS_EMBEDDING: list[str] = ["sintoma", "descricao", "causa_raiz"]

# Campos que formam a resposta exibida ao técnico
CAMPOS_RESPOSTA: list[str] = ["causa_raiz", "solucao", "pecas"]

# ─────────────────────────────────────────────────────────────────────────────
# Stopwords em português (embutidas — sem dependência de nltk)
# Para usar o nltk no seu ambiente local:
#   import nltk; nltk.download('stopwords')
#   from nltk.corpus import stopwords
#   STOPWORDS_PT = set(stopwords.words('portuguese'))
# ─────────────────────────────────────────────────────────────────────────────
STOPWORDS_PT: set[str] = {
    "a","ao","aos","aquela","aquelas","aquele","aqueles","aquilo","as","até",
    "com","como","da","das","de","dela","delas","dele","deles","depois",
    "do","dos","e","ela","elas","ele","eles","em","entre","era","eram",
    "essa","essas","esse","esses","esta","estas","este","estes","eu",
    "foi","fomos","for","foram","há","isso","isto","já","lhe","lhes",
    "mais","mas","me","mesmo","meu","minha","muito","na","nas","nem",
    "no","nos","nós","num","numa","o","os","ou","para","pela","pelas",
    "pelo","pelos","por","que","se","sem","ser","seu","sua","suas","seus",
    "só","também","te","tem","têm","tinha","tinha","tinha","tipo","toda",
    "todas","todo","todos","tu","tua","tuas","tudo","um","uma","umas","uns",
    "você","vocês","vos","à","às",
    # Termos genéricos de manutenção que não agregam semântica diferencial
    "manutenção","equipamento","problema","falha","ocorreu","verificado",
    "realizado","executado","apresentou","apresentando","conforme","após",
}


# ─────────────────────────────────────────────────────────────────────────────
# Funções auxiliares de limpeza de texto
# ─────────────────────────────────────────────────────────────────────────────

def remover_acentos(texto: str) -> str:
    """
    Converte caracteres acentuados para sua forma ASCII equivalente.

    Args:
        texto: String com possíveis acentos.

    Returns:
        String normalizada sem acentos.

    Example:
        >>> remover_acentos("rolamento desgastado — substituição")
        'rolamento desgastado - substituicao'
    """
    # NFD decompõe os caracteres acentuados em letra + diacrítico separados
    normalizado = unicodedata.normalize("NFD", texto)
    # Mn = Mark, Nonspacing — o diacrítico sozinho; filtramos esses caracteres
    sem_diacritico = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    # Converte o travessão e hifens especiais para hífen simples
    return sem_diacritico.replace("\u2014", "-").replace("\u2013", "-")


def limpar_texto(texto: str, remover_stopwords: bool = False) -> str:
    """
    Pipeline de limpeza de um campo textual.

    Etapas:
        1. Coerção para string e strip
        2. Minúsculas
        3. Remoção de acentos
        4. Remoção de caracteres especiais (mantém letras, dígitos, espaço e hífen)
        5. Colapso de espaços múltiplos
        6. (Opcional) Remoção de stopwords

    Args:
        texto:              Texto bruto a ser limpo.
        remover_stopwords:  Se True, remove as stopwords de STOPWORDS_PT.

    Returns:
        Texto limpo como string.

    Note:
        Para o campo 'texto_embedding' usamos remover_stopwords=True.
        Para o campo 'texto_resposta' usamos remover_stopwords=False
        para preservar a legibilidade ao técnico.
    """
    if pd.isna(texto) or str(texto).strip() == "":
        return ""

    texto = str(texto).strip().lower()
    texto = remover_acentos(texto)

    # Remove caracteres que não sejam letras, dígitos, espaço ou hífen
    texto = re.sub(r"[^a-z0-9\s\-]", " ", texto)

    # Colapsa espaços múltiplos
    texto = re.sub(r"\s+", " ", texto).strip()

    if remover_stopwords:
        tokens = texto.split()
        # Mantém tokens com mais de 2 caracteres que não sejam stopwords
        tokens = [t for t in tokens if t not in STOPWORDS_PT and len(t) > 2]
        texto = " ".join(tokens)

    return texto


def construir_texto_embedding(row: pd.Series) -> str:
    """
    Concatena os campos semânticos de uma linha em um único texto para embedding.

    A ordem e o rótulo de cada campo são preservados para que o modelo Sentence-BERT
    atribua peso semântico correto a cada parte do texto.

    Args:
        row: Linha do DataFrame já com colunas canônicas.

    Returns:
        String no formato:
        "sintoma: <texto> causa: <texto> descricao: <texto>"

    Example:
        sintoma: vibracao excessiva eixo
        causa: rolamento desgastado lubrificacao insuficiente
        descricao: vibracao 12 mm s rms ruido metalico rolamento saida
    """
    partes = []
    rotulos = {
        "sintoma":    "sintoma",
        "causa_raiz": "causa",
        "descricao":  "descricao",
    }
    for campo, rotulo in rotulos.items():
        valor = limpar_texto(row.get(campo, ""), remover_stopwords=True)
        if valor:
            partes.append(f"{rotulo}: {valor}")

    return " | ".join(partes)


def construir_texto_resposta(row: pd.Series) -> str:
    """
    Formata os campos de resposta para exibição ao técnico (sem remover stopwords).

    Args:
        row: Linha do DataFrame já com colunas canônicas.

    Returns:
        String formatada em múltiplas linhas.

    Example:
        CAUSA RAIZ: Rolamento SKF 6205 desgastado por lubrificação insuficiente
        SOLUÇÃO: Substituição do rolamento e relubrificação conforme intervalo
        PEÇAS: Rolamento SKF 6205, Graxa Mobilux EP2
    """
    causa  = str(row.get("causa_raiz", "")).strip()
    solucao = str(row.get("solucao", "")).strip()
    pecas  = str(row.get("pecas", "")).strip()

    partes = []
    if causa:
        partes.append(f"CAUSA RAIZ: {causa}")
    if solucao:
        partes.append(f"SOLUCAO: {solucao}")
    if pecas and pecas.lower() not in ("nan", ""):
        partes.append(f"PECAS: {pecas}")

    return "\n".join(partes)


# ─────────────────────────────────────────────────────────────────────────────
# Funções principais
# ─────────────────────────────────────────────────────────────────────────────

def carregar_excel(caminho: str | Path) -> pd.DataFrame:
    """
    Carrega a aba 'Relatorios' do arquivo Excel e renomeia as colunas para
    os nomes canônicos internos definidos em COLUNAS_ESPERADAS.

    Args:
        caminho: Caminho para o arquivo .xlsx.

    Returns:
        DataFrame com colunas canônicas.

    Raises:
        FileNotFoundError: Se o arquivo não existir.
        KeyError: Se alguma coluna esperada estiver ausente no Excel.
    """
    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {caminho}")

    log.info(f"Carregando arquivo: {caminho}")
    df = pd.read_excel(caminho, sheet_name="Relatorios", header=1, dtype=str)

    # Remove colunas e linhas completamente vazias
    df.dropna(how="all", axis=1, inplace=True)
    df.dropna(how="all", axis=0, inplace=True)

    # Verifica se todas as colunas esperadas estão presentes
    colunas_excel = set(df.columns)
    ausentes = [
        v for v in COLUNAS_ESPERADAS.values() if v not in colunas_excel
    ]
    if ausentes:
        raise KeyError(
            f"Colunas ausentes no Excel: {ausentes}\n"
            f"Colunas encontradas: {sorted(colunas_excel)}"
        )

    # Renomeia para nomes canônicos
    mapa_inverso = {v: k for k, v in COLUNAS_ESPERADAS.items()}
    df.rename(columns=mapa_inverso, inplace=True)

    log.info(f"  {len(df)} registros carregados com {len(df.columns)} colunas.")
    return df


def validar_registros(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove ou sinaliza registros inválidos antes do processamento.

    Critérios de invalidação:
        - 'descricao' vazia ou com menos de 10 caracteres
        - 'solucao' vazia

    Args:
        df: DataFrame com colunas canônicas.

    Returns:
        DataFrame filtrado apenas com registros válidos.
    """
    n_original = len(df)

    # Garante que os campos críticos são strings
    for campo in ["descricao", "solucao", "sintoma", "causa_raiz"]:
        df[campo] = df[campo].fillna("").astype(str)

    mascara_invalida = (
        (df["descricao"].str.strip().str.len() < 10) |
        (df["solucao"].str.strip().str.len() < 5)
    )

    invalidos = df[mascara_invalida]
    if not invalidos.empty:
        log.warning(
            f"  {len(invalidos)} registros inválidos removidos "
            f"(IDs: {invalidos['id'].tolist()})"
        )

    df_valido = df[~mascara_invalida].copy()
    log.info(f"  Registros válidos: {len(df_valido)} / {n_original}")
    return df_valido


def processar_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aplica o pipeline completo de pré-processamento no DataFrame.

    Colunas adicionadas ao DataFrame:
        - texto_embedding: texto limpo para geração de vetores (sem stopwords)
        - texto_resposta:  texto formatado para exibição ao técnico
        - equipamento_norm: nome do equipamento normalizado (para filtros)
        - tipo_falha_norm:  tipo de falha normalizado (para filtros)

    Args:
        df: DataFrame com colunas canônicas e validado.

    Returns:
        DataFrame enriquecido com as novas colunas.
    """
    log.info("Iniciando pré-processamento...")

    df["texto_embedding"] = df.apply(construir_texto_embedding, axis=1)
    df["texto_resposta"]  = df.apply(construir_texto_resposta, axis=1)

    # Campos normalizados para uso como metadados/filtros no banco vetorial
    df["equipamento_norm"] = df["equipamento"].apply(
        lambda x: limpar_texto(x, remover_stopwords=False)
    )
    df["tipo_falha_norm"] = df["tipo_falha"].apply(
        lambda x: limpar_texto(x, remover_stopwords=False)
    )

    # Remove registros cujo texto_embedding ficou vazio após limpeza
    mascara_vazia = df["texto_embedding"].str.strip() == ""
    if mascara_vazia.sum() > 0:
        log.warning(f"  {mascara_vazia.sum()} registros com embedding vazio removidos.")
        df = df[~mascara_vazia].copy()

    log.info(f"  Pré-processamento concluído. {len(df)} registros prontos.")
    return df


def salvar_csv(df: pd.DataFrame, caminho: str | Path) -> None:
    """
    Exporta o DataFrame processado para CSV (UTF-8 com BOM para Excel PT-BR).

    Args:
        df:      DataFrame processado.
        caminho: Caminho do arquivo de saída.
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(caminho, index=False, encoding="utf-8-sig")
    log.info(f"CSV salvo em: {caminho}")


def salvar_json(df: pd.DataFrame, caminho: str | Path) -> None:
    """
    Exporta o DataFrame processado para JSON (orientação records, UTF-8).

    Cada registro é um objeto com todos os campos canônicos + campos gerados,
    pronto para ser consumido pelo módulo embeddings.py.

    Args:
        df:      DataFrame processado.
        caminho: Caminho do arquivo de saída.
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    registros = df.to_dict(orient="records")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(registros, f, ensure_ascii=False, indent=2)
    log.info(f"JSON salvo em: {caminho}")


# ─────────────────────────────────────────────────────────────────────────────
# Função de alto nível (API pública do módulo)
# ─────────────────────────────────────────────────────────────────────────────

def carregar_e_processar(
    caminho_entrada: str | Path,
    salvar_saidas: bool = False,
    caminho_csv:  str | Path = "dados/relatorios_processados.csv",
    caminho_json: str | Path = "dados/relatorios_processados.json",
) -> pd.DataFrame:
    """
    Pipeline completo: carrega, valida, processa e (opcionalmente) salva.

    Args:
        caminho_entrada: Caminho para o arquivo .xlsx de entrada.
        salvar_saidas:   Se True, exporta CSV e JSON além de retornar o DataFrame.
        caminho_csv:     Caminho para o CSV de saída.
        caminho_json:    Caminho para o JSON de saída.

    Returns:
        DataFrame processado com todas as colunas originais + colunas geradas.

    Example:
        >>> df = carregar_e_processar("dados/relatorios.xlsx")
        >>> print(df[["id", "texto_embedding"]].head(2))
    """
    df = carregar_excel(caminho_entrada)
    df = validar_registros(df)
    df = processar_dataframe(df)

    if salvar_saidas:
        salvar_csv(df, caminho_csv)
        salvar_json(df, caminho_json)

    return df


# ─────────────────────────────────────────────────────────────────────────────
# Entrada CLI
# ─────────────────────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pré-processamento dos relatórios de manutenção industrial."
    )
    parser.add_argument(
        "--entrada", "-e",
        required=True,
        help="Caminho para o arquivo Excel de entrada (.xlsx)",
    )
    parser.add_argument(
        "--saida", "-s",
        default="dados/relatorios_processados.csv",
        help="Caminho para o CSV de saída (padrão: dados/relatorios_processados.csv)",
    )
    parser.add_argument(
        "--json", "-j",
        default="dados/relatorios_processados.json",
        help="Caminho para o JSON de saída (padrão: dados/relatorios_processados.json)",
    )
    parser.add_argument(
        "--preview", "-p",
        action="store_true",
        help="Imprime os 3 primeiros registros processados no terminal",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    df_processado = carregar_e_processar(
        caminho_entrada=args.entrada,
        salvar_saidas=True,
        caminho_csv=args.saida,
        caminho_json=args.json,
    )

    if args.preview:
        print("\n" + "═" * 70)
        print("PREVIEW — 3 primeiros registros processados")
        print("═" * 70)
        colunas_preview = ["id", "equipamento", "tipo_falha",
                           "texto_embedding", "texto_resposta"]
        for _, row in df_processado.head(3).iterrows():
            print(f"\n{'─'*70}")
            for col in colunas_preview:
                print(f"[{col.upper()}]\n{row[col]}\n")
