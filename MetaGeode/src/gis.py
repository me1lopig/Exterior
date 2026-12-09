"""UTM geometry and official service adapters; no persistent project cache."""
from dataclasses import dataclass
from math import isfinite, log10, floor, ceil
from io import BytesIO
import base64
import xml.etree.ElementTree as ET
import requests
from PIL import Image
from pyproj import CRS, Transformer

ROOT = 'https://mapas.igme.es/gis/rest/services/'
SERVICES = {
    'GEODE — geología continua': ROOT+'Cartografia_Geologica/IGME_Geode_50/MapServer',
    'Hidrogeología 1:200.000': ROOT+'Cartografia_Tematica/IGME_Hidrogeologico_200/MapServer',
    'Permeabilidad 1:200.000': ROOT+'Cartografia_Tematica/IGME_Permeabilidad_200/MapServer',
    'Litoestratigrafía 1:200.000': ROOT+'Cartografia_Tematica/IGME_Litoestratigrafico_200/MapServer',
    'Cuaternario 1:1.000.000': ROOT+'Cartografia_Tematica/IGME_Cuaternario_1M/MapServer',
    'Neotectónica 1:1.000.000': ROOT+'Cartografia_Tematica/IGME_Neotectonico_1M/MapServer',
    'Karst 1:1.000.000': ROOT+'Cartografia_Tematica/IGME_Karst_1M/MapServer',
    'Movimientos del terreno 1:1.000.000': ROOT+'Cartografia_Tematica/IGME_MTerreno_1M/MapServer',
}
GEODE = next(iter(SERVICES.values()))
PNOA = 'https://www.ign.es/wms-inspire/pnoa-ma'
CRS_OPTIONS = {'ETRS89 / UTM 29N':25829,'ETRS89 / UTM 30N':25830,'ETRS89 / UTM 31N':25831,'REGCAN95 / UTM 28N':4083}
GEODE_NAMES = ['Rótulos unidades','Líneas auxiliares','Indicios minerales','Buzamientos','Ejes de pliegues','Cuaternario – líneas','Cuaternario – recintos','Contactos','Recintos geológicos','Zonas GEODE']
class ServiceError(RuntimeError): pass

@dataclass(frozen=True)
class Area:
    x: float; y: float; width: float; height: float; epsg: int
    def __post_init__(self):
        if self.epsg not in CRS_OPTIONS.values(): raise ValueError('CRS no soportado')
        if not all(isfinite(v) for v in (self.x,self.y,self.width,self.height)): raise ValueError('Valores no finitos')
        if not (100000 <= self.x <= 900000 and 3000000 <= self.y <= 5000000): raise ValueError('Coordenadas fuera del rango UTM español habitual; comprueba el huso')
        if not (50 <= self.width <= 100000 and 50 <= self.height <= 100000): raise ValueError('Dimensiones entre 50 y 100.000 m')
        if max(self.width/self.height,self.height/self.width)>10: raise ValueError('Relación de aspecto máxima 10:1')
    @property
    def bbox(self): return (self.x-self.width/2,self.y-self.height/2,self.x+self.width/2,self.y+self.height/2)
    @property
    def lonlat(self): return Transformer.from_crs(self.epsg,4326,always_xy=True).transform(self.x,self.y)
    def size(self,long_side=1600):
        s=long_side/max(self.width,self.height)
        return round(self.width*s),round(self.height*s)
    def geojson(self):
        x,y,X,Y=self.bbox
        t=Transformer.from_crs(self.epsg,4326,always_xy=True)
        ring=[list(t.transform(a,b)) for a,b in [(x,y),(X,y),(X,Y),(x,Y),(x,y)]]
        return {'type':'Feature','properties':{'epsg_utm':self.epsg,'width_m':self.width,'height_m':self.height},'geometry':{'type':'Polygon','coordinates':[ring]}}

def nice_step(span):
    p=10**floor(log10(span/5))
    return min((p,2*p,5*p,10*p),key=lambda x:abs(x-span/5))

def get(url,params=None):
    try:
        r=requests.get(url,params=params,timeout=(8,45)); r.raise_for_status(); return r
    except requests.RequestException as e: raise ServiceError(f'No responde {url.split("?")[0]}: {type(e).__name__}') from e

def jget(url,params=None):
    try: data=get(url,{'f':'json',**(params or {})}).json()
    except ValueError as e: raise ServiceError('Respuesta JSON no válida') from e
    if 'error' in data: raise ServiceError(str(data['error'].get('message','Error ArcGIS')))
    return data

def image_from(data,size=None):
    try:
        im=Image.open(BytesIO(data)); im.load(); im=im.convert('RGBA')
    except Exception as e: raise ServiceError('Respuesta no es una imagen válida (posible excepción WMS)') from e
    if size and im.size!=tuple(size): raise ServiceError(f'Dimensiones de imagen inesperadas: {im.size} != {size}')
    return im

def pnoa_layer():
    try: root=ET.fromstring(get(PNOA,{'SERVICE':'WMS','REQUEST':'GetCapabilities','VERSION':'1.1.1'}).content)
    except ET.ParseError as e: raise ServiceError('GetCapabilities PNOA no válido') from e
    names=[e.text for e in root.findall('.//{*}Layer/{*}Name') if e.text]
    for n in ('OI.OrthoimageCoverage','PNOA'):
        if n in names: return n
    raise ServiceError('No se encuentra la capa PNOA esperada. Capas: '+', '.join(names)[:250])

