from html import escape

import pandas as pd
import streamlit as st

from motor import calcular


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
    for col, (forma, datos) in zip(st.columns(len(formas)), formas):
        col.markdown(f"**{forma} · presión (MPa)**")
        col.line_chart(
            datos.sort_values("B* (m)"),
            x="B* (m)",
            y=presiones,
            color=["#17677C", "#C57724", "#80549C"],
        )
    st.subheader("Coeficientes de balasto (MN/m³)")
    balasto = df[["B* (m)", "Forma", "Ks", "Ksp30"]]
    st.dataframe(balasto.round(3), hide_index=True, width="stretch")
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
        "<style>body{font:14px sans-serif;color:#173c48}table{border-collapse:collapse}"
        "td,th{padding:5px;border:1px solid #abc}h2{break-after:avoid}"
        "@media print{button{display:none}}@page{size:A4 landscape}</style>"
        f'<button onclick="window.print()">Imprimir / guardar PDF</button><h1>{nombre}</h1>{aviso}'
    )
    for titulo, tabla in [
        ("Datos", pd.DataFrame(resumen.items(), columns=["Campo", "Valor"])),
        ("Estratos", activos),
        ("Factores", fac),
        ("Terreno", detalle),
        ("Presiones (MPa)", df[columnas]),
        ("Balasto (MN/m³)", balasto),
    ]:
        informe += f"<h2>{titulo}</h2>" + tabla.round(6).to_html(index=False, border=0)
    informe += media + "".join(f"<p>{escape(n)}</p>" for n in notas)
    st.download_button(
        "Descargar informe para imprimir", informe, f"{nombre}.html", "text/html"
    )
