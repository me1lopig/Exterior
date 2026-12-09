import pytest
from perfil_geologico.calculos.composicion import guitarra_compuesta, espacios_papel, detectar_colisiones, medir_texto


@pytest.mark.parametrize("fuente",[6,8,18])
def test_guitarra_densa_no_superpone_rotulos(fuente):
    g={"limites":(0.,100.),"marcas":[{"pk_m":x,"terreno_m":125.123} for x in (0.,25.,50.,75.,100.)],
       "reconocimientos":[{"pk_m":50.,"nombre":f"S-{i:02}","tipo":"Sondeo"} for i in range(9)]}
    c=guitarra_compuesta(g,120.,fuente)
    fila=c["filas"][2]
    assert len({r["carril"] for r in fila["rotulos"]})==9
    for f in c["filas"]:
        for r in f["rotulos"]:
            assert r["x"]-r["ancho"]/2>=-1e-8
            assert r["x"]+r["ancho"]/2<=120.+1e-8
    assert {r["pk"] for r in fila["rotulos"]}=={50.}


def test_reservas_independientes():
    r=espacios_papel(420,297,18,40,38,True)
    x,y,w,h=r["perfil"]
    gx,gy,gw,gh=r["guitarra"]
    lx,ly,lw,lh=r["leyenda"]
    assert x==gx and w==gw and y>gy+gh and x+w<lx
    assert lx+lw<=410
    with pytest.raises(ValueError,match="no cabe"):
        espacios_papel(210,297,18,250,50,True)


def test_medicion_y_colisiones():
    assert medir_texto("WWW",10)[0]>medir_texto("iii",10)[0]
    assert detectar_colisiones([("a",0,0,10,5),("b",5,2,12,8),("c",12,0,15,2)])==[("a","b")]


def test_colocacion_papel_respeta_obstaculos():
    from perfil_geologico.calculos.composicion import colocar_rotulo_papel
    cajas=[('columna',45,0,55,100),('texto',57,46,80,54)]
    p=colocar_rotulo_papel(cajas,50,50,20,5,7,(0,0,100,100))
    assert p is not None
    assert not detectar_colisiones(cajas+[('nuevo',*p[3])])
    assert colocar_rotulo_papel([],5,5,100,5,2,(0,0,10,10)) is None


def test_intervalos_hojas_continuos():
    from perfil_geologico.calculos.composicion import intervalos_hojas
    hojas=intervalos_hojas((25,126),40)
    assert len(hojas)==3 and hojas[0][0]==25 and hojas[-1][1]==126
    assert all(a[1]==b[0] for a,b in zip(hojas,hojas[1:]))
    assert all(b-a<=40 for a,b in hojas)
    with pytest.raises(ValueError):
        intervalos_hojas((0,1000),1)


def test_exportaciones_composicion_real():
    from perfil_geologico.tests.test_cotas_inicio_v083 import escenario
    from perfil_geologico.modelos.dominio import Proyecto
    from perfil_geologico.servicios.exportacion import figura_perfil_imagen, figura_perfil_pdf
    import pandas as pd
    datos,s,p,t=escenario()
    pro=Proyecto(nombre='Perfil sintetico')
    pro.exportacion.update(dpi=150)
    sp=pd.DataFrame([{'sondeo_id':'S-01','profundidad_m':2.5+i*.1,'secuencia':'4/6/8'} for i in range(5)])
    args=(pro,s,datos['Intervalos'],datos['Unidades'],[],p,datos['Lecturas_DPSH'],.12)
    control={}
    png=figura_perfil_imagen(*args,terreno_puntos=t,spt=sp,control_grafico=control)
    assert png.startswith(b'\x89PNG') and control['rotulos']>5
    assert 'colisiones' in control and 'fuera_papel' in control
    pdf=figura_perfil_pdf(*args,terreno_puntos=t,spt=sp,longitud_hoja_m=4)
    assert pdf.startswith(b'%PDF')
    import re
    assert len(re.findall(rb'/Type /Page\b',pdf))==2


def test_cajetin_largo_preserva_valor_y_dimensiones():
    from perfil_geologico.calculos.cajetin import celdas_cajetin, altura_cajetin, VALOR_MM
    from perfil_geologico.modelos.dominio import Proyecto
    titulo=' '.join(['Informe geotecnico para proyecto de urbanizacion']*8)
    pro=Proyecto(nombre=titulo)
    c=celdas_cajetin(pro,pro.exportacion,210.,100.,100.)
    campo=next(x for x in c if x['tag']=='TITULO')
    assert ''.join(campo['lineas']).replace(' ','')==titulo.replace(' ','')
    assert campo['valor_h']>=VALOR_MM
    assert campo['alto']==altura_cajetin(210.,pro,pro.exportacion)
    assert campo['valor_y']-(len(campo['lineas'])-1)*campo['valor_h']*campo['paso_linea']>=0.


def test_altura_conserva_ev_si_cabe():
    from perfil_geologico.calculos.composicion import encajar_altura
    assert encajar_altura((30,40,200,150),100,20,2)==(30,40,200,80)
    assert encajar_altura((30,40,200,150),10,20,2)==(30,40,200,150)


