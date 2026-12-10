import hashlib
import json
import re
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from motor import calculate, HEADERS, TABLE, ROOT
from perfiles import (VERSION, DEPTH, RAW, USED, SERIES, COLORS, LIMIT, blank, results,
                      plot_rows, load_session, session_bytes, combined, safe_csv,
                      excel_bytes, png_bytes, pdf_bytes, dxf_bytes, text)

st.markdown("")
st.set_page_config(page_title='Geo | Correlaciones N10', page_icon='📐', layout='wide')
st.markdown('''<style>.block-container{max-width:1450px;padding-top:2rem}
[data-testid="stMetric"]{border:1px solid #dce5ed;border-radius:10px;padding:12px}
[data-testid="stSidebar"]{border-right:1px solid #dce5ed}</style>''',unsafe_allow_html=True)
s=st.session_state
if 'assays' not in s:
    s.assays={'P-01':blank()}; s.project=''; s.active='P-01'; s.generation=0; s.editor_revision=0
    s.editor_base={}; s.downloads={}; s.editor_context=None


def reset_editor():
    s.editor_revision+=1; s.editor_base={}; s.downloads={}


with st.sidebar:
    brand=st.selectbox('Cabecera del informe',['GEO','CEMOSA (solo texto)'])
    brand='CEMOSA' if brand.startswith('CEMOSA') else 'GEO'
    st.header('Proyecto y ensayos')
    with st.expander('Abrir sesión JSON'):
        upload=st.file_uploader('Archivo de sesión',type=['json'])
        if st.button('Restaurar sesión',disabled=upload is None):
            try:
                s.project,s.assays=load_session(upload.getvalue()); s.active=next(iter(s.assays)); s.generation+=1; reset_editor(); st.rerun()
            except (ValueError,TypeError,UnicodeError) as e: st.error(str(e))
    s.project=st.text_input('Proyecto / obra',value=s.project,key=f'project_{s.generation}',max_chars=200)
    with st.expander('Añadir o eliminar ensayo'):
        new=st.text_input('Identificador nuevo',max_chars=100).strip()
        if st.button('Añadir ensayo'):
            if not new or new in s.assays or len(s.assays)>=100: st.error('Identificador único obligatorio; máximo 100 ensayos.')
            else:
                s.assays[new]=blank(); s.active=new; s.generation+=1; reset_editor(); st.rerun()
        confirm=st.checkbox('Confirmar eliminación del ensayo activo')
        if st.button('Eliminar ensayo activo',disabled=not confirm or len(s.assays)==1):
            del s.assays[s.active]; s.active=next(iter(s.assays)); s.generation+=1; reset_editor(); st.rerun()
    names=list(s.assays)
    s.active=st.selectbox('Ensayo activo',names,index=names.index(s.active),key=f'active_{s.generation}')
    assay=s.assays[s.active]
    key=f'{s.generation}_{s.active}'
    st.subheader('Profundidades')
    assay['manual']=st.checkbox('Introducir profundidades manualmente',value=assay['manual'],key='manual_'+key)
    assay['start']=st.number_input('Profundidad primera fila (m)',min_value=0.,value=float(assay['start']),step=.1,format='%.3f',key='start_'+key,disabled=assay['manual'])
    assay['step']=st.number_input('Incremento (m)',min_value=.000001,value=float(assay['step']),step=.01,format='%.6f',key='step_'+key,disabled=assay['manual'])
    decimals=st.slider('Decimales visibles',0,4,2)
    soil=st.radio('Suelo a visualizar',['Ambos','Cohesivo','No cohesivo'])
    available=[h for h in HEADERS if soil=='Ambos' or (h.endswith(' C') if soil=='Cohesivo' else h.endswith(' NC'))]
    st.info('N10 = 0 → seis ceros. N10 > 100 → se calcula con 100 y se conserva la entrada.')
    st.caption(LIMIT)

