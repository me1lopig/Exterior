# Geo | Correlaciones N10 v1.0.0

Calculadora de equivalencias SPT N30, Borros y DPSH en suelos cohesivos y no cohesivos. Entrada de una columna editable, pegado, altas/bajas de filas, cálculo automático, avisos por fila, curvas y descargas Excel/CSV. No guarda datos en servidor de forma persistente.

## Ejecutar
Python 3.11 o 3.12 recomendado.

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py
```

Streamlit Community Cloud: repositorio `me1lopig/Exterior`, rama `main`, archivo `N10_N20/app.py`.

## Reconstrucción y límites
`tabla.csv` reproduce Tabla!A6:G55; `motor.py` interpola según Cálculo!J:K y B:G y ajusta por mínimos cuadrados el tramo 51–75 según Tabla!B59:G60. `referencia.json` guarda los 10 casos numéricos cacheados y los coeficientes del Excel, además de su hash. No se requiere Excel para ejecutar. Pruebas: nodos, regresión, coeficientes, interpolación y límites. No se han recalculado las fórmulas en Excel ni validado con ensayos de campo.

Cambios respecto a Excel: cero devuelve seis ceros; N10>100 conserva la entrada y calcula con 100, con aviso; negativos, valores entre 0 y 1, no numéricos y no finitos no se calculan. Se conserva la precisión interna y el redondeo solo afecta a la presentación. Los resultados pueden superar 100; solo se limita la entrada. Se mantienen los datos anómalos 12–13, 20–21, 63. El hueco 25–51 y extrapolación >75 son estimaciones, no medidas. El tipo de penetrómetro N10 y la bibliografía exacta están sin confirmar; no usar como sustituto de ensayos ni criterio profesional. No se atribuye carácter normativo.
