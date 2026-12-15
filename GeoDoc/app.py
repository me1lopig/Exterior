import json, io
import pandas as pd
import streamlit as st
from geodoc.sources import Record, igme_search, openalex, crossref, download_pdf, igme_pdf_allowed, MANUAL, MAX_BYTES
from geodoc.library import Library

st.set_page_config(page_title='GeoDoc España',page_icon='📚',layout='wide')
if 'library' not in st.session_state: st.session_state.library=Library()
if 'results' not in st.session_state: st.session_state.results=[]
lib=st.session_state.library
st.title('GeoDoc España')
st.caption('v0.2.0 · Buscador y biblioteca documental geológica · Fuentes originales, páginas y trazabilidad')
with st.sidebar:
    st.header('Biblioteca de sesión')
    docs=lib.list()
    st.metric('Documentos',len(docs)); st.metric('Páginas',sum(d['pages'] for d in docs))
    st.caption('Privada por sesión. Exporta una copia ZIP antes de cerrar o reiniciar. No es almacenamiento corporativo persistente.')
    st.markdown('**Acceso manual a catálogos**')
    for name,url in MANUAL.items(): st.markdown(f'[{name}]({url})')
    st.caption('Los catálogos manuales no se incluyen en el recuento de resultados automáticos.')

def safe_url(url):
    from urllib.parse import urlsplit
    try: return urlsplit(url).scheme in ('http','https') and bool(urlsplit(url).hostname)
    except ValueError: return False

def show_link(label,url):
    from urllib.parse import quote
    if safe_url(url):
        st.markdown(f"[{label}](<{quote(url, safe=':/?#[]@!$&()*+,;=%')}>)")

