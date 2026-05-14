"""
app.py
======
Interface web do Assistente de Manutenção Industrial — construída com Streamlit.

Estética: HMI Industrial (Human-Machine Interface)
    Dark charcoal + âmbar/laranja + tipografia técnica monospace
    Inspirado nos painéis de controle de chão de fábrica.

Instalação e execução:
    pip install streamlit sentence-transformers pandas openpyxl
    streamlit run app.py

Estrutura da interface:
    ├── Sidebar  — filtros, informações do banco, registrar novo caso
    └── Main
        ├── Header + campo de consulta
        ├── Resultados (cards com medidor de confiança)
        └── Área de detalhes expandível por resultado
"""

import sys
import json
import logging
from pathlib import Path
from datetime import datetime, date, timedelta
import calendar

import streamlit as st

# Garante que os módulos do projeto sejam encontrados
sys.path.insert(0, str(Path(__file__).parent))

# ─────────────────────────────────────────────────────────────────────────────
# Configuração da página — deve ser o primeiro comando Streamlit
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Assistente de Manutenção Industrial",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────────────────────
# CSS — Estética HMI Industrial
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@300;400;500;600;700&display=swap');

  /* ── Reset e base ──────────────────────────────────────────────────── */
  :root {
    --bg-deep:    #0d0f12;
    --bg-panel:   #141720;
    --bg-card:    #1a1f2e;
    --bg-card-h:  #1f2640;
    --border:     #2a3050;
    --border-h:   #f59e0b;
    --amber:      #f59e0b;
    --amber-dim:  #92610a;
    --amber-glow: rgba(245,158,11,0.12);
    --green:      #22c55e;
    --green-dim:  rgba(34,197,94,0.15);
    --red:        #ef4444;
    --red-dim:    rgba(239,68,68,0.12);
    --yellow:     #eab308;
    --yellow-dim: rgba(234,179,8,0.12);
    --text-pri:   #e8ecf0;
    --text-sec:   #8892a4;
    --text-dim:   #4a5568;
    --mono:       'IBM Plex Mono', monospace;
    --sans:       'IBM Plex Sans', sans-serif;
  }

  html, body, [data-testid="stAppViewContainer"] {
    background-color: var(--bg-deep) !important;
    font-family: var(--sans) !important;
    color: var(--text-pri) !important;
  }

  [data-testid="stSidebar"] {
    background-color: var(--bg-panel) !important;
    border-right: 1px solid var(--border) !important;
  }

  [data-testid="stSidebar"] * { color: var(--text-pri) !important; }

  /* ── Header principal ───────────────────────────────────────────────── */
  .hmi-header {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 24px 0 20px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 28px;
  }
  .hmi-header .gear-icon {
    font-size: 2.8rem;
    line-height: 1;
    filter: drop-shadow(0 0 10px var(--amber));
  }
  .hmi-header .title-block h1 {
    font-family: var(--mono) !important;
    font-size: 1.35rem !important;
    font-weight: 600 !important;
    color: var(--amber) !important;
    letter-spacing: 0.06em !important;
    margin: 0 !important;
    text-transform: uppercase;
  }
  .hmi-header .title-block p {
    font-size: 0.78rem !important;
    color: var(--text-sec) !important;
    margin: 4px 0 0 !important;
    font-family: var(--mono) !important;
    letter-spacing: 0.04em;
  }
  .hmi-badge {
    margin-left: auto;
    background: var(--amber-glow);
    border: 1px solid var(--amber-dim);
    border-radius: 4px;
    padding: 6px 14px;
    font-family: var(--mono);
    font-size: 0.72rem;
    color: var(--amber);
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }

  /* ── Campo de busca ─────────────────────────────────────────────────── */
  .search-label {
    font-family: var(--mono);
    font-size: 0.7rem;
    letter-spacing: 0.12em;
    color: var(--text-sec);
    text-transform: uppercase;
    margin-bottom: 6px;
  }

  [data-testid="stTextArea"] textarea {
    background-color: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px !important;
    color: var(--text-pri) !important;
    font-family: var(--sans) !important;
    font-size: 0.95rem !important;
    transition: border-color 0.2s !important;
  }
  [data-testid="stTextArea"] textarea:focus {
    border-color: var(--amber) !important;
    box-shadow: 0 0 0 2px var(--amber-glow) !important;
  }

  /* ── Botão principal ────────────────────────────────────────────────── */
  [data-testid="stButton"] > button[kind="primary"] {
    background: var(--amber) !important;
    color: #0d0f12 !important;
    border: none !important;
    border-radius: 5px !important;
    font-family: var(--mono) !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    letter-spacing: 0.1em !important;
    text-transform: uppercase !important;
    padding: 10px 28px !important;
    transition: all 0.2s !important;
  }
  [data-testid="stButton"] > button[kind="primary"]:hover {
    background: #fbbf24 !important;
    box-shadow: 0 0 18px rgba(245,158,11,0.4) !important;
    transform: translateY(-1px) !important;
  }
  [data-testid="stButton"] > button:not([kind="primary"]) {
    background: transparent !important;
    color: var(--text-sec) !important;
    border: 1px solid var(--border) !important;
    border-radius: 5px !important;
    font-family: var(--mono) !important;
    font-size: 0.78rem !important;
  }
  [data-testid="stButton"] > button:not([kind="primary"]):hover {
    border-color: var(--amber) !important;
    color: var(--amber) !important;
  }

  /* ── Selectbox / filtros ────────────────────────────────────────────── */
  [data-testid="stSelectbox"] > div > div {
    background-color: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    color: var(--text-pri) !important;
    font-family: var(--sans) !important;
  }

  /* ── Cards de resultado ─────────────────────────────────────────────── */
  .result-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 20px 24px;
    margin-bottom: 14px;
    transition: border-color 0.2s, background 0.2s;
    position: relative;
    overflow: hidden;
  }
  .result-card::before {
    content: '';
    position: absolute;
    left: 0; top: 0; bottom: 0;
    width: 3px;
    background: var(--conf-color, var(--amber));
  }
  .result-card:hover {
    border-color: var(--border-h);
    background: var(--bg-card-h);
  }

  .card-top {
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 14px;
  }
  .rank-badge {
    font-family: var(--mono);
    font-size: 1.1rem;
    font-weight: 600;
    color: var(--amber);
    min-width: 28px;
  }
  .conf-block { flex: 1; }
  .conf-bar-wrap {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .conf-bar-bg {
    flex: 1;
    height: 6px;
    background: var(--border);
    border-radius: 3px;
    overflow: hidden;
  }
  .conf-bar-fill {
    height: 100%;
    border-radius: 3px;
    transition: width 0.6s ease;
  }
  .conf-pct {
    font-family: var(--mono);
    font-size: 0.85rem;
    font-weight: 600;
    min-width: 44px;
    text-align: right;
  }
  .conf-label {
    font-family: var(--mono);
    font-size: 0.65rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin-top: 3px;
  }

  .os-tag {
    font-family: var(--mono);
    font-size: 0.72rem;
    background: rgba(42,48,80,0.8);
    border: 1px solid var(--border);
    border-radius: 3px;
    padding: 3px 8px;
    color: var(--text-sec);
    white-space: nowrap;
  }
  .sev-badge {
    font-family: var(--mono);
    font-size: 0.68rem;
    font-weight: 600;
    border-radius: 3px;
    padding: 3px 8px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    white-space: nowrap;
  }
  .sev-Alta   { background: var(--red-dim);    color: var(--red);    border: 1px solid rgba(239,68,68,0.3); }
  .sev-Média  { background: var(--yellow-dim); color: var(--yellow); border: 1px solid rgba(234,179,8,0.3); }
  .sev-Baixa  { background: var(--green-dim);  color: var(--green);  border: 1px solid rgba(34,197,94,0.3); }

  /* ── Badge de recorrência ───────────────────────────────────────────── */
  .recorrencia-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(239,68,68,0.1);
    border: 1px solid rgba(239,68,68,0.35);
    border-radius: 4px;
    padding: 4px 10px;
    font-family: var(--mono);
    font-size: 0.7rem;
    font-weight: 600;
    color: #ef4444;
    letter-spacing: 0.06em;
    margin-bottom: 14px;
    cursor: default;
  }
  .recorrencia-badge.aviso {
    background: rgba(234,179,8,0.1);
    border-color: rgba(234,179,8,0.35);
    color: #eab308;
  }
  .recorrencia-badge.normal {
    background: rgba(34,197,94,0.08);
    border-color: rgba(34,197,94,0.25);
    color: #22c55e;
  }
  .historico-datas {
    font-family: var(--mono);
    font-size: 0.68rem;
    color: var(--text-dim);
    margin-top: 4px;
    letter-spacing: 0.04em;
  }

  .card-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
  }
  .meta-item {
    font-size: 0.78rem;
    color: var(--text-sec);
    font-family: var(--mono);
  }
  .meta-item span { color: var(--text-pri); }

  .sintoma-box {
    background: rgba(10,12,18,0.6);
    border-left: 2px solid var(--amber-dim);
    padding: 8px 14px;
    margin-bottom: 14px;
    border-radius: 0 4px 4px 0;
    font-size: 0.85rem;
    color: var(--text-sec);
    font-style: italic;
  }
  .sintoma-box strong { color: var(--amber); font-style: normal; font-family: var(--mono); font-size: 0.7rem; letter-spacing: 0.1em; }

  .field-row {
    margin-bottom: 10px;
  }
  .field-label {
    font-family: var(--mono);
    font-size: 0.65rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--text-dim);
    margin-bottom: 3px;
  }
  .field-value {
    font-size: 0.88rem;
    color: var(--text-pri);
    line-height: 1.5;
    padding: 8px 12px;
    background: rgba(10,12,18,0.5);
    border-radius: 4px;
    border: 1px solid var(--border);
  }
  .field-value.pecas {
    font-family: var(--mono);
    font-size: 0.8rem;
    color: var(--amber);
  }

  /* ── Aviso ──────────────────────────────────────────────────────────── */
  .aviso-box {
    display: flex;
    gap: 12px;
    align-items: flex-start;
    padding: 12px 16px;
    border-radius: 6px;
    margin-bottom: 20px;
    font-size: 0.83rem;
    line-height: 1.5;
  }
  .aviso-moderado { background: var(--yellow-dim); border: 1px solid rgba(234,179,8,0.3); color: var(--yellow); }
  .aviso-baixo    { background: var(--red-dim);    border: 1px solid rgba(239,68,68,0.3); color: var(--red); }
  .aviso-nenhum   { background: var(--red-dim);    border: 1px solid rgba(239,68,68,0.3); color: var(--red); }

  /* ── Sidebar ────────────────────────────────────────────────────────── */
  .sidebar-section-title {
    font-family: var(--mono) !important;
    font-size: 0.65rem !important;
    letter-spacing: 0.14em !important;
    text-transform: uppercase !important;
    color: var(--amber) !important;
    margin: 20px 0 10px !important;
    padding-bottom: 6px !important;
    border-bottom: 1px solid var(--border) !important;
  }
  .stat-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 5px 0;
    border-bottom: 1px solid rgba(42,48,80,0.4);
    font-size: 0.8rem;
  }
  .stat-row .label { color: var(--text-sec); font-family: var(--mono); font-size: 0.72rem; }
  .stat-row .value { color: var(--text-pri); font-weight: 500; }

  /* ── Empty state ────────────────────────────────────────────────────── */
  .empty-state {
    text-align: center;
    padding: 60px 20px;
    color: var(--text-dim);
  }
  .empty-state .icon { font-size: 3rem; margin-bottom: 16px; filter: grayscale(1) opacity(0.4); }
  .empty-state p { font-family: var(--mono); font-size: 0.82rem; letter-spacing: 0.06em; }

  /* ── Expander ───────────────────────────────────────────────────────── */
  [data-testid="stExpander"] {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 6px !important;
    margin-bottom: 8px !important;
  }
  [data-testid="stExpander"] summary {
    font-family: var(--mono) !important;
    font-size: 0.78rem !important;
    color: var(--text-sec) !important;
  }

  /* ── Divisor ────────────────────────────────────────────────────────── */
  hr { border-color: var(--border) !important; margin: 20px 0 !important; }

  /* ── Inputs do formulário de registro ─────────────────────────────── */
  [data-testid="stTextInput"] input,
  [data-testid="stTextArea"] textarea {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    color: var(--text-pri) !important;
    font-family: var(--sans) !important;
    border-radius: 5px !important;
  }
  label { color: var(--text-sec) !important; font-size: 0.8rem !important; }

  /* ── Scrollbar ──────────────────────────────────────────────────────── */
  ::-webkit-scrollbar { width: 6px; }
  ::-webkit-scrollbar-track { background: var(--bg-deep); }
  ::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
  ::-webkit-scrollbar-thumb:hover { background: var(--amber-dim); }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Carregamento do assistente (singleton via cache do Streamlit)
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_resource(show_spinner=False)
def carregar_assistente():
    """
    Inicializa o Assistente uma única vez por sessão do Streamlit.
    st.cache_resource garante que o índice vetorial não seja recarregado
    a cada interação do usuário.
    """
    from assistente import Assistente
    ass = Assistente(dir_embeddings=Path("dados/embeddings"))
    ass.inicializar()
    return ass


