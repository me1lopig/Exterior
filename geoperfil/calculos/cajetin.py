"""Geometria comun del cajetin horizontal, en milimetros de papel."""
from __future__ import annotations

import textwrap
from perfil_geologico.calculos.composicion import medir_texto, PT_MM

FRACCIONES = (.11,.17,.20,.13,.13,.16,.05,.05)


def altura_cajetin(ancho_mm):
    return min(42., max(18., (ancho_mm-20.)*.036))


def celdas_cajetin(proyecto, opciones, ancho_mm, escala_h, escala_v):
    """Celdas relativas al marco inferior; los campos vacios no se inventan."""
    campos = [
        ('CONSULTORA','EMPRESA CONSULTORA','CEMOSA'),
        ('PETICIONARIO','PETICIONARIO',opciones['peticionario']),
        ('TITULO','TÍTULO',proyecto.nombre),
        ('EXPEDIENTE','Nº EXPEDIENTE',opciones['expediente']),
        ('ESCALA','ESCALA ORIGINAL '+opciones['papel'],f'H 1:{escala_h:.1f} / V 1:{escala_v:.1f}'),
        ('PLANO_TITULO','TÍTULO DEL PLANO',opciones['titulo_plano']),
        ('FECHA','FECHA',opciones['fecha_plano']),
        ('PLANO','Nº / HOJA',f"{opciones['plano']} / {opciones['hoja']} Rev. {opciones['revision']}"),
    ]
    x = 0.
    h = altura_cajetin(ancho_mm)
    celdas = []
    for (tag,titulo,valor),fraccion in zip(campos,FRACCIONES):
        w = (ancho_mm-20.)*fraccion
        titulo_h=min(2.1,h*.11, max(1.2,(w-2)/max(len(titulo)*.65,1.)))
        valor_h=min(3.,h*.15)
        # Ajuste a varias filas, sin cortar el contenido de los campos.
        texto=' '.join(str(valor).split())
        for _ in range(40):
            n=max(1,int((w-2)/(valor_h*.68)))
            lineas=textwrap.wrap(texto,width=n,break_long_words=True,break_on_hyphens=False) or ['']
            if len(lineas)*valor_h*1.25 <= h*.55 and all(medir_texto(l,valor_h/PT_MM)[0]<=w-2 for l in lineas):
                break
            valor_h*=.85
        celdas.append(dict(tag=tag,titulo=titulo,x=x,ancho=w,alto=h,titulo_h=titulo_h,
                            valor_h=valor_h,lineas=lineas))
        x += w
    return celdas
