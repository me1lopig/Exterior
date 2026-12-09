"""Regresiones de anclajes N20, etiquetas publicas y activo corporativo."""
from io import StringIO
from pathlib import Path
import pandas as pd
import pytest
import ezdxf

from perfil_geologico.calculos.dpsh import escalas_individuales, curvas_dpsh, limite_grafico_dpsh
from perfil_geologico.calculos.leyenda import unidad_publica, codigo_publico, texto_publico
from perfil_geologico.calculos.logo import logo_oficial
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.servicios.exportacion import contactos_a_dxf, figura_perfil_imagen
from perfil_geologico.visualizacion.perfil_plotly import crear_figura_perfil
from perfil_geologico.tests.test_cotas_inicio_v083 import escenario


def test_escalas_individuales_ancladas_y_sin_solapamiento_vertical():
    d=pd.DataFrame([{'ensayo_id':'P-01','s_m':10.,'cota_inicio_m':0.,'profundidad_m':2.},
                    {'ensayo_id':'P-02','s_m':11.,'cota_inicio_m':0.,'profundidad_m':2.}])
    l=pd.DataFrame([{'ensayo_id':p,'profundidad_m':z,'n20':n} for p in d.ensayo_id for z,n in ((.2,12),(2.,53))])
    original=l.copy(deep=True)
    escala=.12
    e=escalas_individuales(d,l,escala,(0,11))
    assert len(e)==2 and e[0]['y']>e[1]['y']
    for r in e:
        assert r['marcas'][0]=={'n20':0,'x':r['pk']}
        assert r['y']<r['fondo']
        assert r['marcas'][-1]['n20']>=53
        assert all(m['x']==pytest.approx(r['pk']+m['n20']*escala) for m in r['marcas'])
        assert r['primera']['z_m']==pytest.approx(-.2)
        assert r['primera']['s_m']==pytest.approx(r['pk']+12*escala)
    assert limite_grafico_dpsh(d,l,escala,(0,11))>=max(r['extremo'] for r in e)
    pd.testing.assert_frame_equal(l,original)


def test_codigos_publicos_preservados():
    n={'EST_1':'UG-01 Relleno Antrópico','EST_8':'EST_8 - UG-02 Arenas','UG-3':'Arcilla'}
    assert unidad_publica('EST_1',n)=='UG-01 Relleno Antrópico'
    assert unidad_publica('EST_8',n)=='UG-02 Arenas'
    assert unidad_publica('UG-3',n)=='UG-3 - Arcilla'
    assert codigo_publico('EST_8',n)=='UG-02'
    assert texto_publico('EST_123')==''
    assert codigo_publico('UG-3',n)=='UG-3'


@pytest.mark.parametrize('activar',[True,False])
def test_exportacion_escala_individual_y_leyenda(activar):
    datos,s,d,t=escenario()
    pro=Proyecto()
    pro.capas['escalas_penetracion']=activar
    pro.exportacion['dpi']=150
    assert Proyecto.from_dict(pro.to_dict()).capas['escalas_penetracion']==activar
    args=(pro,s,datos['Intervalos'],datos['Unidades'],[],d,datos['Lecturas_DPSH'])
    fig=crear_figura_perfil(*args,escala_dpsh=.12,terreno_puntos=t)
    nombres=[tr.name for tr in fig.data if tr.showlegend is not False]
    assert nombres.count('Penetración dinámica')==1
    assert not any('m/golpe' in str(n) for n in nombres)
    assert any('N20 (golpes)' in str(tr.text) for tr in fig.data)==activar
    raw=contactos_a_dxf([],proyecto=pro,sondeos=s,dpsh=d,lecturas_dpsh=datos['Lecturas_DPSH'],
                       intervalos=datos['Intervalos'],unidades=datos['Unidades'],terreno_puntos=t)
    doc=ezdxf.read(StringIO(raw.decode()))
    textos=[e.dxf.text for e in doc.modelspace().query('TEXT')]
    assert not any('Penetración a derecha' in v for v in textos)
    assert any('N20 (golpes)' in v for v in textos)==activar
    assert not any('EST_' in v for v in textos)
    assert bool(len(doc.modelspace().query('LWPOLYLINE[layer=="ESCALAS_DPSH"]')))==activar
    svg=figura_perfil_imagen(*args,.12,terreno_puntos=t,formato='svg')
    assert svg.startswith(b'<?xml')
    assert (b'N20 (golpes)' in svg)==activar
    assert b'Penetraci' in svg


def test_anagrama_repositorio():
    ruta=Path(__file__).resolve().parents[1]/'assets'/'cemosa_logo.dxf'
    doc=ezdxf.readfile(ruta)
    assert doc.dxfversion=='AC1024' and len(doc.modelspace().query('HATCH'))==34
    assert not doc.audit().errors
    logo=logo_oficial()
    assert logo is not None and len(logo['figuras'])==34
    a,b,c,d=logo['bounds']
    assert c-a==pytest.approx(100.,abs=.001)
    assert d-b==pytest.approx(31.788,abs=.002)
    datos,s,p,t=escenario()
    raw=contactos_a_dxf([],proyecto=Proyecto(),sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],terreno_puntos=t)
    doc=ezdxf.read(StringIO(raw.decode()))
    assert len(doc.blocks.get('GP_CAJETIN').query('HATCH'))==34
