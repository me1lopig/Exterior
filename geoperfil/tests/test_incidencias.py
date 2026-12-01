from io import BytesIO
import pandas as pd
from perfil_geologico.servicios.incidencias import tabla_incidencias, resumen_incidencias, csv_incidencias


def test_incidentes_preservan_texto_y_repeticiones():
    mensajes = ["BKFL: el estrato EST_1 tiene descripciones diferentes; revise correspondencia."] * 2
    mensajes += ["campaña 1.xlsx (DPRG), hoja Datos, fila 17: P-04 no figura en PERFIL1. No se representa.",
                 "PERFIL1: las estaciones se ordenaron por PK acumulado."]
    fuentes = pd.DataFrame([{"tipo":"BKFL","archivo":"litología.xlsx"}])
    t = tabla_incidencias(mensajes, ["error de datos"], fuentes)
    assert t["Mensaje"].tolist() == ["error de datos"] + mensajes
    assert resumen_incidencias(t) == {"Error":1,"Advertencia":3,"Información":1}
    assert t.iloc[1]["Archivo"] == "litología.xlsx"
    assert t.iloc[3][["Hoja","Fila","Reconocimiento"]].tolist() == ["Datos","17","P-04"]


def test_csv_completo_y_seguro():
    t = tabla_incidencias(["=1+1","mensaje con ; y salto\nde línea"])
    r = pd.read_csv(BytesIO(csv_incidencias(t)),sep=";",keep_default_na=False)
    assert r["Mensaje"].tolist() == ["'=1+1","mensaje con ; y salto\nde línea"]
    assert t.iloc[0]["Mensaje"] == "=1+1"


def test_vacio():
    t = tabla_incidencias()
    assert t.empty
    assert resumen_incidencias(t) == {"Error":0,"Advertencia":0,"Información":0}
