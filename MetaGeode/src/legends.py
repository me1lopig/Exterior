"""Local geological inventory and conservative, pixel-grid legend visibility QC."""
from collections import defaultdict
from io import BytesIO
import math
import numpy as np
from PIL import Image
from pyproj import Transformer
from shapely import intersects_xy
from shapely.geometry import shape, mapping, box
from shapely.ops import transform, unary_union
from .gis import jget, get, image_from, export_layer, ServiceError, symbol_bytes


def query_features(url, lid, area, meta):
    """Fetch all IDs, then GeoJSON in WGS84; check completeness and reproject."""
    endpoint = f'{url}/{lid}/query'
    spatial = dict(geometry=','.join(map(str, area.bbox)), geometryType='esriGeometryEnvelope',
                   inSR=area.epsg, spatialRel='esriSpatialRelIntersects', where='1=1')
    info = jget(endpoint, {**spatial, 'returnIdsOnly':'true'})
    ids = info.get('objectIds')
    oid = info.get('objectIdFieldName') or meta.get('objectIdField')
    if ids is None or not oid or len(ids) != len(set(ids)):
        raise ServiceError('Identificadores incompletos o ambiguos')
    if len(ids) > 5000:
        raise ServiceError('Más de 5.000 elementos: reduce la extensión')
    seen, features = set(), []
    t = Transformer.from_crs(4326, area.epsg, always_xy=True)
    rect = box(*area.bbox)
    batch = max(1, min(200, int(meta.get('maxRecordCount') or 200)))
    for i in range(0, len(ids), batch):
        part = jget(endpoint, dict(f='geojson', objectIds=','.join(map(str,ids[i:i+batch])),
                                  outFields='*', returnGeometry='true', outSR=4326))
        if part.get('type') != 'FeatureCollection' or part.get('exceededTransferLimit') or 'features' not in part:
            raise ServiceError('Respuesta vectorial incompleta')
        if part.get('crs'):
            name = str(part['crs'].get('properties',{}).get('name','')).upper()
            if not (name.endswith('4326') or name.endswith('CRS84')):
                raise ServiceError('CRS GeoJSON inesperado')
        for f in part['features']:
            row = f.get('properties') or {}; fid = row.get(oid, f.get('id'))
            if fid not in ids[i:i+batch] or fid in seen:
                raise ServiceError('Identificador ausente, duplicado o inesperado')
            seen.add(fid)
            try:
                g = shape(f['geometry'])
                if g.is_empty or not g.is_valid: raise ValueError('geometría inválida')
                a,b,c,d = g.bounds
                if not (-180 <= a <= c <= 180 and -90 <= b <= d <= 90): raise ValueError('coordenadas no geográficas')
                g = transform(t.transform, g).intersection(rect, grid_size=1e-6)
            except Exception as exc:
                raise ServiceError(f'Geometría no utilizable (ID {fid}): {exc}') from exc
            # Boundary-only contact is not a geological polygon/line within the area.
            typ = meta.get('geometryType')
            if g.is_empty or (typ == 'esriGeometryPolygon' and g.area <= 0) or (typ == 'esriGeometryPolyline' and g.length <= 0):
                continue
            features.append((row,g))
    if seen != set(ids): raise ServiceError('Faltan elementos de la consulta vectorial')
    return features


def renderer_value(row, renderer):
    fields = [renderer.get(f'field{i}') for i in (1,2,3) if renderer.get(f'field{i}')]
    if not fields or any(f not in row for f in fields): return None
    if any(row[f] is None for f in fields): return None
    return (renderer.get('fieldDelimiter') or ', ').join(str(row[f]) for f in fields)


