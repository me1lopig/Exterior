"""Elementos auxiliares: geometría documental, independiente de los contactos."""
from __future__ import annotations

import math
import pandas as pd

ESTILOS = {
    "Nivel freático": ("#0077B6", "dash", "AGUA"),
    "Rasante": ("#A65B00", "solid", "RASANTE"),
    "Excavación": ("#A83D32", "dash", "EXCAVACION"),
    "Cimentación": ("#53418A", "solid", "CIMENTACION"),
}
COLUMNAS = ["tipo", "nombre", "pk_inicio_m", "cota_inicio_m", "pk_fin_m",
            "cota_fin_m", "evidencia", "fuente", "fecha", "visible"]


def validar_elementos(tabla, longitud):
    """Cada fila es un punto de agua o un segmento; no conecta filas."""
    if not math.isfinite(longitud) or longitud <= 0:
        raise ValueError("El eje debe tener longitud positiva.")
    filas = []
    for i, fila in enumerate(tabla.to_dict("records"), 1):
        try:
            tipo = fila["tipo"]
            if tipo not in ESTILOS:
                raise ValueError("Tipo no reconocido.")
            x, y = float(fila["pk_inicio_m"]), float(fila["cota_inicio_m"])
            fin = [fila.get("pk_fin_m"), fila.get("cota_fin_m")]
            vacios = [pd.isna(v) or v == "" for v in fin]
            if all(vacios) and tipo == "Nivel freático":
                xx, yy = x, y
            elif any(vacios):
                raise ValueError("Indique los dos valores del extremo final.")
            else:
                xx, yy = map(float, fin)
            if not all(map(math.isfinite, (x, y, xx, yy))) or not (0 <= x <= longitud and 0 <= xx <= longitud):
                raise ValueError("PK fuera del eje o coordenada no finita.")
            evidencia = fila.get("evidencia")
            if tipo == "Nivel freático":
                if evidencia not in ("observado", "interpretado"):
                    raise ValueError("Indique si el nivel es observado o interpretado.")
                if evidencia == "observado" and (x, y) != (xx, yy):
                    raise ValueError("Un nivel observado es un punto, no una línea continua.")
            elif evidencia != "proyecto" or (x, y) == (xx, yy):
                raise ValueError("El elemento de obra requiere un segmento de proyecto.")
            def texto(clave):
                v = fila.get(clave)
                return "" if pd.isna(v) else str(v).strip()
            fuente = texto("fuente")
            if not fuente:
                raise ValueError("Indique la fuente o referencia documental.")
            fecha = texto("fecha")
            if evidencia == "observado" and not fecha:
                raise ValueError("Indique la fecha de observación del agua.")
            filas.append([tipo, texto("nombre") or tipo, x, y, xx, yy, evidencia,
                          fuente, fecha, bool(fila.get("visible", True)) if not pd.isna(fila.get("visible", True)) else True])
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Elemento {i}: {exc}") from exc
    return pd.DataFrame(filas, columns=COLUMNAS)


def elementos_visibles(tabla, longitud):
    if tabla is None or tabla.empty:
        return []
    registros = validar_elementos(tabla, longitud)
    salida = []
    for r in registros.itertuples(index=False):
        if not r.visible:
            continue
        color, trazo, capa = ESTILOS[r.tipo]
        puntos = [[r.pk_inicio_m, r.cota_inicio_m]]
        if (r.pk_inicio_m, r.cota_inicio_m) != (r.pk_fin_m, r.cota_fin_m):
            puntos.append([r.pk_fin_m, r.cota_fin_m])
        salida.append({"tipo": r.tipo, "nombre": r.nombre, "evidencia": r.evidencia,
                       "fuente": r.fuente, "fecha": r.fecha, "color": color,
                       "trazo": trazo, "capa": capa, "puntos": puntos})
    return salida
