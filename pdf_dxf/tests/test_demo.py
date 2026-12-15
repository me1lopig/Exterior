from ejemplos.generar_demo import crear_pdf_demo
from geocad.pipeline import process_batch


def test_demo_synthetic_is_convertible():
    pdf = crear_pdf_demo()
    assert pdf.startswith(b"%PDF")
    result = process_batch([("Sondeo_DEMO-S01.pdf", pdf)])
    assert result["reports"][0]["interval_count"] == 3
    assert result["reports"][0]["graphic_dxf_audit_errors"] == 0
    assert result["reports"][0]["semantic_dxf_audit_errors"] == 0
