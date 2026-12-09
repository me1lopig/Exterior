# GeoPerfil 2D v0.9.5 — Perfiles geológicos y geotécnicos

Aplicación Python/Streamlit para construir perfiles geológicos 2D a partir de campañas de reconocimiento. Permite importar datos de campo y laboratorio, revisar su calidad documental, interpretar manualmente la geología mediante MiniCAD y exportar perfiles y proyectos trazables.

**Versión 0.9.5:** detalle de penetrómetros, escalas N20 individuales, leyendas y anagrama vectorizado.

> La interpretación de contactos, lentejones y unidades corresponde al técnico. La aplicación no deduce automáticamente la continuidad geológica, no transforma resultados de ensayos en parámetros de cálculo y no sustituye la revisión profesional.

## 1. Capacidades principales

| Módulo | Funcionalidad |
|---|---|
| Datos | Importación acumulativa de Excel, correcciones sobre copias, validación previa, incidencias agrupadas y confirmación de campaña. |
| Trazado | Eje por PK acumulado, terreno a partir de cotas observadas, extensión del perfil, guitarra y elementos auxiliares de agua y obra. |
| Perfil | Visualización Plotly interactiva con capas, escalas, ensayos y tamaños de texto configurables. |
| Unidades | Catálogo de unidades, edición de nombres y colores y actualización de las zonas asignadas. |
| Interpretación | MiniCAD SVG para contactos, lentejones, rellenos, captura magnética, zoom, desplazamiento y deshacer/rehacer. |
| Exportar | JSON, HTML autónomo, DXF R2010 editable, PNG, configuración de documentación, historial y control de integridad. |

No es obligatorio disponer de sondeos: se admiten campañas con calicatas, penetrómetros, sondeos o solo puntos topográficos, siempre que los datos disponibles sean válidos. Para representar un perfil gráfico se requieren al menos dos PK distintos con cota de terreno; sin BKFL no se dibujan columnas litológicas inexistentes.

## 2. Entrada de datos

La entrada de campaña se realiza mediante varios libros `.xlsx`. Se reconoce el formato por sus encabezados y no por un nombre de archivo fijo.

| Libro | Datos principales | Obligatoriedad |
|---|---|---|
| PERFIL1 | Estación o Estaciones, Distancia (PK acumulado en m), Cota (m). | Obligatorio |
| BKFL | Descripción Muestra, Profundidad inicial y final, Estrato, Descripción. | Opcional |
| DPRG | Descripción Muestra, Profundidad, Número de Golpes, Fecha Entrada. | Opcional |
| ISPT | Identificación, profundidad inicial, incrementos ISPT_INC1–4, penetraciones ISPT_PEN1–4, SPT (valores centrales). | Opcional |
| ListadoLab | Unidad geotécnica, Descripción Muestra, Ensayo geotecnia, Profundidad inicial y resultados disponibles. | Opcional |

- Se admite un libro por cada tipo reconocido. PERFIL1 acepta la cabecera singular `Estación` o plural `Estaciones`. Los nombres que contienen «perfil» deben cumplir el formato de perfil.
- `STA` representa un punto topográfico, no un reconocimiento. Se admiten varios STA; sus cotas forman parte del terreno sin generar etiquetas de ensayos.
- La superficie se interpola linealmente entre los puntos de PERFIL1, sin inventar cotas fuera del intervalo observado. Cota cero es válida; cota vacía, PK negativo o cotas incompatibles en el mismo PK se rechazan.
- Los registros de reconocimientos ausentes de PERFIL1 se conservan con trazabilidad en `Reconocimientos_sin_ubicacion`, pero no se colocan en el dibujo.
- Las calicatas con intervalos BKFL se distinguen mediante el tipo de reconocimiento; la tabla interna histórica `Sondeos` incluye sus columnas litológicas.
- Los códigos de estrato `EST_*` procedentes de BKFL no se equiparan automáticamente a las unidades `UG-*` de laboratorio.