def orthophoto(area,size):
    name=pnoa_layer()
    params={'SERVICE':'WMS','VERSION':'1.1.1','REQUEST':'GetMap','LAYERS':name,'STYLES':'','SRS':f'EPSG:{area.epsg}','BBOX':','.join(map(str,area.bbox)),'WIDTH':size[0],'HEIGHT':size[1],'FORMAT':'image/jpeg','EXCEPTIONS':'application/vnd.ogc.se_xml'}
    return image_from(get(PNOA,params).content,size)

def list_layers(url):
    return [l for l in jget(url).get('layers',[]) if not l.get('subLayerIds')]

def export_layer(url,lid,area,size,extra=None):
    # Request metadata first, to reject any silently expanded extent or wrong CRS.
    data=jget(url+'/export',{'bbox':','.join(map(str,area.bbox)),'bboxSR':area.epsg,'imageSR':area.epsg,'size':f'{size[0]},{size[1]}','format':'png32','transparent':'true','layers':f'show:{lid}','dpi':96,**(extra or {})})
    e=data.get('extent',{}); sr=e.get('spatialReference',{})
    if sr.get('latestWkid',sr.get('wkid'))!=area.epsg: raise ServiceError('CRS de imagen no coincide con UTM solicitado')
    try: actual=tuple(e[k] for k in ('xmin','ymin','xmax','ymax'))
    except KeyError as exc: raise ServiceError('No se recibió extensión cartográfica') from exc
    # ArcGIS may adjust extent slightly to pixel aspect ratio; plot actual extent.
    tol=max(area.width/size[0],area.height/size[1])*2
    if max(abs(a-b) for a,b in zip(actual,area.bbox))>tol: raise ServiceError('Extensión devuelta incompatible')
    if not data.get('href'): raise ServiceError('Exportación sin imagen')
    from urllib.parse import urlparse
    href=data['href']; host=urlparse(href)
    if host.scheme not in ('http','https') or host.hostname!='mapas.igme.es': raise ServiceError('URL de exportación inesperada')
    href=href.replace('http://','https://',1)
    return image_from(get(href).content,size),actual,data.get('scale')

def query_attributes(url,lid,area):
    endpoint=f'{url}/{lid}/query'
    spatial={'geometry':','.join(map(str,area.bbox)),'geometryType':'esriGeometryEnvelope','inSR':area.epsg,'spatialRel':'esriSpatialRelIntersects','where':'1=1'}
    ids=jget(endpoint,{**spatial,'returnIdsOnly':'true'}).get('objectIds')
    if ids is None: raise ServiceError('Consulta sin lista de identificadores')
    if len(ids)>5000: raise ServiceError('Más de 5.000 elementos; reduce el área para filtrar la leyenda')
    rows=[]
    for i in range(0,len(ids),250):
        r=jget(endpoint,{'objectIds':','.join(map(str,ids[i:i+250])),'outFields':'*','returnGeometry':'false'})
        if r.get('exceededTransferLimit') or 'features' not in r: raise ServiceError('Consulta incompleta')
        rows.extend(f['attributes'] for f in r['features'])
    if len(rows)!=len(ids): raise ServiceError('Número de elementos incompleto')
    return rows

def local_legend(entries,renderer,rows,display_field):
    """Legacy v0.1 compatibility only; UI now uses src.legends with vector QC."""
    if not rows: return [], 'Sin elementos intersectados'
    if renderer.get('type')=='simple': return [(e,'') for e in entries], 'Simbología simple'
    field=renderer.get('field1')
    if renderer.get('type')!='uniqueValue' or not field or renderer.get('field2') or any(field not in r for r in rows):
        return [(e,'') for e in entries], 'Catálogo completo (filtro no compatible)'
    descriptions={}
    for r in rows:
        val=str(r[field]); desc=' | '.join(str(r[k]) for k in ('CODE_UNIO','DESC_UNIT','NAME_EDA1','NAME_EDA2') if r.get(k))
        if not desc and display_field and r.get(display_field): desc=str(r[display_field])
        descriptions.setdefault(val,set()).add(desc)
    labels={str(e.get('label','')) for e in entries}
    if not set(descriptions).issubset(labels): return [(e,'') for e in entries], 'Catálogo completo (códigos no coincidentes)'
    return [(e,'; '.join(sorted(descriptions[str(e.get('label',''))]-{''}))) for e in entries if str(e.get('label','')) in descriptions], 'Filtrada por intersección espacial'

def legend_for(url,lid,entries,area):
    try:
        meta=jget(f'{url}/{lid}'); rows=query_attributes(url,lid,area)
        matched,status=local_legend(entries,meta.get('drawingInfo',{}).get('renderer',{}),rows,meta.get('displayField'))
        return matched,status,rows
    except ServiceError as e: return [(e0,'') for e0 in entries],f'Catálogo completo: {e}',None

def symbol_bytes(e):
    try: return base64.b64decode(e['imageData'],validate=True)
    except (ValueError,KeyError): return None
