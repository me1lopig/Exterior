"""Exportación en memoria. Cada descarga recibe los datos de su propia sesión."""

from io import BytesIO

MIME_WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def fuentes():
    from pathlib import Path
    import reportlab

    raiz = Path("/usr/share/fonts/truetype/dejavu")
    if all((raiz / f).exists() for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")):
        return "DejaVu Sans", [
            str(raiz / f) for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
        ]
    raiz = Path(reportlab.__file__).parent / "fonts"
    return "Bitstream Vera Sans", [str(raiz / f) for f in ("Vera.ttf", "VeraBd.ttf")]


def pdf(nombre, aviso, tablas, media, notas, figuras):
    """Crea el PDF con tablas nativas y curvas vectoriales, sin navegador."""
    from html import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Table,
        TableStyle,
        PageBreak,
        Spacer,
    )
    from svglib.svglib import svg2rlg

    familia, rutas = fuentes()
    for alias, ruta in zip(("GeoTexto", "GeoTitulo"), rutas):
        if alias not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(alias, ruta))

    def texto(x):
        s = str(x)
        if familia.startswith("Bitstream"):
            s = s.translate(
                str.maketrans(
                    {
                        "γ": "gamma",
                        "Γ": "Gamma",
                        "ν": "nu",
                        "φ": "phi",
                        "β": "beta",
                        "₀": "0",
                        "₁": "1",
                        "ᵥ": "v",
                        "′": "'",
                        "≤": "<=",
                        "≥": ">=",
                        "−": "-",
                    }
                )
            )
        return escape(s)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        title=nombre + " en suelos",
        leftMargin=34,
        rightMargin=34,
        topMargin=35,
        bottomMargin=34,
    )
    tinta = colors.HexColor("#173c48")
    verde = colors.HexColor("#175668")

    def estilo(tipo, size, negrita=False, color=tinta):
        return ParagraphStyle(
            tipo,
            fontName="GeoTitulo" if negrita else "GeoTexto",
            fontSize=size,
            leading=size + 2,
            textColor=color,
        )

    normal = estilo("nota", 9)
    titulo = estilo("titulo", 13, True, verde)
    fila = estilo("fila", 8.5)
    cab = estilo("cab", 8.5, True, colors.white)

    def marco(canvas, doc):
        canvas.setFont("GeoTitulo", 8)
        canvas.setFillColor(verde)
        canvas.drawString(
            40,
            doc.pagesize[1] - 25,
            "CIMENTACIONES EN SUELOS    /    " + nombre.upper(),
        )
        canvas.drawRightString(
            doc.pagesize[0] - 40, 20, f"Réplica de ensayo    /    {doc.page}"
        )

    story = []
    for i, (rotulo, df) in enumerate(tablas):
        if i in (1, 5):
            story.append(PageBreak())
        story.extend([Paragraph(texto(rotulo), titulo), Spacer(1, 5)])
        if not i:
            story.extend([Paragraph(texto(aviso), normal), Spacer(1, 6)])
        rows = [[Paragraph(texto(x), cab) for x in df.columns]]
        for r in df.round(6).itertuples(index=False, name=None):
            rows.append([Paragraph(texto(x), fila) for x in r])
        pad = 1.5 if not i else 3
        t = Table(
            rows,
            colWidths=[(doc.width - 14) / len(df.columns)] * len(df.columns),
            repeatRows=1,
        )
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), verde),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.HexColor("#EBF3F4"), colors.HexColor("#F8FAFA")],
                    ),
                    ("TOPPADDING", (0, 0), (-1, -1), pad),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
                ]
            )
        )
        story.extend([t, Spacer(1, 8)])
    if media:
        story.extend([Paragraph(texto(media), normal), Spacer(1, 9)])
    story.append(Paragraph("Hipótesis y limitaciones", titulo))
    for nota in notas:
        story.extend([Spacer(1, 7), Paragraph(texto(nota), normal)])
    story.extend(
        [
            PageBreak(),
            Paragraph("Presiones y balasto", titulo),
            Spacer(1, 7),
            Paragraph(
                "Los círculos huecos señalan la presión de servicio en cada ancho. Las líneas unen los valores calculados.",
                normal,
            ),
            Spacer(1, 12),
        ]
    )
    dibujos = []
    for svg in figuras:
        dibujo = svg2rlg(BytesIO(svg.encode()))
        escala = (doc.width - 50) / 2 / dibujo.width
        dibujo.scale(escala, escala)
        dibujo.width *= escala
        dibujo.height *= escala
        dibujos.append(dibujo)
    if len(dibujos) % 2:
        dibujos.append("")
    story.append(
        Table(
            [dibujos[i : i + 2] for i in range(0, len(dibujos), 2)],
            colWidths=[(doc.width - 20) / 2] * 2,
        )
    )
    doc.build(story, onFirstPage=marco, onLaterPages=marco)
    return buf.getvalue()


