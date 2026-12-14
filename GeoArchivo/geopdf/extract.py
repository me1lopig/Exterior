"""Reglas inspectables para extraer candidatos con evidencia por página."""

from dataclasses import dataclass, field
import re

from .fields import (
    NUMBER,
    canonical_kind,
    canonical_type,
    fold,
    key,
    normalize_code,
    number,
    recognized_crs,
)
from .pdf_reader import Page, Scan

ALIASES = {
    "code": (
        "codigo",
        "codigo reconocimiento",
        "codigo de sondeo",
        "id",
        "id sondeo",
        "reconocimiento",
        "sondeo",
        "calicata",
        "punto",
        "sondeo calicata",
    ),
    "type": ("tipo", "tipo de reconocimiento", "tipo reconocimiento"),
    "campaign": ("campana", "proyecto", "obra", "emplazamiento"),
    "date": (
        "fecha",
        "fecha de ejecucion",
        "fecha de perforacion",
        "fecha de reconocimiento",
    ),
    "crs": (
        "epsg",
        "crs",
        "srs",
        "src",
        "sistema de referencia",
        "sistema de coordenadas",
        "datum",
    ),
    "lat": ("lat", "latitud", "latitude"),
    "lon": ("lon", "long", "longitud", "longitude"),
    "east": ("e", "este", "x", "utm x", "x utm", "coordenada x", "easting"),
    "north": ("n", "norte", "y", "utm y", "y utm", "coordenada y", "northing"),
    "depth": (
        "profundidad total",
        "prof total",
        "profundidad final",
        "profundidad alcanzada",
        "longitud de sondeo",
        "longitud sondeo",
    ),
    "elevation": (
        "cota",
        "cota de boca",
        "cota terreno",
        "cota inicial",
        "z",
        "altitud",
    ),
    "water": (
        "nivel freatico",
        "profundidad nivel freatico",
        "nivel de agua",
        "profundidad agua",
        "nf",
    ),
    "from": (
        "desde",
        "techo",
        "inicio",
        "profundidad desde",
        "profundidad inicial",
        "profundidad techo",
        "z inicial",
    ),
    "to": ("hasta", "base", "fin", "profundidad hasta", "profundidad base", "z final"),
    "lithology": ("litologia", "material", "estrato", "unidad litologica"),
    "description": ("descripcion", "descripcion litologica", "observacion litologica"),
    "test_id": ("id ensayo", "codigo ensayo", "referencia ensayo"),
    "kind": ("ambito", "origen ensayo", "lugar de ensayo"),
    "method": ("ensayo", "tipo de ensayo", "metodo", "procedimiento"),
    "parameter": ("parametro", "magnitud", "variable"),
    "value": ("valor", "resultado", "lectura", "medida"),
    "unit": ("unidad", "unidades", "unidad de medida"),
    "sample": ("muestra", "id muestra", "codigo muestra", "referencia muestra"),
    "notes": ("observaciones", "notas"),
    "test_depth": ("profundidad", "prof", "z ensayo", "profundidad ensayo"),
}
HEADERS = {name: canonical for canonical, names in ALIASES.items() for name in names}
NR = r"(?=[A-Za-z0-9._/-]*\d)[A-Za-z0-9][A-Za-z0-9._/-]{0,42}"
HEADING = re.compile(
    rf"^(?:(?:ficha|registro)\s+(?:de(?:l| la)?\s+))?(sondeo(?:\s+mec[aá]nico)?|calicata|penetr[oó]metro\s+CPTu|CPTu|DPSH)\s*(?:n[.º°o]*\s*|c[oó]digo\s*)?[:#]?\s*({NR})(?=\s|$|:)",
    re.IGNORECASE,
)
BARE_CODE = re.compile(
    r"^(?:S|SC|BH|C|CA|P|CPTU|DPSH)[-_.]?\d[\dA-Z_.-]*$", re.IGNORECASE
)
RANGE = re.compile(
    rf"^({NUMBER})\s*(?:a|[-–—])\s*({NUMBER})\s*(mm|cm|m)?\s*[|:;]?\s+([A-Za-zÁÉÍÓÚÑáéíóúñ].+)$",
    re.IGNORECASE,
)
SPT = re.compile(
    rf"^SPT\s+(?:a\s+|prof(?:undidad)?\.?\s*[:=]?\s*)({NUMBER})\s*m\s*[:;|–-]\s*(N\s*[-_ ]?\s*(?:30|60|SPT)|N)\s*[:=]\s*({NUMBER})\s*(.*)$",
    re.IGNORECASE,
)
STRAT_TITLE = re.compile(
    r"^(?:columna\s+)?(?:estratigrafia|perfil litologico|litologia|descripcion del terreno)(?:\s*[:.]|\s*$)"
)
ID_FIELDS = {
    "type",
    "campaign",
    "date",
    "crs",
    "lat",
    "lon",
    "east",
    "north",
    "depth",
    "elevation",
    "water",
}
LAYER_NAMES = {"from", "to", "lithology", "description"}
TEST_NAMES = {
    "test_id",
    "kind",
    "method",
    "parameter",
    "value",
    "unit",
    "from",
    "to",
    "sample",
    "notes",
    "test_depth",
}
WIDE_RESULTS = {
    "n30": ("SPT", "N30"),
    "n spt": ("SPT", "NSPT"),
    "nspt": ("SPT", "NSPT"),
    "n60": ("SPT", "N60"),
    "ll": ("Atterberg", "LL"),
    "limite liquido": ("Atterberg", "LL"),
    "lp": ("Atterberg", "LP"),
    "limite plastico": ("Atterberg", "LP"),
    "ip": ("Atterberg", "IP"),
    "indice de plasticidad": ("Atterberg", "IP"),
    "humedad natural": ("Humedad natural", "w"),
}


