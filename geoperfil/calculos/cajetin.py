"""Geometria comun del cajetin horizontal, en milimetros de papel."""
from __future__ import annotations

from perfil_geologico.calculos.composicion import medir_texto, envolver_texto, PT_MM

FRACCIONES = (.11,.17,.20,.13,.13,.16,.05,.05)
VALOR_MM = 1.8
PASO_LINEA = 1.35


def _campos(proyecto, opciones, escala_h, escala_v):
    return [
        ('CONSULTORA','EMPRESA CONSULTORA','CEMOSA'),
        ('PETICIONARIO','PETICIONARIO',opciones['peticionario']),
        ('TITULO','TÍTULO',proyecto.nombre),
        ('EXPEDIENTE','Nº EXPEDIENTE',opciones['expediente']),
        ('ESCALA','ESCALA ORIGINAL '+opciones['papel'],f'H 1:{escala_h:.1f} / V 1:{escala_v:.1f}'),
        ('PLANO_TITULO','TÍTULO DEL PLANO',opciones['titulo_plano']),
        ('FECHA','FECHA',opciones['fecha_plano']),
        ('PLANO','Nº / HOJA',f"{opciones['plano']} / {opciones['hoja']} Rev. {opciones['revision']}"),
    ]


def altura_cajetin(ancho_mm, proyecto=None, opciones=None):
    """Altura comun. Se amplian las celdas antes de reducir la letra."""
    base=min(42., max(18., (ancho_mm-20.)*.036))
    if proyecto is None or opciones is None:
        return base
    campos=_campos(proyecto,opciones,99999999.9,99999999.9)
    filas=max(len(envolver_texto(v,(ancho_mm-20.)*f-2,VALOR_MM/PT_MM))
              for (_,_,v),f in zip(campos,FRACCIONES))
    return max(base,8.+filas*VALOR_MM*PASO_LINEA)


def celdas_cajetin(proyecto, opciones, ancho_mm, escala_h, escala_v):
    campos=_campos(proyecto,opciones,escala_h,escala_v)
    x=0.
    h=altura_cajetin(ancho_mm,proyecto,opciones)
    celdas=[]
    for (tag,titulo,valor),fraccion in zip(campos,FRACCIONES):
        w=(ancho_mm-20.)*fraccion
        titulo_h=min(2.1,h*.11)
        ancho_titulo=medir_texto(titulo,titulo_h/PT_MM)[0]
        if ancho_titulo>w-2:
            titulo_h*=max(.01,(w-2)/ancho_titulo)
        valor_h=min(3.,max(VALOR_MM,h*.15))
        while True:
            lineas=envolver_texto(valor,w-2,valor_h/PT_MM)
            if len(lineas)*valor_h*PASO_LINEA<=h-7. or valor_h<=VALOR_MM:
                break
            valor_h=max(VALOR_MM,valor_h-.15)
        celdas.append(dict(tag=tag,titulo=titulo,x=x,ancho=w,alto=h,titulo_h=titulo_h,
                            valor_h=valor_h,lineas=lineas,valor_y=h-6.,paso_linea=PASO_LINEA))
        x+=w
    return celdas