def word(nombre, aviso, tablas, media, notas, figuras):
    from resvg_py import svg_to_bytes

    familia, rutas = fuentes()
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    doc.core_properties.title = f"{nombre} en suelos"
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    sec.left_margin = sec.right_margin = Cm(1.6)
    sec.top_margin = sec.bottom_margin = Cm(1.6)
    sec.header_distance = sec.footer_distance = Cm(0.65)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    normal.font.color.rgb = RGBColor.from_string("173C48")
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1
    head = sec.header.paragraphs[0].add_run(
        "CIMENTACIONES EN SUELOS    /    " + nombre.upper()
    )
    head.bold = True
    head.font.size = Pt(9)
    pie = sec.footer.paragraphs[0]
    pie.alignment = 2
    pie.add_run("Réplica de ensayo     /     ")
    campo = OxmlElement("w:fldSimple")
    campo.set(qn("w:instr"), "PAGE")
    pie._p.append(campo)

    def titulo(texto, pagina=False):
        h = doc.add_heading(texto, level=1 if pagina else 2)
        h.paragraph_format.page_break_before = pagina
        h.paragraph_format.space_before = Pt(0 if pagina else 6)
        h.paragraph_format.space_after = Pt(4)
        h.runs[0].font.size = Pt(16 if pagina else 12)

    def tabla(df, entrada=False):
        t = doc.add_table(rows=0, cols=len(df.columns))
        t.autofit = False
        for col in t.columns:
            col.width = Cm(26.4 / len(df.columns))
        for i, valores in enumerate(
            [df.columns, *df.round(6).itertuples(index=False, name=None)]
        ):
            row = t.add_row()
            tr = row._tr.get_or_add_trPr()
            tr.append(OxmlElement("w:cantSplit"))
            if not i:
                tr.append(OxmlElement("w:tblHeader"))
            for j, (celda, valor) in enumerate(zip(row.cells, valores)):
                fondo = OxmlElement("w:shd")
                fondo.set(
                    qn("w:fill"),
                    "175668" if not i else ("EBF3F4" if i % 2 else "F8FAFA"),
                )
                celda._tc.get_or_add_tcPr().append(fondo)
                par = celda.paragraphs[0]
                par.alignment = 2 if j and not entrada else 0
                par.paragraph_format.space_before = par.paragraph_format.space_after = (
                    Pt(1 if entrada else 2)
                )
                txt = (
                    str(valor).replace(".", ",")
                    if isinstance(valor, float)
                    else str(valor)
                )
                run = par.add_run(txt)
                run.font.size = Pt(9)
                if not i:
                    run.bold = True
                    run.font.color.rgb = RGBColor.from_string("FFFFFF")

    titulo(f"{nombre} · Datos del cálculo", True)
    doc.add_paragraph(aviso).paragraph_format.space_after = Pt(6)
    tabla(tablas[0][1], True)
    for i, (rotulo, df) in enumerate(tablas[1:], 1):
        titulo(rotulo, i in (1, 5))
        tabla(df)
    if media:
        doc.add_paragraph(media).paragraph_format.space_before = Pt(6)
    titulo("Hipótesis y limitaciones")
    for nota in notas:
        doc.add_paragraph("•  " + nota).paragraph_format.space_after = Pt(5)
    titulo("Presiones y balasto", True)
    doc.add_paragraph(
        "Los círculos huecos señalan la presión de servicio en cada ancho. Las líneas unen los valores calculados."
    )
    panel = doc.add_table(rows=(len(figuras) + 1) // 2, cols=2)
    panel.autofit = False
    for i, svg in enumerate(figuras):
        par = panel.cell(i // 2, i % 2).paragraphs[0]
        par.paragraph_format.space_before = Pt(6)
        png = svg_to_bytes(
            svg_string=svg,
            zoom=3,
            background="white",
            skip_system_fonts=True,
            font_files=rutas,
            sans_serif_family=familia,
            font_family=familia,
        )
        par.add_run().add_picture(BytesIO(png), width=Cm(12.2))
    destino = BytesIO()
    doc.save(destino)
    return destino.getvalue()
