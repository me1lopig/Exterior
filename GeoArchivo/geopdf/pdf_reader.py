"""Lectura local, renderizado y OCR de informes PDF, sin persistir el archivo fuente."""

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import os
import shutil
import subprocess
from typing import Callable

import pdfplumber
import pypdfium2 as pdfium
from pdfplumber.utils.exceptions import PdfminerException

MAX_BYTES = 50_000_000
MAX_PAGES_PER_SCAN = 250
OCR_MIN_CHARS = 55


class PDFInputError(ValueError):
    """El PDF no se puede revisar con la configuración solicitada."""


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    method: str
    tables: tuple[tuple[tuple[str, ...], ...], ...] = ()
    warnings: tuple[str, ...] = ()
    context_text: str | None = None


@dataclass(frozen=True)
class Scan:
    filename: str
    fingerprint: str
    total: int
    pages: tuple[Page, ...]


def _check_pdf(data: bytes) -> None:
    if not data or b"%PDF-" not in data[:1024]:
        raise PDFInputError("El archivo no contiene una cabecera PDF válida.")
    if len(data) > MAX_BYTES:
        raise PDFInputError(
            "El PDF supera los 50 MB. Divide el informe en archivos más pequeños."
        )


def pdf_page_count(data: bytes) -> int:
    _check_pdf(data)
    try:
        with pdfplumber.open(BytesIO(data)) as pdf:
            if pdf.doc.encryption:
                raise PDFInputError(
                    "El PDF está protegido. Usa una copia con la protección retirada por quien tenga autorización."
                )
            count = len(pdf.pages)
    except (PdfminerException, OSError, TypeError, ValueError, KeyError) as exc:
        if isinstance(exc, PDFInputError):
            raise
        raise PDFInputError(
            "No se pudo abrir el PDF. Comprueba que se puede abrir sin contraseña."
        ) from exc
    if count < 1:
        raise PDFInputError("El PDF no contiene páginas.")
    return count


def render_page(data: bytes, number: int, max_edge: int = 1700) -> bytes:
    with pdfium.PdfDocument(data) as document:
        with closing(document[number - 1]) as page:
            scale = min(max_edge / max(page.get_size()), 4.0)
            with closing(page.render(scale=scale, optimize_mode="print")) as bitmap:
                with BytesIO() as output:
                    bitmap.to_pil().save(output, format="PNG")
                    return output.getvalue()


def _tesseract() -> str | None:
    return shutil.which(os.environ.get("TESSERACT_CMD", "tesseract"))


def ocr_languages() -> tuple[str, ...]:
    command = _tesseract()
    if not command:
        return ()
    try:
        result = subprocess.run(
            [command, "--list-langs"],
            capture_output=True,
            timeout=5,
            check=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple(
        line.strip() for line in result.stdout.splitlines()[1:] if line.strip()
    )


def _ocr(data: bytes, number: int, language: str) -> str:
    command = _tesseract()
    if not command:
        raise PDFInputError("Tesseract no está disponible en este equipo.")
    output = subprocess.run(
        [
            command,
            "stdin",
            "stdout",
            "-l",
            language,
            "--psm",
            "6",
            "-c",
            "preserve_interword_spaces=1",
        ],
        input=render_page(data, number, max_edge=3200),
        capture_output=True,
        timeout=40,
        check=True,
    )
    return output.stdout.decode("utf-8", errors="replace").strip()


def scan_pdf(
    data: bytes,
    filename: str,
    *,
    start: int = 1,
    end: int | None = None,
    ocr: str = "auto",
    language: str = "spa",
    progress: Callable[[int, int], None] | None = None,
) -> Scan:
    total = pdf_page_count(data)
    end = total if end is None else end
    if not (1 <= start <= end <= total) or end - start + 1 > MAX_PAGES_PER_SCAN:
        raise PDFInputError(
            f"Selecciona un intervalo válido de hasta {MAX_PAGES_PER_SCAN} páginas."
        )
    if ocr not in {"off", "auto", "force"}:
        raise PDFInputError("Modo OCR desconocido.")
    langs = set(ocr_languages()) if ocr != "off" else set()
    available = all(lang in langs for lang in language.split("+"))
    items: list[Page] = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        for number in range(start, end + 1):
            warnings: list[str] = []
            native = pdf.pages[number - 1]
            text = ""
            tables: tuple[tuple[tuple[str, ...], ...], ...] = ()
            context_text = None
            try:
                deduped = native.dedupe_chars()
                text = deduped.extract_text(layout=True, x_tolerance=2).strip()
                if text:
                    try:
                        found = deduped.find_tables()
                        tables = tuple(
                            tuple(
                                tuple((cell or "").strip() for cell in row)
                                for row in table.extract()
                            )
                            for table in found
                        )
                        if found:
                            bounds = [table.bbox for table in found]

                            def outside_grid(obj: dict) -> bool:
                                if obj.get("object_type") != "char":
                                    return True
                                x = (obj["x0"] + obj["x1"]) / 2
                                y = (obj["top"] + obj["bottom"]) / 2
                                return not any(
                                    x0 <= x <= x1 and y0 <= y <= y1
                                    for x0, y0, x1, y1 in bounds
                                )

                            context_text = (
                                deduped.filter(outside_grid)
                                .extract_text(layout=True, x_tolerance=2)
                                .strip()
                            )
                    except Exception:
                        warnings.append(
                            "No se pudieron reconstruir todas las tablas trazadas. Se conserva el texto de la página."
                        )
                        tables = ()
            except Exception:
                warnings.append("La capa de texto de esta página no se pudo leer.")
            has_images = bool(native.images)
            has_content = bool(
                text or has_images or native.lines or native.curves or native.rects
            )
            needs_ocr = ocr == "force" or (
                ocr == "auto"
                and has_images
                and sum(char.isalnum() for char in text) < OCR_MIN_CHARS
            )
            method = "Texto PDF" if text else "Sin texto"
            if needs_ocr:
                if available:
                    try:
                        converted = _ocr(data, number, language)
                        if len(converted.strip()) > 0:
                            text, tables, context_text, method = (
                                converted,
                                (),
                                None,
                                "OCR Tesseract",
                            )
                        else:
                            warnings.append("El OCR no obtuvo texto legible.")
                    except (
                        PDFInputError,
                        OSError,
                        subprocess.SubprocessError,
                        pdfium.PdfiumError,
                    ):
                        warnings.append("No se pudo completar el OCR en esta página.")
                else:
                    warnings.append(
                        f"OCR pendiente. Instala Tesseract y el modelo de idioma {language}."
                    )
            elif has_images and text and ocr == "auto":
                warnings.append(
                    "Página mixta con texto e imágenes. El OCR automático solo se aplica a páginas con poco texto. Si la imagen contiene datos, usa OCR en todas las páginas del tramo."
                )
            if not text and has_content:
                warnings.append(
                    "Página con contenido sin texto legible. Requiere revisión visual."
                )
            if not has_content and not text:
                method = "En blanco"
            items.append(
                Page(number, text, method, tables, tuple(warnings), context_text)
            )
            native.close()
            if progress:
                progress(len(items), end - start + 1)
    return Scan(
        os.path.basename(filename), sha256(data).hexdigest(), total, tuple(items)
    )