### ListadoLab con cabecera documental

Se admiten los dos formatos:

1. Encabezados de la tabla en la primera fila.
2. Informes que comienzan con **Listado de Suelos**, seguidos de datos documentales (expediente, obra, peticionario, etc.). El lector busca los cuatro encabezados identificadores de laboratorio dentro de las primeras 30 filas de la primera hoja.

No es necesario eliminar la portada del informe. Se conservan los números de fila reales de Excel y se distinguen encabezados repetidos mediante sufijos. El lector no ejecuta fórmulas ni macros; deben suministrarse valores, no fórmulas. El límite por libro es de 15 MiB y 150 000 filas de datos.

**Nota sobre el editor:** la función de corrección de libros sigue utilizando la primera fila como cabecera de edición. La compatibilidad con la portada de ListadoLab corresponde al importador; no implica que el editor trate la fila 9 como encabezado. Si es necesario editar un informe con portada, revise cuidadosamente su estructura o corrija una copia en Excel antes de importarla.

### Gestión de los libros y validación

Los archivos añadidos permanecen en la lista de campaña durante la sesión, incluso al cambiar de pestaña. Es posible incorporar libros sucesivamente, retirar los seleccionados y resolver conflictos de archivos con el mismo nombre sin sobrescribirlos automáticamente.

En **Visualizar y corregir archivos** se editan celdas de la primera hoja en una copia descargable. La tabla `Correcciones` conserva la trazabilidad de los cambios; los originales no se modifican. Tras cambiar los libros o sus copias es necesario validar de nuevo.

El panel de validación muestra contadores de errores bloqueantes, advertencias e indicaciones. Los detalles se agrupan por archivo y tipo, se pueden filtrar por gravedad y archivo, buscar por reconocimiento o mensaje y descargar como CSV. Las tablas de detalle son desplegables y tienen desplazamiento interno. La confirmación para aplicar la campaña está situada antes de los detalles extensos.

Solo se puede aplicar una campaña validada cuando se han resuelto los conflictos, los archivos corresponden a la validación y se confirma expresamente la sustitución de los datos y el descarte de la interpretación anterior. Guarde el proyecto actual antes de sustituirlo.

## 3. Ensayos y laboratorio

### Penetración dinámica (DPRG)

Conserva las profundidades y golpes originales, representados como golpes/20 cm cuando corresponda al listado. El subtipo de penetración debe confirmarse documentalmente; el programa no presupone una norma DPSH, no interpreta automáticamente un rechazo y no convierte estos resultados en SPT. El nombre interno `Ensayos_DPSH` se mantiene por compatibilidad.

La curva parte de la primera lectura real, sin inventar un valor de golpes a profundidad cero. La boca del reconocimiento conserva su PK y cota. Todas las curvas crecen hacia la derecha, con la escala común solicitada y margen gráfico adicional; el dominio geológico no se prolonga. Los datos originales no cambian. El primer punto conserva su profundidad real.

### SPT (ISPT y ListadoLab)

- Se representa la secuencia registrada de incrementos, por ejemplo `SPT 24/13/4/4`, a la profundidad del ensayo.
- `R` y `RECHAZO` se conservan como estados cualitativos, nunca como cero golpes ni como N-SPT inventado.
- Se preservan las penetraciones parciales en mm, los incrementos originales, el N central original y sus estados. Se avisa de discrepancias sin reinterpretar los datos.
- Se deduplican registros presentes en ISPT y ListadoLab por reconocimiento y profundidad, dando prioridad a ISPT. La vista previa permite revisar rechazos y penetraciones parciales.
- El DXF conserva textos editables y atributos XDATA de los SPT representados.

### Muestras y laboratorio

Las capas de muestras y laboratorio son opcionales. Se pueden seleccionar los campos de laboratorio a mostrar, entre los disponibles: clasificación USCS, finos, límites de Atterberg, IP, humedad, densidades, sulfatos, RCS, cohesión y ángulo de rozamiento, según los valores registrados.

