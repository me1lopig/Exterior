import io
import json
from copy import deepcopy
import pytest
from openpyxl import load_workbook, Workbook
from docx import Document
from gestion import (ASSAYS,EXAMPLE,columns_for,normalize,run_batch,import_records,template_xlsx,
                     csv_bytes,fingerprint,profile_series,flat_results)
from informe import report_docx

@pytest.mark.parametrize('assay', ASSAYS)
def test_template_roundtrip(assay):
    blob=template_xlsx(assay); wb=load_workbook(io.BytesIO(blob)); assert tuple(c.value for c in wb['datos'][1])==columns_for(assay)
    assert import_records(blob,'plantilla.xlsx',assay)==([],[])

def test_sample_and_profiles():
    b=run_batch(EXAMPLE,['SPT-E','SPT-SU-LIN'],True); assert len(b['resultados'])==6
    r=flat_results(b); vals=[x['valor'] for x in r if x['metodo']=='SPT-E']; assert vals==pytest.approx([12.159,20.265,12.665625]); assert all(x['estado']=='No aplicable' for x in r if x['metodo']=='SPT-SU-LIN')
    groups=profile_series(b); assert len(groups)==2; assert sorted(len(x) for x in groups.values())==[1,2]
    assert all(k[3:5]==('Es','MPa') for k in groups)

def test_json_roundtrip():
    b=run_batch(EXAMPLE,['SPT-E'],True); records,_=import_records(json.dumps(b).encode(),'saved.json'); assert records==b['entradas']; assert fingerprint(records,b['metodos'])==b['huella']

def test_csv_roundtrip():
    records,_=normalize(EXAMPLE); data=csv_bytes(records,columns_for('SPT')); actual,issues=import_records(data,'example.csv'); assert not issues; assert actual==records

def test_decimal_comma():
    data='registro_id;proyecto;sondeo;profundidad_m;ensayo;n60;soil;history\n1;P;S;2,5;SPT;12,5;Arena limpia;NC\n'.encode(); rows,qc=import_records(data,'spt.csv'); assert not qc; assert rows[0]['profundidad_m']==2.5; assert run_batch(rows,['SPT-E'],True)['resultados'][0]['valor']==pytest.approx(12.665625)

def test_paste_tsv():
    rows,qc=import_records('registro_id\tproyecto\tsondeo\tn60\tsoil\thistory\nR\tP\tS\t20\tArena limpia\tNC'.encode(),'paste.tsv','SPT'); assert not qc; assert rows[0]['ensayo']=='SPT'

def test_xlsx_values():
    wb=load_workbook(io.BytesIO(template_xlsx('SPT'))); ws=wb['datos']; ws.append([EXAMPLE[0].get(k) for k in columns_for('SPT')]); b=io.BytesIO(); wb.save(b); rows,qc=import_records(b.getvalue(),'a.xlsx'); assert not qc; assert rows[0]['n60']==12

def test_reject_excel_formula():
    wb=Workbook(); ws=wb.active; ws.title='datos'; ws.append(['registro_id','ensayo','n60']); ws.append(['R','SPT','=1+1']); b=io.BytesIO(); wb.save(b)
    with pytest.raises(ValueError,match='fórmulas'): import_records(b.getvalue(),'a.xlsx')

def test_invalid_field_does_not_block_independent_method():
    x={'registro_id':'D1','proyecto':'P','sondeo':'S','ensayo':'DMT','p0':200,'p1':250,'u0':0,'se':100,'soil':'Arcilla','structure':'Desconocido'}
    b=run_batch([x],['DMT-ID','DMT-OCR'],True); assert b['resultados'][0]['valor']==.25; assert b['resultados'][1]['valor'] is None

@pytest.mark.parametrize('field,value',[('n60','abc'),('n60',-10),('n60','inf'),('soil','unrecognized')])
def test_invalid_numeric_or_option(field,value):
    rows=deepcopy(EXAMPLE[:1]); rows[0][field]=value; b=run_batch(rows,['SPT-E'],True); assert b['incidencias']; assert b['resultados'][0]['estado']=='No aplicable'; assert b['resultados'][0]['valor'] is None

@pytest.mark.parametrize('field,value',[('registro_id',''),('proyecto',''),('sondeo',''),('profundidad_m',-1)])
def test_blocked_metadata(field,value):
    rows=deepcopy(EXAMPLE[:1]); rows[0][field]=value
    with pytest.raises(ValueError,match='bloqueantes'): run_batch(rows,['SPT-E'],True)

def test_duplicate_id_blocked():
    with pytest.raises(ValueError,match='bloqueantes'): run_batch([EXAMPLE[0],EXAMPLE[0]],['SPT-E'],True)

def test_no_confirmation():
    with pytest.raises(ValueError,match='confirmar'): run_batch(EXAMPLE,['SPT-E'],False)

def test_fingerprint_changes():
    rows,_=normalize(EXAMPLE); h=fingerprint(rows,['SPT-E']); rows[0]['n60']=22; assert fingerprint(rows,['SPT-E'])!=h; assert fingerprint(rows,['SPT-SU-LIN'])!=fingerprint(rows,['SPT-E'])

def test_reject_wrong_headers_and_extra_variables():
    with pytest.raises(ValueError,match='Cabeceras'): import_records(b'ensayo;foo\nSPT;1\n','bad.csv')
    with pytest.raises(ValueError,match='no pertenece'): normalize([{**EXAMPLE[0],'gsi':40}])

def test_report_docx_and_trace():
    b=run_batch(EXAMPLE,['SPT-E','SPT-SU-LIN'],True); blob=report_docx(b,'Técnico de ejemplo'); d=Document(io.BytesIO(blob)); text='\n'.join(p.text for p in d.paragraphs); assert b['huella'] in text; assert 'SPT-E' in text; assert 'Técnico de ejemplo' in text; assert len(d.tables)==5; assert any('No aplicable' in c.text for t in d.tables for r in t.rows for c in r.cells)

def test_report_rejects_modified_inputs():
    b=run_batch(EXAMPLE,['SPT-E'],True); b['entradas'][0]['n60']=999
    with pytest.raises(ValueError,match='Huella'): report_docx(b)
