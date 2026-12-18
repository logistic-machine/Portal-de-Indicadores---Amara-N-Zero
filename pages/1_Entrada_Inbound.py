import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from db import load_entradas, load_mb52, load_entrada_tempo_tarefa
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_moeda, fmt_num, _fmt_br, padronizar_grafico
from relatorio import botao_exportar_pagina

st.set_page_config(
    page_title="Entrada / Inbound - Amara",
    page_icon="📥",
    layout="wide"
)

aplicar_estilo_amara("Indicadores de Entrada (Inbound) e SLA — últimos 12 meses")

# ==============================================================================
# CARREGAMENTO DAS BASES
# ==============================================================================
df_ent = load_entradas(dias=365)
df_mb52 = load_mb52()
df_tempo_ent = load_entrada_tempo_tarefa()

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

# Aplica o filtro nos DataFrames (verificando o nome exato da coluna em cada base)
if depositos_selecionados:
    if not df_ent.empty and "Desc. Depósito" in df_ent.columns:
        df_ent = df_ent[df_ent["Desc. Depósito"].isin(depositos_selecionados)]

    if not df_tempo_ent.empty and "Desc. Depósito" in df_tempo_ent.columns:
        df_tempo_ent = df_tempo_ent[df_tempo_ent["Desc. Depósito"].isin(depositos_selecionados)]

    if not df_mb52.empty:
        col_dep_mb52 = next((c for c in ["Desc. Depósito", "Depósito", "Nome Depósito"] if c in df_mb52.columns), None)
        if col_dep_mb52:
            df_mb52 = df_mb52[df_mb52[col_dep_mb52].isin(depositos_selecionados)]
else:
    st.warning("⚠️ Selecione pelo menos um depósito no menu lateral para visualizar os indicadores.")
    st.stop()

# ==============================================================================
# 1. ENTRADA / INBOUND — CARTÕES DE KPIS E GRÁFICO
# ==============================================================================
st.subheader("📥 Indicadores de Entrada (Inbound)")

tot_rec_ent = (
    df_ent["Doc. Recebimento"].nunique()
    if not df_ent.empty and "Doc. Recebimento" in df_ent.columns
    else 0
)
val_mb52 = (
    df_mb52["Montante MI"].sum()
    if not df_mb52.empty and "Montante MI" in df_mb52.columns
    else 0
)
col_sku = next(
    (
        c for c in df_ent.columns
        if c.strip().lower() in {"cód. produto", "cod. produto", "cod produto", "código produto", "codigo produto"}
    ),
    None,
)

if col_sku and not df_ent.empty:
    serie_sku = df_ent[col_sku].dropna().astype(str).str.strip()
    serie_sku = serie_sku[serie_sku != ""]
    tot_skus = int(serie_sku.nunique())
else:
    tot_skus = 0

if not df_ent.empty and "Status Entrada" in df_ent.columns:
    docs_ok_df = df_ent[df_ent["Status Entrada"] == "DOC REC OK"]
    tot_docs_ok = (
        docs_ok_df["Doc. Recebimento"].nunique()
        if "Doc. Recebimento" in docs_ok_df.columns
        else len(docs_ok_df)
    )
else:
    tot_docs_ok = 0

pct_docs_ok = (tot_docs_ok / tot_rec_ent) if tot_rec_ent > 0 else 0

# --- CARTÕES DE KPIS (ENTRADA) ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Recebimentos", fmt_num(tot_rec_ent))
c2.metric("Montante em MI (R$)", fmt_moeda(val_mb52))
c3.metric("Documentos Recebidos com Sucesso (%)", f"{pct_docs_ok:.1%}")
c4.metric("Total de SKUs", f"{tot_skus:,}")

# --- GRÁFICO DE BARRAS AGRUPADAS (ENTRADA) ---
st.markdown("### 📊 Visão Gráfica")