Los resultados se sitúan a la profundidad de la muestra; no se atribuyen automáticamente a toda una unidad geotécnica. Los anexos HTML pueden incluir fichas por reconocimiento, tablas de laboratorio y estadísticas descriptivas por unidad de origen y por unidad interpretada.

La asignación interpretada es espacial: solo se utiliza un registro cuando su posición está inequívocamente dentro de una única zona válida y clasificada. Los registros no asignables se contabilizan aparte. Las estadísticas (n, mínimo, mediana, media y máximo) no constituyen valores característicos ni parámetros de diseño.

## 4. Trazado, terreno y elementos auxiliares

El eje de una campaña por PK es de solo lectura y se obtiene de PERFIL1. Puede elegirse eje completo, extensión por reconocimientos extremos con margen o intervalo manual. La guitarra representa PK, cota del terreno, sondeos/calicatas y penetrómetros, con paso configurable y sin etiquetar STA como trabajo de campo.

En **Trazado → Nivel freático y geometría de proyecto** se pueden definir elementos auxiliares independientes de los contactos geológicos:

| Tipo | Definición |
|---|---|
| Nivel freático observado | Punto de PK y cota, con fuente y fecha de observación. |
| Nivel freático interpretado | Punto o segmento explícito, identificado como interpretación y con referencia documental. |
| Rasante | Segmento de proyecto definido por dos extremos PK/cota. |
| Excavación | Segmento de geometría de proyecto. |
| Cimentación | Segmento de geometría de proyecto. |

Cada fila tiene nombre, evidencia, fuente, fecha y visibilidad. Las coordenadas deben ser finitas y los PK estar dentro del eje. No se conectan filas ni se extrapola el agua automáticamente. Los elementos se conservan en la tabla `Elementos_perfil` del proyecto JSON y se han conectado a las representaciones MiniCAD, Plotly/HTML, PNG y DXF. Las excavaciones y cimentaciones son ayudas gráficas, no modelos de cálculo ni volúmenes.

## 5. Interpretación y presentación

### MiniCAD

- Seleccionar, dibujar y borrar contactos, dibujar y borrar lentejones, finalizar trazados, asignar rellenos y quitar rellenos.
- Captura magnética de puntos observados y bordes, desplazamiento, zoom con rueda y encuadre. Mayús+arrastrar o botón central permiten desplazar la vista.
- Deshacer/rehacer y confirmación de las operaciones de guardado de geometría.
- Los contactos pueden llegar al terreno y a los bordes del dominio; la clasificación de las zonas sigue siendo una operación del técnico.

### Capas, escalas y unidades

El panel lateral permite controlar terreno, sondeos, contactos, rellenos, penetración, guitarra, SPT, muestras y laboratorio; además, los tamaños de letra general, de ensayos y de guitarra (6–18 pt). El modo de columnas litológicas puede ser original, sin relleno o interpretado. Las preferencias se guardan en JSON.

Las escalas H/V de un proyecto nuevo son 1:100 y 1:100 y pueden ajustarse. La exageración vertical afecta a la presentación, no a las cotas reales.

En **Unidades** se editan nombre y color conservando el código original. Las zonas clasificadas y las leyendas se actualizan sin modificar los Excel. Se preserva la separación entre observaciones litológicas y unidades interpretadas.

## 6. Exportaciones disponibles

La pestaña **Exportar** ofrece actualmente las siguientes descargas:

| Salida | Contenido |
|---|---|
| Proyecto JSON | Estado del proyecto, tablas, interpretación, preferencias, elementos auxiliares y trazabilidad. |
| HTML autónomo | Perfil interactivo y, según configuración, anexos, fichas individuales, estadísticas e incidencias. |
| DXF | Dibujo CAD editable con coordenadas reales del perfil. |
| PNG | Imagen del perfil con composición de documentación, resolución seleccionada y control de cajas de texto. |
| PDF | Plano vectorial opcional; posibilidad de dividir por longitud máxima de perfil por hoja, manteniendo el PK original. |
| Manifest de integridad JSON | Tamaño y SHA-256 de las salidas generadas. |