def match_symbol(entries, renderer, row):
    """Use explicit legend values, then renderer value -> unique label; no color guessing."""
    if renderer.get('type') == 'simple':
        return entries[0] if len(entries)==1 else None
    if renderer.get('type') != 'uniqueValue': return None
    value = renderer_value(row, renderer)
    if value is None: return None
    hits = [e for e in entries if value in [str(v) for v in (e.get('values') or [])]]
    if hits: return hits[0] if len(hits)==1 else None
    infos = [i for i in renderer.get('uniqueValueInfos',[]) if str(i.get('value'))==value]
    if len(infos)!=1: return None
    label = str(infos[0].get('label',value))
    if sum(str(i.get('label',i.get('value')))==label for i in renderer.get('uniqueValueInfos',[]))!=1: return None
    hits = [e for e in entries if not e.get('values') and str(e.get('label',''))==label]
    return hits[0] if len(hits)==1 else None


def symbol_visible(entry, renderer=None, row=None):
    if not entry: return None
    renderer = renderer or {}
    symbol = renderer.get('symbol') if renderer.get('type')=='simple' else None
    if renderer.get('type')=='uniqueValue':
        value = renderer_value(row or {},renderer)
        infos = [i for i in renderer.get('uniqueValueInfos',[]) if str(i.get('value'))==value]
        if len(infos)==1: symbol=infos[0].get('symbol')
    if symbol and symbol.get('type') in ('esriSFS','esriSLS','esriSMS'):
        color = symbol.get('color'); outline=symbol.get('outline') or {}
        outline_color=outline.get('color')
        if isinstance(color,list) and len(color)==4 and color[3]==0 and (
            not outline or not outline.get('width',1) or
            isinstance(outline_color,list) and len(outline_color)==4 and outline_color[3]==0):
            return False
    data = symbol_bytes(entry)
    if not data: return None
    try:
        with Image.open(BytesIO(data)) as im:
            return im.convert('RGBA').getchannel('A').getextrema()[1]>0
    except (OSError,ValueError): return None


def in_scale(meta, scale):
    if scale is None or not math.isfinite(scale) or scale <= 0: return None
    return not ((meta.get('minScale') or 0) and scale>meta['minScale'] or
                (meta.get('maxScale') or 0) and scale<meta['maxScale'])


def inventory(features, entries, meta, area, scale):
    renderer = meta.get('drawingInfo',{}).get('renderer',{})
    groups = defaultdict(list)
    for row,g in features:
        value = renderer_value(row,renderer)
        # Never combine distinct GEODE units or regions merely because they share a symbol.
        key = (str(row.get('ZONA','')),str(row.get('CODE_UNIO','')),str(row.get('CODE_COTR') or value or ''),
               str(row.get('DESC_UNIT') or row.get(meta.get('displayField')) or ''),
               str(row.get('NAME_EDA1') or ''),str(row.get('NAME_EDA2') or ''),value)
        groups[key].append((row,g))
    records, geometries = [], []
    is_polygon = meta.get('geometryType')=='esriGeometryPolygon'
    for key, items in groups.items():
        zone,unit,code,desc,age1,age2,value = key
        g = unary_union([p[1] for p in items]); row = items[0][0]
        e = match_symbol(entries,renderer,row)
        vis = symbol_visible(e,renderer,row)
        scale_ok = in_scale(meta,scale)
        state = ('fuera de escala' if scale_ok is False else 'símbolo no identificado' if e is None else
                 'símbolo transparente' if vis is False else 'símbolo sin verificar' if vis is None else 'candidata')
        a = g.area if is_polygon else None
        records.append(dict(zona=zone,unidad=unit,codigo_simbolo=code,descripcion=desc,edad_inferior=age1,edad_superior=age2,
                            area_m2=a,porcentaje_rectangulo=(100*a/(area.width*area.height) if a is not None else None),
                            estado=state,escala_verificada=scale_ok,simbolo=e,geometria_utm=mapping(g),valor_renderer=value))
        if is_polygon: geometries.append(g)
    qc = {}
    if is_polygon:
        covered = unary_union(geometries).area if geometries else 0.0
        total = area.width*area.height
        qc = dict(superficie_rectangulo_m2=total,cobertura_m2=covered,sin_cobertura_m2=max(0,total-covered),
                  solape_excedente_m2=max(0,sum(g.area for g in geometries)-covered))
    return records,qc


