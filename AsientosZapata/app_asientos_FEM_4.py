"""Punto de entrada del despliegue de AsientosZapata en Streamlit Community Cloud.

El despliegue publicado apunta a este fichero. La aplicación vigente es
``app.py`` (Steinbrenner multicapa con MEF OpenSees 3D opcional), así que
este lanzador se limita a ejecutarla. Toda modificación de la app debe
hacerse en ``app.py``.

La versión anterior de este fichero quedó con marcas de conflicto de git sin
resolver en el merge del 17/10/2026 (commit 8985fc4) y ya no era compatible
con el motor ``funciones_asientos.py`` actual. Se puede recuperar del
historial de git.
"""

import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
