# GeoCorr v2.0.0-beta
Prototipo independiente, organizado por los 12 grupos solicitados. No sustituye aún el GeoCorr original (conserva funcionalidades de proyecto, perfiles, CTE y DOCX que este prototipo no migra). La publicación previa no se modifica con este ZIP.

## Ejecutar (Python 3.11 o 3.12)
`python -m pip install -r requirements.txt`

`streamlit run app.py`

Para Streamlit Community Cloud, subir estos archivos a una carpeta y señalar su `app.py`. No subir el PDF comercial al repositorio.

Pruebas: `python -m pytest -q` (instalar pytest si falta). El motor no tiene dependencias de interfaz. Ver AUDITORIA.md y el catálogo de la app. Ejemplos sintéticos en tests/test_motor.py. No se validan datos reales ni se certifica conformidad normativa.
