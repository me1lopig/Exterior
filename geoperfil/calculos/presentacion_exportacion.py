"""Composición documental común: papel, escala, resumen y anexos autónomos."""
from __future__ import annotations

import base64
from hashlib import sha256
from html import escape
import json
import math

import pandas as pd

from perfil_geologico.modelos.dominio import opciones_exportacion

PAPELES = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420),
           "A1": (841, 594), "A0": (1189, 841)}


def dimensiones_papel(opciones):
    p = opciones_exportacion(opciones)
    ancho, alto = PAPELES.get(p["papel"], (p["ancho_mm"], p["alto_mm"]))
    mayor, menor = max(ancho, alto), min(ancho, alto)
    return (mayor, menor) if p["orientacion"] == "horizontal" else (menor, mayor)


def escala_barra(extension_m):
    """Longitud legible 1, 2 o 5 por potencia de diez, en metros reales."""
    if not math.isfinite(extension_m) or extension_m <= 0:
        return 0.0
    objetivo = extension_m / 5
    potencia = 10 ** math.floor(math.log10(objetivo))
    return max(n * potencia for n in (1, 2, 5) if n * potencia <= objetivo)


def resumen_geometrico(zonas, unidades):
    """Áreas interpretadas de sección; no son volúmenes ni parámetros de cálculo."""
    nombres = dict(zip(unidades["unidad_id"].astype(str), unidades["nombre"].astype(str)))
    grupos = {}
    from shapely.geometry import Polygon
    for z in zonas:
        coords = z.get("coordenadas", [])
        if len(coords) < 3:
            continue
        pol = Polygon(coords, holes=z.get("huecos", []))
        if not pol.is_valid:
            continue
        uid = str(z.get("unidad_id") or "")
        g = grupos.setdefault(uid, [0, 0.0])
        g[0] += 1
        g[1] += pol.area
    return pd.DataFrame([{"unidad": uid or "Sin asignar",
                          "nombre": nombres.get(uid, uid or "Sin asignar"),
                          "zonas": n, "area_seccion_m2": round(area, 3)}
                         for uid, (n, area) in grupos.items()],
                        columns=["unidad", "nombre", "zonas", "area_seccion_m2"])


def resumen_laboratorio_original(tabla):
    """Estadística descriptiva según clasificación del laboratorio, no la interpretación."""
    from perfil_geologico.calculos.laboratorio import CAMPOS_LABORATORIO
    columnas = ["unidad_origen", "parametro", "unidad_medida", "n", "minimo", "mediana", "media", "maximo"]
    filas = []
    if tabla is None or tabla.empty or "unidad_geotecnica" not in tabla:
        return pd.DataFrame(columns=columnas)
    for unidad, grupo in tabla.groupby("unidad_geotecnica", dropna=False):
        for clave, (nombre, medida) in CAMPOS_LABORATORIO.items():
            if clave not in grupo or clave in ("unidad_geotecnica", "uscs"):
                continue
            valores = pd.to_numeric(grupo[clave], errors="coerce")
            valores = valores[valores.map(lambda x: math.isfinite(x) if pd.notna(x) else False)]
            if not valores.empty:
                filas.append([str(unidad) if pd.notna(unidad) else "Sin clasificar", nombre, medida,
                              len(valores), valores.min(), valores.median(), valores.mean(), valores.max()])
    return pd.DataFrame(filas, columns=columnas)


def resumen_laboratorio_interpretado(tabla, estaciones, zonas):
    """Estadística espacial de registros puntuales; no atribuye parámetros de cálculo."""
    if tabla is None or tabla.empty:
        return resumen_laboratorio_original(None).rename(columns={"unidad_origen":"unidad_interpretada"}), 0
    from shapely.geometry import Point, Polygon
    ubicaciones = {}
    if estaciones is not None and not estaciones.empty:
        ubicaciones = {str(r.reconocimiento):(float(r.pk_m),float(r.cota_m))
                       for r in estaciones.itertuples(index=False) if r.tipo_punto != "terreno"}
    poligonos = []
    for z in zonas:
        uid = str(z.get("unidad_id") or "")
        if uid and len(z.get("coordenadas",[])) >= 3:
            pol = Polygon(z["coordenadas"], holes=z.get("huecos",[]))
            if pol.is_valid:
                poligonos.append((uid,pol))
    asignadas = []
    for fila in tabla.to_dict("records"):
        try:
            pk,cota = ubicaciones[str(fila["reconocimiento"])]
            prof = float(fila["profundidad_m"])
            if not all(map(math.isfinite,(pk,cota,prof))) or prof < 0:
                continue
            coincidencias = [uid for uid,pol in poligonos if pol.contains(Point(pk,cota-prof))]
            if len(coincidencias)==1:
                asignadas.append({**fila,"unidad_geotecnica":coincidencias[0]})
        except (KeyError,ValueError,TypeError):
            continue
    return (resumen_laboratorio_original(pd.DataFrame(asignadas)).rename(columns={"unidad_origen":"unidad_interpretada"}),
            len(tabla)-len(asignadas))


