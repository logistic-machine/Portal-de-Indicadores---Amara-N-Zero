import sys
from pathlib import Path
from datetime import datetime
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# Garante acesso aos módulos na raiz do projeto quando executado de dentro de pages/
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

from db import load_saida_tempo_tarefa
from ui import aplicar_estilo_amara, AMARA_CORES, fmt_num, padronizar_grafico
from relatorio import botao_exportar_pagina

# Se você tiver uma função específica para SAÍDA no db.py, importe e use aqui:
# from db import load_saidas

st.set_page_config(
    page_title="Saída Outbound - Amara",
    page_icon="🚚",
    layout="wide",
)

aplicar_estilo_amara("Indicadores de Saída (Outbound) e SLA")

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

# ==============================================================================
# CARREGAMENTO DAS BASES
# ==============================================================================
# Substitua pela função real da base SAÍDA quando disponível (ex.: df_saida = load_saidas())
df_saida = load_saida_tempo_tarefa()
df_tempo_saida = load_saida_tempo_tarefa()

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
    if not df_saida.empty and "Desc. Depósito" in df_saida.columns:
        df_saida = df_saida[df_saida["Desc. Depósito"].isin(depositos_selecionados)]

    if not df_tempo_saida.empty and "Desc. Depósito" in df_tempo_saida.columns:
        df_tempo_saida = df_tempo_saida[
            df_tempo_saida["Desc. Depósito"].isin(depositos_selecionados)
        ]
else:
    st.warning("⚠️ Selecione pelo menos um depósito no menu lateral para visualizar os indicadores.")
    st.stop()

# ==============================================================================
# 1. SAÍDA / OUTBOUND — CARTÕES DE KPIS E GRÁFICO
# ==============================================================================
st.subheader("🚚 Indicadores de Saída (Outbound)")

# [Saída - Ondas] (aceita 'Onda Separação' ou 'Num. Onda')
col_onda_saida = next(
    (c for c in ["Onda Separação", "Num. Onda"] if not df_saida.empty and c in df_saida.columns),
    None,
)
saida_ondas = df_saida[col_onda_saida].nunique() if col_onda_saida else 0

# Tempo de Criação do Pedido = TODAY() - 'SAÍDA'[Data Emissão] (média em dias)
if not df_saida.empty and "Data Emissão" in df_saida.columns:
    datas_emissao = pd.to_datetime(df_saida["Data Emissão"], errors="coerce")
    hoje = pd.Timestamp(datetime.today().date())
    dias_criacao = (hoje - datas_emissao).dt.days.dropna()
    tempo_criacao_pedido = dias_criacao.mean() if not dias_criacao.empty else 0.0
else:
    tempo_criacao_pedido = 0.0

# [SKUs] = quantidade distinta de códigos de materiais
col_sku = next(
    (c for c in ["Cód. Produto", "Material", "SKU", "Código Material"] if not df_saida.empty and c in df_saida.columns),
    None,
)
total_skus_saida = df_saida[col_sku].nunique() if col_sku else 0

# Coluna de documento para contagem distinta (com fallback para onda/linhas)
col_doc_saida = next(
    (c for c in ["Documento", "Doc. Saída", "Nº Documento", "Onda Separação", "Num. Onda"] if not df_saida.empty and c in df_saida.columns),
    None,
)

# [Saída - Expedidos]
if not df_saida.empty and "STATUS DE SAIDA" in df_saida.columns:
    df_expedidos = df_saida[df_saida["STATUS DE SAIDA"] == "EXPEDIDO"]
    saida_expedidos = (
        df_expedidos[col_doc_saida].nunique()
        if col_doc_saida and col_doc_saida in df_expedidos.columns
        else len(df_expedidos)
    )
else:
    saida_expedidos = 0

# --- CARTÕES DE KPIS (SAÍDA / OUTBOUND) ---
s1, s2, s3, s4 = st.columns(4)
s1.metric("Saída - Ondas", f"{saida_ondas:,}")
s2.metric("Tempo Criação Pedido", f"{tempo_criacao_pedido:.1f} dias")
s3.metric("SKUs", f"{total_skus_saida:,}")
s4.metric("Saída - Expedidos", f"{saida_expedidos:,}")

# --- GRÁFICO DE SAÍDA / OUTBOUND ---
st.markdown("### 📊 Visão Gráfica: Saída por Status e Depósito")

