"""GeoCorr v2.1: campaña, cálculo manual, perfiles e informes."""
import json
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from motor import GROUPS, METHODS, FIELDS, VERSION
from gestion import (APP_VERSION,META,ASSAYS,EXAMPLE,columns_for,origins,normalize,import_records,
                     csv_bytes,template_xlsx,run_batch,flat_results,profile_series,fingerprint)
from informe import report_docx
from app_manual import manual

st.set_page_config(page_title='GeoCorr v2.1',layout='wide')
st.title('GeoCorr · Correlaciones geotécnicas')
st.caption(f'{APP_VERSION} | Motor {VERSION} | Estimaciones orientativas, no valores de proyecto automáticos.')
for k,v in {'records':[],'epoch':0,'batch':None,'report':None,'notice':''}.items():
    if k not in st.session_state: st.session_state[k]=v

def save(rows):
    normalized,issues=normalize(rows)
    st.session_state.records=normalized
    st.session_state.batch=None
    st.session_state.report=None
    st.session_state.epoch+=1
    st.session_state.notice=f'{len(normalized)} registros guardados en sesión; resultados invalidados.'
    st.rerun()

def json_bytes(obj): return json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
def frame(rows,cols): return pd.DataFrame([{k:None if r.get(k) is None else str(r.get(k)) for k in cols} for r in rows],columns=cols).astype('string')
page=st.sidebar.radio('Navegación',['Datos de campaña','Cálculo por lotes','Resultados y perfiles','Cálculo manual','Catálogo y auditoría','Metodología'])
st.sidebar.caption(f"{len(st.session_state.records)} registros en sesión")
if st.session_state.notice:
    st.success(st.session_state.notice); st.session_state.notice=''

