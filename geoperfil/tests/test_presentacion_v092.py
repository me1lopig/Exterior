from io import StringIO
import ezdxf
import pytest
from perfil_geologico.modelos.dominio import Proyecto
from perfil_geologico.calculos.rotulos import situar_rotulo
from perfil_geologico.servicios.exportacion import contactos_a_dxf
from perfil_geologico.tests.test_cotas_inicio_v083 import escenario


@pytest.mark.parametrize("vertical,horizontal,relleno", [(True,False,False),(False,True,False),(False,False,True),(False,False,False),(True,True,True)])
def test_capas_litologicas_independientes(vertical,horizontal,relleno):
    datos,s,p,t=escenario()
    pro=Proyecto(modo_sondeos='original')
    pro.capas.update(lito_vertical=vertical,lito_horizontal=horizontal,lito_relleno=relleno)
    raw=contactos_a_dxf([],proyecto=pro,sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],
                        intervalos=datos['Intervalos'],unidades=datos['Unidades'],terreno_puntos=t)
    doc=ezdxf.read(StringIO(raw.decode()))
    capas={e.dxf.layer for e in doc.modelspace()}
    assert ('LITO_VERTICAL' in capas)==vertical
    assert ('LITO_HORIZONTAL' in capas)==horizontal
    assert ('LITO_RELLENO' in capas)==relleno
    assert Proyecto.from_dict(pro.to_dict()).capas==pro.capas
    assert any(e.dxf.name=='GP_SONDEO' and e.dxf.insert.x==5. for e in doc.modelspace().query('INSERT'))


def test_rotulos_fuera_de_columna_sin_solapamiento():
    cajas=[]
    a=situar_rotulo(cajas,5,20,'SPT 12/24/30',.1,.2,.6,1,(0,10))
    b=situar_rotulo(cajas,5,20,'SPT 12/24/30',.1,.2,.6,1,(0,10))
    assert a==(5.6,20,1)
    assert b[0]==a[0] and b[1]<a[1]
    assert situar_rotulo([],9.8,20,'SPT 12/24/30',.1,.2,.6,1,(0,10))[2]==-1

def test_cajetin_atributos_y_control_geometrico():
    from perfil_geologico.servicios.control_dxf import verificar_dxf
    datos,s,p,t=escenario()
    pro=Proyecto(nombre='Proyecto sintetico')
    pro.exportacion.update(escalas_independientes=True,peticionario='Cliente',expediente='EXP-01')
    raw=contactos_a_dxf([],proyecto=pro,sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],
                        intervalos=datos['Intervalos'],unidades=datos['Unidades'],terreno_puntos=t)
    doc=ezdxf.read(StringIO(raw.decode()))
    cajetin=next(e for e in doc.layout('GeoPerfil').query('INSERT') if e.dxf.name=='GP_CAJETIN')
    assert cajetin.get_attrib_text('PETICIONARIO_1')=='Cliente'
    assert cajetin.get_attrib_text('EXPEDIENTE_1')=='EXP-01'
    resultado=verificar_dxf(raw,pro,s,p)
    assert resultado['correcto'], resultado
    assert resultado['anclas_esperadas']==len(s)+len(p)
    assert resultado['escalas_efectivas']['horizontal']>=pro.escala_horizontal-1e-6
    s2=s.copy()
    s2['cota_boca_m']+=1
    assert not verificar_dxf(raw,pro,s2,p)['correcto']

def test_rotulos_minicad_anclaje_y_capas():
    import pandas as pd
    from perfil_geologico.componentes.minicad import rotulos_minicad
    _,s,_,_=escenario()
    registros=pd.DataFrame([{'sondeo_id':'S-01','profundidad_m':2.5,'secuencia':'4/6/8'}])
    r=rotulos_minicad(s,spt=registros)[0]
    assert (r['s_m'],r['z_m'],r['texto'],r['capa'])==(5.,118.25,'SPT 4/6/8','spt')


def test_control_dxf_contrastado_con_profundidad():
    import pandas as pd
    from perfil_geologico.servicios.control_dxf import verificar_dxf
    datos,s,p,t=escenario()
    pro=Proyecto()
    registros=pd.DataFrame([{'sondeo_id':'S-01','profundidad_m':2.5,'secuencia':'4/6/8'}])
    raw=contactos_a_dxf([],proyecto=pro,sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],
                        intervalos=datos['Intervalos'],unidades=datos['Unidades'],terreno_puntos=t,spt=registros)
    resultado=verificar_dxf(raw,pro,s,p,spt=registros,terreno_puntos=t)
    assert resultado['correcto'],resultado
    assert resultado['llamadas_ensayo']==1
    desplazado=registros.copy()
    desplazado['profundidad_m']+=.5
    assert not verificar_dxf(raw,pro,s,p,spt=desplazado)['correcto']


def test_guitarra_escalona_sin_mover_pk():
    from perfil_geologico.calculos.presentacion import niveles_guitarra
    g={'limites':(0.,100.),'marcas':[],
       'reconocimientos':[{'pk_m':50.,'nombre':f'S-{i}','tipo':'Sondeo'} for i in range(3)]}
    _,_,niveles=niveles_guitarra(g,250,10)
    assert niveles==[0,1,-1]
    assert [r['pk_m'] for r in g['reconocimientos']]==[50.,50.,50.]


def test_encaje_escala_fija_y_papel_automatico():
    from perfil_geologico.servicios.control_dxf import verificar_dxf
    datos,s,p,t=escenario()
    pro=Proyecto(escala_horizontal=1,escala_vertical=1)
    pro.exportacion.update(escalas_independientes=True,modo_encaje='escala_fija',papel='A4')
    args=dict(proyecto=pro,sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],terreno_puntos=t)
    with pytest.raises(ValueError,match='no cabe'):
        contactos_a_dxf([],**args)
    pro.escala_horizontal=pro.escala_vertical=1000
    pro.exportacion['modo_encaje']='papel_auto'
    raw=contactos_a_dxf([],**args)
    qc=verificar_dxf(raw,pro,s,p)
    assert qc['correcto'],qc
    assert qc['escalas_efectivas']==pytest.approx({'horizontal':1000.,'vertical':1000.})
