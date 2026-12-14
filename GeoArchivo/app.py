"""Revisión interactiva de informes PDF y exportación para GeoArchivo."""

from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from geopdf import __version__
from geopdf.extract import extract_candidates
from geopdf.fields import (
    COMMON,
    KINDS,
    LAYER_FIELDS,
    RECORD_FIELDS,
    TEST_FIELDS,
    TYPES,
    text,
)
from geopdf.pdf_reader import (
    MAX_BYTES,
    MAX_PAGES_PER_SCAN,
    PDFInputError,
    ocr_languages,
    pdf_page_count,
    render_page,
    scan_pdf,
)
from geopdf.quality import issue_dicts, validate

ROOT = Path(__file__).resolve().parent
DEMOS = {
    "Ejemplo digital": "informe_digital_sintetico.pdf",
    "Ejemplo mixto": "informe_mixto_sintetico.pdf",
}
OCR_MODES = {
    "Automático": "auto",
    "Solo texto original": "off",
    "OCR en todas las páginas": "force",
}

st.set_page_config(page_title="GeoArchivo PDF", page_icon="📋", layout="wide")
st.markdown(
    """<style>
.block-container {max-width: 1240px; padding-top: 2.8rem; padding-bottom: 3rem}
[data-testid="stMetric"] {border:1px solid #dfe8df; border-radius:12px; padding:.7rem 1rem; background:#f7faf6}
[data-testid="stMetricLabel"] {color:#315445}
[data-testid="stTabs"] [role="tab"] {font-weight:650}
</style>""",
    unsafe_allow_html=True,
)
st.title("GeoArchivo PDF")
st.write(
    "Revisa un informe geotécnico, completa los datos pendientes y exporta el JSON para el visor."
)


def as_json(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False).encode(
        "utf-8"
    )


def choose_file() -> tuple[str, bytes, bool] | None:
    with st.container(border=True):
        st.subheader("Informe de origen")
        source = st.radio(
            "Selecciona un documento", ("Subir PDF", *DEMOS), horizontal=True
        )
        if source in DEMOS:
            path = ROOT / "ejemplos" / DEMOS[source]
            st.caption(
                "Informe sintético de demostración. Las coordenadas y los resultados son ficticios."
            )
            return path.name, path.read_bytes(), True
        upload = st.file_uploader(
            "Informe geotécnico en PDF",
            type="pdf",
            help="Hasta 50 MB. Se procesa donde se ejecuta Streamlit.",
        )
        if upload is None:
            return None
        if upload.size > MAX_BYTES:
            st.error("El PDF supera los 50 MB. Divide el informe antes de analizarlo.")
            return None
        return upload.name, upload.getvalue(), False


def resolve_page_count(data: bytes, identity: str) -> int:
    cache = st.session_state.get("pdf_count")
    if not cache or cache[0] != identity:
        cache = (identity, pdf_page_count(data))
        st.session_state["pdf_count"] = cache
    return cache[1]


