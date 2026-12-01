"""Regresiones reproducidas en la auditoría del 1 de diciembre de 2026."""
from io import BytesIO, StringIO
import ezdxf
import pandas as pd
import pytest
import openpyxl
from perfil_geologico.calculos.proyeccion import proyectar_puntos
from perfil_geologico.calculos.presentacion import preparar_guitarra
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.servicios.importar_campana import _filas
from perfil_geologico.servicios.carga_campana import recibir_archivos, resolver_conflictos
from perfil_geologico.servicios.exportacion import contactos_a_dxf


def test_extremos_colineales():
    eje = pd.DataFrame({'x_m':[0.,10.],'y_m':[0.,0.]})
    puntos = pd.DataFrame({'x_m':[-15.,25.,5.,5.],'y_m':[0.,0.,2.,-3.]})
    r = proyectar_puntos(puntos,eje)
    assert r.s_m.tolist() == [0.,10.,5.,5.]
    assert r.distancia_eje_m.tolist() == [15.,15.,2.,-3.]


def test_guitarra_corta():
    terreno = pd.DataFrame({'s_m':[0.,.5],'cota_boca_m':[100.,101.]})
    g = preparar_guitarra(pd.DataFrame(),pd.DataFrame(),(0.,.5),5.,terreno)
    assert [m['pk_m'] for m in g['marcas']] == [0.,.5]


def test_excel_corrupto():
    with pytest.raises(ValueError, match='XLSX'):
        _filas(b'PK\x03\x04truncado','mal.xlsx')


def test_dxf_trama_y_coordenadas():
    terreno = pd.DataFrame({'s_m':[0.,30.],'cota_boca_m':[100.,100.]})
    zona = {'zona_id':'Z1','unidad_id':'UG-1','color':'#AABBCC','trama':'horizontal',
            'coordenadas':[(0.,100.),(30.,100.),(30.,99.),(0.,99.)],'huecos':[]}
    p = Proyecto()
    p.exportacion['papel'] = 'A3'
    doc = ezdxf.read(StringIO(contactos_a_dxf([], [zona], proyecto=p, terreno_puntos=terreno).decode()))
    assert doc.units == 6
    m = doc.modelspace()
    trama = next(h for h in m.query('HATCH') if h.dxf.layer.startswith('UG_') and not h.dxf.solid_fill)
    assert abs(trama.pattern.lines[0].offset[1]) <= .25
    assert list(m.query('LWPOLYLINE[layer=="TERRENO"]')[0].get_points('xy')) == [(0.,100.),(30.,100.)]
    assert not doc.audit().errors


def test_archivos_acumulados_y_conflictos():
    def libro(nombre, cota):
        b = BytesIO()
        w = openpyxl.Workbook()
        w.active.append(['ESTACIONES','Distancia','Cota'])
        w.active.append(['STA',0,cota])
        w.save(b)
        b.name = nombre
        return b
    a,b,c = libro('PERFIL.xlsx',100),libro('BKFL.xlsx',1),libro('PERFIL.xlsx',110)
    estado = {'selector':[a]}
    recibir_archivos(estado,'selector')
    estado['selector'] = [b,c]
    recibir_archivos(estado,'selector')
    assert set(estado['archivos_campana']) == {a.name,b.name}
    assert estado['archivos_campana'][a.name] == a.getvalue()
    resolver_conflictos(estado,sustituir=True)
    assert estado['archivos_campana'][a.name] == c.getvalue()
