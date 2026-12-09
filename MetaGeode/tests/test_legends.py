import base64
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pytest
from PIL import Image
from shapely.geometry import box, mapping
from shapely.ops import transform
from pyproj import Transformer
from src.gis import Area, ServiceError
from src.legends import (query_features, match_symbol, symbol_visible, inventory,
                         compose_legends, in_scale, query_local_legend, export_checked_layer)

@pytest.fixture
def area(): return Area(350000,4200000,100,100,25830)


def symbol(label='unit',values=None,alpha=255):
    b=BytesIO(); Image.new('RGBA',(8,8),(255,0,0,alpha)).save(b,'PNG')
    return dict(label=label,imageData=base64.b64encode(b.getvalue()).decode(),**({'values':values} if values is not None else {}))


def meta():
    return {'objectIdField':'OBJECTID','geometryType':'esriGeometryPolygon','minScale':300000,'maxScale':0,
            'displayField':'DESC_UNIT','maxRecordCount':200,
            'drawingInfo':{'renderer':{'type':'uniqueValue','field1':'CODE_COTR','uniqueValueInfos':[
                {'value':'0001','label':'unit','symbol':{'type':'esriSFS','color':[255,0,0,255]}},
                {'value':'0000','label':'transparent','symbol':{'type':'esriSFS','color':[0,0,0,0],'outline':{'width':0,'color':[0,0,0,0]}}}]}}}


def row(unit='A',code='0001',zone='Z1'):
    return dict(CODE_COTR=code,CODE_UNIO=unit,ZONA=zone,DESC_UNIT='Test '+unit)


def test_values_preferred():
    r=meta()['drawingInfo']['renderer']; e=symbol('arbitrary label',['0001'])
    assert match_symbol([e],r,row())==e


def test_renderer_label_not_code():
    e=symbol('unit'); assert match_symbol([e],meta()['drawingInfo']['renderer'],row())==e


def test_ambiguous_values():
    assert match_symbol([symbol('a',['0001']),symbol('b',['0001'])],meta()['drawingInfo']['renderer'],row()) is None


def test_duplicate_labels():
    m=meta()['drawingInfo']['renderer']; m['uniqueValueInfos'][1]['label']='unit'
    assert match_symbol([symbol()],m,row()) is None


def test_multifield_renderer():
    r={'type':'uniqueValue','field1':'CODE_COTR','field2':'ZONA','fieldDelimiter':'|','uniqueValueInfos':[{'value':'0001|Z1','label':'Combined'}]}
    e=symbol('Combined',['0001|Z1']); assert match_symbol([e],r,row())==e


def test_transparent_symbol_renderer_and_png():
    r=meta()['drawingInfo']['renderer']; assert symbol_visible(symbol('transparent',['0000']),r,row(code='0000')) is False
    assert symbol_visible(symbol(alpha=0)) is False


def test_in_scale():
    assert in_scale(meta(),300000) is True
    assert in_scale(meta(),300001) is False
    assert in_scale({'maxScale':10000},9999) is False
    assert in_scale(meta(),None) is None


def test_union_same_unit_and_separate_zones(area):
    x,y,X,Y=area.bbox
    fs=[(row(),box(x,y,x+40,Y)),(row(),box(x+30,y,x+60,Y)),(row(zone='Z2'),box(x+60,y,X,Y))]
    rec,qc=inventory(fs,[symbol()],meta(),area,10000)
    assert len(rec)==2 and sorted(r['area_m2'] for r in rec)==[4000,6000]
    assert qc['cobertura_m2']==10000 and qc['solape_excedente_m2']==0


def test_overlap_and_gaps(area):
    x,y,X,Y=area.bbox
    rec,qc=inventory([(row('A'),box(x,y,x+40,Y)),(row('B'),box(x+20,y,x+80,Y))],[symbol()],meta(),area,10000)
    assert len(rec)==2 and qc['solape_excedente_m2']==2000 and qc['sin_cobertura_m2']==2000


def test_transparent_and_scale_inventory(area):
    f=[(row(code='0000'),box(*area.bbox))]; rec,_=inventory(f,[symbol('transparent',['0000'])],meta(),area,10000)
    assert rec[0]['estado']=='símbolo transparente'
    rec,_=inventory(f,[symbol('transparent',['0000'])],meta(),area,400000)
    assert rec[0]['estado']=='fuera de escala'