def _heading(line: str) -> tuple[str, str] | None:
    if match := HEADING.match(line.strip()):
        return normalize_code(match[2].rstrip(".")), canonical_type(match[1])
    if BARE_CODE.fullmatch(line.strip()):
        return normalize_code(line), ""
    return None


def _header(cell: str) -> tuple[str, str]:
    normalized = key(cell)
    if normalized in HEADERS:
        return HEADERS[normalized], ""
    match = re.fullmatch(r"(.+) (m|cm|mm|msnm|m s n m)", normalized)
    if match and match[1] in HEADERS:
        return HEADERS[match[1]], match[2]
    return "", ""


def _wide_result(cell: str) -> tuple[str, str, str] | None:
    without_unit = re.sub(r"\s*\([^()]+\)\s*$|\s*\[[^\[\]]+\]\s*$|\s+%\s*$", "", cell)
    if result := WIDE_RESULTS.get(key(without_unit)):
        unit = cell[len(without_unit) :].strip(" []()")
        return *result, unit
    return None


def _wide_layout(row: tuple[str, ...]) -> dict[int, tuple[str, str, str]]:
    if not any(_header(cell)[0] in {"test_depth", "sample", "from"} for cell in row):
        return {}
    return {i: result for i, cell in enumerate(row) if (result := _wide_result(cell))}


def _row_type(fields: set[str]) -> str:
    if (
        "value" in fields
        and "method" in fields
        and ("parameter" in fields or "test_depth" in fields or "test_id" in fields)
    ):
        return "test"
    if {"lithology", "from", "to"} <= fields or {"description", "from", "to"} <= fields:
        return "layer"
    if "code" in fields and (
        fields & {"type", "depth", "test_depth", "east", "north", "lat", "lon"}
    ):
        return "record"
    return ""


def _columns(line: str) -> tuple[str, ...]:
    separator = r"\s*\|\s*" if "|" in line else r"(?:\t+| {2,})"
    return tuple(part.strip() for part in re.split(separator, line.strip().strip("|")))


def _clean(cell: str) -> str:
    return re.sub(r"\s+", " ", cell).strip()


def _identifier(cell: str) -> str:
    cell = _clean(cell)
    return normalize_code(cell) if re.fullmatch(NR, cell) else ""


def _source(page: Page, locator: str, raw: str) -> dict:
    return {
        "page": page.number,
        "locator": locator,
        "evidence": raw[:1500],
        "method_read": page.method,
    }


def _compare(field_name: str, value: str) -> str | float:
    if field_name in {"lat", "lon", "east", "north", "depth", "elevation", "water"}:
        numeric = number(value, metric=field_name not in {"lat", "lon"})
        if numeric is not None:
            return numeric
    if field_name == "crs":
        return recognized_crs(value) or fold(value)
    return fold(value)


