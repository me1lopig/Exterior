# GeoCorr v2.1.0-beta

Aplicación Streamlit de correlaciones geotécnicas. Conserva los 37 métodos del motor v2.0 y sus 12 grupos de formulaciones; incorpora gestión de campañas, perfiles y reportes. No sustituye aún la versión de `main`: la migración integral de las tablas CTE y la validación con ensayos reales siguen pendientes.

## Ejecutar (Python 3.11 o 3.12)

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

Streamlit Community Cloud: repositorio `me1lopig/Exterior`, rama `geocorr-v2-beta`, archivo `Correlaciones/v2/app.py`.

## Uso

1. Datos de campaña: seleccione un ensayo y descargue su plantilla Excel o CSV. La hoja `datos` contiene las cabeceras; `diccionario` describe variables, unidades y opciones. Complete valores, no fórmulas. Se admite CSV UTF-8 (separadores coma, punto y coma o tabulador), texto tabulado pegado con cabeceras y JSON de campaña o trazabilidad. Los valores numéricos admiten coma o punto decimal, sin separadores de miles. Use los nombres y unidades exactos de la plantilla.
2. Identifique cada registro mediante un ID único en toda la campaña, proyecto y sondeo. Profundidad en metros, positiva hacia abajo; se puede omitir si no procede. Unidad geotécnica y observaciones son opcionales. Se conservan ensayos diferentes en una campaña, sin combinar implícitamente sus valores.
3. Revise las incidencias y pulse Guardar cambios o Confirmar importación. Las modificaciones guardadas invalidan resultados anteriores. Puede añadir o reemplazar una campaña; descargue el JSON para conservarla antes de cerrar la sesión. No existe almacenamiento persistente en servidor.
4. Cálculo por lotes: filtre proyectos, sondeos y grupos. Seleccione métodos compatibles y confirme unidades, calidad e hipótesis. Las variables ausentes o inválidas bloquean los métodos afectados. No se encadenan estimaciones ni se convierten unidades automáticamente.
5. Resultados y perfiles: consulte los resultados por registro y compare parámetros de igual significado y unidad. Los perfiles son puntos sin interpolación, separados por proyecto, sondeo, unidad geotécnica y método. Exporte CSV, JSON con huella de cálculo o DOCX (hasta 3000 evaluaciones). El informe contiene las entradas y fuentes; no incluye gráficos. El modo manual anterior se conserva.

`ejemplo_sintetico.csv` es una campaña ficticia SPT de tres registros. Seleccione SPT-E para reproducir los módulos 12.159, 20.265 y 12.665625 MPa (estimaciones condicionadas).

## Control y límites

- Máximo 5000 registros, archivos 10 MB y 30000 evaluaciones por cálculo. No se admiten XLS, XLSM ni fórmulas Excel. Los archivos con cabeceras no reconocidas se rechazan para evitar pérdidas silenciosas.
- Los datos de entrada se conservan en memoria en la sesión. El JSON es el respaldo canónico; el CSV aplica protección frente a fórmulas de hoja de cálculo en campos de texto.
- `Válido (algebraico)` solo significa que se superan los controles de la relación definitoria; `Condicionado` exige validación local; `No aplicable` no emite valor. No hay adopción automática ni certificación de uso profesional.
- Las referencias bibliográficas y formulaciones del motor previo se conservan. Consulte `AUDITORIA.md`. No se ha repetido una auditoría exhaustiva de fuentes originales.

## Pruebas

```bash
python -m pip install pytest
python -m pytest -q
```

162 pruebas superadas (125 del motor y 37 nuevas de gestión e informe). Se verificó la generación de un DOCX sintético y su representación en dos páginas. No se pudo instalar Streamlit en el entorno de verificación, por lo que queda pendiente el ensayo interactivo de interfaz y despliegue. No hay validación de campo. Las dependencias nuevas se probaron en el entorno local, salvo Streamlit.