Los módulos internos conservan funciones de generación de SVG, CSV y otros formatos documentales. No deben confundirse con las descargas que ofrece actualmente la interfaz. El CSV de incidencias está disponible desde la validación, y las copias Excel desde su apartado documental.

### Configuración documental

Papel A4–A0 o personalizado (100–1200 mm), orientación horizontal/vertical, PNG de 150/300/600 DPI, transparencia, código de plano, revisión, observaciones, cajetín, leyenda, cuadrícula y escala gráfica. En HTML se pueden activar tablas, resúmenes de unidades e incidencias.

### DXF: especificación técnica

| Propiedad | Valor |
|---|---|
| Versión | AutoCAD 2010 (R2010 / AC1024). |
| Librería | ezdxf. |
| Unidades | Metros (`$INSUNITS = 6`). |
| Ejes del modelo | X = PK acumulado, Y = cota; coordenadas locales de perfil, no UTM. |
| Entidades | Polilíneas, textos, HATCH, capas, bloques de símbolos y XDATA. |
| Presentación | Layout GeoPerfil, cajetín, leyenda, guitarra y escala gráfica según configuración. |

Las zonas asignadas disponen de capas CAD independientes por unidad geotécnica (`UG_*`); se utilizan bloques de símbolos de reconocimientos y capas específicas para SPT, muestras, laboratorio y elementos auxiliares. La guitarra se sitúa debajo del dominio geológico. El cajetín incorpora la identificación textual CEMOSA, no el anagrama corporativo oficial.

Por defecto, la ventana de espacio papel utiliza una escala isotrópica ajustada al dibujo. La opción **DXF: escalas H/V independientes en papel** crea una copia gráfica escalada en papel, manteniendo el modelo original en metros. Si el dibujo no cabe, se ajustan ambas escalas y se indican los denominadores efectivos. No se garantiza que los denominadores nominales se mantengan al ajustar al formato de papel.

Compruebe el resultado en AutoCAD/BricsCAD, incluidos tramas, capas, orden de dibujo, textos, bloques y escala de impresión. El PNG se ajusta al papel y no debe utilizarse como plano de escala física garantizada. Actualmente no hay selector de versión DXF.

## 7. Guardado, trazabilidad e integridad

- **Nuevo**, **Abrir** y **Guardar** permiten gestionar proyectos JSON, con confirmación cuando se sustituye el trabajo existente. Guardar la geometría MiniCAD y descargar el JSON son operaciones distintas.
- Las tablas del motor (`Sondeos`, `Intervalos`, `Unidades`, `Ensayos_DPSH`, `Lecturas_DPSH`, `Eje`) se complementan con `Estaciones`, `SPT`, `Muestras`, `Laboratorio`, `Laboratorio_original`, `Fuentes`, `Correcciones`, avisos y otras tablas cuando corresponda.
- `Fuentes` conserva archivo, hoja, número de registros y SHA-256. Las observaciones conservan la fila de origen cuando está disponible.
- La opción **Incluir Excel originales y corregidos en JSON y HTML** permite incorporar sus bytes íntegros si están disponibles. Por defecto no se incluyen en estas exportaciones. Es posible descargar los Excel disponibles desde **Recuperar Excel incorporados al proyecto**. Para recuperar los libros en otra sesión es necesario conservarlos separadamente o haberlos incorporado al proyecto.
- En **Historial de revisiones**, el botón **Registrar revisión actual** añade fecha, revisión, autor, observaciones y huella del estado previo. Es un historial documental explícito, no un sistema automático de copias completas o restauración de versiones.
- **Control de integridad de exportaciones** permite descargar un manifest JSON con tamaños y SHA-256. Comprueba identidad e integridad de bytes, no exactitud geométrica o cumplimiento normativo.

