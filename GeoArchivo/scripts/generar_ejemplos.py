from contextlib import closing
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Table, TableStyle

ROOT = Path(__file__).resolve().parents[1] / "ejemplos"
GREEN = colors.HexColor("#245340")
GRAY = colors.HexColor("#54645b")
ORIGIN = 47


def head(c, title, subtitle, no):
    c.setFillColor(GREEN)
    c.rect(0, 796, 595, 46, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.white)
    c.drawString(ORIGIN, 815, "GEOARCHIVO / DEMOSTRACIÓN SINTÉTICA")
    c.setFillColor(GREEN)
    c.setFont("Helvetica-Bold", 23)
    c.drawString(ORIGIN, 755, title)
    c.setFont("Helvetica", 11)
    c.setFillColor(GRAY)
    c.drawString(ORIGIN, 730, subtitle)
    c.setStrokeColor(colors.HexColor("#bed1c4"))
    c.line(ORIGIN, 62, 548, 62)
    c.setFont("Helvetica", 9)
    c.drawString(
        ORIGIN,
        45,
        "Datos ficticios. Preparado para verificar la extracción documental.",
    )
    c.drawRightString(548, 45, f"Página {no}")


def labels(c, items, top=685):
    t = c.beginText(ORIGIN, top)
    t.setFont("Helvetica", 13)
    t.setFillColor(colors.black)
    t.setLeading(22)
    for line in items:
        t.textLine(line)
    c.drawText(t)


def grid(c, rows, widths, top):
    tab = Table(rows, colWidths=widths, rowHeights=[29] * len(rows))
    tab.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f1e9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#789484")),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    _, height = tab.wrap(520, 700)
    tab.drawOn(c, ORIGIN, top - height)


def digital():
    c = Canvas(str(ROOT / "informe_digital_sintetico.pdf"), pagesize=A4, invariant=1)
    c.setTitle("Informe digital sintético de GeoArchivo PDF")
    head(
        c,
        "Inventario de reconocimientos",
        "Campaña ficticia. Coordenadas de prueba en metros.",
        1,
    )
    labels(c, ["Sistema de referencia: EPSG:25830"])
    grid(
        c,
        [
            ["Código", "Tipo", "Este (m)", "Norte (m)", "Prof. total (m)", "Cota (m)"],
            ["PDF-S01", "Sondeo", "368.420,50", "4.063.715,25", "18,50", "25,40"],
            ["PDF-C01", "Calicata", "368.730,00", "4.063.590,00", "4,00", "24,60"],
        ],
        [75, 65, 84, 92, 96, 72],
        640,
    )
    labels(
        c,
        [
            "El inventario se completa con las fichas y resultados de las páginas siguientes."
        ],
        512,
    )
    c.showPage()
    head(c, "Sondeo PDF-S01", "Ficha geotécnica sintética", 2)
    labels(
        c,
        [
            "Campaña: Demostración digital",
            "Fecha de ejecución: 14/03/2025",
            "Nivel freático (m): 7,10",
        ],
    )
    grid(
        c,
        [
            ["Desde (m)", "Hasta (m)", "Litología", "Descripción"],
            ["0,00", "1,20", "Relleno", "Relleno heterogéneo de origen ficticio"],
            ["1,20", "5,50", "Arena", "Arena fina de color ocre"],
            ["5,50", "13,20", "Arcilla", "Arcilla parda con fracción limosa"],
            ["13,20", "18,50", "Grava", "Grava con matriz arenosa"],
        ],
        [86, 86, 100, 228],
        606,
    )
    grid(
        c,
        [
            ["Ensayo", "Parámetro", "Valor", "Unidad", "Desde (m)", "Muestra"],
            ["SPT", "N30", "14", "golpes/30 cm", "3,00", "SPT-01"],
            ["SPT", "N30", "28", "golpes/30 cm", "9,00", "SPT-02"],
            ["Atterberg", "IP", "18,20", "%", "7,50", "MI-01"],
        ],
        [98, 81, 61, 97, 79, 80],
        416,
    )
    c.showPage()
    head(
        c,
        "Calicata PDF-C01",
        "Ficha geotécnica sintética. El informe no registra resultados para esta ficha.",
        3,
    )
    labels(c, ["Campaña: Demostración digital", "Fecha de ejecución: 15/03/2025"])
    grid(
        c,
        [
            ["Desde (m)", "Hasta (m)", "Litología", "Descripción"],
            ["0,00", "0,60", "Relleno", "Relleno con grava fina"],
            ["0,60", "4,00", "Limo", "Limo arenoso"],
        ],
        [86, 86, 100, 228],
        606,
    )
    c.showPage()
    c.save()


def scanned_page():
    buffer = BytesIO()
    c = Canvas(buffer, pagesize=A4, invariant=1)
    head(c, "Sondeo MIX-S01", "Página rasterizada de una ficha sintética.", 2)
    labels(
        c,
        [
            "Sistema de referencia: WGS 84",
            "Latitud: 36.71465",
            "Longitud: -4.47789",
            "Profundidad total (m): 12,40",
            "Cota de boca (m): 20,50",
            "Campaña: Demostracion mixta",
            "Fecha de ejecucion: 16/03/2025",
            "Nivel freatico (m): 6,60",
        ],
        700,
    )
    labels(
        c,
        [
            "Estratigrafía:",
            "0,00 a 2,40 m  Arena",
            "2,40 a 12,40 m  Arcilla",
            "SPT a 5,00 m: N30 = 17 golpes/30 cm",
        ],
        485,
    )
    c.showPage()
    c.save()
    with pdfium.PdfDocument(buffer.getvalue()) as pdf:
        with closing(pdf[0]) as p:
            with closing(p.render(scale=3)) as bitmap:
                bio = BytesIO()
                bitmap.to_pil().convert("L").save(bio, format="PNG")
                bio.seek(0)
                return bio


def mixed():
    c = Canvas(str(ROOT / "informe_mixto_sintetico.pdf"), pagesize=A4, invariant=1)
    c.setTitle("Informe mixto sintético de GeoArchivo PDF")
    head(
        c,
        "Demostración con OCR",
        "Incluye una ficha rasterizada y una calicata con datos incompletos.",
        1,
    )
    labels(
        c,
        [
            "La página 2 contiene una imagen sin capa de texto.",
            "La página 3 permite comprobar el bloqueo por datos obligatorios ausentes.",
        ],
    )
    c.showPage()
    img = scanned_page()
    c.drawImage(ImageReader(img), 0, 0, width=A4[0], height=A4[1])
    c.showPage()
    head(
        c,
        "Calicata MIX-C02",
        "Reconocimiento ficticio con datos obligatorios omitidos intencionadamente.",
        3,
    )
    labels(
        c,
        [
            "Campaña: Demostración mixta",
            "Fecha de ejecución: 16/03/2025",
            "Cota de boca (m): 24,10",
        ],
    )
    c.showPage()
    c.save()


if __name__ == "__main__":
    digital()
    mixed()