def _cor_confianca(pct: float) -> tuple[str, str, str]:
    """Retorna (cor_hex, classe_css_label, texto_label) baseado na confiança."""
    if pct >= 60:
        return "#22c55e", "alto",     "ALTA CORRESPONDÊNCIA"
    elif pct >= 30:
        return "#eab308", "moderado", "CORRESPONDÊNCIA MODERADA"
    else:
        return "#ef4444", "baixo",    "CORRESPONDÊNCIA BAIXA"


def _render_card(r, idx: int):
    """Renderiza um card de resultado com HTML em uma única chamada st.markdown."""
    cor, _, label_conf = _cor_confianca(r.confianca_pct)
    sev_class = f"sev-{r.severidade}" if r.severidade in ("Alta","Média","Baixa") else "sev-Baixa"

    # ── Badge de recorrência ──────────────────────────────────────────────
    recorrencias = getattr(r, "recorrencias", 1)
    historico    = getattr(r, "historico_datas", [])

    if recorrencias >= 5:
        classe_badge = "recorrencia-badge"
        icone        = "🔴"
        msg_badge    = f"REINCIDÊNCIA CRÍTICA — {recorrencias}x registrado  ·  Avaliar manutenção preventiva"
    elif recorrencias >= 3:
        classe_badge = "recorrencia-badge aviso"
        icone        = "🟡"
        msg_badge    = f"REINCIDENTE — {recorrencias}x registrado  ·  Monitorar com frequência aumentada"
    else:
        classe_badge = "recorrencia-badge normal"
        icone        = "🟢"
        msg_badge    = f"Ocorrência isolada — {recorrencias}x registrado"

    historico_html = ""
    if len(historico) > 1:
        datas_str = "  →  ".join(historico[:6])
        if len(historico) > 6:
            datas_str += f"  (+{len(historico)-6} anteriores)"
        historico_html = f'<div class="historico-datas">Histórico: {datas_str}</div>'

    # ── Peças ─────────────────────────────────────────────────────────────
    pecas_html = ""
    if r.pecas and str(r.pecas).lower() not in ("nan", "", "none"):
        pecas_html = f"""
      <div class="field-row">
        <div class="field-label">Peças / Materiais</div>
        <div class="field-value pecas">{r.pecas}</div>
      </div>"""

    # ── Card completo em UMA única chamada — evita bug removeChild ────────
    st.markdown(f"""
    <div class="result-card" style="--conf-color:{cor}">
      <div class="card-top">
        <div class="rank-badge">#{r.rank}</div>
        <div class="conf-block">
          <div class="conf-bar-wrap">
            <div class="conf-bar-bg">
              <div class="conf-bar-fill" style="width:{r.confianca_pct}%;background:{cor}"></div>
            </div>
            <div class="conf-pct" style="color:{cor}">{r.confianca_pct}%</div>
          </div>
          <div class="conf-label" style="color:{cor}">{label_conf}</div>
        </div>
        <div class="os-tag">{r.id}</div>
        <div class="sev-badge {sev_class}">{r.severidade}</div>
      </div>

      <div class="card-meta">
        <div class="meta-item">⚙ <span>{r.equipamento}</span></div>
        <div class="meta-item">📂 <span>{r.tipo_falha}</span></div>
        <div class="meta-item">📅 <span>{r.data}</span></div>
        <div class="meta-item">👤 <span>{r.tecnico}</span></div>
        <div class="meta-item">⏱ <span>{r.tempo_parado}h parado</span></div>
      </div>

      <div class="{classe_badge}">{icone}&nbsp; {msg_badge}</div>
      {historico_html}

      <div class="sintoma-box">
        <strong>SINTOMA REGISTRADO ·</strong> {r.sintoma}
      </div>

      <div class="field-row">
        <div class="field-label">Causa Raiz Identificada</div>
        <div class="field-value">{r.causa_raiz}</div>
      </div>

      <div class="field-row">
        <div class="field-label">Solução Aplicada</div>
        <div class="field-value">{r.solucao}</div>
      </div>
      {pecas_html}
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────

def render_sidebar(assistente):
    with st.sidebar:
        st.markdown("""
        <div style='padding:18px 0 12px;border-bottom:1px solid var(--border,#2a3050)'>
          <div style='font-family:IBM Plex Mono,monospace;font-size:0.65rem;letter-spacing:0.14em;text-transform:uppercase;color:#f59e0b'>
            ⚙ AMSI — v1.0
          </div>
          <div style='font-size:0.72rem;color:#8892a4;margin-top:4px;font-family:IBM Plex Mono,monospace'>
            Assistente de Manutenção
          </div>
        </div>
        """, unsafe_allow_html=True)

        # Status do banco
        info = assistente.info()
        st.markdown('<p class="sidebar-section-title">STATUS DO BANCO</p>',
                    unsafe_allow_html=True)
        st.markdown(f"""
        <div class="stat-row"><span class="label">Casos indexados</span>
          <span class="value" style="color:#f59e0b;font-family:IBM Plex Mono,monospace;font-weight:600">
            {info['total_registros']}
          </span></div>
        <div class="stat-row"><span class="label">Backend ativo</span>
          <span class="value">TF-IDF</span></div>
        <div class="stat-row"><span class="label">Última atualização</span>
          <span class="value">{datetime.now().strftime('%d/%m/%Y')}</span></div>
        """, unsafe_allow_html=True)

        # Filtros
        st.markdown('<p class="sidebar-section-title">FILTROS DE BUSCA</p>',
                    unsafe_allow_html=True)

        tipo_opcoes  = ["Todos"] + info["tipos_falha"]
        sev_opcoes   = ["Todas", "Alta", "Média", "Baixa"]
        top_k_opcoes = [3, 5, 7, 10]

        filtro_tipo = st.selectbox("Tipo de falha", tipo_opcoes, key="filtro_tipo")
        filtro_sev  = st.selectbox("Severidade",    sev_opcoes,  key="filtro_sev")
        top_k       = st.selectbox("Máx. resultados", top_k_opcoes,
                                   index=1, key="top_k")

        # Tipos de falha disponíveis
        st.markdown('<p class="sidebar-section-title">CATEGORIAS</p>',
                    unsafe_allow_html=True)
        cores_tipo = {
            "Mecânica":       "#f59e0b",
            "Elétrica":       "#60a5fa",
            "Hidráulica":     "#34d399",
            "Pneumática":     "#a78bfa",
            "Instrumentação": "#fb923c",
            "Automação":      "#f472b6",
        }
        for tipo in info["tipos_falha"]:
            cor = cores_tipo.get(tipo, "#8892a4")
            st.markdown(
                f'<div style="font-size:0.78rem;padding:3px 0;color:{cor};'
                f'font-family:IBM Plex Mono,monospace">▸ {tipo}</div>',
                unsafe_allow_html=True
            )

        st.markdown("---")

        # Registrar novo caso
        st.markdown('<p class="sidebar-section-title">REGISTRAR NOVO CASO</p>',
                    unsafe_allow_html=True)
        if st.button("+ Adicionar caso resolvido", use_container_width=True):
            st.session_state["mostrar_form"] = True

        return filtro_tipo, filtro_sev, top_k


# ─────────────────────────────────────────────────────────────────────────────
# FORMULÁRIO — Registrar novo caso
# ─────────────────────────────────────────────────────────────────────────────

def render_form_registro(assistente):
    """Formulário para adicionar um novo caso resolvido ao banco."""
    st.markdown("---")
    st.markdown("""
    <div style='font-family:IBM Plex Mono,monospace;font-size:0.8rem;
                letter-spacing:0.1em;text-transform:uppercase;color:#f59e0b;
                margin-bottom:16px'>
      ✚ REGISTRAR NOVO CASO RESOLVIDO
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        novo_id    = st.text_input("ID da OS", placeholder="OS-2026-099")
        novo_equip = st.text_input("Equipamento", placeholder="Motor Elétrico ME-07")
    with col2:
        novo_tipo  = st.selectbox("Tipo de Falha",
                                  ["Mecânica","Elétrica","Hidráulica",
                                   "Pneumática","Instrumentação","Automação"])
        novo_sev   = st.selectbox("Severidade", ["Alta","Média","Baixa"])
    with col3:
        novo_tempo = st.text_input("Parada (h)", placeholder="4.0")
        novo_tec   = st.text_input("Técnico", placeholder="João Silva")

    novo_sintoma  = st.text_input("Sintoma Observado",
                                   placeholder="Motor aquecendo acima do normal")
    novo_desc     = st.text_area("Descrição Detalhada", height=80,
                                  placeholder="Temperatura medida 95°C com termopar; ventilador barulhento...")
    novo_causa    = st.text_area("Causa Raiz Identificada", height=80,
                                  placeholder="Ventilador de refrigeração com pá quebrada")
    novo_solucao  = st.text_area("Solução Aplicada", height=80,
                                  placeholder="Substituição do ventilador e limpeza das aletas do estator")
    novo_pecas    = st.text_input("Peças Substituídas (opcional)",
                                   placeholder="Ventilador 200mm 4 pás, Parafusos M8")

    col_btn1, col_btn2, _ = st.columns([2, 2, 6])
    with col_btn1:
        if st.button("✔ Salvar no banco", type="primary"):
            if not all([novo_id, novo_equip, novo_sintoma, novo_causa, novo_solucao]):
                st.error("Preencha os campos obrigatórios: ID, Equipamento, Sintoma, Causa Raiz e Solução.")
            else:
                try:
                    assistente.registrar_caso({
                        "id":          novo_id,
                        "data":        datetime.now().strftime("%Y-%m-%d"),
                        "equipamento": novo_equip,
                        "tipo_falha":  novo_tipo,
                        "setor":       "",
                        "tag":         "",
                        "sintoma":     novo_sintoma,
                        "descricao":   novo_desc,
                        "causa_raiz":  novo_causa,
                        "solucao":     novo_solucao,
                        "pecas":       novo_pecas,
                        "severidade":  novo_sev,
                        "tecnico":     novo_tec,
                        "tempo_parado": novo_tempo,
                        "status":      "Concluído",
                    }, salvar=True)
                    st.success(f"Caso **{novo_id}** registrado com sucesso! "
                               f"O banco agora tem **{assistente.info()['total_registros']}** casos.")
                    st.session_state["mostrar_form"] = False
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    with col_btn2:
        if st.button("✕ Cancelar"):
            st.session_state["mostrar_form"] = False
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# Aba Gestor
# ─────────────────────────────────────────────────────────────────────────────

def render_aba_gestor(assistente):
    """Renderiza a aba de gestão com relatórios semanal e mensal."""
    try:
        from gestor import (carregar_registros, filtrar_periodo,
                            periodo_semanal, periodo_mensal,
                            calcular_kpis, calcular_alertas,
                            calcular_comparativo, exportar_base_completa,
                            gerar_excel, gerar_pdf)
    except ImportError as e:
        st.error(f"Módulo gestor.py não encontrado: {e}")
        return

    st.markdown("""
    <div style='background:linear-gradient(135deg,#1F3864,#2E75B6);
                border-radius:8px;padding:20px 24px;margin-bottom:24px'>
      <div style='font-family:IBM Plex Mono,monospace;font-size:0.75rem;
                  color:#93c5fd;letter-spacing:0.12em;margin-bottom:6px'>
        PAINEL DE GESTÃO
      </div>
      <div style='font-size:1.3rem;font-weight:700;color:#ffffff'>
        📊 Relatórios de Manutenção
      </div>
      <div style='font-size:0.85rem;color:#bfdbfe;margin-top:4px'>
        Relatórios semanais e mensais · Alertas de equipamentos críticos · Exportação completa
      </div>
    </div>
    """, unsafe_allow_html=True)

    registros = carregar_registros()
    if not registros:
        st.warning("Banco de dados vazio. Execute o pipeline de pré-processamento primeiro.")
        return

    # ── PAINEL DE ALERTAS ─────────────────────────────────────────────────
    st.markdown("### 🚨 Alertas de Equipamentos Críticos")
    col_lim1, col_lim2 = st.columns(2)
    with col_lim1:
        limite_falhas = st.number_input(
            "Limite de falhas (por período):", min_value=1, max_value=10,
            value=3, step=1, key="alerta_limite_falhas",
            help="Dispara alerta quando um equipamento ultrapassa este número de falhas nos últimos 30 dias"
        )
    with col_lim2:
        limite_dias = st.number_input(
            "Janela de análise (dias):", min_value=7, max_value=90,
            value=30, step=7, key="alerta_limite_dias"
        )

    alertas = calcular_alertas(registros,
                               limite_falhas=int(limite_falhas),
                               limite_dias=int(limite_dias))

    if not alertas:
        st.success("✅ Nenhum equipamento crítico detectado com os parâmetros configurados.")
    else:
        criticos = [a for a in alertas if a["nivel"] == "CRÍTICO"]
        atencoes = [a for a in alertas if a["nivel"] == "ATENÇÃO"]
        st.caption(f"{len(alertas)} alertas · {len(criticos)} críticos · {len(atencoes)} atenções")

        for alerta in alertas:
            cor   = "#ef4444" if alerta["nivel"] == "CRÍTICO" else "#eab308"
            icone = "🔴" if alerta["nivel"] == "CRÍTICO" else "🟡"
            st.markdown(f"""
            <div style='border-left:4px solid {cor};background:rgba(0,0,0,0.2);
                        border-radius:0 6px 6px 0;padding:10px 14px;margin-bottom:8px'>
              <div style='display:flex;justify-content:space-between;align-items:center'>
                <span style='font-weight:700;color:{cor};font-size:0.85rem'>
                  {icone} {alerta["nivel"]} — {alerta["equipamento"]}
                </span>
                <span style='font-family:IBM Plex Mono,monospace;font-size:0.68rem;color:#8892a4'>
                  última ocorrência: {alerta["ultima_data"]}
                </span>
              </div>
              <div style='color:#cbd5e1;font-size:0.8rem;margin-top:4px'>
                <strong style='color:#94a3b8'>{alerta["tipo"]}</strong>
                &nbsp;·&nbsp;{alerta["descricao"]}
              </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("---")

    # ── EXPORTAR BASE COMPLETA ────────────────────────────────────────────
    st.markdown("### 📦 Exportar Base Completa")
    col_exp1, col_exp2 = st.columns([3, 1])
    with col_exp1:
        st.caption(f"Exporta todos os {len(registros)} registros do banco em Excel formatado "
                   f"com filtros automáticos e formatação por severidade.")
    with col_exp2:
        if st.button("⬇ Exportar Tudo", use_container_width=True, key="btn_exportar_base"):
            with st.spinner("Gerando arquivo..."):
                xlsx_base = exportar_base_completa(registros)
            st.download_button(
                label=f"📥 Baixar base_completa_{date.today().strftime('%Y%m%d')}.xlsx",
                data=xlsx_base,
                file_name=f"base_completa_{date.today().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="btn_download_base"
            )

    st.markdown("---")

    # ── CONFIGURAÇÃO DE AGENDA ────────────────────────────────────────────
    st.markdown("### ⚙ Configuração de Agenda")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Relatório Semanal**")
        dia_semana = st.selectbox(
            "Gerar toda:", ["Segunda-feira","Terça-feira","Quarta-feira",
                            "Quinta-feira","Sexta-feira","Sábado","Domingo"],
            index=1, key="gest_dia_semana"
        )
        hoje = date.today()
        idx  = ["Segunda-feira","Terça-feira","Quarta-feira",
                 "Quinta-feira","Sexta-feira","Sábado","Domingo"].index(dia_semana)
        dias_ate = (idx - hoje.weekday()) % 7
        prox = hoje + timedelta(days=dias_ate if dias_ate > 0 else 7)
        st.caption(f"📅 Próximo: **{prox.strftime('%d/%m/%Y')}** ({dia_semana})")

    with col2:
        st.markdown("**Relatório Mensal**")
        dia_mes = st.number_input("Gerar todo dia:", min_value=1, max_value=28,
                                  value=5, step=1, key="gest_dia_mes")
        mes_hoje = hoje.month; ano_hoje = hoje.year
        if hoje.day > dia_mes:
            prox_mes = date(ano_hoje + (1 if mes_hoje == 12 else 0),
                            1 if mes_hoje == 12 else mes_hoje + 1, dia_mes)
        else:
            prox_mes = date(ano_hoje, mes_hoje, dia_mes)
        st.caption(f"📅 Próximo: **{prox_mes.strftime('%d/%m/%Y')}** (dia {dia_mes} do mês)")

    st.markdown("---")

    # ── RELATÓRIO SEMANAL ─────────────────────────────────────────────────
    st.markdown("### 📋 Relatório Semanal")
    col_s1, col_s2 = st.columns([2, 1])
    with col_s1:
        semana_ref = st.date_input("Semana de referência:", value=date.today(),
                                   key="gest_semana_ref")
    with col_s2:
        st.markdown("<br>", unsafe_allow_html=True)
        gerar_sem = st.button("⚡ Gerar Semanal", type="primary",
                              use_container_width=True, key="btn_semanal")

    inicio_sem, fim_sem = periodo_semanal(semana_ref)
    dias_sem = (fim_sem - inicio_sem).days + 1
    st.caption(f"Período: {inicio_sem.strftime('%d/%m/%Y')} a {fim_sem.strftime('%d/%m/%Y')} (Seg → Dom)")

    if gerar_sem:
        with st.spinner("Calculando métricas semanais..."):
            regs_sem = filtrar_periodo(registros, inicio_sem, fim_sem)
            kpis_sem = calcular_kpis(regs_sem, horas_periodo=dias_sem * 24)
            kpis_sem["_registros_raw"] = regs_sem
            periodo_str  = f"{inicio_sem.strftime('%d/%m/%Y')} a {fim_sem.strftime('%d/%m/%Y')}"
            titulo       = "Relatório Semanal de Manutenção"

        if kpis_sem["total_os"] == 0:
            st.info("Nenhuma OS registrada nesta semana.")
        else:
            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric("OS no Período",     kpis_sem["total_os"])
            mc2.metric("Horas de Parada",   f"{kpis_sem['total_horas_parada']}h")
            mc3.metric("Disponib. Média",   f"{kpis_sem['disponibilidade_media']}%")
            mc4.metric("Severidade Alta",   kpis_sem["por_severidade"].get("Alta", 0))

            # Disponibilidade por equipamento
            if kpis_sem["disponibilidade"]:
                with st.expander("📊 Disponibilidade por Equipamento (ISO 22400)"):
                    for equip, disp in sorted(kpis_sem["disponibilidade"].items(),
                                              key=lambda x: x[1]):
                        cor_d = "#22c55e" if disp >= 95 else ("#eab308" if disp >= 90 else "#ef4444")
                        st.markdown(f"""
                        <div style='display:flex;align-items:center;gap:12px;margin-bottom:8px'>
                          <span style='width:180px;font-size:0.8rem;color:#e8ecf0'>{equip}</span>
                          <div style='flex:1;background:#1a2035;border-radius:4px;height:16px'>
                            <div style='width:{disp:.0f}%;background:{cor_d};height:100%;
                                        border-radius:4px;transition:width 0.3s'></div>
                          </div>
                          <span style='width:55px;font-weight:700;color:{cor_d};
                                       font-size:0.82rem;text-align:right'>{disp:.1f}%</span>
                        </div>
                        """, unsafe_allow_html=True)

            with st.spinner("Gerando arquivos..."):
                xlsx_sem = gerar_excel(kpis_sem, titulo, periodo_str, "semanal")
                pdf_sem  = gerar_pdf(kpis_sem,  titulo, periodo_str, "semanal")

            nome_base = f"relatorio_semanal_{inicio_sem.strftime('%Y%m%d')}"
            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.download_button("📥 Baixar Excel (.xlsx)", data=xlsx_sem,
                    file_name=f"{nome_base}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True)
            with col_d2:
                st.download_button("📄 Baixar PDF (.pdf)", data=pdf_sem,
                    file_name=f"{nome_base}.pdf", mime="application/pdf",
                    use_container_width=True)

            with st.expander(f"👁 Preview — {kpis_sem['total_os']} OS da semana"):
                for r in sorted(regs_sem, key=lambda x: str(x.get("data","")), reverse=True):
                    try:
                        h = float(str(r.get("tempo_parado", 0) or 0))
                    except Exception:
                        h = 0.0
                    sev = r.get("severidade", "")
                    cor_sev = "#ef4444" if sev=="Alta" else ("#eab308" if sev=="Média" else "#22c55e")
                    st.markdown(f"""
                    <div style='border-left:3px solid {cor_sev};padding:8px 12px;
                                margin-bottom:8px;background:#1a2035;border-radius:0 4px 4px 0'>
                      <span style='font-family:IBM Plex Mono,monospace;font-size:0.7rem;color:#8892a4'>
                        {str(r.get("data",""))[:10]}  ·  {r.get("id","")}
                      </span>
                      <span style='margin-left:12px;font-size:0.75rem;font-weight:600;color:{cor_sev}'>
                        {sev}
                      </span><br>
                      <span style='font-size:0.82rem;color:#e8ecf0'>
                        {r.get("equipamento","")}  —  {r.get("tipo_falha","")}
                      </span><br>
                      <span style='font-size:0.78rem;color:#8892a4'>
                        ⏱ {h:.1f}h parado  ·  👤 {r.get("tecnico","")}
                      </span>
                    </div>
                    """, unsafe_allow_html=True)

    st.markdown("---")

    # ── RELATÓRIO MENSAL ──────────────────────────────────────────────────
    st.markdown("### 📊 Relatório Mensal")
    meses = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
             "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]
    col_m1, col_m2, col_m3 = st.columns([1, 1, 1])
    with col_m1:
        mes_sel = st.selectbox("Mês:", meses, index=date.today().month - 1, key="gest_mes")
    with col_m2:
        ano_sel = st.number_input("Ano:", min_value=2020, max_value=2030,
                                  value=date.today().year, step=1, key="gest_ano")
    with col_m3:
        st.markdown("<br>", unsafe_allow_html=True)
        gerar_men = st.button("⚡ Gerar Mensal", type="primary",
                              use_container_width=True, key="btn_mensal")

    mes_idx = meses.index(mes_sel) + 1
    inicio_men, fim_men = periodo_mensal(int(ano_sel), mes_idx)
    dias_men = (fim_men - inicio_men).days + 1
    st.caption(f"Período: {inicio_men.strftime('%d/%m/%Y')} a {fim_men.strftime('%d/%m/%Y')}")

    if gerar_men:
        with st.spinner("Calculando métricas mensais e comparativo..."):
            regs_men = filtrar_periodo(registros, inicio_men, fim_men)
            kpis_men = calcular_kpis(regs_men, horas_periodo=dias_men * 24)
            kpis_men["_registros_raw"] = regs_men
            periodo_str_m = f"{mes_sel} de {ano_sel}"
            titulo_m      = f"Relatório Mensal de Manutenção — {periodo_str_m}"
            comp          = calcular_comparativo(registros, int(ano_sel), mes_idx)

        if kpis_men["total_os"] == 0:
            st.info(f"Nenhuma OS registrada em {mes_sel}/{ano_sel}.")
        else:
            # ── KPIs com deltas ───────────────────────────────────────────
            def fmt_delta(d):
                if d is None: return None
                return f"{'+' if d > 0 else ''}{d:.1f}%"

            deltas = comp["deltas"]
            mc1, mc2, mc3, mc4 = st.columns(4)
            mc1.metric("OS no Mês",         kpis_men["total_os"],
                       fmt_delta(deltas["total_os"]))
            mc2.metric("Horas de Parada",   f"{kpis_men['total_horas_parada']}h",
                       fmt_delta(deltas["total_horas_parada"]))
            mc3.metric("Disponib. Média",   f"{kpis_men['disponibilidade_media']}%",
                       fmt_delta(deltas["disponibilidade"]))
            mc4.metric("Técnico Destaque",  kpis_men["tecnico_top"])

            # ── Comparativo mês a mês ─────────────────────────────────────
            with st.expander(f"📈 Comparativo: {comp['nome_mes_atual']} vs {comp['nome_mes_anterior']}"):
                kpis_ant = comp["kpis_anterior"]
                linhas_comp = [
                    ("Total de OS",        kpis_men["total_os"],           kpis_ant["total_os"],          "",   True),
                    ("Horas de Parada",    kpis_men["total_horas_parada"], kpis_ant["total_horas_parada"], "h",  True),
                    ("Disponib. Média",    kpis_men["disponibilidade_media"], kpis_ant["disponibilidade_media"], "%", False),
                    ("Severidade Alta",    kpis_men["por_severidade"].get("Alta",0), kpis_ant["por_severidade"].get("Alta",0), "", True),
                ]
                for label, val_at, val_ant, unid, menor_melhor in linhas_comp:
                    try:
                        delta_v = ((val_at - val_ant) / val_ant * 100) if val_ant else None
                    except Exception:
                        delta_v = None

                    if delta_v is None:
                        cor_delta = "#8892a4"; icone_delta = "→"
                    elif (delta_v > 0 and menor_melhor) or (delta_v < 0 and not menor_melhor):
                        cor_delta = "#ef4444"; icone_delta = "▲"
                    elif delta_v == 0:
                        cor_delta = "#8892a4"; icone_delta = "→"
                    else:
                        cor_delta = "#22c55e"; icone_delta = "▼"

                    delta_str = f"{icone_delta} {abs(delta_v):.1f}%" if delta_v is not None else "—"
                    st.markdown(f"""
                    <div style='display:flex;justify-content:space-between;align-items:center;
                                padding:8px 12px;margin-bottom:6px;background:#1a2035;border-radius:6px'>
                      <span style='color:#94a3b8;font-size:0.82rem;width:160px'>{label}</span>
                      <span style='color:#8892a4;font-size:0.82rem;width:80px;text-align:center'>
                        {val_ant}{unid}
                      </span>
                      <span style='color:#e8ecf0;font-size:0.9rem;font-weight:700;width:80px;text-align:center'>
                        {val_at}{unid}
                      </span>
                      <span style='color:{cor_delta};font-weight:700;font-size:0.82rem;width:80px;text-align:right'>
                        {delta_str}
                      </span>
                    </div>
                    """, unsafe_allow_html=True)
                st.caption(f"Anterior: {comp['periodo_anterior']}  ·  Atual: {comp['periodo_atual']}")

            # ── Disponibilidade por equipamento ───────────────────────────
            with st.expander("📊 Disponibilidade por Equipamento (ISO 22400)"):
                for equip, disp in sorted(kpis_men["disponibilidade"].items(),
                                          key=lambda x: x[1]):
                    cor_d = "#22c55e" if disp >= 95 else ("#eab308" if disp >= 90 else "#ef4444")
                    st.markdown(f"""
                    <div style='display:flex;align-items:center;gap:12px;margin-bottom:8px'>
                      <span style='width:200px;font-size:0.8rem;color:#e8ecf0'>{equip}</span>
                      <div style='flex:1;background:#1a2035;border-radius:4px;height:16px'>
                        <div style='width:{disp:.0f}%;background:{cor_d};height:100%;border-radius:4px'></div>
                      </div>
                      <span style='width:55px;font-weight:700;color:{cor_d};font-size:0.82rem;text-align:right'>
                        {disp:.1f}%
                      </span>
                    </div>
                    """, unsafe_allow_html=True)
                st.caption("Meta industrial padrão: ≥ 95%  ·  Crítico: < 90%  (ISO 22400)")

            # ── KPIs por tipo e MTBF ──────────────────────────────────────
            with st.expander("📈 KPIs Detalhados do Mês"):
                st.markdown("**Distribuição por tipo de falha:**")
                for tipo, dados in sorted(kpis_men["por_tipo"].items(),
                                          key=lambda x: x[1]["os"], reverse=True):
                    pct = dados["os"] / kpis_men["total_os"] * 100
                    st.markdown(f"""
                    <div style='display:flex;align-items:center;gap:10px;margin-bottom:6px'>
                      <span style='width:140px;font-size:0.8rem;color:#e8ecf0'>{tipo}</span>
                      <div style='flex:1;background:#1a2035;border-radius:4px;height:14px'>
                        <div style='width:{pct:.0f}%;background:#2E75B6;height:100%;border-radius:4px'></div>
                      </div>
                      <span style='width:80px;font-size:0.75rem;color:#8892a4;text-align:right'>
                        {dados['os']} OS ({pct:.0f}%)
                      </span>
                    </div>
                    """, unsafe_allow_html=True)

                if kpis_men["mtbf"]:
                    st.markdown("**MTBF por equipamento:**")
                    for equip, dias in sorted(kpis_men["mtbf"].items(), key=lambda x: x[1]):
                        status = "🟢 Estável" if dias >= 30 else ("🟡 Atenção" if dias >= 14 else "🔴 Crítico")
                        st.markdown(f"`{equip}` — **{dias} dias** entre falhas  {status}")

            with st.spinner("Gerando arquivos..."):
                xlsx_men = gerar_excel(kpis_men, titulo_m, periodo_str_m, "mensal")
                pdf_men  = gerar_pdf(kpis_men,  titulo_m, periodo_str_m, "mensal")

            nome_base_m = f"relatorio_mensal_{ano_sel}{mes_idx:02d}"
            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.download_button("📥 Baixar Excel (.xlsx)", data=xlsx_men,
                    file_name=f"{nome_base_m}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True)
            with col_d2:
                st.download_button("📄 Baixar PDF (.pdf)", data=pdf_men,
                    file_name=f"{nome_base_m}.pdf", mime="application/pdf",
                    use_container_width=True)



def main():
    # Inicialização do estado da sessão
    if "historico" not in st.session_state:
        st.session_state["historico"] = []
    if "mostrar_form" not in st.session_state:
        st.session_state["mostrar_form"] = False
    if "ultima_resposta" not in st.session_state:
        st.session_state["ultima_resposta"] = None

    # Carrega o assistente (cached)
    with st.spinner("Carregando banco de conhecimento..."):
        try:
            assistente = carregar_assistente()
        except Exception as e:
            st.error(f"Erro ao carregar o banco vetorial: {e}")
            st.info("Verifique se o arquivo `dados/embeddings/` foi gerado com `embeddings.py`.")
            st.stop()

    # Sidebar
    filtro_tipo, filtro_sev, top_k = render_sidebar(assistente)

    # ── Header ────────────────────────────────────────────────────────────
    info = assistente.info()
    st.markdown(f"""
    <div class="hmi-header">
      <div class="gear-icon">⚙</div>
      <div class="title-block">
        <h1>ASSISTENTE DE MANUTENÇÃO INDUSTRIAL</h1>
        <p>Sistema de recuperação de conhecimento baseado em similaridade semântica</p>
      </div>
      <div class="hmi-badge">{info['total_registros']} casos · ONLINE</div>
    </div>
    """, unsafe_allow_html=True)

    # ── Abas principais ───────────────────────────────────────────────────
    aba_busca, aba_gestor = st.tabs(["🔍  Busca e Diagnóstico", "📊  Gestor"])

    with aba_busca:
        st.markdown('<div class="search-label">▸ DESCREVA O PROBLEMA</div>',
                    unsafe_allow_html=True)

        col_input, col_btn = st.columns([5, 1])
        with col_input:
            consulta = st.text_area(
                label="consulta",
                label_visibility="collapsed",
                placeholder=(
                    "Ex: motor elétrico não parte após energização, led de falha aceso no painel...\n"
                    "Seja específico — inclua sintomas, medições e contexto operacional."
                ),
                height=100,
                key="consulta_input",
            )
        with col_btn:
            st.markdown("<br>", unsafe_allow_html=True)
            buscar = st.button("🔍  BUSCAR", type="primary", use_container_width=True)

        # ── Processamento da consulta ─────────────────────────────────────
        if buscar:
            if not consulta.strip():
                st.warning("Digite uma descrição do problema antes de buscar.")
            else:
                filtro_t = None if filtro_tipo == "Todos" else filtro_tipo
                filtro_s = None if filtro_sev  == "Todas" else filtro_sev

                with st.spinner("Consultando banco de conhecimento..."):
                    resposta = assistente.consultar(
                        texto=consulta,
                        top_k=top_k,
                        filtro_tipo_falha=filtro_t,
                        filtro_severidade=filtro_s,
                    )

                st.session_state["ultima_resposta"] = resposta
                st.session_state["historico"].insert(0, {
                    "consulta":   consulta[:80] + ("..." if len(consulta) > 80 else ""),
                    "timestamp":  datetime.now().strftime("%H:%M"),
                    "resultados": resposta.total_encontrados,
                    "melhor_pct": resposta.melhor_resultado().confianca_pct
                                  if resposta.melhor_resultado() else 0,
                })
                st.session_state["historico"] = st.session_state["historico"][:10]

        # ── Exibição de resultados ────────────────────────────────────────
        resposta = st.session_state.get("ultima_resposta")

        if resposta is None:
            st.markdown("""
            <div class="empty-state">
              <div class="icon">🔧</div>
              <p>DESCREVA O PROBLEMA ACIMA PARA INICIAR A BUSCA</p>
              <p style="margin-top:8px;font-size:0.72rem;color:#4a5568">
                O sistema irá comparar com todos os casos históricos<br>
                e retornar as soluções mais similares ordenadas por confiança.
              </p>
            </div>
            """, unsafe_allow_html=True)

        else:
            if resposta.aviso:
                nivel = "moderado" if "moderada" in resposta.aviso else \
                        ("baixo"   if "baixa"    in resposta.aviso else "nenhum")
                st.markdown(
                    f'<div class="aviso-box aviso-{nivel}">{resposta.aviso}</div>',
                    unsafe_allow_html=True
                )

            if resposta.total_encontrados > 0:
                filtros_str = ""
                if resposta.filtros_aplicados:
                    pares = [f"{k}: {v}" for k, v in resposta.filtros_aplicados.items()]
                    filtros_str = f" · Filtros: {' | '.join(pares)}"

                st.markdown(f"""
                <div style='font-family:IBM Plex Mono,monospace;font-size:0.7rem;
                            color:#8892a4;margin-bottom:18px;letter-spacing:0.06em'>
                  {resposta.total_encontrados} resultado(s) encontrado(s){filtros_str}
                </div>
                """, unsafe_allow_html=True)

                for r in resposta.resultados:
                    _render_card(r, r.rank)

                with st.expander("📄 Ver resposta completa em JSON"):
                    st.json(resposta.para_dict())

            else:
                st.markdown("""
                <div class="empty-state">
                  <div class="icon">🔍</div>
                  <p>NENHUM CASO ENCONTRADO COM OS FILTROS APLICADOS</p>
                  <p style="margin-top:8px;font-size:0.72rem;color:#4a5568">
                    Tente remover os filtros ou reformular a descrição do problema.
                  </p>
                </div>
                """, unsafe_allow_html=True)

        # ── Formulário de registro ────────────────────────────────────────
        if st.session_state.get("mostrar_form"):
            render_form_registro(assistente)

        # ── Histórico de consultas ────────────────────────────────────────
        historico = st.session_state.get("historico", [])
        if historico:
            st.markdown("---")
            with st.expander(f"🕐 Histórico desta sessão ({len(historico)} consultas)"):
                for item in historico:
                    cor_h, _, _ = _cor_confianca(item["melhor_pct"])
                    st.markdown(f"""
                    <div style='display:flex;justify-content:space-between;
                                padding:6px 0;border-bottom:1px solid #2a3050;
                                font-size:0.78rem'>
                      <span style='color:#e8ecf0'>{item['consulta']}</span>
                      <span style='font-family:IBM Plex Mono,monospace;color:#8892a4;
                                   font-size:0.7rem;white-space:nowrap;margin-left:12px'>
                        {item['timestamp']} ·
                        <span style='color:{cor_h}'>{item['melhor_pct']}%</span> ·
                        {item['resultados']} res.
                      </span>
                    </div>
                    """, unsafe_allow_html=True)

    with aba_gestor:
        render_aba_gestor(assistente)


if __name__ == "__main__":
    main()
