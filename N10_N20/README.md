# Geo | Correlaciones N10 v1.2.0

Aplicación Streamlit para correlaciones SPT N30, Borros y DPSH (C/NC). Motor v1.0 y tabla original intactos.

## Ejecutar
Python 3.12 recomendado. Desde N10_N20:

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py
```

Streamlit Community Cloud: `me1lopig/Exterior`, rama `main`, archivo `N10_N20/app.py`.

## Funcionalidades
- Entrada editable, pegado, filas dinámicas. Profundidad primera fila 0 m, incremento 0,10 m configurables; también profundidad manual. Filas vacías conservan el intervalo; profundidades inválidas/repetidas/no crecientes se excluyen del gráfico, no se modifica el cálculo N10.
- Selección de suelo y series, perfiles verticales interactivos, comparación de ensayos, eje X superior, eje Y invertido; triángulos y cuadrados para extrapolaciones y límites.
- Múltiples ensayos por sesión, identificación de obra, JSON descargable y restaurable (sin persistencia de servidor). La sesión conserva datos y ajustes de profundidad, no filtros visuales. Cambiar datos en modo automático puede reiniciar las profundidades manuales anteriores para evitar desalineación.
- Excel y CSV completos por ensayo o conjunto; copia TSV de tabla visible; PNG del perfil activo, PNG comparativo vía cámara Plotly; PDF A4 por ensayo con anexo tabular (hasta 3000 filas por exportación; avisos completos en Excel/CSV); DXF con capas por curva (X golpes, Y -profundidad en metros, unidades mixtas). Personalización GEO/CEMOSA textual, no logo ni manual corporativo oficial.
- Columna Método oculta en cálculo y conservada en exportaciones. Curvas de calibración en metodología.

## Trazabilidad y validación
`tabla.csv`: Tabla!A6:G55; `motor.py`: interpolación de Cálculo!B:G y J:K, extrapolación mediante regresión de 51–75 (Tabla!B59:G60). `referencia.json`: 60 resultados guardados, coeficientes y hash del libro. Cero devuelve seis ceros; >100 se calcula con 100; negativos, 0<N10<1 y no finitos se rechazan. Se conserva precisión interna. No se corrigen anomalías 12–13, 20–21, 63. No se ha recalculado Excel ni contrastado con ensayos de campo; equipo N10 y fuente bibliográfica sin confirmar. Equivalencia numérica no implica validación geotécnica. No usar como sustituto de ensayos o criterio profesional.

`tests/test_motor.py` y `tests/test_perfiles.py`: 8 pruebas, incluidas regresión, nodos, límites, huecos, profundidad manual, sesión y formatos de exportación. El arranque visual de Streamlit Cloud debe verificarse tras desplegar.
