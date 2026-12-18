import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_enderecos
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="Endereços e Ocupação - Amara",
    page_icon="📍",
    layout="wide",
)

aplicar_estilo_amara("Indicadores de Endereços e Ocupação")

st.subheader("📍 Indicadores de Endereços e Ocupação")

df_end = load_enderecos()
st.caption(f"Linhas carregadas em df_end: {len(df_end):,}")

if df_end.empty:
    st.info("Nenhum endereço encontrado na view `VIW_IVT_ENDERECOS_AREA`.")
    st.stop()

# ==============================================================================
# FILTRO POR DEPÓSITO (SIDEBAR)
# ==============================================================================
depositos_lista = sorted(df_end["DEPOSITO_DESC"].dropna().unique().tolist())

st.sidebar.header("🔍 Filtros")
depositos_selecionados = st.sidebar.multiselect(
    "Selecione o(s) Depósito(s):",
    options=depositos_lista,
    default=depositos_lista,
)

if depositos_selecionados:
    df_end = df_end[df_end["DEPOSITO_DESC"].isin(depositos_selecionados)]
else:
    st.warning("⚠️ Selecione pelo menos um depósito no menu lateral para visualizar os indicadores.")
    st.stop()

# ==============================================================================
# KPIs
# ==============================================================================
st.markdown("### Resumo de Ocupação")

# Endereços ocupados = reticulações distintas com produto alocado
tot_enderecos = df_end["RETICULO"].nunique() if "RETICULO" in df_end.columns else 0
tot_posicoes = len(df_end)
tot_depositos = df_end["DEPOSITO_DESC"].nunique()
tot_areas = df_end["NOM_AREAS"].nunique() if "NOM_AREAS" in df_end.columns else 0
tot_produtos = df_end["PRODUTO"].nunique() if "PRODUTO" in df_end.columns else 0

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Endereços Ocupados", fmt_num(tot_enderecos))
k2.metric("Posições com Produto", fmt_num(tot_posicoes))
k3.metric("Depósitos", fmt_num(tot_depositos))
k4.metric("Áreas de Armazenagem", fmt_num(tot_areas))
k5.metric("Produtos Distintos", fmt_num(tot_produtos))

st.divider()

# ==============================================================================
# GRÁFICO 1 — ENDEREÇOS OCUPADOS POR DEPÓSITO
# ==============================================================================
st.markdown("### 📊 Endereços Ocupados por Depósito")

if "DEPOSITO_DESC" in df_end.columns and "RETICULO" in df_end.columns:
    ocup_dep = (
        df_end.groupby("DEPOSITO_DESC")["RETICULO"].nunique().sort_values(ascending=False)
    )

    fig_dep = go.Figure(
        go.Bar(
            x=ocup_dep.values,
            y=ocup_dep.index,
            orientation="h",
            marker_color=AMARA_CORES[0],
            text=ocup_dep.values,
            textposition="auto",
        )
    )
    fig_dep.update_layout(
        title="Endereços Ocupados por Depósito",
        xaxis_title="Endereços Ocupados",
        yaxis=dict(autorange="reversed"),
        height=max(320, 28 * len(ocup_dep)),
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_dep)
    st.plotly_chart(fig_dep, use_container_width=True, config={"displaylogo": False})
st.divider()

# ==============================================================================
# GRÁFICO 2 — OCUPAÇÃO POR ÁREA (TOP 15)
# ==============================================================================
st.markdown("### 📊 Ocupação por Área de Armazenagem (Top 15)")

if "NOM_AREAS" in df_end.columns and "RETICULO" in df_end.columns:
    ocup_area = (
        df_end.groupby("NOM_AREAS")["RETICULO"].nunique().sort_values(ascending=False).head(15)
    )

    fig_area = go.Figure(
        go.Bar(
            x=ocup_area.index,
            y=ocup_area.values,
            marker_color=AMARA_CORES[1],
            text=ocup_area.values,
            textposition="auto",
        )
    )
    fig_area.update_layout(
        title="Endereços Ocupados por Área (Top 15)",
        xaxis_title="Área",
        yaxis_title="Endereços Ocupados",
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis_tickangle=-45,
    )
    padronizar_grafico(fig_area)
    st.plotly_chart(fig_area, use_container_width=True, config={"displaylogo": False})
st.divider()

# ==============================================================================
# GRÁFICO 3 — TOP PRODUTOS POR ENDEREÇOS OCUPADOS
# ==============================================================================
st.markdown("### 📦 Produtos com Maior Ocupação de Endereços")

if "PRODUTO" in df_end.columns and "RETICULO" in df_end.columns:
    ocup_prod = (
        df_end.groupby("PRODUTO")["RETICULO"].nunique().sort_values(ascending=False).head(15)
    )

    fig_prod = go.Figure(
        go.Bar(
            x=ocup_prod.values,
            y=ocup_prod.index.astype(str).str.slice(0, 30),
            orientation="h",
            marker_color=AMARA_CORES[4],
            text=ocup_prod.values,
            textposition="auto",
        )
    )
    fig_prod.update_layout(
        title="Top 15 Produtos por Nº de Endereços Ocupados",
        xaxis_title="Endereços Ocupados",
        yaxis=dict(autorange="reversed"),
        height=max(320, 26 * len(ocup_prod)),
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_prod)
    st.plotly_chart(fig_prod, use_container_width=True, config={"displaylogo": False})
st.divider()
st.markdown("### 📋 Tabela Analítica (Endereços)")
st.dataframe(df_end, use_container_width=True)

st.info(
    "ℹ️ **Observação:** esta visão usa o snapshot `VIW_IVT_ENDERECOS_AREA` "
    "(endereços com produto alocado). As medidas DAX de 'Endereço - Livres/Ocupados/Bloqueados' "
    "dependem do cadastro de endereços com os campos `Disponibilidade` e `Status`, "
    "que ainda não possuem uma view equivalente no SQL — ver README."
)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Endereços Ocupados", fmt_num(tot_enderecos)),
    ("Posições com Produto", fmt_num(tot_posicoes)),
    ("Depósitos", fmt_num(tot_depositos)),
    ("Áreas de Armazenagem", fmt_num(tot_areas)),
    ("Produtos Distintos", fmt_num(tot_produtos)),
]

graficos_pdf = [
    (t, f) for t, f in [
        ("Endereços Ocupados por Depósito", globals().get("fig_dep")),
        ("Ocupação por Área (Top 15)", globals().get("fig_area")),
        ("Produtos por Endereços Ocupados", globals().get("fig_prod")),
    ] if f is not None
]

botao_exportar_pagina(
    "enderecos",
    "Endereços e Ocupação — Amara NZero",
    "Snapshot VIW_IVT_ENDERECOS_AREA",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica de Endereços", df_end)],
    graficos=graficos_pdf,
)
