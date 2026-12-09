# GeoIGME v0.1 — Extractor de cartografía para geotecnia

Prototipo independiente. El mapa usa coordenadas UTM reales, no una captura de un visor Web Mercator. El centro y las dimensiones definen un rectángulo alineado con los ejes. Huso y datum explícitos: ETRS89 29/30/31 y REGCAN95 28. No se convierte ED50 automáticamente.

## Instalación (Python 3.11 o 3.12)

Windows PowerShell, desde el directorio descomprimido:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m streamlit run app.py
```

Linux/macOS: `python3 -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements.txt`, `pytest -q`, `streamlit run app.py`.

Streamlit Community Cloud: subir este directorio a un repositorio, elegir `app.py` y Python 3.11/3.12. Para proyectos de empresa, preferir servidor privado autorizado; no publicar coordenadas confidenciales. No hay almacenamiento persistente ni envío de nombres de obras. Las consultas de cartografía transmiten coordenadas a servicios públicos y requieren autorización explícita en la interfaz.

## Prueba sin conexión

Activar modo Demostración. Ejemplo: EPSG:25830, X=350000, Y=4200000, 2000 x 2000 m. Pulsar Consultar. Se muestran colores, líneas y ortofoto **ficticios**, no datos de campo ni del IGME. Ajustar opacidad y exportar. Los resultados demo quedan marcados. Solo las capas 8, 7 y 0 tienen representación sintética.

## Consulta real

1. Introducir X, Y, datum/huso, anchura, altura. Verificar posición WGS84 mostrada. Elegir PNOA y servicios IGME; GEODE incluye 10 capas. Los catálogos de servicios temáticos se obtienen en vivo. Elegir capas, autorizar la consulta externa y pulsar Consultar.
2. El motor pide PNOA vía WMS GetCapabilities/GetMap y cada capa IGME vía ArcGIS REST export, en el EPSG de entrada. Verifica tamaño, CRS y extensión reportada para las capas IGME; tolera diferencias de redondeo de hasta dos píxeles y representa la extensión real. Si no responde, se muestra aviso, sin inventar información.
3. Ajustar opacidad individual, posición de PNOA, cuadrícula y centro sin volver a descargar. Los ejes están en metros UTM; la flecha señala norte de cuadrícula y la barra representa distancia en la proyección. No es escala de terreno corregida.
4. Leyendas: se recuperan los símbolos oficiales de `/legend`. Se intenta filtrar por los elementos que intersectan el rectángulo (consulta por IDs, lotes y campo de renderer). Cuando el filtro no se puede aplicar de modo inequívoco, se conserva catálogo completo con aviso; no equivale a unidades presentes. Una capa puede tener símbolos en su leyenda aunque no se dibuje a la escala solicitada. No se inventan descripciones. La escala de visualización no aumenta la resolución de origen.
5. Exportación: PNG del plano, PDF con páginas de leyenda (máximo 120 símbolos por capa, indicación si se supera), JSON completo de leyendas consultadas y atributos recuperados, GeoJSON de rectángulo con coordenadas longitud/latitud WGS84 (vértices transformados), imágenes de capas visibles con world file PGW y PRJ para GIS. Los PNG de capas individuales son sin opacidad aplicada; la composición del plano sí incorpora opacidad. Las imágenes no son un producto vectorial. El PDF contiene la fecha de consulta, no la fecha del vuelo PNOA; la fecha exacta de vuelo no se recupera en esta versión.

## Fuentes

- GEODE: https://info.igme.es/cartografiadigital/geologica/Geode.aspx
- ArcGIS REST: https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer
- Leyenda: https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer/legend
- Servicios temáticos: https://mapas.igme.es/gis/rest/services/Cartografia_Tematica
- PNOA: https://pnoa.ign.es/pnoa-imagen/visualizadores-y-servicios-web
- WMS: https://www.ign.es/wms-inspire/pnoa-ma

## Estado y limitaciones

Pruebas computacionales offline con respuestas simuladas; servicios identificados mediante documentación pública. No hay conexión DNS a servicios externos en el entorno de creación y Streamlit no está instalado; no se ha probado arranque real, GetMap, export, query ni descarga de símbolos en vivo. Las versiones de las dependencias del núcleo se probaron en el entorno de creación; la versión Streamlit fijada requiere prueba de instalación. El primer ensayo local con internet es indispensable. Si la exportación de un servicio cacheado no permite dibujar capas individuales o reproyectar, el módulo informa del error (sin fallback a teselas). La cobertura y escalas disponibles dependen del servicio. No se han verificado las condiciones de reutilización masiva; conservar atribución y comprobar licencia antes de distribución o ingestión sistemática. Sin integración con bases internas, sin descarga masiva, sin análisis de distancias ni cálculo geotécnico. Cartografía regional: no sustituye la campaña de reconocimiento ni el criterio profesional.
