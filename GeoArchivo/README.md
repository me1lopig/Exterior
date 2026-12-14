# GeoArchivo PDF

Aplicación Streamlit para recorrer un informe geotécnico PDF, localizar datos candidatos, revisar su procedencia y exportarlos al visor GeoArchivo. El proyecto incluye dos informes sintéticos reproducibles. Los ensayos se transcriben con su parámetro y sus unidades publicados.

## Ejecutar en Windows

Abre PowerShell en la carpeta `GeoArchivo` del repositorio o en la carpeta `GeoArchivo` descomprimida desde el paquete ZIP. Usa Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

En Linux o macOS, usa `python3 -m venv .venv` y sustituye `.\.venv\Scripts\python.exe` por `.venv/bin/python`. Abre la dirección local que muestra Streamlit. El procesamiento del informe se realiza donde se ejecuta Streamlit. En instalación local, la aplicación lee el documento sin enviarlo a un servicio de OCR externo y mantiene el estado de trabajo en la sesión.

### OCR de páginas escaneadas

Instala Tesseract y el modelo de español `spa`. En Windows añade su carpeta al `PATH` o fija `$env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'` en PowerShell. En Debian o Ubuntu puedes instalar `tesseract-ocr` y `tesseract-ocr-spa`. Verifica tu instalación con `tesseract --list-langs`. En el menú de la aplicación también se puede elegir `eng` o `spa+eng` si están instalados.

El modo **Automático** aplica OCR cuando hay imágenes y muy poco texto original. **OCR en todas las páginas** sirve para un tramo con fichas rasterizadas incrustadas en páginas que también contienen texto. **Solo texto original** funciona sin Tesseract. El límite es 50 MB por PDF y 250 páginas por análisis. Los informes más largos requieren seleccionar tramos. La aplicación conserva el análisis activo, por lo que conviene exportar cada tramo antes de procesar el siguiente.

## Del informe al visor

1. Selecciona **Subir PDF** y pulsa **Analizar PDF**. Los dos ejemplos se pueden abrir desde la misma pantalla.
2. Revisa las pestañas **Reconocimientos**, **Estratos** y **Ensayos**. Añade filas con `+`, completa los campos y vincula los estratos y ensayos al código del reconocimiento. Mantén activada la casilla **Incluir** para las filas que se deban exportar.
3. En **Evidencia** contrasta el texto y las tablas con la página original. La columna **Revisado** registra tu comprobación. En el informe de revisión se guardan las páginas, los localizadores, los valores discrepantes y los datos editados.
4. Corrige los bloqueos o excluye explícitamente las filas que deban quedar fuera. Los avisos de campos opcionales permiten descargar el JSON y quedan reflejados en la revisión.
5. Pulsa **Descargar JSON para GeoArchivo** y luego **Importar datos** en el visor. Si otros estudios reutilizan los códigos `S-01`, `C-01`, etc., puedes añadir un prefijo de campaña antes de exportar. El **Informe de revisión** se puede descargar incluso cuando hay bloqueos.

## Qué busca y cómo controla la calidad

| Información | Extracción y validación |
| --- | --- |
| Reconocimientos | Código, tipo, campaña, fecha, profundidad total, cota de boca y nivel freático si figuran como datos reconocibles. Los campos obligatorios vacíos impiden exportar la ficha. |
| Coordenadas | Latitud y longitud decimal o coordenadas Este/Norte en metros. Se conservan los valores originales en el informe de revisión y se transforma la posición a EPSG:4326. Se exige un CRS explícito o confirmado en el editor. |
| Estratos | Intervalo, litología y descripción. Los huecos se señalan y los solapes o tramos fuera de la profundidad total bloquean la salida. |
| Ensayos | Método, parámetro, valor, unidades, profundidad y muestra si figuran en la fuente. Las tablas con parámetros explícitos de SPT, Atterberg o humedad también se pueden convertir a filas de resultados. |
| Evidencia | Cada registro de salida incluye identificador del documento, página o localizador y estado de revisión. El documento se identifica con su nombre y SHA-256. El informe de revisión guarda evidencia por campo. |

Se leen encabezados de fichas, pares etiqueta/valor y tablas que usan encabezados reconocibles. Los intervalos se expresan en metros y las unidades del resultado de ensayo se conservan. Se aceptan números con coma o punto decimal y miles agrupados cuando la notación permite distinguirlos. La aplicación no deduce la litología de un relleno gráfico ni convierte por sí sola cotas absolutas de estrato en profundidades desde la boca. Introduce manualmente esos datos tras comprobar el PDF. Las coordenadas en grados, minutos y segundos deben transcribirse previamente como grados decimales. Los datos dudosos por OCR, las tablas partidas y los formatos nuevos requieren revisión visual. Esta versión se ha probado con los informes sintéticos incluidos.

## Ejemplos y pruebas

- **Ejemplo digital**. Tres páginas con 2 reconocimientos, 6 estratos y 3 resultados de ensayo. El inventario original está en EPSG:25830. La salida debe ser importable tras transformar las coordenadas.
- **Ejemplo mixto**. La página 2 es una imagen. Con OCR contiene el sondeo `MIX-S01`, 2 estratos y un resultado SPT. La calicata `MIX-C02` carece de coordenadas y profundidad total de forma intencionada. Para probar una exportación parcial, desmarca **Incluir** en esa ficha.
- **Esquema de intercambio**. `ejemplos/esquema-geoarchivo.json` corresponde al modelo v1.0 del visor.

Con el entorno virtual activo, instala las dependencias de desarrollo y ejecuta la suite desde la misma carpeta que `app.py`.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

La prueba de OCR real usa Tesseract si está instalado. Se pueden regenerar los dos informes sintéticos con `python scripts/generar_ejemplos.py`.

## Streamlit Community Cloud

Para una demostración con datos ficticios, selecciona `GeoArchivo/app.py` como archivo principal. Las dependencias Python están en `GeoArchivo/requirements.txt` y las de Tesseract en `GeoArchivo/packages.txt`. Si el gestor de despliegue busca `packages.txt` en la raíz, usa un repositorio dedicado a esta carpeta o una configuración privada equivalente. Para informes internos, ejecuta la aplicación en local o en infraestructura de acceso restringido.