def setup_scan(
    data: bytes, name: str, identity: str, synthetic: bool, total: int
) -> None:
    if "ocr_langs" not in st.session_state:
        st.session_state["ocr_langs"] = ocr_languages()
    langs = set(st.session_state["ocr_langs"])
    with st.container(border=True):
        st.subheader("Lectura de páginas")
        first_col, last_col, ocr_col, lang_col = st.columns(4)
        first = first_col.number_input(
            "Primera página",
            min_value=1,
            max_value=total,
            value=1,
            key=f"start_{identity}",
        )
        last = last_col.number_input(
            "Última página",
            min_value=1,
            max_value=total,
            value=min(total, MAX_PAGES_PER_SCAN),
            key=f"end_{identity}",
        )
        mode = ocr_col.selectbox("Reconocimiento de texto", OCR_MODES)
        lang_choices = ["spa", "spa+eng", "eng"]
        lang_default = 0 if "spa" in langs or "eng" not in langs else 2
        language = lang_col.selectbox(
            "Idioma OCR",
            lang_choices,
            index=lang_default,
            disabled=mode == "Solo texto original",
        )
        if mode != "Solo texto original" and not all(
            item in langs for item in language.split("+")
        ):
            st.caption(
                f"OCR {language} no disponible. Las páginas con texto original seguirán leyéndose. Consulta la instalación de Tesseract en el README."
            )
        if total > MAX_PAGES_PER_SCAN:
            st.caption(
                f"El informe tiene {total} páginas. Analiza tramos de hasta {MAX_PAGES_PER_SCAN} páginas."
            )
        if st.button("Analizar PDF", type="primary"):
            bar = st.progress(0.0, text="Leyendo el informe…")
            try:
                scan = scan_pdf(
                    data,
                    name,
                    start=first,
                    end=last,
                    ocr=OCR_MODES[mode],
                    language=language,
                    progress=lambda done, count: bar.progress(
                        done / count, text=f"{done} de {count} páginas leídas"
                    ),
                )
                extracted = extract_candidates(scan)
            except PDFInputError as exc:
                st.error(str(exc))
            except (OSError, RuntimeError) as exc:
                st.error(
                    f"No se pudo completar la lectura del PDF ({type(exc).__name__})."
                )
            else:
                revision = st.session_state.get("scan_revision", 0) + 1
                st.session_state["scan_revision"] = revision
                st.session_state["current_scan"] = (
                    identity,
                    scan,
                    extracted,
                    synthetic,
                )
                st.session_state.pop("page_preview", None)
            finally:
                bar.empty()


def editor(rows: list[dict], columns: dict, revision: int, entity: str) -> list[dict]:
    audit_columns = ("page", "locator", "reviewed", "method_read", "evidence")
    if entity == "records" and any(row.get("conflicts") for row in rows):
        audit_columns += ("conflicts",)
    headers = {
        "include": COMMON["include"],
        **columns,
        **{name: COMMON[name] for name in audit_columns},
    }
    df = pd.DataFrame(
        [{name: row.get(name) for name in headers} for row in rows],
        columns=list(headers),
    )
    labels = {}
    for name, label in headers.items():
        if name in {"include", "reviewed"}:
            df[name] = df[name].astype("boolean")
            labels[name] = st.column_config.CheckboxColumn(
                label,
                default=name == "include",
                pinned=name == "include",
                help="Exporta esta fila si es válida."
                if name == "include"
                else "Marca la fila tras contrastarla con la página fuente.",
            )
        elif name == "page":
            df[name] = df[name].astype("Int64")
            labels[name] = st.column_config.NumberColumn(
                label, format="%d", min_value=1, step=1, width="small"
            )
        elif name in {"type", "kind"}:
            options = list(TYPES if name == "type" else KINDS)
            current = [text(value) for value in df[name] if text(value)]
            df[name] = df[name].astype("string")
            labels[name] = st.column_config.SelectboxColumn(
                label, options=list(dict.fromkeys([*options, *current])), width="medium"
            )
        else:
            df[name] = df[name].astype("string")
            wide = name in {"evidence", "description", "locator", "notes"}
            labels[name] = st.column_config.TextColumn(
                label,
                width="large"
                if wide
                else "medium"
                if name in {"campaign", "method", "parameter", "unit"}
                else "small",
                pinned=name == "code",
            )
    locked = [
        name for name in ("evidence", "method_read", "conflicts") if name in headers
    ]
    edited = st.data_editor(
        df,
        column_config=labels,
        disabled=locked,
        hide_index=True,
        num_rows="dynamic",
        key=f"editor_{revision}_{entity}",
    )
    normalized = edited.astype(object).where(pd.notna(edited), None)
    return normalized.to_dict(orient="records")