def query_local_legend(url,lid,area,size,entries,meta,scale):
    features = query_features(url,lid,area,meta)
    records,qc = inventory(features,entries,meta,area,scale)
    # Compare against server's extent-filtered legend. It confirms classes, not individual pixels.
    try:
        ans = jget(url+'/queryLegends',dict(bbox=','.join(map(str,area.bbox)),bboxSR=area.epsg,imageSR=area.epsg,
                      size=f'{size[0]},{size[1]}',dpi=96,layers=f'show:{lid}',returnVisibleOnly='true'))
        layer = next((l for l in ans.get('layers',[]) if l.get('layerId')==lid),None)
        if layer is None or not isinstance(layer.get('legend'),list): raise ServiceError('Sin leyenda local del servidor')
        for r in records:
            if r['simbolo'] is not None:
                r['contraste_servidor'] = match_symbol(layer['legend'],meta.get('drawingInfo',{}).get('renderer',{}),
                     next(row for row,g in features if renderer_value(row,meta.get('drawingInfo',{}).get('renderer',{}))==r['valor_renderer'])) is not None
        qc['queryLegends']='Recibida; contraste de clases (no de píxeles)'
    except (ServiceError,StopIteration,TypeError,ValueError) as exc:
        qc['queryLegends']=f'No disponible: {exc}'
    return records,qc,[row for row,g in features]


def aligned_alpha(im, extent, area, size, opacity):
    x,y,X,Y = area.bbox; a,b,A,B = extent; w,h = size
    coeff = ((X-x)/w*im.width/(A-a),0,(x-a)*im.width/(A-a),0,(Y-y)/h*im.height/(B-b),(B-Y)*im.height/(B-b))
    alpha = im.convert('RGBA').getchannel('A').transform(size,Image.Transform.AFFINE,coeff,Image.Resampling.NEAREST,fillcolor=0)
    return np.asarray(alpha,dtype=np.float32)*(opacity/255)


def visible_inventory(records, area, size, contribution):
    """Conservative geometry/alpha cross-check at output pixel centres; not image classification."""
    x,y,X,Y=area.bbox; w,h=size; dx=(X-x)/w; dy=(Y-y)/h
    xs=x+(np.arange(w)+.5)*dx; ys=Y-(np.arange(h)+.5)*dy
    entries=[]; updated=[]
    for orig in records:
        r=dict(orig); state=r['estado']; pixels=0
        if state=='candidata':
            g=shape(r['geometria_utm'])
            # Lines/points: approximate footprint; exact stroke and marker offsets are not inferred.
            if r['area_m2'] is None: g=g.buffer(math.hypot(dx,dy)/2)
            a,b,A,B=g.bounds
            cols=np.flatnonzero((xs>=a)&(xs<=A)); rows=np.flatnonzero((ys>=b)&(ys<=B))
            if cols.size and rows.size:
                mask=intersects_xy(g,xs[cols][None,:],ys[rows][:,None])
                pixels=int(np.count_nonzero(mask & (contribution[np.ix_(rows,cols)]>=1/255)))
            if not pixels: state='sin píxeles candidatos (subpíxel, ausencia raster u ocultación)'
            elif r.get('contraste_servidor') is False: state='discrepancia con queryLegends; revisar'
            else: state='visibilidad candidata' if r.get('contraste_servidor') is not True else 'clase contrastada; visibilidad candidata'
            if pixels and r.get('contraste_servidor') is not False:
                e=dict(r['simbolo']); e['label']=' / '.join(v for v in (r['zona'],r['unidad'],r['codigo_simbolo']) if v) or e.get('label','')
                desc=' | '.join(v for v in (r['descripcion'],r['edad_inferior'],r['edad_superior']) if v)
                if r['area_m2'] is not None: desc+=f" | {r['area_m2']/10000:.3f} ha ({r['porcentaje_rectangulo']:.2f}% del rectángulo)"
                entries.append((e,desc))
        r.update(estado=state,pixeles_candidatos=pixels); updated.append(r)
    return entries,updated


