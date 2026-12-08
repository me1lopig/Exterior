# 🌍 Exterior — Suite de herramientas de cálculo geotécnico

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-Apps-FF4B4B?logo=streamlit&logoColor=white)
![Geotecnia](https://img.shields.io/badge/Ingenier%C3%ADa-Geot%C3%A9cnica-8B5A2B)
![Licencia](https://img.shields.io/badge/Licencia-GNU_GPL_v3-6B7280)
[![GeoPerfil](https://github.com/me1lopig/Exterior/actions/workflows/geoperfil-tests.yml/badge.svg?branch=main)](https://github.com/me1lopig/Exterior/actions/workflows/geoperfil-tests.yml)
[![Micropilotes](https://github.com/me1lopig/Exterior/actions/workflows/micropilotes.yml/badge.svg?branch=main)](https://github.com/me1lopig/Exterior/actions/workflows/micropilotes.yml)
[![ZapatasCTE](https://github.com/me1lopig/Exterior/actions/workflows/tests-zapatascte.yml/badge.svg?branch=main)](https://github.com/me1lopig/Exterior/actions/workflows/tests-zapatascte.yml)

Repositorio que reúne un conjunto de **aplicaciones Streamlit de ingeniería geotécnica**: cimentaciones superficiales y profundas, asientos, estabilidad de taludes, caracterización del terreno y perfiles geológicos. Cada carpeta es una aplicación **independiente**, con su propio `requirements.txt`, su documentación y, en la mayoría de los casos, su batería de pruebas automatizadas.

> [!WARNING]
> Las herramientas son **de apoyo al cálculo**. No sustituyen el estudio geotécnico, la revisión de un técnico competente ni las comprobaciones exigidas por la normativa aplicable a cada proyecto.

---

## 📑 Índice

- [🗂️ Catálogo de aplicaciones](#️-catálogo-de-aplicaciones)
  - [🏗️ Cimentaciones superficiales y asientos](#️-cimentaciones-superficiales-y-asientos)
  - [🔩 Cimentaciones profundas y mejora del terreno](#-cimentaciones-profundas-y-mejora-del-terreno)
  - [⛰️ Estabilidad de taludes](#️-estabilidad-de-taludes)
  - [🧪 Caracterización del terreno y ensayos](#-caracterización-del-terreno-y-ensayos)
  - [🗺️ Perfiles geológicos](#️-perfiles-geológicos)
  - [📐 Mecánica de medios continuos](#-mecánica-de-medios-continuos)
- [🧱 Arquitectura común](#-arquitectura-común)
- [🚀 Instalación y ejecución](#-instalación-y-ejecución)
- [✅ Pruebas e integración continua](#-pruebas-e-integración-continua)
- [☁️ Despliegue](#️-despliegue)
- [📁 Estructura del repositorio](#-estructura-del-repositorio)
- [📄 Licencia](#-licencia)

---

## 🗂️ Catálogo de aplicaciones

**Leyenda de estado:** 🟢 activa, con pruebas automatizadas · 🟡 funcional, sin pruebas automatizadas · 🟠 versión histórica, sustituida por otra carpeta · ⚪ en desarrollo, sin contenido

### 🏗️ Cimentaciones superficiales y asientos

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**zapatasCTE**](zapatasCTE/) | Predimensionamiento de zapatas rectangulares B × L con barrido de malla de dimensiones: hundimiento, asientos y coeficiente de balasto, y comparativa con zapata corrida. | CTE DB-SE-C · Steinbrenner multicapa · módulo de balasto | 🟢 56 pruebas · CI |
| [**ZapatasGCOC**](ZapatasGCOC/) | Dimensionamiento y verificación de zapatas en suelo con cartas de tensiones admisibles y comprobación con cargas reales. | Guía de Cimentaciones en Obras de Carretera · Brinch-Hansen | 🟡 |
| [**Asientos_Zapata_ITQ**](Asientos_Zapata_ITQ/) | Asientos de zapata rectangular flexible sobre terreno estratificado, con nivel freático y módulo variable; informe Word y Excel. | Boussinesq + módulo confinado por capas · contraste con Steinbrenner · casos publicados | 🟢 41 pruebas |
| [**Asientos_gf**](Asientos_gf/) | Asientos de cimentaciones rectangulares, circulares y en banda, con consolidación 1D por estrato cohesivo. | Boussinesq (integración sobre la planta) · Terzaghi 1D | 🟢 16 pruebas |
| [**AsientosZapata**](AsientosZapata/) | Asiento elástico inmediato de cimentación rectangular, flexible o rígida, con cálculo opcional por elementos finitos 3D. | Steinbrenner multicapa · MEF con OpenSeesPy | 🟢 18 pruebas |
| [**Consolidacion**](Consolidacion/) | Simulador académico de consolidación unidimensional bajo carga extensa. | Teoría de Terzaghi | 🟡 |

### 🔩 Cimentaciones profundas y mejora del terreno

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**PilotesCTE16112026**](PilotesCTE16112026/) | **PilotesCTE v3.0.0**: resistencia axial de pilotes por punta y fuste, reorganizada en motor (`src/pilotes_cte`), informe e interfaz. | CTE DB-SE-C, Anejo F.2 | 🟢 59 pruebas |
| [**PilotesCTE**](PilotesCTE/) | Versión anterior de PilotesCTE (fichero único `PilotesCTE_2.py`), que sigue desplegada. | CTE DB-SE-C, Anejo F.2 · tope estructural, Tabla 5.1 | 🟠 |
| [**micropilotes**](micropilotes/) | Diseño paramétrico axial de micropilotes en terreno estratificado: catálogos comerciales de tubería y armadura, curvas resistencia–longitud y tipos de inyección. | Guía para el proyecto y la ejecución de micropilotes en obras de carretera | 🟢 62 pruebas · CI |
| [**ColumnasGrava**](ColumnasGrava/) | Mejora del terreno con columnas de grava: influencia de la malla y del espaciado, y parámetros equivalentes del terreno tratado. | Método de homogeneización de Priebe (1995) | 🟡 |

### ⛰️ Estabilidad de taludes

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**GeoTalud**](GeoTalud/) | Estabilidad de taludes simples (GeoSlope): perfil multicapa, nivel freático, barridos paramétricos, informe DOCX y libro XLSX de resultados. | Equilibrio límite · Fellenius · Bishop simplificado | 🟢 26 pruebas |
| [**TaludesTemporales**](TaludesTemporales/) | Variante enfocada a taludes temporales: búsqueda de la superficie crítica y sensibilidad paramétrica. | Equilibrio límite · Fellenius · Bishop simplificado | 🟢 22 pruebas |

### 🧪 Caracterización del terreno y ensayos

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**Correlaciones**](Correlaciones/) | **GeoCorr**: estimación trazable de parámetros geotécnicos a partir de SPT, otros ensayos de campo y tablas orientativas; informe Word. | CTE DB-SE-C (4.1, D.23–D.29, F.24–F.26) | 🟢 38 pruebas |
| [**spt**](spt/) | Corrección de ensayos SPT y obtención de (N₁)₆₀. | Liao y Whitman · Skempton (1986) · Youd et al. | 🟡 |
| [**tablas**](tablas/) | Base de consulta de parámetros de suelos separada por fuente documental, con datos en YAML y validación de consistencia. | CTE · EAU 1970 · NAVFAC 1971 · Grundbau-Taschenbuch · Metrosur 1999 | 🟢 52 pruebas |
| [**expansividad**](expansividad/) | Clasificación del potencial expansivo de suelos arcillosos e informe Word. | Criterios de Chen (1988) · R. Ortiz (1975) | 🟡 |

### 🗺️ Perfiles geológicos

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**geoperfil**](geoperfil/) | **GeoPerfil 2D v0.9.2**: perfiles geológico-geotécnicos a partir de campañas de reconocimiento (sondeos, penetrómetros, SPT y laboratorio). Interpretación manual con MiniCAD y exportación a PDF, PNG, SVG, DXF, HTML, Excel y JSON. | Importación multifichero con trazabilidad (SHA-256) · interpretación del técnico | 🟢 169 pruebas · CI |

### 📐 Mecánica de medios continuos

| App | Descripción | Métodos y normativa | Estado |
|---|---|---|---|
| [**MMC_tensores**](MMC_tensores/) | Análisis tensorial de esfuerzos y deformaciones: invariantes, tensiones principales y tensión de Von Mises. | Álgebra tensorial 3 × 3 | 🟡 |
| [**Losas**](Losas/) | Futuro módulo de cálculo de losas por elementos finitos (mallado, motor MEF y posproceso). | MEF | ⚪ esqueleto vacío |

---

## 🧱 Arquitectura común

Las aplicaciones más recientes siguen la misma separación de responsabilidades, de modo que el motor de cálculo puede probarse sin interfaz:

```text
<app>/
├── app.py              # 🖥️ Interfaz Streamlit (solo presentación y entrada de datos)
├── calculos/           # ⚙️ Motor de cálculo puro, sin dependencias de Streamlit
├── modelos/            # 🧩 Estructuras de datos y validación de entradas
├── servicios/          # 📤 Exportación de informes (DOCX, XLSX, DXF, JSON…)
├── visualizacion/      # 📊 Gráficos (Plotly / Matplotlib)
├── utiles/             # 🛠️ Utilidades y estilos
├── tests/              # ✅ Pruebas automatizadas (pytest / unittest)
├── requirements.txt
└── README.md           # 📘 Documentación específica de la app
```

Algunas apps incluyen además documentación técnica de validación o auditoría: `VALIDACION.md`, `METODOLOGIA_ASIENTOS.md`, `AUDIT.md`, `docs/AUDITORIA.md` y `NOTAS_TECNICAS.md`.

---

## 🚀 Instalación y ejecución

Cada aplicación se instala y se ejecuta **desde su propia carpeta**:

```bash
git clone https://github.com/me1lopig/Exterior.git
cd Exterior/<carpeta_de_la_app>

python -m venv .venv
# 🐧 Linux/macOS:  source .venv/bin/activate
# 🪟 Windows:      .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

Puntos de entrada que no se llaman `app.py`:

| App | Comando |
|---|---|
| Consolidacion | `streamlit run consolidacion_streamlit_3.py` |
| PilotesCTE (histórica) | `streamlit run PilotesCTE_2.py` |
| AsientosZapata (versión desplegada) | `streamlit run app_asientos_FEM_4.py` |

> [!NOTE]
> `AsientosZapata` usa `openseespy` para el cálculo MEF opcional. Este paquete solo publica ruedas para versiones concretas de Python; si no se instala, la app funciona sin el módulo MEF.

---

## ✅ Pruebas e integración continua

Las pruebas se ejecutan desde la carpeta de cada app:

```bash
cd <carpeta_de_la_app>
python -m pytest -q                         # apps con pytest
python -m unittest discover -s tests -v     # micropilotes, zapatasCTE
```

`geoperfil` necesita registrar antes su paquete interno, y sus pruebas de navegador (Playwright) se excluyen en CI:

```bash
python -c "import runpy, pytest; runpy.run_path('geoperfil/app.py', run_name='geoperfil_test_bootstrap'); raise SystemExit(pytest.main(['geoperfil/tests', '-m', 'not browser', '-q']))"
```

Flujos de trabajo de GitHub Actions (`.github/workflows/`):

| Workflow | Disparador | Acción |
|---|---|---|
| 🧪 `geoperfil-tests.yml` | Cambios en `geoperfil/**` | Compilación y pruebas sin navegador (Python 3.12) |
| 🧪 `micropilotes.yml` | Cambios en `micropilotes/**` | Pruebas unitarias y prueba de humo de Streamlit |
| 🧪 `tests-zapatascte.yml` | Cambios en `zapatasCTE/**` | Pruebas unitarias y de humo (Python 3.11) |
| ⏰ `keep-awake.yml` | Programado cada 5 días | Visita las apps desplegadas para evitar que se suspendan |

---

## ☁️ Despliegue

Las aplicaciones se publican en **Streamlit Community Cloud** apuntando al fichero de entrada de cada carpeta. Despliegues que mantiene activos el workflow `keep-awake.yml`:

- 🔗 [AsientosZapata — `app_asientos_FEM_4.py`](https://appasientosfem4py-hscfwqmwyszn2tmc9cq5rr.streamlit.app)
- 🔗 [PilotesCTE — `PilotesCTE_2.py`](https://pilotescte2py-xe6oqkrpdr6mdpcqxucrmx.streamlit.app)

---

## 📁 Estructura del repositorio

```text
Exterior/
├── .github/workflows/     # ⚙️ CI y mantenimiento de despliegues
├── AsientosZapata/        # 🏗️ Asientos elásticos · Steinbrenner + MEF OpenSees
├── Asientos_Zapata_ITQ/   # 🏗️ Asientos de zapata flexible · Boussinesq
├── Asientos_gf/           # 🏗️ Asientos de rectángulo, círculo y banda + consolidación
├── ColumnasGrava/         # 🔩 Mejora del terreno · Priebe
├── Consolidacion/         # 🏗️ Consolidación 1D · Terzaghi
├── Correlaciones/         # 🧪 GeoCorr · correlaciones de parámetros
├── GeoTalud/              # ⛰️ GeoSlope · estabilidad de taludes
├── Losas/                 # ⚪ Losas MEF (en desarrollo)
├── MMC_tensores/          # 📐 Análisis tensorial
├── PilotesCTE/            # 🟠 PilotesCTE (versión histórica desplegada)
├── PilotesCTE16112026/    # 🔩 PilotesCTE v3.0.0
├── TaludesTemporales/     # ⛰️ Taludes temporales
├── ZapatasGCOC/           # 🏗️ Zapatas · GCOC
├── expansividad/          # 🧪 Potencial expansivo
├── geoperfil/             # 🗺️ GeoPerfil 2D
├── micropilotes/          # 🔩 Micropilotes
├── spt/                   # 🧪 Corrección SPT
├── tablas/                # 🧪 Tablas de parámetros geotécnicos
├── zapatasCTE/            # 🏗️ Zapatas · CTE DB-SE-C
├── LICENSE
└── README.md
```

---

## 📄 Licencia

Distribuido bajo la licencia **GNU General Public License v3.0**. Consulte el fichero [LICENSE](LICENSE).

---

<p align="center">👷 Desarrollado por <strong>Germán López Pineda</strong> · Ingeniería geotécnica y software de cálculo</p>
