# Cimentaciones en suelos

Dos aplicaciones independientes de Streamlit comparten interfaz y motor Python. Cada una conserva los valores iniciales y las hipótesis de su HTML de ensayo. Los HTML originales solo se necesitan para las pruebas.

Desde la raíz del repositorio, con Python 3.11 o 3.12, instalar y ejecutar la aplicación elegida.

```bash
python -m pip install -r cimentaciones-suelos/streamlit/requirements.txt
streamlit run cimentaciones-suelos/streamlit/zapatas.py
streamlit run cimentaciones-suelos/streamlit/losas.py --server.port 8502
```

En Streamlit Community Cloud crear dos aplicaciones desde la rama main y elegir como archivo principal la ruta correspondiente de los comandos anteriores. Mantener juntos los módulos Python, requirements.txt y packages.txt. En Linux instalar también las bibliotecas de packages.txt si faltan. Para ejecutar en Windows, WeasyPrint y CairoSVG requieren Pango y Cairo disponibles en el sistema.

## Uso

Modificar las anchuras y los parámetros del terreno. Introducir hasta cinco estratos identificados y consecutivos desde la base. El informe descargable incluye entradas, tablas y advertencias. Al final de cada aplicación se puede descargar el PDF, Word (.docx) o HTML. El PDF y el HTML incluyen las gráficas vectoriales de presiones, Ks y Ksp30. Word conserva las tablas y los textos editables e incorpora las gráficas como imágenes PNG de alta resolución. Las descargas se generan en memoria con los datos del cálculo mostrado.

Zapatas usa la presión por asiento para Ks y compara zapata cuadrada y corrida. Losas usa la presión de servicio para Ks, considera una geometría cuadrada para el asiento y promedia Ksp30 solo en las cuatro primeras anchuras. Consultar las demás hipótesis en cada aplicación.

## Comprobación

Con Node.js en PATH, ejecutar `python cimentaciones-suelos/streamlit/verificar.py`. Se compara cada motor con la función calcular del HTML correspondiente, se prueban cuatro escenarios por aplicación y se comprueba la interfaz con AppTest. Ejecutar solo con los HTML originales de confianza, ya que la prueba ejecuta su código JavaScript.

Estas pruebas comprueban la fidelidad a las réplicas HTML. La validez geotécnica y la equivalencia con los libros Excel requieren revisión independiente.
