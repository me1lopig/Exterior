"""Validación documental y contrato de intercambio de GeoArchivo 1.0."""

from dataclasses import asdict, dataclass
from functools import lru_cache
import math
import re

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

from .fields import (
    KINDS,
    TYPES,
    canonical_kind,
    canonical_type,
    date_iso,
    fold,
    number,
    recognized_crs,
    text,
)
from .pdf_reader import Scan

SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    entity: str
    field: str
    message: str
    page: int | None = None


@dataclass
class Review:
    payload: dict | None
    issues: list[Issue]
    excluded: int
    ready: int
    selected: int

    @property
    def blockers(self) -> int:
        return sum(issue.severity == "Bloqueo" for issue in self.issues)


@lru_cache(maxsize=32)
def _projection(crs_code: str) -> tuple[CRS, Transformer]:
    crs = CRS.from_user_input(crs_code)
    return crs, Transformer.from_crs(crs, "EPSG:4326", always_xy=True)


class Validator:
    def __init__(self, scan: Scan) -> None:
        self.scan = scan
        self.issues: list[Issue] = []
        self.doc_id = f"PDF-{scan.fingerprint[:20]}"

    def issue(
        self, row: dict, entity: str, field: str, message: str, warning: bool = False
    ) -> None:
        p = number(row.get("page"))
        self.issues.append(
            Issue(
                "Revisar" if warning else "Bloqueo",
                text(row.get("code")) or "Sin código",
                entity,
                field,
                message,
                int(p) if p is not None and p.is_integer() else None,
            )
        )

    def source(self, row: dict, entity: str, uncertain: bool = False) -> dict:
        page_value = text(row.get("page"))
        page = number(page_value)
        if page_value and (
            page is None or not page.is_integer() or not 1 <= page <= self.scan.total
        ):
            self.issue(
                row,
                entity,
                "Página",
                f"Usa una página entera entre 1 y {self.scan.total}.",
            )
            page = None
        locator = self.field(row, entity, "locator", "Localizador", 300)
        return {
            "documentId": self.doc_id,
            "page": int(page) if page is not None else None,
            "locator": locator
            or (
                "Localizador pendiente de revisión"
                if page is not None
                else "Alta manual durante la revisión"
            ),
            "reviewStatus": "needs_review"
            if uncertain
            else "verified"
            if row.get("reviewed")
            else "unchecked",
        }

    def field(
        self,
        row: dict,
        entity: str,
        name: str,
        label: str,
        limit: int,
        required: bool = False,
    ) -> str | None:
        value = text(row.get(name))
        if not value:
            if required:
                self.issue(row, entity, label, "Falta este dato obligatorio.")
            return None
        if len(value) > limit:
            self.issue(row, entity, label, f"El texto supera los {limit} caracteres.")
            return None
        return value

    def numeric(
        self,
        row: dict,
        entity: str,
        name: str,
        label: str,
        minimum: float,
        maximum: float,
        *,
        required: bool = False,
        metric: bool = False,
    ) -> float | None:
        raw = text(row.get(name))
        if not raw:
            if required:
                self.issue(row, entity, label, "Falta este dato obligatorio.")
            return None
        result = number(raw, metric=metric)
        if result is None:
            self.issue(
                row, entity, label, "El valor no es un número en el formato admitido."
            )
        elif not minimum <= result <= maximum:
            self.issue(
                row,
                entity,
                label,
                f"El valor debe estar entre {minimum:g} y {maximum:g}.",
            )
        else:
            return result
        return None

    def coords(self, row: dict, default_crs: str) -> dict | None:
        has_crs_conflict = "crs" in text(row.get("conflicts")).split(", ")
        crs_raw = text(row.get("crs")) or ("" if has_crs_conflict else default_crs)
        code = recognized_crs(crs_raw)
        if not code:
            message = (
                "Hay referencias incompatibles para este reconocimiento. Confirma su CRS en la fila."
                if has_crs_conflict
                else "Indica el EPSG de origen en el registro o confirma un CRS común en la revisión."
            )
            self.issue(row, "Reconocimiento", "CRS", message)
            code = ""
        lat = text(row.get("lat"))
        lon = text(row.get("lon"))
        east = text(row.get("east"))
        north = text(row.get("north"))
        if not (lat or lon or east or north):
            self.issue(
                row,
                "Reconocimiento",
                "Coordenadas",
                "Faltan ambas coordenadas del reconocimiento.",
            )
            return None
        if (lat or lon) and (east or north):
            self.issue(
                row,
                "Reconocimiento",
                "Coordenadas",
                "Hay un par geográfico y otro proyectado. Conserva en la ficha el par que corresponda al CRS elegido. La lectura original queda en el informe de revisión.",
            )
            return None
        if lat or lon:
            y = self.numeric(
                row, "Reconocimiento", "lat", "Latitud", -90, 90, required=True
            )
            x = self.numeric(
                row, "Reconocimiento", "lon", "Longitud", -180, 180, required=True
            )
            wants_projected = False
        else:
            y = self.numeric(
                row,
                "Reconocimiento",
                "north",
                "Norte / Y",
                -50_000_000,
                50_000_000,
                required=True,
                metric=True,
            )
            x = self.numeric(
                row,
                "Reconocimiento",
                "east",
                "Este / X",
                -50_000_000,
                50_000_000,
                required=True,
                metric=True,
            )
            wants_projected = True
        if x is None or y is None or not code:
            return None
        try:
            crs, transform = _projection(code)
            if not (crs.is_projected if wants_projected else crs.is_geographic):
                self.issue(
                    row,
                    "Reconocimiento",
                    "CRS",
                    "El CRS no corresponde al tipo de coordenadas introducido.",
                )
                return None
            if wants_projected and any(
                axis.unit_name not in {"metre", "meter"} for axis in crs.axis_info[:2]
            ):
                self.issue(
                    row,
                    "Reconocimiento",
                    "CRS",
                    "Los ejes de este CRS proyectado deben estar en metros.",
                )
                return None
            if not wants_projected and any(
                axis.unit_name != "degree" for axis in crs.axis_info[:2]
            ):
                self.issue(
                    row,
                    "Reconocimiento",
                    "CRS",
                    "La longitud y la latitud deben proceder de un CRS geográfico en grados.",
                )
                return None
            if crs.utm_zone and not (100_000 <= x <= 900_000 and 0 <= y <= 10_000_000):
                self.issue(
                    row,
                    "Reconocimiento",
                    "Coordenadas UTM",
                    "Las magnitudes UTM son incompatibles. Revisa los ejes, las unidades y los separadores decimales.",
                )
                return None
            longitude, latitude = transform.transform(x, y, errcheck=True)
            if (
                not math.isfinite(longitude)
                or not math.isfinite(latitude)
                or not (-90 <= latitude <= 90 and -180 <= longitude <= 180)
            ):
                raise ValueError("Coordenadas fuera de rango")
        except (ValueError, ProjError):
            self.issue(
                row,
                "Reconocimiento",
                "CRS",
                "No se pudo transformar el par de coordenadas a WGS 84. Revisa el EPSG y los valores.",
            )
            return None
        area = crs.area_of_use
        if area:
            within_lon = (
                area.west <= longitude <= area.east
                if area.west <= area.east
                else longitude >= area.west or longitude <= area.east
            )
            if not (within_lon and area.south <= latitude <= area.north):
                self.issue(
                    row,
                    "Reconocimiento",
                    "Coordenadas",
                    "El punto queda fuera del área de uso declarada para el CRS. Comprueba el huso y el datum.",
                    True,
                )
        return {
            "crs": "EPSG:4326",
            "lat": round(latitude, 9),
            "lon": round(longitude, 9),
        }

    def recognition(
        self, row: dict, default_crs: str, prefix: str, synthetic: bool
    ) -> dict:
        entity = "Reconocimiento"
        start = len(self.issues)
        code = self.field(row, entity, "code", "Código", 100, True)
        export_code = f"{prefix}{code}" if code else ""
        if len(export_code) > 100:
            self.issue(
                row,
                entity,
                "Código",
                "El prefijo y el código juntos superan 100 caracteres.",
            )
        typ = canonical_type(text(row.get("type")))
        if typ not in TYPES:
            self.issue(
                row, entity, "Tipo", "Indica sondeo, calicata, cptu, dpsh u otro."
            )
        depth = self.numeric(
            row,
            entity,
            "depth",
            "Profundidad total",
            0.001,
            10_000,
            required=True,
            metric=True,
        )
        location = self.coords(row, default_crs)
        elev = self.numeric(
            row, entity, "elevation", "Cota de boca", -11_000, 10_000, metric=True
        )
        if not text(row.get("elevation")):
            self.issue(
                row, entity, "Cota de boca", "Sin cota de boca registrada.", True
            )
        water = self.numeric(
            row,
            entity,
            "water",
            "Nivel freático",
            0,
            depth if depth is not None else 10_000,
            metric=True,
        )
        if not text(row.get("water")) and typ == "sondeo":
            self.issue(
                row,
                entity,
                "Nivel freático",
                "Sin lectura numérica registrada. Consulta el informe para distinguir ausencia de lectura de ausencia de agua.",
                True,
            )
        when = text(row.get("date"))
        stamp = date_iso(when) if when else None
        if when and stamp is None:
            self.issue(
                row,
                entity,
                "Fecha",
                "Usa una fecha válida en formato AAAA-MM-DD o DD/MM/AAAA.",
            )
        campaign = self.field(row, entity, "campaign", "Campaña", 200)
        unresolved = set(text(row.get("conflicts")).split(", ")) & {
            "campaign",
            "date",
            "elevation",
            "water",
        }
        for field in sorted(unresolved):
            if not text(row.get(field)):
                self.issue(
                    row,
                    entity,
                    "Discrepancia",
                    f"El dato opcional {field} sigue vacío porque la fuente contiene valores distintos.",
                    True,
                )
        if not campaign:
            self.issue(
                row, entity, "Campaña", "Sin nombre de campaña registrado.", True
            )
        if not stamp and not when:
            self.issue(row, entity, "Fecha", "Sin fecha de ejecución registrada.", True)
        uncertain = not row.get("reviewed") and any(
            i.severity == "Revisar" for i in self.issues[start:]
        )
        source = self.source(row, entity, uncertain=uncertain)
        if location:
            location["elevation"] = elev
        src_crs = recognized_crs(text(row.get("crs")) or default_crs)
        notes = f"Coordenadas de origen {src_crs}." if src_crs else None
        return {
            "id": export_code,
            "type": typ,
            "campaign": campaign,
            "date": stamp,
            "location": location,
            "totalDepth": depth,
            "waterDepth": water,
            "origin": "synthetic" if synthetic else "documentary",
            "source": source,
            "notes": notes,
            "layers": [],
            "tests": [],
        }

    def layer(self, row: dict, rec: dict) -> dict:
        entity = "Estrato"
        depth = rec["totalDepth"] if rec["totalDepth"] is not None else 10_000
        start = self.numeric(
            row, entity, "from", "Techo", 0, depth, required=True, metric=True
        )
        end = self.numeric(
            row, entity, "to", "Base", 0, depth, required=True, metric=True
        )
        if start is not None and end is not None and start >= end:
            self.issue(
                row, entity, "Intervalo", "La base debe ser más profunda que el techo."
            )
        name = self.field(row, entity, "lithology", "Litología", 90, True)
        description = self.field(row, entity, "description", "Descripción", 1000)
        return {
            "from": start,
            "to": end,
            "lithology": name,
            "description": description,
            "source": self.source(row, entity),
        }

    def test(self, row: dict, rec: dict) -> dict:
        entity = "Ensayo"
        depth = rec["totalDepth"] if rec["totalDepth"] is not None else 10_000
        identifier = self.field(row, entity, "test_id", "ID ensayo", 100, True)
        method = self.field(row, entity, "method", "Ensayo", 100, True)
        kind = canonical_kind(text(row.get("kind")), method or "")
        if kind not in KINDS:
            self.issue(
                row, entity, "Ámbito", "Indica in_situ, laboratory u observation."
            )
        parameter = self.field(row, entity, "parameter", "Parámetro", 100, True)
        value_text = self.field(row, entity, "value", "Resultado", 300, True)
        if value_text and fold(value_text) in {"-", "–", "—", "n/d", "nd", "sin dato"}:
            self.issue(
                row, entity, "Resultado", "La fuente marca el resultado como ausente."
            )
        numeric = number(value_text)
        value = numeric if numeric is not None else value_text
        unit = self.field(row, entity, "unit", "Unidad original", 40)
        needs_unit = numeric is not None and not unit
        if needs_unit:
            self.issue(
                row,
                entity,
                "Unidad original",
                "Resultado numérico sin unidad explícita. Si es adimensional, anota «adimensional» tras revisarlo.",
                True,
            )
        a = self.numeric(row, entity, "from", "Desde", 0, depth, metric=True)
        b = self.numeric(row, entity, "to", "Hasta", 0, depth, metric=True)
        if b is not None and (a is None or b < a):
            self.issue(
                row,
                entity,
                "Intervalo",
                "El intervalo del ensayo necesita un inicio igual o menor que el final.",
            )
        if a is None and not text(row.get("from")) and kind != "observation":
            self.issue(
                row,
                entity,
                "Profundidad",
                "Sin profundidad de toma o de ensayo registrada.",
                True,
            )
        sample = self.field(row, entity, "sample", "Muestra", 100)
        notes = self.field(row, entity, "notes", "Observaciones", 750)
        return {
            "id": identifier,
            "kind": kind,
            "method": method,
            "parameter": parameter,
            "value": value,
            "unit": unit,
            "from": a,
            "to": b,
            "sampleId": sample,
            "notes": notes,
            "source": self.source(row, entity, needs_unit),
        }


