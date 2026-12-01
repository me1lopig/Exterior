"""Regresiones Listado de Suelos con cabecera documental. Datos sintéticos."""
from io import BytesIO

import openpyxl
import pytest

from perfil_geologico.servicios.importar_campana import _filas, importar_campana


def libro(filas):
    wb = openpyxl.Workbook()
    wb.active.title = "Data"
    for fila in filas:
        wb.active.append(fila)
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


CABECERA = ["Unidad geotécnica", "Descripción Muestra", "Ensayo geotecnia",
            "Profundidad inicial", "Tamiz Finos", "LL", "LP", "IP",
            "Clasificación USCS", "Descripción Muestra", "Ensayo geotecnia",
            "Profundidad inicial"]
DATOS = ["UG-1", "S-01", "MA", 2.5, "25,0", 30, 20, 10, "CL", "S-01", "MA", 2.5]
PREAMBULO = [["Listado de Suelos"], ["Expediente:", "SINTÉTICO"], [],
             ["Obra:"], [], ["Peticionario:"], [], []]


@pytest.mark.parametrize("preambulo", [[], PREAMBULO])
def test_listado_lab_importacion_y_trazabilidad(preambulo):
    lab = libro(preambulo + [CABECERA, DATOS])
    hoja, columnas, registros = _filas(lab, "laboratorio.xlsx")
    fila = 2 + len(preambulo)
    assert hoja == "Data"
    assert registros[0][0] == fila
    assert len(registros) == 1
    assert "Descripción Muestra__2" in columnas
    perfil = libro([["Estación", "Distancia", "Cota"], ["STA", 0, 100],
                    ["S-01", 5, 100], ["STA", 10, 100]])
    datos, avisos = importar_campana({"perfil.xlsx": perfil, "laboratorio.xlsx": lab})
    resultado = datos["Laboratorio"].iloc[0]
    assert resultado.reconocimiento == "S-01"
    assert resultado.profundidad_m == 2.5
    assert resultado.finos_pct == 25.0
    assert resultado.fila == fila
    assert len(datos["Muestras"]) == 1
    fuente = datos["Fuentes"].query("tipo == 'ListadoLab'").iloc[0]
    assert fuente.filas == 1
    assert fuente.hoja == "Data"


def test_listado_sin_cabecera_no_se_acepta():
    with pytest.raises(ValueError, match="sin cabecera de laboratorio"):
        _filas(libro([["Listado de Suelos"], ["Unidad geotécnica"]]), "ListadoLab.xlsx")


def test_formula_preambulo_no_se_omite():
    with pytest.raises(ValueError, match="fila 2: contiene formula"):
        _filas(libro([["Listado de Suelos"], ["=1+1"], CABECERA, DATOS]), "ListadoLab.xlsx")


def test_formula_registro_conserva_fila_excel():
    fila = list(DATOS)
    fila[4] = "=1+1"
    with pytest.raises(ValueError, match="fila 10: contiene formula"):
        _filas(libro(PREAMBULO + [CABECERA, fila]), "ListadoLab.xlsx")
