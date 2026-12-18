import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_relatorio_sapxwms
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_moeda, fmt_num
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="NFs Pendentes SAP - Amara",
    page_icon="📄",
    layout="wide"
)

aplicar_estilo_amara("Monitoramento de Notas Fiscais Pendentes de Entrada no SAP")

st.subheader("📄 Notas Fiscais Pendentes de Entrada no SAP (Relatório Final SAP x WMS)")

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
etapas_padrao = [e for e in etapas_disponiveis if e != "Criar confirmação operação evento"]
etapas_selecionadas = st.sidebar.multiselect(
    "Última etapa do processo:",
    options=etapas_disponiveis,
    default=etapas_padrao,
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
st.markdown("### Indicadores de Notas Pendentes")

notas_pendentes = (
    df["Chave de acesso"].nunique()
    if "Chave de acesso" in df.columns else 0
)
passivo_pendente = (
    df["Valor Ajustado"].sum()
    if "Valor Ajustado" in df.columns else 0
)
skus_pendentes = (
    df["Cód. Produto"].nunique()
    if "Cód. Produto" in df.columns else 0
)

n1, n2, n3 = st.columns(3)
n1.metric("Notas Pendentes (Chaves de Acesso)", fmt_num(notas_pendentes))
n2.metric("Passivo Pendente (Valor Ajustado)", fmt_moeda(passivo_pendente))
n3.metric("SKUs Pendentes", fmt_num(skus_pendentes))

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
    "nfs_pendentes",
    "Notas Fiscais Pendentes de Entrada — Amara NZero",
    "Relatório Final SAP x WMS",
    kpis=[
        ("Notas Pendentes", fmt_num(globals().get("notas_pendentes", 0))),
        ("Passivo Pendente", fmt_moeda(globals().get("passivo_pendente", 0))),
        ("SKUs Pendentes", fmt_num(globals().get("skus_pendentes", 0))),
    ],
    tabelas=[("Tabela Analítica", df_exibicao)],
)
