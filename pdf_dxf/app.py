"""Aplicación Streamlit PDF vectorial a CAD DXF."""
from __future__ import annotations

import fitz
import streamlit as st

from geocad.conversion import convert_batch, load_pdfs, result_is_current

st.set_page_config(page_title="PDF a CAD · DXF", page_icon="📐", layout="wide")
st.title("PDF a CAD")
st.caption("Convierte PDF vectoriales a dibujos DXF editables para AutoCAD y BricsCAD.")
st.info("El resultado es un DXF, No usar PDF escaneados no se reconstruyen automáticamente líneas ni textos editables. Las imágenes del PDF se mantienen vinculadas al DXF.")
st.markdown("Según directiva ITQ404")

def clear_results():
    st.session_state.pop("cad_result", None)

with st.sidebar:
    st.header("Opciones")
    per_page = st.checkbox("Generar también un DXF por página", value=True, on_change=clear_results)
    st.caption("Unidad CAD: milímetros · Formato DXF R2013")

uploaded = st.file_uploader(
    "Sube uno o varios PDF, o un ZIP con archivos PDF",
    type=["pdf", "zip"], accept_multiple_files=True,
    help="Máximo 40 PDF, 20 MB por PDF y 100 MB de datos descomprimidos por lote.",
    on_change=clear_results,
)

col1, col2 = st.columns([3, 1])
with col1:
    run = st.button("Convertir a DXF", type="primary", use_container_width=True,
                    disabled=not uploaded)
with col2:
    if st.button("Limpiar", use_container_width=True):
        st.session_state.pop("cad_result", None)
        st.rerun()

if run:
    try:
        with st.spinner("Convirtiendo PDF a DXF y comprobando los archivos..."):
            entries = [(f.name, f.getvalue()) for f in uploaded]
            st.session_state["cad_result"] = convert_batch(entries, per_page=per_page)
    except (ValueError, RuntimeError) as exc:
        st.session_state.pop("cad_result", None)
        st.error(str(exc))
    except Exception as exc:
        st.session_state.pop("cad_result", None)
        st.error(f"Error inesperado durante la conversión: {exc}")

result = st.session_state.get("cad_result")
if result is not None and not result_is_current(result):
    # Streamlit mantiene session_state entre reruns y despliegues de codigo.
    # Los resultados de versiones antiguas carecen de ciertos campos.
    st.session_state.pop("cad_result", None)
    st.warning("Los resultados guardados pertenecen a una versión anterior. "
               "Pulsa «Convertir a DXF» para generarlos de nuevo.")
    result = None
if result:
    reports = result["reports"]
    st.success("Conversión finalizada.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Documentos", len(reports))
    c2.metric("Páginas", sum(r["paginas"] for r in reports))
    c3.metric("Archivos DXF", sum(r["archivos_dxf"] for r in reports))
    st.download_button(
        "Descargar dibujos CAD (ZIP)", result["zip_bytes"],
        file_name="cad.zip", mime="application/zip",
        type="primary", use_container_width=True,
    )
    st.dataframe([{"PDF original": r["documento"], "DXF completo": r.get("dxf", "—"),
                   "Páginas": r["paginas"]} for r in reports],
                 hide_index=True, use_container_width=True)
    warnings = [(r["documento"], message) for r in reports for message in r["avisos"]]
    if warnings:
        with st.expander(f"Avisos de conversión ({len(warnings)})"):
            for filename, message in warnings:
                st.warning(f"{filename}: {message}")
    st.caption("Nombres cortos: 1.dxf = PDF 1 completo; 1-1.dxf = hoja 1. Imágenes vinculadas: i1.png, i2.png... Mantén todos los archivos juntos.")

if uploaded:
    with st.expander("Previsualizar PDF original"):
        try:
            documents = load_pdfs([(f.name, f.getvalue()) for f in uploaded])
            file_name = st.selectbox("Documento", [name for name, _ in documents])
            selected = next(data for name, data in documents if name == file_name)
            with fitz.open(stream=selected, filetype="pdf") as doc:
                sheet = st.number_input("Página", min_value=1, max_value=len(doc), value=1, step=1)
                bitmap = doc[sheet - 1].get_pixmap(matrix=fitz.Matrix(1.0, 1.0), alpha=False)
                st.image(bitmap.tobytes("png"), use_container_width=True)
        except Exception as exc:
            st.warning(f"Previsualización no disponible: {exc}")

st.caption("Los PDF se procesan temporalmente en el servidor. Para documentos confidenciales, utiliza una instalación privada o local.")
