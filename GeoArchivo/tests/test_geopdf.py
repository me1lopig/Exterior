from copy import deepcopy
from pathlib import Path
import json
from hashlib import sha256

from jsonschema import Draft202012Validator
import pytest
from streamlit.testing.v1 import AppTest

from geopdf.extract import extract_candidates
from geopdf.fields import number, recognized_crs
from geopdf.pdf_reader import (
    PDFInputError,
    Page,
    Scan,
    ocr_languages,
    render_page,
    scan_pdf,
)
from geopdf.quality import validate

ROOT = Path(__file__).resolve().parents[1]
DIGITAL = ROOT / "ejemplos" / "informe_digital_sintetico.pdf"
MIXED = ROOT / "ejemplos" / "informe_mixto_sintetico.pdf"


def mock_scan(*pages):
    return Scan("prueba.pdf", "f" * 64, len(pages), pages)


def scan_fixture(path, **options):
    scan = scan_pdf(path.read_bytes(), path.name, **options)
    return scan, extract_candidates(scan)


@pytest.fixture(scope="module")
def digital():
    return scan_fixture(DIGITAL, ocr="off")


def result(scan, data, **config):
    defaults = {"synthetic": True, "default_crs": data.default_crs}
    return validate(scan, data.records, data.layers, data.tests, **(defaults | config))


def test_lee_tablas_digitales_y_procedencia(digital):
    scan, data = digital
    assert scan.total == 3
    assert data.default_crs == "EPSG:25830"
    assert [row["code"] for row in data.records] == ["PDF-S01", "PDF-C01"]
    assert len(data.layers) == 6 and len(data.tests) == 3
    assert data.tests[0]["page"] == 2
    assert any(item["field"] == "water" and item["page"] == 2 for item in data.evidence)
    assert render_page(DIGITAL.read_bytes(), 2).startswith(b"\x89PNG")


def test_exportacion_compatible_con_esquema_del_visor(digital):
    scan, data = digital
    report = result(scan, data, prefix="DEMO-")
    assert report.blockers == 0 and report.ready == 2
    assert report.payload is not None
    schema = json.loads((ROOT / "ejemplos" / "esquema-geoarchivo.json").read_text())
    Draft202012Validator(
        schema, format_checker=Draft202012Validator.FORMAT_CHECKER
    ).validate(report.payload)
    document = report.payload["documents"][0]
    assert document["checksum"] == sha256(DIGITAL.read_bytes()).hexdigest()
    record = report.payload["recognitions"][0]
    assert record["id"] == "DEMO-PDF-S01" and record["origin"] == "synthetic"
    assert record["location"]["crs"] == "EPSG:4326"
    assert record["location"]["lat"] == pytest.approx(36.71001290, abs=1e-7)
    assert record["location"]["lon"] == pytest.approx(-4.47319644, abs=1e-7)
    assert record["layers"][0]["source"]["documentId"] == document["id"]
    assert [item["value"] for item in record["tests"]] == [14.0, 28.0, 18.2]


def test_documento_real_sale_con_origen_documental(digital):
    scan, data = digital
    reviewed = deepcopy(data)
    reviewed.records[0]["reviewed"] = True
    record = result(scan, reviewed, synthetic=False).payload["recognitions"][0]
    assert record["origin"] == "documentary"
    assert record["source"]["reviewStatus"] == "verified"


def test_datos_ausentes_son_bloqueos(digital):
    scan, data = digital
    altered = deepcopy(data)
    altered.records[0].pop("north")
    altered.records[0].pop("depth")
    report = result(scan, altered)
    assert report.payload is None
    assert {issue.field for issue in report.issues if issue.severity == "Bloqueo"} >= {
        "Norte / Y",
        "Profundidad total",
    }


def test_detecta_solape_y_resultado_fuera_de_la_perforacion(digital):
    scan, data = digital
    altered = deepcopy(data)
    altered.layers[1]["from"] = "1,10"
    altered.tests[0]["from"] = "25"
    report = result(scan, altered)
    assert report.payload is None
    assert {issue.field for issue in report.issues if issue.severity == "Bloqueo"} >= {
        "Solape",
        "Desde",
    }


def test_faltas_opcionales_y_huecos_se_conservan(digital):
    scan, data = digital
    altered = deepcopy(data)
    altered.layers[1]["from"] = "1,40"
    altered.tests[0]["unit"] = ""
    report = result(scan, altered)
    assert report.payload is not None
    assert {issue.field for issue in report.issues if issue.severity == "Revisar"} >= {
        "Hueco",
        "Unidad original",
        "Ensayos",
    }
    assert (
        report.payload["recognitions"][0]["tests"][0]["source"]["reviewStatus"]
        == "needs_review"
    )


def test_no_resuelve_crs_por_el_tamano_de_los_numeros(digital):
    scan, data = digital
    report = result(scan, data, default_crs="")
    assert report.payload is None
    assert any(issue.field == "CRS" for issue in report.issues)


