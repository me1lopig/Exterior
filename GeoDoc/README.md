# GeoDoc España v0.2.0

Buscador documental geológico y biblioteca de PDF para Python / Streamlit. Integra los alcances v0.1 (localización bibliográfica) y v0.2 (indexación de texto). No requiere una clave de IA ni descargar todo el catálogo nacional.

## Inicio local

Python 3.11 o 3.12 recomendado. En la carpeta que contiene `app.py`:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux / macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

Crear una app desde el repositorio me1lopig/Exterior, rama main, con `GeoDoc/app.py` como punto de entrada. Seleccionar Python 3.12. No se requieren secretos; la clave opcional de OpenAlex se introduce en la interfaz. Las dependencias se encuentran junto al punto de entrada. La configuración de Streamlit en un monorepositorio puede requerir ajustes en la raíz; no se modifica la configuración de las otras aplicaciones.

## Prueba funcional recomendada

1. En Buscar fuentes seleccionar MAGNA, escribir `923` en Hoja MAGNA/zona y buscar. La ficha oficial de Córdoba es https://info.igme.es/cartografiadigital/geologica/Magna50Hoja.aspx?Id=923. Revisar la memoria, sus derechos y descargar/indexar si procede.
2. Seleccionar GEODE y buscar `Z2600` (Guadalquivir). La ficha oficial es https://info.igme.es/cartografiadigital/geologica/geodezona.aspx?Id=Z2600&language=es. Revisar leyendas y referencias disponibles.
3. Buscar `margas azules Guadalquivir` con OpenAlex y Crossref; comprobar títulos, autores y DOI. Añadir los PDF de acceso autorizado manualmente cuando la descarga automática no esté disponible.
4. Buscar en textos por `margas`, revisar páginas PDF, exportar CSV/Excel y guardar la biblioteca ZIP. Cargar la copia ZIP en otra sesión para comprobar la restauración.
5. Los resultados dependen del contenido real y del estado de los servicios. Si una memoria es un escaneo sin texto, la búsqueda no devolverá su contenido; consultar el aviso de páginas con poco texto.

## Fuentes y alcance

| Fuente | Conector | Alcance |
|---|---|---|
| MAGNA | HTML IGME | Código/nombre de hoja y enlaces de memorias que figuren en su ficha |
| GEODE | HTML IGME | Código/nombre de zona, leyendas y referencias PDF |
| OpenAlex | API pública | Metadatos de publicaciones, enlace a texto abierto si existe, clave opcional |
| Crossref | API pública | Referencias y DOI, filtros de año |
| SID, DIGITAL.CSIC, CEDEX, Geogaceta, BGM | Manual | Enlaces al catálogo; descarga y carga local autorizadas |

Documentación de referencia: https://help.openalex.org/api/ ; https://www.crossref.org/documentation/retrieve-metadata/rest-api/ ; https://www.igme.es/datos-y-mapas/sistema-de-informacion-documental/ ; https://info.igme.es/cartografiadigital/geologica/Magna50.aspx ; https://info.igme.es/cartografiadigital/geologica/Geode.aspx .

Las consultas por nombre dependen del HTML público y pueden necesitar adaptación si cambia el portal. MAGNA/GEODE no hacen una búsqueda temática dentro de todos los documentos; se recuperan como máximo 12 fichas por fuente. Las API científicas son internacionales y sus referencias pueden solaparse. Las descargas automáticas solo aceptan enlaces PDF oficiales del IGME, con validación de dominio en cada redirección; otros documentos se incorporan mediante carga manual. No se automatizan SID ni DIGITAL.CSIC porque no se ha verificado un mecanismo de consulta temática público compatible.

## Biblioteca e indexación

PyMuPDF extrae texto por página; fragmentos de 180 palabras con solapamiento de 35; SQLite FTS5 (BM25, normalización de acentos) permite buscar todas/alguna de las palabras o frase. Se conserva el PDF original, SHA-256, fuente, URL, autor, año, licencia si está disponible y página física del PDF. La coincidencia se calcula por fragmento, no por documento completo. Los duplicados exactos se detectan por SHA-256. No hay OCR, interpretación de tablas, búsqueda semántica ni generación de informes mediante IA en esta versión.

Límites: 30 MB y 500 páginas por PDF, 150 MB de originales por biblioteca; sin descargas masivas. La biblioteca está en memoria por sesión (no persistente). El ZIP exportado contiene originales y manifiesto JSON; al restaurarlo se reindexan los PDF y se verifican sus huellas. Una restauración con errores puede dejar documentos ya incorporados; no elimina los anteriores. No se deben cargar documentos confidenciales en una app pública. Revisar condiciones de reutilización, especialmente para uso comercial. No se infieren parámetros geotécnicos de proyecto.

## Arquitectura

```
app.py                  Interfaz Streamlit
geodoc/sources.py       Conectores y descarga limitada
geodoc/library.py       Extracción, SQLite FTS5, copias
requirements.txt        Dependencias de ejecución
requirements-dev.txt    Dependencias de pruebas
.streamlit/config.toml  Configuración Cloud
tests/test_core.py      Pruebas automatizadas
```

## Pruebas

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall -q app.py geodoc
```

Validación en el entorno de creación: 11 pruebas aprobadas (PDF sintéticos generados en memoria, búsqueda y página, duplicados, borrado, copia/restauración, detección de páginas con poco texto, enlaces IGME, dominios y respuestas simuladas de API). Compilación Python correcta. No se pudo ejecutar Streamlit ni probar peticiones HTTPS reales desde el entorno de creación (Streamlit no instalado y sin acceso DNS). Verificar la prueba funcional anterior antes de considerar la versión lista para producción. El despliegue en Streamlit Cloud sigue pendiente.
