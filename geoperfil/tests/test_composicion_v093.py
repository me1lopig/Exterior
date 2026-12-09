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
