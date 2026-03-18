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
from datetime import datetime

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

    # ── Campo de consulta ─────────────────────────────────────────────────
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

    # ── Processamento da consulta ─────────────────────────────────────────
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
            # Salva no histórico (últimas 10 consultas)
            st.session_state["historico"].insert(0, {
                "consulta":   consulta[:80] + ("..." if len(consulta) > 80 else ""),
                "timestamp":  datetime.now().strftime("%H:%M"),
                "resultados": resposta.total_encontrados,
                "melhor_pct": resposta.melhor_resultado().confianca_pct
                              if resposta.melhor_resultado() else 0,
            })
            st.session_state["historico"] = st.session_state["historico"][:10]

    # ── Exibição de resultados ────────────────────────────────────────────
    resposta = st.session_state.get("ultima_resposta")

    if resposta is None:
        # Estado inicial — nenhuma busca ainda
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
        # Aviso de confiança
        if resposta.aviso:
            nivel = "moderado" if "moderada" in resposta.aviso else \
                    ("baixo"   if "baixa"    in resposta.aviso else "nenhum")
            st.markdown(
                f'<div class="aviso-box aviso-{nivel}">{resposta.aviso}</div>',
                unsafe_allow_html=True
            )

        # Cabeçalho dos resultados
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

            # Cards
            for r in resposta.resultados:
                _render_card(r, r.rank)

            # Exportar JSON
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

    # ── Formulário de registro ────────────────────────────────────────────
    if st.session_state.get("mostrar_form"):
        render_form_registro(assistente)

    # ── Histórico de consultas ────────────────────────────────────────────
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


if __name__ == "__main__":
    main()
