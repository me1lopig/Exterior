"""Pantallas y control de estado de GeoPerfil 2D."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from perfil_geologico import __version__
from perfil_geologico.calculos.contactos import (
    actualizar_vertices,
    actualizar_vinculos_observados,
    interfaces_observadas,
    vinculos_observados_desactualizados,
    vertices_a_dataframe,
)
from perfil_geologico.calculos.proyeccion import proyectar_puntos, longitud_eje
from perfil_geologico.calculos.elementos_perfil import COLUMNAS, ESTILOS, validar_elementos, elementos_visibles
from perfil_geologico.calculos.terreno import terreno_de_campana, incidencias_cota_inicio
from perfil_geologico.calculos.dpsh import distribucion_curvas
from perfil_geologico.calculos.laboratorio import CAMPOS_LABORATORIO
from perfil_geologico.servicios.importar_campana import importar_campana
from perfil_geologico.servicios.carga_campana import recibir_archivos, resolver_conflictos
from perfil_geologico.servicios.incidencias import tabla_incidencias, resumen_incidencias, csv_incidencias
from perfil_geologico.servicios.correccion_campana import leer_tabla, corregir_libro
from perfil_geologico.calculos.presentacion import limites_perfil
from perfil_geologico.calculos.zonas import (
    TRAMAS,
    asignar_estilos_zonas,
    actualizar_rellenos,
    construir_zonas,
    validar_contactos_dominio,
)
from perfil_geologico.componentes.minicad import minicad_geologico, modelo_minicad
from perfil_geologico.modelos.dominio import Contacto, Proyecto, VerticeContacto, opciones_exportacion
from perfil_geologico.calculos.presentacion_exportacion import archivos_documentales, recuperar_archivo
from perfil_geologico.servicios.datos_demo import crear_datos_vacios
from perfil_geologico.servicios.exportacion import (
    contactos_a_dxf,
    figura_html_autocontenida,
    figura_perfil_imagen,
    figura_perfil_pdf,
)
from perfil_geologico.servicios.persistencia import (
    huella_proyecto, proyecto_a_json, proyecto_desde_json,
)
from perfil_geologico.servicios.control_dxf import verificar_dxf
from perfil_geologico.servicios.paquete_salida import (
    crear_manifest, manifest_a_json,
)
from perfil_geologico.utiles.validacion import validar_datos
from perfil_geologico.visualizacion.perfil_plotly import crear_figura_perfil


TABLAS = ("Sondeos", "Intervalos", "Unidades", "Ensayos_DPSH", "Lecturas_DPSH", "Eje")


def inicializar_estado() -> None:
    if "proyecto" not in st.session_state:
        st.session_state.proyecto = Proyecto(nombre="Perfil geologico")
    if "datos" not in st.session_state:
        st.session_state.datos = crear_datos_vacios()
    if "contactos" not in st.session_state:
        st.session_state.contactos = []
    if "zonas" not in st.session_state:
        st.session_state.zonas = list(st.session_state.proyecto.zonas)
    if "ultimo_evento_cad" not in st.session_state:
        st.session_state.ultimo_evento_cad = None
    if "revision_datos" not in st.session_state:
        st.session_state.revision_datos = 0
    if "hipotesis_referencia" not in st.session_state:
        st.session_state.hipotesis_referencia = ""
    if "avisos_importacion" not in st.session_state:
        st.session_state.avisos_importacion = []


def _datos_geometricos() -> tuple[pd.DataFrame, pd.DataFrame, list[str], list[str]]:
    datos = st.session_state.datos
    if datos["Eje"].empty:
        return pd.DataFrame(), pd.DataFrame(), [], []
    errores, avisos = validar_datos(
        datos["Sondeos"], datos["Intervalos"], datos["Unidades"],
        datos["Ensayos_DPSH"], datos["Lecturas_DPSH"],
    )
    if errores:
        return pd.DataFrame(), pd.DataFrame(), errores, avisos
    try:
        sondeos = proyectar_puntos(datos["Sondeos"], datos["Eje"])
        dpsh = proyectar_puntos(datos["Ensayos_DPSH"], datos["Eje"])
    except ValueError as exc:
        errores.append(str(exc))
        return pd.DataFrame(), pd.DataFrame(), errores, avisos
    corredor = float(st.session_state.proyecto.corredor_m)
    fuera = pd.concat(
        [
            sondeos.loc[sondeos["distancia_eje_m"].abs() > corredor, "sondeo_id"].astype(str),
            dpsh.loc[dpsh["distancia_eje_m"].abs() > corredor, "ensayo_id"].astype(str),
        ]
    ).tolist()
    if fuera:
        avisos.append(f"Fuera del corredor de {corredor:g} m: {', '.join(fuera)}.")
    # Solo en la importacion multifichero, donde PERFIL1 aporta tambien cada cota de boca.
    estaciones = datos.get('Estaciones')
    if estaciones is not None and not estaciones.empty:
        try:
            terreno = terreno_de_campana(datos, sondeos)
            errores.extend(incidencias_cota_inicio(terreno, sondeos, dpsh))
        except ValueError as exc:
            errores.append(str(exc))
    return sondeos, dpsh, errores, avisos


CAPAS_PERFIL = (
    ("terreno", "Terreno"),
    ("sondeos", "Sondeos / calicatas"),
    ("contactos", "Contactos y lentejones"),
    ("rellenos", "Rellenos geológicos"),
    ("lito_vertical", "Contornos verticales de columnas"),
    ("lito_horizontal", "Límites horizontales de columnas"),
    ("lito_relleno", "Relleno de columnas litológicas"),
    ("penetracion", "Penetración dinámica"),
    ("escalas_penetracion", "Escalas individuales N20"),
    ("spt", "SPT · secuencia de golpes"),
    ("muestras", "Muestras"),
    ("laboratorio", "Laboratorio (resumen)"),
    ("guitarra", "Guitarra"),
)


def _estado_sidebar(pagina: str) -> None:
    """Panel lateral contextual: configuracion grafica, sin duplicar el menu de proyecto."""
    proyecto: Proyecto = st.session_state.proyecto
    with st.sidebar:
        st.markdown('<div class="sidebar-heading">CAPAS Y VISUALIZACIÓN</div>', unsafe_allow_html=True)
        if pagina in ("Perfil", "Interpretación"):
            st.caption("Active solo las capas que necesite para interpretar o presentar el perfil.")
            pre1,pre2 = st.columns(2)
            if pre1.button("Vista litológica",key="preset-litologia"):
                proyecto.modo_sondeos="original"
                st.session_state["modo-sondeos"]="original"
                for clave in ("sondeos","lito_vertical","lito_horizontal","lito_relleno"):
                    proyecto.capas[clave]=True
                    st.session_state[f"capa-{clave}"]=True
            if pre2.button("Ensayos limpios",key="preset-ensayos"):
                for clave in ("lito_vertical","lito_horizontal","lito_relleno"):
                    proyecto.capas[clave]=False
                    st.session_state[f"capa-{clave}"]=False
                proyecto.capas["spt"]=True
                st.session_state["capa-spt"]=True
            grupos = (
                (("terreno", "Terreno"), ("sondeos", "Sondeos / calicatas"),
                 ("contactos", "Contactos y lentejones"), ("rellenos", "Rellenos geológicos"),
                 ("lito_vertical", "Contornos verticales de columnas"),
                 ("lito_horizontal", "Límites horizontales de columnas"),
                 ("lito_relleno", "Relleno de columnas litológicas")),
                (("penetracion", "Penetración dinámica"), ("escalas_penetracion", "Escalas individuales N20"), ("spt", "SPT · golpeos"),
                 ("muestras", "Muestras"), ("laboratorio", "Laboratorio")),
                (("guitarra", "Guitarra"),),
            )
            for i, grupo in enumerate(grupos):
                st.markdown(("**Geología**", "**Ensayos y muestras**", "**Presentación**")[i])
                for clave, etiqueta in grupo:
                    proyecto.capas[clave] = st.checkbox(
                        etiqueta, value=bool(proyecto.capas.get(clave, False)),
                        key=f"capa-{clave}",
                    )
            modos = {"interpretado": "Unidades interpretadas", "sin_relleno": "Sin relleno", "original": "Litología original"}
            proyecto.modo_sondeos = st.selectbox("Representación de sondeos", list(modos),
                index=list(modos).index(proyecto.modo_sondeos), format_func=modos.get, key="modo-sondeos")
            if proyecto.capas.get('laboratorio', False):
                proyecto.campos_laboratorio = st.multiselect(
                    'Datos de laboratorio', list(CAMPOS_LABORATORIO),
                    default=proyecto.campos_laboratorio,
                    format_func=lambda clave: CAMPOS_LABORATORIO[clave][0],
                )
            st.divider()
            st.markdown("**Tamaño de letra**")
            proyecto.texto_general_pt = st.slider(
                "Texto general (pt)", 6, 18, int(proyecto.texto_general_pt), key="texto-general")
            proyecto.texto_ensayos_pt = st.slider(
                "Ensayos (pt)", 6, 18, int(proyecto.texto_ensayos_pt), key="texto-ensayos")
            proyecto.texto_guitarra_pt = st.slider(
                "Guitarra (pt)", 6, 18, int(proyecto.texto_guitarra_pt), key="texto-guitarra")
            if pagina == "Interpretación":
                st.caption("En MiniCAD los ensayos y muestras visibles son anotaciones de solo lectura. "
                           "La guitarra aparece en Perfil y en las exportaciones.")
        else:
            st.caption("Las capas y tamaños de letra se configuran en Perfil o Interpretación.")
        if pagina in ("Perfil", "Interpretación", "Exportar"):
            st.divider()
            st.markdown("**Penetración dinámica**")
            proyecto.escala_penetracion_m_golpe = st.slider(
                "Escala horizontal (m/golpe)", 0.005, 1.0,
                float(proyecto.escala_penetracion_m_golpe), 0.005,
                format="%.3f", help="Escala gráfica común para todas las curvas. No modifica los datos ni el PK del ensayo.",
            )
            st.caption("Escala común para perfil y exportaciones.")
        st.divider()
        st.markdown("**Campaña actual**")
        if st.session_state.datos["Eje"].empty:
            st.info("Importe varios Excel en la pestaña Datos.")
        else:
            sondeos, dpsh, errores, avisos = _datos_geometricos()
            st.caption(f"{len(sondeos)} sondeos/calicatas · {len(dpsh)} penetraciones · "
                       f"{len(st.session_state.contactos)} contactos · {len(st.session_state.zonas)} zonas")
            if errores:
                st.error(f"{len(errores)} errores de validación")
            elif avisos:
                st.warning(f"{len(avisos)} avisos")
            else:
                st.success("Datos comprobados")


def _limpiar_preferencias_widgets() -> None:
    """Evita que controles de la campana anterior sobrescriban el JSON cargado."""
    claves = [f"capa-{nombre}" for nombre, _ in CAPAS_PERFIL]
    claves += ["texto-general", "texto-ensayos", "texto-guitarra", "escala_h", "escala_v", "modo-sondeos"]
    for clave in claves:
        st.session_state.pop(clave, None)


def _catalogo_interpretacion():
    datos = st.session_state.datos
    return datos.get("Unidades_interpretadas", datos["Unidades"])


def _limpiar_carga_campana():
    for clave in ("archivos_campana", "campana_pendiente", "campana_huella_pendiente",
                  "campana_avisos_pendientes", "campana_error", "edicion_huella",
                  "libros_corregidos", "correcciones_campana", "archivo-editor", "confirmar-campana", "conflictos_campana"):
        st.session_state.pop(clave, None)
    st.session_state.carga_revision = st.session_state.get("carga_revision", 0) + 1
    st.session_state.revision_editor = st.session_state.get("revision_editor", 0) + 1
    st.session_state.ultimo_evento_cad = None
    st.session_state.pop("error_guardado_cad", None)
    st.session_state.pop("archivos_aplicados", None)


def _acciones_proyecto() -> None:
    """Acciones reales de proyecto en cabecera con confirmacion para operaciones destructivas."""
    proyecto: Proyecto = st.session_state.proyecto
    proyecto.contactos = st.session_state.contactos
    proyecto.zonas = st.session_state.zonas
    con_datos = not st.session_state.datos["Eje"].empty
    con_trabajo = con_datos or bool(st.session_state.get("archivos_campana"))
    nombre_archivo = "geoperfil_proyecto.json"
    a, b, c, d = st.columns([1, 1, 1, 6], gap="small")
    with a:
        with st.popover("＋ Nuevo", use_container_width=True):
            st.caption("Vacía la campaña y la interpretación actuales.")
            confirmado = st.checkbox("Confirmo el descarte de los cambios actuales", key="nuevo-confirmado")
            if st.button("Crear proyecto vacío", disabled=con_trabajo and not confirmado,
                         use_container_width=True, key="nuevo-aplicar"):
                st.session_state.proyecto = Proyecto(nombre="Perfil geológico")
                st.session_state.datos = crear_datos_vacios()
                st.session_state.contactos = []
                st.session_state.zonas = []
                st.session_state.avisos_importacion = []
                st.session_state.hipotesis_referencia = ""
                st.session_state.revision_datos += 1
                _limpiar_preferencias_widgets()
                _limpiar_carga_campana()
                for clave in ("campana_pendiente", "campana_huella_pendiente",
                              "campana_avisos_pendientes", "pagina_principal"):
                    st.session_state.pop(clave, None)
                st.rerun()
    with b:
        with st.popover("▣ Abrir", use_container_width=True):
            carga = st.file_uploader("Proyecto GeoPerfil (JSON)", type=["json"], key="abrir-json")
            confirmado = st.checkbox("Confirmo sustituir el proyecto actual", key="abrir-confirmado")
            if st.button("Abrir proyecto", use_container_width=True,
                         disabled=carga is None or (con_trabajo and not confirmado), key="abrir-aplicar"):
                try:
                    nuevo, datos = proyecto_desde_json(carga.getvalue())
                    st.session_state.proyecto = nuevo
                    st.session_state.contactos = nuevo.contactos
                    st.session_state.zonas = nuevo.zonas
                    st.session_state.datos = datos
                    st.session_state.hipotesis_referencia = ""
                    st.session_state.revision_datos += 1
                    st.session_state.avisos_importacion = datos.get("Avisos_documentales", pd.DataFrame(columns=["aviso"]))["aviso"].astype(str).tolist()
                    _limpiar_preferencias_widgets()
                    _limpiar_carga_campana()
                    st.rerun()
                except (ValueError, KeyError, TypeError) as exc:
                    st.error(f"Proyecto no válido: {exc}")
    with c:
        datos_guardado = dict(st.session_state.datos)
        if proyecto.exportacion.get("incluir_originales"):
            if "archivos_aplicados" in st.session_state:
                datos_guardado["Archivos_documentales"] = st.session_state.archivos_aplicados
        else:
            datos_guardado.pop("Archivos_documentales", None)
        archivo = proyecto_a_json(proyecto, datos_guardado)
        st.download_button("▣ Guardar", data=archivo, file_name=nombre_archivo,
                           mime="application/json", use_container_width=True, disabled=not con_datos)
    with d:
        st.markdown('<div class="project-actions-hint">Proyecto JSON · se descarga una copia local; '
                    'la interpretación MiniCAD se guarda al finalizar cada geometría.</div>',
                    unsafe_allow_html=True)


def _cabecera() -> None:
    st.markdown(f"""<div class="gp-brand">
      <div class="gp-logo">◈</div>
      <div class="gp-brand-name">GeoPerfil <span>2D</span></div>
      <div class="gp-brand-subtitle">Interpretación geológica y geotécnica</div>
      <div class="gp-brand-version">v{__version__} · Persistencia, escalas y control de interpretación</div>
    </div>""", unsafe_allow_html=True)
    _acciones_proyecto()


def vista_proyecto() -> None:
    proyecto: Proyecto = st.session_state.proyecto
    st.header("Datos del proyecto")
    st.markdown('<p class="section-note">Defina la referencia documental y las escalas de trabajo.</p>', unsafe_allow_html=True)
    izquierda, derecha = st.columns([1.4, 1.0])
    with izquierda:
        proyecto.nombre = st.text_input("Proyecto", proyecto.nombre)
        proyecto.localizacion = st.text_input("Localizacion", proyecto.localizacion)
        proyecto.autor = st.text_input("Autor / revision", proyecto.autor)
        proyecto.sistema_referencia = st.text_input("Sistema de referencia", proyecto.sistema_referencia)
    with derecha:
        col_h, col_v = st.columns(2)
        escala_h = col_h.number_input(
            "Escala H 1:", min_value=1.0, max_value=100000.0,
            value=float(proyecto.escala_horizontal), step=50.0, key="escala_h")
        escala_v = col_v.number_input(
            "Escala V 1:", min_value=1.0, max_value=100000.0,
            value=float(proyecto.escala_vertical), step=50.0, key="escala_v")
        proyecto.escala_horizontal = float(escala_h)
        proyecto.escala_vertical = float(escala_v)
        proyecto.exageracion_vertical = escala_h / escala_v
        st.caption(f"Exageracion vertical: {proyecto.exageracion_vertical:g}x (H 1:{escala_h} / V 1:{escala_v}). "
                   "Las coordenadas no cambian. Los formatos de impresion precisan escala fisica propia.")
    st.session_state.proyecto = proyecto


def _detalle_incidencias(tabla, clave):
    if tabla.empty:
        return
    with st.expander(f"Detalle de incidencias ({len(tabla)})", expanded=False):
        agrupada = tabla.groupby(["Gravedad", "Archivo", "Tipo"], dropna=False).size().reset_index(name="Número")
        st.dataframe(agrupada, height=min(300, 38 + 35 * len(agrupada)), hide_index=True, use_container_width=True)
        a,b = st.columns(2)
        niveles = a.multiselect("Gravedad", list(tabla["Gravedad"].unique()), key=f"{clave}-nivel")
        archivos = b.multiselect("Archivo", sorted(tabla["Archivo"].unique()), key=f"{clave}-archivo",
                                 format_func=lambda x: x or "Sin archivo identificado")
        texto = st.text_input("Buscar reconocimiento o mensaje", key=f"{clave}-buscar").strip()
        filtrada = tabla
        if niveles:
            filtrada = filtrada[filtrada["Gravedad"].isin(niveles)]
        if archivos:
            filtrada = filtrada[filtrada["Archivo"].isin(archivos)]
        if texto:
            filtrada = filtrada[filtrada["Reconocimiento"].str.contains(texto,case=False,regex=False)
                                | filtrada["Mensaje"].str.contains(texto,case=False,regex=False)]
        st.caption(f"{len(filtrada)} de {len(tabla)} incidencias. Las celdas vacías indican información no disponible.")
        st.dataframe(filtrada, height=300, hide_index=True, use_container_width=True)
        st.download_button("Descargar todas las incidencias (CSV)", csv_incidencias(tabla),
                           file_name="incidencias_validacion.csv", mime="text/csv", key=f"{clave}-csv")


def _resumen_validacion(tabla):
    c = resumen_incidencias(tabla)
    a,b,d = st.columns(3)
    a.metric("Errores bloqueantes", c["Error"])
    b.metric("Advertencias", c["Advertencia"])
    d.metric("Indicaciones", c["Información"])


def vista_datos() -> None:
    st.header("Datos de campaña")
    st.markdown('<p class="section-note">Importe los libros originales y conserve la referencia de sus observaciones.</p>', unsafe_allow_html=True)
    with st.expander("Datos generales del proyecto y escalas", expanded=False):
        vista_proyecto()
    with st.expander("Importar campana desde varios archivos Excel", expanded=True):
        st.caption("Archivo de perfil (obligatorio): PK acumulado y cota del terreno. BKFL, DPRG, ISPT y ListadoLab son opcionales. STA es un punto topografico del terreno, no una prospeccion.")
        from hashlib import sha256
        from io import BytesIO
        clave_carga = f"libros-campana-{st.session_state.get('carga_revision', 0)}"
        st.file_uploader("Seleccionar archivos de campana", type=["xlsx"],
            accept_multiple_files=True, key=clave_carga,
            on_change=recibir_archivos, args=(st.session_state, clave_carga))
        almacen = dict(st.session_state.get("archivos_campana", {}))
        conflictos = st.session_state.get("conflictos_campana", {})
        if conflictos:
            st.warning("Existen libros nuevos con el mismo nombre: " + ", ".join(conflictos)
                       + ". Los originales se conservan hasta que decida sustituirlos.")
            c1, c2 = st.columns(2)
            if c1.button("Sustituir los archivos en conflicto"):
                resolver_conflictos(st.session_state, sustituir=True)
                st.rerun()
            if c2.button("Conservar originales"):
                resolver_conflictos(st.session_state)
                st.rerun()
        st.caption("Los archivos incorporados se conservan al cambiar de pestaña o validar. "
                   "La lista inferior es la campaña de entrada; solo se retiran con Retirar seleccionados "
                   "o al crear/abrir otro proyecto. Se mantienen durante esta sesión.")
        if almacen:
            st.markdown(f"**Archivos conservados ({len(almacen)})**")
            st.dataframe(pd.DataFrame([{"Archivo": n, "Tamaño (KiB)": round(len(b)/1024, 1)}
                                       for n,b in almacen.items()]), hide_index=True, use_container_width=True)
            quitar = st.multiselect("Archivos que desea retirar", list(almacen), key=f"retirar-{st.session_state.get('carga_revision', 0)}")
            if st.button("Retirar seleccionados", disabled=not quitar):
                for nombre in quitar:
                    almacen.pop(nombre, None)
                    st.session_state.get("libros_corregidos", {}).pop(nombre, None)
                    st.session_state.get("correcciones_campana", {}).pop(nombre, None)
                st.session_state.archivos_campana = almacen
                st.session_state.pop("conflictos_campana", None)
                st.session_state.carga_revision = st.session_state.get("carga_revision", 0) + 1
                st.rerun()
        libros = []
        for nombre, contenido in almacen.items():
            libro = BytesIO(contenido)
            libro.name = nombre
            libros.append(libro)
        huella = tuple(sorted((f.name,sha256(f.getvalue()).hexdigest()) for f in libros))
        if st.session_state.get("edicion_huella") != huella:
            anteriores = dict(st.session_state.get("edicion_huella", ()))
            vigentes = dict(huella)
            conservados = {n for n, h in vigentes.items() if anteriores.get(n) == h}
            for clave in ("libros_corregidos", "correcciones_campana"):
                st.session_state[clave] = {n:v for n,v in st.session_state.get(clave, {}).items() if n in conservados}
            st.session_state.edicion_huella = huella
            st.session_state.revision_editor = st.session_state.get("revision_editor", 0) + 1
            for clave in ("campana_pendiente", "campana_huella_pendiente", "campana_avisos_pendientes", "campana_error", "confirmar-campana"):
                st.session_state.pop(clave, None)
        if libros and len({f.name for f in libros}) == len(libros):
            with st.expander("Visualizar y corregir archivos", expanded=False):
                st.caption("Primera hoja; la fila 1 contiene las cabeceras. Los cambios se aplican a una copia y requieren nueva validacion.")
                nombre_editor = st.selectbox("Archivo", [f.name for f in libros], key="archivo-editor")
                originales = {f.name: f.getvalue() for f in libros}
                actual = st.session_state.libros_corregidos.get(nombre_editor, originales[nombre_editor])
                try:
                    tabla_editor = leer_tabla(actual)
                    with st.form("formulario-editor"):
                        editada = st.data_editor(tabla_editor, num_rows="fixed", use_container_width=True,
                            key=f"editor-{nombre_editor}-{st.session_state.revision_editor}")
                        guardar_edicion = st.form_submit_button("Guardar correcciones")
                    if guardar_edicion:
                        corregido, _ = corregir_libro(actual, editada, nombre_editor)
                        _, cambios = corregir_libro(originales[nombre_editor], leer_tabla(corregido), nombre_editor)
                        st.session_state.libros_corregidos[nombre_editor] = corregido
                        st.session_state.correcciones_campana[nombre_editor] = cambios
                        st.session_state.pop("campana_pendiente", None)
                        st.session_state.pop("campana_huella_pendiente", None)
                        st.session_state.pop("confirmar-campana", None)
                        st.session_state.pop("campana_error", None)
                        st.session_state.pop("campana_avisos_pendientes", None)
                        st.session_state.revision_editor += 1
                        st.rerun()
                    if nombre_editor in st.session_state.libros_corregidos:
                        st.download_button("Descargar copia corregida", actual,
                            file_name=f"corregido_{nombre_editor}",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                    cambios = st.session_state.correcciones_campana.get(nombre_editor, [])
                    if cambios:
                        st.dataframe(pd.DataFrame(cambios), use_container_width=True, hide_index=True)
                except Exception as exc:
                    st.error(f"No se puede abrir el libro para editarlo: {exc}")
        if st.button("Validar archivos", disabled=not libros or bool(conflictos)):
            try:
                nombres = [f.name for f in libros]
                if len(nombres) != len(set(nombres)):
                    raise ValueError("Existen archivos con el mismo nombre; cambie los nombres antes de cargar.")
                nuevos, avisos = importar_campana({f.name:st.session_state.libros_corregidos.get(f.name, f.getvalue()) for f in libros})
                cambios = [c for registros in st.session_state.correcciones_campana.values() for c in registros]
                if cambios:
                    nuevos['Correcciones'] = pd.DataFrame(cambios)
                st.session_state.pop("campana_error", None)
                st.session_state.campana_pendiente = nuevos
                st.session_state.campana_huella_pendiente = huella
                st.session_state.campana_avisos_pendientes = avisos
                rechazos = int(nuevos['SPT']['rechazo'].sum()) if 'rechazo' in nuevos['SPT'] else 0
                st.success(f"Validacion correcta: {len(nuevos['Sondeos'])} sondeos/calicatas, {len(nuevos['Ensayos_DPSH'])} penetraciones, {len(nuevos['SPT'])} SPT ({rechazos} con rechazo) y {len(nuevos['Muestras'])} muestras.")
            except (ValueError,KeyError,TypeError) as exc:
                st.session_state.pop("campana_pendiente", None)
                st.session_state.pop("campana_huella_pendiente", None)
                st.session_state.campana_error = str(exc)
        if st.session_state.get("campana_error"):
            st.error("Validación bloqueada. Corrija los archivos y vuelva a validar.")
            tabla_error = tabla_incidencias(errores=[st.session_state.campana_error])
            _resumen_validacion(tabla_error)
            st.caption(str(st.session_state.campana_error)[:240])
            _detalle_incidencias(tabla_error, "validacion-error")
        if "campana_pendiente" in st.session_state:
            pendiente = st.session_state.campana_pendiente
            tabla_avisos = tabla_incidencias(st.session_state.get("campana_avisos_pendientes", []),
                                            fuentes=pendiente.get("Fuentes"))
            _resumen_validacion(tabla_avisos)
            st.success("Campaña validada. Revise las incidencias antes de aplicar.")
            st.caption(f"{len(pendiente['Sondeos'])} sondeos/calicatas · {len(pendiente['Ensayos_DPSH'])} penetraciones · {len(pendiente['SPT'])} SPT · {len(pendiente['Muestras'])} muestras")
            confirmar_campana=st.checkbox("Confirmo la sustitucion de datos y el descarte de la interpretacion actual", key="confirmar-campana")
            if st.button("Aplicar campana validada", type="primary", disabled=not confirmar_campana or bool(conflictos) or st.session_state.get("campana_huella_pendiente") != huella or bool(st.session_state.get("campana_error"))):
                archivo_campana = archivos_documentales(st.session_state.get("archivos_campana", {}), st.session_state.get("libros_corregidos", {}))
                st.session_state.datos = pendiente
                st.session_state.archivos_aplicados = archivo_campana
                st.session_state.ultimo_evento_cad = None
                st.session_state.pop("error_guardado_cad", None)
                st.session_state.revision_datos += 1
                st.session_state.contactos = []
                st.session_state.zonas = []
                st.session_state.proyecto.contactos = []
                st.session_state.proyecto.zonas = []
                st.session_state.proyecto.extension_modo = "eje_completo"
                st.session_state.proyecto.pk_inicio_m = 0.0
                st.session_state.proyecto.pk_fin_m = float(pendiente["Eje"]["x_m"].max())
                # La escala de golpeos es una preferencia de presentacion:
                # no se modifica al aplicar una nueva campana.
                if st.session_state.proyecto.pk_fin_m<=25:
                    st.session_state.proyecto.guitarra_paso_m=5.0
                st.session_state.avisos_importacion = list(st.session_state.get("campana_avisos_pendientes", []))
                pendiente["Avisos_documentales"] = pd.DataFrame({"aviso": st.session_state.avisos_importacion})
                st.session_state.pop("campana_pendiente", None)
                st.session_state.pop("campana_huella_pendiente", None)
                st.rerun()
            _detalle_incidencias(tabla_avisos, "validacion-pendiente")
            with st.expander("Comprobar estaciones (PK y cotas)", expanded=False):
                st.dataframe(pendiente["Estaciones"].rename(columns={"reconocimiento": "punto_id"}), height=300, use_container_width=True, hide_index=True)
            if not pendiente['SPT'].empty:
                with st.expander('Comprobar SPT, rechazos y penetraciones parciales', expanded=False):
                    columnas_spt = [c for c in (
                        'sondeo_id', 'profundidad_m', 'secuencia_original', 'secuencia',
                        'estado', 'n_central', 'n_central_original',
                        'pen1_mm', 'pen2_mm', 'pen3_mm', 'pen4_mm',
                        'archivo_origen', 'fila'
                    ) if c in pendiente['SPT'].columns]
                    st.dataframe(pendiente['SPT'][columnas_spt], height=300, use_container_width=True, hide_index=True)
                    st.caption('R y RECHAZO se conservan como estados de rechazo, nunca como cero golpes. '
                               'Las penetraciones parciales se mantienen en milimetros y el N central '
                               'no se calcula artificialmente cuando existe rechazo.')
    if "Estaciones" in st.session_state.datos:
        with st.expander("Datos complementarios importados y fuentes"):
            for nombre in ("Estaciones","SPT","Muestras","Laboratorio","Reconocimientos_sin_ubicacion","Fuentes","Correcciones"):
                tabla_extra=st.session_state.datos.get(nombre)
                if tabla_extra is not None:
                    st.markdown(f"**{nombre} — {len(tabla_extra)} registros**")
                    if nombre == "Estaciones":
                        tabla_extra = tabla_extra.rename(columns={"reconocimiento": "punto_id"})
                    st.dataframe(tabla_extra, use_container_width=True, hide_index=True)
            st.caption("Los datos aplicados son de solo lectura. Para corregirlos, use una copia y vuelva a validar la campana.")
        avisos_documentales = tabla_incidencias(st.session_state.get("avisos_importacion", []), fuentes=st.session_state.datos.get("Fuentes"))
        if not avisos_documentales.empty:
            _detalle_incidencias(avisos_documentales, "validacion-aplicada")
    if st.session_state.datos["Eje"].empty:
        st.info("No hay campana cargada. Seleccione el archivo de perfil y los libros complementarios para comenzar.")
        return
    with st.expander("Tablas internas de consulta (solo lectura)"):
        for nombre in TABLAS:
            tabla = st.session_state.datos[nombre]
            st.markdown(f"**{nombre} — {len(tabla)} registros**")
            st.dataframe(tabla, use_container_width=True, hide_index=True)
    _, _, errores, avisos = _datos_geometricos()
    if errores:
        st.error(f"Campaña actual: {len(errores)} errores bloqueantes.")
    if errores or avisos:
        _detalle_incidencias(tabla_incidencias(avisos, errores), "validacion-geometrica")
    else:
        st.success("Datos de campana validados.")


def _editar_elementos():
    datos = st.session_state.datos
    with st.expander("Nivel freático y geometría de proyecto", expanded=False):
        st.caption("PK y cotas absolutas en metros. Cada fila es independiente. Agua observada: punto con fecha y fuente; agua interpretada: segmento explícito. No se generan contactos ni se extrapola.")
        tabla = datos.get("Elementos_perfil", pd.DataFrame(columns=COLUMNAS))
        with st.form("elementos-perfil"):
            editada = st.data_editor(tabla, num_rows="dynamic", hide_index=True,
                key=f"elementos-{st.session_state.revision_datos}-{st.session_state.get('revision_elementos',0)}",
                column_config={"tipo":st.column_config.SelectboxColumn("Tipo",options=list(ESTILOS)),
                    "evidencia":st.column_config.SelectboxColumn("Evidencia", options=["observado","interpretado","proyecto"]),
                    "visible":st.column_config.CheckboxColumn("Visible",default=True)})
            if st.form_submit_button("Guardar elementos auxiliares"):
                try:
                    datos["Elementos_perfil"] = validar_elementos(editada, longitud_eje(datos["Eje"]))
                    st.session_state.revision_elementos = st.session_state.get("revision_elementos",0)+1
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def vista_trazado() -> None:
    st.header("Eje y proyeccion")
    proyecto = st.session_state.proyecto
    proyecto.corredor_m = st.number_input(
        "Distancia maxima al eje del perfil (m)", 0.0, 5000.0, float(proyecto.corredor_m), 5.0,
        help="Semiancho del corredor: permite identificar reconocimientos alejados del eje. No modifica las coordenadas ni excluye silenciosamente los datos."
    )
    st.markdown('<p class="section-note">Perfil definido por PK acumulado y cotas de PERFIL1; STA aporta un punto de terreno, no un trabajo de campo.</p>', unsafe_allow_html=True)
    st.caption("Eje calculado automaticamente desde los PK de PERFIL1. Para corregirlo, modifique ese archivo y vuelva a importar.")
    st.dataframe(st.session_state.datos['Eje'], use_container_width=True, hide_index=True)
    sondeos, dpsh, errores, avisos = _datos_geometricos()
    if errores:
        for error in errores:
            st.error(error)
        return
    if "Estaciones" in st.session_state.datos:
        st.info("Campana por PK: las coordenadas X del eje son PK acumulados; Y=0. Las cotas se toman de PERFIL1.")
    _editar_elementos()
    st.subheader("Extension del perfil")
    longitud = longitud_eje(st.session_state.datos["Eje"])
    opciones = {"Eje completo": "eje_completo", "Reconocimientos extremos": "reconocimientos", "Intervalo manual": "manual"}
    modo_actual = proyecto.extension_modo if proyecto.extension_modo in opciones.values() else "eje_completo"
    etiqueta = st.selectbox("Limites de visualizacion", list(opciones), index=list(opciones.values()).index(modo_actual))
    proyecto.extension_modo = opciones[etiqueta]
    if proyecto.extension_modo == "reconocimientos":
        proyecto.margen_pk_m = st.number_input("Margen adicional en cada extremo (m)", min_value=0.0,
                                               max_value=max(longitud, 1.0), value=min(float(proyecto.margen_pk_m), longitud))
    elif proyecto.extension_modo == "manual":
        a, b = st.columns(2)
        proyecto.pk_inicio_m = a.number_input("PK inicial (m)", min_value=0.0, max_value=max(longitud, 0.001),
                                             value=min(max(0.0, float(proyecto.pk_inicio_m)), longitud))
        proyecto.pk_fin_m = b.number_input("PK final (m)", min_value=0.0, max_value=max(longitud, 0.001),
                                          value=min(max(0.0, float(proyecto.pk_fin_m)), longitud))
    opciones_paso = [2.0,5.0,10.0,25.0,50.0,100.0,200.0]
    proyecto.guitarra_paso_m = st.selectbox("Intervalo de la guitarra / PK (m)", opciones_paso,
                                            index=opciones_paso.index(float(proyecto.guitarra_paso_m))
                                            if float(proyecto.guitarra_paso_m) in opciones_paso else 4)
    try:
        rango = limites_perfil(proyecto, st.session_state.datos["Eje"], sondeos, dpsh)
        st.caption(f"Longitud del eje: {longitud:.2f} m. Representacion: PK {rango[0]:.2f} - {rango[1]:.2f} m. "
                   "El terreno se interpola entre puntos de PERFIL1, incluido STA; no se extrapola fuera.")
    except ValueError as exc:
        st.error(str(exc))
    fig = go.Figure()
    eje_actual = st.session_state.datos["Eje"].sort_values("orden")
    fig.add_trace(go.Scatter(x=eje_actual["x_m"], y=eje_actual["y_m"], mode="lines", name="Eje",
                             line={"color": "#0A2239", "width": 3}))
    fig.add_trace(go.Scatter(x=sondeos["x_m"], y=sondeos["y_m"], mode="markers+text", text=sondeos["sondeo_id"],
                             textposition="top center", name="Sondeos / calicatas", marker={"color": "#5C748C", "size": 9}))
    fig.add_trace(go.Scatter(x=dpsh["x_m"], y=dpsh["y_m"], mode="markers+text", text=dpsh["ensayo_id"],
                             textposition="bottom center", name="Penetraciones", marker={"color": "#E45658", "size": 9, "symbol": "diamond"}))
    fig.update_layout(template="plotly_white", height=480, margin={"l": 30, "r": 20, "t": 20, "b": 40},
                      xaxis_title="X (m)", yaxis_title="Y (m)", yaxis={"scaleanchor": "x", "scaleratio": 1})
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False, "scrollZoom": True})
    tabla = pd.concat(
        [
            sondeos[["sondeo_id", "s_m", "distancia_eje_m"]].rename(columns={"sondeo_id": "reconocimiento"}),
            dpsh[["ensayo_id", "s_m", "distancia_eje_m"]].rename(columns={"ensayo_id": "reconocimiento"}),
        ], ignore_index=True,
    )
    st.dataframe(tabla.style.format({"s_m": "{:.2f}", "distancia_eje_m": "{:+.2f}"}), use_container_width=True, hide_index=True)
    for aviso in avisos:
        st.warning(aviso)


def vista_unidades() -> None:
    """Edicion de nombres y colores de las unidades interpretadas; el codigo BKFL no cambia."""
    st.header("Unidades geológicas")
    st.caption("Defina las unidades interpretadas sin modificar los estratos originales.")
    tabla = _catalogo_interpretacion()
    st.caption("El catálogo interpretado es independiente de los estratos originales de BKFL.")
    with st.expander("Añadir o retirar unidades", expanded=False):
        codigo = st.text_input("Código de nueva unidad", key="nueva-unidad-codigo").strip()
        nombre = st.text_input("Nombre de nueva unidad", key="nueva-unidad-nombre").strip()
        color = st.color_picker("Color de nueva unidad", "#A8B9CE", key="nueva-unidad-color")
        if st.button("Añadir unidad", disabled=not codigo or not nombre):
            if codigo in set(tabla["unidad_id"].astype(str)):
                st.error("Código de unidad ya existente.")
            else:
                orden = int(tabla["orden"].max()) + 1 if not tabla.empty else 1
                nueva = pd.DataFrame([{"unidad_id":codigo,"nombre":nombre,"orden":orden,"color":color}])
                st.session_state.datos["Unidades_interpretadas"] = pd.concat([tabla,nueva],ignore_index=True)
                st.session_state.revision_datos += 1
                st.rerun()
        retirar = st.selectbox("Unidad a retirar", [""] + tabla["unidad_id"].astype(str).tolist())
        destino = st.selectbox("Reasignar referencias a", [""] + [x for x in tabla["unidad_id"].astype(str) if x != retirar],
            format_func=lambda x:x or "Sin asignar")
        confirmar_retirada = st.checkbox("Confirmo retirar la unidad y reasignar sus referencias")
        if st.button("Retirar unidad", disabled=not retirar or not confirmar_retirada):
            nueva = tabla.loc[tabla["unidad_id"].astype(str)!=retirar].copy()
            colores = dict(zip(nueva["unidad_id"], nueva["color"]))
            for zona in st.session_state.zonas:
                if zona.get("unidad_id")==retirar:
                    zona.update(unidad_id=destino,color=colores.get(destino,"#D9DDE2"))
                    if not destino:
                        zona["trama"]="sin_trama"
            for contacto in st.session_state.contactos:
                if contacto.unidad_superior==retirar:
                    contacto.unidad_superior=destino
                if contacto.unidad_inferior==retirar:
                    contacto.unidad_inferior=destino
                    contacto.color=colores.get(destino,"#334155")
            st.session_state.datos["Unidades_interpretadas"]=nueva
            st.session_state.proyecto.zonas=st.session_state.zonas
            st.session_state.proyecto.contactos=st.session_state.contactos
            st.session_state.revision_datos += 1
            st.rerun()
    if tabla.empty:
        st.info("Añada una unidad para comenzar.")
        return
    from perfil_geologico.calculos.estilos_unidades import (
        aplicar_edicion_unidades, aplicar_paleta_contactos,
    )

    revision = int(st.session_state.revision_datos)
    cambios = {}
    with st.form("personalizar-unidades", border=True):
        for fila in tabla.sort_values("orden").itertuples(index=False):
            unidad_id = str(fila.unidad_id)
            izquierda, orden_col, centro, derecha = st.columns(
                [1.2, 1.0, 4.2, 2.3], vertical_alignment="bottom")
            with izquierda:
                st.text_input("Código", value=unidad_id, disabled=True,
                              key=f"unidad-id-{revision}-{unidad_id}")
            with centro:
                nombre = st.text_input("Nombre", value=str(fila.nombre),
                                      key=f"unidad-nombre-{revision}-{unidad_id}")
            with orden_col:
                orden = st.number_input(
                    "Orden", min_value=1,
                    max_value=max(len(tabla), int(pd.to_numeric(tabla["orden"]).max())),
                    value=int(fila.orden), step=1,
                    key=f"unidad-orden-{revision}-{unidad_id}")
            with derecha:
                color = st.color_picker("Color seleccionado", value=str(fila.color),
                                        key=f"unidad-color-{revision}-{unidad_id}")
                st.caption(f"{color.upper()}")
            cambios[unidad_id] = {"nombre": nombre, "color": color, "orden": orden}
            st.divider()
        confirmar = st.form_submit_button(
            "Guardar nombres y colores y orden", type="primary", use_container_width=True)
    if confirmar:
        try:
            nuevas_unidades, nuevas_zonas = aplicar_edicion_unidades(
                tabla, st.session_state.zonas, cambios)
        except ValueError as exc:
            st.error(f"No se pudieron actualizar las unidades: {exc}")
        else:
            st.session_state.datos["Unidades_interpretadas"] = nuevas_unidades
            st.session_state.zonas = nuevas_zonas
            aplicar_paleta_contactos(st.session_state.contactos, nuevas_unidades)
            st.session_state.proyecto.zonas = nuevas_zonas
            st.session_state.revision_datos += 1
            st.success("Nombres y colores actualizados en el perfil, MiniCAD y exportaciones.")
            st.rerun()
    st.caption("La litología original permanece en BKFL/Intervalos y Fuentes. "
               "Las tramas de las zonas se asignan desde Interpretación.")


def _contactos_desde_cad(datos: list[dict]) -> list[Contacto]:
    """Valida y reconstruye los contactos enviados por el lienzo."""
    resultado: list[Contacto] = []
    identificadores: set[str] = set()
    for bruto in datos:
        identificador = str(bruto.get("contacto_id", "")).strip()
        if not identificador or identificador in identificadores:
            raise ValueError("Cada contacto debe tener un identificador unico.")
        identificadores.add(identificador)
        vertices = [
            VerticeContacto(
                s_m=float(punto["s_m"]), z_m=float(punto["z_m"]),
                origen=str(punto.get("origen", "interpretado")),
                referencia=str(punto.get("referencia", "")),
                interfaz_id=str(punto.get("interfaz_id", "")),
            )
            for punto in bruto.get("vertices", [])
        ]
        contacto = Contacto(
            contacto_id=identificador,
            nombre=str(bruto.get("nombre", identificador)),
            unidad_superior=str(bruto.get("unidad_superior", "")),
            unidad_inferior=str(bruto.get("unidad_inferior", "")),
            color=str(bruto.get("color", "#334155")),
            vertices=vertices,
            visible=bool(bruto.get("visible", True)),
            bloqueado=bool(bruto.get("bloqueado", False)),
            evidencia=str(bruto.get("evidencia", "interpretado")),
            incertidumbre_m=max(0.0, float(bruto.get("incertidumbre_m", 0.0))),
        )
        contacto.ordenar()
        resultado.append(contacto)
    return resultado


def vista_interpretacion() -> None:
    st.header("MiniCAD de interpretacion")
    st.markdown(
        '<p class="section-note">Dibuje contactos o lentes, ajuste vertices a interfaces observadas y asigne unidad y trama a cada zona cerrada.</p>',
        unsafe_allow_html=True,
    )
    sondeos, dpsh, errores, _ = _datos_geometricos()
    if errores:
        st.error("Corrija los datos y el eje antes de interpretar contactos.")
        return
    terreno = terreno_de_campana(st.session_state.datos, sondeos)
    if len(terreno) < 2:
        st.info('Se necesitan al menos dos PK distintos con cota de terreno para interpretar.')
        return
    if sondeos.empty:
        st.info('Sin columnas litológicas de sondeos o calicatas: los contactos serán interpretados, no observados. Las penetraciones no determinan por sí solas la litología.')

    interfaces = interfaces_observadas(sondeos, st.session_state.datos["Intervalos"])
    vinculos_desactualizados = vinculos_observados_desactualizados(
        st.session_state.contactos, interfaces
    )
    if vinculos_desactualizados:
        aviso, accion = st.columns([4, 1])
        aviso.warning(
            f"Hay {len(vinculos_desactualizados)} vertices vinculados a sondeos cuya posicion "
            "ha cambiado o cuya interfaz ya no existe. Los contactos bloqueados no se actualizaran."
        )
        if accion.button("Actualizar vinculos", use_container_width=True):
            actualizar_vinculos_observados(st.session_state.contactos, interfaces)
            try:
                st.session_state.zonas, avisos = construir_zonas(
                    sondeos, st.session_state.contactos, st.session_state.zonas,
                    terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos),
                    dpsh=dpsh,
                )
                st.session_state.avisos_topologia = avisos
                st.rerun()
            except RuntimeError as exc:
                st.error(str(exc))

    st.caption(
        "Dibuje contactos y lentejones manualmente. Al finalizar una geometria, "
        "se recalcularan las zonas para poder rellenarlas. Alt desactiva temporalmente el ajuste."
    )

    with st.expander("Hipotesis y comparacion"):
        st.caption("Guarde primero los cambios del miniCAD antes de crear una hipotesis.")
        columnas = st.columns([2, 1, 2, 1, 1])
        nombre_hipotesis = columnas[0].text_input(
            "Nombre", placeholder="Ej. Hipotesis A", label_visibility="collapsed",
            key="nombre-nueva-hipotesis",
        ).strip()
        if columnas[1].button("Guardar", use_container_width=True, disabled=not nombre_hipotesis):
            nueva = {
                "nombre": nombre_hipotesis,
                "creada": datetime.now().astimezone().isoformat(timespec="seconds"),
                "contactos": [asdict(contacto) for contacto in st.session_state.contactos],
                "zonas": list(st.session_state.zonas),
            }
            existentes = st.session_state.proyecto.hipotesis
            st.session_state.proyecto.hipotesis = [
                hipotesis for hipotesis in existentes if hipotesis.get("nombre") != nombre_hipotesis
            ] + [nueva]
            st.rerun()
        nombres_hipotesis = [
            str(hipotesis.get("nombre", "")) for hipotesis in st.session_state.proyecto.hipotesis
            if hipotesis.get("nombre")
        ]
        seleccion_hipotesis = columnas[2].selectbox(
            "Hipotesis", [""] + nombres_hipotesis,
            format_func=lambda valor: valor or "Seleccionar hipotesis",
            label_visibility="collapsed", key="selector-hipotesis",
        )
        if columnas[3].button("Cargar", use_container_width=True, disabled=not seleccion_hipotesis):
            hipotesis = next(
                item for item in st.session_state.proyecto.hipotesis
                if item.get("nombre") == seleccion_hipotesis
            )
            st.session_state.contactos = _contactos_desde_cad(hipotesis.get("contactos", []))
            st.session_state.zonas = list(hipotesis.get("zonas", []))
            st.session_state.hipotesis_referencia = ""
            st.rerun()
        if columnas[4].button("Borrar", use_container_width=True, disabled=not seleccion_hipotesis):
            st.session_state.proyecto.hipotesis = [
                item for item in st.session_state.proyecto.hipotesis
                if item.get("nombre") != seleccion_hipotesis
            ]
            if st.session_state.hipotesis_referencia == seleccion_hipotesis:
                st.session_state.hipotesis_referencia = ""
            st.rerun()
        st.selectbox(
            "Superponer como referencia", [""] + nombres_hipotesis,
            format_func=lambda valor: valor or "Ninguna",
            key="hipotesis_referencia",
        )

    contactos_referencia: list[Contacto] = []
    if st.session_state.hipotesis_referencia:
        referencia = next(
            (item for item in st.session_state.proyecto.hipotesis
             if item.get("nombre") == st.session_state.hipotesis_referencia),
            None,
        )
        if referencia:
            contactos_referencia = _contactos_desde_cad(referencia.get("contactos", []))

    modelo = modelo_minicad(
        sondeos, st.session_state.datos["Intervalos"], st.session_state.datos["Unidades"],
        st.session_state.contactos, st.session_state.zonas, dpsh,
        st.session_state.datos["Lecturas_DPSH"],
        escala_dpsh=float(st.session_state.proyecto.escala_penetracion_m_golpe),
        contactos_referencia=contactos_referencia,
        exageracion_vertical=st.session_state.proyecto.exageracion_vertical,
        terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos),
        capas=st.session_state.proyecto.capas,
        texto_general_pt=st.session_state.proyecto.texto_general_pt,
        texto_ensayos_pt=st.session_state.proyecto.texto_ensayos_pt,
        spt=st.session_state.datos.get("SPT"),
        muestras=st.session_state.datos.get("Muestras"),
        laboratorio=st.session_state.datos.get("Laboratorio"),
        campos_laboratorio=st.session_state.proyecto.campos_laboratorio,
    )
    modelo["elementos"] = elementos_visibles(st.session_state.datos.get("Elementos_perfil"), longitud_eje(st.session_state.datos["Eje"]))
    cotas_aux = [p[1] for e in modelo["elementos"] for p in e["puntos"]]
    if cotas_aux:
        modelo["bounds"]["ymin"] = min(modelo["bounds"]["ymin"], min(cotas_aux)-.5)
        modelo["bounds"]["ymax"] = max(modelo["bounds"]["ymax"], max(cotas_aux)+.5)
    modelo["unidades"] = _catalogo_interpretacion()[["unidad_id","nombre","color"]].to_dict("records")
    modelo["modo_sondeos"] = st.session_state.proyecto.modo_sondeos
    modelo["evento_confirmado"] = st.session_state.ultimo_evento_cad
    modelo["error_guardado"] = st.session_state.get("error_guardado_cad", "")
    respuesta = minicad_geologico(modelo, key=f"minicad-principal-{st.session_state.revision_datos}")
    if isinstance(respuesta, str):
        try:
            respuesta = json.loads(respuesta)
        except json.JSONDecodeError:
            respuesta = None
    if respuesta and respuesta.get("action") == "save":
        evento = respuesta.get("event_id")
        if evento != st.session_state.ultimo_evento_cad:
            try:
                contactos = _contactos_desde_cad(respuesta.get("contactos", []))
                for contacto in contactos:
                    for punto in contacto.vertices:
                        if punto.origen == "observado" and punto.interfaz_id:
                            referencia = interfaces.get(punto.interfaz_id)
                            if referencia is None or any(abs(a-b) > 1e-7 for a,b in zip(referencia,(punto.s_m,punto.z_m))):
                                raise ValueError(f"Interfaz observada desactualizada: {punto.interfaz_id}.")
                validar_contactos_dominio(sondeos, contactos,
                    terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos), dpsh=dpsh)
                if respuesta.get("limpiar_interpretacion") and not contactos:
                    zonas, avisos = [], []
                elif contactos == st.session_state.contactos and st.session_state.zonas:
                    zonas = actualizar_rellenos(st.session_state.zonas, respuesta.get("zonas", []), _catalogo_interpretacion())
                    avisos = [a for a in st.session_state.get("avisos_topologia", []) if "zonas sin unidad asignada" not in a]
                    sin_asignar = sum(not z.get("unidad_id") for z in zonas)
                    if sin_asignar:
                        avisos.append(f"Hay {sin_asignar} zonas sin unidad asignada.")
                else:
                    zonas, avisos = construir_zonas(
                        sondeos, contactos, list(respuesta.get("zonas", [])),
                        terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos),
                        dpsh=dpsh,
                    )
                st.session_state.contactos = contactos
                st.session_state.zonas = zonas
                st.session_state.avisos_topologia = avisos
                st.session_state.ultimo_evento_cad = evento
                st.session_state.pop("error_guardado_cad", None)
                st.session_state.proyecto.contactos = contactos
                st.session_state.proyecto.zonas = zonas
                st.rerun()
            except (ValueError, RuntimeError, KeyError, TypeError) as exc:
                st.session_state.ultimo_evento_cad = evento
                st.session_state.error_guardado_cad = f"No se pudo guardar la interpretacion: {exc}"
                st.rerun()
    if st.session_state.get("error_guardado_cad"):
        st.error(st.session_state.error_guardado_cad)

    for aviso in st.session_state.get("avisos_topologia", []):
        st.warning(aviso)
    if st.session_state.zonas:
        sin_asignar = sum(not zona.get("unidad_id") for zona in st.session_state.zonas)
        if sin_asignar:
            st.info(f"Asigne unidad y trama a {sin_asignar} zonas con Rellenar o desde la tabla avanzada.")
        else:
            st.success("Todas las zonas tienen unidad asignada.")

    with st.expander("Edicion numerica y tabla de zonas"):
        if st.session_state.contactos:
            propiedades = pd.DataFrame([
                {
                    "contacto_id": contacto.contacto_id,
                    "nombre": contacto.nombre,
                    "visible": contacto.visible,
                    "bloqueado": contacto.bloqueado,
                }
                for contacto in st.session_state.contactos
            ])
            propiedades_editadas = st.data_editor(
                propiedades, use_container_width=True, hide_index=True,
                disabled=["contacto_id"], key="propiedades-contactos",
                column_config={
                    "visible": st.column_config.CheckboxColumn("Visible"),
                    "bloqueado": st.column_config.CheckboxColumn("Bloqueado"),
                },
            )
            if st.button("Aplicar propiedades de contactos", use_container_width=True):
                por_id = propiedades_editadas.set_index("contacto_id")
                for elemento in st.session_state.contactos:
                    if elemento.contacto_id in por_id.index:
                        fila = por_id.loc[elemento.contacto_id]
                        elemento.nombre = str(fila["nombre"]).strip() or elemento.contacto_id
                        elemento.visible = bool(fila["visible"])
                        elemento.bloqueado = bool(fila["bloqueado"])
                st.session_state.proyecto.contactos = st.session_state.contactos
                st.rerun()
            st.divider()
            nombres = {c.contacto_id: c.nombre for c in st.session_state.contactos}
            seleccionado = st.selectbox("Contacto", list(nombres), format_func=nombres.get)
            contacto = next(c for c in st.session_state.contactos if c.contacto_id == seleccionado)
            editada = st.data_editor(
                vertices_a_dataframe(contacto), num_rows="dynamic", use_container_width=True, hide_index=True,
                disabled=True if contacto.bloqueado else ["interfaz_id"],
                column_config={
                    "origen": st.column_config.SelectboxColumn(
                        "origen", options=["observado", "proyectado", "interpretado", "inferido_acunamiento"], required=True
                    ),
                    "s_m": st.column_config.NumberColumn("s (m)", format="%.3f"),
                    "z_m": st.column_config.NumberColumn("cota (m)", format="%.3f"),
                    "interfaz_id": st.column_config.TextColumn("interfaz vinculada", disabled=True),
                }, key=f"vertices-avanzado-{seleccionado}",
            )
            if contacto.bloqueado:
                st.info("El contacto está bloqueado. Desbloquéelo para modificar sus vértices.")
            if st.button("Aplicar coordenadas exactas", disabled=contacto.bloqueado):
                try:
                    actualizar_vertices(contacto, editada)
                    validar_contactos_dominio(sondeos, st.session_state.contactos,
                        terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos), dpsh=dpsh)
                    st.session_state.zonas, _ = construir_zonas(
                        sondeos, st.session_state.contactos, st.session_state.zonas,
                        terreno_puntos=terreno_de_campana(st.session_state.datos, sondeos),
                        dpsh=dpsh,
                    )
                    st.rerun()
                except (ValueError, RuntimeError) as exc:
                    st.error(str(exc))
        if st.session_state.zonas:
            tabla_zonas = pd.DataFrame(st.session_state.zonas)[
                ["zona_id", "etiqueta", "unidad_id", "trama", "area_m2"]
            ]
            unidades = _catalogo_interpretacion()["unidad_id"].astype(str).tolist()
            tabla_editada = st.data_editor(
                tabla_zonas, use_container_width=True, hide_index=True, disabled=["zona_id", "etiqueta", "area_m2"],
                column_config={
                    "unidad_id": st.column_config.SelectboxColumn("unidad", options=unidades),
                    "trama": st.column_config.SelectboxColumn("trama", options=list(TRAMAS)),
                    "area_m2": st.column_config.NumberColumn("area grafica (m2)", format="%.2f"),
                }, key="tabla-zonas",
            )
            if st.button("Aplicar unidades y tramas"):
                st.session_state.zonas = asignar_estilos_zonas(
                    st.session_state.zonas, tabla_editada, _catalogo_interpretacion()
                )
                st.rerun()


def vista_perfil() -> None:
    st.header("Perfil integrado")
    sondeos, dpsh, errores, avisos = _datos_geometricos()
    if errores:
        st.error("No es posible representar el perfil mientras existan errores bloqueantes.")
        return
    if len(terreno_de_campana(st.session_state.datos, sondeos)) < 2:
        st.warning('Se necesitan al menos dos PK distintos con cota de terreno para representar el perfil.')
        return
    if sondeos.empty:
        st.caption('Perfil sin columnas litológicas BKFL; se muestran los datos de terreno y penetraciones disponibles.')
    proyecto=st.session_state.proyecto
    st.caption("Capas visibles y tamaños de letra: panel lateral izquierdo. "
               "Las preferencias se conservan en el proyecto y las exportaciones.")
    escala=proyecto.escala_penetracion_m_golpe
    st.caption("Los golpes DPRG se representan como registrados cada 20 cm; subtipo y rechazo requieren confirmacion documental.")
    if not dpsh.empty:
        from perfil_geologico.calculos.dpsh import escala_recomendada
        terreno=terreno_de_campana(st.session_state.datos,sondeos)
        sugerida=escala_recomendada(dpsh,st.session_state.datos["Lecturas_DPSH"],sondeos,
                                   (float(terreno.s_m.min()),float(terreno.s_m.max())),escala)
        st.caption("El eje y el cero N20 coinciden con el PK real; la primera lectura conserva su profundidad.")
        if sugerida<escala*.95:
            st.warning(f"Escala gráfica amplia para la separación entre reconocimientos. Valor común orientativo: {sugerida:.3f} m/golpe. Puede ajustarla en el panel lateral; no se modifica automáticamente.")
    rellenos=proyecto.capas['rellenos']
    mostrar_dpsh=proyecto.capas['penetracion']
    extras={
        'terreno_puntos':terreno_de_campana(st.session_state.datos,sondeos),
        'spt':st.session_state.datos.get('SPT'),
        'muestras':st.session_state.datos.get('Muestras'),
        'laboratorio':st.session_state.datos.get('Laboratorio'),
        'unidades_originales':st.session_state.datos['Unidades'],
        'elementos':elementos_visibles(st.session_state.datos.get('Elementos_perfil'), longitud_eje(st.session_state.datos['Eje'])),
    }
    try:
        rango = limites_perfil(st.session_state.proyecto, st.session_state.datos["Eje"], sondeos, dpsh)
    except ValueError as exc:
        st.error(str(exc))
        return
    figura = crear_figura_perfil(
        st.session_state.proyecto, sondeos, st.session_state.datos["Intervalos"],
        _catalogo_interpretacion(), st.session_state.contactos, dpsh,
        st.session_state.datos["Lecturas_DPSH"], zonas=st.session_state.zonas,
        escala_dpsh=escala, mostrar_rellenos=rellenos, mostrar_dpsh=mostrar_dpsh,
        rango_pk=rango, paso_guitarra=st.session_state.proyecto.guitarra_paso_m,
        **extras,
    )
    st.plotly_chart(figura, use_container_width=True, config={"displaylogo": False, "scrollZoom": True})
    sin_asignar = sum(not zona.get("unidad_id") for zona in st.session_state.zonas)
    if sin_asignar:
        st.warning(f"Hay {sin_asignar} zonas sin unidad asignada.")
    elif st.session_state.zonas:
        st.success("Zonas topologicas calculadas y asignadas.")
    for aviso in avisos:
        st.warning(aviso)


def vista_exportacion() -> None:
    st.header("Exportacion y trazabilidad")
    st.markdown('<p class="section-note">Todos los formatos se generan desde las coordenadas almacenadas.</p>', unsafe_allow_html=True)
    sondeos, dpsh, errores, _ = _datos_geometricos()
    if errores:
        st.error("Corrija los errores antes de exportar.")
        return
    if len(terreno_de_campana(st.session_state.datos, sondeos)) < 2:
        st.warning('Se necesitan al menos dos PK distintos con cota de terreno para exportar gráficos. El JSON sigue disponible en Guardar.')
        return
    proyecto: Proyecto = st.session_state.proyecto
    proyecto.contactos = st.session_state.contactos
    proyecto.zonas = st.session_state.zonas
    datos = st.session_state.datos
    with st.expander("Configuración de documentación", expanded=True):
        p = opciones_exportacion(proyecto.exportacion)
        with st.form("configuracion-exportacion"):
            c1,c2,c3 = st.columns(3)
            papeles = ["A4","A3","A2","A1","A0","Personalizado"]
            p["papel"] = c1.selectbox("Papel", papeles, index=papeles.index(p["papel"]))
            p["orientacion"] = c2.selectbox("Orientación", ["horizontal","vertical"], index=["horizontal","vertical"].index(p["orientacion"]))
            p["dpi"] = c3.selectbox("Resolución PNG (DPI)", [150,300,600], index=[150,300,600].index(p["dpi"]))
            c1,c2 = st.columns(2)
            p["ancho_mm"] = c1.number_input("Ancho personalizado (mm)",100.,1200.,float(p["ancho_mm"]))
            p["alto_mm"] = c2.number_input("Alto personalizado (mm)",100.,1200.,float(p["alto_mm"]))
            p["plano"] = c1.text_input("Código de plano",p["plano"])
            p["revision"] = c2.text_input("Revisión",p["revision"])
            p["peticionario"] = c1.text_input("Peticionario",p["peticionario"])
            p["expediente"] = c2.text_input("Nº expediente",p["expediente"])
            p["titulo_plano"] = c1.text_input("Título del plano",p["titulo_plano"])
            p["fecha_plano"] = c2.text_input("Fecha del plano",p["fecha_plano"])
            p["hoja"] = c1.text_input("Hoja",p["hoja"])
            p["observaciones"] = st.text_area("Observaciones",p["observaciones"])
            c1,c2 = st.columns(2)
            for i,(k,titulo) in enumerate((("cajetin","Cajetín"),("leyenda","Leyenda"),("cuadricula","Cuadrícula"),("escala_grafica","Escala gráfica"),("escalas_independientes","DXF: escalas H/V independientes en papel"),("transparente","PNG transparente"),("tablas_html","Tablas HTML"),("resumen_unidades","Resumen de unidades"),("incidencias","Incidencias en HTML"),("incluir_originales","Incluir Excel originales y corregidos en JSON y HTML"))):
                p[k] = (c1 if i%2==0 else c2).checkbox(titulo,p[k])
            modos_encaje={"ajustar":"Formato fijo: ajustar escala","escala_fija":"Escalas fijas: avisar si no cabe","papel_auto":"Escalas fijas: elegir papel automáticamente"}
            p["modo_encaje"]=st.selectbox("Encaje DXF (H/V independientes)",list(modos_encaje),
                index=list(modos_encaje).index(p["modo_encaje"]),format_func=modos_encaje.get)
            st.caption("El DXF conserva metros reales en el modelo. Los modos de encaje se aplican si se activan las escalas H/V independientes. El PNG se ajusta al papel seleccionado manualmente; sus escalas efectivas se indican en el cajetín.")
            st.caption("Si incorpora Excel originales, el JSON y el HTML contendrán sus bytes íntegros. Compruebe la confidencialidad antes de distribuirlos.")
            if st.form_submit_button("Aplicar configuración"):
                proyecto.exportacion = opciones_exportacion(p)
                st.rerun()
    with st.expander("Historial de revisiones", expanded=False):
        historial = datos.get("Historial_revisiones", pd.DataFrame(columns=["fecha","revision","autor","observaciones","sha256_estado_previo"]))
        st.dataframe(historial, hide_index=True, height=180, use_container_width=True)
        if st.button("Registrar revisión actual"):
            registro = {"fecha":datetime.now().astimezone().isoformat(timespec="seconds"),
                "revision":proyecto.exportacion["revision"],"autor":proyecto.autor,
                "observaciones":proyecto.exportacion["observaciones"],
                "sha256_estado_previo":huella_proyecto(proyecto,datos)}
            datos["Historial_revisiones"] = pd.concat([historial,pd.DataFrame([registro])],ignore_index=True)
            st.rerun()
    if proyecto.exportacion.get("incluir_originales"):
        if "archivos_aplicados" in st.session_state:
            datos["Archivos_documentales"] = st.session_state.archivos_aplicados
        if "Archivos_documentales" not in datos:
            st.warning("No están disponibles los Excel originales de esta campaña. No se incluirán archivos inexistentes.")
    else:
        # La exclusión de los originales de una salida no debe destruir la copia recuperada.
        if "Archivos_documentales" in datos and "archivos_aplicados" not in st.session_state:
            st.session_state.archivos_aplicados = datos["Archivos_documentales"]
        datos = dict(datos)
        datos.pop("Archivos_documentales", None)
    archivo_recuperable = st.session_state.get("archivos_aplicados", st.session_state.datos.get("Archivos_documentales"))
    if archivo_recuperable is not None and not archivo_recuperable.empty:
        with st.expander("Recuperar Excel incorporados al proyecto"):
            registros = archivo_recuperable.to_dict("records")
            for i,registro in enumerate(registros):
                try:
                    contenido = recuperar_archivo(registro)
                    st.download_button(f"{registro['tipo']}: {registro['archivo']}", contenido,
                        file_name=("corregido_" if registro["tipo"]=="corregido" else "")+registro["archivo"], key=f"original-doc-{i}")
                except (ValueError, KeyError, TypeError) as exc:
                    st.error(f"Archivo documental no válido: {exc}")
    escala=proyecto.escala_penetracion_m_golpe
    try:
        rango = limites_perfil(proyecto, datos["Eje"], sondeos, dpsh)
    except ValueError as exc:
        st.error(str(exc))
        return
    extras={
        'terreno_puntos':terreno_de_campana(datos,sondeos),
        'spt':datos.get('SPT'),
        'muestras':datos.get('Muestras'),
        'laboratorio':datos.get('Laboratorio'),
        'unidades_originales':datos['Unidades'],
        'elementos':elementos_visibles(datos.get('Elementos_perfil'), longitud_eje(datos['Eje'])),
    }
    st.caption("Las exportaciones utilizan las capas y tamanos de texto guardados desde la pestana Perfil.")
    huella = huella_proyecto(proyecto, datos)
    manifest_base = crear_manifest(proyecto, datos)
    proyecto_json = proyecto_a_json(proyecto, datos)
    html = None
    try:
        figura = crear_figura_perfil(
            proyecto, sondeos, datos["Intervalos"], _catalogo_interpretacion(),
            st.session_state.contactos, dpsh, datos["Lecturas_DPSH"],
            zonas=st.session_state.zonas, escala_dpsh=escala, rango_pk=rango,
            paso_guitarra=proyecto.guitarra_paso_m, **extras,
        )
        with st.expander("Vista previa del perfil", expanded=False):
            st.plotly_chart(figura, use_container_width=True, config={"displaylogo":False})
        html = figura_html_autocontenida(figura, proyecto_json, manifest_base)
    except Exception as exc:
        st.error(f"HTML no disponible: {type(exc).__name__}: {exc}")
    dxf = None
    try:
        dxf = contactos_a_dxf(
                st.session_state.contactos, st.session_state.zonas, proyecto=proyecto,
                sondeos=sondeos, dpsh=dpsh, lecturas_dpsh=datos["Lecturas_DPSH"],
                intervalos=datos["Intervalos"], unidades=_catalogo_interpretacion(),
                rango_pk=rango, escala_dpsh=escala, huella_proyecto=huella, **extras,
            )
    except Exception as exc:
        st.error(f"DXF no disponible: {type(exc).__name__}: {exc}")
    png = None
    control_grafico = {}
    try:
        png = figura_perfil_imagen(
            proyecto, sondeos, datos["Intervalos"], _catalogo_interpretacion(),
            st.session_state.contactos, dpsh, datos["Lecturas_DPSH"], escala,
            zonas=st.session_state.zonas, rango_pk=rango, formato="png",
            huella_proyecto=huella, control_grafico=control_grafico, **extras,
        )
    except Exception as exc:
        st.warning(f"PNG no disponible: {type(exc).__name__}: {exc}")

    pdf = None
    if st.checkbox("Generar también PDF vectorial",value=False,key="generar-pdf-perfil"):
        paginar=st.checkbox("Dividir PDF en hojas",value=False,key="paginar-pdf-perfil")
        longitud=None
        if paginar:
            longitud=st.number_input("Longitud máxima de perfil por hoja (m)",min_value=1.,value=max(1.,float(rango[1]-rango[0])/2),step=1.)
        try:
            pdf=figura_perfil_pdf(proyecto,sondeos,datos["Intervalos"],_catalogo_interpretacion(),
                st.session_state.contactos,dpsh,datos["Lecturas_DPSH"],escala,
                zonas=st.session_state.zonas,rango_pk=rango,huella_proyecto=huella,longitud_hoja_m=longitud,**extras)
        except Exception as exc:
            st.warning(f"PDF no disponible: {type(exc).__name__}: {exc}")
    if pdf is not None:
        st.download_button("Plano PDF",pdf,"perfil_geologico.pdf","application/pdf",use_container_width=True)
    with st.expander("Paquete de planos por hojas a escala fija",expanded=False):
        st.caption(f"Escalas comunes: H 1:{proyecto.escala_horizontal:g} y V 1:{proyecto.escala_vertical:g}. El paquete no reduce la escala solicitada; si no cabe, cambie formato, longitud o escalas.")
        longitud_paquete=st.number_input("Longitud máxima por hoja (m)",min_value=1.,value=max(1.,float(rango[1]-rango[0])/2),key="longitud-paquete")
        formatos_paquete=st.multiselect("Formatos de hojas",["dxf","png","pdf","svg"],default=["dxf","png","pdf"])
        if st.button("Generar paquete de hojas",key="generar-paquete-hojas"):
            try:
                from perfil_geologico.servicios.hojas import paquete_hojas
                with st.spinner("Generando planos a escalas comunes..."):
                    paquete=paquete_hojas(proyecto,sondeos,datos["Intervalos"],_catalogo_interpretacion(),
                        st.session_state.contactos,dpsh,datos["Lecturas_DPSH"],escala,rango_pk=rango,
                        longitud_hoja_m=longitud_paquete,zonas=st.session_state.zonas,
                        formatos=formatos_paquete,huella_proyecto=huella,**extras)
                st.download_button("Descargar planos por hojas (ZIP)",paquete,"perfil_hojas.zip","application/zip")
            except Exception as exc:
                st.error(f"No se generó el paquete: {exc}")
    col1, col2 = st.columns(2)
    col1.download_button("Proyecto JSON", proyecto_json, "perfil_geologico.json",
                         "application/json", use_container_width=True)
    if html is not None:
        col2.download_button("Perfil HTML autonomo", html, "perfil_interactivo.html",
                             "text/html", use_container_width=True)
    col3, col4 = st.columns(2)
    if dxf is not None:
        if st.checkbox("Incluir presentación común con PNG/PDF en el DXF",value=True,key="dxf-comun"):
            try:
                from perfil_geologico.servicios.papel_dxf import dxf_con_plano_comun
                dxf=dxf_con_plano_comun(dxf,proyecto,sondeos,datos["Intervalos"],_catalogo_interpretacion(),
                    st.session_state.contactos,dpsh,datos["Lecturas_DPSH"],escala,
                    zonas=st.session_state.zonas,rango_pk=rango,huella_proyecto=huella,**extras)
                st.caption("DXF: presentación GeoPerfil_Comun y presentación CAD original; modelo editable en metros.")
            except Exception as exc:
                st.warning(f"Presentación común no disponible: {exc}. Se conserva el DXF original.")
        col3.download_button("Perfil DXF trazable", dxf, "perfil_geologico.dxf",
                             "application/dxf", use_container_width=True)
    if png is not None:
        col4.download_button("Imagen PNG", png, "perfil_geologico.png", "image/png",
                             use_container_width=True)
    else:
        col4.warning("PNG no disponible")
    if png is not None:
        with st.expander("Vista previa del plano en papel", expanded=False):
            st.image(png,use_container_width=True)
        with st.expander("Control gráfico de la imagen",expanded=not control_grafico.get("correcto",True)):
            if control_grafico.get("correcto"):
                st.success("Comprobaciones de cajas de texto superadas.")
            else:
                st.warning("Revise los avisos de composición antes de emitir el plano.")
            st.json(control_grafico)
            st.download_button("Descargar control gráfico (JSON)",json.dumps(control_grafico,ensure_ascii=False,indent=2).encode("utf-8"),
                               "control_grafico.json","application/json")
    if dxf is not None:
        with st.expander("Control geométrico del DXF", expanded=False):
            try:
                control = verificar_dxf(dxf,proyecto,sondeos,dpsh,st.session_state.zonas,
                                        spt=extras["spt"],muestras=extras["muestras"],laboratorio=extras["laboratorio"],
                                        terreno_puntos=extras["terreno_puntos"])
                if control["correcto"]:
                    st.success("Comprobaciones geométricas del DXF superadas.")
                else:
                    st.error("Se han detectado discrepancias geométricas.")
                for aviso in control["errores"]: st.error(aviso)
                for aviso in control["avisos"]: st.warning(aviso)
                st.json(control)
                st.download_button("Descargar validación DXF (JSON)",json.dumps(control,ensure_ascii=False,indent=2).encode("utf-8"),
                                   "validacion_dxf.json","application/json")
            except Exception as exc:
                st.warning(f"No se pudo validar el DXF: {type(exc).__name__}: {exc}")
    with st.expander("Control de integridad de exportaciones", expanded=False):
        salidas = {"perfil_geologico.json": proyecto_json}
        for nombre, contenido in (("perfil_interactivo.html",html),("perfil_geologico.dxf",dxf),("perfil_geologico.png",png),("perfil_geologico.pdf",pdf)):
            if contenido is not None:
                salidas[nombre] = contenido
        manifest_control = crear_manifest(proyecto, datos, salidas)
        st.dataframe(pd.DataFrame([{"Archivo": n, **v} for n,v in manifest_control["archivos"].items()]),
                     hide_index=True, height=220, use_container_width=True)
        st.caption("SHA-256 y tamaño verifican integridad de bytes, no exactitud geométrica ni escala de impresión.")
        st.download_button("Descargar control de integridad (JSON)", manifest_a_json(manifest_control),
                           "manifest_exportaciones.json", "application/json")
    st.caption("DXF en coordenadas locales del perfil: X = PK (m); Y = cota (m). "
               "La guitarra DXF se coloca bajo el perfil, fuera del dominio de cotas geologicas.")


def ejecutar_aplicacion() -> None:
    inicializar_estado()
    _cabecera()
    paginas = ["Datos", "Trazado", "Perfil", "Unidades", "Interpretación", "Exportar"]
    pagina = st.radio("Navegación principal", paginas, horizontal=True,
                      label_visibility="collapsed", key="pagina_principal")
    _estado_sidebar(pagina)
    vistas = {
        "Datos": vista_datos,
        "Trazado": vista_trazado,
        "Perfil": vista_perfil,
        "Unidades": vista_unidades,
        "Interpretación": vista_interpretacion,
        "Exportar": vista_exportacion,
    }
    if pagina != "Datos" and st.session_state.datos["Eje"].empty:
        st.info("Importe una campaña mediante varios archivos Excel en la pestaña Datos.")
        return
    vistas[pagina]()