if (
    not df_ent.empty
    and "Status Entrada" in df_ent.columns
    and "Desc. Depósito" in df_ent.columns
    and "Doc. Recebimento" in df_ent.columns
):
    df_agrupado = (
        df_ent.groupby(["Status Entrada", "Desc. Depósito"])["Doc. Recebimento"]
        .nunique()
        .reset_index(name="Qtd_Docs")
    )

    mapa_status = {
        "DOC REC OK": "Documento Recebido com Sucesso",
        "PENDENTE DOC REC": "Documento Pendente de Recebimento",
    }

    status_originais = list(mapa_status.keys())
    rotulos_eixo_x = list(mapa_status.values())
    depositos = sorted(df_agrupado["Desc. Depósito"].dropna().unique().tolist())

    fig_barras = go.Figure()
    cores = AMARA_CORES

    for i, deposito in enumerate(depositos):
        df_dep = (
            df_agrupado[df_agrupado["Desc. Depósito"] == deposito]
            .set_index("Status Entrada")["Qtd_Docs"]
        )
        y_vals = [df_dep.get(st_item, 0) for st_item in status_originais]

        fig_barras.add_trace(
            go.Bar(
                x=rotulos_eixo_x,
                y=y_vals,
                name=deposito,
                marker_color=cores[i % len(cores)],
                text=y_vals,
                textposition="auto",
            )
        )

    fig_barras.update_layout(
        title=dict(text="Quantidade de Documentos de Recebimento"),
        xaxis_tickfont_size=14,
        yaxis=dict(title=dict(text="Total de Doc. Recebimento", font=dict(size=16))),
        legend=dict(
            x=0,
            y=1.0,
            bgcolor="rgba(255, 255, 255, 0)",
            bordercolor="rgba(255, 255, 255, 0)",
        ),
        barmode="group",
        bargap=0.15,
        bargroupgap=0.1,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )


    config_sem_zoom = {
    "modeBarButtonsToRemove": ["zoom2d", "zoomIn2d", "zoomOut2d", "pan2d", "autoScale2d", "resetScale2d"],
    "displaylogo": False,
}

    padronizar_grafico(fig_barras)
    st.plotly_chart(fig_barras, use_container_width=True, config=config_sem_zoom)
else:
    st.info("Colunas necessárias para o gráfico não encontradas no DataFrame.")

# --- GRÁFICO DE CURVA MENSAL (ÚLTIMOS 12 MESES) ---
st.markdown("### 📈 Visão Mensal de Recebimentos")

deps_grafico = st.multiselect(
    "Depósitos exibidos no gráfico mensal:",
    options=depositos_lista,
    default=depositos_selecionados,
    key="deps_grafico_mensal_entrada",
)

if deps_grafico:
    df_ent_grafico = df_ent[df_ent["Desc. Depósito"].isin(deps_grafico)] if "Desc. Depósito" in df_ent.columns else df_ent
else:
    df_ent_grafico = df_ent.iloc[0:0]

