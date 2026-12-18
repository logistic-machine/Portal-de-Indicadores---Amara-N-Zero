"""
Geração de relatório PDF da página inteira do dashboard
(KPIs + tabelas + gráficos Plotly), no padrão visual Amara NZero.
"""

import io
from datetime import datetime

import pandas as pd

VERDE = "#009000"
VERDE_CLARO = "#E8F5E9"
CINZA = "#F1F2F1"
TINTA = "#2C3E50"

_LIMITE_TABELA = 200  # linhas por tabela no PDF


def _img_grafico(fig, largura_pt=515, altura_pt=290):
    """Renderiza uma figura Plotly como imagem para o PDF."""
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Image, Spacer

    try:
        png = fig.to_image(format="png", width=1600, height=900)
        img = ImageReader(io.BytesIO(png))
        w, h = img.getSize()
        ratio = min(largura_pt / w, altura_pt / h)
        return Image(io.BytesIO(png), width=w * ratio, height=h * ratio)
    except Exception:
        return Spacer(1, 12)


def _tabela_df(df, max_linhas=_LIMITE_TABELA):
    """Converte um DataFrame em flowable de tabela ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Table, TableStyle

    if df is None or df.empty:
        return None

    df_t = df.head(max_linhas).copy()
    df_t.columns = [str(c) for c in df_t.columns]
    dados = [list(df_t.columns)] + df_t.astype(str).values.tolist()

    t = Table(dados, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(VERDE)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDDDDD")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(CINZA)]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    # Escala a tabela para a largura útil da página
    from reportlab.lib.pagesizes import A4
    largura_pagina = A4[0] - 40 * mm
    _, tw = t.wrap(largura_pagina, 10000)
    if tw > largura_pagina:
        t = Table(dados, repeatRows=1, colWidths=[largura_pagina / len(dados[0])] * len(dados[0]))
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(VERDE)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 6),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDDDDD")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(CINZA)]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]))
    return t


def gerar_pdf_pagina(titulo, subtitulo="", kpis=None, tabelas=None, graficos=None):
    """Monta o PDF da página e retorna os bytes.

    Parâmetros
    ----------
    titulo    : str
    subtitulo : str
    kpis      : lista de tuplas (rótulo, valor) — ex.: [("Notas", "1.234")]
    tabelas   : lista de tuplas (título, pd.DataFrame)
    graficos  : lista de tuplas (título, figura Plotly)
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
    )

    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=titulo,
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    doc.addPageTemplates([PageTemplate(id="p1", frames=[frame])])

    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle("titulo", parent=styles["Title"], textColor=colors.HexColor(VERDE), fontSize=20, spaceAfter=2)
    st_sub = ParagraphStyle("sub", parent=styles["Normal"], textColor=colors.HexColor(TINTA), fontSize=10, spaceAfter=10)
    st_secao = ParagraphStyle("secao", parent=styles["Heading2"], textColor=colors.HexColor(VERDE), fontSize=13, spaceBefore=12, spaceAfter=6)
    st_kpi_rot = ParagraphStyle("kpirot", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#666666"), alignment=1)
    st_kpi_val = ParagraphStyle("kpival", parent=styles["Normal"], fontSize=13, fontName="Helvetica-Bold", textColor=colors.HexColor(VERDE), alignment=1)

    story = [
        Paragraph(titulo, st_titulo),
        Paragraph(subtitulo or f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", st_sub),
    ]

    # --- KPIs ---
    if kpis:
        por_linha = 4
        for i in range(0, len(kpis), por_linha):
            bloco = kpis[i:i + por_linha]
            celulas = []
            for rotulo, valor in bloco:
                celulas.append([
                    Paragraph(str(rotulo), st_kpi_rot),
                    Paragraph(str(valor), st_kpi_val),
                ])
            while len(celulas) < por_linha:
                celulas.append([Paragraph("", st_kpi_rot), Paragraph("", st_kpi_val)])
            t = Table(celulas, colWidths=[doc.width / por_linha] * por_linha)
            t.setStyle(TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#DDDDDD")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(VERDE_CLARO)),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DDDDDD")),
            ]))
            story += [t, Spacer(1, 10)]

    # --- Gráficos ---
    for titulo_g, fig in graficos or []:
        if fig is None:
            continue
        story.append(Paragraph(titulo_g, st_secao))
        story.append(_img_grafico(fig))
        story.append(Spacer(1, 8))

    # --- Tabelas ---
    for titulo_t, df in tabelas or []:
        t = _tabela_df(df)
        if t is None:
            continue
        story.append(Paragraph(titulo_t, st_secao))
        story.append(t)
        story.append(Spacer(1, 10))

    doc.build(story)
    return buffer.getvalue()


def botao_exportar_pagina(nome, titulo, subtitulo="", kpis=None, tabelas=None, graficos=None):
    """Botão que gera o PDF da página inteira e oferece o download."""
    import streamlit as st

    if st.button("📄 Exportar página (PDF)", key=f"btn_pdf_pagina_{nome}"):
        try:
            pdf = gerar_pdf_pagina(titulo, subtitulo, kpis, tabelas, graficos)
            st.session_state[f"pdf_pagina_{nome}"] = pdf
        except Exception as e:
            st.error(f"Erro ao gerar PDF: {e}")

    pdf = st.session_state.get(f"pdf_pagina_{nome}")
    if pdf:
        st.download_button(
            "⬇️ Baixar PDF",
            data=pdf,
            file_name=f"{nome}.pdf",
            mime="application/pdf",
            key=f"dl_pdf_pagina_{nome}",
        )
