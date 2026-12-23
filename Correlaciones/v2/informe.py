"""Generación de DOCX a partir de una instantánea de cálculo trazable."""
from io import BytesIO
from collections import Counter
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from gestion import flat_results, fingerprint
from motor import FIELDS, METHODS

def report_docx(payload, tecnico=''):
    if fingerprint(payload['entradas'],payload['metodos'])!=payload['huella']: raise ValueError('Huella de entradas no válida')
    if len(payload['resultados'])>3000: raise ValueError('DOCX limitado a 3000 evaluaciones; use CSV/JSON o filtre la campaña')
    d=Document(); sec=d.sections[0]; sec.page_width=Cm(21); sec.page_height=Cm(29.7); sec.top_margin=Cm(2); sec.bottom_margin=Cm(2); sec.left_margin=Cm(2); sec.right_margin=Cm(2)
    style=d.styles['Normal']; style.font.name='Calibri'; style.font.size=Pt(10)
    for name in ('Title','Heading 1','Heading 2'): d.styles[name].font.color.rgb=RGBColor.from_string('17665C')
    sec.header.paragraphs[0].text='GEOCORR  /  INFORME DE CORRELACIONES'
    sec.footer.paragraphs[0].text='Estimaciones orientativas · revisión técnica pendiente'
    d.add_heading('Informe de correlaciones geotécnicas',0)
    d.add_paragraph('Versión aplicación: '+payload['version_app']+' | Motor: '+payload['version_motor'])
    d.add_paragraph('Fecha UTC: '+payload['fecha_utc']); d.add_paragraph('Técnico: '+(tecnico.strip() or 'No indicado'))
    d.add_paragraph('Huella SHA-256 de entradas y métodos: '+payload['huella'])
    d.add_paragraph('No constituye un estudio geotécnico ni determina valores característicos o de cálculo. Los resultados empíricos requieren contraste local. No se han adoptado parámetros automáticamente.')
    counts=Counter(r['estado'] for r in payload['resultados']); d.add_paragraph(f"Registros: {len(payload['entradas'])} | Evaluaciones: {len(payload['resultados'])} | "+' · '.join(f'{k}: {v}' for k,v in counts.items()))
    def table(headers, rows):
        t=d.add_table(rows=1,cols=len(headers)); t.style='Light Shading Accent 1'
        for c,v in zip(t.rows[0].cells,headers): c.text=v
        tr=t.rows[0]._tr.get_or_add_trPr(); tr.append(OxmlElement('w:tblHeader'))
        for row in rows:
            rr=t.add_row(); rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for c,v in zip(rr.cells,row): c.text='' if v is None else str(v)
        return t
    d.add_heading('1. Entradas de campaña',1)
    for r in payload['entradas']:
        d.add_heading(f"{r['registro_id']} · {r['sondeo']}",2)
        d.add_paragraph(f"Proyecto: {r['proyecto']} | Profundidad: {r['profundidad_m']} m | UG: {r['unidad_geotecnica']} | Ensayo: {r['ensayo']}")
        table(['Variable','Unidad','Valor'],[(FIELDS[k].label,FIELDS[k].unit,v) for k,v in r.items() if k in FIELDS and v is not None]);
        if r['observaciones']: d.add_paragraph('Observaciones: '+r['observaciones'])
    d.add_heading('2. Métodos y resultados',1)
    for mid in payload['metodos']:
        m=METHODS[mid]; rs=[r for r in payload['resultados'] if r['id']==mid]
        if not rs: continue
        d.add_heading(mid+' · '+m.name,2); d.add_paragraph('Expresión: '+m.formula); d.add_paragraph('Fuente: '+m.source+' | '+m.ref); d.add_paragraph('Dominio: '+m.domain)
        table(['Registro','Resultado ('+m.unit+')','Estado','Advertencias'],[(r['registro']['registro_id'],None if r['valor'] is None else f"{r['valor']:.6g}",r['estado'],'; '.join(r['advertencias'])) for r in rs])
    if payload['incidencias']:
        d.add_heading('3. Incidencias de entrada',1); table(['Registro','Campo','Mensaje'],[(x['registro_id'],x['campo'],x['mensaje']) for x in payload['incidencias']])
    d.add_paragraph('Revisión y firma del técnico competente: ______________________________')
    b=BytesIO(); d.save(b); return b.getvalue()
