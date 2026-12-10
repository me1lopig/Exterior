import json
import math
import unittest
from motor import calculate, TABLE, FIT, ROOT

class TestMotor(unittest.TestCase):
    def test_nodes(self):
        for x,*y in TABLE:
            with self.subTest(x=x): self.assertEqual(calculate(x)[1],tuple(y))
    def test_excel(self):
        ref=json.loads((ROOT/'referencia.json').read_text())
        for x,*y in ref['casos']:
            for a,b in zip(calculate(x)[1],y): self.assertAlmostEqual(a,b,places=8)
        for i,(b,a) in enumerate(FIT):
            self.assertAlmostEqual(b,ref['coeficientes'][0][i],places=8)
            self.assertAlmostEqual(a,ref['coeficientes'][1][i],places=8)
    def test_rules(self):
        self.assertEqual(calculate(0)[1],(0.,)*6)
        self.assertEqual(calculate(101)[1],calculate(100)[1])
        self.assertEqual(calculate(101)[0],100)
        self.assertIn('limitado',calculate(101)[3])
        for x in [-1,0.5,'NaN','inf','abc']:
            self.assertEqual(calculate(x)[1],(None,)*6)
        for x in [None,'','  ']: self.assertEqual(calculate(x)[2],'Vacío')
        self.assertEqual(calculate('1,5')[1],calculate(1.5)[1])
    def test_interpolation(self):
        self.assertEqual(calculate(1.5)[1][0],2.)
        self.assertAlmostEqual(calculate(30)[1][0],26+5*25/26)
        self.assertEqual(calculate(25)[2],'Tabulado')
        self.assertEqual(calculate(25.01)[2],'Interpolado (hueco)')
        self.assertEqual(calculate(50.99)[2],'Interpolado (hueco)')
        self.assertEqual(calculate(51)[2],'Tabulado')
        self.assertEqual(calculate(75)[2],'Tabulado')
        self.assertEqual(calculate(math.nextafter(75,100))[2],'Extrapolado')
        self.assertEqual(calculate(63)[1][4],38.)
