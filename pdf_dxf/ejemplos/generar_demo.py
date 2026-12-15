"""Genera un PDF sintético para probar la aplicación sin información real."""
from __future__ import annotations

import fitz


def crear_pdf_demo() -> bytes:
    """Devuelve un PDF A3 de una hoja con intervalos y geometría editables."""
    with fitz.open() as doc:
        page = doc.new_page(width=1190.55, height=841.89)
        page.insert_text((100, 65), "SONDEO DEMO-S01 | EJEMPLO SINTETICO", fontsize=18)
        page.insert_text((100, 88), "DATOS FICTICIOS - SIN VALOR GEOTECNICO", fontsize=12, color=(0.8, 0.1, 0.1))
        page.insert_text((140, 198), "0,00 m. - 1,20 m. Arcillas limosas marrones (dato sintetico).", fontsize=10)
        page.insert_text((140, 246), "1,20 m. - 3,50 m. Arenas finas (dato sintetico).", fontsize=10)
        page.insert_text((140, 294), "3,50 m. - 5,00 m. Margas grises (dato sintetico).", fontsize=10)
        page.draw_rect(fitz.Rect(115, 145, 460, 425), color=(0, 0, 0))
        page.draw_line(fitz.Point(115, 225), fitz.Point(460, 225), color=(0.3, 0.3, 0.3))
        page.draw_line(fitz.Point(115, 270), fitz.Point(460, 270), color=(0.3, 0.3, 0.3))
        return doc.tobytes()


if __name__ == "__main__":
    from pathlib import Path
    Path(__file__).with_name("sondeo_demo_sintetico.pdf").write_bytes(crear_pdf_demo())
