"""Seleccion de ensayos y leyenda editable de las unidades en DXF."""
from io import StringIO
from types import SimpleNamespace

import ezdxf
import pandas as pd

from perfil_geologico.calculos.laboratorio import texto_laboratorio
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.servicios.exportacion import contactos_a_dxf


def test_seleccion_laboratorio_y_persistencia():
    registro = SimpleNamespace(humedad_pct=18.5, ip_pct=None, rcs_kpa=float('nan'))
    assert texto_laboratorio(registro, ['humedad_pct', 'ip_pct', 'rcs_kpa']) == 'Humedad: 18.5 %'
    proyecto = Proyecto(campos_laboratorio=['humedad_pct'])
    assert Proyecto.from_dict(proyecto.to_dict()).campos_laboratorio == ['humedad_pct']


def test_leyenda_dxf_una_entrada_por_unidad_y_colores():
    proyecto = Proyecto()
    sondeos = pd.DataFrame([{'sondeo_id':'S1','s_m':0.,'cota_boca_m':10.,'profundidad_m':5.},
                            {'sondeo_id':'S2','s_m':10.,'cota_boca_m':10.,'profundidad_m':5.}])
    unidades = pd.DataFrame([{'unidad_id':'UG-1','nombre':'Arcilla','color':'#aa7744'}])
    zona = {'zona_id':'Z1','unidad_id':'UG-1','color':'#aa7744','trama':'sin_trama',
            'coordenadas':[[0,10],[10,10],[10,5],[0,5]],'huecos':[]}
    contenido = contactos_a_dxf([], [zona, {**zona, 'zona_id':'Z2'}], proyecto=proyecto,
                                sondeos=sondeos, unidades=unidades, rango_pk=(0.,10.))
    doc = ezdxf.read(StringIO(contenido.decode('utf-8')))
    textos = [e.dxf.text for e in doc.modelspace().query('TEXT[layer=="LEYENDA"]')]
    assert textos.count('UG-1 - Arcilla') == 1
    muestras = list(doc.modelspace().query('HATCH[layer=="LEYENDA"]'))
    assert len(muestras) == 1
    assert muestras[0].dxf.true_color == 0xaa7744


def test_trama_y_orden_dibujo_con_terreno_sta():
    proyecto = Proyecto()
    terreno = pd.DataFrame([{'s_m':0.,'cota_boca_m':10.},
                            {'s_m':20.,'cota_boca_m':10.}])
    zona = {'zona_id':'Z1','unidad_id':'UG-1','color':'#aa7744',
            'trama':'horizontal','coordenadas':[[0,10],[20,10],[20,5],[0,5]],'huecos':[]}
    from perfil_geologico.modelos.dominio import Contacto, VerticeContacto
    contacto = Contacto('C1','Contacto','UG-1','UG-2',
                        vertices=[VerticeContacto(0,5),VerticeContacto(20,5)])
    contenido = contactos_a_dxf([contacto], [zona], proyecto=proyecto,
                                terreno_puntos=terreno, rango_pk=(0.,20.))
    doc = ezdxf.read(StringIO(contenido.decode('utf-8')))
    model = doc.modelspace()
    assert doc.units == 6
    contacto_dxf = list(model.query('LWPOLYLINE[layer=="CONT_C1"]'))[0]
    assert contacto_dxf.dxf.linetype == 'DASHED'
    rellenos = [h for h in model.query('HATCH') if h.dxf.layer.startswith('UG_')]
    tramado = next(h for h in rellenos if not h.dxf.solid_fill)
    assert tramado.pattern.lines[0].angle % 180 == 0
    orden = dict(model.get_redraw_order())
    assert int(orden[tramado.dxf.handle],16) < int(orden[contacto_dxf.dxf.handle],16)
    assert len(model.query('HATCH[layer=="LEYENDA"]')) == 2
    assert len(model.query('LWPOLYLINE[layer=="TERRENO"]')) == 1
