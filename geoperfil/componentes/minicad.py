"""Envoltorio Python del miniCAD geologico basado en SVG."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit.components.v1 as components

from perfil_geologico.calculos.zonas import linea_terreno, base_dominio
from perfil_geologico.calculos.dpsh import curvas_dpsh, distribucion_curvas, limite_grafico_dpsh, escalas_individuales
from perfil_geologico.modelos.dominio import Contacto
from perfil_geologico.calculos.laboratorio import texto_laboratorio, LABORATORIO_PREDETERMINADO


_componente = components.declare_component(
    "minicad_geologico",
    path=str(Path(__file__).with_name("minicad_frontend")),
)


def _rectangulos_sondeos(
    sondeos: pd.DataFrame,
    intervalos: pd.DataFrame,
    unidades: pd.DataFrame,
) -> tuple[list[dict], list[dict]]:
    colores = dict(zip(unidades["unidad_id"].astype(str), unidades["color"].astype(str)))
    rectangulos: list[dict] = []
    observados: list[dict] = []
    if sondeos.empty:
        return rectangulos, observados
    ancho = max(float(sondeos["s_m"].max() - sondeos["s_m"].min()) * 0.006, 0.45)
    for sondeo in sondeos.itertuples(index=False):
        grupo = intervalos[intervalos["sondeo_id"] == sondeo.sondeo_id].sort_values("desde_m")
        tramos = list(grupo.itertuples(index=False))
        for indice, tramo in enumerate(tramos):
            techo = float(sondeo.cota_boca_m) - float(tramo.desde_m)
            muro = float(sondeo.cota_boca_m) - float(tramo.hasta_m)
            rectangulos.append(
                {
                    "s0": float(sondeo.s_m) - ancho,
                    "s1": float(sondeo.s_m) + ancho,
                    "z0": muro,
                    "z1": techo,
                    "color": colores.get(str(tramo.unidad_id), "#C7CBD1"),
                    "unidad_id": str(tramo.unidad_id),
                    "sondeo_id": str(sondeo.sondeo_id),
                    "tipo_reconocimiento": str(getattr(sondeo,"tipo_reconocimiento","Sondeo")),
                }
            )
            if indice > 0:
                superior = tramos[indice - 1]
                interfaz_id = f"{sondeo.sondeo_id}:I{indice:03d}"
                observados.append(
                    {
                        "s_m": float(sondeo.s_m),
                        "z_m": techo,
                        "referencia": str(sondeo.sondeo_id),
                        "interfaz_id": interfaz_id,
                        "profundidad_m": float(tramo.desde_m),
                        "unidad_superior": str(superior.unidad_id),
                        "unidad_inferior": str(tramo.unidad_id),
                    }
                )
    return rectangulos, observados


def rotulos_minicad(sondeos, spt=None, muestras=None, laboratorio=None, campos=None):
    """Registros de solo lectura, anclados al PK y cota reales del reconocimiento."""
    ubicaciones = {str(r.sondeo_id):(float(r.s_m),float(r.cota_boca_m)) for r in sondeos.itertuples(index=False)}
    resultados = []
    def agregar(r, identificador, etiqueta, capa, lado, color):
        if str(identificador) not in ubicaciones: return
        x,z = ubicaciones[str(identificador)]
        y = z-float(r.profundidad_m)
        if not np.isfinite(x) or not np.isfinite(y) or not etiqueta: return
        resultados.append(dict(s_m=x,z_m=y,sondeo_id=str(identificador),texto=etiqueta,capa=capa,lado=lado,color=color))
    for r in spt.itertuples(index=False) if spt is not None else []:
        agregar(r,r.sondeo_id,'SPT '+str(r.secuencia),'spt',1,'#365E9C')
    for r in muestras.itertuples(index=False) if muestras is not None else []:
        agregar(r,r.reconocimiento,str(r.tipo)+' '+str(r.unidad_geotecnica),'muestras',-1,'#855F2E')
    seleccion = LABORATORIO_PREDETERMINADO if campos is None else campos
    for r in laboratorio.itertuples(index=False) if laboratorio is not None else []:
        if r.tipo == 'SPT' and not texto_laboratorio(r,[k for k in seleccion if k not in ('unidad_geotecnica','uscs')]):
            continue
        agregar(r,r.reconocimiento,texto_laboratorio(r,seleccion),'laboratorio',1,'#6A5B4B')
    return resultados


def modelo_minicad(
    sondeos: pd.DataFrame,
    intervalos: pd.DataFrame,
    unidades: pd.DataFrame,
    contactos: list[Contacto],
    zonas: list[dict],
    dpsh: pd.DataFrame,
    lecturas_dpsh: pd.DataFrame,
    escala_dpsh: float = 0.12,
    contactos_referencia: list[Contacto] | None = None,
    exageracion_vertical: float | None = None,
    terreno_puntos: pd.DataFrame | None = None,
    capas: dict[str, bool] | None = None,
    texto_general_pt: int = 10,
    texto_ensayos_pt: int = 9,
    spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None,
    laboratorio: pd.DataFrame | None = None,
    campos_laboratorio: list[str] | None = None,
) -> dict:
    """Convierte el proyecto al modelo JSON del lienzo."""
    s_terreno, z_terreno = linea_terreno(sondeos, terreno_puntos)
    rectangulos, observados = _rectangulos_sondeos(sondeos, intervalos, unidades)
    base = base_dominio(sondeos, dpsh, terreno_puntos=terreno_puntos)
    zmax = float(max(float(z_terreno.max()), float(sondeos["cota_boca_m"].max()) if not sondeos.empty else -np.inf,
                     float(dpsh["cota_inicio_m"].max()) if len(dpsh) else -np.inf)) + 1.5
    xmin, xmax = float(s_terreno.min()), float(s_terreno.max())
    margen_x = max((xmax - xmin) * 0.04, 2.0)
    escala_segura, sentidos = distribucion_curvas(dpsh, lecturas_dpsh, escala_dpsh,
                                                   sondeos, (xmin,xmax))
    xmax_grafico=limite_grafico_dpsh(dpsh,lecturas_dpsh,escala_segura,(xmin,xmax))
    escalas=escalas_individuales(dpsh,lecturas_dpsh,escala_segura,(xmin,xmax),sondeos)
    ymin=min([base-1.0]+[r['titulo_y']-.3 for r in escalas]) if (capas or {}).get('escalas_penetracion',True) and (capas or {}).get('penetracion',True) else base-1.0
    return {
        "bounds": {"xmin": xmin - margen_x, "xmax": max(xmax + margen_x,xmax_grafico), "ymin": ymin, "ymax": zmax},
        "escalas_dpsh": escalas,
        "dominio": {"xmin": xmin, "xmax": xmax, "base": base,
                     "terreno": [{"s_m": float(s), "z_m": float(z)} for s,z in zip(s_terreno,z_terreno)]},
        "exageracion_vertical": exageracion_vertical,
        "capas": dict(capas) if capas is not None else None,
        "texto_general_pt": int(texto_general_pt),
        "texto_ensayos_pt": int(texto_ensayos_pt),
        "terreno": [{"s_m": float(s), "z_m": float(z)} for s, z in zip(s_terreno, z_terreno)],
        "sondeos": rectangulos,
        "observados": observados,
        "ensayos": rotulos_minicad(sondeos,spt,muestras,laboratorio,campos_laboratorio),
        "contactos": [asdict(contacto) for contacto in contactos],
        "contactos_referencia": [asdict(contacto) for contacto in contactos_referencia or []],
        "zonas": zonas,
        "dpsh": curvas_dpsh(dpsh, lecturas_dpsh, escala_segura, sentidos),
        "escala_penetracion_efectiva": escala_segura,
        "unidades": [
            {"unidad_id": str(fila.unidad_id), "nombre": str(fila.nombre), "color": str(fila.color)}
            for fila in unidades.itertuples(index=False)
        ],
    }


def minicad_geologico(modelo: dict, key: str = "minicad-geologico") -> dict | None:
    """Monta el componente y devuelve contactos/zonas cuando el usuario guarda."""
    return _componente(model=modelo, default=None, key=key)
