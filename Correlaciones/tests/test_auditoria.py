import unittest
import importlib.util

import pandas as pd

from calculos.campo import dmt, presiometro
from calculos.errores import ErrorCalculoGeotecnico, FueraDeDominio
from calculos.motor import evaluar_spt
from calculos.spt import indice_compresibilidad_cte, phi_cte_41
from modelos.dominio import MetodoInterpolacion, TipoN
from servicios.calculo_tabular import calcular_dmt, calcular_spt
from servicios.estado import entradas_modificadas


class TestAuditoria(unittest.TestCase):
    def test_detecta_cambios_y_ignora_orden(self):
        a = pd.DataFrame([{"registro_id": "1", "n": 10}, {"registro_id": "2", "n": 20}])
        self.assertFalse(entradas_modificadas(a, a.iloc[::-1]))
        b = a.copy()
        b.loc[0, "n"] = 11
        self.assertTrue(entradas_modificadas(a, b))
        self.assertTrue(entradas_modificadas(a, b.iloc[:1]))

    def test_phi_sin_gruesos_condicionado(self):
        r = phi_cte_41(20, TipoN.N_CTE.value, "Arena limpia")
        self.assertEqual(r.estado.value, "Condicionado")

    def test_ic_dominio_y_media(self):
        with self.assertRaises(FueraDeDominio):
            indice_compresibilidad_cte(20, TipoN.N_CTE.value, "Arcilla", 0)
        with self.assertRaises(FueraDeDominio):
            indice_compresibilidad_cte(20, TipoN.N_CTE.value, "Arena limpia", 30)
        fila = {"n": 50, "n_medio": 10, "tipo_n": TipoN.N_CTE.value,
                "tipo_suelo": "Arena limpia", "porcentaje_mayor_20mm": 10}
        r = evaluar_spt("DEF-IC-SPT-CTE2019-F24", fila, MetodoInterpolacion.LITERAL)
        self.assertAlmostEqual(r.valor, 1.71 / 10**1.4)
        self.assertEqual(r.estado.value, "Condicionado")

    def test_fhwa_tipo_y_estado(self):
        fila = {"n": 10, "tipo_n": "N60", "tipo_suelo": "Arcilla"}
        with self.assertRaises(ErrorCalculoGeotecnico):
            evaluar_spt("DEF-ES-SPT-FHWA2002-ARENA-NC", fila, MetodoInterpolacion.LITERAL)
        fila.update(tipo_suelo="Arena limpia", estado_consolidacion="NC")
        self.assertAlmostEqual(evaluar_spt("DEF-ES-SPT-FHWA2002-ARENA-NC", fila, MetodoInterpolacion.LITERAL).valor, 10.1325)

    def test_dmt_y_presiometro(self):
        self.assertIn("ID>=1.2", dmt(200, 1200, 0, 100, "Arcilla", False)["advertencia_derivadas"])
        with self.assertRaises(ErrorCalculoGeotecnico):
            presiometro(10, 1, presion_horizontal_mpa=-1, tipo_suelo="Arcilla")
        self.assertAlmostEqual(presiometro(10, 1, presion_horizontal_mpa=0.2, tipo_suelo="Arcilla", factor_presiometrico=8)["su_estimado_kPa"], 100)
        fila = pd.DataFrame([dict(p0_kPa=200, p1_kPa=1200, u0_kPa=0, sigma_v_eff_kPa=100, tipo_suelo="Arcilla", cementado=False)])
        su = calcular_dmt(fila).query("parametro == 'su'").iloc[0]
        self.assertEqual(su["estado"], "Condicionado")

    def test_intervalos_y_trazabilidad(self):
        fila = pd.DataFrame([dict(grupo="G1", registro_id="R1", punto="S1", profundidad_m=2,
                                 n=20, tipo_n=TipoN.N_CTE.value, tipo_suelo="Arena limpia")])
        r = calcular_spt(fila, ["DEF-E-SPT-CTE2019-D23"], MetodoInterpolacion.LITERAL)
        self.assertIn('"n": 20', r.iloc[0]["entradas_calculo"])
        self.assertIsNone(r.iloc[0]["valor_grafico"])
        if importlib.util.find_spec("plotly") is None:
            self.skipTest("Plotly no disponible en este entorno")
        from visualizacion.graficos import perfil_resultados
        figura = perfil_resultados(r, "Prueba")
        self.assertEqual(list(figura.data[0].x), [8.0, 40.0])


if __name__ == "__main__":
    unittest.main()
