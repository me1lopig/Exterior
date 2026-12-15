"""Perfiles separados por magnitud, unidad y punto de reconocimiento."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def perfil_resultados(df: pd.DataFrame, titulo: str) -> go.Figure:
    datos = df.dropna(subset=["profundidad_m"]).copy()
    datos = datos[datos["valor"].notna() | datos["minimo"].notna() | datos["maximo"].notna()]
    if datos.empty:
        figura = go.Figure()
        figura.add_annotation(text="Sin resultados numericos para representar", showarrow=False)
        return figura
    magnitudes = list(datos.groupby(["parametro", "unidad"], dropna=False, sort=True))
    figura = make_subplots(rows=1, cols=len(magnitudes), shared_yaxes=True,
                          subplot_titles=[f"{p} ({u})" for (p, u), _ in magnitudes])
    for columna, ((parametro, unidad), subset) in enumerate(magnitudes, 1):
        for (grupo, punto, metodo), serie in subset.groupby(["grupo", "punto", "metodo"], dropna=False):
            serie = serie.sort_values("profundidad_m")
            nombre = f"{grupo} / {punto} / {metodo}"
            valores = serie[serie["valor"].notna()]
            if not valores.empty:
                figura.add_trace(go.Scatter(x=valores["valor"], y=valores["profundidad_m"],
                                           mode="lines+markers", name=nombre), row=1, col=columna)
            intervalos = serie[serie["valor"].isna() & serie["minimo"].notna() & serie["maximo"].notna()]
            for _, fila in intervalos.iterrows():
                figura.add_trace(go.Scatter(x=[fila["minimo"], fila["maximo"]],
                    y=[fila["profundidad_m"], fila["profundidad_m"]], mode="lines+markers",
                    name=f"{nombre} (intervalo)", showlegend=False), row=1, col=columna)
        figura.update_xaxes(title_text=f"{parametro} ({unidad})", row=1, col=columna)
        figura.update_yaxes(autorange="reversed", title_text="Profundidad (m)" if columna == 1 else None,
                            row=1, col=columna)
    figura.update_layout(title=titulo, plot_bgcolor="white", paper_bgcolor="white",
                         margin=dict(l=30, r=20, t=80, b=35))
    return figura
