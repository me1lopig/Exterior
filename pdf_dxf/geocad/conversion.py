"""Carga segura de PDF/ZIP y salida exclusivamente CAD (DXF)."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

import ezdxf
import fitz

from .graphics import convert_pdf

MAX_PDFS = 40
MAX_EACH_PDF = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_TOTAL_PAGES = 250
RESULT_SCHEMA_VERSION = 2


def result_is_current(result: object) -> bool:
    """Detecta resultados obsoletos conservados por Streamlit tras un redeploy."""
    if not isinstance(result, dict):
        return False
    reports = result.get("reports")
    return (
        result.get("schema_version") == RESULT_SCHEMA_VERSION
        and isinstance(result.get("zip_bytes"), bytes)
        and isinstance(reports, list)
        and bool(reports)
        and all(isinstance(item, dict) and isinstance(item.get("dxf"), str)
                and item["dxf"].endswith(".dxf") for item in reports)
    )


def load_pdfs(uploads: list[tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """Extrae PDF de cargas directas o ZIP sin extraer rutas del archivo."""
    pdfs: list[tuple[str, bytes]] = []
    total_bytes = 0
    pages_total = 0
    for upload_name, raw in uploads:
        if len(raw) > MAX_TOTAL_BYTES:
            raise ValueError(f"{upload_name}: archivo de entrada demasiado grande")
        name = Path(upload_name).name
        if name.lower().endswith(".pdf"):
            members = [(name, raw)]
        elif name.lower().endswith(".zip"):
            members = []
            try:
                with ZipFile(BytesIO(raw)) as archive:
                    entries = [info for info in archive.infolist()
                               if not info.is_dir() and info.filename.lower().endswith(".pdf")]
                    if len(entries) + len(pdfs) > MAX_PDFS:
                        raise ValueError("El lote supera el maximo de 40 PDF")
                    for entry in entries:
                        if entry.flag_bits & 1:
                            raise ValueError("No se admiten ZIP cifrados")
                        if entry.file_size > MAX_EACH_PDF:
                            raise ValueError(f"{entry.filename}: supera 20 MB")
                        if entry.file_size and entry.file_size / max(1, entry.compress_size) > 200:
                            raise ValueError(f"{entry.filename}: compresion ZIP anomala")
                        total_bytes += entry.file_size
                        if total_bytes > MAX_TOTAL_BYTES:
                            raise ValueError("El lote supera 100 MB descomprimidos")
                        members.append((Path(entry.filename).name, archive.read(entry)))
                    # No volver a sumar el tamano de los PDF extraidos del ZIP.
                    from_zip = True
            except BadZipFile as exc:
                raise ValueError(f"{name}: ZIP no valido") from exc
        else:
            raise ValueError(f"{name}: solo se admiten PDF o ZIP")
        if name.lower().endswith(".pdf"):
            from_zip = False
        for pdf_name, data in members:
            if not data.lstrip()[:1024].startswith(b"%PDF-"):
                raise ValueError(f"{pdf_name}: no es un PDF valido")
            if len(data) > MAX_EACH_PDF:
                raise ValueError(f"{pdf_name}: supera 20 MB")
            if not from_zip:
                total_bytes += len(data)
                if total_bytes > MAX_TOTAL_BYTES:
                    raise ValueError("El lote supera 100 MB")
            try:
                with fitz.open(stream=data, filetype="pdf") as doc:
                    if doc.needs_pass or doc.is_encrypted:
                        raise ValueError(f"{pdf_name}: PDF protegido por contrasena")
                    if len(doc) == 0 or len(doc) > 150:
                        raise ValueError(f"{pdf_name}: numero de paginas fuera de rango")
                    pages_total += len(doc)
                    if pages_total > MAX_TOTAL_PAGES:
                        raise ValueError("El lote supera 250 paginas")
            except ValueError:
                raise
            except Exception as exc:
                raise ValueError(f"{pdf_name}: PDF ilegible ({exc})") from exc
            pdfs.append((pdf_name, data))
            if len(pdfs) > MAX_PDFS:
                raise ValueError("El lote supera 40 PDF")
    if not pdfs:
        raise ValueError("No se encontraron archivos PDF")
    return pdfs


def convert_batch(uploads: list[tuple[str, bytes]], *, per_page: bool = True) -> dict:
    """Devuelve un ZIP con solo DXF y sus recursos PNG vinculados.

    Cada PDF genera un DXF multipagina y, opcionalmente, uno por hoja.
    No realiza reconocimiento geotecnico, OCR ni exportacion DWG.
    """
    pdfs = load_pdfs(uploads)
    reports: list[dict] = []
    with TemporaryDirectory(prefix="pdf_dxf_") as td:
        root = Path(td)
        output = root / "cad"
        output.mkdir()
        assets = {}
        for number, (original_name, content) in enumerate(pdfs, start=1):
            # Un nombre numerico evita rutas largas y colisiones entre PDF.
            pdf_path = root / f"{number}.pdf"
            pdf_path.write_bytes(content)
            with fitz.open(stream=content, filetype="pdf") as doc:
                num_pages = len(doc)
                warnings = []
                for i, page in enumerate(doc, 1):
                    graphics = page.get_drawings(extended=True)
                    curves = sum(1 for path in graphics for part in path.get("items", ())
                                 if part[0] in ("c", "qu"))
                    if curves:
                        warnings.append(f"Hoja {i}: {curves} curvas PDF no convertidas a curvas CAD")
                    if not graphics and not page.get_text().strip():
                        warnings.append(f"Hoja {i}: sin texto ni dibujo vectorial; no se aplica OCR")
            combined = convert_pdf(pdf_path, output, assets, short_prefix=number)
            dxf_pages = [output / f"{number}-{page}.dxf" for page in range(1, num_pages + 1)]
            dxf_files = [combined, *dxf_pages]
            for path in dxf_files:
                try:
                    doc = ezdxf.readfile(path)
                    errors = len(doc.audit().errors)
                except Exception as exc:
                    raise RuntimeError(f"DXF generado no legible: {path.name}: {exc}") from exc
                if errors:
                    raise RuntimeError(f"DXF generado con {errors} errores: {path.name}")
            if not per_page:
                for path in dxf_pages:
                    path.unlink()
            reports.append({"documento": original_name, "dxf": f"{number}.dxf", "paginas": num_pages,
                            "archivos_dxf": 1 + (num_pages if per_page else 0),
                            "avisos": warnings})
        result = BytesIO()
        with ZipFile(result, "w", ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(output.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(output).as_posix())
        return {"schema_version": RESULT_SCHEMA_VERSION, "zip_bytes": result.getvalue(), "reports": reports}