def compose_legends(stack, groups, area, size):
    """stack is bottom-to-top (key,image,extent,opacity). Account for upper-layer alpha."""
    remaining=np.ones((size[1],size[0]),dtype=np.float32); out=[]; inventory_all={}
    for key,im,extent,opacity in reversed(stack):
        alpha=aligned_alpha(im,extent,area,size,opacity)
        contrib=alpha*remaining; remaining*=1-alpha
        group=groups.get(key)
        if group is None: continue
        g=dict(group)
        if 'records' in g:
            g['entries'],records=visible_inventory(g['records'],area,size,contrib)
            inventory_all[key]={'title':g['title'],'records':records,'qc':g.get('qc',{})}
            g['status']+=f" | {len(g['entries'])} entradas candidatas de {len(records)} unidades. Geometría y alfa, no identificación de píxel individual."
            qc=g.get('qc',{})
            if 'sin_cobertura_m2' in qc:
                g['status']+=f" | Sin cobertura: {qc['sin_cobertura_m2']/10000:.3f} ha; exceso por solape: {qc['solape_excedente_m2']/10000:.3f} ha."
        elif not np.any(contrib>=1/255):
            g['entries']=[]; g['status']+=' | Capa sin contribución visible.'
        out.append(g)
    for key,g in groups.items():
        if key not in inventory_all and 'records' in g:
            inventory_all[key]={'title':g['title'],'records':[
                {**r,'estado':'capa no visible o no descargada' if r['estado']=='candidata' else r['estado'],
                 'pixeles_candidatos':0} for r in g['records']], 'qc':g.get('qc',{})}
    return list(reversed(out)),inventory_all


def export_checked_layer(url,lid,area,size,service_meta,layer_meta):
    """Avoid treating a fused cache as a separable layer; use WMS for cached maps."""
    if not service_meta.get('singleFusedMapCache'):
        im,ext,scale=export_layer(url,lid,area,size)
        return im,ext,scale,'ArcGIS REST export'
    if service_meta.get('supportsDynamicLayers'):
        import json
        dynamic=json.dumps([{'id':lid,'source':{'type':'mapLayer','mapLayerId':lid}}],separators=(',',':'))
        try:
            im,ext,scale=export_layer(url,lid,area,size,{'dynamicLayers':dynamic})
            return im,ext,scale,'ArcGIS REST dynamicLayers'
        except ServiceError:
            pass  # Only fallback to a named WMS layer, not a fused cache.
    import xml.etree.ElementTree as ET
    wms=url.replace('/rest/services/','/services/')+'/WMSServer'
    try:
        root=ET.fromstring(get(wms,dict(SERVICE='WMS',REQUEST='GetCapabilities',VERSION='1.1.1')).content)
    except ET.ParseError as exc:
        raise ServiceError('GetCapabilities WMS no válido') from exc
    named=[]
    for layer in root.findall('.//{*}Layer'):
        n=layer.find('{*}Name'); title=layer.find('{*}Title')
        if n is not None and n.text:
            named.append((n.text,title.text if title is not None else ''))
    hits=[n for n,title in named if n==str(lid)]
    if not hits: hits=[n for n,title in named if title==layer_meta.get('name') or n==layer_meta.get('name')]
    if len(set(hits))!=1: raise ServiceError('No se puede identificar de forma inequívoca la capa WMS individual')
    version=root.get('version','1.1.1')
    params=dict(SERVICE='WMS',REQUEST='GetMap',VERSION=version,LAYERS=hits[0],STYLES='',
                BBOX=','.join(map(str,area.bbox)),WIDTH=size[0],HEIGHT=size[1],FORMAT='image/png',TRANSPARENT='TRUE')
    params['CRS' if version.startswith('1.3') else 'SRS']=f'EPSG:{area.epsg}'
    im=image_from(get(wms,params).content,size)
    # WMS standard nominal pixel size; not a measured map scale or source precision.
    scale=(area.width/size[0])/0.00028
    return im,area.bbox,scale,'WMS individual; escala nominal'
