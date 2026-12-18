import sys
from pathlib import Path

# Garante que a pasta raiz do projeto esteja no sys.path
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_me2n_pedidos, load_zmm94
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="Processamento da Demanda de Expedição - Amara",
    page_icon="📦",
    layout="wide",
)

aplicar_estilo_amara("Processamento da Demanda de Expedição — Pedidos de Compra (ME2N x ZMM94)")

st.subheader("📦 Processamento da Demanda de Expedição")

# ==============================================================================
# CARREGAMENTO DAS BASES (ME2N - PEDIDOS x ZMM94 - TRÂNSITO)
# ==============================================================================
try:
    df_me2n = load_me2n_pedidos()
    st.caption(f"Linhas carregadas em ME2N - PEDIDOS.txt: {len(df_me2n):,}")
except Exception as e:
    st.error(f"Erro ao carregar ME2N - PEDIDOS.txt: {e}")
    df_me2n = pd.DataFrame()

try:
    df_zmm94 = load_zmm94()
    st.caption(f"Pedidos em trânsito carregados de ZMM94.txt: {df_zmm94['Pedido'].nunique() if not df_zmm94.empty else 0:,}")
except Exception as e:
    st.error(f"Erro ao carregar ZMM94.txt: {e}")
    df_zmm94 = pd.DataFrame()

if df_me2n.empty:
    st.warning("Não foi possível carregar o arquivo `ME2N - PEDIDOS.txt`.")
    st.stop()

# ==============================================================================
# FILTRO POR FORNECEDOR / CENTRO FORNECEDOR (SIDEBAR)
# ==============================================================================
st.sidebar.header("🔍 Filtros")

fornecedores_lista = sorted(
    df_me2n["Fornecedor/CenFornec"].replace("", pd.NA).dropna().unique().tolist()
)
fornecedores_selecionados = st.sidebar.multiselect(
    "Fornecedor / Centro Fornecedor:",
    options=fornecedores_lista,
    default=fornecedores_lista,
)

if fornecedores_selecionados:
    df_me2n = df_me2n[df_me2n["Fornecedor/CenFornec"].isin(fornecedores_selecionados)]
else:
    st.warning("⚠️ Selecione pelo menos um Fornecedor/Centro Fornecedor no menu lateral.")
    st.stop()

# ==============================================================================
# CRUZAMENTO ME2N x ZMM94 — STATUS DO PEDIDO
# ==============================================================================
pedidos_zmm94 = set(df_zmm94["Pedido"].astype(str).str.strip()) if not df_zmm94.empty else set()

# Saldo "a fornecer" por pedido (soma dos itens)
saldo_por_pedido = (
    df_me2n.groupby("Doc.compra")["a_fornecer"].sum()
    if "a_fornecer" in df_me2n.columns
    else pd.Series(dtype=float)
)
pedidos_sem_saldo = set(saldo_por_pedido[saldo_por_pedido == 0].index)
pedidos_com_saldo = set(saldo_por_pedido[saldo_por_pedido > 0].index)

pedidos_me2n = set(df_me2n["Doc.compra"].unique())
pedidos_transito = pedidos_me2n & pedidos_zmm94
pedidos_atendidos = pedidos_sem_saldo - pedidos_transito
pedidos_nao_atendidos = pedidos_com_saldo - pedidos_zmm94


def _situacao_pedido(p):
    """Situação exclusiva do pedido para gráfico/tabela:
    no ZMM94 -> Em trânsito; sem saldo -> Atendido;
    com saldo e fora do ZMM94 -> Não atendido."""
    if p in pedidos_transito:
        return "Em trânsito"
    if p in pedidos_sem_saldo:
        return "Atendido"
    return "Não atendido"

# ==============================================================================
# KPIs
# ==============================================================================
st.markdown("### Indicadores de Processamento da Demanda")

