# SondeosCAD v2 · PDF a DXF gráfico y geotécnico

Aplicación **Python + Streamlit** que parte del conversor vectorial original `pdf_sondeos_a_dxf.py` y añade extracción de litología, construcción de una columna DXF vertical e informe PDF de validación.

**Estado:** prototipo con pruebas automáticas, pendiente de contraste gráfico y geotécnico por un especialista. Los resultados no constituyen validación para proyecto.

## Inicio rápido (Windows / Linux / macOS)

Se recomienda Python 3.11 o 3.12.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Abre la dirección local indicada por Streamlit (normalmente http://localhost:8501), carga un PDF o un ZIP y pulsa **Convertir y validar**.

Para probar sin datos reales, descarga el PDF de ejemplo **sintético** desde la interfaz, y vuelve a cargarlo para convertirlo. Los PDF originales del usuario NO se incluyen en el repositorio público.

### Pruebas automatizadas

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Resultado (descarga ZIP)

Para cada PDF de entrada, la app genera:

- **DXF gráfico** con todas las páginas alineadas horizontalmente en modelspace, y un **DXF por hoja**. Preserva líneas, rectángulos, rellenos y textos editables; conserva imágenes como PNG enlazadas, no incrustadas.
- **DXF geotécnico** independiente con columna a escala vertical (mm/m configurable) y tabla de intervalos. Los `LWPOLYLINE` de cada intervalo llevan `XDATA` con sus profundidades y descripción de origen.
- **intervalos.csv** separado por `;` con descripción litológica, profundidades, páginas fuente y método de extracción.
- **validacion.json**: incidencias, SHA256, páginas, detalle de intervalos y diagnóstico por página.
- **informe_validacion.pdf**: comprobaciones automáticas y limitaciones, imprimible en A4.

Además produce `intervalos_todos.csv`, `resumen_validacion.json` y `configuracion.json` para todo el lote.

## Metodología

**Conversión gráfica.** Se conserva el núcleo del primer conversor en `geocad/graphics.py`; extrae las instrucciones vectoriales/textos del PDF mediante PyMuPDF y dibuja DXF con ezdxf. Conservar siempre la carpeta `imagenes/` respecto a los DXF; cambiar rutas rompe los enlaces de raster. Las páginas A3 usan unidades mm y origen CAD en esquina inferior izquierda. En DXF combinado cada hoja está desplazada horizontalmente con una separación de 20 mm. Los textos pueden cambiar de tamaño/apariencia en el CAD si no está instalada la fuente original o una compatible. Los elementos curvos Bézier no están implementados; se informa su recuento por página.

**Extracción geotécnica.** Utiliza una ventana de búsqueda configurable (fracciones de la página) y reconoce expresiones `inicio m. - final m.` dentro de bloques textuales. Se deduplican intervalos coincidentes entre hojas conservando el texto más extenso y las páginas de origen. No se infieren cotas ni valores ausentes. La descripción se mantiene de forma íntegra en el CSV/JSON. Las categorías `caliza`, `marga`, `arcilla`, etc. solo determinan colores orientativos y **no sustituyen** la identificación geológica.

**Validación.** Verifica integridad de archivos PDF, profundidad creciente, huecos > tolerancia, solapes, texto digital, presencia de vectores, segmentos de curva no reconstruidos y auditoría de los DXF. Un DXF que supera `ezdxf.audit()` puede tener diferencias gráficas respecto al PDF. La comparación visual en BricsCAD/AutoCAD es una tarea de validación pendiente.

## Limitaciones conocidas

1. El reconocedor está adaptado a la familia concreta de registros adjuntos. Para plantillas distintas es necesario ajustar el área de litología, o diseñar un detector automático de columnas.
2. No hay OCR ni procesamiento de PDF escaneados. No se extraen SPT, RQD, NF, coordenadas, ensayos u otros datos de tablas; la columna únicamente representa **intervalos litológicos explícitos**.
3. La salida CAD geotécnica tiene profundidades correctas a escala vertical pero no constituye topografía ni georreferenciación.
4. DXF es editable, pero el texto largo se conserva en XDATA/CSV y no siempre se imprime íntegro dentro del dibujo; tabla lateral abreviada para evitar solapes.
5. Las licencias deben revisarse antes de distribución: PyMuPDF dispone de licencia AGPL/comercial; ezdxf es MIT. El despliegue local es recomendable si los PDF contienen información confidencial.
6. No se ha validado la apertura de los DXF en instalaciones de AutoCAD/BricsCAD; usar el informe como apoyo, no como garantía de equivalencia visual.

## Estructura

```text
app.py                    UI Streamlit
geocad/graphics.py        Conversor original reutilizado, DXF grafico
geocad/geotech.py         Extraccion de estratos explicitos
geocad/semantic.py        DXF de columna litologica a escala
geocad/validation.py      Controles y diagnosticos
geocad/reporting.py       Informe PDF A4
geocad/pipeline.py        Ingestion segura, ZIP y exportaciones
tests/                    Pruebas unitarias e integracion
ejemplos/generar_demo.py  Generador de PDF SINTETICO sin datos de proyectos
.streamlit/config.toml    Tema y limites de subida
```

## Seguridad

Los archivos se procesan en un directorio temporal aislado. No se extraen rutas arbitrarias de ZIP; se comprueban tipo real de PDF, tamaños y razón de compresión, con máximo de 40 documentos, 20 MB/PDF y 100 MB descomprimidos por lote. No se envían los PDF a servicios de terceros desde el código. En Streamlit Cloud, los documentos sí se transferirían al servidor: para uso interno confidencial preferir ejecución local o despliegue privado.

### Inicio facilitado para Windows

También puedes hacer doble clic en `iniciar_windows.bat`: crea el entorno virtual, instala las dependencias y arranca la aplicación. Necesita Python con `py` disponible y conexión a Internet para la primera instalación.

## Publicación en Streamlit Community Cloud

La aplicación está en la subcarpeta `pdf_dxf/` de un repositorio que contiene otras aplicaciones. En **share.streamlit.io** elige:

- **Repositorio:** `me1lopig/Exterior`
- **Rama:** `main`
- **Main file path / Archivo principal:** `pdf_dxf/app.py`
- **Python:** 3.11 (seleccionar al crear la aplicación en *Advanced settings*)

Las dependencias se instalan desde `pdf_dxf/requirements.txt`, situado junto al archivo principal. El tema y los límites están en `pdf_dxf/.streamlit/config.toml` (configuración específica de la app). No hacen falta paquetes del sistema operativo ni secretos.

Para replicar el funcionamiento local desde la raíz de `Exterior`, ejecuta `streamlit run pdf_dxf/app.py`; si ejecutas desde la propia subcarpeta `pdf_dxf`, usa `streamlit run app.py`. Cloud utiliza como directorio de trabajo la raíz de `Exterior`, por lo que todas las rutas del código deben ser independientes del directorio de trabajo.

**Privacidad:** el repositorio es público y por eso no se han publicado los PDF originales ni DXF derivados de proyectos reales. Los PDF que subas a una instancia pública de Community Cloud llegan al servidor del despliegue. Si se emplean documentos confidenciales, utiliza preferentemente un servidor privado o una ejecución local.

**Verificación:** ejecutar `python -m pytest -q` en el directorio `pdf_dxf`, tras instalar dependencias de desarrollo. La auditoría DXF automatizada no reemplaza la comprobación visual en AutoCAD/BricsCAD.