@dataclass
class Extraction:
    records: list[dict] = field(default_factory=list)
    layers: list[dict] = field(default_factory=list)
    tests: list[dict] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    default_crs: str = ""


class Collector:
    def __init__(self) -> None:
        self.out = Extraction()
        self.records: dict[str, dict] = {}
        self.fields: dict[tuple[str, str], list[tuple[str, dict]]] = {}
        self.globals: list[tuple[str, dict]] = []
        self.seen: set[tuple] = set()

    def record(self, code: str, fields: dict, source: dict) -> None:
        if not code:
            return
        self.records.setdefault(
            code, {"code": code, "include": True, "reviewed": False, **source}
        )
        for name, value in fields.items():
            if not value:
                continue
            entry = (code, name)
            self.fields.setdefault(entry, []).append((value, source))

    def child(self, kind: str, code: str, values: dict, source: dict) -> None:
        fields = LAYER_NAMES if kind == "layer" else TEST_NAMES
        row = {name: val for name, val in values.items() if name in fields and val}
        if not row:
            return
        row_key = (
            kind,
            source["page"],
            source["locator"],
            code,
            tuple(sorted(row.items())),
        )
        if row_key in self.seen:
            return
        self.seen.add(row_key)
        if kind == "test":
            row.setdefault("from", row.get("test_depth", ""))
            row.pop("test_depth", None)
            row["kind"] = canonical_kind(
                row.get("kind", ""), row.get("method", "")
            ) or row.get("kind", "")
        if code:
            self.record(code, {}, source)
        else:
            self.observe(
                source,
                "Fila sin vínculo",
                "Asigna esta fila al código que corresponda en el PDF.",
            )
        target = self.out.layers if kind == "layer" else self.out.tests
        target.append(
            {**row, "code": code, "include": True, "reviewed": False, **source}
        )

    def observe(self, source: dict, field_name: str, description: str) -> None:
        self.out.observations.append(
            {"field": field_name, "message": description, **source}
        )

    def finish(self) -> Extraction:
        crs_options = {recognized_crs(raw) for raw, _ in self.globals}
        if len(crs_options) == 1:
            self.out.default_crs = next(iter(crs_options))
        elif len(crs_options) > 1:
            for raw, source in self.globals:
                self.observe(
                    source,
                    "CRS",
                    f"El PDF declara referencias distintas. Asigna el CRS a cada reconocimiento. Esta referencia es {raw}.",
                )
        for raw, source in self.globals:
            self.out.evidence.append(
                {
                    "code": "Documento",
                    "field": "crs",
                    "value": raw,
                    "chosen": bool(self.out.default_crs),
                    **source,
                }
            )
        conflicts_by_code: dict[str, list[str]] = {}
        for (code, name), entries in self.fields.items():
            options = {_compare(name, value) for value, _ in entries}
            if len(options) == 1:
                self.records[code][name] = entries[0][0]
            else:
                cited = "; ".join(
                    dict.fromkeys(
                        f"{value} (p. {origin['page']})" for value, origin in entries
                    )
                )
                conflicts_by_code.setdefault(code, []).append(f"{name} | {cited}")
                _, source = entries[0]
                self.observe(
                    source,
                    name,
                    f"{code}: el PDF da valores distintos. El campo queda vacío hasta revisión. {cited}",
                )
            for value, source in entries:
                self.out.evidence.append(
                    {
                        "code": code,
                        "field": name,
                        "value": value,
                        "chosen": len(options) == 1,
                        **source,
                    }
                )
        for code, conflict_lines in conflicts_by_code.items():
            rec = self.records[code]
            rec["evidence"] = (rec["evidence"] + " | " + " | ".join(conflict_lines))[
                :1800
            ]
            rec["conflicts"] = ", ".join(
                line.partition(" | ")[0] for line in conflict_lines
            )
        for index, row in enumerate(self.out.tests, 1):
            if not row.get("test_id"):
                row["test_id"] = f"ENS-P{row['page']}-{index:03d}"
        self.out.records = list(self.records.values())
        return self.out