st.caption(f'{brand} / GEOTECNIA / ENSAYOS DE PENETRACIÓN / V{VERSION}')
st.title('Correlaciones N10')
st.markdown('**SPT N30 · Borros · DPSH**'); st.caption('Ensayo activo: '+s.active)
calc_tab, graph_tab, export_tab, qa_tab=st.tabs(['01 · Cálculo','02 · Perfiles','03 · Exportar e informes','04 · Método y validación'])
with calc_tab:
    st.subheader('Datos de entrada')
    st.caption('Escribe o pega desde Excel. Añade filas con + y elimina seleccionándolas. En modo automático la primera fila tiene la profundidad inicial; los huecos conservan su intervalo.')
    with st.expander('Pegar lista / vaciar tabla'):
        pasted=st.text_area('Una columna N10; en modo manual, dos columnas tabuladas: profundidad y N10.',key='paste_'+key)
        a,b=st.columns(2)
        replace=a.button('Cargar lista (sustituir)'); clear=b.button('Vaciar tabla')
        if replace or clear:
            parsed=[]
            if replace and pasted:
                if assay['manual']:
                    for line in pasted.replace('\r','').split('\n'):
                        parts=re.split(r'[\t;]',line)
                        parsed.append({'z':parts[0].strip(),'N10':parts[1].strip()} if len(parts)==2 else {'z':'','N10':line.strip()})
                else:
                    parsed=[{'N10':v.strip(),'z':''} for v in re.split(r'[\n\t;]',pasted.replace('\r',''))]
            if len(parsed)>20000: st.error('Máximo 20 000 filas por ensayo.')
            else: assay['rows']=parsed or blank()['rows']; reset_editor(); st.rerun()
    context=(s.active,assay['manual'])
    if s.get('editor_context') != context:
        reset_editor(); s.editor_context=context
    editor_key=f'editor_{key}_{s.editor_revision}_{assay["manual"]}'
    columns=['z','N10'] if assay['manual'] else ['N10']
    if editor_key not in s.editor_base:
        s.editor_base[editor_key]=pd.DataFrame(assay['rows'],columns=['N10','z'])[columns].copy()
    edited=st.data_editor(s.editor_base[editor_key],num_rows='dynamic',key=editor_key,hide_index=False,height=300,use_container_width=True,
                         column_config={'z':st.column_config.TextColumn('Profundidad (m)'), 'N10':st.column_config.TextColumn('N10 (golpes)')})
    if len(edited)>20000: st.error('Máximo 20 000 filas; reduce la tabla.'); st.stop()
    previous=assay['rows']
    # Preserve manual depths when toggling automatic mode; edits/deletions in automatic mode reset manual depths if rows change.
    rawlist=[text(x)[:200] for x in edited['N10']]
    same=[r['N10'] for r in previous]==rawlist
    assay['rows']=[{'N10':raw,'z':text(edited.iloc[i]['z'])[:200] if assay['manual'] else previous[i]['z'] if same else ''} for i,raw in enumerate(rawlist)]
    out=results(assay)
    a,b,c,d=st.columns(4)
    a.metric('Entradas',int(out[RAW].ne('').sum())); b.metric('Calculadas',int(out[USED].notna().sum()))
    c.metric('Limitadas a 100',int(out['Aviso'].str.contains('limitado a 100',regex=False).sum())); d.metric('Con avisos',int(out['Aviso'].ne('').sum()))
    if out['Aviso'].ne('').any(): st.warning('Revisa los avisos; las entradas originales se conservan.')
    visible=st.multiselect('Columnas de correlaciones',available,default=available,key='visible_'+soil)
    display=out[['Fila',DEPTH,RAW,USED,*visible,'Aviso']]
    st.dataframe(display,hide_index=True,use_container_width=True,column_config={DEPTH:st.column_config.NumberColumn(DEPTH,format='%.3f'),**{h:st.column_config.NumberColumn(h,format=f'%.{decimals}f') for h in [USED,*visible]}})
    st.caption('Método oculto en pantalla, conservado en Excel y CSV. Usa Ctrl+C sobre la selección de celdas para copiar.')
    with st.expander('Copiar resultados como TSV (Excel)'):
        copy=display.copy()
        copy[DEPTH]=copy[DEPTH].map(lambda v: '' if pd.isna(v) else f'{v:.3f}'.replace('.',','))
        for c in copy.select_dtypes(include=['object','string']).columns:
            copy[c]=copy[c].map(lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        st.code(copy.to_csv(index=False,sep='\t',decimal=',',float_format=f'%.{decimals}f'),language=None)

with graph_tab:
    st.subheader('Perfil de penetración')
    selected=st.multiselect('Series del perfil',[RAW,*available],default=[RAW,*available],key='curves_'+soil)
    selected_assays=st.multiselect('Comparar ensayos',list(s.assays),default=[s.active],key='compare_'+key)
    if not selected_assays: selected_assays=[s.active]
    compare=len(selected_assays)>1
    auto=st.checkbox('Escala horizontal automática',value=True)
    xmax=None if auto else st.number_input('Máximo de golpes del eje X',min_value=1.,value=150.,step=10.)
    legend=st.checkbox('Mostrar leyenda',value=True)
    height=st.slider('Altura del perfil (px)',450,1300,800,50)
    fig=go.Figure()
    for i,name in enumerate(selected_assays):
        df=results(s.assays[name])
        for col in selected:
            pts=plot_rows(df,col); color=COLORS[SERIES.index(col)]; label=f'{name} · {col}' if compare else col
            fig.add_scatter(x=[p[0] for p in pts],y=[p[1] for p in pts],name=label,legendgroup=label,mode='lines+markers',connectgaps=False,line=dict(color=color,dash=['solid','dash','dot','dashdot'][i%4]),marker=dict(size=4),customdata=[[p[2],p[3]] for p in pts],hovertemplate='%{x:.2f} golpes<br>%{y:.3f} m<br>%{customdata[0]}<br>%{customdata[1]}<extra>'+label+'</extra>')
            for symbol,flag in [('triangle-up-open','Extrapolado'),('square-open','limitado')]:
                hit=[p for p in pts if p[0] is not None and (flag in p[2] or flag in p[3])]
                if hit: fig.add_scatter(x=[p[0] for p in hit],y=[p[1] for p in hit],mode='markers',marker=dict(symbol=symbol,size=10,color=color),legendgroup=label,showlegend=False,hoverinfo='skip')
    fig.update_layout(template='plotly_white',height=height,showlegend=legend,xaxis=dict(title='Golpes / equivalencias',side='top',rangemode='tozero',range=[0,xmax] if xmax else None),yaxis=dict(title='Profundidad (m)',autorange='reversed'),margin=dict(t=80,b=30),legend=dict(orientation='h',y=-.12))
    if not any(len(results(s.assays[n])) for n in selected_assays): st.info('Introduce valores N10 para visualizar el perfil.')
    st.plotly_chart(fig,use_container_width=True,config={'toImageButtonOptions':{'format':'png','filename':'perfil_N10','scale':2}})
    st.caption('Triángulo: fila extrapolada; cuadrado: fila limitada. Las líneas no unen filas vacías o inválidas. Las correlaciones corresponden a la profundidad del N10, no a mediciones independientes N20/N30. El botón de cámara descarga el perfil comparativo PNG.')
    if not auto: st.warning('El límite del eje puede ocultar puntos; no modifica los datos.')

with export_tab:
    st.subheader('Exportaciones y sesiones')
    session=session_bytes(s.project,s.assays)
    st.download_button('Guardar sesión completa JSON',session,'N10_sesion.json','application/json')
    st.caption('La sesión conserva los datos y ajustes de profundidad de todos los ensayos. Se restaura en la barra lateral; no se guarda permanentemente en el servidor.')
    scope=st.radio('Ámbito de exportación',['Ensayo activo','Todos los ensayos'],horizontal=True)
    subset=s.assays if scope=='Todos los ensayos' else {s.active:assay}
    allout=combined(subset)
    st.caption('Excel/CSV contienen las seis correlaciones, profundidad, ensayo, N10 original y utilizado, Método y Aviso, independientemente de los filtros de pantalla.')
    signature=hashlib.sha256(session+repr((scope,s.active,selected,decimals,xmax,legend,brand)).encode()).hexdigest()
    if s.downloads.get('signature')!=signature: s.downloads={'signature':signature}
    formats=[('Excel','xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',lambda:excel_bytes(allout,s.project,decimals,subset)),('CSV','csv','text/csv',lambda:safe_csv(allout)),('Informe PDF A4','pdf','application/pdf',lambda:pdf_bytes(subset,selected,s.project,xmax,legend,brand)),('Perfil PNG (activo)','png','image/png',lambda:png_bytes(out,selected,s.active,xmax,legend,brand)),('Perfil DXF (activo)','dxf','application/dxf',lambda:dxf_bytes(out,selected))]
    for label,ext,mime,create in formats:
        c1,c2=st.columns(2)
        if c1.button('Preparar '+label,disabled=allout.empty if ext in ('xlsx','csv','pdf') else out.empty or not selected,key='make_'+ext):
            try:
                with st.spinner('Generando archivo…'): s.downloads[ext]=create()
            except Exception as e: st.error(f'No se pudo generar {label}: {e}')
        if ext in s.downloads: c2.download_button('Descargar '+label,s.downloads[ext],'N10_'+ext+'.'+ext,mime,key='download_'+ext)
    st.caption('PDF: perfil A4 por ensayo y anexo de resultados. DXF: X = golpes, Y = −profundidad (m), capas por serie; unidades mixtas, no es una geometría de obra a escala.')

with qa_tab:
    st.subheader('Método y control de calidad')
    st.markdown('''- Fuente: Correlaciones_N10.xlsx, Tabla!A6:G55 (50 nodos).
- Interpolación lineal entre nodos; hueco 25–51 sin datos originales.
- Extrapolación por ajuste de mínimos cuadrados de 51–75, hasta 100.
- Cero devuelve seis ceros; >100 usa 100; negativos, no finitos y 0 < N10 < 1 no se calculan.''')
    ref=json.loads((ROOT/'referencia.json').read_text(encoding='utf-8'))
    errors=[abs(a-b) for r in ref['casos'] for a,b in zip(calculate(r[0])[1],r[1:])]; err=max(errors)
    (st.success if err<=1e-8 else st.error)(f'Regresión frente a Excel guardado: {len(errors)} valores; error máximo {err:.3g}; tolerancia 1e-8.')
    st.warning(LIMIT+' Se conservan las anomalías 12–13, 20–21 y 63. No se ha contrastado con ensayos de campo ni recalculado el Excel.')
    corr=go.Figure()
    for j,h in enumerate(HEADERS):
        for k,(xs,dash) in enumerate([(list(range(1,26)),'solid'),([25,51],'dot'),(list(range(51,76)),'solid'),([75.000001,100],'dash')]):
            corr.add_scatter(x=xs,y=[calculate(x)[1][j] for x in xs],name=h,legendgroup=h,showlegend=k==0,mode='lines+markers' if k in (0,2) else 'lines',line=dict(color=COLORS[j+1],dash=dash))
    corr.add_vrect(x0=25,x1=51,fillcolor='#f59e0b',opacity=.08,line_width=0); corr.add_vrect(x0=75,x1=100,fillcolor='#dc2626',opacity=.06,line_width=0)
    corr.update_layout(xaxis_title='N10 (golpes)',yaxis_title='Golpes equivalentes',template='plotly_white',height=480)
    st.plotly_chart(corr,use_container_width=True)
    st.caption('Punteado: interpolación del hueco; discontinuo: extrapolación.')
    st.dataframe(pd.DataFrame(TABLE,columns=['N10',*HEADERS]),hide_index=True,use_container_width=True)
    st.caption('SHA-256 del Excel fuente: '+ref['sha256'])