def test_con_conflicto_de_crs_exige_revision_incluso_si_hay_crs_comun():
    scan = mock_scan(
        Page(
            1,
            "EPSG:25830\nSondeo S-01\nEPSG:25829\nEste: 500000\nNorte: 4000000\nProfundidad total: 14",
            "Texto PDF",
        ),
        Page(2, "Sondeo S-01\nEPSG:25830", "Texto PDF"),
    )
    candidates = extract_candidates(scan)
    assert candidates.default_crs == "EPSG:25830"
    assert not candidates.records[0].get("crs")
    assert "crs" in candidates.records[0]["conflicts"]
    assert result(scan, candidates).payload is None


def test_conflicto_de_profundidad_no_elige_un_valor():
    scan = mock_scan(
        Page(1, "Sondeo S-01\nProfundidad total: 14 m", "Texto PDF"),
        Page(2, "Sondeo S-01\nProfundidad total: 15 m", "Texto PDF"),
    )
    candidates = extract_candidates(scan)
    assert not candidates.records[0].get("depth")
    assert sorted(
        row["value"] for row in candidates.evidence if row["field"] == "depth"
    ) == ["14 m", "15 m"]
    assert any(row["field"] == "depth" for row in candidates.observations)


def test_tabla_de_estratos_sin_codigo_se_entrega_para_vincular():
    table = (("Desde", "Hasta", "Litología"), ("0", "3", "Arena"))
    scan = mock_scan(Page(1, "Sondeo S-01\nSondeo S-02", "Texto PDF", (table,)))
    data = extract_candidates(scan)
    assert len(data.layers) == 1 and data.layers[0]["code"] == ""
    assert any(row["field"] == "Fila sin vínculo" for row in data.observations)


def test_ficha_en_tabla_de_pares_etiqueta_valor():
    table = (
        ("Sondeo", "S-08", "EPSG", "25830"),
        ("Este", "500000", "Norte", "4000000"),
        ("Profundidad total (m)", "11,5", "Fecha", "03/04/2025"),
    )
    scan = mock_scan(Page(1, "Ficha", "Texto PDF", (table,)))
    data = extract_candidates(scan)
    assert data.records[0]["code"] == "S-08"
    assert result(scan, data).payload["recognitions"][0]["totalDepth"] == 11.5


def test_tabla_con_parametros_en_columnas_conserva_los_resultados():
    table = (
        ("Muestra", "Profundidad (m)", "LL (%)", "LP (%)", "IP (%)"),
        ("MI-1", "3,20", "44", "23", "21"),
    )
    scan = mock_scan(Page(1, "Sondeo S-01", "Texto PDF", (table,)))
    data = extract_candidates(scan)
    assert [(row["parameter"], row["value"], row["unit"]) for row in data.tests] == [
        ("LL", "44", "%"),
        ("LP", "23", "%"),
        ("IP", "21", "%"),
    ]
    assert all(row["from"] == "3,20 m" and row["code"] == "S-01" for row in data.tests)


def test_pdf_protegido_o_invalido_tiene_mensaje_legible():
    with pytest.raises(PDFInputError, match="cabecera"):
        scan_pdf(b"esto no es PDF", "invalido.pdf")
    with pytest.raises(PDFInputError, match="intervalo"):
        scan_pdf(DIGITAL.read_bytes(), DIGITAL.name, start=4)


def test_sin_ocr_conserva_pagina_para_revision():
    scan, data = scan_fixture(MIXED, ocr="off")
    assert scan.pages[1].method == "Sin texto"
    assert any(
        row["page"] == 2 and row["field"] == "Lectura" for row in data.observations
    )


def test_pagina_rasterizada_con_ocr_y_exclusion_explicita():
    found = set(ocr_languages())
    if not found & {"spa", "eng"}:
        pytest.skip("La prueba de OCR requiere Tesseract con español o inglés.")
    scan, data = scan_fixture(MIXED, language="spa" if "spa" in found else "eng")
    assert scan.pages[1].method == "OCR Tesseract"
    assert len(data.layers) == 2 and data.tests[0]["value"] == "17"
    report = result(scan, data)
    assert report.payload is None
    assert any(
        issue.code == "MIX-C02" and issue.field == "Coordenadas"
        for issue in report.issues
    )
    for row in data.records:
        if row["code"] == "MIX-C02":
            row["include"] = False
    review = result(scan, data)
    assert review.payload["recognitions"][0]["location"]["lat"] == 36.71465
    assert review.excluded == 1


def test_metros_y_codigo_crs_deben_ser_explicitos():
    assert number("368.420,50") == 368420.5
    assert number("1,234.50") == 1234.5
    assert number("1.234.567") == 1234567
    assert number("140 cm", metric=True) == 1.4
    assert recognized_crs("ETRS89 / UTM zona 30N") == "EPSG:25830"
    assert recognized_crs("UTM huso 30") == ""
    assert recognized_crs("WGS 84 / UTM huso 30") == ""


def test_streamlit_carga_demo_y_produce_json():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert not app.exception
    app.radio[0].set_value("Ejemplo digital").run()
    app.button[0].click().run()
    assert not app.exception
    assert "JSON listo para importar" in app.success[0].value
    assert [metric.value for metric in app.metric] == ["3 / 3", "2", "6", "3"]
    downloads = app.get("download_button")
    assert len(downloads) == 2
    assert not downloads[0].proto.disabled
