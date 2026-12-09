import json
from datetime import datetime, timezone
from io import BytesIO
import streamlit as st
from time import perf_counter
st.set_page_config(page_title='GeoIGME | Cartografía geotécnica',layout='wide')
st.title('GeoIGME · Geological Map Extractor')
st.caption('v0.2.1 · IGME-CSIC / IGN-CNIG · Consulta y documentación cartográfica en UTM')
from src.gis import (Area, SERVICES, CRS_OPTIONS, GEODE, GEODE_NAMES, PNOA, ServiceError,
    list_layers, orthophoto, jget, symbol_bytes)
st.sidebar.header('1 · Emplazamiento')
project=st.sidebar.text_input('Proyecto / referencia (no se envía al proveedor)', 'Ejemplo de consulta')
crs_name=st.sidebar.selectbox('Sistema de referencia y huso',list(CRS_OPTIONS),index=1)
x=st.sidebar.number_input('X · Este (m)',value=350000.0,step=100.0,format='%.2f')
y=st.sidebar.number_input('Y · Norte (m)',value=4200000.0,step=100.0,format='%.2f')
w=st.sidebar.number_input('Anchura E–O (m)',50,100000,2000,100)
h=st.sidebar.number_input('Altura N–S (m)',50,100000,2000,100)
st.sidebar.caption('Coordenadas del centro. Rectángulo alineado con los ejes UTM.')
try: area=Area(x,y,w,h,CRS_OPTIONS[crs_name])
except ValueError as exc: st.error(str(exc)); st.stop()
lon,lat=area.lonlat
st.sidebar.caption(f'Centro WGS84: {lat:.6f}, {lon:.6f}')
if not (-19.5<=lon<=5 and 27<=lat<=44.5): st.warning('Centro fuera del ámbito aproximado de España. Comprueba datum y huso.')
st.sidebar.header('2 · Fuentes y capas')
demo=st.sidebar.checkbox('Modo de demostración sin internet (datos sintéticos)',False)
base_on=st.sidebar.checkbox('Ortofoto PNOA de máxima actualidad',True)
selected_services=st.sidebar.multiselect('Servicios especializados',list(SERVICES),default=[next(iter(SERVICES))],disabled=demo)
if demo: selected_services=[next(iter(SERVICES))]
# Only service catalogs (no project coordinates) cached in shared server memory.
@st.cache_data(ttl=3600,show_spinner=False)
def catalog(url): return list_layers(url)
choices=[]
for service in selected_services:
    url=SERVICES[service]
    try:
        layers=[{'id':i,'name':n} for i,n in enumerate(GEODE_NAMES)] if url==GEODE else catalog(url)
    except ServiceError as exc:
        st.sidebar.error(f'{service}: {exc}'); continue
    ids={l['id']:l['name'] for l in layers}
    default=[i for i in [8] if i in ids] if url==GEODE else [l['id'] for l in layers if l.get('defaultVisibility',False)][:4]
    chosen=st.sidebar.multiselect(service,list(ids),default=default,format_func=lambda i,d=ids:f'{i} · {d[i]}',key=f'choice_{service}')
    for lid in chosen: choices.append((service,url,lid,ids[lid]))
if len(choices)>12: st.error('Selecciona como máximo 12 capas por consulta.'); st.stop()
res=st.sidebar.select_slider('Resolución de descarga (lado mayor, px)',options=[800,1200,1600,2000],value=1200)
filter_legend=st.sidebar.checkbox('Leyenda local: unidades potencialmente visibles',True,help='Recorte vectorial, simbología oficial y comprobación de alfa. Desactivar solo para consultar el catálogo completo, no equivalente a las unidades presentes.')
st.sidebar.caption('La consulta transmite coordenadas y extensión a los servidores públicos seleccionados. No se envían nombres ni informes.')
consent=st.sidebar.checkbox('Autorizo la consulta externa de estas coordenadas',False,disabled=demo)
# Render settings deliberately excluded from retrieval signature.
config=(area,tuple(choices),base_on,res,demo)

