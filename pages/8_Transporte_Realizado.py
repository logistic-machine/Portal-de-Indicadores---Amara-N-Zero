import sys
from pathlib import Path

# Garante que a pasta raiz do projeto esteja no sys.path
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from db import load_saidas
from regioes import carregar_mapa_regioes, enriquecer_clientes
from ui import aplicar_estilo_amara, AMARA_CORES, AMARA_CORES_REGIAO, fmt_moeda, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="Transportes Realizados - Amara",
    page_icon="🚚",
    layout="wide",
)

aplicar_estilo_amara("Transportes Realizados para as UTDs e Empreiteiras")

st.subheader("🚚 Transportes Realizados para as Unidades Territoriais de Distribuição (UTDs) e Empreiteiras")

# ==============================================================================
# CARREGAMENTO DAS BASES
# ==============================================================================
try:
    df_saidas = load_saidas(dias=365)
    st.caption(f"Linhas carregadas em df_saidas (últimos 12 meses): {len(df_saidas):,}")
except Exception as e:
    st.error(f"Erro ao executar load_saidas(): {e}")
    df_saidas = pd.DataFrame()

try:
    mapa_regioes = carregar_mapa_regioes()
except Exception as e:
    st.error(f"Erro ao carregar mapa de regiões: {e}")
    mapa_regioes = pd.DataFrame()

# ==============================================================================
# FILTROS (SIDEBAR)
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

if depositos_selecionados and not df_saidas.empty and "Desc. Depósito" in df_saidas.columns:
    df_saidas = df_saidas[df_saidas["Desc. Depósito"].isin(depositos_selecionados)]
elif not depositos_selecionados:
    st.warning("⚠️ Selecione pelo menos um depósito no menu lateral para visualizar os indicadores.")
    st.stop()

# Agrega por cliente e associa região/cidade/coordenadas (de-para com o Excel)
try:
    df_clientes = enriquecer_clientes(df_saidas, mapa_regioes)
except Exception as e:
    st.error(f"Erro ao associar regiões aos clientes: {e}")
    df_clientes = pd.DataFrame()

# Filtro por região (após o de-para)
regioes_disponiveis = (
    sorted(df_clientes["Região"].dropna().unique().tolist())
    if not df_clientes.empty else []
)
regioes_selecionadas = st.sidebar.multiselect(
    "Região(ões) de destino:",
    options=regioes_disponiveis,
    default=[r for r in regioes_disponiveis if r != "Sem região"],
)

if regioes_selecionadas and not df_clientes.empty:
    clientes_filtrados = df_clientes[df_clientes["Região"].isin(regioes_selecionadas)]["Desc. Cliente"]
    df_saidas = df_saidas[df_saidas["Desc. Cliente"].isin(clientes_filtrados)]
    df_clientes = df_clientes[df_clientes["Região"].isin(regioes_selecionadas)]

# ==============================================================================
# 1. KPIS PRINCIPAIS
# ==============================================================================
st.markdown("### Indicadores Gerais de Transporte")

