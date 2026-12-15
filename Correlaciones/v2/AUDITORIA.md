# Auditoría de incorporación
Fuente base: Verbrugge y Schroeder (2018), *Geotechnical Correlations for Soils and Rocks*. Páginas impresas. Se han seleccionado expresiones por claridad dimensional y utilidad, no se ha transcrito la obra completa. La referencia de cada método está en motor.py, con entradas, unidades, límites y autor. Fuente secundaria no equivale a fuente original. Toda correlación empírica permanece condicionada, incluso si es algebraicamente correcta.

| Hallazgo | Decisión |
|---|---|
| CPT: libro 3.7 usa 3.03; Robertson–Cabal 2015 usa 3.04. | Usar 3.04 con 1<Ic≤3.27; segunda rama hasta 4; exigir Ic compatible. No equiparar Ic basado en Qt (n=1) con Qtn. |
| CPT: tabla 2.2 usa 2.85 para frontera arcilla/limo; guía CPT 2015 usa 2.95. | No automatizar clases SBT mediante umbrales de esa tabla. Mostrar índices y distinguir versiones. |
| DMT: libro 6.37 indica 0.2≤ID≤2; TC16 especifica ID<1.2. | Usar intersección conservadora 0.2≤ID<1.2, KD≥2 y arcilla no cementada ni fisurada. Su: ID<1.2; K0: ID<1.2; phi: ID>1.8. |
| DMT: ecuaciones 5.51–5.57 pueden confundirse con Young. | Implementar módulo confinado drenado, RM≥0.85 y prioridad KD>10; contrastado con TC16. |
| SPT: 5.58 usa N60; variante Sabatini usa (N1)60. | Implementar solo primera relación con factores 5/10/15 y control de suelo y consolidación. No sustituir N60 por N sin corrección. |
| SPT-su 4.24–4.26: ambigüedad de N y unidades en 4.26; fuentes secundarias difieren. | EL-6800 ec. 4-59 y 4-60 confirma N y normalización de su por pa. Se incorporan las variantes originales con N sin normalizar, condicionadas al contraste local; no se habilita la versión N60 del libro sin justificación independiente. |
| Hazen 3.1: unidades/coeficiente impresos incompatibles con la convención habitual. | No habilitado hasta contrastar edición y unidades. |
| CPT 5.48–5.49: ambas ramas impresas Qt<14. | No habilitado; contrastar Robertson original y definición de M. |
| PMT 4.19–4.23: variantes con distintos intervalos, unidades y presiones. | No habilitadas; solo factor calibrado introducido expresamente y presión neta calculada desde totales, como método previo. |
| Roca 12.18–12.19: sensibilidad a litología, orientación y geometría. | Is(50) y UCS con factor explícito; no convertir a resistencia de macizo. No habilitar RMR→GSI sin resolver convenciones de agua/orientación. |
| CBR 5.59: depende del material y tiempo de carga. | K introducido expresamente; CBR<10 como límite conservador; no confundir E con módulo resiliente. |
| 10.32: cohesión capilar desaparece/reduce al humedecer. | Solo estimación condicionada, χ y succión explícitos. |
| 11.38: relación empírica cruzada DMT–PMT. | Solo contraste orientativo; no usar como sustituto del ensayo. |

| Hoek–Diederichs 2006, ec. 4 | Cotejo visual de la publicación original, p. 209: el término es 0.02 (no 0.2 como figura en una guía FHWA secundaria). Ampliación externa; separar Erm y Ei. Mantener el modelo Hoek 2002 del libro para comparación. |

## Nivel de contraste
DMT: TC16 (2001), tabla 1, portal Studio Marchetti. CPT: Robertson & Cabal (2015), guía 6ª ed.; conductividad cotejada también con informe Illinois DOT 2024. SPT-E: FHWA NHI-05-037, p. 4-38. SPT-su: Kulhawy y Mayne, EL-6800, pp. 4-53 y 4-55. Macizo: Hoek y Diederichs (2006), DOI 10.1016/j.ijrmms.2005.06.005, ec. 4. Resto: cotejo con el libro y/o identidades físicas; no comprobación exhaustiva de publicaciones originales ni de su calibración. No se afirma conformidad con UNE/Eurocódigo/CTE. Los límites adicionales conservadores son decisiones de software, no límites universales publicados.

## Pendiente antes de reemplazar GeoCorr previo
Migración completa de métodos CTE, tablas, proyectos, perfiles de profundidad, informes DOCX, importación masiva y adopciones justificadas. Validar fuentes primarias restantes, casos experimentales independientes y ejecutar interfaz Streamlit en entorno con dependencias. El catálogo nuevo cubre los 12 grupos, pero no todo el libro.