if (
    not df_saida.empty
    and "STATUS DE SAIDA" in df_saida.columns
    and "Desc. Depósito" in df_saida.columns
    and col_doc_saida
):
    df_saida_grp = (
        df_saida.groupby(["STATUS DE SAIDA", "Desc. Depósito"])[col_doc_saida]
        .nunique()
        .reset_index(name="Qtd_Docs")
    )

    status_saida_lista = sorted(df_saida_grp["STATUS DE SAIDA"].dropna().unique().tolist())
    depositos_saida = sorted(df_saida_grp["Desc. Depósito"].dropna().unique().tolist())

    fig_saida = go.Figure()
    cores_saida = AMARA_CORES

    for i, dep in enumerate(depositos_saida):
        df_d = (
            df_saida_grp[df_saida_grp["Desc. Depósito"] == dep]
            .set_index("STATUS DE SAIDA")["Qtd_Docs"]
        )
        y_vals = [int(df_d.get(st_item, 0)) for st_item in status_saida_lista]

        fig_saida.add_trace(
            go.Bar(
                x=status_saida_lista,
                y=y_vals,
                name=dep,
                marker_color=cores_saida[i % len(cores_saida)],
                text=y_vals,
                textposition="auto",
            )
        )

    fig_saida.update_layout(
        title=dict(text="Documentos de Saída por Status e Depósito"),
        dragmode=False,
        xaxis=dict(tickfont=dict(size=13), fixedrange=True),
        yaxis=dict(title=dict(text="Total de Documentos", font=dict(size=15)), fixedrange=True),
        barmode="group",
        bargap=0.15,
        bargroupgap=0.1,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )

    padronizar_grafico(fig_saida)
    st.plotly_chart(
        fig_saida,
        use_container_width=True,
        config=config_sem_zoom,
        key="grafico_saida_status_deposito",
    )
else:
    st.info(
        "Para exibir este gráfico, conecte a base de Saída com as colunas `STATUS DE SAIDA`, "
        "`Desc. Depósito` e coluna de documento/onda."
    )

# --- GRÁFICO DE CURVA MENSAL (ÚLTIMOS 12 MESES) ---
st.markdown("### 📈 Curva Mensal de Saídas / Ondas de Expedição (últimos 12 meses)")

deps_grafico_saida = st.multiselect(
    "Depósitos exibidos no gráfico mensal:",
    options=depositos_lista,
    default=depositos_selecionados,
    key="deps_grafico_mensal_saida",
)

if deps_grafico_saida and "Desc. Depósito" in df_tempo_saida.columns:
    df_tempo_saida_grafico = df_tempo_saida[df_tempo_saida["Desc. Depósito"].isin(deps_grafico_saida)]
else:
    df_tempo_saida_grafico = df_tempo_saida.iloc[0:0]

col_data_saida = next(
    (c for c in ["Geração Onda", "Data Emissão", "Data Geração"] if not df_tempo_saida_grafico.empty and c in df_tempo_saida_grafico.columns),
    None,
)

