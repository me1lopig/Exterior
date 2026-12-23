"""Comprobaciones independientes ejecutables con la biblioteca estándar."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pilotes_cte.core import (Configuracion, ErrorDatos, Estrato, Geometria,
                              calcular_pilote, comprobar_carga_axial)


class RevisionAxial(unittest.TestCase):
    def test_contacto_homogeneo_no_modifica_punta(self):
        def fino(nombre, espesor):
            return Estrato(nombre, espesor, 18, 20, "Fino", "Corto Plazo", 40, 0)
        cfg = Configuracion(nivel_freatico=None, fuste_nulo=0)
        geo = Geometria(diametro=1)
        unico = calcular_pilote([fino("A", 25)], geo, 10, cfg)
        dividido = calcular_pilote([fino("A", 10), fino("B", 15)], geo, 10, cfg)
        self.assertAlmostEqual(unico.q_p, 360)
        self.assertAlmostEqual(dividido.q_p, unico.q_p)
        self.assertAlmostEqual(dividido.r_pk, 360 * math.pi / 4)

    def test_carga_y_deficit_sin_duplicar_rozamiento(self):
        suelo = Estrato("A", 25, 18, 20, "Granular", "Largo Plazo", 0, 30, "Arena floja")
        cfg = Configuracion(nivel_freatico=None, fuste_nulo=0, rozamiento_negativo=True,
                            rn_desde=0, rn_hasta=4, factor_rn=1.5)
        r = calcular_pilote([suelo], Geometria(diametro=1), 10, cfg)
        self.assertAlmostEqual(r.rn_d, 1.5 * 0.1 * 18 * 4**2 / 2 * math.pi)
        self.assertAlmostEqual(r.margen_geotecnico_rn, r.r_cd - r.rn_d)
        caso = comprobar_carga_axial(r, r.r_cd)
        self.assertAlmostEqual(caso["margen_geotecnico"], -r.rn_d)
        self.assertFalse(caso["cumple_geotecnico"])
        with self.assertRaises(ErrorDatos):
            comprobar_carga_axial(r, float("nan"))
        with self.assertRaises(ErrorDatos):
            comprobar_carga_axial(r, -1)


if __name__ == "__main__":
    unittest.main()
