"""Campos observados de laboratorio disponibles para representar."""
import math

CAMPOS_LABORATORIO = {
    'unidad_geotecnica': ('Unidad', ''), 'uscs': ('USCS', ''),
    'finos_pct': ('Finos', '%'), 'll_pct': ('LL', '%'),
    'lp_pct': ('LP', '%'), 'ip_pct': ('IP', '%'),
    'humedad_pct': ('Humedad', '%'), 'densidad_seca_kn_m3': ('Peso esp. seco', 'kN/m3'),
    'densidad_humeda_kn_m3': ('Peso esp. humedo', 'kN/m3'),
    'rcs_kpa': ('RCS', 'kPa'), 'phi_cd_grados': ('Rozamiento drenado', 'grados'),
    'cohesion_cd_kpa': ('Cohesion drenada', 'kPa'), 'sulfatos_mg_kg': ('Sulfatos', 'mg/kg'),
}
LABORATORIO_PREDETERMINADO = ['unidad_geotecnica', 'uscs', 'ip_pct', 'rcs_kpa']


def texto_laboratorio(registro, seleccion: list[str]) -> str:
    """Formatea solo valores presentes, sin derivar ni extrapolar parametros."""
    partes = []
    for clave in seleccion:
        if clave not in CAMPOS_LABORATORIO:
            continue
        valor = getattr(registro, clave, None)
        if valor is None:
            continue
        if isinstance(valor, str):
            valor = valor.strip()
            if not valor or valor.lower() in ('nan', 'none'):
                continue
        else:
            try:
                numero = float(valor)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(numero):
                continue
            valor = f'{numero:g}'
        nombre, unidad = CAMPOS_LABORATORIO[clave]
        partes.append(f'{nombre}: {valor}' + (f' {unidad}' if unidad else ''))
    return ' | '.join(partes)