def synthetic(area,size):
    from PIL import Image, ImageDraw
    im=Image.new('RGBA',size,'#a5ad88'); d=ImageDraw.Draw(im); W,H=size
    for i in range(0,W,90): d.rectangle((i,0,i+45,H),fill='#9aa780')
    d.line([(0,H*.7),(W*.45,H*.5),(W,H*.2)],fill='#e8e2ce',width=12)
    return im

def synthetic_layer(lid,size):
    from PIL import Image, ImageDraw
    W,H=size; im=Image.new('RGBA',size,(0,0,0,0)); d=ImageDraw.Draw(im)
    if lid==8:
        d.polygon([(0,0),(W*.5,0),(W*.65,H),(0,H)],fill='#e6b968'); d.polygon([(W*.5,0),(W,0),(W,H),(W*.65,H)],fill='#8dbbc7')
    elif lid==7: d.line([(W*.5,0),(W*.65,H)],fill='#373737',width=4)
    elif lid==0: d.text((W*.2,H*.45),'A',fill='black'); d.text((W*.8,H*.45),'B',fill='black')
    return im

previous=st.session_state.get('result')
current=bool(previous and previous['config']==config)
auto_legend=st.sidebar.checkbox('Calcular también las leyendas al consultar',False,
    help='Desactivado: primero se muestra el mapa. Puedes calcular las leyendas después sin volver a descargar las imágenes.')
can_query=demo or consent
run_map=st.sidebar.button('Consultar mapa',type='primary',disabled=not can_query)
run_legend=st.sidebar.button('Calcular / actualizar leyendas',disabled=not (can_query and (current or run_map)))
if run_map:
    st.session_state.pop('export',None)
    from src.legends import export_checked_layer
    started=perf_counter()
    images={}; errors=[]; scales={}; methods={}; size=area.size(res)
    with st.status('Descargando cartografía…',expanded=True) as status:
        if base_on:
            try: images['pnoa']=(synthetic(area,size) if demo else orthophoto(area,size),area.bbox)
            except ServiceError as exc: errors.append(f'PNOA: {exc}')
        service_cache={}; layer_metas={}
        for service,url,lid,name in choices:
            key=f'{list(SERVICES).index(service)}_{lid}'; st.write(f'Mapa · {service} · {name}')
            layer_meta=None
            try:
                if demo: images[key]=(synthetic_layer(lid,size),area.bbox); scales[key]=None
                else:
                    if url not in service_cache: service_cache[url]=jget(url)
                    layer_meta=jget(f'{url}/{lid}'); layer_metas[key]=layer_meta
                    im,ext,scale,method=export_checked_layer(url,lid,area,size,service_cache[url],layer_meta); images[key]=(im,ext); scales[key]=scale; methods[key]=method
                    if im.getchannel('A').getextrema()[1]==0: errors.append(f'{name}: imagen transparente; sin cobertura o fuera de rango de escala.')
            except ServiceError as exc: errors.append(f'{name}: {exc}')
        elapsed=perf_counter()-started
        st.session_state['result']={'config':config,'images':images,'legends':{},'attrs':{},'errors':errors,
            'map_errors':list(errors),'scales':scales,'methods':methods,'layer_metas':layer_metas,
            'timestamp':datetime.now(timezone.utc).isoformat(),'map_seconds':elapsed,'legend_filter':None}
        status.update(label=f'Mapa consultado ({elapsed:.1f} s)',state='complete' if not errors else 'error',expanded=False)
