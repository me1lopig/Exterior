"""Regresiones de la edicion de archivos y puntos topograficos repetidos."""
from io import BytesIO

import openpyxl
import pytest

from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.servicios.correccion_campana import leer_tabla, corregir_libro
from perfil_geologico.servicios.importar_campana import importar_campana


def libro(filas):
    wb = openpyxl.Workbook()
    for fila in filas:
        wb.active.append(fila)
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


def test_sta_repetidos_y_cotas():
    contenido = libro([['Estacion', 'Distancia', 'Cota'],
                       ['STA', 0, 10], ['STA', 5, 11], ['STA', 10, 12]])
    datos, _ = importar_campana({'perfil_obra.xlsx': contenido})
    assert list(datos['Estaciones']['tipo_punto']) == ['terreno'] * 3
    assert list(datos['Estaciones']['pk_m']) == [0, 5, 10]
    incompatible = libro([['Estacion', 'Distancia', 'Cota'],
                          ['STA', 0, 10], ['STA', 0, 11], ['STA', 10, 12]])
    with pytest.raises(ValueError, match='cotas incompatibles'):
        importar_campana({'perfil.xlsx': incompatible})


def test_correccion_trazable_y_revalidacion():
    original = libro([['Estacion', 'Distancia', 'Cota'], ['STA', 0, 'error'], ['STA', 10, 12]])
    with pytest.raises(ValueError, match='no numerico'):
        importar_campana({'perfil.xlsx': original})
    tabla = leer_tabla(original)
    tabla.loc[2, 'C'] = '10'
    corregido, cambios = corregir_libro(original, tabla, 'perfil.xlsx')
    assert cambios[0]['celda'] == 'C2'
    assert cambios[0]['valor_original'] == 'error'
    assert cambios[0]['valor_corregido'] == '10'
    assert leer_tabla(original).loc[2, 'C'] == 'error'
    datos, _ = importar_campana({'perfil.xlsx': corregido})
    assert list(datos['Estaciones']['cota_m']) == [10, 12]


def test_escalas_iniciales():
    proyecto = Proyecto()
    assert proyecto.escala_horizontal == proyecto.escala_vertical == 100
    assert proyecto.exageracion_vertical == 1