def show_findings(review, extraction) -> None:
    st.subheader("Control de calidad")
    if review.blockers:
        st.error(
            f"Hay {review.blockers} bloqueos. Corrige las filas incluidas o desmarca Incluir para apartarlas antes de exportar."
        )
    elif review.payload:
        st.success(
            f"JSON listo para importar. Reconocimientos incluidos: {review.selected}."
        )
    if review.issues:
        visible = st.radio(
            "Mostrar incidencias", ["Todas", "Bloqueo", "Revisar"], horizontal=True
        )
        rows = [
            row
            for row in issue_dicts(review.issues)
            if visible == "Todas" or row["severity"] == visible
        ]
        if rows:
            st.dataframe(
                pd.DataFrame(rows).rename(
                    columns={
                        "severity": "Nivel",
                        "code": "Código",
                        "entity": "Entidad",
                        "field": "Campo",
                        "message": "Detalle",
                        "page": "Página",
                    }
                ),
                hide_index=True,
                width="stretch",
                height=min(350, 70 + 34 * len(rows)),
            )
        else:
            st.caption("Sin incidencias de este nivel.")
    if extraction.observations:
        with st.expander(
            f"Avisos de la lectura original · {len(extraction.observations)}"
        ):
            st.caption(
                "Muestran los hallazgos del barrido y se conservan aunque corrijas los datos en el editor."
            )
            columns = {
                "page": "Página",
                "field": "Campo",
                "message": "Detalle",
                "locator": "Localizador",
                "evidence": "Texto fuente",
                "method_read": "Lectura",
            }
            st.dataframe(
                pd.DataFrame(extraction.observations)[list(columns)].rename(
                    columns=columns
                ),
                hide_index=True,
                width="stretch",
            )