if run_legend or (run_map and auto_legend):
    st.session_state.pop('export',None)
    from src.legends import query_local_legend, inventory
    from shapely.geometry import Polygon
    from shapely.errors import ShapelyError
    from PIL import Image
    started=perf_counter()
    previous=st.session_state['result']
    legends={}; attrs={}; errors=list(previous['map_errors']); scales=previous['scales']; size=area.size(res)
    legend_cache={}; layer_metas=previous['layer_metas']
    with st.status('Calculando leyendas e inventario…',expanded=True) as status:
        for service,url,lid,name in choices:
            key=f'{list(SERVICES).index(service)}_{lid}'; st.write(f'Leyenda · {service} · {name}')
            layer_meta=layer_metas.get(key)
            records=None; qc={}
            try:
                if demo:
                    import base64
                    entries=[]
                    for label,color in ([('A','#e6b968'),('B','#8dbbc7')] if lid==8 else [('Símbolo sintético','#373737')]):
                        b=BytesIO(); Image.new('RGBA',(24,16),color).save(b,'PNG'); entries.append(({'label':label,'imageData':base64.b64encode(b.getvalue()).decode()},'Ejemplo ficticio'))
                    state='DEMOSTRACIÓN — no es leyenda IGME'; rows=[]
                    if lid==8 and filter_legend:
                        X0,Y0,X1,Y1=area.bbox; mid=X0+.5*area.width; low=X0+.65*area.width
                        raw=[e for e,d in entries]
                        features=[({'CODE_UNIO':'A','CODE_COTR':'A','ZONA':'DEMO','DESC_UNIT':'Unidad sintética A'},Polygon([(X0,Y1),(mid,Y1),(low,Y0),(X0,Y0)])),({'CODE_UNIO':'B','CODE_COTR':'B','ZONA':'DEMO','DESC_UNIT':'Unidad sintética B'},Polygon([(mid,Y1),(X1,Y1),(X1,Y0),(low,Y0)]))]
                        meta={'geometryType':'esriGeometryPolygon','drawingInfo':{'renderer':{'type':'uniqueValue','field1':'CODE_COTR','uniqueValueInfos':[{'value':'A','label':'A'},{'value':'B','label':'B'}]}}}
                        records,qc=inventory(features,raw,meta,area,10000); rows=[r for r,g in features]; entries=[]
                else:
                    if url not in legend_cache: legend_cache[url]=jget(url+'/legend').get('layers',[])
                    raw=next((l.get('legend',[]) for l in legend_cache[url] if l.get('layerId')==lid),[])
                    if not raw: raise ServiceError('No se han recibido símbolos oficiales')
                    if filter_legend:
                        layer_meta=layer_meta or jget(f'{url}/{lid}')
                        records,qc,rows=query_local_legend(url,lid,area,size,raw,layer_meta,scales.get(key))
                        entries=[]; state='Leyenda local: unidades recortadas, comprobación conservadora de visibilidad'
                    else: entries,state,rows=[(e,'') for e in raw],'Catálogo completo (sin filtro; NO representa presencia local)',None
                legends[key]={'title':f'{service} · {name}','entries':entries,'status':state,'catalog_only':not filter_legend}; attrs[key]=rows
                if records is not None: legends[key].update(records=records,qc=qc)
            except (ServiceError,ValueError,TypeError,ShapelyError) as exc:
                errors.append(f'Leyenda {name}: {exc}'); legends[key]={'title':f'{service} · {name}','entries':[],'status':f'No disponible: {exc}'}
        elapsed=perf_counter()-started
        st.session_state['result']={**previous,'legends':legends,'attrs':attrs,'errors':errors,
            'legend_filter':filter_legend,'legend_seconds':elapsed}
        status.update(label=f'Leyendas consultadas ({elapsed:.1f} s)',state='complete' if not errors else 'error',expanded=False)
result=st.session_state.get('result')
if not result or result['config']!=config:
    st.info('Configura el área y las capas, autoriza la consulta y pulsa Consultar. Para probar sin conexión, activa Demostración.'); st.stop()