tot_pedidos = df_me2n["Doc.compra"].nunique()
tot_skus = df_me2n["Material"].nunique()
tot_atendidos = len(pedidos_atendidos)
tot_transito = len(pedidos_transito)
tot_nao_atendidos = len(pedidos_nao_atendidos)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Pedidos Criados", fmt_num(tot_pedidos))
k2.metric("SKUs", fmt_num(tot_skus))
k3.metric("Pedidos Atendidos", fmt_num(tot_atendidos))
k4.metric("Pedidos em Trânsito", fmt_num(tot_transito))
k5.metric("Pedidos Não Atendidos", fmt_num(tot_nao_atendidos))

st.divider()

# ==============================================================================
# GRÁFICO DE BARRAS — PEDIDOS POR MÊS (ÚLTIMOS 12 MESES, Data doc.)
# ==============================================================================
st.markdown("### 📊 Pedidos por Mês — Situação (últimos 12 meses)")

if "Data doc." in df_me2n.columns and "Doc.compra" in df_me2n.columns:
    df_graf = df_me2n.copy()
    df_graf["Mes"] = df_graf["Data doc."].dt.to_period("M").dt.to_timestamp()
    df_graf = df_graf.dropna(subset=["Mes"])

    hoje = pd.Timestamp.today().normalize()
    meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

    df_graf["Situação"] = df_graf["Doc.compra"].map(_situacao_pedido)

    pivot = (
        df_graf.groupby(["Mes", "Situação"])["Doc.compra"]
        .nunique()
        .unstack(fill_value=0)
        .reindex(meses_idx, fill_value=0)
    )
    for col in ("Atendido", "Em trânsito", "Não atendido"):
        if col not in pivot.columns:
            pivot[col] = 0

    x_labels = pivot.index.strftime("%b/%y")

    fig_pedidos = go.Figure()
    for situacao, cor in (
        ("Atendido", AMARA_CORES[0]),
        ("Em trânsito", AMARA_CORES[4]),
        ("Não atendido", AMARA_CORES[7]),
    ):
        fig_pedidos.add_trace(
            go.Bar(
                x=x_labels,
                y=pivot[situacao].values,
                name=situacao,
                marker_color=cor,
                text=pivot[situacao].values,
                textposition="auto",
            )
        )
    fig_pedidos.update_layout(
        title="Pedidos de Compra por Mês e Situação (Data doc.)",
        xaxis_title="Mês",
        yaxis_title="Pedidos (Doc. compra)",
        barmode="stack",
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_pedidos)
    st.plotly_chart(fig_pedidos, use_container_width=True, config={"displaylogo": False})
else:
    st.info("Colunas `Data doc.`/`Doc.compra` não encontradas no ME2N para o gráfico mensal.")

st.divider()

# ==============================================================================
# TABELA ANALÍTICA
# ==============================================================================
st.markdown("### 📋 Tabela Analítica")

colunas_tabela = [
    "Doc.compra",
    "Material", 
    "Texto breve",
    "Fornecedor/CenFornec",
    "Data doc.",
    "a_fornecer", 

]
colunas_validas = [c for c in colunas_tabela if c in df_me2n.columns]
df_exibicao = df_me2n[colunas_validas] if colunas_validas else df_me2n

# Marca a situação de cada pedido na tabela
df_exibicao = df_exibicao.copy()
df_exibicao["Situação"] = df_exibicao["Doc.compra"].map(_situacao_pedido)

st.dataframe(df_exibicao, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Pedidos Criados", fmt_num(tot_pedidos)),
    ("SKUs", fmt_num(tot_skus)),
    ("Pedidos Atendidos", fmt_num(tot_atendidos)),
    ("Pedidos em Trânsito", fmt_num(tot_transito)),
    ("Pedidos Não Atendidos", fmt_num(tot_nao_atendidos)),
]

graficos_pdf = [
    (t, f) for t, f in [
        ("Pedidos por Mês e Situação", globals().get("fig_pedidos")),
    ] if f is not None
]

botao_exportar_pagina(
    "processamento_demanda_expedicao",
    "Processamento da Demanda de Expedição — Amara NZero",
    "ME2N - Pedidos x ZMM94 - Trânsito",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica ME2N", df_exibicao)],
    graficos=graficos_pdf,
)