def test_cruce_y_leyenda():
    from perfil_geologico.calculos.composicion import cruce_llamadas, leyenda_en_papel
    assert cruce_llamadas(((0,0),(2,2)),((0,2),(2,0)))
    assert not cruce_llamadas(((0,0),(2,2)),((0,0),(2,0)))
    textos=["Unidad geotecnica "+str(i) for i in range(15)]
    plan=leyenda_en_papel(textos,82,120)
    assert plan['cabe']
    assert sorted(i for g in plan['grupos'] for i in g)==list(range(15))


def test_paquete_hojas_recorta_y_mantiene_escalas():
    from perfil_geologico.tests.test_cotas_inicio_v083 import escenario
    from perfil_geologico.modelos.dominio import Proyecto
    from perfil_geologico.servicios.hojas import paquete_hojas,recortar_hoja
    from io import BytesIO
    from zipfile import ZipFile
    import json
    datos,s,p,t=escenario()
    pro=Proyecto(nombre='Perfil sintetico',escala_horizontal=1000,escala_vertical=1000)
    pro.exportacion.update(dpi=150)
    ss,dd,tt,cc,zz,ee=recortar_hoja(s,p,t,[],[],[],(0.,4.))
    assert ss.empty and dd.empty
    assert list(tt['s_m'])==[0.,4.]
    assert tt.iloc[-1]['cota_boca_m']==pytest.approx(120.4)
    with pytest.raises(ValueError,match='no cabe'):
        paquete_hojas(pro,s,datos['Intervalos'],datos['Unidades'],[],p,datos['Lecturas_DPSH'],.12,
                      rango_pk=(0.,8.),longitud_hoja_m=4.,terreno_puntos=t,formatos=('png',))
    pro.escala_horizontal=pro.escala_vertical=100.
    raw=paquete_hojas(pro,s,datos['Intervalos'],datos['Unidades'],[],p,datos['Lecturas_DPSH'],.12,
                      rango_pk=(0.,8.),longitud_hoja_m=4.,terreno_puntos=t,formatos=('dxf','png','pdf','svg'))
    with ZipFile(BytesIO(raw)) as z:
        assert {'hoja_01.dxf','hoja_02.png','perfil_hojas.pdf','hojas.json'}<=set(z.namelist())
        m=json.loads(z.read('hojas.json'))
        assert len(m['hojas'])==2
        for hoja in m['hojas']:
            for control in hoja['controles'].values():
                assert control['escalas_efectivas']==pytest.approx({'horizontal':100.,'vertical':100.})
    assert pro.exportacion['hoja']=='1 de 1'


def test_plano_comun_preserva_modelo_y_textos():
    from perfil_geologico.tests.test_cotas_inicio_v083 import escenario
    from perfil_geologico.modelos.dominio import Proyecto
    from perfil_geologico.servicios.exportacion import contactos_a_dxf
    from perfil_geologico.servicios.papel_dxf import dxf_con_plano_comun
    from io import StringIO
    import ezdxf
    datos,s,p,t=escenario()
    pro=Proyecto(nombre='Perfil sintetico')
    raw=contactos_a_dxf([],proyecto=pro,sondeos=s,dpsh=p,lecturas_dpsh=datos['Lecturas_DPSH'],
                        intervalos=datos['Intervalos'],unidades=datos['Unidades'],terreno_puntos=t)
    qc={}
    resultado=dxf_con_plano_comun(raw,pro,s,datos['Intervalos'],datos['Unidades'],[],p,datos['Lecturas_DPSH'],.12,
                                  terreno_puntos=t,control=qc)
    a=ezdxf.read(StringIO(raw.decode())); b=ezdxf.read(StringIO(resultado.decode()))
    assert len(a.modelspace())==len(b.modelspace())
    assert 'GeoPerfil_Comun' in b.layout_names()
    assert any('S-01' in e.dxf.text for e in b.layout('GeoPerfil_Comun').query('TEXT'))
    assert qc['entidades']>20 and not b.audit().errors
    from perfil_geologico.servicios.control_dxf import verificar_dxf
    control=verificar_dxf(resultado,pro,s,p,[],terreno_puntos=t)
    assert control['correcto'],control
    refs=control['control_grafico']['plano_comun']['calibracion']
    assert set(refs)=={'H','V'}
    assert all(v['correcto'] and v['longitud_mm']==pytest.approx(20.) for v in refs.values())


def test_logo_vectorial_aislado(tmp_path):
    import ezdxf
    from perfil_geologico.calculos.logo import cargar_logo,ajustar_logo
    doc=ezdxf.new('R2010')
    e=doc.modelspace().add_lwpolyline([(0,0),(20,0),(20,10),(0,10)],close=True)
    e.rgb=(0,90,160)
    ruta=tmp_path/'logo_prueba.dxf'; doc.saveas(ruta)
    logo=cargar_logo(str(ruta))
    f=list(ajustar_logo(logo,(10,10,30,30)))[0]
    assert f['color']==(0,90,160)
    assert min(x for x,y in f['anillos'][0])==pytest.approx(10.)
    assert max(x for x,y in f['anillos'][0])==pytest.approx(40.)
    assert min(y for x,y in f['anillos'][0])==pytest.approx(17.5)