def test_visible_alpha_and_opaque_cover(area):
    x,y,X,Y=area.bbox; size=(100,100)
    rec,qc=inventory([(row('A'),box(x,y,x+50,Y)),(row('B'),box(x+50,y,X,Y))],[symbol()],meta(),area,10000)
    g={'a':{'title':'test','status':'local','records':rec,'qc':qc}}
    base=Image.new('RGBA',size,'red'); top=Image.new('RGBA',size,(0,0,0,0)); top.paste((0,0,0,255),(0,0,50,100))
    groups,inv=compose_legends([('a',base,area.bbox,1),('pnoa',top,area.bbox,1)],g,area,size)
    assert len(groups[0]['entries'])==1 and 'B' in groups[0]['entries'][0][0]['label']
    assert [r['pixeles_candidatos'] for r in inv['a']['records']]==[0,5000]
    groups,_=compose_legends([('a',base,area.bbox,1),('pnoa',top,area.bbox,.5)],g,area,size)
    assert len(groups[0]['entries'])==2
    groups,inv=compose_legends([('pnoa',base,area.bbox,1)],g,area,size)
    assert not groups and all(r['pixeles_candidatos']==0 for r in inv['a']['records'])


def test_alpha_zero_and_discrepancy(area):
    rec,qc=inventory([(row(),box(*area.bbox))],[symbol()],meta(),area,10000)
    rec[0]['contraste_servidor']=False; g={'a':{'title':'a','status':'local','records':rec,'qc':qc}}
    groups,inv=compose_legends([('a',Image.new('RGBA',(10,10),'red'),area.bbox,1)],g,area,(10,10))
    assert not groups[0]['entries'] and 'discrepancia' in inv['a']['records'][0]['estado']
    groups,_=compose_legends([('a',Image.new('RGBA',(10,10),(0,0,0,0)),area.bbox,1)],g,area,(10,10))
    assert not groups[0]['entries']


def feature(area,g,fid):
    t=Transformer.from_crs(area.epsg,4326,always_xy=True)
    return {'type':'Feature','properties':{**row(),'OBJECTID':fid},'geometry':mapping(transform(t.transform,g))}


def test_vector_query_clips_and_checks_ids(area):
    x,y,X,Y=area.bbox
    fs=[feature(area,box(x-10,y-10,x+50,Y+10),1),feature(area,box(X+1,y,X+10,Y),2)]
    with patch('src.legends.jget',side_effect=[{'objectIds':[1,2],'objectIdFieldName':'OBJECTID'},{'type':'FeatureCollection','features':fs}]):
        result=query_features('https://example.test',8,area,meta())
    assert len(result)==1 and result[0][1].area==pytest.approx(5000,abs=.001)


def test_incomplete_ids(area):
    f=feature(area,box(*area.bbox),1)
    with patch('src.legends.jget',side_effect=[{'objectIds':[1,2],'objectIdFieldName':'OBJECTID'},{'type':'FeatureCollection','features':[f,f]}]):
        with pytest.raises(ServiceError): query_features('https://example.test',8,area,meta())


def test_query_legends_contrast(area):
    fs=[(row(),box(*area.bbox))]; e=symbol('unit',['0001'])
    with patch('src.legends.query_features',return_value=fs),patch('src.legends.jget',return_value={'layers':[{'layerId':8,'legend':[e]}]}):
        rec,qc,_=query_local_legend('https://example.test',8,area,(100,100),[e],meta(),10000)
    assert rec[0]['contraste_servidor'] is True and 'Recibida' in qc['queryLegends']


def test_query_legends_unavailable(area):
    with patch('src.legends.query_features',return_value=[(row(),box(*area.bbox))]),patch('src.legends.jget',side_effect=ServiceError('no soportado')):
        rec,qc,_=query_local_legend('https://example.test',8,area,(100,100),[symbol()],meta(),10000)
    assert 'contraste_servidor' not in rec[0] and 'No disponible' in qc['queryLegends']


