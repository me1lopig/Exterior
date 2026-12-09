"""Operaciones auxiliares para series de penetracion dinamica DPSH."""

from __future__ import annotations

import numpy as np
import pandas as pd


def separar_tramos_contiguos(tabla: pd.DataFrame) -> list[pd.DataFrame]:
    """Separa una serie DPSH en tramos sin convertirla en arrays NumPy.

    Se considera discontinuidad una separacion mayor que 1,5 veces el paso
    mediano positivo entre lecturas consecutivas.
    """
    ordenada = tabla.sort_values("profundidad_m").dropna(
        subset=["profundidad_m", "n20"]
    )
    if len(ordenada) < 2:
        return [ordenada.copy()] if len(ordenada) else []

    diferencias = np.diff(ordenada["profundidad_m"].to_numpy(dtype=float))
    positivas = diferencias[diferencias > 0]
    paso = float(np.median(positivas)) if len(positivas) else 0.0
    cortes = (
        (np.where(diferencias > 1.5 * paso)[0] + 1).tolist()
        if paso > 0
        else []
    )
    limites = [0, *cortes, len(ordenada)]
    return [
        ordenada.iloc[inicio:fin].copy()
        for inicio, fin in zip(limites[:-1], limites[1:])
        if fin > inicio
    ]


def curvas_dpsh(dpsh: pd.DataFrame, lecturas: pd.DataFrame, escala: float, sentidos: dict[str,int] | None = None) -> list[dict]:
    """Devuelve las curvas con tramos independientes cuando hay lagunas."""
    curvas = []
    for ensayo in dpsh.itertuples(index=False):
        grupo = lecturas[lecturas["ensayo_id"] == ensayo.ensayo_id]
        sentido = (sentidos or {}).get(str(ensayo.ensayo_id),1)
        tramos = []
        for tramo in separar_tramos_contiguos(grupo):
            tramos.append([
                {"s_m": float(ensayo.s_m) + sentido * float(fila.n20) * escala,
                 "z_m": float(ensayo.cota_inicio_m) - float(fila.profundidad_m),
                 "n20": float(fila.n20)}
                for fila in tramo.itertuples(index=False)
            ])
        curvas.append({
            "ensayo_id": str(ensayo.ensayo_id),
            "s_m": float(ensayo.s_m),
            "cota_inicio_m": float(ensayo.cota_inicio_m),
            "profundidad_m": float(ensayo.profundidad_m),
            "sentido": sentido, "escala_grafica": escala,
            "tramos": tramos,
        })
    return curvas



def distribucion_curvas(
    dpsh: pd.DataFrame,
    lecturas: pd.DataFrame | None,
    escala_solicitada: float,
    sondeos: pd.DataFrame | None = None,
    rango_pk: tuple[float, float] | None = None,
) -> tuple[float, dict[str, int]]:
    """Escala solicitada comun y sentido positivo en todos los ensayos.

    No se reduce por proximidad ni se invierte en el borde. La abscisa
    de la curva es auxiliar; PK y cotas de ensayo no cambian.
    """
    if not np.isfinite(escala_solicitada) or escala_solicitada <= 0:
        raise ValueError('Escala grafica de penetracion no valida.')
    if rango_pk is not None:
        a,b=map(float,rango_pk)
        if not np.isfinite(a+b) or b<=a:
            raise ValueError('Limites PK de penetracion no validos.')
    return float(escala_solicitada), {str(r.ensayo_id):1 for r in dpsh.itertuples(index=False)}


def limite_grafico_dpsh(dpsh, lecturas, escala, rango_pk):
    """Extremo de encuadre, distinto del limite geologico y del PK final."""
    a,b=map(float,rango_pk)
    if dpsh is None or dpsh.empty or lecturas is None or lecturas.empty:
        return b
    maximos=lecturas.groupby('ensayo_id')['n20'].max().to_dict()
    extremos=[b]
    for r in dpsh.itertuples(index=False):
        if a-1e-8<=r.s_m<=b+1e-8:
            n=float(maximos.get(r.ensayo_id,0.))
            if np.isfinite(n):
                extremos.append(float(r.s_m)+max(0.,n)*escala)
    extremos.extend(d['extremo'] for d in escalas_individuales(dpsh,lecturas,escala,rango_pk))
    extremo=max(extremos)
    return extremo+max(.2,(extremo-a)*.025) if extremo>b else b


