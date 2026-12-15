"""Entrada por lotes, validación estructural y trazabilidad (sin Streamlit)."""
from __future__ import annotations
import csv
import hashlib
import io
import json
import math
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from motor import FIELDS, METHODS, VERSION, evaluate

APP_VERSION='2.1.0-beta'
META=('registro_id','proyecto','sondeo','profundidad_m','unidad_geotecnica','ensayo','observaciones')
MAX_ROWS=5000
MAX_BYTES=10*1024*1024
MAX_EVAL=30000
# Solo se agrupan denominaciones equivalentes del mismo ensayo. No se encadenan estimaciones.
ALIASES={'CPT/CPTu':('CPT','CPTu'), 'CPTu':('CPTu',), 'DMT → PMT':('DMT',),
         'Placa / cimentación':('Placa de carga','Cimentación'), 'Edómetro / hidráulica':('Edómetro','Hidráulica')}
def origins(method):
    return ALIASES.get(method.test,(method.test,))
ASSAYS=tuple(sorted({a for m in METHODS.values() for a in origins(m)}))
def fields_for(assay):
    if assay not in ASSAYS: raise ValueError('Ensayo no reconocido: '+str(assay))
    return tuple(k for k in FIELDS if any(assay in origins(m) and k in m.fields for m in METHODS.values()))
def columns_for(assay): return META+fields_for(assay)
def blank(value): return value is None or (isinstance(value,str) and not value.strip()) or (isinstance(value,float) and math.isnan(value))
def clean_text(v):
    if blank(v): return ''
    if isinstance(v,(dict,list,tuple,bool)): raise ValueError('Se esperaba texto escalar')
    if any(ord(c)<32 and c not in '\t\n\r' for c in str(v)): raise ValueError('Caracteres de control no permitidos')
    if len(str(v))>2000: raise ValueError('Texto demasiado largo (máximo 2000 caracteres)')
    return str(v).strip()
def number(v):
    if blank(v): return None
    if isinstance(v,bool): raise ValueError('Valor lógico no es un número')
    if isinstance(v,str):
        v=v.strip()
        if ',' in v:
            if '.' in v or v.count(',')!=1: raise ValueError('Separadores numéricos ambiguos; no usar miles')
            v=v.replace(',','.')
    x=float(v)
    if not math.isfinite(x): raise ValueError('Número no finito')
    return x

def normalize(rows, assay=None):
    """Devuelve registros canónicos e incidencias sin corregir ni eliminar filas válidas."""
    if len(rows)>MAX_ROWS: raise ValueError(f'Máximo {MAX_ROWS} registros')
    out=[]; issues=[]
    for i,r in enumerate(rows,1):
        if not isinstance(r,dict): raise ValueError(f'Fila {i}: se esperaba un objeto')
        if all(blank(v) for v in r.values()): continue
        unknown=set(r)-set(META)-set(FIELDS)
        if unknown: raise ValueError(f'Fila {i}: columnas desconocidas {sorted(unknown)}')
        a=clean_text(r.get('ensayo')) or assay or ''
        if a not in ASSAYS or (assay and a!=assay): raise ValueError(f'Fila {i}: ensayo incompatible: {a}')
        row={k:clean_text(r.get(k)) for k in META if k!='profundidad_m'}; row['ensayo']=a
        for k in ('registro_id','proyecto','sondeo'):
            if not row[k]: issues.append({'fila':i,'registro_id':row['registro_id'],'campo':k,'mensaje':'Obligatorio','bloqueante':True})
        def issue(k,msg,block=False): issues.append({'fila':i,'registro_id':row['registro_id'],'campo':k,'mensaje':str(msg),'bloqueante':block})
        try:
            d=number(r.get('profundidad_m'))
            if d is not None and d<0: raise ValueError('Profundidad negativa')
            row['profundidad_m']=d
        except (ValueError,TypeError,OverflowError) as e:
            row['profundidad_m']=clean_text(r.get('profundidad_m')); issue('profundidad_m',e,True)
        for k in fields_for(a):
            v=r.get(k); spec=FIELDS[k]
            if blank(v): row[k]=None; continue
            try:
                if spec.options:
                    v=clean_text(v)
                    if v not in spec.options: raise ValueError('Opción no reconocida')
                else:
                    v=number(v)
                    if (spec.low is not None and v<spec.low) or (spec.high is not None and v>spec.high): raise ValueError('Fuera de límites físicos del campo')
                row[k]=v
            except (ValueError,TypeError,OverflowError) as e:
                row[k]=clean_text(r.get(k)); issue(k,e)
        for k in set(r)-set(columns_for(a)):
            if not blank(r[k]): raise ValueError(f'Fila {i}: {k} no pertenece al ensayo {a}; no se descarta silenciosamente')
        out.append(row)
    counts=Counter(r['registro_id'] for r in out if r['registro_id'])
    for r in out:
        if counts[r['registro_id']]>1: issues.append({'fila':None,'registro_id':r['registro_id'],'campo':'registro_id','mensaje':'Identificador duplicado','bloqueante':True})
    return out,issues

