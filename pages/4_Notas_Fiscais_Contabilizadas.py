import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_relatorio_sapxwms
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_moeda, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="NFs Contabilizadas - Amara",
    page_icon="📄",
    layout="wide"
)

aplicar_estilo_amara("Monitoramento de Notas Fiscais Contabilizadas de Entrada no SAP")

st.subheader("📄 Notas Fiscais Contabilizadas de Entrada no SAP (Relatório Final SAP x WMS)")

# ==============================================================================
# CARREGAMENTO DOS DADOS
# ==============================================================================
df_rel = load_relatorio_sapxwms()
st.caption(f"Linhas carregadas do Relatorio_Final_SAPxWMS.xlsx: {len(df_rel):,}")

if df_rel.empty:
    st.warning("Não foi possível carregar o arquivo `Relatorio_Final_SAPxWMS.xlsx`.")
    st.stop()

# ==============================================================================
# FILTROS
# ==============================================================================
st.sidebar.header("🔍 Filtros")

etapas_disponiveis = sorted(df_rel["Última etapa do processo"].dropna().unique().tolist())
etapas_padrao = ["Criar confirmação operação evento"]
etapas_selecionadas = st.sidebar.multiselect(
    "Última etapa do processo:",
    options=etapas_disponiveis,
    default=[e for e in etapas_padrao if e in etapas_disponiveis],
)

if not etapas_selecionadas:
    st.warning("⚠️ Selecione pelo menos uma etapa do processo no menu lateral.")
    st.stop()

df = df_rel[df_rel["Última etapa do processo"].isin(etapas_selecionadas)].copy()

# Filtro opcional por depositante
depositantes = sorted(df["Desc. Depositante"].dropna().unique().tolist())
dep_selecionados = st.sidebar.multiselect(
    "Desc. Depositante (opcional):",
    options=depositantes,
    default=[],
)
if dep_selecionados:
    df = df[df["Desc. Depositante"].isin(dep_selecionados)]

# ==============================================================================
# KPIs — Notas em aberto
# ==============================================================================
st.markdown("### Indicadores de Notas Contabilizadas")

notas_contabilizadas = (
    df["Chave de acesso"].nunique()
    if "Chave de acesso" in df.columns else 0
)
valor_contabilizado = (
    df["Valor Ajustado"].sum()
    if "Valor Ajustado" in df.columns else 0
)
skus_contabilizados = (
    df["Cód. Produto"].nunique()
    if "Cód. Produto" in df.columns else 0
)

n1, n2, n3 = st.columns(3)
n1.metric("Notas Contabilizadas (Chaves de Acesso)", fmt_num(notas_contabilizadas))
n2.metric("Valor Contabilizado (Valor Ajustado)", fmt_moeda(valor_contabilizado))
n3.metric("SKUs Contabilizados", fmt_num(skus_contabilizados))

st.divider()

# ==============================================================================
# GRÁFICO — CURVA MENSAL DE NOTAS CONTABILIZADAS (DISTINCTCOUNT CHAVE DE ACESSO)
# ==============================================================================
st.markdown("### 📈 Curva Mensal de Notas Contabilizadas por Data de Entrada")

if "Data Entrada" in df.columns and "Chave de acesso" in df.columns:
    df_mes = df.copy()
    df_mes["Mes"] = pd.to_datetime(df_mes["Data Entrada"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    df_mes = df_mes.dropna(subset=["Mes"])

    if not df_mes.empty:
        hoje = pd.Timestamp.today().normalize()
        meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

        mensal_notas = (
            df_mes.groupby("Mes")["Chave de acesso"]
            .nunique()
            .reindex(meses_idx, fill_value=0)
        )

        fig_mes = go.Figure()
        fig_mes.add_trace(
            go.Bar(
                x=mensal_notas.index.strftime("%b/%y"),
                y=mensal_notas.values,
                name="Notas (Chaves de Acesso)",
                marker_color=AMARA_CORES[0],
                text=mensal_notas.values,
                textposition="auto",
            )
        )
        fig_mes.add_trace(
            go.Scatter(
                x=mensal_notas.index.strftime("%b/%y"),
                y=mensal_notas.values,
                mode="lines+markers",
                name="Tendência",
                line=dict(color=AMARA_CORES[4], width=2),
            )
        )
        fig_mes.update_layout(
            title="Notas Contabilizadas por Mês — DISTINCTCOUNT(Chave de acesso) por Data de Entrada",
            xaxis_title="Mês",
            yaxis_title="Notas (Chaves de Acesso)",
            height=420,
            margin=dict(l=0, r=0, t=40, b=0),
            legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        padronizar_grafico(fig_mes)
        st.plotly_chart(fig_mes, use_container_width=True, config={"displaylogo": False})
    else:
        st.info("Sem dados de `Data Entrada` válidos para montar a curva mensal.")
else:
    st.info("Colunas `Data Entrada` ou `Chave de acesso` não encontradas.")

# ==============================================================================
# TABELA ANALÍTICA
# ==============================================================================
st.divider()
st.markdown("### 📋 Tabela Analítica")

colunas_tabela = [
    "Nº NF-e",
    "Chave de acesso",
    "Pedidos de Compras",
    "Nome emissor",
    "Última etapa do processo",
    "Valor Ajustado",
    "Desc. Depositante",
    "Data Entrada",
    "Desc. Produto",
    "Quantidade",
    "Cód. Produto",
]
colunas_validas = [c for c in colunas_tabela if c in df.columns]
df_exibicao = df[colunas_validas] if colunas_validas else df

st.dataframe(df_exibicao, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
botao_exportar_pagina(
    "nfs_contabilizadas",
    "Notas Fiscais Contabilizadas — Amara NZero",
    "Relatório Final SAP x WMS",
    kpis=[
        ("Notas Contabilizadas", fmt_num(globals().get("notas_contabilizadas", 0))),
        ("Valor Contabilizado", fmt_moeda(globals().get("valor_contabilizado", 0))),
        ("SKUs Contabilizados", fmt_num(globals().get("skus_contabilizados", 0))),
    ],
    tabelas=[("Tabela Analítica", df_exibicao)],
    graficos=[("Notas por Mês", globals().get("fig_mes"))] if globals().get("fig_mes") is not None else [],
)
