import io
import json
import re
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from motor import calculate, HEADERS, TABLE, ROOT, VERSION

st.set_page_config(page_title='Geo | Correlaciones N10', page_icon='📐', layout='wide')
st.markdown('''<style>
.block-container {max-width:1450px;padding-top:2rem}
[data-testid="stMetric"] {border:1px solid #dce5ed;border-radius:10px;padding:12px}
[data-testid="stSidebar"] {border-right:1px solid #dce5ed}
</style>''', unsafe_allow_html=True)
st.caption('GEOTECNIA / ENSAYOS DE PENETRACIÓN / V'+VERSION)
st.title('Correlaciones N10')
st.markdown('**SPT N30 · Borros · DPSH** | Suelos cohesivos (C) y no cohesivos (NC)')
with st.sidebar:
    st.header('Configuración')
    decimals = st.slider('Decimales visibles', 0, 4, 2)
    st.info('N10 = 0 → todos cero. N10 > 100 → cálculo con 100 y aviso.')
    st.caption('Fuente: Correlaciones_N10.xlsx. Equipo N10 y referencia bibliográfica sin confirmar.')

if 'input_base' not in st.session_state:
    st.session_state.input_base = pd.DataFrame({'N10': ['']*10})
    st.session_state.rev = 0

calc_tab, graph_tab, qa_tab = st.tabs(['01 · Cálculo', '02 · Curvas', '03 · Método y validación'])
with calc_tab:
    st.subheader('Entrada de datos')
    st.caption('Escribe o pega desde Excel en la primera celda. Usa + para añadir filas y selecciona filas para eliminarlas. Se admite coma decimal.')
    with st.expander('Pegar lista de valores (alternativa al pegado en tabla)'):
        pasted = st.text_area('Una columna o valores separados por tabuladores / punto y coma')
        c1,c2 = st.columns(2)
        replace = c1.button('Cargar lista (sustituir tabla)')
        clear = c2.button('Vaciar tabla')
        if replace or clear:
            vals = [] if clear else [x.strip() for x in re.split(r'[\n\r\t;]+',pasted) if x.strip()]
            st.session_state.input_base = pd.DataFrame({'N10': vals or ['']*10})
            st.session_state.rev += 1
    edited = st.data_editor(st.session_state.input_base, num_rows='dynamic', key='editor_'+str(st.session_state.rev), column_config={'N10':st.column_config.TextColumn('N10 (golpes)')}, use_container_width=True, height=280)
    rows = []
    for i, raw in enumerate(edited['N10'],1):
        if pd.isna(raw) or not str(raw).strip(): continue
        n, vals, method, warning = calculate(raw)
        rows.append([i,str(raw),n,*vals,method,warning])
    cols = ['Fila','N10 introducido','N10 utilizado',*HEADERS,'Método','Aviso']
    out = pd.DataFrame(rows,columns=cols)
    st.subheader('Resultados')
    a,b,c,d = st.columns(4)
    a.metric('Entradas',len(out))
    b.metric('Calculadas',int(out['N10 utilizado'].notna().sum()))
    c.metric('Limitadas a 100',int(out['Aviso'].str.startswith('N10 > 100').sum()) if rows else 0)
    d.metric('Con avisos',int(out['Aviso'].ne('').sum()))
    if rows and out['Aviso'].ne('').any(): st.warning('Hay filas con incidencias. Revisa la columna Aviso; los datos originales se conservan.')
    numeric = ['N10 utilizado',*HEADERS]
    st.dataframe(out.drop(columns=["Método"]),hide_index=True,use_container_width=True,column_config={h:st.column_config.NumberColumn(h,format=f'%.{decimals}f') for h in numeric})
    if rows:
        # Excel formula injection protection: all strings are stored as literal cells.
        buf = io.BytesIO()
        with pd.ExcelWriter(buf,engine='openpyxl') as writer:
            out.to_excel(writer,index=False,sheet_name='Resultados')
            pd.DataFrame(TABLE,columns=['N10',*HEADERS]).to_excel(writer,index=False,sheet_name='Tabla original')
            pd.DataFrame({'Campo':['Versión','Fuente','Limitación','Reglas'], 'Valor':[VERSION,'Correlaciones_N10.xlsx','Equipo y bibliografía sin confirmar','0→0; >100→100; 0<N10<1 inválido']}).to_excel(writer,index=False,sheet_name='Metadatos')
            for ws in writer.book.worksheets:
                ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
                for cell in ws[1]:
                    from openpyxl.styles import Font, PatternFill
                    cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='183B56')
                for column in ws.columns:
                    ws.column_dimensions[column[0].column_letter].width=min(65,max(15,max(len(str(cell.value or '')) for cell in column)+2))
                    for cell in column:
                        if cell.data_type=='f': cell.data_type='s'
                        if isinstance(cell.value,float): cell.number_format='0.'+'0'*decimals if decimals else '0'
        safe = out.copy()
        safe['N10 introducido'] = safe['N10 introducido'].map(lambda x: "'"+x if x.lstrip().startswith(('=','+','-','@')) else x)
        a,b = st.columns(2)
        a.download_button('Descargar Excel',buf.getvalue(),'correlaciones_N10.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        b.download_button('Descargar CSV',safe.to_csv(index=False,sep=';',decimal=',').encode('utf-8-sig'),'correlaciones_N10.csv','text/csv')
with graph_tab:
    selected = st.multiselect('Series',HEADERS,default=HEADERS)
    fig=go.Figure()
    for h in selected:
        j=HEADERS.index(h); color=['#145da0','#65a5d1','#b45309','#e6a23c','#087f5b','#66b89c'][j]
        for k, (xs, name, dash) in enumerate([(list(range(1,26)),'Tabulado','solid'),([25,51],'Hueco','dot'),(list(range(51,76)),'Tabulado','solid'),([75.000001,100],'Extrapolado','dash')]):
            fig.add_scatter(x=xs,y=[calculate(x)[1][j] for x in xs],name=h,legendgroup=h,showlegend=k==0,mode='lines+markers' if k in (0,2) else 'lines',line=dict(color=color,dash=dash),hovertemplate=name+': %{x} → %{y:.3f}<extra>'+h+'</extra>')
    fig.add_vrect(x0=25,x1=51,fillcolor='#f59e0b',opacity=.08,line_width=0)
    fig.add_vrect(x0=75,x1=100,fillcolor='#dc2626',opacity=.06,line_width=0)
    fig.update_layout(xaxis_title='N10 (golpes)',yaxis_title='Golpes equivalentes',height=530,template='plotly_white')
    st.plotly_chart(fig,use_container_width=True)
    st.caption('Línea punteada: hueco de datos. Línea discontinua: extrapolación. No se une 0 con 1 porque el intervalo no está definido.')
with qa_tab:
    st.subheader('Trazabilidad del cálculo')
    st.markdown('''- Tabla original: `Tabla!A6:G55` (50 nodos).
- Interpolación lineal: y = y₁ + (N10−x₁)/(x₂−x₁) · (y₂−y₁).
- Extrapolación: y = a + b·N10, regresión 51–75 (`Tabla!B59:G60`).
- Cambios solicitados: cero y límite 100. Valores negativos, no finitos y 0 < N10 < 1 no se calculan.''')
    ref=json.loads((ROOT/'referencia.json').read_text(encoding='utf-8'))
    errors=[abs(a-b) for r in ref['casos'] for a,b in zip(calculate(r[0])[1],r[1:])]
    err=max(errors)
    (st.success if err<=1e-8 else st.error)(f'Regresión frente a Excel guardado: {len(errors)} valores; error máximo {err:.3g}; tolerancia 1e-8.')
    st.warning('Equivalencia numérica, no validación geotécnica. Fuente de las correlaciones y tipo de penetrómetro N10 sin identificar. Se conservan las anomalías 12–13, 20–21 y 63.')
    st.dataframe(pd.DataFrame(TABLE,columns=['N10',*HEADERS]),hide_index=True,use_container_width=True)
    st.caption('SHA-256 del Excel fuente: '+ref['sha256'])
