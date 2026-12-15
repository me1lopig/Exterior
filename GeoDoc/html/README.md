# GeoDoc España — HTML 0.2.0

Alternativa a Streamlit, sin alterar la aplicación original. Interfaz adaptable a escritorio y móvil. La biblioteca y la indexación se ejecutan en el navegador; los PDF locales no se envían al servidor auxiliar.

## Apertura directa
Descargar index.html y abrirlo en un navegador moderno. Se necesita conexión a Internet para PDF.js, JSZip, SheetJS y búsquedas. Si el navegador no permite módulos, Web Crypto o peticiones desde file://, usar el servidor local. OpenAlex y Crossref están sujetos a CORS, cuota y autenticación. MAGNA/GEODE en modo estático generan enlaces de fichas por código sin comprobar existencia y ofrecen acceso manual a los catálogos; no presentan esos enlaces como PDF encontrados. GitHub muestra código, no ejecuta la página: para publicación estática, servir el archivo desde un alojamiento HTTPS.

## Modo completo local (sin Streamlit)
Desde la carpeta GeoDoc:
```bash
python -m pip install requests beautifulsoup4
python html/serve.py
```
Abrir http://127.0.0.1:8765. Opcional: `python html/serve.py --port 8080`.
El servidor enlaza exclusivamente en loopback y reutiliza geodoc/sources.py para consultas y descargas IGME y API bibliográficas. No está destinado a exposición pública. No necesita instalar Streamlit.

## Funciones
- Búsqueda OpenAlex/Crossref por tema y año; filtro OA para OpenAlex, clave si procede.
- MAGNA/GEODE por nombre o código y descarga de PDF oficiales en modo servidor, sujetos a estructura del portal y acceso real.
- Carga múltiple PDF, SHA-256, extracción por página, fragmentos de 180 palabras y solapamiento de 35; aviso de páginas con poco texto.
- Búsqueda textual por todas/alguna de las palabras o frase, ordenación heurística (no BM25).
- PDF original y página, CSV, Excel y copia ZIP con manifiesto formato 1 compatible en estructura con Streamlit. Interoperabilidad completa pendiente de comprobar con copias reales.
- Límites de 30 MB/500 páginas por PDF y 150 MB por biblioteca. Datos en memoria; exportar antes de cerrar. Restaurar únicamente copias propias de confianza; una restauración parcial puede conservar documentos ya incorporados.
- Sin OCR, UTM, IA, persistencia corporativa ni automatización de SID.

## Dependencias
PDF.js 4.10.38 (cdnjs, isEvalSupported=false); JSZip 3.10.1 (jsDelivr); SheetJS CE 0.20.3 (CDN oficial). Versiones fijas. Para uso corporativo/confidencial, alojar y auditar dependencias localmente, añadir controles de acceso, comprobar licencias y seguridad y evitar CDNs de terceros.

## Verificación
Comprobación sintáctica JavaScript y pruebas puras de normalización, fragmentos, coincidencias, CSV y construcción de fichas. Sin prueba de navegador real, CORS, módulos CDN ni consultas vivas del IGME en esta entrega. Probar: hoja 923, zona Z2600, búsqueda margas Guadalquivir, añadir PDF con capa de texto, buscar palabra conocida, exportar CSV/Excel y guardar/restaurar ZIP.
