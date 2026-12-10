"""Perfiles, sesiones y salidas; el motor de correlaciones no se modifica."""
import io
import json
import math
import pandas as pd
from motor import calculate, HEADERS, TABLE

VERSION = '1.2.0'
DEPTH = 'Profundidad (m)'
RAW = 'N10 introducido'
USED = 'N10 utilizado'
SERIES = [RAW, *HEADERS]
COLS = ['Fila', DEPTH, RAW, USED, *HEADERS, 'Método', 'Aviso']
LIMIT = 'Correlaciones empíricas del Excel; equipo N10 y fuente bibliográfica sin confirmar. No son mediciones directas.'
COLORS = ['#263746','#1761a0','#69a9d0','#a85713','#e0a62b','#087858','#64b69a']


def number(value):
    try:
        x = float(str(value).strip().replace(',', '.'))
        return x if math.isfinite(x) else None
    except (ValueError, TypeError, OverflowError):
        return None


def text(value):
    return '' if value is None or pd.isna(value) else str(value).strip()


def blank():
    return {'start': 0.0, 'step': 0.1, 'manual': False, 'rows': [{'N10':'','z':''} for _ in range(10)]}


def results(assay):
    start, step = number(assay['start']), number(assay['step'])
    if start is None or step is None or start < 0 or step <= 0:
        raise ValueError('Profundidad inicial no negativa e incremento positivo.')
    rows, previous = [], None
    for i, row in enumerate(assay['rows']):
        raw, zraw = text(row['N10']), text(row['z'])
        if not raw and not (assay['manual'] and zraw):
            continue
        z = number(zraw) if assay['manual'] else round(start + i*step, 9)
        n, vals, method, warn = calculate(raw)
        if z is None or z < 0:
            z = None
            warn += ' Profundidad inválida o ausente.'
        elif previous is not None and z <= previous:
            warn += ' Profundidad repetida o no creciente; excluida del perfil.'
            z = None
        if z is not None:
            previous = z
        rows.append([i+1, z, raw, n, *vals, method, warn.strip()])
    return pd.DataFrame(rows, columns=COLS)


def plot_rows(df, name):
    """Segment breaks for empty/invalid rows; never draw across unobserved gaps."""
    points, last = [], None
    for _, row in df.iterrows():
        i = row['Fila']
        if last is not None and i != last+1:
            points.append((None,None,'',''))
        last = i
        x = number(row[name])
        z = number(row[DEPTH])
        if x is None or z is None or number(row[USED]) is None:
            points.append((None,None,'',''))
        else:
            points.append((x,z,row['Método'],row['Aviso']))
    return points


def load_session(raw):
    if len(raw) > 5_000_000:
        raise ValueError('Sesión demasiado grande (máximo 5 MB).')
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get('schema') != 1 or not isinstance(obj.get('assays'), dict):
        raise ValueError('Formato de sesión no reconocido.')
    assays = obj['assays']
    if not 1 <= len(assays) <= 100:
        raise ValueError('Se permiten entre 1 y 100 ensayos.')
    clean = {}
    for key, a in assays.items():
        if not isinstance(key,str) or not key.strip() or len(key)>100 or not isinstance(a,dict):
            raise ValueError('Identificación de ensayo inválida.')
        start, step = number(a.get('start')), number(a.get('step'))
        rows = a.get('rows')
        if start is None or start < 0 or step is None or step < .000001 or not isinstance(a.get('manual'),bool) or not isinstance(rows,list) or len(rows)>20000:
            raise ValueError('Configuración o filas inválidas.')
        normalized = []
        for row in rows:
            if not isinstance(row,dict) or not all(isinstance(row.get(k),(str,int,float,type(None))) for k in ('N10','z')):
                raise ValueError('Fila inválida.')
            normalized.append({k:text(row.get(k))[:200] for k in ('N10','z')})
        clean[key]={'start':start,'step':step,'manual':a['manual'],'rows':normalized}
    project = obj.get('project','')
    if not isinstance(project,str): raise ValueError('Proyecto inválido.')
    return project[:200], clean


def session_bytes(project, assays):
    return json.dumps({'schema':1,'project':project,'assays':assays},ensure_ascii=False,allow_nan=False).encode('utf-8')


def combined(assays):
    return pd.concat([results(a).assign(Ensayo=k) for k,a in assays.items()],ignore_index=True)[['Ensayo',*COLS]]