def fingerprint(rows, ids):
    return hashlib.sha256(json.dumps([APP_VERSION,VERSION,rows,list(ids)],ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()

def run_batch(rows, ids, confirmed):
    rows,issues=normalize(rows)
    if any(x['bloqueante'] for x in issues): raise ValueError('Corrija incidencias estructurales bloqueantes')
    ids=list(dict.fromkeys(ids))
    if not ids or any(i not in METHODS for i in ids): raise ValueError('Selección de métodos inválida')
    if not confirmed: raise ValueError('Debe confirmar las entradas y las hipótesis')
    if sum(1 for r in rows for i in ids if r['ensayo'] in origins(METHODS[i]))>MAX_EVAL: raise ValueError('Demasiadas evaluaciones; reduzca la selección')
    results=[]
    for r in rows:
        for mid in ids:
            m=METHODS[mid]
            if r['ensayo'] not in origins(m): continue
            raw={k:r.get(k) for k in m.fields}
            # Un campo numérico fuera de dominio no puede ser convertido por el motor; este lo rechaza.
            result=evaluate(mid,raw,confirmed)
            result['registro']={k:r[k] for k in META}; results.append(result)
    return {'version_app':APP_VERSION,'version_motor':VERSION,'huella':fingerprint(rows,ids),'fecha_utc':datetime.now(timezone.utc).isoformat(),'metodos':ids,'entradas':rows,'incidencias':issues,'resultados':results}

def _limit(data):
    if len(data)>MAX_BYTES: raise ValueError('Archivo demasiado grande (10 MB)')

def _headers(seq):
    h=[clean_text(x) for x in seq]
    if not h or any(not x for x in h) or len(set(h))!=len(h): raise ValueError('Cabeceras vacías o duplicadas')
    if not set(h)<=set(META+tuple(FIELDS)): raise ValueError('Cabeceras desconocidas; use la plantilla: '+str(sorted(set(h)-set(META+tuple(FIELDS)))))
    return h

def import_records(data, filename, assay=None):
    _limit(data); ext=Path(filename).suffix.lower()
    if ext=='.json':
        obj=json.loads(data.decode('utf-8-sig'),parse_constant=lambda x: (_ for _ in ()).throw(ValueError('JSON no finito')))
        if isinstance(obj,dict): obj=obj.get('entradas')
        if not isinstance(obj,list): raise ValueError('JSON: lista de registros o exportación con entradas')
        return normalize(obj,assay)
    if ext in ('.csv','.tsv','.txt'):
        text=data.decode('utf-8-sig'); sample=text[:8192]
        try: dialect=csv.Sniffer().sniff(sample,delimiters=';,\t')
        except csv.Error: dialect=csv.excel_tab if '\t' in sample else csv.excel
        reader=csv.reader(io.StringIO(text),dialect); h=_headers(next(reader,[])); rows=[]
        for row in reader:
            if not any(str(v).strip() for v in row): continue
            if len(row)!=len(h): raise ValueError('Número de columnas incorrecto en línea '+str(reader.line_num))
            rows.append(dict(zip(h,row)))
            if len(rows)>MAX_ROWS: raise ValueError('Demasiadas filas')
        return normalize(rows,assay)
    if ext=='.xlsx':
        from openpyxl import load_workbook
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist())>80*1024*1024 or len(z.infolist())>1000: raise ValueError('XLSX descomprimido demasiado grande')
            if any('vbaproject' in x.filename.lower() for x in z.infolist()): raise ValueError('Macros no admitidas')
        wb=load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
        try:
            if 'datos' not in wb.sheetnames: raise ValueError('Use una hoja llamada datos (plantilla GeoCorr)')
            ws=wb['datos']; ws.reset_dimensions(); it=ws.iter_rows(); first=next(it,()); h=_headers([c.value for c in first]); rows=[]
            for rownum,cells in enumerate(it,2):
                if rownum>MAX_ROWS+1 or len(cells)>len(META)+len(FIELDS): raise ValueError('Hoja demasiado grande')
                if any(c.data_type in ('f','e') for c in cells): raise ValueError('No se admiten fórmulas ni errores de Excel; pegar valores')
                v=[c.value for c in cells]
                if all(blank(x) for x in v): continue
                if len(v)>len(h) and any(not blank(x) for x in v[len(h):]): raise ValueError('Datos sin cabecera')
                rows.append(dict(zip(h,v)))
                if len(rows)>MAX_ROWS: raise ValueError('Demasiadas filas')
            return normalize(rows,assay)
        finally: wb.close()
    raise ValueError('Formato no admitido: use XLSX, CSV, TSV o JSON')

def safe_cell(v):
    # Evita ejecución de fórmulas al abrir CSV en una hoja de cálculo.
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')): return "'"+v
    return v

def csv_bytes(rows,headers):
    s=io.StringIO(); w=csv.DictWriter(s,fieldnames=headers,extrasaction='ignore',delimiter=';'); w.writeheader()
    for r in rows: w.writerow({k:safe_cell(v) for k,v in r.items()})
    return s.getvalue().encode('utf-8-sig')

def template_xlsx(assay):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb=Workbook(); ws=wb.active; ws.title='datos'; cols=columns_for(assay); ws.append(cols); ws.freeze_panes='H2'
    info=wb.create_sheet('diccionario'); info.append(['Campo','Descripción','Unidad','Opciones / notas'])
    for k in cols:
        f=FIELDS.get(k); info.append([k,f.label if f else k,f.unit if f else ('m' if k=='profundidad_m' else '—'),' | '.join(f.options) if f and f.options else ('Ensayo: '+assay if k=='ensayo' else '')])
    for sh in (ws,info):
        for c in sh[1]: c.font=Font(color='FFFFFF',bold=True); c.fill=PatternFill('solid',fgColor='17665C')
        for idx,c in enumerate(sh[1],1): sh.column_dimensions[get_column_letter(idx)].width=min(45,max(18,len(str(c.value))+3))
    info.column_dimensions['B'].width=45; info.column_dimensions['D'].width=85
    b=io.BytesIO(); wb.save(b); return b.getvalue()

def flat_results(payload):
    return [{**r['registro'],'metodo':r['id'],'grupo':r['grupo'],'parametro':r['parametro'],'unidad':r['unidad'],'valor':r['valor'],'estado':r['estado'],'advertencias':'; '.join(r['advertencias'])} for r in payload['resultados']]

def profile_series(payload):
    """No une sondeos, unidades geotécnicas, métodos ni magnitudes; solo observaciones."""
    groups={}
    for r in flat_results(payload):
        if r['valor'] is None or r['profundidad_m'] is None: continue
        key=tuple(r[k] for k in ('proyecto','sondeo','unidad_geotecnica','parametro','unidad','metodo'))
        groups.setdefault(key,[]).append(r)
    return {k:sorted(v,key=lambda x:x['profundidad_m']) for k,v in groups.items()}

EXAMPLE=[{'registro_id':'S01-03','proyecto':'EJEMPLO SINTÉTICO','sondeo':'S-01','profundidad_m':3,'unidad_geotecnica':'UG-1','ensayo':'SPT','nraw':15,'n60':12,'soil':'Arena limpia','history':'NC'},
         {'registro_id':'S01-06','proyecto':'EJEMPLO SINTÉTICO','sondeo':'S-01','profundidad_m':6,'unidad_geotecnica':'UG-1','ensayo':'SPT','nraw':24,'n60':20,'soil':'Arena limpia','history':'NC'},
         {'registro_id':'S02-03','proyecto':'EJEMPLO SINTÉTICO','sondeo':'S-02','profundidad_m':3,'unidad_geotecnica':'UG-2','ensayo':'SPT','nraw':30,'n60':25,'soil':'Arena con finos','history':'Desconocido'}]
