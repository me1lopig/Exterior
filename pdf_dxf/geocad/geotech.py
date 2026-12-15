"""Extraccion geotecnica trazable de intervalos litologicos explicitos en PDF.

Solo interpreta expresiones de intervalo del tipo 0,00 m. - 0,70 m.
No extrapola profundidades ni reconoce ensayos aun.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
import unicodedata

import fitz

VERSION = "regex_litologia_0.2"
INTERVAL_REGEX = re.compile(
    r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2}))\s*m\s*\.?\s*[-–—]\s*"
    r"(\d{1,3}(?:[.,]\d{1,2}))\s*m\s*\.?(?!\d)",
    re.IGNORECASE,
)


@dataclass
class LithoInterval:
    top_m: float
    bottom_m: float
    description: str
    source_pages: list[int] = field(default_factory=list)
    pdf_bbox: list[float] = field(default_factory=list)
    visual_group: str = "sin clasificar"
    extraction_method: str = VERSION

    @property
    def thickness_m(self) -> float:
        return round(self.bottom_m - self.top_m, 4)

    def as_dict(self) -> dict:
        return {**asdict(self), "thickness_m": self.thickness_m}


def normalize_text(raw: str) -> str:
    """Normalizacion limitada para PDF con ligaduras, conservando la fuente aparte."""
    txt = unicodedata.normalize("NFKC", raw)
    # En la fuente del ejemplo la ligadura "ti" se extrae como Ɵ.
    txt = txt.replace("Ɵ", "ti").replace("Ɵ", "ti")
    return " ".join(txt.replace("\n", " ").replace("\r", " ").split())


def visual_group(description: str) -> str:
    """Etiqueta grafica heuristica, NO clasificacion geotecnica validada."""
    d = description.casefold()
    if "margocaliza" in d or "margo-caliza" in d:
        return "margocaliza"
    for key, label in (
        ("caliza", "caliza"), ("marga", "marga"),
        ("arcill", "arcilla"), ("limo", "limo"),
        ("aren", "arena"), ("grav", "grava"),
    ):
        if key in d:
            return label
    return "otros"


def extract_intervals(
    doc: fitz.Document,
    bbox_fraction: tuple[float, float, float, float] = (0.105, 0.20, 0.39, 0.91),
) -> tuple[list[LithoInterval], list[dict]]:
    """Retorna intervalos y incidencias de duplicados/contenido ambiguo.

    La ventana x0,y0,x1,y1 esta referida al ancho y alto de pagina (0..1).
    La posicion del inicio del bloque debe caer dentro de esa ventana.
    """
    found: dict[tuple[int, int], LithoInterval] = {}
    issues: list[dict] = []
    for page_num, page in enumerate(doc, 1):
        win = fitz.Rect(
            bbox_fraction[0] * page.rect.width,
            bbox_fraction[1] * page.rect.height,
            bbox_fraction[2] * page.rect.width,
            bbox_fraction[3] * page.rect.height,
        )
        for block in page.get_text("blocks"):
            x0, y0, x1, y1, content = block[:5]
            if not (win.x0 <= x0 <= win.x1 and win.y0 <= y0 <= win.y1):
                continue
            txt = normalize_text(content)
            matches = list(INTERVAL_REGEX.finditer(txt))
            for k, m in enumerate(matches):
                top = float(m.group(1).replace(",", "."))
                bottom = float(m.group(2).replace(",", "."))
                if top < 0 or bottom <= top or bottom > 1000:
                    issues.append({"severity": "ERROR", "code": "INTERVALO_INVALIDO", "page": page_num,
                                   "message": f"Intervalo descartado: {m.group(0)}"})
                    continue
                end = matches[k+1].start() if k+1 < len(matches) else len(txt)
                desc = txt[m.end():end].strip(" .;-–")
                if len(desc) < 3:
                    issues.append({"severity": "AVISO", "code": "DESCRIPCION_CORTA", "page": page_num,
                                   "message": f"Intervalo {top:g}-{bottom:g} m sin descripcion clara"})
                key = (round(top * 100), round(bottom * 100))
                obj = LithoInterval(top, bottom, desc, [page_num], [round(v, 2) for v in (x0,y0,x1,y1)],
                                    visual_group(desc))
                if key in found:
                    previous = found[key]
                    if page_num not in previous.source_pages:
                        previous.source_pages.append(page_num)
                    if len(desc) > len(previous.description):
                        previous.description = desc
                        previous.pdf_bbox = obj.pdf_bbox
                        previous.visual_group = obj.visual_group
                    if desc and previous.description and normalize_text(desc) != normalize_text(previous.description):
                        issues.append({"severity": "INFO", "code": "DUPLICADO_VARIANTE", "page": page_num,
                                       "message": f"Intervalo repetido {top:.2f}-{bottom:.2f} m con descripcion variante; se conserva la mas larga"})
                else:
                    found[key] = obj
    intervals = sorted(found.values(), key=lambda a: (a.top_m, a.bottom_m))
    return intervals, issues


def parse_filename_sondeo(filename: str) -> str:
    m = re.search(r"Sondeo[_\s-]*(CC[-_]?S\d+'?)", filename, re.IGNORECASE)
    return m.group(1).replace("_", "-") if m else filename.rsplit(".", 1)[0][:50]
