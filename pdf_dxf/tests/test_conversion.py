import io
from zipfile import ZipFile

import ezdxf
import fitz
import pytest

from geocad.conversion import convert_batch, load_pdfs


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
        assert any(p.endswith('_todas_las_hojas.dxf') for p in files)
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
