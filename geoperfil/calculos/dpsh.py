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