if page=='Datos de campaña':
    st.header('1. Datos de campaña')
    st.caption('Introduzca cada ensayo una sola vez. Los cambios se guardan al pulsar el botón del editor. No hay persistencia en servidor: descargue el JSON de campaña.')
    assay=st.selectbox('Ensayo para tabla y plantilla',ASSAYS)
    cols=columns_for(assay)
    a,b=st.columns(2)
    a.download_button('Plantilla Excel',template_xlsx(assay),f'plantilla_{assay}.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    b.download_button('Plantilla CSV',csv_bytes([],cols),f'plantilla_{assay}.csv','text/csv')
    with st.expander('Diccionario de variables y unidades'):
        st.dataframe(pd.DataFrame([{'campo':k,'descripción':FIELDS[k].label,'unidad':FIELDS[k].unit,'opciones':' | '.join(FIELDS[k].options)} for k in cols if k in FIELDS]),hide_index=True)
    subset=[r for r in st.session_state.records if r['ensayo']==assay]
    others=[r for r in st.session_state.records if r['ensayo']!=assay]
    st.caption('Puede pegar celdas desde Excel en la tabla. Identificador único en toda la campaña; proyecto y sondeo obligatorios. Profundidad en metros, positiva hacia abajo. Se admite punto o coma decimal sin separadores de miles.')
    config={k:st.column_config.TextColumn(f'{k} · {FIELDS[k].label} [{FIELDS[k].unit}]') for k in cols if k in FIELDS and not FIELDS[k].options}
    config.update({k:st.column_config.SelectboxColumn(f'{k} · {FIELDS[k].label}',options=list(FIELDS[k].options)) for k in cols if k in FIELDS and FIELDS[k].options})
    config['ensayo']=None
    with st.form('editor_'+assay+str(st.session_state.epoch)):
        edited=st.data_editor(frame(subset,cols),num_rows='dynamic',column_config=config,hide_index=True,use_container_width=True,key='grid_'+assay+str(st.session_state.epoch))
        commit=st.form_submit_button('Guardar cambios de esta tabla',type='primary')
    if commit:
        try:
            incoming=edited.astype(object).where(pd.notna(edited),None).to_dict('records')
            part,_=normalize(incoming,assay); save(others+part)
        except (ValueError,TypeError) as e: st.error(str(e))
    st.subheader('Importar archivos o texto tabulado')
    mode=st.radio('Origen',['Archivo Excel, CSV, TSV o JSON','Pegar tabla con cabeceras'],horizontal=True)
    if mode=='Archivo Excel, CSV, TSV o JSON':
        up=st.file_uploader('Seleccione archivo',type=['xlsx','csv','tsv','txt','json']); data=up.getvalue() if up else None; name=up.name if up else ''
    else:
        pasted=st.text_area('Pegue desde Excel incluyendo cabeceras exactas de la plantilla'); data=pasted.encode('utf-8') if pasted.strip() else None; name='pegado.tsv'
    default_assay=st.checkbox('Si no hay columna ensayo, usar el ensayo seleccionado (solo archivos de ese ensayo)')
    if data:
        try:
            imported,issues=import_records(data,name,assay if default_assay else None)
            st.write(f'{len(imported)} filas listas para revisión'); st.dataframe(pd.DataFrame(imported).head(30),hide_index=True)
            if issues: st.dataframe(pd.DataFrame(issues),hide_index=True)
            action=st.radio('Acción',['Añadir a campaña','Reemplazar toda la campaña'],key='import_action')
            if st.button('Confirmar importación',disabled=not imported): save(st.session_state.records+imported if action.startswith('Añadir') else imported)
        except Exception as e: st.error(f'No se ha importado nada: {e}')
    if st.button('Añadir ejemplo sintético SPT',disabled=any(r['registro_id'] in {x['registro_id'] for x in EXAMPLE} for r in st.session_state.records)): save(st.session_state.records+EXAMPLE)
    st.subheader('Campaña guardada')
    records,issues=normalize(st.session_state.records)
    st.dataframe(pd.DataFrame(records).reindex(columns=META),hide_index=True,use_container_width=True)
    if issues: st.warning('Revise las incidencias. Las estructurales bloquean el cálculo; las de variables se evalúan por método.'); st.dataframe(pd.DataFrame(issues),hide_index=True)
    st.download_button('Guardar copia de campaña (JSON)',json_bytes({'version':APP_VERSION,'entradas':records}),'campana.json','application/json')
    st.download_button('Exportar campaña CSV',csv_bytes(records,META+tuple(FIELDS)),'campana.csv','text/csv')
    with st.expander('Vaciar campaña'):
        clear=st.checkbox('Confirmo el borrado de todos los registros de esta sesión')
        if st.button('Vaciar',disabled=not clear): save([])

elif page=='Cálculo por lotes':
    st.header('2. Calcular correlaciones')
    records,issues=normalize(st.session_state.records)
    if not records: st.info('Introduzca o importe datos en Datos de campaña.'); st.stop()
    if any(x['bloqueante'] for x in issues): st.error('Corrija identificadores, proyecto, sondeo y profundidad antes de calcular.'); st.dataframe(pd.DataFrame(issues)); st.stop()
    projects=st.multiselect('Proyectos',sorted({r['proyecto'] for r in records}),default=sorted({r['proyecto'] for r in records}))
    rows=[r for r in records if r['proyecto'] in projects]
    points=st.multiselect('Sondeos / puntos',sorted({r['sondeo'] for r in rows}),default=sorted({r['sondeo'] for r in rows}))
    rows=[r for r in rows if r['sondeo'] in points]
    groups=st.multiselect('Grupos de formulaciones',range(1,13),default=list(range(1,13)),format_func=lambda n:f'{n:02d} · {GROUPS[n-1]}')
    pool=[m for m in METHODS.values() if m.group in groups and any(r['ensayo'] in origins(m) for r in rows)]
    ids=st.multiselect('Métodos a aplicar',[m.id for m in pool],format_func=lambda i:f'{i} · {METHODS[i].name} ({METHODS[i].unit})')
    if not ids: st.info('Seleccione uno o varios métodos. Solo se ofrecen los compatibles con los ensayos cargados.'); st.stop()
    for i in ids:
        m=METHODS[i]
        with st.expander(i+' · '+m.name):
            st.write(m.formula); st.write(m.domain); st.caption(m.source+' | '+m.ref)
    st.caption(f'{len(rows)} registros seleccionados. Las entradas ausentes bloquean solo las correlaciones que las necesitan; no se encadenan estimaciones automáticamente.')
    key=fingerprint(rows,ids)
    ok=st.checkbox('Confirmo unidades, calidad y compatibilidad de las hipótesis para los métodos seleccionados.',key='confirm_'+key)
    if st.button('Calcular campaña',type='primary',disabled=not ok):
        try:
            st.session_state.batch=run_batch(rows,ids,ok); st.session_state.report=None; st.success(f"{len(st.session_state.batch['resultados'])} evaluaciones. Consulte Resultados y perfiles.")
        except ValueError as e: st.error(str(e))
    if st.session_state.batch and st.session_state.batch['huella']!=key: st.warning('La última instantánea corresponde a otra selección; pulse Calcular campaña para actualizarla.')

elif page=='Resultados y perfiles':
    st.header('3. Resultados, perfiles e informe')
    batch=st.session_state.batch
    if not batch: st.info('No hay resultados vigentes. Calcule la campaña.'); st.stop()
    st.caption('Instantánea calculada: '+batch['fecha_utc']+' | '+batch['huella'][:16]+' | '+str(len(batch['entradas']))+' registros. Los cambios guardados en datos la invalidan.')
    flat=flat_results(batch); table=pd.DataFrame(flat)
    if table.empty: st.warning('Sin evaluaciones compatibles.'); st.stop()
    st.dataframe(table,hide_index=True,use_container_width=True)
    st.caption('Condicionado: estimación empírica, no valor característico. No aplicable: sin valor. No se conectan observaciones con líneas ni se interpolan datos.')
    series=profile_series(batch); pairs=sorted({(k[3],k[4]) for k in series})
    if pairs:
        pair=st.selectbox('Parámetro y unidad del perfil',pairs,format_func=lambda p:f'{p[0]} ({p[1]})')
        show=st.checkbox('Mostrar estimaciones condicionadas',value=True)
        fig=go.Figure()
        for k,rs in series.items():
            if (k[3],k[4])!=pair: continue
            rs=[r for r in rs if show or r['estado']!='Condicionado']
            if not rs: continue
            fig.add_scatter(x=[r['valor'] for r in rs],y=[r['profundidad_m'] for r in rs],mode='markers',name=' / '.join(k[:3]+(k[5],)),text=[r['registro_id']+' · '+r['estado'] for r in rs],hovertemplate='%{text}<br>Valor: %{x}<br>Profundidad: %{y} m<extra></extra>',marker={'size':9,'symbol':'circle-open' if all(r['estado']=='Condicionado' for r in rs) else 'circle'})
        fig.update_layout(xaxis_title=f'{pair[0]} ({pair[1]})',yaxis_title='Profundidad (m)',yaxis_autorange='reversed',height=560)
        st.plotly_chart(fig,use_container_width=True)
    else: st.info('No hay valores calculados con profundidad para representar.')
    comparable=table[table['valor'].notna()]
    if not comparable.empty:
        st.subheader('Comparación por registro y parámetro')
        rid=st.selectbox('Registro',sorted(comparable['registro_id'].unique()))
        for (p,u),df in comparable[comparable['registro_id']==rid].groupby(['parametro','unidad']):
            if len(df)>1: st.caption(f'{p} ({u})'); st.bar_chart(df.set_index('metodo')['valor'])
    st.download_button('Resultados CSV',csv_bytes(flat,tuple(flat[0])),'resultados.csv','text/csv')
    st.download_button('Trazabilidad JSON',json_bytes(batch),'trazabilidad.json','application/json')
    st.subheader('Informe técnico DOCX')
    tech=st.text_input('Técnico responsable (opcional)')
    if len(flat)<=3000:
        if st.button('Preparar informe DOCX'):
            try: st.session_state.report=(batch['huella'],tech,report_docx(batch,tech))
            except ValueError as e: st.error(str(e))
        ready=st.session_state.report
        if ready and ready[:2]==(batch['huella'],tech):
            st.download_button('Descargar DOCX',ready[2],'informe_geocorr.docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    else: st.warning('Informe limitado a 3000 evaluaciones. Reduzca la campaña o exporte CSV/JSON.')

elif page=='Cálculo manual': manual()
elif page=='Catálogo y auditoría':
    st.dataframe(pd.DataFrame([{'grupo':GROUPS[m.group-1],'id':m.id,'ensayo':m.test,'salida':m.output,'unidad':m.unit,'ecuación':m.formula,'fuente':m.source,'libro':m.ref,'dominio':m.domain} for m in METHODS.values()]),hide_index=True,use_container_width=True)
    st.markdown((Path(__file__).parent/'AUDITORIA.md').read_text(encoding='utf-8'))
else:
    st.markdown('''### Flujo de trabajo
Datos de campaña → guardar/importar → cálculo por lotes → resultados y perfiles → exportaciones.

La tabla por ensayo es la fuente común de datos. Cada cálculo conserva los datos y métodos usados en una instantánea con huella. Modificar la campaña invalida los resultados. No se corrigen ni se encadenan automáticamente variables medidas y derivadas. Para utilizar un resultado como entrada de otro método, el técnico debe revisarlo e introducirlo explícitamente.

**Válido (algebraico)**: relación definitoria que supera los controles programados. **Condicionado**: correlación empírica sujeta a validación local. **No aplicable**: no se emite valor. No se adoptan parámetros de proyecto automáticamente. Las hipótesis y unidades del catálogo deben contrastarse antes de usar resultados.

Los datos residen en la sesión; exporte una copia JSON. No se admite lectura automática de informes PDF, archivos XLS/XLSM ni ejecución de fórmulas Excel.''')
