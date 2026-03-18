"""
avaliacao.py
============
Avaliação quantitativa do Assistente de Manutenção Industrial.

Métricas calculadas:
    - Precision@K  (K = 1, 3, 5)
    - Recall@K     (K = 1, 3, 5)
    - Mean Reciprocal Rank (MRR)
    - Mean Average Precision (MAP)

Metodologia:
    1. Gabarito automático — para cada consulta, os casos relevantes são
       definidos por correspondência de tipo_falha + palavra-chave na causa_raiz.
       Isso elimina a necessidade de anotação manual.
    2. 20 consultas de teste cobrindo todos os 6 tipos de falha.
    3. Exportação de relatório Excel formatado + gráfico para o TCC.

Uso:
    python avaliacao.py
    python avaliacao.py --saida resultados_avaliacao.xlsx
"""

import sys
import json
import logging
import argparse
from pathlib import Path
from collections import defaultdict

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Consultas de teste com gabarito
# ─────────────────────────────────────────────────────────────────────────────

CONSULTAS_TESTE = [
    # ── Mecânica ──────────────────────────────────────────────────────────
    {
        "id": "T01", "tipo": "Mecânica",
        "consulta": "vibração excessiva no eixo com ruído metálico",
        "palavras_chave_causa": ["rolamento", "desgaste", "vibração"],
    },
    {
        "id": "T02", "tipo": "Mecânica",
        "consulta": "rolamento fazendo barulho e aquecendo",
        "palavras_chave_causa": ["rolamento", "desgaste"],
    },
    {
        "id": "T03", "tipo": "Mecânica",
        "consulta": "correia partida parada súbita da linha",
        "palavras_chave_causa": ["correia", "intervalo", "preventiva"],
    },
    {
        "id": "T04", "tipo": "Mecânica",
        "consulta": "trinca na estrutura do equipamento propagando",
        "palavras_chave_causa": ["fadiga", "vibração", "trinca", "ressonante"],
    },

    # ── Elétrica ──────────────────────────────────────────────────────────
    {
        "id": "T05", "tipo": "Elétrica",
        "consulta": "motor não parte ao acionar comando no painel",
        "palavras_chave_causa": ["contator", "bobina", "surto"],
    },
    {
        "id": "T06", "tipo": "Elétrica",
        "consulta": "disjuntor desarmando repetidamente toda vez que liga",
        "palavras_chave_causa": ["rolamento", "travado", "sobrecarga", "corrente"],
    },
    {
        "id": "T07", "tipo": "Elétrica",
        "consulta": "led de falha aceso motor sem resposta ao comando",
        "palavras_chave_causa": ["contator", "bobina", "queimada"],
    },

    # ── Hidráulica ────────────────────────────────────────────────────────
    {
        "id": "T08", "tipo": "Hidráulica",
        "consulta": "vazamento de óleo embaixo do cilindro hidráulico",
        "palavras_chave_causa": ["retentor", "vedação", "temperatura"],
    },
    {
        "id": "T09", "tipo": "Hidráulica",
        "consulta": "bomba hidráulica com ruído anormal e temperatura alta",
        "palavras_chave_causa": ["cavitação", "fluido", "viscosidade", "água"],
    },
    {
        "id": "T10", "tipo": "Hidráulica",
        "consulta": "queda de pressão no circuito hidráulico sem causa aparente",
        "palavras_chave_causa": ["retentor", "vedação", "cavitação"],
    },

    # ── Pneumática ────────────────────────────────────────────────────────
    {
        "id": "T11", "tipo": "Pneumática",
        "consulta": "linha pneumática com pressão abaixo do normal",
        "palavras_chave_causa": ["filtro", "mangueira", "saturado", "pressão"],
    },
    {
        "id": "T12", "tipo": "Pneumática",
        "consulta": "atuador pneumático lento e sem força suficiente",
        "palavras_chave_causa": ["filtro", "mangueira", "pressão"],
    },

    # ── Instrumentação ────────────────────────────────────────────────────
    {
        "id": "T13", "tipo": "Instrumentação",
        "consulta": "sensor de temperatura lendo valor errado muito acima",
        "palavras_chave_causa": ["termopar", "degradação", "junção", "calibração"],
    },
    {
        "id": "T14", "tipo": "Instrumentação",
        "consulta": "indicador de temperatura com desvio em relação ao real",
        "palavras_chave_causa": ["termopar", "calibração", "offset"],
    },

    # ── Automação ─────────────────────────────────────────────────────────
    {
        "id": "T15", "tipo": "Automação",
        "consulta": "CLP entrando em stop sem motivo aparente perdendo dados",
        "palavras_chave_causa": ["bateria", "memória", "retentivos"],
    },
    {
        "id": "T16", "tipo": "Automação",
        "consulta": "controlador reiniciando e perdendo receita configurada",
        "palavras_chave_causa": ["bateria", "backup", "memória"],
    },

    # ── Consultas genéricas (testam robustez) ─────────────────────────────
    {
        "id": "T17", "tipo": "Mecânica",
        "consulta": "equipamento vibrando mais do que o normal",
        "palavras_chave_causa": ["rolamento", "desgaste", "fadiga"],
    },
    {
        "id": "T18", "tipo": "Elétrica",
        "consulta": "problema elétrico motor para de funcionar sozinho",
        "palavras_chave_causa": ["contator", "bobina", "rolamento", "corrente"],
    },
    {
        "id": "T19", "tipo": "Hidráulica",
        "consulta": "sistema hidráulico com problema de vedação",
        "palavras_chave_causa": ["retentor", "vedação", "cavitação"],
    },
    {
        "id": "T20", "tipo": "Automação",
        "consulta": "sistema de controle com falha intermitente",
        "palavras_chave_causa": ["bateria", "memória", "retentivos"],
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Funções de métricas
# ─────────────────────────────────────────────────────────────────────────────

def precision_at_k(recuperados: list[str], relevantes: set[str], k: int) -> float:
    """
    Precision@K = (relevantes nos top-K) / K

    Mede a fração dos K resultados retornados que são de fato relevantes.
    Penaliza resultados irrelevantes no topo da lista.
    """
    top_k = recuperados[:k]
    if not top_k:
        return 0.0
    acertos = sum(1 for r in top_k if r in relevantes)
    return acertos / k


def recall_at_k(recuperados: list[str], relevantes: set[str], k: int) -> float:
    """
    Recall@K = (relevantes nos top-K) / total_relevantes

    Mede a fração dos casos relevantes que o sistema conseguiu recuperar
    nos primeiros K resultados.
    """
    if not relevantes:
        return 0.0
    top_k = recuperados[:k]
    acertos = sum(1 for r in top_k if r in relevantes)
    return acertos / len(relevantes)


def reciprocal_rank(recuperados: list[str], relevantes: set[str]) -> float:
    """
    Reciprocal Rank = 1 / posição_do_primeiro_relevante

    Se o primeiro resultado relevante está na posição 1 → RR = 1.0
    Se está na posição 2 → RR = 0.5
    Se está na posição 3 → RR = 0.33
    Se não encontrou    → RR = 0.0
    """
    for i, r in enumerate(recuperados, start=1):
        if r in relevantes:
            return 1.0 / i
    return 0.0


def average_precision(recuperados: list[str], relevantes: set[str]) -> float:
    """
    Average Precision = média das Precision@K nos pontos onde há acerto.

    Considera a ordem dos resultados — acertos no topo valem mais.
    Usado para calcular o MAP (Mean Average Precision).
    """
    if not relevantes:
        return 0.0
    acertos = 0
    soma_prec = 0.0
    for i, r in enumerate(recuperados, start=1):
        if r in relevantes:
            acertos += 1
            soma_prec += acertos / i
    if acertos == 0:
        return 0.0
    return soma_prec / len(relevantes)


# ─────────────────────────────────────────────────────────────────────────────
# Gabarito automático
# ─────────────────────────────────────────────────────────────────────────────

def construir_gabarito(registros: list[dict], consulta_teste: dict) -> set[str]:
    """
    Define automaticamente quais casos do banco são relevantes para
    uma consulta de teste.

    Critérios de relevância (ambos devem ser atendidos):
        1. tipo_falha igual ao tipo da consulta (case-insensitive)
        2. causa_raiz contém pelo menos uma das palavras-chave

    Justificativa acadêmica:
        Na ausência de anotações manuais (comum em ambientes industriais reais),
        o gabarito automático por tipo + causa raiz é a abordagem padrão
        para avaliação de sistemas de recuperação de informação em domínio
        fechado (MANNING et al., 2008).
    """
    tipo_alvo = consulta_teste["tipo"].lower()
    palavras  = [p.lower() for p in consulta_teste["palavras_chave_causa"]]

    relevantes = set()
    for reg in registros:
        tipo_reg = reg.get("tipo_falha", "").lower()
        causa    = reg.get("causa_raiz", "").lower()

        if tipo_reg != tipo_alvo:
            continue
        if any(p in causa for p in palavras):
            relevantes.add(reg["id"])

    return relevantes


# ─────────────────────────────────────────────────────────────────────────────
# Avaliador principal
# ─────────────────────────────────────────────────────────────────────────────

class Avaliador:
    """
    Executa a avaliação completa do sistema RAG.

    Fluxo:
        1. Carrega o banco vetorial
        2. Para cada consulta de teste:
            a. Constrói o gabarito automático
            b. Executa a busca (sem deduplicação — avalia recuperação bruta)
            c. Calcula Precision@K, Recall@K, RR e AP
        3. Agrega as métricas por tipo de falha e no total
        4. Exporta relatório Excel
    """

    def __init__(self, dir_embeddings: str = "dados/embeddings"):
        self._dir = Path(dir_embeddings)
        self._banco = None
        self._registros = []

    def inicializar(self) -> None:
        from banco_vetorial import BancoVetorial
        self._banco = BancoVetorial(dir_embeddings=self._dir)
        self._banco.carregar()
        self._registros = self._banco._registros
        log.info(f"Banco carregado: {len(self._registros)} registros")

    def _buscar_sem_dedup(self, consulta: str, k_max: int = 10) -> list[str]:
        """
        Executa a busca retornando IDs brutos sem deduplicação.
        A deduplicação é uma funcionalidade de UX — para avaliação de
        recuperação precisamos dos IDs originais.
        """
        from preprocessamento import limpar_texto
        from sklearn.metrics.pairwise import cosine_similarity

        texto_limpo = limpar_texto(consulta, remover_stopwords=True)
        vetor = self._banco._backend.transformar([texto_limpo])
        scores = cosine_similarity(vetor, self._banco._vetores)[0]

        # Retorna top k_max índices ordenados por score decrescente
        indices = np.argsort(scores)[::-1][:k_max]
        return [self._registros[i]["id"] for i in indices]

    def avaliar(self, ks: list[int] = [1, 3, 5]) -> dict:
        """
        Executa todas as consultas de teste e retorna resultados agregados.

        Returns:
            Dicionário com resultados por consulta e métricas agregadas.
        """
        resultados = []

        for ct in CONSULTAS_TESTE:
            gabarito    = construir_gabarito(self._registros, ct)
            recuperados = self._buscar_sem_dedup(ct["consulta"], k_max=max(ks))

            resultado = {
                "id":        ct["id"],
                "tipo":      ct["tipo"],
                "consulta":  ct["consulta"],
                "gabarito":  gabarito,
                "recuperados": recuperados,
                "n_relevantes": len(gabarito),
                "rr":        reciprocal_rank(recuperados, gabarito),
                "ap":        average_precision(recuperados, gabarito),
            }

            for k in ks:
                resultado[f"p@{k}"] = precision_at_k(recuperados, gabarito, k)
                resultado[f"r@{k}"] = recall_at_k(recuperados, gabarito, k)

            resultados.append(resultado)

            log.info(
                f"{ct['id']} [{ct['tipo']:16s}] "
                f"gabarito={len(gabarito):2d} | "
                f"P@1={resultado['p@1']:.2f} P@3={resultado['p@3']:.2f} P@5={resultado['p@5']:.2f} | "
                f"R@1={resultado['r@1']:.2f} R@3={resultado['r@3']:.2f} R@5={resultado['r@5']:.2f} | "
                f"RR={resultado['rr']:.2f}"
            )

        return {
            "por_consulta": resultados,
            "ks": ks,
            "agregado": self._agregar(resultados, ks),
            "por_tipo":  self._agregar_por_tipo(resultados, ks),
        }

    def _agregar(self, resultados: list[dict], ks: list[int]) -> dict:
        """Calcula médias globais de todas as consultas."""
        n = len(resultados)
        if n == 0:
            return {}

        agg = {
            "n_consultas": n,
            "mrr": round(sum(r["rr"] for r in resultados) / n, 4),
            "map": round(sum(r["ap"] for r in resultados) / n, 4),
        }
        for k in ks:
            agg[f"mean_p@{k}"] = round(sum(r[f"p@{k}"] for r in resultados) / n, 4)
            agg[f"mean_r@{k}"] = round(sum(r[f"r@{k}"] for r in resultados) / n, 4)

        return agg

    def _agregar_por_tipo(self, resultados: list[dict], ks: list[int]) -> dict:
        """Agrupa e calcula médias por tipo de falha."""
        grupos = defaultdict(list)
        for r in resultados:
            grupos[r["tipo"]].append(r)

        por_tipo = {}
        for tipo, grupo in sorted(grupos.items()):
            por_tipo[tipo] = self._agregar(grupo, ks)
            por_tipo[tipo]["n_consultas"] = len(grupo)

        return por_tipo


# ─────────────────────────────────────────────────────────────────────────────
# Exportação Excel
# ─────────────────────────────────────────────────────────────────────────────

def exportar_excel(resultado: dict, caminho: str) -> None:
    """
    Gera relatório Excel com 4 abas:
        1. Resumo          — métricas agregadas + gráfico de barras
        2. Por_Tipo        — breakdown por categoria de falha
        3. Por_Consulta    — tabela detalhada de cada consulta
        4. Metodologia     — explicação das métricas para o TCC
    """
    from openpyxl import Workbook
    from openpyxl.styles import (Font, PatternFill, Alignment, Border, Side,
                                  PatternFill)
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.series import DataPoint
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ks = resultado["ks"]
    agg = resultado["agregado"]
    por_tipo = resultado["por_tipo"]
    por_consulta = resultado["por_consulta"]

    # Estilos
    COR_HDR  = "1F3864"; COR_SUB = "2E75B6"; COR_ALT = "EBF0FA"
    COR_VERDE = "E2F0CB"; COR_AMAR = "FFF2CC"; COR_VERD2 = "375623"

    def bstyle():
        s = Side(style="thin", color="BFBFBF")
        return Border(left=s, right=s, top=s, bottom=s)

    def hdr(ws, row, col, val, bg=COR_HDR, txt="FFFFFF", sz=10, bold=True, wrap=False):
        c = ws.cell(row=row, column=col, value=val)
        c.font = Font(name="Arial", bold=bold, color=txt, size=sz)
        c.fill = PatternFill("solid", start_color=bg)
        c.alignment = Alignment(horizontal="center", vertical="center",
                                 wrap_text=wrap)
        c.border = bstyle()
        return c

    def cel(ws, row, col, val, bg="FFFFFF", fmt=None, bold=False, align="left"):
        c = ws.cell(row=row, column=col, value=val)
        c.font = Font(name="Arial", size=9, bold=bold)
        c.fill = PatternFill("solid", start_color=bg)
        c.alignment = Alignment(horizontal=align, vertical="center")
        c.border = bstyle()
        if fmt:
            c.number_format = fmt
        return c

    def pct_cor(val):
        if val >= 0.7: return COR_VERDE
        if val >= 0.4: return COR_AMAR
        return "FFE0E0"

    # ── ABA 1: RESUMO ─────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Resumo"
    ws1.sheet_view.showGridLines = False

    ws1.merge_cells("A1:H1")
    t = ws1["A1"]
    t.value = "AVALIAÇÃO DO SISTEMA RAG — ASSISTENTE DE MANUTENÇÃO INDUSTRIAL"
    t.font = Font(name="Arial", bold=True, size=14, color="FFFFFF")
    t.fill = PatternFill("solid", start_color=COR_HDR)
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 32

    ws1.merge_cells("A2:H2")
    t2 = ws1["A2"]
    t2.value = f"Métricas: Precision@K, Recall@K, MRR, MAP  |  Backend: TF-IDF  |  Consultas: {agg['n_consultas']}  |  Base: 50 registros"
    t2.font = Font(name="Arial", size=10, color="FFFFFF", italic=True)
    t2.fill = PatternFill("solid", start_color=COR_SUB)
    t2.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[2].height = 20

    # Tabela de métricas globais
    metricas_cols = ["Métrica", "K=1", "K=3", "K=5"]
    for i, h in enumerate(metricas_cols, 1):
        hdr(ws1, 4, i, h)
        ws1.column_dimensions[get_column_letter(i)].width = 18

    dados_metricas = [
        ("Precision@K",
         agg["mean_p@1"], agg["mean_p@3"], agg["mean_p@5"]),
        ("Recall@K",
         agg["mean_r@1"], agg["mean_r@3"], agg["mean_r@5"]),
    ]
    for ri, (nome, v1, v3, v5) in enumerate(dados_metricas, 5):
        bg = "F2F2F2" if ri % 2 == 0 else "FFFFFF"
        cel(ws1, ri, 1, nome, bg, bold=True)
        for ci, v in enumerate([v1, v3, v5], 2):
            c = cel(ws1, ri, ci, v, pct_cor(v), "0.0%", align="center")

    # MRR e MAP
    cel(ws1, 7, 1, "MRR (Mean Reciprocal Rank)", "F2F2F2", bold=True)
    cel(ws1, 7, 2, agg["mrr"], pct_cor(agg["mrr"]), "0.0%", align="center")
    cel(ws1, 7, 3, "—", "F2F2F2", align="center")
    cel(ws1, 7, 4, "—", "F2F2F2", align="center")

    cel(ws1, 8, 1, "MAP (Mean Average Precision)", "FFFFFF", bold=True)
    cel(ws1, 8, 2, agg["map"], pct_cor(agg["map"]), "0.0%", align="center")
    cel(ws1, 8, 3, "—", "FFFFFF", align="center")
    cel(ws1, 8, 4, "—", "FFFFFF", align="center")

    # Gráfico de barras — Precision e Recall por K
    chart_data_row = 11
    ws1.cell(row=chart_data_row, column=1, value="K")
    ws1.cell(row=chart_data_row, column=2, value="Precision@K")
    ws1.cell(row=chart_data_row, column=3, value="Recall@K")
    for i, k in enumerate(ks, 1):
        ws1.cell(row=chart_data_row + i, column=1, value=f"K={k}")
        ws1.cell(row=chart_data_row + i, column=2, value=agg[f"mean_p@{k}"])
        ws1.cell(row=chart_data_row + i, column=3, value=agg[f"mean_r@{k}"])

    chart = BarChart()
    chart.type = "col"
    chart.grouping = "clustered"
    chart.title = "Precision@K vs Recall@K"
    chart.y_axis.title = "Score"
    chart.x_axis.title = "K (número de resultados)"
    chart.y_axis.numFmt = "0%"
    chart.y_axis.scaling.min = 0
    chart.y_axis.scaling.max = 1

    data_ref = Reference(ws1,
                         min_col=2, max_col=3,
                         min_row=chart_data_row,
                         max_row=chart_data_row + len(ks))
    cats_ref = Reference(ws1,
                         min_col=1,
                         min_row=chart_data_row + 1,
                         max_row=chart_data_row + len(ks))
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.series[0].graphicalProperties.solidFill = "1F3864"
    chart.series[1].graphicalProperties.solidFill = "2E75B6"
    chart.width = 16; chart.height = 10
    ws1.add_chart(chart, "F4")

    # ── ABA 2: POR TIPO ───────────────────────────────────────────────────
    ws2 = wb.create_sheet("Por_Tipo")
    ws2.sheet_view.showGridLines = False
    ws2.merge_cells("A1:H1")
    t = ws2["A1"]
    t.value = "MÉTRICAS POR TIPO DE FALHA"
    t.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    t.fill = PatternFill("solid", start_color=COR_HDR)
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 28

    cols2 = ["Tipo de Falha", "Consultas", "P@1", "P@3", "P@5",
             "R@1", "R@3", "R@5", "MRR"]
    widths2 = [22, 10, 10, 10, 10, 10, 10, 10, 10]
    for i, (h, w) in enumerate(zip(cols2, widths2), 1):
        hdr(ws2, 2, i, h)
        ws2.column_dimensions[get_column_letter(i)].width = w

    for ri, (tipo, m) in enumerate(por_tipo.items(), 3):
        bg = "F2F2F2" if ri % 2 == 0 else "FFFFFF"
        cel(ws2, ri, 1, tipo, bg, bold=True)
        cel(ws2, ri, 2, m["n_consultas"], bg, align="center")
        for ci, chave in enumerate(["mean_p@1","mean_p@3","mean_p@5",
                                    "mean_r@1","mean_r@3","mean_r@5","mrr"], 3):
            v = m.get(chave, 0)
            cel(ws2, ri, ci, v, pct_cor(v), "0.0%", align="center")

    # Linha de média geral
    row_med = 3 + len(por_tipo)
    hdr(ws2, row_med, 1, "MÉDIA GERAL", COR_VERD2)
    cel(ws2, row_med, 2, agg["n_consultas"], COR_VERDE, align="center", bold=True)
    for ci, chave in enumerate(["mean_p@1","mean_p@3","mean_p@5",
                                 "mean_r@1","mean_r@3","mean_r@5","mrr"], 3):
        v = agg.get(chave, agg.get("mrr"))
        if ci == 9: v = agg["mrr"]
        cel(ws2, row_med, ci, v, COR_VERDE, "0.0%", bold=True, align="center")

    # ── ABA 3: POR CONSULTA ───────────────────────────────────────────────
    ws3 = wb.create_sheet("Por_Consulta")
    ws3.sheet_view.showGridLines = False
    ws3.merge_cells("A1:L1")
    t = ws3["A1"]
    t.value = "DETALHAMENTO POR CONSULTA DE TESTE"
    t.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    t.fill = PatternFill("solid", start_color=COR_HDR)
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws3.row_dimensions[1].height = 28

    cols3 = ["ID", "Tipo", "Consulta", "Gabarito",
             "P@1", "P@3", "P@5", "R@1", "R@3", "R@5", "RR", "AP"]
    widths3 = [6, 16, 52, 10, 7, 7, 7, 7, 7, 7, 7, 7]
    for i, (h, w) in enumerate(zip(cols3, widths3), 1):
        hdr(ws3, 2, i, h, wrap=True)
        ws3.column_dimensions[get_column_letter(i)].width = w

    for ri, r in enumerate(por_consulta, 3):
        bg = "F2F2F2" if ri % 2 == 0 else "FFFFFF"
        cel(ws3, ri, 1,  r["id"],       bg, bold=True, align="center")
        cel(ws3, ri, 2,  r["tipo"],     bg)
        cel(ws3, ri, 3,  r["consulta"], bg)
        cel(ws3, ri, 4,  r["n_relevantes"], bg, align="center")
        for ci, chave in enumerate(["p@1","p@3","p@5","r@1","r@3","r@5","rr","ap"], 5):
            v = r[chave]
            cel(ws3, ri, ci, v, pct_cor(v), "0.0%", align="center")
        ws3.row_dimensions[ri].height = 28

    ws3.freeze_panes = "A3"

    # ── ABA 4: METODOLOGIA ────────────────────────────────────────────────
    ws4 = wb.create_sheet("Metodologia")
    ws4.sheet_view.showGridLines = False
    ws4.column_dimensions["A"].width = 22
    ws4.column_dimensions["B"].width = 72

    ws4.merge_cells("A1:B1")
    t = ws4["A1"]
    t.value = "METODOLOGIA DE AVALIAÇÃO — REFERÊNCIA PARA O TCC"
    t.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    t.fill = PatternFill("solid", start_color=COR_HDR)
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws4.row_dimensions[1].height = 28

    linhas = [
        ("Precision@K",
         "Fração dos K resultados retornados que são relevantes. "
         "P@K = |relevantes ∩ top-K| / K. "
         "Penaliza resultados irrelevantes no topo da lista."),
        ("Recall@K",
         "Fração dos casos relevantes recuperados nos primeiros K resultados. "
         "R@K = |relevantes ∩ top-K| / |relevantes|. "
         "Mede a cobertura do sistema."),
        ("MRR",
         "Mean Reciprocal Rank. Média de 1/posição do primeiro resultado relevante. "
         "MRR=1.0 → sempre acerta na primeira posição. "
         "MRR=0.5 → primeiro relevante está na posição 2 em média."),
        ("MAP",
         "Mean Average Precision. Média das Average Precisions de todas as consultas. "
         "Considera a ordem dos resultados — acertos no topo valem mais."),
        ("Gabarito automático",
         "Relevância definida por: tipo_falha = tipo da consulta E "
         "causa_raiz contém pelo menos uma palavra-chave da consulta. "
         "Padrão para avaliação sem anotação manual (Manning et al., 2008)."),
        ("Backend avaliado",
         "TF-IDF (Term Frequency-Inverse Document Frequency) — baseline. "
         "Para resultados com SBERT, instale sentence-transformers e "
         "regenere o índice com --backend sbert."),
        ("Referência",
         "MANNING, C. D.; RAGHAVAN, P.; SCHÜTZE, H. Introduction to Information "
         "Retrieval. Cambridge: Cambridge University Press, 2008. Cap. 8."),
    ]

    for ri, (termo, desc) in enumerate(linhas, 2):
        bg = "F2F2F2" if ri % 2 == 0 else "FFFFFF"
        c1 = ws4.cell(row=ri, column=1, value=termo)
        c1.font = Font(name="Arial", bold=True, size=10, color=COR_HDR)
        c1.fill = PatternFill("solid", start_color=bg)
        c1.alignment = Alignment(vertical="top", wrap_text=True)
        c1.border = bstyle()

        c2 = ws4.cell(row=ri, column=2, value=desc)
        c2.font = Font(name="Arial", size=10)
        c2.fill = PatternFill("solid", start_color=bg)
        c2.alignment = Alignment(vertical="top", wrap_text=True)
        c2.border = bstyle()
        ws4.row_dimensions[ri].height = 48

    wb.save(caminho)
    log.info(f"Relatório salvo em: {caminho}")


# ─────────────────────────────────────────────────────────────────────────────
# Saída no terminal
# ─────────────────────────────────────────────────────────────────────────────

def imprimir_resumo(resultado: dict) -> None:
    agg = resultado["agregado"]
    ks  = resultado["ks"]

    print(f"\n{'═'*68}")
    print("  AVALIAÇÃO — ASSISTENTE DE MANUTENÇÃO INDUSTRIAL")
    print(f"  {agg['n_consultas']} consultas de teste  |  Backend: TF-IDF")
    print(f"{'═'*68}")
    print(f"  {'Métrica':<20} {'K=1':>8} {'K=3':>8} {'K=5':>8}")
    print(f"  {'─'*44}")
    for met, chave in [("Precision@K", "mean_p@{}"), ("Recall@K", "mean_r@{}")]:
        vals = [f"{agg[chave.format(k)]:.1%}".rjust(8) for k in ks]
        print(f"  {met:<20} {''.join(vals)}")
    print(f"  {'─'*44}")
    print(f"  {'MRR':<20} {agg['mrr']:.1%}")
    print(f"  {'MAP':<20} {agg['map']:.1%}")
    print(f"{'═'*68}")

    print(f"\n  BREAKDOWN POR TIPO DE FALHA (Precision@5 | Recall@5)")
    print(f"  {'─'*52}")
    for tipo, m in resultado["por_tipo"].items():
        p5 = m.get("mean_p@5", 0)
        r5 = m.get("mean_r@5", 0)
        bar_p = "█" * int(p5 * 20) + "░" * (20 - int(p5 * 20))
        print(f"  {tipo:<18} P@5: {p5:.1%} [{bar_p}]  R@5: {r5:.1%}")
    print(f"{'═'*68}\n")


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Avaliação quantitativa do sistema RAG de manutenção."
    )
    parser.add_argument("--dir", default="dados/embeddings",
                        help="Diretório do índice vetorial")
    parser.add_argument("--saida", default="resultados_avaliacao.xlsx",
                        help="Caminho do relatório Excel de saída")
    args = parser.parse_args()

    avaliador = Avaliador(dir_embeddings=args.dir)
    avaliador.inicializar()

    resultado = avaliador.avaliar(ks=[1, 3, 5])
    imprimir_resumo(resultado)
    exportar_excel(resultado, args.saida)

    print(f"  Relatório Excel salvo em: {args.saida}")