tot_docs = (
    df_saidas["Documento"].nunique()
    if not df_saidas.empty and "Documento" in df_saidas.columns
    else 0
)
tot_clientes = df_clientes["Desc. Cliente"].nunique() if not df_clientes.empty else 0
tot_regioes = (
    df_clientes.loc[df_clientes["Região"] != "Sem região", "Região"].nunique()
    if not df_clientes.empty else 0
)
tot_qtd = (
    df_saidas["Quantidade"].sum()
    if not df_saidas.empty and "Quantidade" in df_saidas.columns else 0
)
tot_valor = (
    df_saidas["Valor"].sum()
    if not df_saidas.empty and "Valor" in df_saidas.columns else 0
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Transportes (Documentos)", fmt_num(tot_docs))
k2.metric("Empreiteiras / Clientes", fmt_num(tot_clientes))
k3.metric("Regiões Atendidas", fmt_num(tot_regioes))
k4.metric("Quantidade Transportada", fmt_num(tot_qtd))
k5.metric("Valor Total", fmt_moeda(tot_valor))

st.divider()

# ==============================================================================
# 2. MAPA — ALVO DE CADA EMPREITEIRA POR REGIÃO
# ==============================================================================
st.markdown("### 🗺️ Mapa de Destinos por Região")

df_mapa = pd.DataFrame()
if not df_clientes.empty:
    df_mapa = (
        df_clientes.dropna(subset=["lat", "lon"])
        .groupby(["Cidade", "Região", "lat", "lon"], as_index=False)
        .agg(Documentos=("Documentos", "sum"))
        .sort_values("Documentos", ascending=False)
    )

if not df_mapa.empty:
    fig = go.Figure()
    trace_cls = getattr(go, "Scattermap", None) or getattr(go, "Scattermapbox")

    max_docs = max(df_mapa["Documentos"].max(), 1)

    for regiao, df_reg in df_mapa.groupby("Região"):
        fig.add_trace(
            trace_cls(
                lat=df_reg["lat"],
                lon=df_reg["lon"],
                mode="markers+text",
                marker=dict(
                    size=10 + 22 * (df_reg["Documentos"] / max_docs),
                    color=AMARA_CORES_REGIAO.get(regiao, "#009000"),
                    opacity=0.85,
                    line=dict(width=1, color="#FFFFFF"),
                ),
                text=df_reg.apply(
                    lambda r: f"{r['Cidade']}<br>{int(r['Documentos'])} docs",
                    axis=1,
                ),
                hovertext=df_reg.apply(
                    lambda r: f"{r['Cidade']} — {r['Região']}<br>Transportes: {int(r['Documentos'])}",
                    axis=1,
                ),
                hoverinfo="text",
                name=regiao,
            )
        )

    layout_kwargs = dict(
        title="Destinos dos Transportes por Região (tamanho = volume de documentos)",
        height=560,
        margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
    )
    if hasattr(go, "Scattermap"):
        layout_kwargs["map"] = dict(style="open-street-map", center=dict(lat=-12.8, lon=-41.5), zoom=5.0)
    else:
        layout_kwargs["mapbox"] = dict(style="open-street-map", center=dict(lat=-12.8, lon=-41.5), zoom=5.0)

    fig.update_layout(**layout_kwargs)
    padronizar_grafico(fig)
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})
    st.caption(
        "Clientes sem correspondência no arquivo 'Empreiteiras - Regiões.xlsx' "
        "(ex.: UTDs, rotas DIST_* e transportadoras internas) aparecem como "
        "'Sem região' e não são plotados no mapa."
    )
else:
    st.info("Nenhum cliente com coordenadas resolvidas para exibir no mapa.")

# ==============================================================================
# 3. CURVA MENSAL — ÚLTIMOS 12 MESES
# ==============================================================================
st.markdown("### 📈 Evolução Mensal dos Transportes (últimos 12 meses)")

deps_grafico_transp = st.multiselect(
    "Depósitos exibidos no gráfico mensal:",
    options=depositos_lista,
    default=depositos_selecionados,
    key="deps_grafico_mensal_transp",
)

if deps_grafico_transp and "Desc. Depósito" in df_saidas.columns:
    df_saidas_grafico = df_saidas[df_saidas["Desc. Depósito"].isin(deps_grafico_transp)]
else:
    df_saidas_grafico = df_saidas.iloc[0:0]

