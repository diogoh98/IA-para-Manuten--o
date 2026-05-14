"""
gestor.py
=========
Módulo de gestão de manutenção do Assistente de Manutenção Industrial.

Funcionalidades:
    - Relatório Semanal: máquinas que quebraram, tempo parado, causas
    - Relatório Mensal: KPIs completos, técnico destaque, MTBF por equipamento
    - Exportação simultânea em Excel (.xlsx) + PDF (.pdf)
    - Agendamento configurável (dia da semana + dia do mês)
"""

import io
import json
import logging
from datetime import datetime, timedelta, date
from collections import defaultdict
from pathlib import Path

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Extração de dados do banco
# ─────────────────────────────────────────────────────────────────────────────

def carregar_registros(dir_embeddings: str = "dados/embeddings") -> list[dict]:
    """Lê metadados.json do índice vetorial."""
    p = Path(dir_embeddings) / "metadados.json"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def filtrar_periodo(registros: list[dict], inicio: date, fim: date) -> list[dict]:
    """Filtra registros pelo campo 'data' dentro do intervalo [inicio, fim]."""
    resultado = []
    for r in registros:
        raw = str(r.get("data", "") or "")
        try:
            d = datetime.strptime(raw[:10], "%Y-%m-%d").date()
            if inicio <= d <= fim:
                resultado.append(r)
        except ValueError:
            pass
    return resultado


def periodo_semanal(dia_ref: date | None = None) -> tuple[date, date]:
    """Retorna (segunda, domingo) da semana que contém dia_ref."""
    if dia_ref is None:
        dia_ref = date.today()
    segunda = dia_ref - timedelta(days=dia_ref.weekday())
    domingo = segunda + timedelta(days=6)
    return segunda, domingo


def periodo_mensal(ano: int, mes: int) -> tuple[date, date]:
    """Retorna (primeiro_dia, último_dia) do mês."""
    import calendar
    primeiro = date(ano, mes, 1)
    ultimo   = date(ano, mes, calendar.monthrange(ano, mes)[1])
    return primeiro, ultimo


# ─────────────────────────────────────────────────────────────────────────────
# KPIs
# ─────────────────────────────────────────────────────────────────────────────

def calcular_kpis(registros: list[dict], horas_periodo: float = 720.0) -> dict:
    """
    Calcula os KPIs a partir de uma lista de registros filtrados.

    Args:
        registros:     Lista de registros do período.
        horas_periodo: Total de horas do período (padrão 720h = ~30 dias).
                       Usado para calcular disponibilidade.

    Returns:
        Dicionário com todos os indicadores calculados, incluindo
        disponibilidade por equipamento e totais globais.
    """
    if not registros:
        return {
            "total_os": 0, "total_horas_parada": 0,
            "por_equipamento": {}, "por_tipo": {}, "por_tecnico": {},
            "por_severidade": {}, "causas": [], "mtbf": {},
            "disponibilidade_media": 100.0,
            "tecnico_top": "—", "equip_top": "—",
        }

    total_horas = 0.0
    por_equip   = defaultdict(lambda: {"os": 0, "horas": 0.0, "datas": [], "tipos": []})
    por_tipo    = defaultdict(lambda: {"os": 0, "horas": 0.0})
    por_tecnico = defaultdict(lambda: {"os": 0, "horas": 0.0})
    por_sev     = defaultdict(int)
    causas      = []

    for r in registros:
        try:
            horas = float(str(r.get("tempo_parado", 0) or 0))
        except (ValueError, TypeError):
            horas = 0.0

        total_horas += horas
        equip  = r.get("equipamento", "Desconhecido")
        tipo   = r.get("tipo_falha",  "Outros")
        tec    = r.get("tecnico",     "Desconhecido")
        sev    = r.get("severidade",  "Baixa")
        causa  = r.get("causa_raiz",  "")
        data   = str(r.get("data", "") or "")

        por_equip[equip]["os"]    += 1
        por_equip[equip]["horas"] += horas
        por_equip[equip]["tipos"].append(tipo)
        if data:
            por_equip[equip]["datas"].append(data)

        por_tipo[tipo]["os"]    += 1
        por_tipo[tipo]["horas"] += horas

        por_tecnico[tec]["os"]    += 1
        por_tecnico[tec]["horas"] += horas

        por_sev[sev] += 1

        if causa:
            causas.append(causa)

    # ── MTBF por equipamento ──────────────────────────────────────────────
    mtbf = {}
    for equip, dados in por_equip.items():
        if len(dados["datas"]) >= 2:
            datas_ord = sorted(dados["datas"])
            try:
                d0 = datetime.strptime(datas_ord[0][:10],  "%Y-%m-%d")
                d1 = datetime.strptime(datas_ord[-1][:10], "%Y-%m-%d")
                dias_total = (d1 - d0).days
                mtbf[equip] = round(dias_total / dados["os"], 1) if dados["os"] > 0 else 0
            except ValueError:
                mtbf[equip] = 0
        else:
            mtbf[equip] = 0

    # ── Disponibilidade por equipamento (ISO 22400) ───────────────────────
    # Disponibilidade = (horas_periodo - horas_parado) / horas_periodo × 100
    # Cada equipamento divide as horas de parada pelo total do período.
    n_equips = len(por_equip) or 1
    horas_por_equip = horas_periodo  # cada equipamento tem o período completo disponível
    disponibilidade = {}
    for equip, dados in por_equip.items():
        h_parado = dados["horas"]
        disp = max(0.0, (horas_por_equip - h_parado) / horas_por_equip * 100)
        disponibilidade[equip] = round(disp, 1)

    disp_media = round(sum(disponibilidade.values()) / n_equips, 1) \
                 if disponibilidade else 100.0

    tecnico_top = max(por_tecnico.items(), key=lambda x: x[1]["os"])[0] \
                  if por_tecnico else "—"
    equip_top   = max(por_equip.items(), key=lambda x: x[1]["os"])[0] \
                  if por_equip else "—"

    return {
        "total_os":              len(registros),
        "total_horas_parada":    round(total_horas, 1),
        "por_equipamento":       dict(por_equip),
        "por_tipo":              dict(por_tipo),
        "por_tecnico":           dict(por_tecnico),
        "por_severidade":        dict(por_sev),
        "causas":                causas,
        "mtbf":                  mtbf,
        "disponibilidade":       disponibilidade,
        "disponibilidade_media": disp_media,
        "horas_periodo":         horas_periodo,
        "tecnico_top":           tecnico_top,
        "equip_top":             equip_top,
    }