**Confidencialidad:** un JSON o HTML que incorpora los libros originales puede contener información completa de la campaña. Revise las opciones de inclusión antes de distribuir archivos y conserve copias externas de los originales.

## 8. Instalación y ejecución

Desde la raíz del repositorio:

```bash
cd geoperfil
python -m venv .venv
```

En Linux/macOS, active el entorno con `source .venv/bin/activate`; en Windows PowerShell, con `.\.venv\Scripts\Activate.ps1`. A continuación:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Python 3.12 es la versión empleada por el flujo de pruebas de GitHub Actions. Las dependencias principales se encuentran en [requirements.txt](requirements.txt).

**Streamlit Community Cloud:** repositorio `me1lopig/Exterior`, rama `main`, archivo principal `geoperfil/app.py`. Las dependencias están en `geoperfil/requirements.txt`. No utilice un archivo `app.py` de otra aplicación de este repositorio.

## 9. Flujo de trabajo recomendado

1. En **Datos**, configure los metadatos y escalas y añada los Excel originales.
2. Pulse **Validar archivos** y revise el resumen, los avisos, las estaciones y los SPT. Corrija las copias y vuelva a validar cuando sea necesario.
3. Confirme expresamente la sustitución y pulse **Aplicar campana validada**.
4. En **Trazado**, revise el terreno, los PK, la extensión y los elementos auxiliares.
5. En **Interpretación**, dibuje contactos y lentejones y asigne las unidades; revise sus nombres y colores en **Unidades**.
6. En **Perfil**, compruebe el dibujo y configure capas, escalas y textos.
7. En **Exportar**, configure la documentación y descargue las salidas. Conserve el JSON para recuperar el trabajo y revise los planos en el programa CAD de destino.

La carpeta [ejemplos/campana_multifichero_sintetica/](ejemplos/campana_multifichero_sintetica/) contiene libros sintéticos para probar el importador.

## 10. Organización del código y pruebas

| Ruta | Responsabilidad |
|---|---|
| `app.py` | Entrada de Streamlit y registro del paquete. |
| `paginas/vistas.py` | Interfaz, navegación, gestión de campaña y exportación. |
| `modelos/dominio.py` | Modelos y preferencias de proyecto. |
| `servicios/importar_campana.py` | Lectura, clasificación y validación de libros. |
| `servicios/carga_campana.py`, `servicios/incidencias.py` | Gestión de archivos y presentación documental. |
| `calculos/` | Proyección, terreno, contactos, zonas, guitarra, elementos auxiliares y composición documental. |
| `componentes/` | MiniCAD y su interfaz SVG. |
| `visualizacion/perfil_plotly.py` | Perfil interactivo. |
| `servicios/persistencia.py`, `servicios/exportacion.py` | JSON y salidas gráficas/CAD. |
| `tests/` | Pruebas unitarias, integración y regresión. |

Para reproducir el arranque de pruebas de CI desde la raíz del repositorio, con el entorno Python activo:

```bash
python -m pip install -r geoperfil/requirements-dev.txt
python -m playwright install chromium
python -m compileall -q geoperfil
python -c "import runpy, pytest; runpy.run_path('geoperfil/app.py', run_name='geoperfil_test_bootstrap'); raise SystemExit(pytest.main(['geoperfil/tests', '-q']))"
```

**Pruebas de regresión:** consulte la ejecución de GitHub Actions correspondiente al commit desplegado. La v0.9.3 de partida superó 179 pruebas en main; la v0.9.4 incorpora pruebas específicas de composición, escalas y hojas.

Las pruebas automatizadas no constituyen una certificación ni sustituyen la comprobación integral de la interfaz desplegada y de las salidas en CAD con campañas reales.

## 11. Limitaciones y próximas mejoras