def show_trace(scan, extracted, raw: bytes, identity: str) -> None:
    paged = {page.number: page for page in scan.pages}
    pick_col, preview_col = st.columns((2, 3))
    chosen = pick_col.selectbox(
        "Página del PDF",
        list(paged),
        format_func=lambda value: f"Página {value} · {paged[value].method}",
    )
    page = paged[chosen]
    if page.warnings:
        for warning in page.warnings:
            pick_col.warning(warning)
    with pick_col.expander("Texto completo extraído"):
        st.code(
            page.text or "Sin texto extraído",
            language=None,
            wrap_lines=True,
            height=320,
        )
    if preview_col.checkbox("Ver imagen de la página"):
        key = (identity, chosen)
        stored = st.session_state.get("page_preview")
        try:
            if stored is None or stored[0] != key:
                stored = (key, render_page(raw, chosen))
                st.session_state["page_preview"] = stored
            preview_col.image(
                stored[1], caption=f"Página {chosen} del PDF original", width="stretch"
            )
        except Exception:
            preview_col.warning("No se pudo mostrar esta página del original.")
    columns = {
        "code": "Código",
        "field": "Campo",
        "value": "Valor leído",
        "chosen": "Sin discrepancia",
        "locator": "Localizador",
        "evidence": "Texto fuente",
        "method_read": "Lectura",
    }
    lines = [row for row in extracted.evidence if row["page"] == chosen]
    if lines:
        st.dataframe(
            pd.DataFrame(lines)[list(columns)].rename(columns=columns),
            hide_index=True,
            width="stretch",
        )
    if page.tables:
        with st.expander(f"Tablas trazadas recuperadas · {len(page.tables)}"):
            for i, rows in enumerate(page.tables, 1):
                st.caption(f"Tabla {i}")
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def review_scan(
    data: bytes, name: str, identity: str, is_synthetic: bool, total: int
) -> None:
    setup_scan(data, name, identity, is_synthetic, total)
    session_scan = st.session_state.get("current_scan")
    if session_scan is None or session_scan[0] != identity:
        st.info(
            "Pulsa Analizar PDF para extraer los datos y abrir el editor de revisión."
        )
        return
    _, scan, extracted, synthetic = session_scan
    revision = st.session_state["scan_revision"]
    n_ocr = sum(page.method == "OCR Tesseract" for page in scan.pages)
    metrics = st.columns(4)
    metrics[0].metric("Páginas revisadas", f"{len(scan.pages)} / {scan.total}")
    metrics[1].metric("Reconocimientos detectados", len(extracted.records))
    metrics[2].metric("Estratos detectados", len(extracted.layers))
    metrics[3].metric("Resultados detectados", len(extracted.tests))
    st.caption(
        f"Páginas {scan.pages[0].number} a {scan.pages[-1].number} · {n_ocr} con OCR · GeoArchivo PDF {__version__}"
    )
    if len(scan.pages) != scan.total:
        st.warning(
            "Solo se revisó el tramo indicado. Los datos de otras páginas no se incluyen en esta revisión."
        )
    if not extracted.records:
        st.warning(
            "No se encontraron códigos de reconocimientos en formatos reconocidos. Consulta Evidencia y añade los registros que correspondan."
        )
    c1, c2 = st.columns(2)
    common_crs = c1.text_input(
        "CRS de origen común",
        value=extracted.default_crs,
        placeholder="EPSG:25830 o EPSG:4326",
        key=f"crs_{revision}",
        help="Se aplica a fichas sin CRS propio. Confírmalo contra el informe antes de introducirlo.",
    )
    prefix = c2.text_input(
        "Prefijo opcional para códigos exportados",
        placeholder="CAMPAÑA-A-",
        max_chars=35,
        key=f"prefix_{revision}",
        help="Útil si otro informe usa los mismos códigos. El prefijo se aplica solo al JSON de salida.",
    )
    st.caption(
        "Los valores extraídos son candidatos. Completa o corrige las filas y marca Revisado cuando hayas comprobado la fuente."
    )
    rec_tab, layers_tab, tests_tab, trace_tab = st.tabs(
        ["Reconocimientos", "Estratos", "Ensayos", "Evidencia"]
    )
    with rec_tab:
        st.caption(
            "Introduce el par latitud/longitud en grados o el par Este/Norte en metros. Añade filas con +."
        )
        records = editor(extracted.records, RECORD_FIELDS, revision, "records")
    with layers_tab:
        st.caption(
            "Vincula cada estrato a un código de reconocimiento. El techo y la base se miden desde la boca."
        )
        layers = editor(extracted.layers, LAYER_FIELDS, revision, "layers")
    with tests_tab:
        st.caption(
            "Cada fila contiene un resultado de ensayo. Conserva el parámetro, el valor y las unidades tal como aparecen en el informe."
        )
        tests = editor(extracted.tests, TEST_FIELDS, revision, "tests")
    with trace_tab:
        show_trace(scan, extracted, data, identity)
    review = validate(
        scan,
        records,
        layers,
        tests,
        default_crs=common_crs,
        prefix=prefix,
        synthetic=synthetic,
    )
    show_findings(review, extracted)
    if review.excluded:
        st.warning(
            f"Filas excluidas por el operador: {review.excluded}. El informe de revisión conserva su contenido."
        )
    base_name = Path(scan.filename).stem
    target, audit = st.columns((1, 1))
    target.download_button(
        "Descargar JSON para GeoArchivo",
        data=as_json(review.payload) if review.payload else b"",
        file_name=f"{base_name}_geoarchivo.json",
        mime="application/json",
        type="primary",
        disabled=review.payload is None,
        on_click="ignore",
    )
    report = {
        "version": __version__,
        "archivo": scan.filename,
        "sha256": scan.fingerprint,
        "paginas_totales": scan.total,
        "paginas_analizadas": [
            {
                "pagina": page.number,
                "lectura": page.method,
                "avisos": list(page.warnings),
            }
            for page in scan.pages
        ],
        "sintetico": synthetic,
        "bloqueos": review.blockers,
        "filas_excluidas": review.excluded,
        "incidencias": issue_dicts(review.issues),
        "observaciones_de_extraccion": extracted.observations,
        "evidencia": extracted.evidence,
        "configuracion": {"crs_comun": common_crs, "prefijo": prefix},
        "edicion": {"reconocimientos": records, "estratos": layers, "ensayos": tests},
    }
    audit.download_button(
        "Descargar informe de revisión",
        data=as_json(report),
        file_name=f"{base_name}_revision.json",
        mime="application/json",
        on_click="ignore",
    )
    st.caption(
        "En el visor GeoArchivo, abre Importar datos y elige el JSON de GeoArchivo. El informe de revisión conserva las incidencias y la evidencia del PDF."
    )


selected = choose_file()
if selected:
    filename, content, synthetic = selected
    identity = sha256(content + filename.encode("utf-8")).hexdigest()
    try:
        count = resolve_page_count(content, identity)
    except PDFInputError as error:
        st.error(str(error))
    else:
        review_scan(content, filename, identity, synthetic, count)