def referencia_golpes(escala, ancho_disponible):
    """Longitud de barra auxiliar en unidades de modelo, no una distancia PK."""
    if not np.isfinite(escala) or escala<=0: raise ValueError("Escala no valida.")
    capacidad=float(ancho_disponible)/float(escala)
    if not np.isfinite(capacidad) or capacidad<1: return 0,0.
    candidatos=[n*10**k for k in range(7) for n in (1,2,5)]
    n=max(v for v in candidatos if v<=capacidad)
    return n,n*escala


def escalas_individuales(dpsh, lecturas, escala, rango_pk, sondeos=None):
    """Ejes N20 auxiliares, anclados en PK real y bajo las lecturas.

    Todos usan la escala solicitada; el fondo se escalona para evitar
    invadir otras curvas y ejes horizontales. No altera datos medidos.
    """
    import math
    if dpsh is None or dpsh.empty or lecturas is None or lecturas.empty:
        return []
    a,b=map(float,rango_pk)
    curvas=curvas_dpsh(dpsh,lecturas,escala)
    curvas=[c for c in curvas if a-1e-8<=c['s_m']<=b+1e-8]
    datos=[]
    for c in curvas:
        puntos=[p for tramo in c['tramos'] for p in tramo]
        if not puntos: continue
        maximo=max(0.,max(p['n20'] for p in puntos))
        # Menos graduaciones en ejes de poca anchura; no cambia la escala.
        ancho=maximo*escala
        ancho_referencia=max(b-a,ancho,.01)
        divisiones=max(1,min(5,int(ancho/(ancho_referencia*.035))))
        objetivo=max(1.,maximo/divisiones)
        potencia=10**math.floor(math.log10(objetivo))
        paso=next(n*potencia for n in (1,2,5,10) if n*potencia>=objetivo)
        nmax=max(paso,math.ceil(maximo/paso)*paso)
        pk=c['s_m']
        zf=min(p['z_m'] for p in puntos)
        datos.append(dict(ensayo_id=c['ensayo_id'],pk=pk,cota_inicio=c['cota_inicio_m'],
            fondo=zf,extremo=pk+nmax*escala,
            marcas=[{'n20':int(i*paso),'x':pk+i*paso*escala} for i in range(int(round(nmax/paso))+1)],
            primera=puntos[0]))
    if not datos: return []
    relief=max(d['cota_inicio'] for d in datos)-min(d['fondo'] for d in datos)
    separacion=max(.18,.045*relief)
    ocupadas=[]
    for d in sorted(datos,key=lambda d:(d['pk'],d['ensayo_id'])):
        a0,b0=d['pk'],d['extremo']
        fondo=min(q['fondo'] for q in datos if q['pk']<=b0 and q['extremo']>=a0)
        if sondeos is not None and not sondeos.empty:
            for r in sondeos.itertuples(index=False):
                if a0<=r.s_m<=b0:
                    fondo=min(fondo,float(r.cota_boca_m)-float(r.profundidad_m))
        y=fondo-separacion
        for q in ocupadas:
            if q['pk']<=b0 and q['extremo']>=a0:
                y=min(y,q['y']-3*separacion)
        d.update(y=y,tick=separacion*.3,etiqueta_y=y-separacion*.55,
                 titulo_y=y-separacion*1.35)
        ocupadas.append(d)
    return ocupadas


def escala_recomendada(dpsh,lecturas,sondeos,rango_pk,actual):
    """Sugerencia conservadora; no cambia el valor solicitado."""
    if dpsh.empty or lecturas.empty: return actual
    a,b=rango_pk
    estaciones=sorted(set([float(x) for x in dpsh['s_m'] if a<=x<=b]+
                         [float(x) for x in sondeos['s_m'] if a<=x<=b]))
    maximos=lecturas.groupby('ensayo_id')['n20'].max().to_dict()
    sugerencias=[float(actual)]
    for r in dpsh.itertuples(index=False):
        if not a<=r.s_m<=b: continue
        n=float(maximos.get(r.ensayo_id,0))
        if not np.isfinite(n) or n<=0: continue
        siguientes=[x-r.s_m for x in estaciones if x>r.s_m+1e-8]
        hueco=min(siguientes,default=(b-a)*.15)
        sugerencias.append(max(.005,.8*hueco/n))
    return max(.005,min(sugerencias))
