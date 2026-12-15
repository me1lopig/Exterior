"""DXF geotecnico a escala vertical, sin inferir datos ausentes.

Las etiquetas visuales son un apoyo para editar, NO clasificacion normativa.
"""
from __future__ import annotations
import math
from pathlib import Path

import ezdxf

from .geotech import LithoInterval

RGB = {
    "arcilla":(180,145,115), "limo":(211,179,128), "arena":(223,194,107),
    "grava":(177,165,145), "marga":(158,165,157),
    "margocaliza":(160,181,180), "caliza":(184,192,204), "otros":(200,200,200),
    "sin clasificar":(200,200,200),
}


def _tc(rgb):
    return rgb[0]*65536 + rgb[1]*256 + rgb[2]


def _txt(ms, label: str, x: float, y: float, layer: str, size=2.4):
    value=label.replace("\n", " ").replace("\r", " ")
    if not value: return
    ms.add_text(value, dxfattribs={"layer":layer,"height":size,"insert":(x,y),"color":7})


def write_semantic_dxf(path: Path, borehole: str, intervals: list[LithoInterval], scale_mm_m=5.0):
    """Una columna a escala en mm/m con tabla lateral de descripciones abreviadas.

    Descripciones integras: CSV/JSON y XDATA GEOCAD en la entidad rectangulo.
    """
    if not intervals:
        return None
    scale=float(scale_mm_m)
    if not (1 <= scale <= 20):
        raise ValueError("Escala mm/m fuera de [1,20]")
    d=ezdxf.new("R2013", setup=True)
    d.header["$INSUNITS"]=4
    d.header["$MEASUREMENT"]=1
    for layer, color in [("GEO_CONTORNOS",7),("GEO_COLORES",8),("GEO_COTAS",7),
                         ("GEO_ETIQUETAS",7),("GEO_TITULOS",7)]:
        d.layers.new(layer, dxfattribs={"color":color})
    d.appids.new("GEOCAD")
    ms=d.modelspace()
    deepest=max(it.bottom_m for it in intervals)
    top_y=max(270.0, deepest*scale+50.0)
    x0,x1=34.0,68.0
    _txt(ms, f"SONDEO {borehole} | COLUMNA GEOTECNICA",12,top_y+16,"GEO_TITULOS",4.3)
    _txt(ms, f"Profundidad en m; escala vertical {scale:g} mm/m",12,top_y+9,"GEO_TITULOS",2.2)
    _txt(ms, "N  INTERVALO (m)   GRUPO VISUAL (orientativo)",95,top_y+8,"GEO_TITULOS",2.6)
    for n,it in enumerate(intervals, 1):
        yt=top_y-it.top_m*scale
        yb=top_y-it.bottom_m*scale
        rect=ms.add_lwpolyline([(x0,yb),(x1,yb),(x1,yt),(x0,yt)],close=True,
                               dxfattribs={"layer":"GEO_CONTORNOS", "color":7})
        # XDATA conserva descripcion completa incluso si no cabe sobre el dibujo.
        xdata=[(1000,"GEO_INTERVAL"),(1040,float(it.top_m)),(1040,float(it.bottom_m))]
        chunk=""
        for ch in it.description:
            if len((chunk+ch).encode("utf-8"))>190:
                xdata.append((1000,chunk))
                chunk=""
            chunk+=ch
        if chunk:
            xdata.append((1000,chunk))
        rect.set_xdata("GEOCAD",xdata)
        h=ms.add_hatch(dxfattribs={"layer":"GEO_COLORES"})
        h.set_solid_fill(rgb=RGB.get(it.visual_group,RGB["otros"]))
        h.paths.add_polyline_path([(x0,yb),(x1,yb),(x1,yt),(x0,yt)],is_closed=True)
        if it.thickness_m*scale>=3.5:
            _txt(ms,str(n),x0+2,(yt+yb)/2-0.7,"GEO_ETIQUETAS",2.4)
        # tabla de intervalos aparte para evitar solapes si el espesor es pequeno
        ty=top_y-7.0*n
        _txt(ms,f"{n:02d}  {it.top_m:6.2f}-{it.bottom_m:6.2f}  {it.visual_group}",95,ty,
             "GEO_ETIQUETAS",2.3)
    # Marcas de profundidad con geometria a escala.
    for depth in range(0,math.ceil(deepest)+1,5):
        yy=top_y-depth*scale
        ms.add_line((x0-5,yy),(x0,yy),dxfattribs={"layer":"GEO_COTAS"})
        _txt(ms, f"{depth:g}",x0-14,yy-1,"GEO_COTAS",2.4)
    _txt(ms,"COLORES ORIENTATIVOS - DESCRIPCIONES COMPLETAS EN CSV/JSON Y XDATA",12,
         top_y-deepest*scale-13,"GEO_TITULOS",2.0)
    _txt(ms,"EXTRACCION AUTOMATICA: VALIDAR CON EL REGISTRO ORIGINAL",12,
         top_y-deepest*scale-19,"GEO_TITULOS",2.0)
    path.parent.mkdir(parents=True,exist_ok=True)
    d.saveas(path)
    a=d.audit()
    return {"file":str(path),"audit_errors":len(a.errors),"entity_count":len(ms),
            "intervals":len(intervals)}
