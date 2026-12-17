"""Exportación en memoria. Cada descarga recibe los datos de su propia sesión."""

from io import BytesIO

MIME_WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def pdf(html):
    from weasyprint import HTML

    return HTML(string=html).write_pdf()


def word(nombre, aviso, tablas, media, notas, figuras):
    from cairosvg import svg2png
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
        png = svg2png(bytestring=svg.encode(), scale=3, background_color="white")
        par.add_run().add_picture(BytesIO(png), width=Cm(12.2))
    destino = BytesIO()
    doc.save(destino)
    return destino.getvalue()