st.caption(f"Consulta de mapa: {result.get('map_seconds',0):.1f} s" + (f" · Leyendas: {result['legend_seconds']:.1f} s" if 'legend_seconds' in result else ''))
legends_ready=result.get('legend_filter')==filter_legend
if not legends_ready and choices: st.info('Leyendas pendientes o configuración modificada. Pulsa Calcular / actualizar leyendas para completar la documentación.')
display_errors=result['errors'] if legends_ready else result.get('map_errors',[])
for error in display_errors: st.warning(error)
if demo: st.warning('DEMOSTRACIÓN SINTÉTICA · No usar en estudios ni informes reales.')
if not result['images']: st.error('No se ha descargado ninguna imagen. Comprueba la red y vuelve a consultar.'); st.stop()
st.sidebar.header('3 · Composición del plano')
base_alpha=st.sidebar.slider('Opacidad ortofoto (%)',0,100,100)/100
base_top=st.sidebar.checkbox('Ortofoto por encima de la geología',False)
show_grid=st.sidebar.checkbox('Cuadrícula UTM',True)
show_center=st.sidebar.checkbox('Marcar centro',True)
grid=st.sidebar.number_input('Intervalo UTM (m; 0 = automático)',min_value=0,value=0,step=50)
if grid and max(w,h)/grid>30: st.error('Intervalo demasiado pequeño: máximo 30 divisiones por eje.'); st.stop()
# Draw bottom to top; polygon layer 8 before lines/labels in GEODE.
order=sorted(choices,key=lambda c:(list(SERVICES).index(c[0]),-c[2]))
stack=[]; keyed_stack=[]; raw_images=[]; opacity={}
for service,url,lid,name in order:
    key=f'{list(SERVICES).index(service)}_{lid}'
    if key not in result['images']: continue
    a=st.sidebar.slider(f'Opacidad · {name} ({service.split()[0]})',0,100,55 if lid==8 or url!=GEODE else 100,key=f'alpha_{key}')/100
    opacity[key]=a
    if a>0:
        im,ext=result['images'][key]; stack.append((im,ext,a)); raw_images.append((key,im,ext))
        keyed_stack.append((key,im,ext,a))
if 'pnoa' in result['images'] and base_alpha>0:
    im,ext=result['images']['pnoa']; item=(im,ext,base_alpha)
    stack=stack+[item] if base_top else [item]+stack; raw_images.append(('pnoa',im,ext))
    keyed=('pnoa',im,ext,base_alpha); keyed_stack=keyed_stack+[keyed] if base_top else [keyed]+keyed_stack
if not stack: st.warning('Todas las capas están ocultas.'); st.stop()
section=st.radio('Vista',['Mapa UTM','Leyendas y atributos','Documentación de salida'],horizontal=True,label_visibility='collapsed')
active_legends,local_inventory=[],{}
if legends_ready and section!='Mapa UTM':
    from src.legends import compose_legends
    active_legends,local_inventory=compose_legends(keyed_stack,result['legends'],area,area.size(res))
WARNING='Cartografía regional: no sustituye el reconocimiento geotécnico. Ampliar no aumenta la precisión original.'
metadata={'version':'0.2.1','leyendas_calculadas':legends_ready,'proyecto':project,'fecha_consulta_utc':result['timestamp'],'epsg':area.epsg,'centro_utm':[x,y],'bbox_utm':area.bbox,'dimensiones_m':[w,h],'demo':demo,'opacidad':opacity,'opacidad_pnoa':base_alpha,'pnoa_arriba':base_top,'cuadricula_m':grid,'cuadricula_visible':show_grid,'centro_visible':show_center,'servicios':[{'servicio':s,'url':u,'id':i,'nombre':n} for s,u,i,n in choices],'url_pnoa':PNOA if base_on else None,'escalas_servidor':result['scales'],'metodos_imagen':result.get('methods',{}),'control_leyenda':{k:v['qc'] for k,v in local_inventory.items()},'errores':display_errors,'advertencia':WARNING}
notes=('DATOS SINTÉTICOS · ' if demo else '')+('Consulta parcial; revisar avisos · ' if display_errors else '')+result['timestamp'][:10]+' UTC'
fig=None
if section in ('Mapa UTM','Documentación de salida'):
    from src.render import map_figure
    import matplotlib.pyplot as plt
    fig=map_figure(area,stack,('DEMO · ' if demo else '')+project,grid,show_grid,show_center,notes,'Datos sintéticos' if demo else 'Fuentes: IGME-CSIC / PNOA IGN-CNIG')
