from html import escape
import logging
from hashlib import sha256
import informes

import pandas as pd
import streamlit as st

from motor import calcular

COLORES = ["#17677C", "#B85F19", "#754598"]
ANCHO = "B* (m)"


def grafica(datos, titulo, unidad, series):
    """SVG autónomo. Las abscisas son anchos reales, no índices de fila."""
    from math import floor, log10

    orden = datos.sort_values(ANCHO)
    anchos = sorted(set(orden[ANCHO]))
    minimo, maximo = anchos[0], anchos[-1]
    pico = max(0, orden[series].max().max())
    base = 10 ** floor(log10(pico / 4)) if pico else 1
    paso = next(
        n * base for n in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if n * base * 4 >= pico
    )

    def x(b):
        return 279 if maximo == minimo else 72 + 414 * (b - minimo) / (maximo - minimo)

    def y(v):
        return 210 - 150 * v / (4 * paso)

    def fmt(v):
        return f"{v:.5g}".replace(".", ",")

    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="510" height="260" viewBox="0 0 510 260" role="img" aria-label="{escape(titulo)}" font-family="sans-serif" font-size="12" fill="#173c48">',
        f'<text x="12" y="20" font-weight="bold" font-size="16">{escape(titulo)} ({unidad})</text>',
    ]
    for i in range(5):
        h = y(i * paso)
        partes.append(
            f'<path d="M66 {h} H493" stroke="#bfd1d6"/><text x="60" y="{h+4}" text-anchor="end">{fmt(i*paso)}</text>'
        )
    # Si hay anchos próximos, conservar los extremos y evitar textos superpuestos.
    ultimo = -100
    for b in anchos:
        if b != maximo and (x(b) - ultimo < 52 or x(maximo) - x(b) < 52):
            continue
        partes.append(f'<text x="{x(b)}" y="229" text-anchor="middle">{fmt(b)}</text>')
        ultimo = x(b)
    partes.append(
        '<text x="279" y="251" text-anchor="middle">Ancho equivalente B* (m)</text>'
    )
    for i, serie in enumerate(series):
        color = COLORES[i]
        # Servicio coincide con una de las dos curvas en cada ancho.
        servicio = serie == "Servicio"
        estilo = 'stroke-dasharray="6 4"' if servicio else ""
        pos = 35 + i * 160
        partes.append(
            f'<path d="M{pos} 40 h25" stroke="{color}" stroke-width="3" {estilo}/><text x="{pos+30}" y="44">{escape(serie)}</text>'
        )
        puntos = [(x(b), y(v)) for b, v in zip(orden[ANCHO], orden[serie])]
        coords = " ".join(f"{a},{h}" for a, h in puntos)
        partes.append(
            f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.5" {estilo}/>'
        )
        for a, h in puntos:
            if servicio:
                partes.append(
                    f'<circle cx="{a}" cy="{h}" r="5" stroke="{color}" stroke-width="2" fill="none"/>'
                )
            else:
                partes.append(f'<circle cx="{a}" cy="{h}" r="3" fill="{color}"/>')
    return "".join(partes) + "</svg>"


ESTILO = """
body{font:12px sans-serif;color:#173c48;margin:8px auto;max-width:1100px}
h1,h2{margin:8px 0}table{width:100%;border-collapse:collapse}
td,th{padding:3px 6px;border:1px solid #abc;text-align:right}
table:first-of-type td{padding:1px 6px}
td:first-child,th:first-child{text-align:left}th{background:#e2eeee}
p{margin:9px 0}svg{display:inline-block;width:49%;height:auto;vertical-align:top}
@media screen and (max-width:740px){svg{width:100%}}
@media print{button{display:none}h2:nth-of-type(2),h2:nth-of-type(6),section{break-before:page}
h2{break-after:avoid}tr,svg{break-inside:avoid}}
@page{size:A4 landscape;margin:12mm;@bottom-right{content:counter(page) " / " counter(pages);font:10pt sans-serif}}
"""


def reiniciar():
    st.session_state.clear()