def calcular_alertas(registros: list[dict],
                     limite_falhas: int = 3,
                     limite_dias: int = 30,
                     limite_queda_mtbf: float = 0.30) -> list[dict]:
    """
    Identifica equipamentos críticos que ultrapassaram limiares configuráveis.

    Critérios de alerta (cada um gera um alerta independente):
        1. Mais de `limite_falhas` OS em `limite_dias` dias
        2. Disponibilidade abaixo de 95% no período
        3. MTBF caindo mais de `limite_queda_mtbf` (30%) vs média histórica

    Args:
        registros:         Todos os registros do banco (sem filtro de período).
        limite_falhas:     Número máximo de falhas aceitável no período.
        limite_dias:       Janela de tempo em dias para contar falhas.
        limite_queda_mtbf: Queda percentual do MTBF que dispara alerta.

    Returns:
        Lista de dicionários com os alertas gerados, ordenados por severidade.
    """
    alertas = []
    hoje = date.today()
    janela = hoje - timedelta(days=limite_dias)

    # Agrupa por equipamento
    por_equip = defaultdict(list)
    for r in registros:
        raw = str(r.get("data", "") or "")
        try:
            d = datetime.strptime(raw[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        por_equip[r.get("equipamento", "Desconhecido")].append((d, r))

    for equip, ocorrencias in por_equip.items():
        ocorrencias_ord = sorted(ocorrencias, key=lambda x: x[0])
        datas_todas    = [o[0] for o in ocorrencias_ord]

        # ── Alerta 1: muitas falhas na janela recente ─────────────────────
        recentes = [d for d in datas_todas if d >= janela]
        if len(recentes) >= limite_falhas:
            alertas.append({
                "equipamento": equip,
                "nivel":       "CRÍTICO" if len(recentes) >= limite_falhas * 1.5 else "ATENÇÃO",
                "tipo":        "Alta frequência de falhas",
                "descricao":   f"{len(recentes)} falhas nos últimos {limite_dias} dias "
                               f"(limite: {limite_falhas})",
                "valor":       len(recentes),
                "ultima_data": str(max(recentes)),
            })

        # ── Alerta 2: disponibilidade baixa (últimos 30 dias) ─────────────
        horas_paradas_recentes = sum(
            float(str(r.get("tempo_parado", 0) or 0))
            for d, r in ocorrencias if d >= janela
        )
        horas_periodo = limite_dias * 24
        disp = max(0.0, (horas_periodo - horas_paradas_recentes) / horas_periodo * 100)
        if disp < 95.0:
            alertas.append({
                "equipamento": equip,
                "nivel":       "CRÍTICO" if disp < 90.0 else "ATENÇÃO",
                "tipo":        "Disponibilidade abaixo do limite",
                "descricao":   f"Disponibilidade: {disp:.1f}% "
                               f"({horas_paradas_recentes:.1f}h parado em {limite_dias} dias)",
                "valor":       round(disp, 1),
                "ultima_data": str(max(recentes)) if recentes else "—",
            })

        # ── Alerta 3: MTBF caindo (compara primeira e segunda metade) ──────
        if len(datas_todas) >= 4:
            meio = len(datas_todas) // 2
            datas_ant = datas_todas[:meio]
            datas_rec = datas_todas[meio:]

            def _mtbf_dias(datas):
                if len(datas) < 2: return None
                delta = (max(datas) - min(datas)).days
                return delta / len(datas) if len(datas) > 0 else None

            mtbf_ant = _mtbf_dias(datas_ant)
            mtbf_rec = _mtbf_dias(datas_rec)

            if mtbf_ant and mtbf_rec and mtbf_ant > 0:
                queda = (mtbf_ant - mtbf_rec) / mtbf_ant
                if queda >= limite_queda_mtbf:
                    alertas.append({
                        "equipamento": equip,
                        "nivel":       "ATENÇÃO",
                        "tipo":        "MTBF em declínio",
                        "descricao":   f"MTBF caiu {queda*100:.0f}%: "
                                       f"{mtbf_ant:.0f}d → {mtbf_rec:.0f}d "
                                       f"(degradação progressiva detectada)",
                        "valor":       round(queda * 100, 1),
                        "ultima_data": str(max(datas_todas)),
                    })

    # Ordena: CRÍTICO primeiro, depois por equipamento
    alertas.sort(key=lambda x: (0 if x["nivel"] == "CRÍTICO" else 1, x["equipamento"]))
    return alertas


def calcular_comparativo(registros: list[dict],
                         ano_atual: int, mes_atual: int) -> dict:
    """
    Compara KPIs do mês atual com o mês anterior.

    Returns:
        Dicionário com kpis_atual, kpis_anterior e deltas percentuais.
    """
    import calendar as cal_mod

    # Período atual
    ini_at, fim_at = periodo_mensal(ano_atual, mes_atual)

    # Período anterior
    if mes_atual == 1:
        ano_ant, mes_ant = ano_atual - 1, 12
    else:
        ano_ant, mes_ant = ano_atual, mes_atual - 1

    ini_ant, fim_ant = periodo_mensal(ano_ant, mes_ant)

    dias_at  = (fim_at  - ini_at).days  + 1
    dias_ant = (fim_ant - ini_ant).days + 1

    regs_at  = filtrar_periodo(registros, ini_at,  fim_at)
    regs_ant = filtrar_periodo(registros, ini_ant, fim_ant)

    kpis_at  = calcular_kpis(regs_at,  horas_periodo=dias_at  * 24)
    kpis_ant = calcular_kpis(regs_ant, horas_periodo=dias_ant * 24)

    def delta(atual, anterior):
        """Variação percentual entre dois valores."""
        if anterior == 0:
            return None  # Sem base de comparação
        return round((atual - anterior) / anterior * 100, 1)

    return {
        "kpis_atual":    kpis_at,
        "kpis_anterior": kpis_ant,
        "periodo_atual":    f"{ini_at.strftime('%d/%m/%Y')} a {fim_at.strftime('%d/%m/%Y')}",
        "periodo_anterior": f"{ini_ant.strftime('%d/%m/%Y')} a {fim_ant.strftime('%d/%m/%Y')}",
        "nome_mes_atual":    ini_at.strftime("%B/%Y"),
        "nome_mes_anterior": ini_ant.strftime("%B/%Y"),
        "deltas": {
            "total_os":           delta(kpis_at["total_os"],           kpis_ant["total_os"]),
            "total_horas_parada": delta(kpis_at["total_horas_parada"], kpis_ant["total_horas_parada"]),
            "disponibilidade":    delta(kpis_at["disponibilidade_media"], kpis_ant["disponibilidade_media"]),
        },
    }


def exportar_base_completa(registros: list[dict]) -> bytes:
    """
    Exporta todos os registros do banco em um Excel formatado.

    Inclui todas as OS sem filtro de período, com formatação condicional
    por severidade e ordenação por data decrescente.

    Returns:
        Bytes do arquivo .xlsx completo.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Base Completa"
    ws.sheet_view.showGridLines = False

    AZUL  = "1F3864"; AZUL_M = "2E75B6"; CINZA = "F2F2F2"
    VERM  = "FFE0E0"; AMAR   = "FFF2CC"; VERD  = "E2F0CB"; BRAN = "FFFFFF"

    def brd():
        s = Side(style="thin", color="BFBFBF")
        return Border(left=s, right=s, top=s, bottom=s)

    # Cabeçalho principal
    ws.merge_cells("A1:O1")
    c = ws["A1"]
    c.value = f"BASE COMPLETA — ASSISTENTE DE MANUTENÇÃO INDUSTRIAL  |  {len(registros)} registros  |  Exportado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    c.font = Font(name="Arial", bold=True, size=11, color="FFFFFF")
    c.fill = PatternFill("solid", start_color=AZUL)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24

    # Headers das colunas
    headers = ["ID", "Data", "Equipamento", "Tag", "Setor", "Tipo Falha",
               "Severidade", "Sintoma", "Descrição", "Causa Raiz",
               "Solução", "Peças", "Tempo (h)", "Técnico", "Status"]
    widths  = [14, 12, 22, 10, 14, 14, 12, 30, 30, 35, 35, 25, 10, 18, 12]

    for i, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(row=2, column=i, value=h)
        c.font = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        c.fill = PatternFill("solid", start_color=AZUL_M)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = brd()
        ws.column_dimensions[get_column_letter(i)].width = w

    # Dados ordenados por data decrescente
    regs_ord = sorted(registros, key=lambda x: str(x.get("data", "")), reverse=True)

    campos = ["id", "data", "equipamento", "tag", "setor", "tipo_falha",
              "severidade", "sintoma", "descricao", "causa_raiz",
              "solucao", "pecas", "tempo_parado", "tecnico", "status"]

    for ri, r in enumerate(regs_ord, 3):
        sev = r.get("severidade", "")
        bg  = VERM if sev == "Alta" else (AMAR if sev == "Média" else (VERD if sev == "Baixa" else BRAN))
        bg  = CINZA if ri % 2 == 0 and sev not in ("Alta", "Média", "Baixa") else bg

        for ci, campo in enumerate(campos, 1):
            val = r.get(campo, "")
            if val is None: val = ""
            c = ws.cell(row=ri, column=ci, value=str(val))
            c.font = Font(name="Arial", size=8)
            c.fill = PatternFill("solid", start_color=bg)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = brd()
        ws.row_dimensions[ri].height = 32

    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:O{2 + len(regs_ord)}"

    # Aba de resumo rápido
    ws2 = wb.create_sheet("Resumo Rápido")
    ws2.sheet_view.showGridLines = False
    from collections import Counter

    resumo = [
        ("Total de registros", len(registros)),
        ("Equipamentos únicos", len(set(r.get("equipamento","") for r in registros))),
        ("Técnicos registrados", len(set(r.get("tecnico","") for r in registros))),
        ("Tipos de falha", len(set(r.get("tipo_falha","") for r in registros))),
        ("Total horas parada", sum(float(str(r.get("tempo_parado",0) or 0)) for r in registros)),
        ("Severidade Alta", sum(1 for r in registros if r.get("severidade","") == "Alta")),
        ("Severidade Média", sum(1 for r in registros if r.get("severidade","") == "Média")),
        ("Severidade Baixa", sum(1 for r in registros if r.get("severidade","") == "Baixa")),
    ]

    ws2.merge_cells("A1:B1")
    h = ws2["A1"]
    h.value = "RESUMO DA BASE DE DADOS"
    h.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    h.fill = PatternFill("solid", start_color=AZUL)
    h.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 26
    ws2.column_dimensions["A"].width = 30
    ws2.column_dimensions["B"].width = 20

    for ri, (label, valor) in enumerate(resumo, 2):
        bg = CINZA if ri % 2 == 0 else BRAN
        c1 = ws2.cell(row=ri, column=1, value=label)
        c1.font = Font(name="Arial", bold=True, size=10)
        c1.fill = PatternFill("solid", start_color=bg)
        c1.border = brd()
        c2 = ws2.cell(row=ri, column=2, value=round(valor, 1) if isinstance(valor, float) else valor)
        c2.font = Font(name="Arial", size=10, bold=True, color=AZUL_M)
        c2.fill = PatternFill("solid", start_color=bg)
        c2.alignment = Alignment(horizontal="center")
        c2.border = brd()

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# Gerador Excel
# ─────────────────────────────────────────────────────────────────────────────

def gerar_excel(kpis: dict, titulo: str, periodo_str: str, tipo: str) -> bytes:
    """
    Gera relatório Excel em memória e retorna os bytes.

    Args:
        kpis:        Dicionário de KPIs calculados.
        titulo:      Título do relatório ("Relatório Semanal" etc.)
        periodo_str: Período formatado ("01/01/2026 a 07/01/2026")
        tipo:        "semanal" ou "mensal"

    Returns:
        Bytes do arquivo .xlsx
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.chart import BarChart, Reference
    from openpyxl.utils import get_column_letter

    wb = Workbook()

    AZUL   = "1F3864"; AZUL_M = "2E75B6"; CINZA = "F2F2F2"
    VERDE  = "E2F0CB"; AMAR   = "FFF2CC"; VERM  = "FFE0E0"
    BRANCO = "FFFFFF"

    def brd():
        s = Side(style="thin", color="BFBFBF")
        return Border(left=s, right=s, top=s, bottom=s)

    def hdr(ws, row, col, val, bg=AZUL, txt="FFFFFF", bold=True, sz=10, wrap=False, align="center"):
        c = ws.cell(row=row, column=col, value=val)
        c.font = Font(name="Arial", bold=bold, color=txt, size=sz)
        c.fill = PatternFill("solid", start_color=bg)
        c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
        c.border = brd()
        return c

    def cel(ws, row, col, val, bg=BRANCO, fmt=None, bold=False, align="left", txt="000000"):
        c = ws.cell(row=row, column=col, value=val)
        c.font = Font(name="Arial", size=9, bold=bold, color=txt)
        c.fill = PatternFill("solid", start_color=bg)
        c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
        c.border = brd()
        if fmt:
            c.number_format = fmt
        return c

    def kpi_box(ws, row, col, label, valor, unidade="", bg=AZUL_M):
        ws.merge_cells(start_row=row, start_column=col, end_row=row,   end_column=col+1)
        ws.merge_cells(start_row=row+1, start_column=col, end_row=row+1, end_column=col+1)
        c1 = ws.cell(row=row, column=col, value=label)
        c1.font = Font(name="Arial", bold=True, size=9, color="FFFFFF")
        c1.fill = PatternFill("solid", start_color=bg)
        c1.alignment = Alignment(horizontal="center", vertical="center")
        c1.border = brd()
        c2 = ws.cell(row=row+1, column=col, value=f"{valor} {unidade}".strip())
        c2.font = Font(name="Arial", bold=True, size=14, color=bg)
        c2.fill = PatternFill("solid", start_color="F0F4FF")
        c2.alignment = Alignment(horizontal="center", vertical="center")
        c2.border = brd()

    # ── ABA 1: RESUMO ─────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Resumo"
    ws1.sheet_view.showGridLines = False

    # Cabeçalho
    ws1.merge_cells("A1:H1")
    c = ws1["A1"]
    c.value = titulo.upper()
    c.font = Font(name="Arial", bold=True, size=14, color="FFFFFF")
    c.fill = PatternFill("solid", start_color=AZUL)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 30

    ws1.merge_cells("A2:H2")
    c2 = ws1["A2"]
    c2.value = f"Período: {periodo_str}  |  Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    c2.font = Font(name="Arial", size=10, color="FFFFFF", italic=True)
    c2.fill = PatternFill("solid", start_color=AZUL_M)
    c2.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[2].height = 20

    # KPI boxes
    ws1.row_dimensions[4].height = 22
    ws1.row_dimensions[5].height = 30
    kpi_box(ws1, 4, 1, "Total de OS",        kpis["total_os"])
    kpi_box(ws1, 4, 3, "Horas de Parada",    kpis["total_horas_parada"], "h")
    kpi_box(ws1, 4, 5, "Equipamentos afet.",  len(kpis["por_equipamento"]))
    kpi_box(ws1, 4, 7, "Tipos de Falha",     len(kpis["por_tipo"]))
    for col in range(1, 9):
        ws1.column_dimensions[get_column_letter(col)].width = 14

    # Equipamentos
    ws1.cell(row=7, column=1, value="EQUIPAMENTOS").font = Font(name="Arial", bold=True, size=11, color=AZUL)
    ws1.row_dimensions[7].height = 20
    for i, h in enumerate(["Equipamento", "Nº OS", "Horas Parada", "Tipo Falha Freq.", "MTBF (dias)"], 1):
        hdr(ws1, 8, i, h)
    equips = sorted(kpis["por_equipamento"].items(), key=lambda x: x[1]["os"], reverse=True)
    for ri, (equip, dados) in enumerate(equips, 9):
        bg = CINZA if ri % 2 == 0 else BRANCO
        tipo_freq = max(set(dados["tipos"]), key=dados["tipos"].count) if dados["tipos"] else "—"
        mtbf_val  = kpis["mtbf"].get(equip, 0)
        cel(ws1, ri, 1, equip,          bg, bold=True)
        cel(ws1, ri, 2, dados["os"],    bg, align="center")
        cel(ws1, ri, 3, f"{dados['horas']:.1f}h", bg, align="center")
        cel(ws1, ri, 4, tipo_freq,      bg, align="center")
        cel(ws1, ri, 5, f"{mtbf_val}d" if mtbf_val else "—", bg, align="center")

    # Gráfico de barras — OS por equipamento
    if equips:
        chart_row = 8
        data_col  = 10
        ws1.cell(row=chart_row, column=data_col, value="Equipamento")
        ws1.cell(row=chart_row, column=data_col+1, value="OS")
        for ri, (equip, dados) in enumerate(equips, chart_row+1):
            ws1.cell(row=ri, column=data_col,   value=equip)
            ws1.cell(row=ri, column=data_col+1, value=dados["os"])

        chart = BarChart()
        chart.type = "col"
        chart.title = "Ordens de Serviço por Equipamento"
        chart.y_axis.title = "Quantidade"
        chart.x_axis.title = "Equipamento"
        chart.width = 18; chart.height = 12

        data_ref = Reference(ws1, min_col=data_col+1, max_col=data_col+1,
                             min_row=chart_row, max_row=chart_row+len(equips))
        cats_ref = Reference(ws1, min_col=data_col,
                             min_row=chart_row+1, max_row=chart_row+len(equips))
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        chart.series[0].graphicalProperties.solidFill = AZUL_M
        ws1.add_chart(chart, "A" + str(9 + len(equips) + 2))

    # ── ABA 2: OCORRÊNCIAS DETALHADAS ────────────────────────────────────
    ws2 = wb.create_sheet("Ocorrências")
    ws2.sheet_view.showGridLines = False
    ws2.merge_cells("A1:G1")
    c = ws2["A1"]
    c.value = f"OCORRÊNCIAS DETALHADAS — {periodo_str}"
    c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
    c.fill = PatternFill("solid", start_color=AZUL)
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 26

    cols2 = ["Data", "OS ID", "Equipamento", "Tipo Falha", "Severidade", "Tempo (h)", "Técnico"]
    widths2 = [12, 14, 22, 16, 12, 10, 18]
    for i, (h, w) in enumerate(zip(cols2, widths2), 1):
        hdr(ws2, 2, i, h)
        ws2.column_dimensions[get_column_letter(i)].width = w

    registros_ord = sorted(
        [r for r in kpis.get("_registros_raw", [])],
        key=lambda x: str(x.get("data", "")), reverse=True
    )
    for ri, r in enumerate(registros_ord, 3):
        bg = CINZA if ri % 2 == 0 else BRANCO
        sev = r.get("severidade", "")
        bg_sev = VERM if sev == "Alta" else (AMAR if sev == "Média" else bg)
        try:
            horas = float(str(r.get("tempo_parado", 0) or 0))
        except Exception:
            horas = 0.0
        cel(ws2, ri, 1, str(r.get("data", ""))[:10], bg)
        cel(ws2, ri, 2, r.get("id", ""), bg, bold=True)
        cel(ws2, ri, 3, r.get("equipamento", ""), bg)
        cel(ws2, ri, 4, r.get("tipo_falha", ""), bg)
        cel(ws2, ri, 5, sev, bg_sev, align="center",
            txt="C55A11" if sev == "Alta" else ("7D6608" if sev == "Média" else "000000"))
        cel(ws2, ri, 6, f"{horas:.1f}", bg, align="center")
        cel(ws2, ri, 7, r.get("tecnico", ""), bg)
    ws2.freeze_panes = "A3"

    # ── ABA 3: TÉCNICOS (só no mensal) ───────────────────────────────────
    if tipo == "mensal":
        ws3 = wb.create_sheet("Técnicos")
        ws3.sheet_view.showGridLines = False
        ws3.merge_cells("A1:D1")
        c = ws3["A1"]
        c.value = "DESEMPENHO POR TÉCNICO"
        c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
        c.fill = PatternFill("solid", start_color=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws3.row_dimensions[1].height = 26

        for i, h in enumerate(["Técnico", "OS Realizadas", "Horas Atendidas", "Média h/OS"], 1):
            hdr(ws3, 2, i, h)
            ws3.column_dimensions[get_column_letter(i)].width = 22

        tecs = sorted(kpis["por_tecnico"].items(), key=lambda x: x[1]["os"], reverse=True)
        for ri, (tec, dados) in enumerate(tecs, 3):
            bg = VERDE if ri == 3 else (CINZA if ri % 2 == 0 else BRANCO)
            media = dados["horas"] / dados["os"] if dados["os"] > 0 else 0
            cel(ws3, ri, 1, tec,               bg, bold=(ri == 3))
            cel(ws3, ri, 2, dados["os"],        bg, align="center")
            cel(ws3, ri, 3, f"{dados['horas']:.1f}h", bg, align="center")
            cel(ws3, ri, 4, f"{media:.1f}h",   bg, align="center")

        ws3.cell(row=3, column=1).value = "🏆 " + (tecs[0][0] if tecs else "—")

        # ── ABA 4: CAUSAS ─────────────────────────────────────────────────
        ws4 = wb.create_sheet("Causas")
        ws4.sheet_view.showGridLines = False
        ws4.merge_cells("A1:B1")
        c = ws4["A1"]
        c.value = "CAUSAS RAIZ DO PERÍODO"
        c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
        c.fill = PatternFill("solid", start_color=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws4.row_dimensions[1].height = 26

        hdr(ws4, 2, 1, "Causa Raiz")
        hdr(ws4, 2, 2, "Ocorrências")
        ws4.column_dimensions["A"].width = 60
        ws4.column_dimensions["B"].width = 14

        from collections import Counter
        causas_cnt = Counter(kpis["causas"]).most_common(20)
        for ri, (causa, cnt) in enumerate(causas_cnt, 3):
            bg = CINZA if ri % 2 == 0 else BRANCO
            cel(ws4, ri, 1, causa, bg)
            cel(ws4, ri, 2, cnt,   bg, align="center", bold=True)

        # ── ABA 5: MTBF ──────────────────────────────────────────────────
        ws5 = wb.create_sheet("MTBF")
        ws5.sheet_view.showGridLines = False
        ws5.merge_cells("A1:C1")
        c = ws5["A1"]
        c.value = "TEMPO MÉDIO ENTRE FALHAS (MTBF) POR EQUIPAMENTO"
        c.font = Font(name="Arial", bold=True, size=12, color="FFFFFF")
        c.fill = PatternFill("solid", start_color=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws5.row_dimensions[1].height = 26

        ws5.cell(row=3, column=1, value=(
            "O MTBF (Mean Time Between Failures) indica o tempo médio em dias "
            "entre duas falhas consecutivas do mesmo equipamento. "
            "Quanto maior, mais confiável é o equipamento no período analisado."
        ))
        ws5["A3"].font = Font(name="Arial", size=9, italic=True, color="555555")
        ws5.merge_cells("A3:C3")
        ws5["A3"].alignment = Alignment(wrap_text=True)
        ws5.row_dimensions[3].height = 40

        for i, h in enumerate(["Equipamento", "Nº Falhas", "MTBF (dias)"], 1):
            hdr(ws5, 4, i, h)
            ws5.column_dimensions[get_column_letter(i)].width = 28

        mtbf_ord = sorted(kpis["mtbf"].items(), key=lambda x: x[1], reverse=True)
        for ri, (equip, dias) in enumerate(mtbf_ord, 5):
            bg = CINZA if ri % 2 == 0 else BRANCO
            n_os = kpis["por_equipamento"].get(equip, {}).get("os", 0)
            bg_v = VERDE if dias >= 30 else (AMAR if dias >= 14 else VERM)
            cel(ws5, ri, 1, equip, bg)
            cel(ws5, ri, 2, n_os,  bg, align="center")
            c_m = cel(ws5, ri, 3, f"{dias} dias" if dias > 0 else "Dados insuf.", bg_v, align="center", bold=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# Gerador PDF
# ─────────────────────────────────────────────────────────────────────────────

def gerar_pdf(kpis: dict, titulo: str, periodo_str: str, tipo: str) -> bytes:
    """
    Gera relatório PDF em memória usando ReportLab e retorna os bytes.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                    Table, TableStyle, HRFlowable)
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from collections import Counter

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )

    AZUL  = colors.HexColor("#1F3864")
    AZUL_M= colors.HexColor("#2E75B6")
    CINZA = colors.HexColor("#F2F2F2")
    VERDE = colors.HexColor("#375623")
    VERD_L= colors.HexColor("#E2F0CB")
    AMAR  = colors.HexColor("#FFF2CC")
    VERM  = colors.HexColor("#FFE0E0")
    BRAN  = colors.white

    styles = getSampleStyleSheet()
    sT  = ParagraphStyle("T",  fontName="Helvetica-Bold", fontSize=16, textColor=BRAN,   alignment=TA_CENTER, spaceAfter=4)
    sS  = ParagraphStyle("S",  fontName="Helvetica",      fontSize=10, textColor=BRAN,   alignment=TA_CENTER, spaceAfter=12)
    sH1 = ParagraphStyle("H1", fontName="Helvetica-Bold", fontSize=12, textColor=AZUL,   spaceBefore=16, spaceAfter=6)
    sH2 = ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=10, textColor=AZUL_M, spaceBefore=10, spaceAfter=4)
    sP  = ParagraphStyle("P",  fontName="Helvetica",      fontSize=9,  leading=13,       spaceAfter=6)
    sKL = ParagraphStyle("KL", fontName="Helvetica-Bold", fontSize=8,  textColor=BRAN,   alignment=TA_CENTER)
    sKV = ParagraphStyle("KV", fontName="Helvetica-Bold", fontSize=16, textColor=AZUL_M, alignment=TA_CENTER)
    sN  = ParagraphStyle("N",  fontName="Helvetica",      fontSize=7,  textColor=colors.grey, alignment=TA_CENTER)

    W = A4[0] - 4*cm  # largura útil

    def tbl_style(header_rows=1):
        return TableStyle([
            ("BACKGROUND",  (0,0), (-1,header_rows-1), AZUL),
            ("TEXTCOLOR",   (0,0), (-1,header_rows-1), BRAN),
            ("FONTNAME",    (0,0), (-1,header_rows-1), "Helvetica-Bold"),
            ("FONTSIZE",    (0,0), (-1,-1), 8),
            ("FONTNAME",    (0,header_rows), (-1,-1), "Helvetica"),
            ("ROWBACKGROUNDS", (0,header_rows), (-1,-1), [BRAN, CINZA]),
            ("GRID",        (0,0), (-1,-1), 0.5, colors.HexColor("#BFBFBF")),
            ("VALIGN",      (0,0), (-1,-1), "MIDDLE"),
            ("ALIGN",       (1,0), (-1,-1), "CENTER"),
            ("ALIGN",       (0,0), (0,-1), "LEFT"),
            ("TOPPADDING",  (0,0), (-1,-1), 4),
            ("BOTTOMPADDING",(0,0),(-1,-1), 4),
            ("LEFTPADDING", (0,0), (-1,-1), 6),
            ("RIGHTPADDING",(0,0), (-1,-1), 6),
        ])

    story = []

    # ── Cabeçalho ─────────────────────────────────────────────────────────
    header_data = [[Paragraph(titulo.upper(), sT)],
                   [Paragraph(f"Período: {periodo_str}  ·  Gerado: {datetime.now().strftime('%d/%m/%Y %H:%M')}", sS)]]
    header_tbl = Table([[Paragraph(titulo.upper(), sT)],
                        [Paragraph(f"Período: {periodo_str}  ·  Gerado: {datetime.now().strftime('%d/%m/%Y %H:%M')}", sS)]],
                       colWidths=[W])
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND",  (0,0), (-1,0), AZUL),
        ("BACKGROUND",  (0,1), (-1,1), AZUL_M),
        ("TOPPADDING",  (0,0), (-1,-1), 8),
        ("BOTTOMPADDING",(0,0),(-1,-1), 8),
        ("LEFTPADDING", (0,0), (-1,-1), 12),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 0.4*cm))

    # ── KPI boxes ─────────────────────────────────────────────────────────
    kpi_items = [
        ("Total de OS",       str(kpis["total_os"])),
        ("Horas de Parada",   f"{kpis['total_horas_parada']}h"),
        ("Equipamentos",      str(len(kpis["por_equipamento"]))),
        ("Tipos de Falha",    str(len(kpis["por_tipo"]))),
    ]
    kpi_data = [
        [Paragraph(lab, sKL) for lab, _ in kpi_items],
        [Paragraph(val, sKV) for _, val in kpi_items],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[W/4]*4)
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0,0), (-1,0), AZUL_M),
        ("BACKGROUND",   (0,1), (-1,1), colors.HexColor("#EBF0FA")),
        ("GRID",         (0,0), (-1,-1), 0.5, colors.HexColor("#BFBFBF")),
        ("TOPPADDING",   (0,0), (-1,-1), 6),
        ("BOTTOMPADDING",(0,0), (-1,-1), 6),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 0.5*cm))

    # ── Equipamentos ──────────────────────────────────────────────────────
    story.append(Paragraph("1. Equipamentos com Falhas no Período", sH1))
    story.append(HRFlowable(width=W, thickness=1, color=AZUL_M, spaceAfter=6))

    equips = sorted(kpis["por_equipamento"].items(), key=lambda x: x[1]["os"], reverse=True)
    if equips:
        eq_data = [["Equipamento", "Nº OS", "Horas Parada", "Tipo Mais Freq.", "MTBF (dias)"]]
        for equip, dados in equips:
            tipo_freq = max(set(dados["tipos"]), key=dados["tipos"].count) if dados["tipos"] else "—"
            mtbf_val  = kpis["mtbf"].get(equip, 0)
            eq_data.append([
                equip, str(dados["os"]),
                f"{dados['horas']:.1f}h", tipo_freq,
                f"{mtbf_val}d" if mtbf_val else "—",
            ])
        eq_tbl = Table(eq_data, colWidths=[W*0.30, W*0.10, W*0.14, W*0.26, W*0.20])
        eq_tbl.setStyle(tbl_style())
        story.append(eq_tbl)
    else:
        story.append(Paragraph("Nenhuma ocorrência no período.", sP))

    story.append(Spacer(1, 0.4*cm))

    # ── Tipos de falha ────────────────────────────────────────────────────
    story.append(Paragraph("2. Distribuição por Tipo de Falha", sH1))
    story.append(HRFlowable(width=W, thickness=1, color=AZUL_M, spaceAfter=6))

    tipos_ord = sorted(kpis["por_tipo"].items(), key=lambda x: x[1]["os"], reverse=True)
    if tipos_ord:
        tp_data = [["Tipo de Falha", "Nº OS", "Horas Parada", "% do Total"]]
        tot = kpis["total_os"] or 1
        for tipo, dados in tipos_ord:
            tp_data.append([tipo, str(dados["os"]), f"{dados['horas']:.1f}h",
                            f"{dados['os']/tot*100:.1f}%"])
        tp_tbl = Table(tp_data, colWidths=[W*0.35, W*0.15, W*0.25, W*0.25])
        tp_tbl.setStyle(tbl_style())
        story.append(tp_tbl)

    story.append(Spacer(1, 0.4*cm))

    # ── Causas ────────────────────────────────────────────────────────────
    story.append(Paragraph("3. Principais Causas Raiz", sH1))
    story.append(HRFlowable(width=W, thickness=1, color=AZUL_M, spaceAfter=6))

    causas_cnt = Counter(kpis["causas"]).most_common(10)
    if causas_cnt:
        ca_data = [["Causa Raiz", "Ocorrências"]]
        for causa, cnt in causas_cnt:
            ca_data.append([causa, str(cnt)])
        ca_tbl = Table(ca_data, colWidths=[W*0.82, W*0.18])
        ca_tbl.setStyle(tbl_style())
        story.append(ca_tbl)

    # ── Seções extras do mensal ───────────────────────────────────────────
    if tipo == "mensal":
        story.append(Spacer(1, 0.4*cm))
        story.append(Paragraph("4. Desempenho da Equipe de Manutenção", sH1))
        story.append(HRFlowable(width=W, thickness=1, color=AZUL_M, spaceAfter=6))

        tecs = sorted(kpis["por_tecnico"].items(), key=lambda x: x[1]["os"], reverse=True)
        if tecs:
            destaque_tec = tecs[0][0]
            story.append(Paragraph(f"🏆 Técnico destaque do mês: {destaque_tec} "
                                   f"({tecs[0][1]['os']} OS realizadas)", sP))
            tec_data = [["Técnico", "OS Realizadas", "Horas Atendidas", "Média h/OS"]]
            for tec, dados in tecs:
                media = dados["horas"] / dados["os"] if dados["os"] > 0 else 0
                tec_data.append([tec, str(dados["os"]), f"{dados['horas']:.1f}h", f"{media:.1f}h"])
            tec_tbl = Table(tec_data, colWidths=[W*0.34, W*0.22, W*0.22, W*0.22])
            tec_tbl.setStyle(tbl_style())
            story.append(tec_tbl)

        story.append(Spacer(1, 0.4*cm))
        story.append(Paragraph("5. MTBF — Tempo Médio Entre Falhas", sH1))
        story.append(HRFlowable(width=W, thickness=1, color=AZUL_M, spaceAfter=4))
        story.append(Paragraph(
            "O MTBF indica quantos dias em média o equipamento opera sem falhar. "
            "Valores abaixo de 14 dias indicam equipamentos críticos que devem entrar "
            "em plano de manutenção preventiva.", sP))

        mtbf_ord = sorted(kpis["mtbf"].items(), key=lambda x: x[1], reverse=True)
        if mtbf_ord:
            mtbf_data = [["Equipamento", "Nº Falhas no Período", "MTBF (dias)", "Status"]]
            for equip, dias in mtbf_ord:
                n_os = kpis["por_equipamento"].get(equip, {}).get("os", 0)
                status = "✓ Estável" if dias >= 30 else ("⚠ Atenção" if dias >= 14 else "✗ Crítico")
                mtbf_data.append([equip, str(n_os),
                                  f"{dias}" if dias > 0 else "Insuf.",
                                  status])
            m_tbl = Table(mtbf_data, colWidths=[W*0.34, W*0.22, W*0.22, W*0.22])
            s = tbl_style()
            m_tbl.setStyle(s)
            story.append(m_tbl)

    # ── Rodapé ────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.6*cm))
    story.append(HRFlowable(width=W, thickness=0.5, color=colors.grey))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph(
        f"Assistente de Manutenção Industrial — AMSI v1.0  ·  "
        f"Documento gerado automaticamente em {datetime.now().strftime('%d/%m/%Y às %H:%M')}",
        sN
    ))

    doc.build(story)
    return buf.getvalue()