- El perfil por PK no genera coordenadas geográficas o UTM reales. El terreno interpolado no sustituye a un MDT.
- La continuidad lateral de las unidades es interpretada, no deducida de forma automática. Los datos de agua observada no se extrapolan.
- Las etiquetas pueden solaparse en perfiles densos; puede ajustar las capas y los tamaños de letra.
- La presentación en AutoCAD/BricsCAD y la escala efectiva de impresión requieren verificación visual y métrica. Queda pendiente incorporar el anagrama corporativo oficial y ampliar el control geométrico de las exportaciones.
- **M27:** controles independientes para contornos verticales, límites horizontales y relleno de columnas. Presets Vista litológica y Ensayos limpios. Preferencias en JSON. Capas CAD LITO_VERTICAL, LITO_HORIZONTAL y LITO_RELLENO.
- **M28:** etiquetas exteriores y llamadas con anclaje real en MiniCAD, Plotly/HTML, PNG y DXF; resolución aproximada de colisiones. MiniCAD no permite editar los ensayos desde el dibujo.
- **M11/M16/M21:** círculo (sondeo), cuadrado (calicata) y rombo (penetrómetro); referencias y leyenda CAD ampliadas. La posición tipográfica puede variar entre motores gráficos.
- **M15:** guitarra escalonada en tres carriles sin desplazar PK; las campañas extremadamente densas pueden necesitar ajuste manual de letra o encuadre.
- **M19/M20:** cajetín horizontal de ocho campos en DXF (bloque GP_CAJETIN y atributos) y PNG, vista previa en papel y escalas efectivas. En DXF H/V independientes: ajuste de escala, escalas fijas con aviso si no cabe, o papel automático A4–A0. Pendientes: logo vectorial oficial, paginación automática y contraste físico en AutoCAD/BricsCAD; el PNG usa el papel seleccionado manualmente.
- **M26:** informe JSON del DXF reabierto con auditoría estructural, contraste de anclas y llamadas, terreno, geometría de zonas y escalas efectivas. No verifica la impresión física ni sustituye la revisión CAD.
- Se mantiene DXF R2010 como único formato CAD; no se añade selector de versiones.

## Historial de versiones

Consulte los documentos de cambios existentes: [v0.8.0](CAMBIOS_v0.8.0.md), [v0.8.1](CAMBIOS_v0.8.1.md), [v0.8.2](CAMBIOS_v0.8.2.md), [v0.8.3](CAMBIOS_v0.8.3.md), [v0.8.4](CAMBIOS_v0.8.4.md), [v0.8.5](CAMBIOS_v0.8.5.md), [v0.8.6](CAMBIOS_v0.8.6.md), [v0.9.0](CAMBIOS_v0.9.0.md) y [v0.9.1](CAMBIOS_v0.9.1.md). Estos documentos describen las respectivas entregas históricas; la guía anterior describe el estado actual de la interfaz.

## Composición v0.9.3

- M30/M32: reservas de papel en PNG/PDF/SVG y guitarra de altura variable con medición tipográfica. En DXF la guitarra queda debajo de la totalidad de la geometría y los rótulos existentes. Las marcas extremas pueden desplazar su texto, con llamada al PK real.
- M31/M38: colocación de ensayos en papel evitando cajas de otros textos y columnas en PNG/PDF/SVG. Control de colisiones y textos fuera del papel en la imagen, con informe JSON. En DXF se auditan cajas aproximadas de textos CAD. Los avisos requieren revisión: no acreditan ausencia de todos los cruces ni equivalencia visual exacta.
- M33/M35: reserva independiente de leyenda en imagen; cajetín adaptable que conserva sus valores y amplía su altura. Si la composición no cabe, se indica la necesidad de ampliar papel o reducir letra.
- M34/M36: medición en milímetros de papel y estilo compartido por los documentos Matplotlib; los motores CAD y Matplotlib conservan diferencias de tipografía, escala y composición. Se muestran las escalas efectivas; no se garantiza igualdad exacta entre formatos.
- M37/M39: PDF opcional de una o varias páginas consecutivas, con longitud máxima de tramo indicada por el usuario y numeración de hoja. La paginación automática DXF/PNG no se incluye en esta versión. Los perfiles multipágina ajustan su escala al espacio disponible, no garantizan una escala física común entre hojas.
- Se mantiene el DXF R2010, los datos geológicos originales y la compatibilidad con los JSON anteriores. El anagrama vectorial oficial y la revisión física en AutoCAD/BricsCAD siguen pendientes.