if not df_saidas_grafico.empty and "Data Emissão" in df_saidas_grafico.columns and "Documento" in df_saidas_grafico.columns:
    df_mes = df_saidas_grafico.copy()
    df_mes["Mes"] = df_mes["Data Emissão"].dt.to_period("M").dt.to_timestamp()

    # Série completa dos últimos 12 meses (preenche meses sem movimento com 0)
    hoje = pd.Timestamp.today().normalize()
    meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

    mensal_total = (
        df_mes.groupby("Mes")["Documento"].nunique().reindex(meses_idx, fill_value=0)
    )

    # Stacked por Região (apenas clientes mapeados)
    reg_por_cliente = (
        df_clientes.set_index("Desc. Cliente")["Região"].to_dict()
        if not df_clientes.empty else {}
    )
    df_mes["Região"] = df_mes["Desc. Cliente"].map(reg_por_cliente).fillna("Sem região")

    pivot = (
        df_mes[df_mes["Região"] != "Sem região"]
        .groupby(["Mes", "Região"])["Documento"]
        .nunique()
        .unstack(fill_value=0)
        .reindex(meses_idx, fill_value=0)
    )
    # Mantém apenas as 6 regiões mais volumosas para legibilidade
    top_regioes = pivot.sum().sort_values(ascending=False).head(6).index.tolist()
    pivot = pivot[top_regioes]

    fig_mes = go.Figure()
    for regiao in pivot.columns:
        fig_mes.add_trace(
            go.Bar(
                x=pivot.index.strftime("%b/%y"),
                y=pivot[regiao],
                name=regiao,
                marker_color=AMARA_CORES_REGIAO.get(regiao, "#ADB5BD"),
            )
        )

    fig_mes.add_trace(
        go.Scatter(
            x=mensal_total.index.strftime("%b/%y"),
            y=mensal_total.values,
            mode="lines+markers",
            name="Total",
            line=dict(color="#2C3E50", width=2.5, dash="dot"),
        )
    )

    fig_mes.update_layout(
        title="Documentos de Transporte por Mês e Região",
        barmode="stack",
        xaxis_title="Mês",
        yaxis_title="Documentos (distinct)",
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_mes)
    st.plotly_chart(fig_mes, use_container_width=True, config={"displaylogo": False})
else:
    st.info("Colunas `Data Emissão`/`Documento` não encontradas para montar a curva mensal.")

st.divider()

# ==============================================================================
# 4. RANKING DE EMPREITEIRAS + TABELA ANALÍTICA
# ==============================================================================
st.markdown("### 🏆 Ranking de Empreiteiras por Volume de Transportes")

if not df_clientes.empty:
    df_top = df_clientes.head(15)[
        ["Desc. Cliente", "Região", "Cidade", "Documentos", "Quantidade", "Valor", "Ultima_Emissao"]
    ]
    fig_bar = go.Figure(
        go.Bar(
            x=df_top["Documentos"],
            y=df_top["Desc. Cliente"].str.slice(0, 38),
            orientation="h",
            marker_color="#009000",
            text=df_top["Documentos"],
            textposition="auto",
        )
    )
    fig_bar.update_layout(
        title="Top 15 Empreiteiras/Clientes por Documentos Transportados",
        xaxis_title="Documentos",
        yaxis=dict(autorange="reversed"),
        height=max(320, 24 * len(df_top)),
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_bar)
    st.plotly_chart(fig_bar, use_container_width=True, config={"displaylogo": False})
    st.divider()
    st.markdown("### 📋 Tabela Analítica por Cliente/Empreiteira")
    st.dataframe(df_clientes, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Transportes (Documentos)", fmt_num(tot_docs)),
    ("Empreiteiras / Clientes", fmt_num(tot_clientes)),
    ("Regiões Atendidas", fmt_num(tot_regioes)),
    ("Quantidade Transportada", fmt_num(tot_qtd)),
    ("Valor Total", fmt_moeda(tot_valor)),
]

graficos_pdf = [
    (t, f) for t, f in [
        ("Mapa de Destinos por Região", globals().get("fig")),
        ("Transportes por Mês e Região", globals().get("fig_mes")),
        ("Ranking de Empreiteiras", globals().get("fig_bar")),
    ] if f is not None
]

botao_exportar_pagina(
    "transporte_realizado",
    "Transportes Realizados — Amara NZero",
    "UTDs e Empreiteiras — últimos 12 meses",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica por Cliente/Empreiteira", df_clientes)] if not df_clientes.empty else [],
    graficos=graficos_pdf,
)
