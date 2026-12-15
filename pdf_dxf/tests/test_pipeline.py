import io
import json
import zipfile
from pathlib import Path

import fitz
import pytest

from geocad.pipeline import load_pdfs,process_batch


def pdf_bytes():
    with fitz.open() as doc:
        page=doc.new_page(width=1191.12,height=841.92)
        page.insert_text((140,198),"0,00 m. - 1,00 m. Arcillas marrones.",fontsize=9)
        page.insert_text((140,240),"1,00 m. - 2,00 m. Calizas.",fontsize=9)
        page.draw_rect(fitz.Rect(100,100,350,490),color=(0,0,0))
        return doc.tobytes()


def test_reject_invalid_pdf_and_zip_slip():
    with pytest.raises(ValueError,match="cabecera PDF"):
        load_pdfs([("fake.pdf",b"hello")])
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("../../docs/sondeo.pdf",pdf_bytes())
    # La carga usa solo el basename y nunca extrae rutas del ZIP.
    names=load_pdfs([("input.zip",buf.getvalue())])
    assert names[0][0]=="sondeo.pdf"


def test_generate_both_dxf_reports_and_csv():
    result=process_batch([("Sondeo_CC-S12_demo.pdf",pdf_bytes())])
    assert len(result["reports"])==1
    r=result["reports"][0]
    assert r["interval_count"]==2
    assert r["graphic_dxf_audit_errors"]==0
    assert r["semantic_dxf_audit_errors"]==0
    assert result["zip_bytes"][:2]==b"PK"
    with zipfile.ZipFile(io.BytesIO(result["zip_bytes"])) as z:
        names=z.namelist()
        assert any(x.endswith("_geotecnico.dxf") for x in names)
        assert any(x.endswith("_hoja_01.dxf") for x in names)
        assert any(x.endswith("informe_validacion.pdf") for x in names)
        assert any(x.endswith("intervalos.csv") for x in names)
        assert any(x.endswith("validacion.json") for x in names)
        name=next(x for x in names if x.endswith("_geotecnico.dxf"))
        report_name=next(x for x in names if x.endswith("informe_validacion.pdf"))
        assert z.read(report_name)[:4]==b"%PDF"