def _in_scope(rows: list[dict], main_fields: tuple[str, ...]) -> tuple[list[dict], int]:
    filled = [row for row in rows if any(text(row.get(name)) for name in main_fields)]
    # Es habitual que las nuevas filas del editor aparezcan con la casilla vacía.
    return [row for row in filled if row.get("include") is not False], sum(
        row.get("include") is False for row in filled
    )


def validate(
    scan: Scan,
    records: list[dict],
    layers: list[dict],
    tests: list[dict],
    *,
    default_crs: str = "",
    prefix: str = "",
    synthetic: bool = False,
) -> Review:
    v = Validator(scan)
    records, skip1 = _in_scope(
        records,
        (
            "code",
            "type",
            "depth",
            "lat",
            "lon",
            "east",
            "north",
            "campaign",
            "evidence",
        ),
    )
    layers, skip2 = _in_scope(
        layers, ("code", "lithology", "from", "to", "description", "evidence")
    )
    tests, skip3 = _in_scope(
        tests, ("code", "method", "value", "parameter", "evidence")
    )
    prefix = prefix.strip()
    if not records:
        v.issue(
            {},
            "Documento",
            "Reconocimientos",
            "Incluye al menos un reconocimiento en el editor para generar el JSON.",
        )
    by_code: dict[str, dict] = {}
    input_rows: dict[str, dict] = {}
    for row in records:
        rec = v.recognition(row, default_crs, prefix, synthetic)
        code = fold(text(row.get("code")))
        if code:
            if code in by_code:
                v.issue(
                    row,
                    "Reconocimiento",
                    "Código",
                    "El código aparece más de una vez entre los reconocimientos incluidos.",
                )
            else:
                by_code[code], input_rows[code] = rec, row
    for rows, entity, prop, convert in (
        (layers, "Estrato", "layers", v.layer),
        (tests, "Ensayo", "tests", v.test),
    ):
        for row in rows:
            code = fold(text(row.get("code")))
            if code not in by_code:
                v.issue(
                    row,
                    entity,
                    "Código",
                    "Vincula la fila a un reconocimiento incluido o descártala de forma explícita.",
                )
                continue
            rec = by_code[code]
            rec[prop].append(convert(row, rec))
    for code, rec in by_code.items():
        row = input_rows[code]
        if not rec["layers"] and rec["type"] in {"sondeo", "calicata"}:
            v.issue(
                row,
                "Reconocimiento",
                "Estratigrafía",
                "Sin estratos incluidos. Comprueba la columna del informe o completa las filas manualmente.",
                True,
            )
        if not rec["tests"]:
            v.issue(
                row,
                "Reconocimiento",
                "Ensayos",
                "Sin resultados de ensayo incluidos.",
                True,
            )
        valid_layers = sorted(
            (
                layer
                for layer in rec["layers"]
                if layer["from"] is not None and layer["to"] is not None
            ),
            key=lambda layer: layer["from"],
        )
        previous = 0.0
        for layer in valid_layers:
            start, end = layer["from"], layer["to"]
            layer_row = {"code": row.get("code"), "page": layer["source"]["page"]}
            if start < previous:
                v.issue(
                    layer_row,
                    "Estrato",
                    "Solape",
                    f"El intervalo {start:g}–{end:g} m solapa un intervalo anterior que termina en {previous:g} m.",
                )
            elif start > previous:
                v.issue(
                    layer_row,
                    "Estrato",
                    "Hueco",
                    f"Sin estrato entre {previous:g} y {start:g} m.",
                    True,
                )
            previous = max(previous, end)
        if (
            valid_layers
            and rec["totalDepth"] is not None
            and previous < rec["totalDepth"]
        ):
            v.issue(
                row,
                "Estrato",
                "Hueco",
                f"Sin estrato entre {previous:g} y {rec['totalDepth']:g} m.",
                True,
            )
        ids = set()
        for result in rec["tests"]:
            ident = fold(result["id"] or "")
            if ident and ident in ids:
                v.issue(
                    {"code": row["code"], "page": result["source"]["page"]},
                    "Ensayo",
                    "ID ensayo",
                    f"Identificador de ensayo repetido: {result['id']}.",
                )
            ids.add(ident)
        rec["layers"].sort(
            key=lambda layer: layer["from"] if layer["from"] is not None else math.inf
        )
    errors = [issue for issue in v.issues if issue.severity == "Bloqueo"]
    bad_codes = {fold(issue.code) for issue in errors}
    ready = sum(code not in bad_codes for code in by_code)
    payload = None
    if not errors:
        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "documents": [
                {
                    "id": v.doc_id,
                    "title": scan.filename[:200],
                    "format": "PDF",
                    "filename": scan.filename[:200],
                    "checksum": scan.fingerprint,
                }
            ],
            "recognitions": list(by_code.values()),
        }
    return Review(payload, v.issues, skip1 + skip2 + skip3, ready, len(records))


def issue_dicts(issues: list[Issue]) -> list[dict]:
    return [asdict(issue) for issue in issues]
