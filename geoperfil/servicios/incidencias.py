"""Presentación de incidencias sin alterar el resultado del validador."""
from __future__ import annotations

import re
import pandas as pd

COLUMNAS = ["Gravedad", "Archivo", "Tipo", "Hoja", "Fila", "Reconocimiento", "Mensaje"]
FORMATOS = ("PERFIL1", "BKFL", "DPRG", "ISPT", "ListadoLab")


def tabla_incidencias(avisos=(), errores=(), fuentes=None):
    """Conserva una fila por mensaje. Los metadatos ausentes quedan vacíos."""
    mapa = {}
    if fuentes is not None:
        mapa = {str(r.tipo): str(r.archivo) for r in fuentes.itertuples(index=False)}
    filas = []
    for gravedad, mensajes in (("Error", errores), ("Advertencia", avisos)):
        for mensaje in mensajes:
            mensaje = str(mensaje)
            nivel = gravedad
            archivo = hoja = fila = reconocimiento = ""
            tipo = "Validación"
            m = re.match(r"^(.+?) \(([^)]+)\), hoja (.*?), fila (\d+):\s*(\S+) no figura en PERFIL1\.", mensaje)
            if m:
                archivo, _, hoja, fila, reconocimiento = m.groups()
                tipo = "Sin ubicación"
            else:
                for formato in FORMATOS:
                    if re.match(r"^" + re.escape(formato) + r"(?=[:,\s]|$)", mensaje, re.I):
                        archivo = mapa.get(formato, formato)
                        break
                m = re.search(r"\bfila (\d+)\b", mensaje, re.I)
                if m:
                    fila = m.group(1)
                m = re.match(r"^([^:\s]+\.xlsx)(?:,|:)", mensaje, re.I)
                if not archivo and m:
                    archivo = m.group(1)
                if gravedad == "Advertencia" and (
                    mensaje.startswith("PERFIL1: las estaciones se ordenaron por PK")
                    or mensaje.startswith("DPRG: el subtipo de penetracion no esta documentado")
                    or mensaje.startswith("No se han importado intervalos BKFL")
                    or mensaje.startswith("ISPT no incluido:")
                ):
                    nivel = "Información"
                    tipo = "Información documental"
                elif "descripciones diferentes" in mensaje:
                    tipo = "Descripción de estrato"
                elif "no figura en PERFIL1" in mensaje:
                    tipo = "Sin ubicación"
                elif "secuencia no monotona" in mensaje:
                    tipo = "Secuencia estratigráfica"
                elif "mismo PK" in mensaje:
                    tipo = "Estaciones coincidentes"
                elif "rechazo" in mensaje.lower():
                    tipo = "Rechazo / penetración"
            filas.append([nivel, archivo, tipo, hoja, fila, reconocimiento, mensaje])
    return pd.DataFrame(filas, columns=COLUMNAS)


def resumen_incidencias(tabla):
    return {nivel: int(tabla["Gravedad"].eq(nivel).sum())
            for nivel in ("Error", "Advertencia", "Información")}


def csv_incidencias(tabla):
    """CSV íntegro; neutraliza fórmulas al abrirlo en una hoja de cálculo."""
    segura = tabla.copy()
    for col in segura.columns:
        segura[col] = segura[col].map(lambda v: "'" + v if isinstance(v, str)
                                     and v.lstrip().startswith(("=", "+", "-", "@")) else v)
    return segura.to_csv(index=False, sep=";").encode("utf-8-sig")