def mostrar(nombre, campos, anchos, estratos, notas):
    losa = nombre == "Losas"
    st.set_page_config(page_title=f"{nombre} en suelos", layout="wide")
    st.caption("GEOTECNIA  /  CIMENTACIONES SUPERFICIALES")
    titulo, accion = st.columns([4, 1])
    titulo.title(f"{nombre} en suelos")
    accion.button("Restablecer", on_click=reiniciar)
    aviso = "Réplica de ensayo del Excel. Requiere revisión técnica antes de su uso en proyecto."
    st.warning(aviso)
    p, resumen = {}, {}

    def grupo(claves, numero=3):
        columnas = st.columns(numero)
        for i, clave in enumerate(k for k in claves.split() if k in campos):
            col = columnas[i % numero]
            etiqueta, inicial, *opciones = campos[clave]
            if opciones:
                mapa = opciones[0]
                valor = col.selectbox(
                    etiqueta,
                    list(mapa),
                    index=list(mapa).index(inicial),
                    format_func=mapa.get,
                    key=clave,
                )
                p[clave] = valor if clave == "situacion" else valor == "1"
                resumen[etiqueta] = mapa[valor]
            elif isinstance(inicial, str):
                resumen[etiqueta] = col.text_input(etiqueta, key=clave)
            else:
                p[clave] = resumen[etiqueta] = col.number_input(
                    etiqueta, value=inicial, step=0.1, format="%.4f", key=clave
                )

    with st.expander("Datos del trabajo"):
        grupo("peticionario trabajo expediente")
    st.subheader("Geometría y asiento admisible")
    grupo("circular D asiento largo largoAsiento")
    p["anchos"] = [
        col.number_input(f"B{i+1}* (m)", value=float(b), step=0.1, format="%.3f")
        for i, (col, b) in enumerate(zip(st.columns(5), anchos))
    ]
    with st.expander("Terreno, agua y condiciones de cálculo", expanded=True):
        grupo(
            "sinDrenaje situacion resistenciaSuperior phi c beta talud nf flujo gradiente gammaSum gammaAp"
        )
        grupo("sobrecarga gammaSup altura")
        grupo("cuVariable z0 cu0 z1 cu1", 5)
    st.subheader("Estratos bajo la base")
    st.caption(
        "Profundidades desde la base. Solo se calculan las filas con unidad identificada."
    )
    cabecera = ["Unidad", "Inicio (m)", "Fin (m)", "E (MPa)", "ν"]
    base = pd.DataFrame(
        estratos + [["", None, None, None, None]] * (5 - len(estratos)),
        columns=cabecera,
    )
    editado = st.data_editor(
        base,
        hide_index=True,
        width="stretch",
        key="capas",
        column_config={
            k: st.column_config.NumberColumn(format="%.4f") for k in cabecera[1:]
        },
    )
    activos = editado[editado["Unidad"].fillna("").str.strip() != ""]
    p["estratos"] = list(activos.itertuples(index=False, name=None))
    with st.expander("Hipótesis y limitaciones"):
        for nota in notas:
            st.write("• " + nota)
    try:
        factores, filas = calcular(p, losa)
    except ValueError as exc:
        st.error(str(exc))
        return
    except ArithmeticError:
        st.error("No se puede calcular con estas proporciones. Revise las dimensiones.")
        return

    df = pd.DataFrame(filas)
    fac = pd.DataFrame([factores])
    st.subheader("Presión vertical admisible de servicio")
    st.caption("Presiones en MPa. La menor de las dos presiones determina el servicio.")
    presiones = ["Hundimiento", "Asientos", "Servicio"]
    columnas = ["B* (m)", "Forma", *presiones, "Limita", "Espesor > 2B"]
    st.dataframe(df[columnas].round(5), hide_index=True, width="stretch")
    formas = df.groupby("Forma", sort=False)
    figuras = []
    for col, (forma, datos) in zip(st.columns(len(formas)), formas):
        col.markdown(f"**{forma} · presión (MPa)**")
        col.line_chart(
            datos.sort_values("B* (m)"),
            x="B* (m)",
            y=presiones,
            color=COLORES,
        )
        figuras.append(grafica(datos, f"Presión · {forma.lower()}", "MPa", presiones))
    st.subheader("Coeficientes de balasto (MN/m³)")
    balasto = df[["B* (m)", "Forma", "Ks", "Ksp30"]]
    st.dataframe(balasto.round(3), hide_index=True, width="stretch")
    for col, magnitud in zip(st.columns(2), ["Ks", "Ksp30"]):
        curva = balasto.pivot_table(
            index=ANCHO, columns="Forma", values=magnitud, aggfunc="first"
        ).reset_index()
        series = list(formas.groups)
        col.markdown(f"**{magnitud} (MN/m³)**")
        col.line_chart(curva, x=ANCHO, y=series, color=COLORES[: len(series)])
        figuras.append(grafica(curva, magnitud, "MN/m³", series))
    media = ""
    if losa:
        media = f"Media Ksp30 de las cuatro primeras anchuras · {df.Ksp30.iloc[:4].mean():.2f} MN/m³"
        st.info(media)
    detalle = df[["B* (m)", "ck (kPa)", "γk (kN/m³)", "dc", "dq"]].iloc[
        :: 1 if losa else 2
    ]
    with st.expander("Factores de capacidad y corrección"):
        for tabla in (fac, detalle):
            st.dataframe(tabla.round(5), hide_index=True, width="stretch")
    informe = (
        f'<!doctype html><meta charset="utf-8"><title>{nombre}</title>'
        f"<style>{ESTILO}</style>"
        f'<button onclick="window.print()">Imprimir / guardar PDF</button><h1>{nombre}</h1>{aviso}'
    )
    tablas = [
        ("Datos", pd.DataFrame(resumen.items(), columns=["Campo", "Valor"])),
        ("Estratos", activos),
        ("Factores", fac),
        ("Terreno", detalle),
        ("Presiones (MPa)", df[columnas]),
        ("Balasto (MN/m³)", balasto),
    ]
    for titulo, tabla in tablas:
        informe += f"<h2>{titulo}</h2>" + tabla.round(6).to_html(index=False, border=0)
    informe += media + "".join(f"<p>{escape(n)}</p>" for n in notas)
    informe += (
        f"<section><h2>{nombre} · Presiones y balasto</h2>"
        "<p>Los círculos huecos señalan la presión de servicio en cada ancho. "
        "Las líneas unen los valores calculados.</p>" + "".join(figuras) + "</section>"
    )
    st.subheader("Descargar informe")
    st.caption(
        "El informe incluye los datos actuales, las tablas y las gráficas. En Word puedes editar el texto y las tablas."
    )
    botones = st.columns(3)
    # Los botones reciben archivos terminados. Se mantiene una sola versión por sesión.
    clave = sha256(informe.encode()).hexdigest()
    if st.session_state.get("version_informe") != clave:
        st.session_state.version_informe = clave
        st.session_state.archivos = {}
    archivos = st.session_state.archivos
    formatos = [
        ("PDF", informes.pdf, "pdf", "application/pdf"),
        ("Word (.docx)", informes.word, "docx", informes.MIME_WORD),
        ("HTML", None, "html", "text/html"),
    ]
    for col, (etiqueta, crear, extension, mime) in zip(botones, formatos):
        with col:
            if extension not in archivos:
                try:
                    archivos[extension] = (
                        crear(nombre, aviso, tablas, media, notas, figuras)
                        if crear
                        else informe
                    )
                except Exception as error:
                    logging.exception("Fallo al crear %s de %s", extension, nombre)
                    causa = (
                        f"Falta el módulo {error.name}"
                        if isinstance(error, ModuleNotFoundError)
                        else type(error).__name__
                    )
                    st.error(
                        f"No se pudo crear {etiqueta}. {causa}. Revisa las dependencias y el registro del servidor. Puedes descargar el HTML."
                    )
                    st.button("Reintentar", key="reintento_" + extension)
                    continue
            st.download_button(
                f"Descargar {etiqueta}",
                archivos[extension],
                f"Informe_{nombre}.{extension}",
                mime,
                on_click="ignore",
                width="stretch",
            )