def test_cached_service_wms_individual(area):
    b=BytesIO(); Image.new('RGBA',(10,10),'red').save(b,'PNG')
    cap=b'<WMT_MS_Capabilities version="1.1.1"><Capability><Layer><Layer><Name>8</Name><Title>Recintos</Title></Layer></Layer></Capability></WMT_MS_Capabilities>'
    with patch('src.legends.get',side_effect=[SimpleNamespace(content=cap),SimpleNamespace(content=b.getvalue())]) as get:
        im,ext,scale,method=export_checked_layer('https://example.test/rest/services/a/MapServer',8,area,(10,10),{'singleFusedMapCache':True},{'name':'Recintos'})
    assert im.size==(10,10) and ext==area.bbox and 'WMS' in method
    assert get.call_args.args[1]['LAYERS']=='8' and get.call_args.args[1]['SRS']=='EPSG:25830'


def test_dynamic_service_rest(area):
    im=Image.new('RGBA',(10,10),'red')
    with patch('src.legends.export_layer',return_value=(im,area.bbox,10000)):
        assert export_checked_layer('https://example.test',8,area,(10,10),{},{} )[3]=='ArcGIS REST export'


def test_exact_boundary_and_polygon_hole(area):
    x,y,X,Y=area.bbox
    from shapely.geometry import Polygon
    hole=Polygon([(x,y),(X,y),(X,Y),(x,Y)],holes=[[(x+25,y+25),(x+75,y+25),(x+75,y+75),(x+25,y+75)]])
    fs=[feature(area,hole,1),feature(area,box(X,y,X+10,Y),2)]
    with patch('src.legends.jget',side_effect=[{'objectIds':[1,2],'objectIdFieldName':'OBJECTID'},{'type':'FeatureCollection','features':fs}]):
        result=query_features('https://example.test',8,area,meta())
    assert len(result)==1 and result[0][1].area==pytest.approx(7500,abs=.001)


def test_cached_dynamic_individual(area):
    im=Image.new('RGBA',(10,10),'red')
    with patch('src.legends.export_layer',return_value=(im,area.bbox,10000)) as export:
        assert export_checked_layer('https://example.test',8,area,(10,10),{'singleFusedMapCache':True,'supportsDynamicLayers':True},{})[3]=='ArcGIS REST dynamicLayers'
    import json
    assert json.loads(export.call_args.args[4]['dynamicLayers'])==[{'id':8,'source':{'type':'mapLayer','mapLayerId':8}}]


def test_subpixel_no_candidate(area):
    x,y,X,Y=area.bbox
    records,qc=inventory([(row(),box(x+.01,y+.01,x+.02,y+.02))],[symbol()],meta(),area,10000)
    groups,inv=compose_legends([('a',Image.new('RGBA',(10,10),'red'),area.bbox,1)],{'a':{'title':'test','status':'local','records':records,'qc':qc}},area,(10,10))
    assert not groups[0]['entries'] and inv['a']['records'][0]['area_m2']>0


def test_local_pdf_legend_not_truncated():
    from src.render import legend_pages
    import matplotlib.pyplot as plt
    group={'title':'Local','status':'Test','entries':[(dict(label=f'Unit{i:03}'),'description') for i in range(121)]}
    pages=list(legend_pages([group]))
    try:
        texts=[t.get_text() for p in pages for t in p.texts]
        assert 'Unit120' in texts and all(f'Unit{i:03}' in texts for i in range(121))
    finally:
        for p in pages: plt.close(p)


def test_full_description_and_inventory_export(area):
    from src.render import map_figure, bundle
    import zipfile, json
    import matplotlib.pyplot as plt
    im=Image.new('RGBA',(10,10),'red'); fig=map_figure(area,[(im,area.bbox,1)],'SYNTHETIC')
    rec,qc=inventory([(row(),box(*area.bbox))],[symbol()],meta(),area,10000)
    groups,inv=compose_legends([('a',im,area.bbox,1)],{'a':{'title':'test','status':'local','records':rec,'qc':qc}},area,(10,10))
    try:
        data=bundle(fig,groups,{'demo':True},area,{},[('a',im,area.bbox)],inv)
        with zipfile.ZipFile(BytesIO(data)) as z:
            r=json.loads(z.read('inventario_geologico.json'))['a']['records'][0]
            assert r['area_m2']==10000 and r['pixeles_candidatos']==100
            assert 'records' not in json.loads(z.read('leyendas.json'))[0]
            assert '100.00%' in groups[0]['entries'][0][1]
    finally: plt.close(fig)
