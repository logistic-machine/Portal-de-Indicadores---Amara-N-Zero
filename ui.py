import streamlit as st

# Paleta padrão Amara NZero — usar em todos os gráficos do portal
AMARA_CORES = [
    "#009000",  # verde Amara (primária)
    "#5DAA1E",  # verde lima
    "#7CB342",  # verde oliva
    "#FFC000",  # âmbar
    "#1E90FF",  # azul
    "#17A2B8",  # ciano
    "#9370DB",  # roxo
    "#D9534F",  # vermelho
    "#6F42C1",  # violeta
    "#20C997",  # verde-água
    "#6C757D",  # cinza
  
]

# Cores por macro-região (mapa de transportes)
AMARA_CORES_REGIAO = {
    "Nordeste": "#009000",
    "Norte": "#1E90FF",
    "Sul": "#9370DB",
    "Sudeste": "#FF8C00",
    "Centro": "#D9534F",
    "Centro Sul": "#17A2B8",
    "Centro Oeste": "#FFC000",
    "Sudoeste": "#6F42C1",
    "Oeste": "#20C997",
    "Sucata": "#6C757D",
    "Sem região": "#ADB5BD",
}


def _fmt_br(valor, decimals=1):
    """Formata número no padrão brasileiro: 1.234,5"""
    txt = f"{valor:,.{decimals}f}"
    return txt.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_moeda(valor):
    """Formata valores financeiros: milhões (Mi) a partir de 1 Mi,
    milhar (mil) a partir de 1 mil, caso contrário valor cheio."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return "R$ 0"
    sinal = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000:
        return f"{sinal}R$ {_fmt_br(a / 1_000_000)} Mi"
    if a >= 1_000:
        return f"{sinal}R$ {_fmt_br(a / 1_000)} mil"
    return f"{sinal}R$ {a:,.0f}".replace(",", ".")


def fmt_num(valor):
    """Formata unidades/quantidades com arredondamento para o inteiro mais
    próximo; valores grandes em Mi/mil. Não usar para percentuais."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return "0"
    sinal = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000:
        return f"{sinal}{_fmt_br(v / 1_000_000)} Mi"
    if a >= 1_000:
        return f"{sinal}{_fmt_br(v / 1_000, 0)} mil"
    return f"{sinal}{v:,.0f}".replace(",", ".")


def padronizar_grafico(fig, tamanho=12):
    """Padroniza a fonte de todos os textos de uma figura Plotly:
    Arial, tamanho 16 e cor preta. Retorna a própria figura."""
    fonte = dict(family="Arial, sans-serif", size=tamanho, color="#000000")
    try:
        fig.update_layout(font=fonte)
        for eixo in ("xaxis", "yaxis"):
            eixo_obj = getattr(fig.layout, eixo, None)
            if eixo_obj is not None:
                eixo_obj.update(tickfont=fonte, title_font=fonte)
        if fig.layout.title is not None:
            fig.layout.title.font = fonte
        if fig.layout.legend is not None:
            fig.layout.legend.font = fonte
        for tr in fig.data:
            tf = getattr(tr, "textfont", None)
            if tf is not None:
                tf.update(family="Arial, sans-serif", size=tamanho, color="#000000")
    except Exception:
        pass
    return fig


def aplicar_estilo_amara(subtitulo="Monitoramento Logístico Integrado"):
    st.markdown("""
    <style>
        :root {
          --bg: #F1F2F1; --surface: #FFFFFF; --ink: #2C3E50; --primary: #009000;
        }
        .main { background-color: var(--bg); }
        .header-box {
          background: linear-gradient(90deg, #009000, #5DAA1E);
          color: #fff; padding: 16px 24px; border-radius: 12px;
          box-shadow: 0 4px 12px rgba(0,0,0,.05); margin-bottom: 20px;
        }
        .header-box h1 { margin: 0; font-size: 24px; font-weight: 800; }
        .header-box p { margin: 2px 0 0; font-size: 13px; opacity: .92; }
        div[data-testid="stMetric"] {
          background-color: #FFFFFF; border: 1px solid #E2E8F0;
          border-top: 4px solid #009000; padding: 14px 16px; border-radius: 12px;
        }
    </style>
    """, unsafe_allow_html=True)

    st.markdown(f"""
    <div class="header-box">
      <div>
        <h1>Portal de Indicadores Logísticos - Amara NZero Brasil</h1>
        <p>{subtitulo}</p>
      </div>
    </div>
    """, unsafe_allow_html=True)