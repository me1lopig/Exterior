"""Despachador de correlaciones para evaluacion tabular."""

from __future__ import annotations

from typing import Any

import pandas as pd

from calculos.errores import ErrorCalculoGeotecnico
from calculos.spt import es_fhwa, indice_compresibilidad_cte, phi_cte_41, tabla_d23
from modelos.dominio import MetodoInterpolacion, Resultado


FACTORES_FHWA = {
    "DEF-ES-SPT-FHWA2002-FINOS": 5.0,
    "DEF-ES-SPT-FHWA2002-ARENA-NC": 10.0,
    "DEF-ES-SPT-FHWA2002-ARENA-OC": 15.0,
}


def _numero(fila: dict[str, Any], clave: str, obligatorio: bool = True) -> float | None:
    valor = fila.get(clave)
    if valor is None or pd.isna(valor) or valor == "":
        if obligatorio:
            raise ErrorCalculoGeotecnico(f"Falta el dato obligatorio: {clave}.")
        return None
    return float(valor)


def evaluar_spt(
    correlacion_id: str,
    fila: dict[str, Any],
    metodo_interpolacion: MetodoInterpolacion,
) -> Resultado:
    n = _numero(fila, "n_medio" if correlacion_id == "DEF-IC-SPT-CTE2019-F24" else "n")
    assert n is not None
    tipo_n = str(fila.get("tipo_n") or "No indicado")
    if correlacion_id == "RES-PHI-SPT-CTE2019-T41":
        gruesos = _numero(fila, "porcentaje_mayor_20mm", obligatorio=False)
        tipo_suelo = str(fila.get("tipo_suelo") or "")
        return phi_cte_41(n, tipo_n, tipo_suelo, gruesos)
    if correlacion_id == "RES-QU-SPT-CTE2019-D23":
        return tabla_d23(n, tipo_n, "qu", metodo_interpolacion, str(fila.get("tipo_suelo") or ""))
    if correlacion_id == "DEF-E-SPT-CTE2019-D23":
        return tabla_d23(n, tipo_n, "E", metodo_interpolacion, str(fila.get("tipo_suelo") or ""))
    if correlacion_id in FACTORES_FHWA:
        resultado = es_fhwa(n, tipo_n, FACTORES_FHWA[correlacion_id], correlacion_id)
        suelo = fila.get("tipo_suelo")
        consolidacion = fila.get("estado_consolidacion")
        esperado = "Arena con finos" if correlacion_id.endswith("FINOS") else "Arena limpia"
        if suelo != esperado:
            raise ErrorCalculoGeotecnico(f"La correlacion requiere {esperado}.")
        if not correlacion_id.endswith("FINOS") and consolidacion != ("NC" if correlacion_id.endswith("NC") else "OC"):
            raise ErrorCalculoGeotecnico("El estado de consolidacion no coincide con la correlacion seleccionada.")
        return resultado
    if correlacion_id == "DEF-IC-SPT-CTE2019-F24":
        n_medio = _numero(fila, "n_medio")
        assert n_medio is not None
        return indice_compresibilidad_cte(n_medio, tipo_n, str(fila.get("tipo_suelo") or ""),
                                          _numero(fila, "porcentaje_mayor_20mm", obligatorio=False))
    raise ErrorCalculoGeotecnico(f"Correlacion no implementada: {correlacion_id}.")
