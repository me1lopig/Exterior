# MetaGeode / GeoIGME v0.2.1 — Extractor de cartografía para geotecnia

Aplicación Streamlit para consulta geológica, ortofoto PNOA, mapas UTM y documentación. Versión de optimización de arranque y consulta en dos fases; conserva el motor geológico v0.2. Estado: verificada computacionalmente con datos sintéticos y respuestas simuladas; pendiente de contraste en vivo y revisión profesional.

## Instalación

Python 3.11 o 3.12. Desde la carpeta `MetaGeode`:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate; Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m streamlit run app.py
```

Streamlit Community Cloud: repositorio `me1lopig/Exterior`, rama `main`, archivo `MetaGeode/app.py`. No publicar coordenadas confidenciales; para proyectos reales, usar alojamiento privado autorizado. Las consultas transmiten únicamente geometría y parámetros cartográficos a los servidores públicos, previa autorización en la interfaz. No hay almacenamiento persistente de proyectos.

## Uso

1. Introducir coordenadas del centro UTM, huso y datum (ETRS89 29/30/31 o REGCAN95 28), anchura y altura en m. No se convierte ED50 automáticamente.
2. Elegir PNOA, servicios y capas. Por defecto: GEODE recintos (8) y 1200 px, ampliables. Autorizar la consulta y pulsar «Consultar mapa». No se consultan servidores en el arranque con la configuración predeterminada.
   Calcular las leyendas posteriormente con «Calcular / actualizar leyendas», sin descargar de nuevo las imágenes, o activar «Calcular también las leyendas al consultar» para ambas fases. Se muestra la duración de cada fase (sin incluir arranque del hosting).
3. Ajustar opacidad, posición de PNOA, centro y cuadrícula. Los ejes están en metros UTM; norte de cuadrícula y escala gráfica en la proyección.
4. Seleccionar la vista de mapa, leyenda o documentación; solo se ejecuta la vista activa. Se calculan los controles de visibilidad al abrir leyendas o documentación; el PNG de salida se genera al abrir documentación, y PDF/ZIP se preparan bajo petición con las leyendas consultadas.
5. Modo demostración sin internet: X=350000, Y=4200000, EPSG:25830, 2000 x 2000 m. Capa 8: dos polígonos ficticios con ocupaciones del 57,5% y 42,5%; poner la ortofoto opaca por encima debe dejar la leyenda local sin candidatos. Todos los datos demo son ficticios.

## Motor de leyendas v0.2

- `src/legends.py`: consulta de IDs completos, lotes vectoriales GeoJSON WGS84 y transformación al UTM de entrada; geometría recortada con Shapely y precisión numérica de 1 micrómetro. Se descartan contactos exclusivamente de borde para polígonos y contactos puntuales para líneas. Una geometría inválida o respuesta incompleta impide presentar un inventario local como completo.
- Correspondencia oficial preferente por `values` del servicio `/legend`, o por `value` → `label` inequívoco del renderer; se admite `uniqueValue` de varios campos y renderer simple. Otros renderers o códigos no resueltos figuran como no identificados, sin inventar colores ni introducir todo el catálogo. Se detectan símbolos transparentes por renderer/PNG y límites de escala de capa.
- Agrupación por zona, unidad, código de símbolo, descripción y edades; no por color. Unión de recintos de cada unidad para evitar duplicidades internas. Área planimétrica UTM y porcentaje respecto al rectángulo completo, no a la superficie visible. Se informa de cobertura, huecos y exceso de suma de áreas respecto de la unión (no es el área de solape único si hay más de dos clases superpuestas).
- Contraste opcional automático con `/queryLegends` usando extensión, tamaño y `returnVisibleOnly=true`. Si no está disponible, se señala. La respuesta confirma clases, no unidades individuales ni píxeles. Discrepancias se conservan en inventario y se excluyen de la leyenda candidata.
- Imágenes individuales: consulta REST normal en servicio no fusionado; en caché fusionada, exportación `dynamicLayers` si el servicio la admite y, si no, WMS con nombre de capa inequívoco. Nunca se usa deliberadamente una tesela fusionada como capa individual. Validación de extensión y CRS en REST; escala WMS nominal a partir del tamaño de píxel de 0,28 mm. En caso de fallo no se inventa una capa.
- Visibilidad candidata: se alinea el alfa de cada imagen al rectángulo y a la rejilla de descarga; para cada unidad se intersectan centros de píxel con su geometría, el alfa y la transmitancia de las capas superiores (umbral de contribución 1/255). Las líneas y puntos usan huella aproximada de medio píxel diagonal. La opacidad cero o la ocultación total dejan la unidad fuera de la leyenda; el inventario la conserva. Es una comprobación conservadora, no atribución exacta de píxeles de una capa rasterizada. Las tramas, bordes, símbolos desplazados, antialias, solapes dentro de una capa o diferencias en la renderización del servidor pueden producir candidatos incorrectos o no detectar elementos subpíxel. El estado muestra esas limitaciones, no se afirma correspondencia exacta. La rejilla es la de descarga, no la de pantalla o PDF final.
- En modo local, la leyenda PDF no trunca entradas y pagina las descripciones. El catálogo completo se consulta solo si se desactiva el filtro; no representa presencia local y se limita a 120 símbolos en PDF, conservando el JSON. El paquete GIS añade `inventario_geologico.json`, con geometrías UTM, símbolos originales, áreas, estados de visibilidad y QC. Estas geometrías están en EPSG indicado en metadatos, no son GeoJSON RFC7946 de intercambio. El GeoJSON del rectángulo sí usa longitud/latitud WGS84.
- Las funciones de filtrado v0.1 en `src/gis.py` se conservan exclusivamente por compatibilidad y pruebas históricas, no se llaman desde la interfaz v0.2.

## Fuentes

- GEODE: https://info.igme.es/cartografiadigital/geologica/Geode.aspx
- ArcGIS REST: https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer
- Recintos: https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer/8
- WMS: https://mapas.igme.es/gis/services/Cartografia_Geologica/IGME_Geode_50/MapServer/WMSServer
- Leyenda: https://mapas.igme.es/gis/rest/services/Cartografia_Geologica/IGME_Geode_50/MapServer/legend
- ArcGIS queryLegends: https://developers.arcgis.com/rest/services-reference/enterprise/query-legends-map-service/
- PNOA: https://www.ign.es/wms-inspire/pnoa-ma

## Validación y límites

Ver `VALIDACION.txt`. No se ha instalado Streamlit en el entorno de creación ni podido conectar en vivo por DNS; no se ha verificado el despliegue, GetMap, export dinámico, queryLegends ni respuestas vectoriales reales. El catálogo de otras capas temáticas se hereda de v0.1; algunos renderers pueden no estar soportados y deben verificarse servicio a servicio. La fecha es de consulta, no la del vuelo PNOA. No se han comprobado condiciones de reutilización masiva; conservar atribución y comprobar licencia. La escala de visualización no aumenta la precisión original. La cartografía regional y las áreas calculadas no sustituyen una campaña de reconocimiento ni el criterio profesional.
