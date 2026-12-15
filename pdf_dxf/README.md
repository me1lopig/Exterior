# PDF a CAD (DXF) — Streamlit

Aplicación simplificada para convertir **PDF vectoriales** a **DXF R2013 editables** con Python. No extrae información geotécnica ni genera columnas estratigráficas, archivos JSON/CSV ni informes. No convierte directamente a DWG.

## Qué hace

1. Carga uno o varios archivos PDF, o un ZIP que los contenga.
2. Convierte texto y dibujo vectorial de cada PDF a entidades CAD mediante PyMuPDF y ezdxf.
3. Genera un DXF con todas las páginas alineadas horizontalmente; opcionalmente, también un DXF por página. Los nombres se reducen a lo mínimo: `1.dxf` = primer PDF completo, `1-1.dxf` = su primera página, `2.dxf` = segundo PDF completo, etc.
4. Conserva las imágenes como `i1.png`, `i2.png`, etc., vinculadas desde los DXF mediante nombres relativos cortos en el mismo directorio.
5. Descarga todos los resultados en `cad.zip`. Audita internamente los DXF antes de entregarlos. La tabla de la interfaz indica qué nombre numérico corresponde a cada PDF original.

**Limitaciones:** No aplica OCR a escaneos. No reconstruye curvas Bézier; puede haber diferencias visuales de texto, tramas o fuentes frente al PDF. Los DXF contienen geometría gráfica, no objetos geotécnicos semánticos. La aplicación no garantiza equivalencia gráfica exacta y aún requiere comprobación en AutoCAD/BricsCAD.

## Ejecutar en Windows / Linux / macOS

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

En Windows puedes usar `iniciar_windows.bat`.

## Publicar en Streamlit Community Cloud

- Repositorio: `me1lopig/Exterior`
- Rama: `main`
- Archivo principal: `pdf_dxf/app.py`
- Python: `3.11`

Las dependencias están en `pdf_dxf/requirements.txt`, junto a la app. No hacen falta paquetes del sistema operativo ni secretos.

## Archivos

```text
pdf_dxf/
  app.py                  Interfaz Streamlit
  geocad/
    graphics.py           Conversión PDF vectorial a DXF
    conversion.py         Ingesta PDF/ZIP, empaquetado y comprobación CAD
  tests/
    test_conversion.py    Pruebas automáticas de la conversión
  requirements.txt
  requirements-dev.txt
  .streamlit/config.toml
  iniciar_windows.bat
  README.md
```

Para ejecutar pruebas:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Privacidad y licencias

Los archivos originales se procesan en un directorio temporal, sin guardarlos en el repositorio. Una aplicación desplegada en Streamlit Community Cloud recibe los PDF que se cargan: no subas información sensible a un alojamiento no autorizado.

PyMuPDF tiene licencia AGPL/comercial: revisa las condiciones para uso o distribución profesional. ezdxf tiene licencia MIT.

## Alcance técnico

- Hasta 40 PDF, 20 MB cada uno, 100 MB descomprimidos y 250 páginas por lote.
- Archivos DXF en milímetros; cada página colocada a su tamaño físico PDF.
- PDF de entrada no cifrados y preferiblemente vectoriales.
- No se incluyen PDF sintéticos ni documentos reales de proyectos.
