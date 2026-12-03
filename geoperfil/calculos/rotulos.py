"""Posicionamiento exclusivamente grafico: las coordenadas del ensayo no cambian."""
from __future__ import annotations

import math


def situar_rotulo(cajas, x, y, texto, ancho_letra, alto_letra, separacion, lado=1, limites=None):
    """Devuelve x, y, lado; registra una caja aproximada en unidades del perfil.

    El ancho es una estimacion conservadora, no una medicion tipografica.
    El anclaje real (x,y) se conserva para la llamada. Se prefiere el lado
    solicitado, salvo que el otro tenga espacio suficiente dentro del encuadre.
    """
    x,y,ancho_letra,alto_letra,separacion = map(float,(x,y,ancho_letra,alto_letra,separacion))
    if not all(map(math.isfinite,(x,y,ancho_letra,alto_letra,separacion))) or min(ancho_letra,alto_letra,separacion)<=0:
        raise ValueError("Dimensiones de rotulo no validas.")
    lado = 1 if lado >= 0 else -1
    ancho = max(ancho_letra,len(str(texto))*ancho_letra)
    if limites is not None:
        izquierda,derecha = map(float,limites)
        disponible = derecha-x if lado>0 else x-izquierda
        alternativo = x-izquierda if lado>0 else derecha-x
        if disponible < separacion+ancho and alternativo > disponible:
            lado = -lado
    xx = x+lado*separacion
    izq,der = (xx,xx+ancho) if lado>0 else (xx-ancho,xx)
    yy = y
    while any(izq<b[1] and der>b[0] and abs(yy-b[2])<max(alto_letra,b[3])*1.4 for b in cajas):
        yy -= alto_letra*1.5
    cajas.append((izq,der,yy,alto_letra))
    return xx,yy,lado