if col_data_saida and "Num. Onda" in df_tempo_saida_grafico.columns:
    df_mes_saida = df_tempo_saida_grafico.copy()
    df_mes_saida["Mes"] = pd.to_datetime(df_mes_saida[col_data_saida], errors="coerce").dt.to_period("M").dt.to_timestamp()
    df_mes_saida = df_mes_saida.dropna(subset=["Mes"])

    hoje = pd.Timestamp.today().normalize()
    meses_idx = pd.date_range(end=hoje, periods=12, freq="MS")

    mensal_ondas = (
        df_mes_saida.groupby("Mes")["Num. Onda"].nunique().reindex(meses_idx, fill_value=0)
    )

    fig_mes_saida = go.Figure()
    fig_mes_saida.add_trace(
        go.Bar(
            x=mensal_ondas.index.strftime("%b/%y"),
            y=mensal_ondas.values,
            name="Ondas de Expedição",
            marker_color="#009000",
            text=mensal_ondas.values,
            textposition="auto",
        )
    )
    fig_mes_saida.update_layout(
        title="Ondas de Expedição por Mês (últimos 12 meses)",
        xaxis_title="Mês",
        yaxis_title="Ondas (Num. Onda)",
        height=420,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    padronizar_grafico(fig_mes_saida)
    st.plotly_chart(
        fig_mes_saida,
        use_container_width=True,
        config=config_sem_zoom,
        key="grafico_mensal_saida",
    )
else:
    st.info("Colunas de data/onda não encontradas em `VIW_GCS_SAIDA_TEMPO_TAREFA` para a curva mensal.")

st.divider()

# ==============================================================================
# 2. TEMPO E SLA DE SAÍDA — CARTÕES DE KPIS E GRÁFICO
# ==============================================================================
st.subheader("⏱️ Indicadores de Tempo e SLA de Saída")

if not df_tempo_saida.empty and "Num. Onda" in df_tempo_saida.columns:
    # [Expedição - Ondas]
    exp_ondas = df_tempo_saida["Num. Onda"].nunique()

    # [Expedição - Tempo Médio h]
    exp_tempo_medio = (
        df_tempo_saida["Tempo Total Expedição Núm"].mean()
        if "Tempo Total Expedição Núm" in df_tempo_saida.columns
        else 0.0
    )

    # [Expedição - Dentro SLA] e [Expedição - Fora SLA]
    if "Status" in df_tempo_saida.columns:
        df_exp_ok = df_tempo_saida[df_tempo_saida["Status"] == "Ok"]
        exp_dentro_sla = df_exp_ok["Num. Onda"].nunique()

        df_exp_fora = df_tempo_saida[df_tempo_saida["Status"] == "Excedeu"]
        exp_fora_sla = df_exp_fora["Num. Onda"].nunique()
    else:
        exp_dentro_sla = 0
        exp_fora_sla = 0

    # [Expedição - % SLA]
    exp_pct_sla = (exp_dentro_sla / exp_ondas) if exp_ondas > 0 else 0.0

    # --- CARTÕES DE KPIS (TEMPO E SLA DE SAÍDA) ---
    e1, e2, e3, e4 = st.columns(4)
    e1.metric("Expedição - Ondas", f"{exp_ondas:,}")
    e2.metric("Expedição - Tempo Médio h", f"{exp_tempo_medio:.2f} h")
    e3.metric("Expedição - % SLA", f"{exp_pct_sla:.1%}")
    e4.metric("Expedição - Fora SLA", f"{exp_fora_sla:,}")

    # --- GRÁFICO DE BARRAS AGRUPADAS (DENTRO SLA vs FORA SLA POR DEPÓSITO) ---
    st.markdown("### 📊 Gráfico: Ondas de Expedição por Status de SLA e Depósito")

    if "Desc. Depósito" in df_tempo_saida.columns and "Status" in df_tempo_saida.columns:
        df_sla_saida_grp = (
            df_tempo_saida.groupby(["Status", "Desc. Depósito"])["Num. Onda"]
            .nunique()
            .reset_index(name="Qtd_Ondas")
        )

        mapa_status_exp = {
            "Ok": "Dentro do SLA (Ok)",
            "Excedeu": "Fora do SLA (Excedeu)",
        }

        status_originais_exp = list(mapa_status_exp.keys())
        rotulos_x_exp = list(mapa_status_exp.values())
        depositos_exp = sorted(
            df_sla_saida_grp["Desc. Depósito"].dropna().unique().tolist()
        )

        fig_sla_saida = go.Figure()
        cores_exp = AMARA_CORES

        for i, dep in enumerate(depositos_exp):
            df_d = (
                df_sla_saida_grp[df_sla_saida_grp["Desc. Depósito"] == dep]
                .set_index("Status")["Qtd_Ondas"]
            )
            y_vals = [int(df_d.get(st_item, 0)) for st_item in status_originais_exp]

            fig_sla_saida.add_trace(
                go.Bar(
                    x=rotulos_x_exp,
                    y=y_vals,
                    name=dep,
                    marker_color=cores_exp[i % len(cores_exp)],
                    text=y_vals,
                    textposition="auto",
                )
            )

        fig_sla_saida.update_layout(
            title=dict(text="Ondas de Expedição por Status de SLA e Depósito"),
            dragmode=False,
            xaxis=dict(tickfont=dict(size=14), fixedrange=True),
            yaxis=dict(title=dict(text="Total de Ondas (Num. Onda)", font=dict(size=16)), fixedrange=True),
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

        padronizar_grafico(fig_sla_saida)
        st.plotly_chart(
            fig_sla_saida,
            use_container_width=True,
            config=config_sem_zoom,
            key="grafico_sla_saida_deposito",
        )
    else:
        st.info("Colunas `Desc. Depósito` ou `Status` não encontradas em `VIW_GCS_SAIDA_TEMPO_TAREFA`.")
else:
    st.warning("View `VIW_GCS_SAIDA_TEMPO_TAREFA` vazia ou sem a coluna `Num. Onda` para os depósitos selecionados.")

# --- TABELA ANALÍTICA ---
if not df_tempo_saida.empty:
    st.divider()
    st.markdown("### 📋 Tabela Analítica Completa (Tempo e SLA de Saída)")
    st.dataframe(df_tempo_saida, use_container_width=True)

# --- EXPORTAR PÁGINA EM PDF ---
st.divider()
kpis_pdf = [
    ("Saída - Ondas", fmt_num(globals().get("saida_ondas", 0))),
    ("Tempo Criação Pedido", f"{globals().get('tempo_criacao_pedido', 0):.1f} dias"),
    ("SKUs", fmt_num(globals().get("total_skus_saida", 0))),
    ("Saída - Expedidos", fmt_num(globals().get("saida_expedidos", 0))),
]
if "exp_ondas" in globals():
    kpis_pdf += [
        ("Expedição - Ondas", fmt_num(exp_ondas)),
        ("Expedição - Tempo Médio h", f"{exp_tempo_medio:.2f} h"),
        ("Expedição - % SLA", f"{exp_pct_sla:.1%}"),
        ("Expedição - Fora SLA", fmt_num(exp_fora_sla)),
    ]

graficos_pdf = [
    (t, f) for t, f in [
        ("Saída por Status e Depósito", globals().get("fig_saida")),
        ("Ondas de Expedição por Mês", globals().get("fig_mes_saida")),
        ("Ondas por Status de SLA", globals().get("fig_sla_saida")),
    ] if f is not None
]

botao_exportar_pagina(
    "saida_outbound",
    "Saída / Outbound — Amara NZero",
    "Indicadores de Saída e SLA",
    kpis=kpis_pdf,
    tabelas=[("Tabela Analítica de Saída", df_tempo_saida)] if not df_tempo_saida.empty else [],
    graficos=graficos_pdf,
)