if (
    not df_ent_grafico.empty
    and "Data Emissão" in df_ent_grafico.columns
    and "Doc. Recebimento" in df_ent_grafico.columns
):
    df_mes_ent = df_ent_grafico.copy()
    df_mes_ent["Mes"] = pd.to_datetime(df_mes_ent["Data Emissão"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    df_mes_ent = df_mes_ent.dropna(subset=["Mes"])

    hoje = pd.Timestamp.today().normalize()
    meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

    mensal_docs = (
        df_mes_ent.groupby("Mes")["Doc. Recebimento"].nunique().reindex(meses_idx, fill_value=0)
    )
    mensal_qtd = (
        df_mes_ent.groupby("Mes")["Quantidade"].sum().reindex(meses_idx, fill_value=0)
        if "Quantidade" in df_mes_ent.columns else mensal_docs * 0
    )

    # Formata a quantidade para exibir dentro da barra (ex.: 1.234 ou 1.234,5)
    rotulos_qtd = [
        f"{val:,.0f}".replace(",", ".") if float(val).is_integer() else f"{val:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
        for val in mensal_qtd.values
    ]

    def _fmt_ptbr(val, decimais=0):
        if float(val).is_integer() and decimais == 0:
            return f"{int(round(val)):,}".replace(",", ".")
        s = f"{float(val):,.{decimais}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")

    rotulos_qtd = [
        f"{_fmt_ptbr(docs, 0)} docs  \n  {_fmt_ptbr(qtd, 0)}"
        for docs, qtd in zip(mensal_docs.values, mensal_qtd.values)
    ]

    fig_mes_ent = go.Figure()
    fig_mes_ent.add_trace(
        go.Bar(
            x=mensal_docs.index.strftime("%b/%y"),  
            y=mensal_docs.values,
            name="Recebimentos",
            marker_color="#009000",
            text=rotulos_qtd,
            textposition="inside",
            insidetextanchor="end",
            textfont=dict(color="#FFFFFF", size=11),
            customdata=mensal_qtd.values,
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Doc. Recebimento: %{y}<br>"
                "Quantidade: %{customdata:,.2f}<extra></extra>"
            ),
        )
    )
    fig_mes_ent.update_layout(
        title="Recebimentos por Mês (Documentos e Quantidade)",
        xaxis_title="Mês",
        yaxis=dict(title="Doc. Recebimento"),
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(x=0, y=1.0, bgcolor="rgba(255,255,255,0)", bordercolor="rgba(255,255,255,0)"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_mes_ent)
    st.plotly_chart(
        fig_mes_ent,
        use_container_width=True,
        config={"displaylogo": False},
        key="grafico_mensal_entrada",
    )
else:
    st.info("Colunas `Data Emissão`/`Doc. Recebimento` não encontradas para a curva mensal.")

st.divider()

# ==============================================================================
# 2. TEMPO E SLA DE ENTRADA — CARTÕES DE KPIS E GRÁFICO
# ==============================================================================
st.subheader("⏱️ Indicadores de Tempo e SLA de Entrada")

if not df_tempo_ent.empty and "Doc. Recebimento" in df_tempo_ent.columns:
    rec_registros = df_tempo_ent["Doc. Recebimento"].nunique()
    rec_tempo_medio = (
        df_tempo_ent["Tempo Total Entrada"].mean()
        if "Tempo Total Entrada" in df_tempo_ent.columns
        else 0
    )

    if "Status" in df_tempo_ent.columns:
        df_dentro_sla = df_tempo_ent[df_tempo_ent["Status"] == "Ok"]
        rec_dentro_sla = (
            df_dentro_sla["Doc. Recebimento"].nunique()
            if "Doc. Recebimento" in df_dentro_sla.columns
            else len(df_dentro_sla)
        )

        df_fora_sla = df_tempo_ent[df_tempo_ent["Status"] == "Excedeu"]
        rec_fora_sla = (
            df_fora_sla["Doc. Recebimento"].nunique()
            if "Doc. Recebimento" in df_fora_sla.columns
            else len(df_fora_sla)
        )
    else:
        rec_dentro_sla = 0
        rec_fora_sla = 0

    rec_pct_sla = (rec_dentro_sla / rec_registros) if rec_registros > 0 else 0

    # --- CARTÕES DE KPIS (TEMPO E SLA) ---
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Recebimento - Registros", f"{rec_registros:,}")
    t2.metric("Tempo Médio (h)", f"{rec_tempo_medio:.2f} h")
    t3.metric("% SLA (Dentro do Prazo)", f"{rec_pct_sla:.1%}")
    t4.metric("Registros Fora do SLA", f"{rec_fora_sla:,}")

    # --- GRÁFICO DE BARRAS AGRUPADAS (TEMPO E SLA) ---
    st.markdown("### 📊 Gráfico: Volume de Recebimentos por Status de SLA e Depósito")

    if "Desc. Depósito" in df_tempo_ent.columns and "Status" in df_tempo_ent.columns:
        df_sla_agrupado = (
            df_tempo_ent.groupby(["Status", "Desc. Depósito"])["Doc. Recebimento"]
            .nunique()
            .reset_index(name="Qtd_Docs")
        )

        mapa_status_sla = {
            "Ok": "Dentro do SLA (Ok)",
            "Excedeu": "Fora do SLA (Excedeu)",
        }

        status_originais = list(mapa_status_sla.keys())
        rotulos_x = list(mapa_status_sla.values())
        depositos = sorted(df_sla_agrupado["Desc. Depósito"].dropna().unique().tolist())

        # Garante uma nova instância exclusiva para o gráfico de SLA
        fig_sla = go.Figure()
        cores_sla = AMARA_CORES

        for i, deposito in enumerate(depositos):
            df_dep = (
                df_sla_agrupado[df_sla_agrupado["Desc. Depósito"] == deposito]
                .set_index("Status")["Qtd_Docs"]
            )
            y_vals = [df_dep.get(st_item, 0) for st_item in status_originais]

            fig_sla.add_trace(
                go.Bar(
                    x=rotulos_x,
                    y=y_vals,
                    name=deposito,
                    marker_color=cores_sla[i % len(cores_sla)],
                    text=y_vals,
                    textposition="auto",
                )
            )

        fig_sla.update_layout(
            title=dict(text="Documentos de Recebimento por Status de SLA e Depósito"),
            dragmode=False,
            xaxis=dict(tickfont=dict(size=14), fixedrange=True),
            yaxis=dict(
                title=dict(text="Total de Doc. Recebimento", font=dict(size=16)),
                fixedrange=True,
            ),
            legend=dict(
                x=0,
                y=1.0,
                bgcolor="rgba(255, 255, 255, 0)",
                bordercolor="rgba(255, 255, 255, 0)",
            ),
            barmode="group",
            bargap=0.15,
            bargroupgap=0.1,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )

        config_sem_zoom = {
            "modeBarButtonsToRemove": [
                "zoom2d",
                "zoomIn2d",
                "zoomOut2d",
                "pan2d",
                "autoScale2d",
                "resetScale2d",
            ],
            "displaylogo": False,
        }

        # Atenção aqui: exibir fig_sla (e não fig_barras) e passar uma key única
        padronizar_grafico(fig_sla)
        st.plotly_chart(
            fig_sla,
            use_container_width=True,
            config=config_sem_zoom,
            key="grafico_sla_entrada",
        )
    else:
        st.info("Colunas de Depósito ou Status não encontradas na view de tempo de entrada.")
else:
    st.warning("View `VIW_GCS_ENTRADA_TEMPO_TAREFA` vazia ou não encontrada para os depósitos selecionados.")

# --- TABELA ANALÍTICA ---
st.divider()
st.markdown("### 📋 Tabela Analítica Completa (Entrada)")
st.dataframe(df_ent, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Recebimentos", fmt_num(globals().get("tot_rec_ent", 0))),
    ("Entrada - Valor (MB52)", fmt_moeda(globals().get("val_mb52", 0))),
    ("% Documentos OK", f"{globals().get('pct_docs_ok', 0):.1%}"),
    ("Total de SKUs", fmt_num(globals().get("tot_skus", 0))),
]
if "rec_registros" in globals():
    kpis_pdf += [
        ("Registros de Recebimento", fmt_num(rec_registros)),
        ("Tempo Médio (h)", f"{rec_tempo_medio:.2f} h"),
        ("% SLA", f"{rec_pct_sla:.1%}"),
        ("Registros Fora do SLA", fmt_num(rec_fora_sla)),
    ]

graficos_pdf = [
    (t, f) for t, f in [
        ("Entrada por Status e Depósito", globals().get("fig_barras")),
        ("Recebimentos por Mês", globals().get("fig_mes_ent")),
        ("Recebimentos por Status de SLA", globals().get("fig_sla")),
    ] if f is not None
]

botao_exportar_pagina(
    "entrada_inbound",
    "Entrada / Inbound — Amara NZero",
    "Indicadores de Entrada e SLA",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica de Entrada", df_ent)],
    graficos=graficos_pdf,
)