def archivos_documentales(originales, corregidos=None):
    """Empaqueta bytes sin alterar el original y con una huella por archivo."""
    filas = []
    for tipo, libros in (("original", originales), ("corregido", corregidos or {})):
        for nombre, contenido in sorted(libros.items()):
            contenido = bytes(contenido)
            filas.append({"archivo": str(nombre), "tipo": tipo, "bytes": len(contenido),
                          "sha256": sha256(contenido).hexdigest(),
                          "base64": base64.b64encode(contenido).decode("ascii")})
    return pd.DataFrame(filas, columns=["archivo", "tipo", "bytes", "sha256", "base64"])


def recuperar_archivo(registro):
    contenido = base64.b64decode(registro["base64"], validate=True)
    if len(contenido) != int(registro["bytes"]) or sha256(contenido).hexdigest() != registro["sha256"]:
        raise ValueError("El archivo incorporado no coincide con su huella SHA-256.")
    return contenido


def anexos_html(proyecto_json):
    """Tablas filtrables, sin red ni ejecución de datos procedentes del Excel."""
    estado = json.loads(proyecto_json)
    p = estado.get("proyecto", {})
    o = opciones_exportacion(p.get("exportacion"))
    tablas = estado.get("datos", {})
    from perfil_geologico.calculos.leyenda import texto_publico, texto_unidad
    catalogo_visible={str(r.get('unidad_id','')):r.get('nombre','') for k in ('Unidades','Unidades_interpretadas') for r in tablas.get(k,[])}
    esc = lambda x: escape("" if x is None else str(x), quote=True)
    titulo = esc(p.get("nombre", "GeoPerfil 2D"))
    meta = estado.get("meta", {})
    partes = ['<section class="gp-doc"><h1>' + titulo + '</h1>',
              '<p>Perfil geológico-geotécnico · Interpretación basada en los reconocimientos disponibles.</p>',
              '<p>PK y cotas en metros. Las líneas entre reconocimientos son interpretativas.</p>']
    if o["cajetin"]:
        partes.append('<dl>' + ''.join('<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>' for k,v in (
            ("Plano", o["plano"]), ("Revisión", o["revision"]), ("Autor", p.get("autor")),
            ("Localización", p.get("localizacion")), ("Referencia", p.get("sistema_referencia")),
            ("Escalas solicitadas", f'H 1:{p.get("escala_horizontal","")} / V 1:{p.get("escala_vertical","")}'),
            ("Fecha UTC", meta.get("guardado_utc")), ("SHA-256", meta.get("sha256_estado_canonico")),
            ("Observaciones", o["observaciones"])))+'</dl>')
    cabecera = ''.join(partes) + '</section>'
    partes = ['<section class="gp-doc"><h2>Documentación de campaña</h2>']
    def tabla_html(titulo, filas, columnas=None):
        if not filas:
            return '<details><summary>'+esc(titulo)+' (0 registros)</summary><p>Sin datos disponibles.</p></details>'
        cols = columnas or list(dict.fromkeys(k for fila in filas for k in fila))
        cab = ''.join('<th>'+esc(c)+'</th>' for c in cols)
        def visible(c,v):
            if isinstance(v,str):
                if c in ('unidad','unidad_id','unidad_geotecnica','unidad_superior','unidad_inferior'):
                    return texto_unidad(v,catalogo_visible)
                return texto_publico(v)
            return v
        cuerpo = ''.join('<tr>'+''.join('<td>'+esc(visible(c,fila.get(c)))+'</td>' for c in cols)+'</tr>' for fila in filas)
        return ('<details><summary>'+esc(titulo)+f' ({len(filas)} registros)</summary>'
                '<input type="search" class="gp-filtro" placeholder="Filtrar por sondeo, unidad o valor" aria-label="Filtrar tabla">'
                '<div class="gp-scroll"><table><thead><tr>'+cab+'</tr></thead><tbody>'+cuerpo+
                '</tbody></table></div></details>')
    if o["tablas_html"]:
        for clave in ("Estaciones", "Sondeos", "Intervalos", "Ensayos_DPSH", "Lecturas_DPSH", "SPT",
                      "Muestras", "Laboratorio", "Unidades", "Unidades_interpretadas", "Fuentes", "Correcciones", "Elementos_perfil", "Historial_revisiones"):
            if clave in tablas:
                partes.append(tabla_html(clave, tablas[clave]))
    if o["tablas_html"]:
        partes.append('<h3>Fichas individuales de reconocimientos</h3>')
        grupos = {}
        for clave, campo in (("Sondeos","sondeo_id"), ("Intervalos","sondeo_id"),
                             ("Ensayos_DPSH","ensayo_id"), ("Lecturas_DPSH","ensayo_id"),
                             ("SPT","sondeo_id"), ("Muestras","reconocimiento"),
                             ("Laboratorio","reconocimiento"), ("Estaciones","reconocimiento")):
            for registro in tablas.get(clave, []):
                if clave == "Estaciones" and registro.get("tipo_punto") == "terreno":
                    continue
                identificador = str(registro.get(campo) or "")
                if identificador and identificador.upper() != "STA":
                    grupos.setdefault(identificador, {}).setdefault(clave, []).append(registro)
        for identificador, grupos_tabla in sorted(grupos.items()):
            partes.append('<details><summary>'+esc(identificador)+'</summary>')
            for clave, registros in grupos_tabla.items():
                partes.append(tabla_html(clave, registros))
            partes.append('</details>')
    if o["resumen_unidades"]:
        catalogo = tablas.get("Unidades_interpretadas", tablas.get("Unidades", []))
        unidades = pd.DataFrame(catalogo, columns=["unidad_id","nombre","color","orden"])
        resumen = resumen_geometrico(p.get("zonas", []), unidades)
        partes.append(tabla_html("Áreas interpretadas de sección (m²)", resumen.to_dict("records")))
        laboratorio = resumen_laboratorio_original(pd.DataFrame(tablas.get("Laboratorio", [])))
        partes.append('<p>Estadísticas descriptivas de datos medidos por unidad de origen; no son parámetros de proyecto ni una asignación a unidades interpretadas.</p>')
        partes.append(tabla_html("Laboratorio por unidad de origen", laboratorio.to_dict("records")))
        interpretado, omitidas = resumen_laboratorio_interpretado(pd.DataFrame(tablas.get("Laboratorio", [])),
            pd.DataFrame(tablas.get("Estaciones", [])), p.get("zonas", []))
        partes.append(f'<p>Asignación espacial al interior de una única zona interpretada. Registros sin asignación inequívoca: {omitidas}. No son valores de cálculo.</p>')
        partes.append(tabla_html("Laboratorio por unidad interpretada", interpretado.to_dict("records")))
    if o["incidencias"]:
        for clave in ("Reconocimientos_sin_ubicacion", "Avisos_documentales"):
            if clave in tablas:
                partes.append(tabla_html(clave, tablas[clave]))
        sin = sum(not z.get("unidad_id") for z in p.get("zonas", []))
        partes.append(f'<p>Zonas sin unidad asignada: {sin}.</p>')
    partes.append('</section>')
    estilo = '<style>.gp-doc{font:14px Arial,sans-serif;color:#243447;max-width:1450px;margin:20px auto;padding:16px}.gp-doc h1,.gp-doc h2{color:#163451}.gp-doc dl{display:grid;grid-template-columns:145px 1fr;gap:6px;overflow-wrap:anywhere}.gp-doc dt{font-weight:bold}.gp-doc dd{margin:0}.gp-doc details{border:1px solid #d6dfe6;margin:8px 0;padding:10px;border-radius:6px}.gp-doc summary{cursor:pointer;font-weight:bold}.gp-filtro{margin:10px 0;padding:7px;min-width:230px}.gp-scroll{overflow:auto;max-height:520px}.gp-doc table{border-collapse:collapse;font-size:12px;width:100%}.gp-doc th,.gp-doc td{border:1px solid #dce3e9;padding:5px;text-align:left;overflow-wrap:anywhere}.gp-doc th{background:#e8eef3;position:sticky;top:0}.gp-doc tr:nth-child(even){background:#f7f9fa}@media print{.gp-filtro{display:none}.gp-scroll{max-height:none;overflow:visible}}</style>'
    script = """<script>document.querySelectorAll('.gp-filtro').forEach(function(f){f.addEventListener('input',function(){var q=f.value.toLowerCase();f.parentNode.querySelectorAll('tbody tr').forEach(function(r){r.hidden=!r.textContent.toLowerCase().includes(q);});});});</script>"""
    return estilo + cabecera, ''.join(partes) + script
