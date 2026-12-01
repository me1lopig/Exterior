from io import StringIO
import json
import pandas as pd
import pytest
import ezdxf
import plotly.graph_objects as go
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.calculos.presentacion_exportacion import (
    dimensiones_papel, escala_barra, archivos_documentales, recuperar_archivo, resumen_geometrico,
)
from perfil_geologico.servicios.exportacion import contactos_a_dxf, figura_html_autocontenida


def test_preferencias_papel():
    p = Proyecto()
    p.exportacion.update(papel="A4", orientacion="vertical", dpi=150)
    assert dimensiones_papel(p.exportacion) == (210, 297)
    assert Proyecto.from_dict(p.to_dict()).exportacion == p.exportacion
    assert escala_barra(100) == 20


def test_recuperar_original():
    r = archivos_documentales({"Perfil.xlsx": b"original"}, {"Perfil.xlsx": b"copia"})
    assert recuperar_archivo(r.iloc[0]) == b"original"
    assert recuperar_archivo(r.iloc[1]) == b"copia"
    with pytest.raises(ValueError):
        recuperar_archivo({**r.iloc[0].to_dict(), "sha256": "incorrecto"})


def test_area_con_hueco():
    z = {"unidad_id":"U1","coordenadas":[[0,0],[10,0],[10,10],[0,10]],
         "huecos":[[[2,2],[4,2],[4,4],[2,4]]]}
    u = pd.DataFrame([{"unidad_id":"U1","nombre":"Arcilla"}])
    assert resumen_geometrico([z],u).iloc[0].area_seccion_m2 == 96


def test_html_tablas_y_escape():
    p = Proyecto(nombre="<script>prueba</script>")
    contenido = json.dumps({"proyecto":p.to_dict(),"datos":{"Sondeos":[{"sondeo_id":"S1"}]}}).encode()
    html = figura_html_autocontenida(go.Figure(),contenido,{}).decode()
    assert "&lt;script&gt;prueba&lt;/script&gt;" in html
    assert "gp-filtro" in html
    assert "geoperfil-proyecto" in html
    assert "S1" in html


def test_dxf_layout_metros():
    p = Proyecto()
    terreno = pd.DataFrame({"s_m":[0.,100.],"cota_boca_m":[10.,12.]})
    doc = ezdxf.read(StringIO(contactos_a_dxf([], proyecto=p, terreno_puntos=terreno).decode()))
    assert doc.units == 6
    assert "GeoPerfil" in doc.layout_names()
    assert len(doc.layout("GeoPerfil").query("VIEWPORT")) >= 1