def _apply_table(
    rows: list[tuple[str, ...]],
    page: Page,
    locator: str,
    context: str,
    collector: Collector,
) -> int:
    columns: list[tuple[str, str]] = []
    table_type = ""
    wide_columns: dict[int, tuple[str, str, str]] = {}
    used = 0
    for index, row in enumerate(rows, 1):
        converted = [_header(cell) for cell in row]
        wide = _wide_layout(row)
        if kind := "wide" if wide else _row_type({name for name, _ in converted}):
            columns, table_type, wide_columns = converted, kind, wide
            continue
        if (
            not columns
            or len(row) != len(columns)
            or not any(cell.strip() for cell in row)
        ):
            continue
        values: dict[str, str] = {}
        for (name, unit), cell in zip(columns, row):
            cell = _clean(cell)
            if name and cell and cell not in {"-", "—", "–"}:
                if (
                    unit
                    and name
                    in {"from", "to", "depth", "test_depth", "elevation", "water"}
                    and number(cell) is not None
                ):
                    cell = f"{cell} {unit}"
                values[name] = cell
        raw = " | ".join(_clean(cell) for cell in row)
        origin = _source(page, f"{locator}, fila {index}", raw)
        code = _identifier(values.get("code", "")) or (
            context if "code" not in values else ""
        )
        if table_type == "record":
            if not code:
                collector.observe(
                    origin,
                    "Código",
                    "Fila del inventario sin código inequívoco. Añádela manualmente si procede.",
                )
                continue
            values["depth"] = values.get("depth") or values.get("test_depth", "")
            if "type" in values:
                values["type"] = canonical_type(values["type"]) or values["type"]
            collector.record(
                code,
                {name: value for name, value in values.items() if name in ID_FIELDS},
                origin,
            )
            used += 1
        elif table_type == "layer" and any(name in values for name in LAYER_NAMES):
            collector.child("layer", code, values, origin)
            used += 1
        elif table_type == "test" and any(
            name in values for name in {"method", "parameter", "value"}
        ):
            collector.child("test", code, values, origin)
            used += 1
        elif table_type == "wide":
            for idx, (method, parameter, unit) in wide_columns.items():
                value = _clean(row[idx])
                if value and value not in {"-", "–", "—"}:
                    result = {
                        **values,
                        "method": method,
                        "parameter": parameter,
                        "unit": unit,
                        "value": value,
                    }
                    collector.child(
                        "test",
                        code,
                        result,
                        {**origin, "locator": f"{origin['locator']} · {parameter}"},
                    )
                    used += 1
    return used


def _form_layout(
    grid: tuple[tuple[str, ...], ...],
) -> tuple[set[tuple[str, str]], list[tuple[int, str, str]]]:
    headings: set[tuple[str, str]] = set()
    pairs = []
    # Una tabla de líneas dibujadas también puede ser una ficha de pares etiqueta/valor.
    for n, row in enumerate(grid, 1):
        if _wide_layout(row) or _row_type({_header(cell)[0] for cell in row}):
            return set(), []
        for i, cell in enumerate(row):
            if result := _heading(cell):
                headings.add(result)
            parts = re.fullmatch(r"\s*([^:=]{1,60})\s*[:=]\s*(.+)", cell, re.DOTALL)
            if parts:
                label, raw = parts.groups()
            elif i + 1 < len(row):
                label, raw = cell, row[i + 1]
            else:
                continue
            name, unit = _header(label)
            if not name or not raw or _header(raw)[0]:
                continue
            if name == "code" and (code := _identifier(raw)):
                headings.add((code, canonical_type(label)))
            if name in ID_FIELDS:
                value = _clean(raw)
                pairs.append(
                    (
                        n,
                        name,
                        f"{value} {unit}"
                        if unit and number(value) is not None
                        else value,
                    )
                )
    return headings, pairs


