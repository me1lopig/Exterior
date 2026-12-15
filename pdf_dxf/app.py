"""SondeosCAD v2. Ejecutar: streamlit run app.py"""
from __future__ import annotations

import io
import json

import fitz
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from geocad.geotech import parse_filename_sondeo
from geocad.pipeline import load_pdfs,process_batch
from geocad.semantic import RGB
from ejemplos.generar_demo import crear_pdf_demo

st.set_page_config(page_title="SondeosCAD | PDF a DXF",page_icon="🧱",layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""
<style>
 .block-container {max-width: 1280px; padding-top: 2rem;}
 div[data-testid="stMetric"] {background:#f3f7f9; border:1px solid #e0e9ee; border-radius:12px; padding:12px;}
 h1,h2,h3 {letter-spacing:-.02em;}
</style>
""",unsafe_allow_html=True)

st.title("SondeosCAD")
st.caption("Conversor PDF → DXF gráfico y columna geotécnica | Prototipo v0.2 · procesamiento en el servidor")
st.info("Los archivos se procesan temporalmente en el servidor que aloja Streamlit. No subas documentación confidencial a una instancia pública sin autorización. La extracción requiere revisión frente al PDF original.", icon="ℹ️")

with st.sidebar:
    st.header("Configuración")
    graphic=st.checkbox("DXF gráfico fiel a la hoja",value=True,
                       help="Genera DXF por hoja y otro con todas las hojas alineadas en el espacio modelo.")
    semantic=st.checkbox("DXF de columna geotécnica",value=True,
                        help="Dibujo a escala vertical y datos de los intervalos detectados.")
    scale=st.slider("Escala gráfica vertical (mm por m)",min_value=2.0,max_value=12.0,
                    value=5.0,step=0.5)
    tolerance=st.number_input("Tolerancia de continuidad (m)",min_value=0.0,max_value=0.50,
                              value=0.02,step=0.01,format="%.2f")
    with st.expander("Ventana de detección de litología",expanded=False):
        st.caption("Fracciones relativas de la página (0–1). Ajustadas para los registros CC-S04 / CC-S05.")
        x0=st.number_input("x inicial",min_value=0.0,max_value=1.0,value=0.105,step=0.005,format="%.3f")
        x1=st.number_input("x final",min_value=0.0,max_value=1.0,value=0.390,step=0.005,format="%.3f")
        y0=st.number_input("y inicial",min_value=0.0,max_value=1.0,value=0.200,step=0.005,format="%.3f")
        y1=st.number_input("y final",min_value=0.0,max_value=1.0,value=0.910,step=0.005,format="%.3f")
    st.divider()
    st.caption("Formato de exportación: DXF R2013, unidades de dibujo mm. Los logotipos son PNG enlazados.")

st.download_button("Descargar PDF de ejemplo SINTÉTICO", crear_pdf_demo(),
                   file_name="sondeo_demo_sintetico.pdf", mime="application/pdf",
                   help="PDF ficticio para probar la conversión sin subir documentos reales.")

upload=st.file_uploader("Carga PDF individuales o ZIP que contenga los registros de sondeos",
                        type=["pdf","zip"],accept_multiple_files=True,
                        help="Máximo 40 PDF, 20 MB por PDF y 100 MB descomprimidos por lote.")
col_run,col_reset=st.columns([3,1])
with col_run:
    start=st.button("Convertir y validar",type="primary",use_container_width=True,disabled=not upload or not(graphic or semantic))
with col_reset:
    if st.button("Limpiar resultados",use_container_width=True):
        st.session_state.pop("conversion",None)
        st.rerun()

if start:
    if x0>=x1 or y0>=y1:
        st.error("La ventana litológica debe cumplir x inicial < x final e y inicial < y final.")
    else:
        try:
            with st.status("Procesando registros y creando archivos CAD…",expanded=True) as status:
                st.write("Validando archivos y estructura de los PDF")
                inputs=[(f.name,f.getvalue()) for f in upload]
                st.write("Convirtiendo geometría y extrayendo intervalos litológicos")
                result=process_batch(inputs,scale_mm_m=scale,
                            bbox_fraction=(x0,y0,x1,y1),tolerance_m=tolerance,
                            graphic=graphic,semantic=semantic)
                st.session_state["conversion"]=result
                status.update(label="Conversión y auditorías finalizadas",state="complete",expanded=False)
        except Exception as exc:
            st.session_state.pop("conversion",None)
            st.exception(exc)

result=st.session_state.get("conversion")
if not result:
    st.markdown("### Qué genera la aplicación")
    a,b,c=st.columns(3)
    a.markdown("**01 · CAD gráfico**\n\nCada página del PDF conserva líneas, rellenos y textos en capas CAD editables.")
    b.markdown("**02 · CAD geotécnico**\n\nReconstruye los intervalos litológicos detectados como columna vertical a escala.")
    c.markdown("**03 · Validación**\n\nCSV, JSON y PDF con la trazabilidad, auditorías y posibles huecos o solapes.")
else:
    reports=result["reports"]
    rows=result["rows"]
    errs=sum(r["counts"]["ERROR"] for r in reports)
    warns=sum(r["counts"]["AVISO"] for r in reports)
    a,b,c,d=st.columns(4)
    a.metric("Sondeos",len(reports))
    b.metric("Páginas",sum(r["pages"] for r in reports))
    c.metric("Intervalos únicos",sum(r["interval_count"] for r in reports))
    d.metric("Incidencias",f"{errs} errores · {warns} avisos")
    st.download_button("Descargar resultados DXF + informe PDF + CSV + JSON (.zip)",
                       result["zip_bytes"],file_name="sondeos_CAD_v2_resultados.zip",
                       mime="application/zip",type="primary",use_container_width=True)
    t_data,t_validation,t_source,t_method=st.tabs(["Datos geotécnicos","Validación","Documento original","Metodología"])
    with t_data:
        borehole=st.selectbox("Sondeo",[r["borehole"] for r in reports],key="borehole_sel")
        report=next(r for r in reports if r["borehole"]==borehole)
        df=pd.DataFrame([x for x in rows if x["sondeo"]==borehole])
        if df.empty:
            st.warning("No se han detectado intervalos explícitos para este documento.")
        else:
            st.dataframe(df[["inicio_m","fin_m","espesor_m","grupo_visual","descripcion_literal","paginas_origen"]],
                         hide_index=True,use_container_width=True)
            st.caption("Grupo visual: clasificación heurística para coloreado. La descripción literal es el dato extraído.")
            fig=go.Figure()
            for v in report["intervals"]:
                rr,gg,bb=RGB.get(v["visual_group"],RGB["otros"])
                fig.add_shape(type="rect",x0=0,x1=1,y0=v["top_m"],y1=v["bottom_m"],
                              fillcolor=f"rgb({rr},{gg},{bb})",line=dict(color="#576a72",width=1))
                fig.add_trace(go.Scatter(x=[.50],y=[(v["top_m"]+v["bottom_m"])/2],
                                         text=[f"{v['top_m']:.2f} - {v['bottom_m']:.2f} m<br>{v['description']}"],
                                         mode="markers",marker=dict(size=1,opacity=0),
                                         hovertemplate="%{text}<extra></extra>",showlegend=False))
            fig.update_layout(title=f"Columna litológica: {borehole}",height=520,
                              margin=dict(l=10,r=10,t=48,b=10),showlegend=False,
                              xaxis=dict(visible=False,range=[-0.15,1.15]),
                              yaxis=dict(title="Profundidad (m)",autorange="reversed"),
                              plot_bgcolor="white")
            st.plotly_chart(fig,use_container_width=True)
        st.download_button("Descargar tabla de intervalos (CSV)",result["intervalos_csv"],
                           file_name="intervalos_todos.csv",mime="text/csv")
    with t_validation:
        all_issues=[]
        for rep in reports:
            for issue in rep["issues"]:
                all_issues.append({"sondeo":rep["borehole"],**issue})
        if all_issues:
            st.dataframe(pd.DataFrame(all_issues),hide_index=True,use_container_width=True)
        else:
            st.success("No se han detectado incidencias con los controles actuales.")
        st.caption("Auditoría DXF ≠ comparación visual CAD/PDF. Es necesaria una inspección de los archivos DXF en AutoCAD o BricsCAD.")
        with st.expander("Diagnóstico estructural por página"):
            for rep in reports:
                st.write(f"**{rep['borehole']}**")
                st.dataframe(pd.DataFrame(rep["page_diagnostics"]),hide_index=True,use_container_width=True)
        st.download_button("Descargar validación completa (JSON)",json.dumps(reports,ensure_ascii=False,indent=2).encode("utf-8"),
                           file_name="validacion_lote.json",mime="application/json")
    with t_source:
        if not upload:
            st.info("Vuelve a cargar el archivo PDF/ZIP para previsualizar el original.")
        else:
            try:
                available=load_pdfs([(f.name,f.getvalue()) for f in upload])
                fn=st.selectbox("Documento PDF",[x[0] for x in available],key="preview_source")
                raw=next(b for name,b in available if name==fn)
                with fitz.open(stream=raw,filetype="pdf") as doc:
                    n=st.number_input("Hoja",min_value=1,max_value=len(doc),value=1,step=1)
                    png=doc[n-1].get_pixmap(matrix=fitz.Matrix(1.2,1.2),alpha=False).tobytes("png")
                st.image(png,caption=f"{fn} · hoja {n}",use_container_width=True)
            except Exception as ex:
                st.warning(f"No se pudo crear la previsualización: {ex}")
    with t_method:
        st.markdown("""**CAD gráfico:** conversor PyMuPDF + ezdxf reutilizado de la versión anterior.
        Los trazados vectoriales, textos y rellenos se convierten a entidades DXF. Se exportan las imágenes enlazadas como PNG.

        **Extracción geotécnica:** expresiones regulares en bloques dentro de la columna de litología, con números en metros y origen de página. Se agrupan intervalos idénticos repetidos entre hojas. No se aplican OCR ni modelos de IA.

        **Calidad:** se verifican profundidades crecientes, huecos, solapes, ausencia de texto y curvas CAD no soportadas. El diagnóstico incluye los SHA256 de los archivos fuente.

        **Alcance:** no extrae automáticamente SPT, RQD, ensayos, piezometría, cotas ni UTM. No interpreta características mecánicas del terreno. **Estado: prototipo con pruebas automáticas, pendiente de revisión por especialista.**""")