def safe_csv(df):
    copy = df.copy()
    for c in copy.select_dtypes(include=['object','string']).columns:
        copy[c] = copy[c].map(lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
    return copy.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig')


def excel_bytes(df, project, decimals, assays):
    from openpyxl.styles import Font, PatternFill
    buf = io.BytesIO()
    with pd.ExcelWriter(buf,engine='openpyxl') as writer:
        df.to_excel(writer,index=False,sheet_name='Resultados')
        pd.DataFrame(TABLE,columns=['N10',*HEADERS]).to_excel(writer,index=False,sheet_name='Tabla original')
        pd.DataFrame([{'Proyecto':project,'Ensayo':k,'Inicial (m)':a['start'],'Incremento (m)':a['step'],'Modo':'Manual' if a['manual'] else 'Automático','Versión':VERSION,'Limitaciones':LIMIT} for k,a in assays.items()]).to_excel(writer,index=False,sheet_name='Metadatos')
        for ws in writer.book.worksheets:
            ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
            for cell in ws[1]:
                cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='183B56')
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width=min(65,max(15,max(len(str(c.value or '')) for c in col)+2))
                for c in col:
                    if c.data_type=='f': c.data_type='s'
                    if isinstance(c.value,float): c.number_format='0.'+'0'*decimals if decimals else '0'
                    if c.row>1 and ws.cell(1,c.column).value in (DEPTH,'Inicial (m)','Incremento (m)') and isinstance(c.value,(float,int)): c.number_format='0.000'
    return buf.getvalue()


def profile_figure(df, selected, title, xmax=None, legend=True, brand='GEO'):
    from matplotlib.figure import Figure
    fig=Figure(figsize=(8.27,11.69),layout='constrained')
    ax=fig.subplots()
    for name in selected:
        points=plot_rows(df,name)
        color=COLORS[SERIES.index(name)]
        ax.plot([p[0] for p in points],[p[1] for p in points],label=name,color=color,marker='.',markersize=3)
        for symbol, flag in [('^','Extrapolado'),('s','limitado')]:
            hit=[p for p in points if p[0] is not None and (flag in p[2] or flag in p[3])]
            if hit: ax.scatter([p[0] for p in hit],[p[1] for p in hit],marker=symbol,facecolors='none',edgecolors=color,s=35)
    ax.set(title=title,xlabel='Golpes / equivalencias',ylabel='Profundidad (m)')
    ax.xaxis.tick_top(); ax.xaxis.set_label_position('top'); ax.invert_yaxis(); ax.set_xlim(left=0,right=xmax); ax.grid(alpha=.22)
    if legend and selected: ax.legend(loc='best',fontsize=8)
    fig.suptitle(brand+' | N10',fontsize=14,color='#183B56')
    fig.text(.04,.007,'Triángulo: extrapolación · cuadrado: límite 100. '+LIMIT,fontsize=7,wrap=True)
    return fig


def png_bytes(df, selected, title, xmax=None, legend=True, brand='GEO'):
    buf=io.BytesIO(); profile_figure(df,selected,title,xmax,legend,brand).savefig(buf,format='png',dpi=180); return buf.getvalue()


def pdf_bytes(assays, selected, project, xmax=None, legend=True, brand='GEO'):
    if sum(len(a['rows']) for a in assays.values()) > 3000:
        raise ValueError('Informe PDF limitado a 3000 filas por exportación; divide por ensayo o utiliza Excel/CSV.')
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure
    buf=io.BytesIO()
    with PdfPages(buf) as pdf:
        for name,a in assays.items():
            df=results(a)
            pdf.savefig(profile_figure(df,selected,project+' | '+name,xmax,legend,brand))
            # A4 annex with numerical results and method, paginated; complete warnings in Excel/CSV.
            for offset in range(0,len(df),30):
                fig=Figure(figsize=(11.69,8.27)); ax=fig.subplots(); ax.axis('off')
                part=df.iloc[offset:offset+30][[DEPTH,RAW,USED,*HEADERS,'Método']].copy()
                for c in part.columns:
                    part[c]=part[c].map(lambda v: '' if pd.isna(v) else f'{v:.3f}' if isinstance(v,float) else str(v)[:32])
                table=ax.table(cellText=part.values,colLabels=part.columns,loc='center',cellLoc='center'); table.auto_set_font_size(False); table.set_fontsize(7); table.scale(1,1.3)
                ax.set_title(f'{brand} | {project} | {name} | Filas {offset+1}–{offset+len(part)}',fontsize=12)
                fig.text(.05,.035,LIMIT,fontsize=8,wrap=True)
                pdf.savefig(fig)
    return buf.getvalue()


def dxf_bytes(df, selected):
    import ezdxf
    doc=ezdxf.new('R2010'); doc.units=0; msp=doc.modelspace()
    for name in selected:
        layer='N10' if name==RAW else name.replace(' ','_')
        doc.layers.new(layer,dxfattribs={'color':SERIES.index(name)+1})
        segment=[]
        def flush():
            if len(segment)>1: msp.add_lwpolyline(segment,dxfattribs={'layer':layer})
            elif segment: msp.add_point((*segment[0],0),dxfattribs={'layer':layer})
            segment.clear()
        for x,z,_,_ in plot_rows(df,name):
            if x is None: flush()
            else: segment.append((x,-z))
        flush()
    msp.add_text('X = golpes; Y = -profundidad (m); escala mixta; correlaciones empíricas',dxfattribs={'height':0.2})
    buf=io.StringIO(); doc.write(buf); return buf.getvalue().encode('utf-8')
