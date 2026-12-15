import io
from zipfile import ZipFile

import ezdxf
import fitz
import pytest

from geocad.conversion import (
    RESULT_SCHEMA_VERSION, convert_batch, load_pdfs, result_is_current,
)


def make_pdf(pages=2, with_image=False):
    with fitz.open() as doc:
        for n in range(pages):
            page = doc.new_page(width=595, height=842)
            page.draw_rect(fitz.Rect(55, 55, 205, 290), color=(0, 0, 0))
            page.draw_line(fitz.Point(55, 100), fitz.Point(205, 100))
            page.insert_text((60, 75), f"Registro pagina {n + 1}", fontsize=12)
        return doc.tobytes()


def test_pdf_multisheet_dxf():
    output = convert_batch([("registro.pdf", make_pdf(2))])
    assert output["reports"][0]["archivos_dxf"] == 3
    with ZipFile(io.BytesIO(output["zip_bytes"])) as archive:
        files = archive.namelist()
        assert len([p for p in files if p.endswith('.dxf')]) == 3
        assert sorted(files) == ['1-1.dxf', '1-2.dxf', '1.dxf']
        # Verify that DXF files are readable, editable, and internally consistent.
        for path in files:
            if path.endswith('.dxf'):
                dxf = ezdxf.read(io.StringIO(archive.read(path).decode('utf-8', errors='replace')))
                assert not dxf.audit().errors
                assert len(dxf.modelspace()) > 0


def test_only_combined_dxf():
    output = convert_batch([("registro.pdf", make_pdf(2))], per_page=False)
    with ZipFile(io.BytesIO(output["zip_bytes"])) as archive:
        assert len([p for p in archive.namelist() if p.endswith('.dxf')]) == 1


def test_zip_pdf_input():
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('folder/a.pdf', make_pdf(1))
    output = convert_batch([('files.zip', buffer.getvalue())], per_page=False)
    assert output['reports'][0]['paginas'] == 1


def test_reject_invalid_pdf():
    with pytest.raises(ValueError):
        load_pdfs([('falso.pdf', b'not a PDF')])


def test_reject_empty_zip():
    buffer = io.BytesIO()
    with ZipFile(buffer, 'w') as archive:
        archive.writestr('notes.txt', 'hola')
    with pytest.raises(ValueError):
        load_pdfs([('vacio.zip', buffer.getvalue())])


def test_reject_too_many_pdfs():
    pdf = make_pdf(1)
    with pytest.raises(ValueError):
        load_pdfs([(f'a{i}.pdf', pdf) for i in range(41)])


def test_multiple_pdfs_have_unique_short_names():
    out = convert_batch([('very_long_name_1.pdf', make_pdf(2)),
                         ('very_long_name_2.pdf', make_pdf(1))])
    with ZipFile(io.BytesIO(out['zip_bytes'])) as z:
        assert sorted(z.namelist()) == ['1-1.dxf', '1-2.dxf', '1.dxf', '2-1.dxf', '2.dxf']
        assert out['reports'][0]['dxf'] == '1.dxf'
        assert out['reports'][1]['dxf'] == '2.dxf'


def test_repeated_pdf_still_has_unique_name():
    data = make_pdf(1)
    out = convert_batch([('first.pdf', data), ('second.pdf', data)], per_page=False)
    with ZipFile(io.BytesIO(out['zip_bytes'])) as z:
        assert sorted(z.namelist()) == ['1.dxf', '2.dxf']


def test_new_result_schema_has_dxf_field():
    result = convert_batch([("un_sondeo.pdf", make_pdf(1))], per_page=False)
    assert result["schema_version"] == RESULT_SCHEMA_VERSION
    assert result_is_current(result)
    assert result["reports"][0]["dxf"] == "1.dxf"


def test_old_streamlit_session_result_is_detected():
    old_session = {"zip_bytes": b"old zip", "reports": [
        {"documento": "anterior.pdf", "paginas": 2,
         "archivos_dxf": 3, "avisos": []},
    ]}
    assert not result_is_current(old_session)
    assert not result_is_current(None)
    assert not result_is_current({"schema_version": RESULT_SCHEMA_VERSION, "reports": []})
