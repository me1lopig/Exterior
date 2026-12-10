import io
import unittest
import pandas as pd
import ezdxf
from perfiles import *

class TestProfiles(unittest.TestCase):
    def setUp(self):
        self.a=blank(); self.a['rows']=[{'N10':'0','z':''},{'N10':'','z':''},{'N10':'125','z':''},{'N10':'bad','z':''}]
    def test_depth_and_gap(self):
        d=results(self.a); self.assertEqual(list(d[DEPTH]),[0.,.2,.3]); self.assertEqual(d.iloc[1][USED],100); self.assertEqual(d.iloc[1][RAW],'125'); self.assertEqual(plot_rows(d,RAW)[1][0],None)
    def test_manual(self):
        self.a['manual']=True
        for r,z in zip(self.a['rows'],['0','0,1','0,05','-1']): r['z']=z
        d=results(self.a); self.assertTrue(pd.isna(d.iloc[2][DEPTH])); self.assertIn('no creciente',d.iloc[2]['Aviso']); self.assertTrue(pd.isna(d.iloc[3][DEPTH]))
    def test_session(self):
        self.assertEqual(load_session(session_bytes('Obra',{'P1':self.a})),('Obra',{'P1':self.a})); self.assertRaises(ValueError,load_session,b'{}')
    def test_exports(self):
        assays={'P1':self.a}; d=combined(assays)
        self.assertIn('Método',pd.read_excel(io.BytesIO(excel_bytes(d,'Obra',2,assays))).columns)
        self.assertTrue(png_bytes(d,[RAW],'P1').startswith(b'\x89PNG')); self.assertTrue(pdf_bytes(assays,[RAW],'Obra').startswith(b'%PDF'))
        doc=ezdxf.read(io.StringIO(dxf_bytes(d,[RAW]).decode())); self.assertEqual(len(doc.modelspace().query('POINT')),2)
        d.loc[0,RAW]='=1+1'; self.assertIn("'=1+1",safe_csv(d).decode('utf-8-sig'))
