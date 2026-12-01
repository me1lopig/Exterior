"""Campañas sin sondeos mecánicos: combinaciones de S, P y C."""
from io import BytesIO, StringIO
import itertools
import json
import math
import ezdxf
import openpyxl
import pytest
from perfil_geologico.servicios.importar_campana import importar_campana
from perfil_geologico.calculos.proyeccion import proyectar_puntos
from perfil_geologico.calculos.terreno import terreno_de_campana
from perfil_geologico.calculos.zonas import base_dominio, construir_zonas
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.servicios.exportacion import contactos_a_dxf, figura_perfil_imagen
from perfil_geologico.visualizacion.perfil_plotly import crear_figura_perfil
from perfil_geologico.calculos.presentacion import preparar_guitarra
from perfil_geologico.servicios.persistencia import proyecto_a_json, proyecto_desde_json


def libro(filas):
    w = openpyxl.Workbook()
    for f in filas:
        w.active.append(f)
    b = BytesIO()
    w.save(b)
    return b.getvalue()


@pytest.mark.parametrize("s,p,c", list(itertools.product([False, True], repeat=3)))
def test_campana_combinaciones(s,p,c):
    filas = [['ESTACIONES','Distancia','Cota'],['STA',0,100],['STA',30,100]]
    if s: filas.append(['S-01',5,100])
    if p: filas.append(['P-01',15,100])
    if c: filas.append(['C-01',25,100])
    archivos = {'PERFIL-1.xlsx': libro([filas[0]]+sorted(filas[1:],key=lambda f:f[1]))}
    if s or c:
        filas = [['Descripción Muestra','Profundidad inicial','Profundidad final','Estrato','Descripción']]
        if s: filas.append(['S-01',0,8,1,'Arcilla'])
        if c: filas.append(['C-01',0,1.5,1,'Arcilla'])
        archivos['BKFL.xlsx'] = libro(filas)
    if p:
        archivos['DPRG.xlsx'] = libro([['Descripción Muestra','Profundidad','Número de Golpes','Fecha Entrada'],
            ['P-01',.2,5,None],['P-01',2.,15,None]])
    datos,_ = importar_campana(archivos)
    sondeos = proyectar_puntos(datos['Sondeos'],datos['Eje'])
    dpsh = proyectar_puntos(datos['Ensayos_DPSH'],datos['Eje'])
    terreno = terreno_de_campana(datos,sondeos)
    assert len(sondeos) == int(s)+int(c)
    assert len(dpsh) == int(p)
    if c:
        calicata = sondeos.loc[sondeos.sondeo_id=='C-01'].iloc[0]
        assert calicata.tipo_reconocimiento == 'Calicata'
        assert calicata.profundidad_m == 1.5
    esperado = 100-max(8 if s else 0,2 if p else 0,1.5 if c else 0)-2
    assert base_dominio(sondeos,dpsh,terreno_puntos=terreno) == pytest.approx(esperado)
    zonas,_ = construir_zonas(sondeos,[],terreno_puntos=terreno,dpsh=dpsh)
    assert zonas and all(not z['unidad_id'] for z in zonas)
    g = preparar_guitarra(sondeos,dpsh,(0,30),5,terreno)
    if c: assert any(r['tipo']=='Calicata' for r in g['reconocimientos'])
    pr = Proyecto()
    pr.exportacion.update(papel='A4', dpi=150)
    unidades=datos['Unidades']
    lecturas=datos['Lecturas_DPSH']
    intervalos=datos['Intervalos']
    fig=crear_figura_perfil(pr,sondeos,intervalos,unidades,[],dpsh,lecturas,terreno_puntos=terreno,rango_pk=(0,30))
    assert fig.data
    png=figura_perfil_imagen(pr,sondeos,intervalos,unidades,[],dpsh,lecturas,.12,terreno_puntos=terreno,rango_pk=(0,30),formato='png')
    assert png.startswith(b'\x89PNG')
    dxf=contactos_a_dxf([],proyecto=pr,sondeos=sondeos,dpsh=dpsh,lecturas_dpsh=lecturas,intervalos=intervalos,unidades=unidades,terreno_puntos=terreno,rango_pk=(0,30))
    doc=ezdxf.read(StringIO(dxf.decode()))
    assert doc.units==6
    assert len(doc.modelspace().query('LWPOLYLINE[layer=="TERRENO"]'))==1
    _,reabierto=proyecto_desde_json(proyecto_a_json(pr,datos))
    assert len(reabierto['Sondeos'])==int(s)+int(c)
