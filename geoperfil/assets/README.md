# Activo corporativo y contraste de planos

La versión 0.9.5 incluye `cemosa_logo.dxf`: vectorización monocromática de la imagen aportada por el usuario, incluyendo Ingeniería y Control. Se conserva la geometría de 34 HATCH sólidos, cuantizada a 0,001 mm en una anchura nominal de 100 mm para su publicación. No es el archivo maestro vectorial de marca. El soporte anterior permite reemplazarlo por el original aprobado.

Para incorporar el anagrama oficial, exportar exclusivamente su geometría aprobada a `cemosa_logo.dxf` (R2010). Descomponer bloques y convertir textos a contornos, conservar colores RGB y rellenos sólidos. No incluir el plano completo, referencias externas, imágenes o macros. Se admiten líneas, polilíneas, arcos, círculos, elipses, splines y HATCH sólidos. Tamaño máximo 2 MiB. Si falta el activo se usa el nombre CEMOSA como texto; no constituye un logotipo oficial.

## Contraste físico pendiente

1. Abrir la presentación GeoPerfil y GeoPerfil_Comun en AutoCAD o BricsCAD. Comprobar que el modelo permanece en metros (INSUNITS=6) y que la presentación usa milímetros.
2. Imprimir al 100 %, sin "ajustar al papel"; respetar formato y orientación. Medir las referencias de 20 mm en el plano tradicional; deben ser 20 mm. La capa GP_PAPEL_QC de la presentación común contiene dos segmentos ortogonales no imprimibles, con denominador y equivalente en metros.
3. Medir una separación PK y una diferencia de cota conocidas: longitud en papel (mm) = distancia del modelo (m) × 1000 / denominador. Comparar con las escalas H/V efectivas y con el informe JSON.
4. Revisar visualmente tramas, fuentes, llamadas, cajetín y guitarra en las dos aplicaciones CAD y contrastar con PDF/PNG. Comprobar sustitución de fuentes (DejaVu Sans en el plano común).
5. Registrar fecha, aplicación y versión, impresora/PDF, escalas, tolerancia y desviaciones. Las pruebas computacionales no sustituyen esta comprobación.
