import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_tarefas
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(page_title="Gestão de Tarefas - Amara", page_icon="⚙️", layout="wide")

aplicar_estilo_amara("Gestão de Tarefas e Produtividade")

st.subheader("⚙️ Gestão de Tarefas e Produtividade")

df_tar = load_tarefas(dias=365)
st.caption(f"Linhas carregadas em df_tar (últimos 12 meses): {len(df_tar):,}")

# ==============================================================================
# FILTRO GLOBAL POR DEPÓSITO (SIDEBAR)
# ==============================================================================
depositos_lista = [
    "AMARA - CD NEO CJA",
    "AMARA - CD NEO VTC",
    "AMARA - CD NEO CABO",
    "AMARA - CD NEO SJM",
]

st.sidebar.header("🔍 Filtros")
depositos_selecionados = st.sidebar.multiselect(
    "Selecione o(s) Depósito(s):",
    options=depositos_lista,
    default=depositos_lista,
)

if depositos_selecionados:
    if not df_tar.empty and "Desc. Depósito" in df_tar.columns:
        df_tar = df_tar[df_tar["Desc. Depósito"].isin(depositos_selecionados)]
else:
    st.warning("⚠️ Selecione pelo menos um depósito no menu lateral para visualizar os indicadores.")
    st.stop()

if df_tar.empty:
    st.info("Nenhuma tarefa encontrada para os filtros selecionados.")
    st.stop()

# ==============================================================================
# KPIs — Medidas DAX de TAREFAS
# ==============================================================================
st.markdown("### Indicadores de Tarefas")

tarefas_total = df_tar["Num. Tarefa"].nunique() if "Num. Tarefa" in df_tar.columns else len(df_tar)

if "Status" in df_tar.columns:
    tarefas_finalizadas = df_tar.loc[df_tar["Status"] == "Finalizada", "Num. Tarefa"].nunique()
    tarefas_pendentes = df_tar.loc[
        df_tar["Status"].isin(["Disponível", "Iniciada", "Enviada"]), "Num. Tarefa"
    ].nunique()
    tarefas_canceladas = df_tar.loc[df_tar["Status"] == "Cancelada", "Num. Tarefa"].nunique()
else:
    tarefas_finalizadas = tarefas_pendentes = tarefas_canceladas = 0

qtde_solicitada = df_tar["Qtde Solicitada"].sum() if "Qtde Solicitada" in df_tar.columns else 0
qtde_atendida = df_tar["Qtde Atendida"].sum() if "Qtde Atendida" in df_tar.columns else 0
pct_atendimento = (qtde_atendida / qtde_solicitada) if qtde_solicitada else 0

tempo_exec_h = df_tar["TEMPO DE EXECUÇÃO"].sum() if "TEMPO DE EXECUÇÃO" in df_tar.columns else 0
produtividade = (qtde_atendida / tempo_exec_h) if tempo_exec_h else 0

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Tarefas - Total", fmt_num(tarefas_total))
k2.metric("Tarefas - Finalizadas", fmt_num(tarefas_finalizadas))
k3.metric("Tarefas - Pendentes", fmt_num(tarefas_pendentes))
k4.metric("Tarefas - Canceladas", fmt_num(tarefas_canceladas))
k5.metric("% Atendimento (Qtd)", f"{pct_atendimento:.1%}")
k6.metric("Produtividade (Qtd/h)", f"{produtividade:,.1f}")

st.divider()

# ==============================================================================
# GRÁFICO 1 — TAREFAS POR STATUS
# ==============================================================================
st.markdown("### 📊 Tarefas por Status")

if "Status" in df_tar.columns:
    status_counts = df_tar.groupby("Status")["Num. Tarefa"].nunique().sort_values(ascending=False)
    fig_status = go.Figure(
        go.Bar(
            x=status_counts.index,
            y=status_counts.values,
            marker_color="#009000",
            text=status_counts.values,
            textposition="auto",
        )
    )
    fig_status.update_layout(
        title="Quantidade de Tarefas por Status",
        xaxis_title="Status",
        yaxis_title="Tarefas",
        height=380,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_status)
    st.plotly_chart(fig_status, use_container_width=True, config={"displaylogo": False})
st.divider()

# ==============================================================================
# GRÁFICO 2 — CURVA MENSAL (ÚLTIMOS 12 MESES)
# ==============================================================================
st.markdown("### 📈 Evolução Mensal de Tarefas (últimos 12 meses)")

deps_grafico_tarefas = st.multiselect(
    "Depósitos exibidos no gráfico mensal:",
    options=depositos_lista,
    default=depositos_selecionados,
    key="deps_grafico_mensal_tarefas",
)

if deps_grafico_tarefas and "Desc. Depósito" in df_tar.columns:
    df_tar_grafico = df_tar[df_tar["Desc. Depósito"].isin(deps_grafico_tarefas)]
else:
    df_tar_grafico = df_tar.iloc[0:0]

if "Data Geração" in df_tar_grafico.columns:
    df_mes = df_tar_grafico.copy()
    df_mes["Mes"] = pd.to_datetime(df_mes["Data Geração"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    df_mes = df_mes.dropna(subset=["Mes"])

    hoje = pd.Timestamp.today().normalize()
    meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

    mensal_tarefas = (
        df_mes.groupby("Mes")["Num. Tarefa"].nunique().reindex(meses_idx, fill_value=0)
    )
    mensal_qtd = (
        df_mes.groupby("Mes")["Qtde Atendida"].sum().reindex(meses_idx, fill_value=0)
        if "Qtde Atendida" in df_mes.columns else mensal_tarefas * 0
    )

    fig_mes = go.Figure()
    fig_mes.add_trace(
        go.Bar(
            x=mensal_tarefas.index.strftime("%b/%y"),
            y=mensal_tarefas.values,
            name="Tarefas",
            marker_color="#009000",
        )
    )
    fig_mes.add_trace(
        go.Scatter(
            x=mensal_qtd.index.strftime("%b/%y"),
            y=mensal_qtd.values,
            mode="lines+markers",
            name="Qtde Atendida",
            line=dict(color="#FFC000", width=2),
        )
    )
    fig_mes.update_layout(
        title="Tarefas e Quantidade Atendida por Mês",
        xaxis_title="Mês",
        yaxis_title="Quantidade",
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_mes)
    st.plotly_chart(fig_mes, use_container_width=True, config={"displaylogo": False})
else:
    st.info("Coluna `Data Geração` não encontrada para montar a curva mensal.")

st.divider()

# ==============================================================================
# TABELA ANALÍTICA
# ==============================================================================
st.markdown("### 📋 Tabela Analítica Completa (Tarefas)")
st.dataframe(df_tar, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Tarefas - Total", fmt_num(tarefas_total)),
    ("Tarefas - Finalizadas", fmt_num(tarefas_finalizadas)),
    ("Tarefas - Pendentes", fmt_num(tarefas_pendentes)),
    ("Tarefas - Canceladas", fmt_num(tarefas_canceladas)),
    ("% Atendimento", f"{pct_atendimento:.1%}"),
    ("Produtividade (Qtd/h)", f"{produtividade:,.1f}"),
]

graficos_pdf = [
    (t, f) for t, f in [
        ("Tarefas por Status", globals().get("fig_status")),
        ("Tarefas por Mês", globals().get("fig_mes")),
    ] if f is not None
]

botao_exportar_pagina(
    "tarefas",
    "Gestão de Tarefas e Produtividade — Amara NZero",
    "Últimos 12 meses",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica de Tarefas", df_tar)],
    graficos=graficos_pdf,
)