def export_table(rows,label,key):
    if not rows:return
    df=pd.DataFrame(rows)
    # Neutralize spreadsheet formula injection in downloaded CSV/XLSX.
    df=df.map(lambda x: "'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x)
    a,b=st.columns(2)
    a.download_button('CSV · '+label,df.to_csv(index=False).encode('utf-8-sig'),label+'.csv','text/csv',key=key+'csv')
    buffer=io.BytesIO();df.to_excel(buffer,index=False,engine='openpyxl')
    b.download_button('Excel · '+label,buffer.getvalue(),label+'.xlsx',key=key+'xlsx')

t1,t2,t3,t4=st.tabs(['1 · Buscar fuentes','2 · Biblioteca PDF','3 · Buscar en textos','4 · Ayuda'])
with t1:
    st.subheader('Localizar documentación')
    st.info('MAGNA y GEODE buscan por nombre de hoja/zona o código, no por contenido completo. OpenAlex y Crossref consultan metadatos científicos. Para buscar en el contenido, añade PDF a la biblioteca.')
    with st.form('search'):
        q=st.text_input('Tema o palabras clave (publicaciones)',placeholder='margas azules Guadalquivir')
        qgeo=st.text_input('Hoja MAGNA o zona GEODE (opcional)',placeholder='923, Córdoba o Z2600 (una consulta)')
        chosen=st.multiselect('Fuentes automáticas',['MAGNA','GEODE','OpenAlex','Crossref'],default=['MAGNA','GEODE','OpenAlex','Crossref'])
        c1,c2,c3=st.columns(3)
        ymin=c1.number_input('Año mínimo (publicaciones; 0 = sin filtro)',0,2100,0)
        ymax=c2.number_input('Año máximo (publicaciones; 0 = sin filtro)',0,2100,0)
        limit=c3.slider('Máximo de fichas por fuente',5,30,10)
        oa=st.checkbox('Solo acceso abierto en OpenAlex')
        key=st.text_input('API key OpenAlex (opcional)',type='password')
        go=st.form_submit_button('Buscar documentación',type='primary')
    if go:
        if not (q.strip() or qgeo.strip()) or not chosen:st.warning('Introduce una consulta y selecciona fuentes.')
        elif ymin and ymax and ymin>ymax:st.error('El año mínimo no puede superar el máximo.')
        else:
            st.session_state.results=[];st.session_state.status=[]
            with st.spinner('Consultando fuentes…'):
                for src in chosen:
                    try:
                        if src in ('MAGNA','GEODE'): rows=igme_search(qgeo.strip() or q.strip(),src,limit)
                        elif not q.strip():
                            st.session_state.status.append((src,'Omitida: sin consulta temática'));continue
                        elif src=='OpenAlex':rows=openalex(q,limit,key,ymin or None,ymax or None,oa)
                        else:rows=crossref(q,limit,ymin or None,ymax or None)
                        st.session_state.results.extend(rows);st.session_state.status.append((src,f'{len(rows)} referencias'+(' (consulta de catálogo limitada a 12 fichas)' if src in ('MAGNA','GEODE') else '')))
                    except Exception as e:st.session_state.status.append((src,'Error: '+str(e)[:250]))
    for src,status in st.session_state.get('status',[]):st.write(f'**{src}:** {status}')
    results=st.session_state.results
    if results:
        st.write(f'**{len(results)} referencias** · Los resultados científicos pueden repetirse entre fuentes.')
        src_filter=st.multiselect('Mostrar fuentes',sorted({r.source for r in results}),default=sorted({r.source for r in results}))
        visible=[r for r in results if r.source in src_filter]
        export_table([r.to_dict() for r in visible],'referencias','refs')
        allow=st.checkbox('Confirmo que puedo descargar e indexar los documentos seleccionados conforme a sus condiciones de uso.',key='permit')
        for i,r in enumerate(visible):
            with st.expander(f'{r.source} · {r.title}',expanded=False):
                st.write(' · '.join(v for v in [r.authors,r.year,r.license] if v) or 'Sin metadatos adicionales')
                if safe_url(r.url):show_link('Ficha original',r.url)
                if safe_url(r.pdf):show_link('PDF original',r.pdf)
                if r.pdf and igme_pdf_allowed(r.pdf):
                    if st.button('Descargar e indexar',key=f'add{i}',disabled=not allow):
                        try:
                            with st.spinner('Descargando e indexando…'): _,new=lib.add(download_pdf(r.pdf),r)
                            st.success('Documento indexado' if new else 'Ya estaba en la biblioteca')
                        except Exception as e:st.error(str(e)[:400])
                elif r.pdf:st.caption('Descarga manual: guarda el PDF y cárgalo en la biblioteca.')
                else:st.caption('No se ha identificado un enlace directo a PDF.')
    elif go:st.caption('Sin referencias disponibles. Revisa los estados de las fuentes y cambia la consulta.')
with t2:
    st.subheader('Biblioteca documental')
    with st.form('upload'):
        files=st.file_uploader('Añadir PDF (máximo 30 MB y 500 páginas por documento)',type=['pdf'],accept_multiple_files=True)
        src=st.text_input('Fuente o institución',value='Carga local')
        title=st.text_input('Título (opcional; solo para un PDF)')
        url=st.text_input('URL original (opcional; solo para un PDF)')
        authors=st.text_input('Autor/es (opcional; solo para un PDF)')
        year=st.text_input('Año (opcional; solo para un PDF)')
        ok=st.checkbox('Dispongo de permiso para procesar estos documentos.')
        submit=st.form_submit_button('Indexar PDF',disabled=False)
    if submit:
        if not ok or not files:st.warning('Selecciona archivos y confirma las condiciones de uso.')
        else:
            for f in files:
                try:
                    single=len(files)==1; r=Record(src,title if single and title else f.name,url if single else '',authors=authors if single else '',year=year if single else '')
                    _,new=lib.add(f.getvalue(),r);st.success(f'{f.name}: '+('indexado' if new else 'duplicado omitido'))
                except Exception as e:st.error(f'{f.name}: {str(e)[:300]}')
    docs=lib.list()
    if docs:
        st.dataframe(pd.DataFrame([{ 'Documento':d['title'],'Fuente':d['source'],'Páginas':d['pages'],'Páginas con poco texto':len(json.loads(d['empty_pages']))} for d in docs]),hide_index=True,use_container_width=True)
        sel=st.selectbox('Seleccionar documento',docs,format_func=lambda d:d['title']+' · '+d['id'][:8])
        empt=json.loads(sel['empty_pages'])
        if empt:st.warning('Páginas con poco o ningún texto (posibles escaneos, mapas o páginas en blanco): '+', '.join(map(str,empt)))
        if safe_url(sel['url']):show_link('Abrir fuente original',sel['url'])
        st.download_button('Descargar PDF',lib.pdf(sel['id']),sel['id'][:10]+'.pdf','application/pdf')
        if st.button('Eliminar documento seleccionado'):lib.delete(sel['id']);st.rerun()
        st.download_button('Exportar copia completa ZIP',lib.backup(),'geodoc_biblioteca.zip','application/zip')
        export_table([{k:v for k,v in d.items() if k!='id'} for d in docs],'biblioteca','lib')
    st.markdown('**Restaurar una copia de GeoDoc**')
    backup=st.file_uploader('Copia ZIP propia',type=['zip'],key='restore')
    if st.button('Restaurar e indexar',disabled=backup is None):
        try: n=lib.restore(backup.getvalue());st.success(f'{n} documentos nuevos restaurados.');st.rerun()
        except Exception as e:st.error('Restauración incompleta o inválida: '+str(e)[:350])
with t3:
    st.subheader('Buscar dentro de los documentos')
    st.caption('Búsqueda textual FTS5 / BM25, insensible a mayúsculas y acentos. No genera respuestas ni inventa datos.')
    docs=lib.list()
    if not docs:st.info('Añade al menos un PDF en Biblioteca o desde una ficha MAGNA/GEODE.')
    else:
        with st.form('fulltext'):
            text=st.text_input('Palabras o frase',placeholder='margas expansivas')
            mode=st.radio('Coincidencia',['Todas las palabras','Alguna palabra','Frase exacta'],horizontal=True)
            ids=['']+[d['id'] for d in docs]; titles={d['id']:d['title'] for d in docs}
            doc=st.selectbox('Documento',ids,format_func=lambda k:titles.get(k,'Todos'))
            lim=st.slider('Número de fragmentos',5,100,30)
            run=st.form_submit_button('Buscar en textos',type='primary')
        if run:
            st.session_state.text_query=(text,{'Todas las palabras':'all','Alguna palabra':'any','Frase exacta':'phrase'}[mode],lim,doc or None)
        if 'text_query' in st.session_state:
            hits=lib.search(*st.session_state.text_query)
            st.write(f'**{len(hits)} fragmentos recuperados**')
            if not hits:st.info('Sin coincidencias. Prueba otra palabra o revisa si los PDF están escaneados.')
            for h in hits:
                with st.expander(f"{h['title']} · página PDF {h['page']}"):
                    st.write(h['body'])
                    st.caption(f"Fuente: {h['source']} · {h['authors']} · {h['year']} · página PDF {h['page']} (no necesariamente la numeración impresa)")
                    if safe_url(h['pdf_url']):show_link('Abrir PDF original',h['pdf_url']+f"#page={h['page']}")
                    elif safe_url(h['url']):show_link('Ficha original',h['url'])
            export_table(hits,'fragmentos','hits')
with t4:
    st.markdown('''### Flujo de trabajo
1. Busca por tema científico o por código/nombre de hoja MAGNA o zona GEODE.
2. Revisa la ficha, licencia y relevancia. Descarga los PDF oficiales desde los resultados o carga los obtenidos manualmente.
3. Busca dentro de los textos y exporta los fragmentos con su referencia y página PDF.
4. Guarda la biblioteca en ZIP antes de cerrar la sesión.

### Límites de esta versión
- No incluye OCR, búsqueda vectorial, IA generativa, coordenadas UTM ni integración con MetaGeode.
- MAGNA/GEODE buscan nombres de catálogo, no todas las memorias de España; la búsqueda se limita a las primeras 12 fichas coincidentes por fuente.
- SID, DIGITAL.CSIC, CEDEX y revistas: enlaces manuales. OpenAlex/Crossref indexan metadatos internacionales, no garantizan relevancia geográfica.
- Los documentos pueden tener condiciones particulares de licencia. No hay descarga masiva ni acceso a documentos privados.
- La información regional no sustituye la investigación geotécnica específica.
- En Streamlit Cloud, la biblioteca vive en memoria por sesión (máximo 150 MB de PDF); guarda tu copia ZIP. No subir informes confidenciales a una instancia pública.
''')
