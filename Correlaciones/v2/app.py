import json
from hashlib import sha256
from datetime import datetime, timezone
import pandas as pd
import streamlit as st
from motor import GROUPS, METHODS, FIELDS, VERSION, evaluate

st.set_page_config(page_title='GeoCorr v2',layout='wide')
st.title('GeoCorr v2 · Correlaciones geotécnicas')
st.caption(f'{VERSION} | Prototipo de cálculo contrastado parcialmente con bibliografía. No apto para adopción automática de parámetros de proyecto.')
page=st.sidebar.radio('Navegación',['Cálculo por parámetro','Catálogo y auditoría','Metodología'])
if page=='Cálculo por parámetro':
    group=st.sidebar.selectbox('Grupo de formulaciones',range(1,13),format_func=lambda n:f'{n:02d} · {GROUPS[n-1]}')
    pool=[m for m in METHODS.values() if m.group==group]
    test=st.sidebar.selectbox('Ensayo de origen',['Todos']+sorted(set(m.test for m in pool)))
    pool=[m for m in pool if test=='Todos' or m.test==test]
    ids=st.multiselect('Métodos para evaluar', [m.id for m in pool],default=[pool[0].id],format_func=lambda mid:f'{METHODS[mid].name} — {METHODS[mid].output} ({METHODS[mid].unit})')
    if not ids: st.stop()
    keys=list(dict.fromkeys(k for mid in ids for k in METHODS[mid].fields))
    st.subheader('Entradas comunes (muestra o punto)')
    col1,col2=st.columns(2)
    project=col1.text_input('Proyecto'); point=col2.text_input('Punto / muestra')
    raw={}
    for j,k in enumerate(keys):
        spec=FIELDS[k]; col=col1 if j%2==0 else col2
        if spec.options: raw[k]=col.selectbox(spec.label, [None]+list(spec.options),format_func=lambda v:v or '— Sin indicar —',key='field_'+k)
        else: raw[k]=col.text_input(f'{spec.label} [{spec.unit}]',key='field_'+k,help='Sin valor por defecto; introducir número con punto decimal.')
    for mid in ids:
        m=METHODS[mid]
        with st.expander(f'{m.name} · hipótesis y fuente'):
            st.write(m.formula); st.write(m.domain); st.caption(f'{m.ref} | {m.source}')
    fingerprint=sha256(json.dumps([ids,raw,project,point],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    ok=st.checkbox('Confirmo que las unidades, la calidad de los datos y las hipótesis de cada método son compatibles.',key='confirm_'+fingerprint)
    # Recalcula en cada rerun: no se almacenan resultados obsoletos.
    if ok:
        results=[evaluate(mid,raw,True) for mid in ids]
        st.subheader('Resultados')
        table=pd.DataFrame([{k:r[k] for k in ('id','parametro','unidad','estado','valor')}|{'advertencias':'; '.join(r['advertencias'])} for r in results])
        st.dataframe(table,hide_index=True,use_container_width=True)
        for (param,unit),frame in table.dropna(subset=['valor']).groupby(['parametro','unidad']):
            if len(frame)>1: st.caption(f'{param} ({unit})'); st.bar_chart(frame.set_index('id')['valor'])
        st.download_button('Descargar resultados CSV',table.to_csv(index=False).encode('utf-8-sig'),'resultados.csv','text/csv')
        st.download_button('Descargar trazabilidad JSON',json.dumps({'proyecto':project,'punto':point,'fecha_utc':datetime.now(timezone.utc).isoformat(),'resultados':results},ensure_ascii=False,indent=2,allow_nan=False),'trazabilidad.json','application/json')
    else: st.info('No se emiten resultados hasta confirmar las entradas.')
elif page=='Catálogo y auditoría':
    st.subheader('Métodos activos')
    st.dataframe(pd.DataFrame([{'grupo':GROUPS[m.group-1],'id':m.id,'ensayo':m.test,'salida':m.output,'unidad':m.unit,'ecuación':m.formula,'fuente':m.source,'libro':m.ref,'dominio':m.domain,'tipo':'Empírico condicionado' if m.empirical else 'Derivación algebraica'} for m in METHODS.values()]),hide_index=True,use_container_width=True)
    from pathlib import Path
    st.markdown((Path(__file__).parent/'AUDITORIA.md').read_text(encoding='utf-8'))
else:
    st.markdown('''### Flujo de trabajo
Seleccione el parámetro y el ensayo, introduzca datos medidos o previamente interpretados, revise las hipótesis, confirme y exporte. Los datos no se guardan en servidor. Cada cambio recalcula con la entrada actual.

**Válido (algebraico)** indica únicamente que la relación definitoria ha superado los controles programados. **Condicionado** significa que la estimación empírica exige validación local y criterio profesional. **No aplicable** bloquea la salida. No hay adopción automática ni cálculo de valores característicos.

Unidades internas: tensiones kPa salvo PMT (MPa), módulos MPa, profundidades/longitudes según etiqueta, porcentajes 0–100 salvo fracciones declaradas. El catálogo no reproduce el libro íntegro. El motor no verifica la ejecución de los ensayos ni sustituye el estudio geotécnico.
''')
