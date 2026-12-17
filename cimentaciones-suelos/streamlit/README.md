# 🏗️ Cimentaciones superficiales en suelos

**Zapatas y Losas** son dos aplicaciones de Streamlit para comparar la presión admisible por hundimiento y por asientos en cinco anchos de cimentación. Para cada ancho, la tabla de servicio identifica qué criterio limita la presión. Los resultados se pueden descargar con sus gráficas en **PDF, Word y HTML**.

[Instalación](#instalacion) · [Guía de uso](#uso) · [Informes](#informes) · [Despliegue](#nube) · [Verificación](#pruebas)

> [!IMPORTANT]
> Estas aplicaciones reproducen las hipótesis de las hojas **SUELOS** de los libros originales. Son versiones de ensayo. Antes de utilizar los resultados en un proyecto, revisa el modelo geotécnico, las hipótesis de cálculo y la normativa aplicable.

## 🧭 Elige la aplicación

| Aplicación | Geometría de cálculo | Anchos iniciales B* (m) | Asiento admisible inicial |
|---|---|---|---|
| [Zapatas](zapatas.py) | Cuadrada y corrida | 1,5 · 2 · 2,5 · 3 · 3,5 | 5 cm |
| [Losas](losas.py) | Losa idealizada como cuadrada para el asiento | 10 · 20 · 30 · 35 · 45 | 3,5 cm |

Ambas aplicaciones comparten el [motor de cálculo](motor.py), la [interfaz](interfaz.py) y el [generador de informes](informes.py). Cada una conserva sus propios valores iniciales y criterios de balasto.

<a id="instalacion"></a>

## 🚀 Instalación y arranque local

Utiliza **Python 3.12** para reproducir el entorno de las pruebas locales. Si ya tienes el repositorio, abre una terminal en su raíz y empieza en el segundo paso.

### 1. Descarga el repositorio

```bash
git clone https://github.com/me1lopig/Exterior.git
cd Exterior
```

### 2. Crea y activa un entorno virtual

**Windows · PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux o macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### 3. Instala las dependencias

```bash
python -m pip install -r cimentaciones-suelos/streamlit/requirements.txt
```

Los informes se generan en memoria con ReportLab, svglib, python-docx y resvg-py. Las descargas PDF y Word se preparan antes de mostrar los botones y se reutilizan solo en la sesión actual hasta que cambian los datos. [packages.txt](packages.txt) aporta la fuente DejaVu Sans. Si no está disponible, se usa la fuente incluida con ReportLab.

### 4. Inicia la aplicación elegida

**Zapatas** · [Abrir en el puerto 8501](http://localhost:8501)

```bash
python -m streamlit run cimentaciones-suelos/streamlit/zapatas.py --server.port 8501
```

**Losas** · [Abrir en el puerto 8502](http://localhost:8502)

```bash
python -m streamlit run cimentaciones-suelos/streamlit/losas.py --server.port 8502
```

Para utilizar las dos a la vez, ejecuta cada comando en una terminal distinta con el entorno virtual activado.

<a id="uso"></a>

## 📝 Del terreno al informe

1. **Identifica el trabajo.** Rellena el peticionario, el nombre del trabajo y el expediente.
2. **Define la cimentación.** Introduce la profundidad de la base, los cinco anchos y el asiento admisible. En Zapatas revisa los dos largos empleados en los cálculos de hundimiento y asientos.
3. **Configura el terreno.** Revisa el drenaje, la resistencia al corte, los pesos específicos, el nivel freático, el flujo ascendente, el talud y la sobrecarga.
4. **Introduce los estratos.** Asigna un nombre a cada unidad activa. Puedes introducir hasta cinco capas consecutivas, sin huecos ni solapes, desde la base.
5. **Compara los resultados.** Consulta la columna **Limita**, revisa el espesor modelado y comprueba las gráficas antes de descargar el informe.

> [!TIP]
> El nivel freático se mide desde la superficie. Las profundidades de los estratos se miden desde la base de la cimentación. El primer estrato empieza en **0 m**.

### Unidades de entrada

| Magnitud | Unidad |
|---|---|
| Anchos, largos, profundidades y espesores | m |
| Asiento admisible | cm |
| Cohesión y resistencia al corte sin drenaje | kPa |
| Peso específico | kN/m³ |
| Módulo de deformación E | MPa |
| Rozamiento e inclinación del terreno | ° |
| Coeficiente de Poisson ν | Adimensional, 0 ≤ ν < 0,5 |

## 📊 Cómo interpretar los resultados

La **presión admisible de servicio** es la menor de las presiones calculadas por hundimiento y por asientos. Las gráficas permiten seguir ambas curvas y la presión de servicio en función de B*.

Con los datos iniciales de Zapatas, para una zapata cuadrada de **2 m**, la aplicación calcula 0,166304 MPa por hundimiento y 0,600999 MPa por asientos. La tabla identifica **hundimiento** como criterio limitante y muestra una presión de servicio de **0,166304 MPa**.

| Criterio del cálculo | Zapatas | Losas |
|---|---|---|
| Presión empleada para calcular Ks | Admisible por asientos | Admisible de servicio |
| Conversión a Ksp30 | Ks × B* / 0,30 m | Ks × B* / 0,30 m |
| Presentación del balasto | Por ancho y forma | Por ancho y media de Ksp30 de las cuatro primeras entradas |

Los coeficientes de balasto se expresan en **MN/m³**. El indicador **Espesor > 2B** compara el espesor total introducido con el doble del ancho. Consulta **Hipótesis y limitaciones** para revisar las simplificaciones del modelo elástico, que excluye la consolidación diferida y la plastificación.

<a id="informes"></a>

## 📥 Descarga de informes

Al final de cada aplicación, **Descargar informe** genera el documento con los datos del cálculo mostrado. Los tres formatos incluyen las tablas, las hipótesis y las gráficas de presiones, Ks y Ksp30.

| Formato | Uso | Gráficas |
|---|---|---|
| 📕 **PDF** | Impresión en A4 apaisado | Vectoriales |
| 📘 **Word · DOCX** | Edición del texto y las tablas | Imágenes PNG incrustadas de alta resolución |
| 🌐 **HTML** | Consulta e impresión desde el navegador | SVG integrados |

<a id="nube"></a>

## ☁️ Streamlit Community Cloud

Crea dos aplicaciones en el repositorio `me1lopig/Exterior`, rama `main`. Selecciona la ruta correspondiente en **Main file path**.

| Aplicación | Archivo principal |
|---|---|
| Zapatas | `cimentaciones-suelos/streamlit/zapatas.py` |
| Losas | `cimentaciones-suelos/streamlit/losas.py` |

Conserva [requirements.txt](requirements.txt) y [packages.txt](packages.txt) junto a los módulos Python. Después del despliegue, confirma que aparecen los tres botones. Si falla un formato, la aplicación indica el tipo de error y permite reintentarlo. Los demás formatos siguen disponibles.

<a id="pruebas"></a>

## 🧪 Verificación y alcance

Desde la raíz del repositorio, activa el entorno virtual y comprueba que Node.js esté disponible en el sistema.

```bash
node --version
python cimentaciones-suelos/streamlit/verificar.py
```

[verificar.py](verificar.py) compara cuatro escenarios por aplicación con las réplicas HTML de [Zapatas](../Zapatas_replica_Excel.html) y [Losas](../Losas_replica_Excel.html). También comprueba la interfaz, el rechazo de un asiento nulo, el restablecimiento de los datos y la generación de los informes.

> [!NOTE]
> Node.js solo se necesita para las pruebas. El script ejecuta JavaScript de las dos réplicas HTML, por lo que debes utilizar archivos de confianza.

### Resultados de referencia

| Prueba | Alcance y resultado |
|---|---|
| Excel · Zapatas | Los 50 valores contrastados coinciden dentro de la tolerancia numérica. |
| Excel · Losas | 17 de 25 valores coinciden dentro de la tolerancia. Las ocho diferencias corresponden a anchos de 35 y 45 m, con una desviación relativa máxima del 0,057 %. |
| Descargas locales | Se comprobaron ocho documentos PDF y DOCX con datos iniciales y modificados. Los 300 valores revisados coinciden con la pantalla dentro del redondeo. |

La comparación con Excel utilizó los resultados guardados en la hoja **SUELOS**. Las macros VBA se inspeccionaron sin ejecutarlas. El programa obtiene la presión por asientos mediante proporcionalidad elástica y los libros utilizan **Buscar objetivo**. Las pruebas de equivalencia y descarga se realizaron en local y no acreditan el cumplimiento normativo ni el funcionamiento de un despliegue concreto en la nube.