def _parse_page(page: Page, collector: Collector) -> None:
    for warning in page.warnings:
        collector.observe(_source(page, "Página completa", ""), "Lectura", warning)
    lines = (
        page.context_text if page.context_text is not None else page.text
    ).splitlines()
    forms = [_form_layout(grid) for grid in page.tables]
    discovered_codes = {
        result[0] for line in lines if (result := _heading(line.strip()))
    }
    discovered_codes.update(code for headings, _ in forms for code, _ in headings)
    table_context = next(iter(discovered_codes)) if len(discovered_codes) == 1 else ""
    for i, (grid, (headings, pairs)) in enumerate(zip(page.tables, forms), 1):
        codes = {code for code, _ in headings}
        form_code = (
            next(iter(codes)) if len(codes) == 1 else table_context if not codes else ""
        )
        if form_code and (headings or pairs):
            for code, typ in sorted(headings):
                collector.record(
                    code,
                    {"type": typ},
                    _source(page, f"Ficha tabular {i}", f"{code} {typ}".strip()),
                )
            for row, name, value in pairs:
                collector.record(
                    form_code,
                    {name: value},
                    _source(
                        page,
                        f"Ficha tabular {i}, fila {row}",
                        " | ".join(grid[row - 1]),
                    ),
                )
        elif not _apply_table(
            list(grid), page, f"Tabla {i}", table_context, collector
        ) and any(any(row) for row in grid):
            collector.observe(
                _source(page, f"Tabla {i}", " | ".join(grid[0]) if grid else ""),
                "Tabla no clasificada",
                "Sus encabezados no se reconocieron. Consulta la página y transcribe los datos necesarios.",
            )
    active = table_context if not any(_heading(line.strip()) for line in lines) else ""
    in_stratigraphy = False
    grid_rows: list[tuple[str, ...]] = []
    grid_start = 0

    def flush() -> None:
        if grid_rows:
            _apply_table(
                grid_rows,
                page,
                f"Tabla de texto desde línea {grid_start}",
                active,
                collector,
            )
            grid_rows.clear()

    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        origin = _source(page, f"Línea de texto {n}", line)
        cells = _columns(line)
        if heading := _heading(line):
            flush()
            active, kind = heading
            in_stratigraphy = False
            collector.record(active, {"type": kind}, origin)
            continue
        if len(cells) >= 2 and (
            _row_type({_header(cell)[0] for cell in cells}) or _wide_layout(cells)
        ):
            flush()
            grid_start = n
            grid_rows.append(cells)
            continue
        if (
            grid_rows
            and len(cells) == len(grid_rows[0])
            and not any(re.match(r"^[^:]+:\s", cell) for cell in cells[:1])
        ):
            grid_rows.append(cells)
            continue
        flush()
        if STRAT_TITLE.match(fold(line)):
            in_stratigraphy = True
            continue
        if in_stratigraphy and (match := RANGE.match(line)):
            start, end, unit, material = match.groups()
            collector.child(
                "layer",
                active,
                {
                    "from": f"{start} {unit or 'm'}",
                    "to": f"{end} {unit or 'm'}",
                    "lithology": material.strip(),
                },
                origin,
            )
            continue
        if match := SPT.match(line):
            depth, parameter, value, unit = match.groups()
            collector.child(
                "test",
                active,
                {
                    "method": "SPT",
                    "parameter": parameter,
                    "value": value,
                    "unit": unit.strip(),
                    "from": depth,
                },
                origin,
            )
            continue
        for cell in cells:
            if col := re.fullmatch(r"\s*([^:=]{1,60})\s*[:=]\s*(.+)", cell):
                label, raw = col.groups()
                name, unit = _header(label)
                if name == "crs" and key(label) == "epsg" and raw.isdigit():
                    raw = f"EPSG:{raw}"
                if name == "crs" and not active:
                    collector.globals.append((raw, origin))
                elif name in ID_FIELDS and active:
                    collector.record(
                        active,
                        {
                            name: f"{raw} {unit}"
                            if unit and number(raw) is not None
                            else raw
                        },
                        origin,
                    )
                elif name in {"lat", "lon", "east", "north", "depth"}:
                    collector.observe(
                        origin,
                        name,
                        "Dato sin un encabezado de reconocimiento inequívoco.",
                    )
            elif (
                not active
                and re.match(r"^(?:epsg\s*\d|etrs\s*89|wgs\s*84|utm\s+)", fold(cell))
                and recognized_crs(cell)
            ):
                collector.globals.append((cell, origin))
    flush()


def extract_candidates(scan: Scan) -> Extraction:
    collector = Collector()
    for page in scan.pages:
        _parse_page(page, collector)
    return collector.finish()
