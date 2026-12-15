"""Controles numericos y de estructura; no equivalen a validacion geotecnica."""
from __future__ import annotations
from collections import Counter
from typing import Iterable

import fitz

from .geotech import LithoInterval


def check_intervals(intervals: list[LithoInterval], tolerance_m: float = 0.02) -> list[dict]:
    issues: list[dict] = []
    if not intervals:
        return [{"severity":"ERROR", "code":"SIN_INTERVALOS", "page":None,
                 "message":"No se han detectado intervalos explicitos en el area configurada"}]
    if intervals[0].top_m > tolerance_m:
        issues.append({"severity":"AVISO", "code":"INICIO_NO_CERO", "page":None,
                       "message":f"El primer intervalo comienza a {intervals[0].top_m:.2f} m, no en 0,00 m"})
    for it in intervals:
        if it.thickness_m <= 0:
            issues.append({"severity":"ERROR", "code":"ESPESOR_INVALIDO", "page":it.source_pages[0],
                           "message":f"Espesor no positivo {it.top_m:g}-{it.bottom_m:g} m"})
        if not it.description.strip():
            issues.append({"severity":"AVISO", "code":"SIN_DESCRIPCION", "page":it.source_pages[0],
                           "message":f"Intervalo {it.top_m:g}-{it.bottom_m:g} m sin descripcion"})
    for prev, cur in zip(intervals, intervals[1:]):
        delta = round(cur.top_m - prev.bottom_m, 4)
        if delta > tolerance_m:
            issues.append({"severity":"AVISO", "code":"HUECO", "page":cur.source_pages[0],
                           "message":f"Hueco de {delta:.2f} m entre {prev.bottom_m:.2f} y {cur.top_m:.2f} m"})
        elif delta < -tolerance_m:
            issues.append({"severity":"ERROR", "code":"SOLAPE", "page":cur.source_pages[0],
                           "message":f"Solape de {-delta:.2f} m: {prev.top_m:.2f}-{prev.bottom_m:.2f} y {cur.top_m:.2f}-{cur.bottom_m:.2f} m"})
    return issues


def pdf_diagnostics(doc: fitz.Document) -> list[dict]:
    out=[]
    for idx, page in enumerate(doc, 1):
        paths=page.get_drawings(extended=True)
        curves=sum(1 for path in paths for itm in path.get("items", []) if itm[0] in ("c", "qu"))
        chars=len(page.get_text())
        images=len(page.get_images(full=True))
        out.append({"page":idx, "text_characters":chars, "vector_paths":len(paths),
                    "curve_segments":curves, "images":images,
                    "vector":len(paths)>0, "digital_text":chars>10})
    return out


def check_graphics(diagnostics: list[dict]) -> list[dict]:
    issues=[]
    for p in diagnostics:
        if not p["digital_text"]:
            issues.append({"severity":"AVISO", "code":"SIN_TEXTO_DIGITAL", "page":p["page"],
                           "message":"Sin texto digital suficiente; no se aplica OCR"})
        if not p["vector"]:
            issues.append({"severity":"AVISO", "code":"SIN_VECTORES", "page":p["page"],
                           "message":"No se detectan vectores; el conversor grafico no vectoriza mapas de bits"})
        if p["curve_segments"]:
            issues.append({"severity":"AVISO", "code":"CURVAS_NO_RECONSTRUIDAS", "page":p["page"],
                           "message":f"{p['curve_segments']} segmentos curvos del PDF no se reconstruyen como curvas CAD en la conversion grafica"})
    return issues


def summary_counts(issues: list[dict]) -> dict[str, int]:
    c=Counter(issue.get("severity", "INFO") for issue in issues)
    return {"ERROR":c["ERROR"],"AVISO":c["AVISO"],"INFO":c["INFO"]}
