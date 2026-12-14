"""Campos del editor y normalización de la notación documental."""

from datetime import date
import math
import re
import unicodedata

TYPES = ("sondeo", "calicata", "cptu", "dpsh", "otro")
KINDS = ("in_situ", "laboratory", "observation")
COMMON = {
    "include": "Incluir",
    "page": "Página",
    "locator": "Localizador",
    "reviewed": "Revisado",
    "evidence": "Texto fuente y discrepancias",
    "method_read": "Lectura",
    "conflicts": "Campos discrepantes",
}
RECORD_FIELDS = {
    "code": "Código",
    "type": "Tipo",
    "campaign": "Campaña",
    "date": "Fecha",
    "crs": "CRS origen",
    "lat": "Latitud °",
    "lon": "Longitud °",
    "east": "Este / X (m)",
    "north": "Norte / Y (m)",
    "depth": "Prof. total (m)",
    "elevation": "Cota (m)",
    "water": "Nivel freático (m)",
}
LAYER_FIELDS = {
    "code": "Código",
    "from": "Techo (m)",
    "to": "Base (m)",
    "lithology": "Litología",
    "description": "Descripción",
}
TEST_FIELDS = {
    "code": "Código",
    "test_id": "ID ensayo",
    "kind": "Ámbito",
    "method": "Ensayo",
    "parameter": "Parámetro",
    "value": "Resultado",
    "unit": "Unidad original",
    "from": "Desde (m)",
    "to": "Hasta (m)",
    "sample": "Muestra",
    "notes": "Observaciones",
}


def fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return (
        "".join(c for c in value if not unicodedata.combining(c))
        .casefold()
        .replace("ₛ", "s")
        .replace("ₚ", "p")
        .strip()
    )


def key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", fold(value)).strip()


def text(value) -> str:
    if value is None or isinstance(value, float) and not math.isfinite(value):
        return ""
    return str(value).strip()


NUMBER = r"[+\-−]?\d+(?:(?:[.,]\d+)|(?:[ \u00a0]\d{3}(?!\d)))*"


def number(value, metric: bool = False) -> float | None:
    raw = text(value).replace("−", "-")
    if metric and re.search(r"[A-Za-z]\.$", raw):
        raw = raw[:-1]
    unit = ""
    if metric:
        match = re.fullmatch(
            rf"\s*({NUMBER})\s*(mm|cm|m|msnm|m\s*s\.?\s*n\.?\s*m\.?)?\s*",
            raw,
            re.IGNORECASE,
        )
        if not match:
            return None
        raw, unit = match.group(1), (match.group(2) or "").lower()
    if not re.fullmatch(NUMBER, raw):
        return None
    if " " in raw or "\u00a0" in raw:
        raw = raw.replace(" ", "").replace("\u00a0", "")
    if "." in raw and "," in raw:
        decimal = "." if raw.rfind(".") > raw.rfind(",") else ","
        grouping = "," if decimal == "." else "."
        raw = raw.replace(grouping, "").replace(decimal, ".")
    elif raw.count(".") > 1 or raw.count(",") > 1:
        separator = "." if "." in raw else ","
        groups = raw.split(separator)
        if not all(len(group) == 3 for group in groups[1:]):
            return None
        raw = "".join(groups)
    else:
        raw = raw.replace(",", ".")
    try:
        result = float(raw)
        if unit in {"mm", "cm"}:
            result = round(result * {"mm": 0.001, "cm": 0.01}[unit], 10)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def date_iso(value: str) -> str | None:
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat()
        if match := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", value):
            day, month, year = (int(part) for part in match.groups())
            return date(year, month, day).isoformat()
    except ValueError:
        pass
    return None


def canonical_type(value: str) -> str:
    normalized = key(value)
    if normalized in TYPES:
        return normalized
    for token in ("sondeo", "calicata", "cptu", "dpsh"):
        if re.search(rf"\b{token}\b", normalized):
            return token
    if normalized == "cpt u":
        return "cptu"
    return ""


def canonical_kind(value: str, method: str = "") -> str:
    normalized = key(value)
    if normalized in {"in situ", "campo"}:
        return "in_situ"
    if normalized in {"laboratory", "laboratorio", "lab"}:
        return "laboratory"
    if normalized in {"observation", "observacion"}:
        return "observation"
    if normalized:
        return ""
    name = key(method)
    if re.match(r"(?:spt|cptu|dpsh|lefranc|lugeon)\b", name):
        return "in_situ"
    if re.match(
        r"(?:atterberg|limites de atterberg|humedad natural|granulometria|edometro|corte directo|triaxial)\b",
        name,
    ):
        return "laboratory"
    return ""


def normalize_code(value: str) -> str:
    return re.sub(r"\s*[-–—]\s*", "-", text(value)).upper()


def recognized_crs(value: str) -> str:
    name = fold(value)
    if match := re.search(r"\bepsg\s*[:=/]?\s*(\d{4,5})\b", name):
        return f"EPSG:{match[1]}"
    if re.fullmatch(r"\d{4,5}", name):
        return f"EPSG:{name}"
    zone = re.search(r"(?:huso|zona|utm)\s*(\d{1,2})\s*([ns])?\b", name)
    if zone and 1 <= int(zone[1]) <= 60:
        z = int(zone[1])
        if (
            "etrs89" in name.replace(" ", "")
            and z in (28, 29, 30, 31)
            and zone[2] != "s"
        ):
            return f"EPSG:{25800 + z}"
        if re.search(r"wgs\s*84", name):
            if zone[2] is None:
                return ""
            return f"EPSG:{(32700 if zone[2] == 's' else 32600) + z}"
    if "utm" not in name and not zone:
        if re.search(r"\bwgs\s*84\b", name):
            return "EPSG:4326"
        if name == "etrs89":
            return "EPSG:4258"
    return ""