if section=='Mapa UTM':
    st.pyplot(fig,use_container_width=True)
    st.caption(WARNING)
    st.caption('Orden de superposición: base PNOA (intercambiable) y capas de cada servicio de abajo arriba. Norte de cuadrícula, no norte verdadero.')
elif section=='Leyendas y atributos':
    import pandas as pd
    st.caption('La leyenda local es conservadora: identifica clases y unidades por atributos y comprueba su contribución raster aproximada, no atribuye cada píxel a una unidad. Consulta el inventario para todas las exclusiones y discrepancias.')
    for i,group in enumerate(active_legends):
        with st.expander(group['title'],expanded=i==0):
            st.caption(group['status']); entries=group['entries']; st.write(f'{len(entries)} entradas de leyenda')
            if entries:
                page=st.number_input('Página de símbolos',1,max(1,(len(entries)+29)//30),1,key=f'pg{i}')
                for e,desc in entries[(page-1)*30:page*30]:
                    c1,c2=st.columns([1,8]); b=symbol_bytes(e)
                    if b: c1.image(b,width=42)
                    c2.write(str(e.get('label','')) or '(sin etiqueta)'); c2.caption(desc)
    if local_inventory:
        st.subheader('Inventario vectorial: todas las unidades del área')
        st.caption('Incluye unidades presentes aunque no se visualicen. Área y porcentaje son del rectángulo UTM, no del mapa visible. Los solapes pueden elevar la suma por encima del 100%.')
        for key,inv in local_inventory.items():
            with st.expander(inv['title']+' · Inventario'):
                st.json(inv['qc'],expanded=False)
                table=[{k:v for k,v in r.items() if k not in ('simbolo','geometria_utm')} for r in inv['records']]
                if table: st.dataframe(pd.DataFrame(table),hide_index=True)
                else: st.info('No se han encontrado elementos con geometría dentro del rectángulo.')
    for key,rows in (result['attrs'].items() if legends_ready else []):
        if rows is not None and rows:
            st.write(f'Atributos consultados: {result["legends"][key]["title"]}'); st.dataframe(pd.DataFrame(rows),hide_index=True)
else:
    from src.render import png, pdf, bundle
    st.write('El PNG y PDF reproducen el mapa con las opacidades actuales. El ZIP añade leyendas, inventario vectorial con estados, atributos, GeoJSON del rectángulo y capas PNG georreferenciadas (PGW + PRJ).')
    st.download_button('Descargar plano PNG',png(fig),'geoigme_mapa.png','image/png')
    st.download_button('Descargar metadatos JSON',json.dumps(metadata,ensure_ascii=False,indent=2),'geoigme_metadatos.json','application/json')
    if local_inventory: st.download_button('Descargar inventario local JSON',json.dumps(local_inventory,ensure_ascii=False,indent=2),'geoigme_inventario.json','application/json')
    if any(g.get('catalog_only') and len(g['entries'])>120 for g in active_legends): st.warning('Catálogo completo: PDF limitado a 120 símbolos por capa, catálogo completo en JSON dentro del ZIP. La leyenda local no se trunca.')
    if st.button('Preparar PDF y paquete GIS',disabled=bool(choices and not legends_ready)):
        with st.spinner('Generando documentación…'):
            st.session_state['export']=(metadata,pdf(fig,active_legends),bundle(fig,active_legends,metadata,area,result['attrs'],raw_images,local_inventory))
    export=st.session_state.get('export')
    if export and export[0]==metadata:
        st.download_button('Descargar PDF con leyendas',export[1],'geoigme_mapa_leyenda.pdf','application/pdf')
        st.download_button('Descargar paquete GIS ZIP',export[2],'geoigme_documentacion.zip','application/zip')
if fig is not None: plt.close(fig)
