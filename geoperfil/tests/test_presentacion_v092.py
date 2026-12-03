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