## Composición v0.9.4

- M40: todas las curvas de penetración crecen a derecha sin reducir automáticamente los golpeos. El margen gráfico no pertenece al dominio geológico; se conserva la profundidad real de la primera lectura. Referencia N20 en MiniCAD, Plotly/HTML, PNG/PDF/SVG y DXF cuando existe espacio suficiente. La escala seleccionada se conserva al aplicar una nueva campaña.
- M15/M31/M32/M33: guitarra de filas variables también en Plotly, distribución de llamadas mediante cajas tipográficas y control de cruces, leyenda en columnas ajustables. Las situaciones sin encaje se indican en el informe y no se borran datos.
- M30/M34/M36: composición vectorial adicional `GeoPerfil_Comun` en DXF basada en la misma figura que PNG/PDF/SVG. Mantiene el modelo en metros y la presentación tradicional `GeoPerfil`. Las curvas Bézier se discretizan y las tramas, fuentes y espesores pueden variar en CAD. No se afirma identidad visual píxel a píxel.
- M37: exportación opcional ZIP de hojas DXF/PNG/SVG y PDF multipágina, con PK originales, numeración y escalas H/V fijas. El paquete rechaza el tramo que no cabe, sin modificar silenciosamente la escala. Máximo 30 hojas. Los cortes de geometría son copias de presentación; no extrapolan terreno. Consulte `hojas.json`.
- M19/M35: cajetín común con soporte de anagrama vectorial aprobado. Deposite únicamente el logo aislado en `assets/cemosa_logo.dxf`; si no existe se usa el texto CEMOSA. No se incluye un logotipo vectorial no verificado.
- M20/M38: controles computacionales de escalas, llamadas, cajas y referencias de calibración. La impresión física al 100 % y la revisión visual en AutoCAD/BricsCAD requieren comprobación externa. Consulte `assets/README.md`.

Los módulos de importación, proyección, persistencia y cálculo de la interpretación geológica no se modifican. Se conserva DXF R2010.

## Presentación v0.9.5 (M41–M45)

- M41: todas las curvas siguen hacia la derecha. El cero coincide con el PK real; una guía discontinua señala el desplazamiento de la primera lectura. No se inventan golpeos a profundidad cero. Se ofrece una recomendación de escala común cuando el valor elegido resulta amplio frente a la separación de reconocimientos; no se modifica sin intervención del usuario.
- M42: graduaciones N20 individuales debajo de cada ensayo; cero anclado, marcas según los golpeos máximos, disposición escalonada cuando coinciden los intervalos horizontales y ampliación del encuadre. Capa `escalas_penetracion` activable desde el panel lateral. No se amplía el dominio geológico. Los casos de densidad extrema pueden requerir una escala menor.
- M43: los códigos EST_n se conservan en datos, JSON, capas y metadatos de trazabilidad. En los rótulos visibles se muestran la denominación y los códigos UG disponibles; no se inventan códigos UG para unidades sin asignar.
- M44: se incorpora `assets/cemosa_logo.dxf`, vectorización monocromática de la imagen facilitada, con geometría HATCH sólida. No es el fichero maestro corporativo original. El cajetín conserva la proporción del anagrama.
- M45: leyenda simplificada, sin textos de sentido ni m/golpe, sin barra N20 general y con una entrada de penetración dinámica. Se mantienen los colores y tramas de las unidades representadas. La presentación interactiva conserva sus controles; DXF tradicional y composición común aún pueden diferir en tipografía y disposición.

Se mantiene DXF R2010, los datos de campaña y el motor de interpretación. La revisión de impresión física sigue pendiente.
