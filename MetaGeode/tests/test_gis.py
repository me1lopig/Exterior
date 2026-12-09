import json, zipfile
from io import BytesIO
from unittest.mock import patch
import pytest
from PIL import Image
from src.gis import Area, nice_step, local_legend, export_layer, ServiceError, query_attributes, image_from, pnoa_layer
from src.render import map_figure, png, pdf, bundle
import matplotlib.pyplot as plt

@pytest.fixture
def area(): return Area(350000,4200000,2000,1000,25830)

def test_bbox(area): assert area.bbox==(349000,4199500,351000,4200500)
def test_size(area): assert area.size()==(1600,800)
def test_roundtrip(area):
    from pyproj import Transformer
    x,y=Transformer.from_crs(4326,25830,always_xy=True).transform(*area.lonlat)
    assert (x,y)==pytest.approx((area.x,area.y),abs=.01)
@pytest.mark.parametrize('bad',[(-1,4200000,1000,1000,25830),(350000,4200000,0,1000,25830),(350000,4200000,1000,1000,3857),(350000,4200000,100000,100,25830)])
def test_invalid(bad):
    with pytest.raises(ValueError): Area(*bad)
def test_geojson(area):
    ring=area.geojson()['geometry']['coordinates'][0]; assert ring[0]==ring[-1] and len(ring)==5
    assert all(-180<=x<=180 and -90<=y<=90 for x,y in ring)
def test_grid(): assert nice_step(2000)==500

def test_legend():
    entries=[{'label':'0001'},{'label':'0002'}]; rows=[{'CODE_COTR':'0002','DESC_UNIT':'unidad de prueba'}]
    result,status=local_legend(entries,{'type':'uniqueValue','field1':'CODE_COTR'},rows,'DESC_UNIT')
    assert result==[(entries[1],'unidad de prueba')] and 'Filtrada' in status

def test_legend_no_match():
    entries=[{'label':'1'}]; result,status=local_legend(entries,{'type':'uniqueValue','field1':'code'},[{'code':'2'}],None)
    assert result==[(entries[0],'')] and 'completo' in status

def test_query_empty(area):
    with patch('src.gis.jget',return_value={'objectIds':[]}): assert query_attributes('https://example.test',8,area)==[]

def test_query_incomplete(area):
    with patch('src.gis.jget',side_effect=[{'objectIds':[1,2]},{'features':[{'attributes':{'OBJECTID':1}}]}]):
        with pytest.raises(ServiceError): query_attributes('https://example.test',8,area)

def test_query_pages(area):
    ids=list(range(251)); rows=[{'attributes':{'OBJECTID':i}} for i in ids]
    with patch('src.gis.jget',side_effect=[{'objectIds':ids},{'features':rows[:250]},{'features':rows[250:]}]):
        assert len(query_attributes('https://example.test',8,area))==251

def test_image_validation():
    with pytest.raises(ServiceError): image_from(b'<xml>error</xml>')

def test_export_wrong_crs(area):
    with patch('src.gis.jget',return_value={'extent':{'spatialReference':{'wkid':3857}}}):
        with pytest.raises(ServiceError): export_layer('https://example.test',8,area,(1600,800))

def test_export_correct(area):
    from types import SimpleNamespace
    b=BytesIO(); Image.new('RGBA',(160,80),'red').save(b,'PNG')
    e=dict(zip(('xmin','ymin','xmax','ymax'),area.bbox)); e['spatialReference']={'wkid':25830}
    with patch('src.gis.jget',return_value={'extent':e,'href':'https://mapas.igme.es/output/test.png','scale':10000}),patch('src.gis.get',return_value=SimpleNamespace(content=b.getvalue())):
        im,ext,scale=export_layer('https://example.test',8,area,(160,80)); assert ext==area.bbox and im.size==(160,80) and scale==10000

def test_pnoa_layer():
    from types import SimpleNamespace
    with patch('src.gis.get',return_value=SimpleNamespace(content=b'<WMS_Capabilities><Layer><Layer><Name>OI.OrthoimageCoverage</Name></Layer></Layer></WMS_Capabilities>')): assert pnoa_layer()=='OI.OrthoimageCoverage'

def test_outputs(area):
    im=Image.new('RGBA',(160,80),'#e6b968'); fig=map_figure(area,[(im,area.bbox,.5)],'PRUEBA SINTÉTICA')
    assert fig.axes[0].get_xlim()==pytest.approx((349000,351000))
    assert png(fig).startswith(b'\x89PNG'); assert pdf(fig,[]).startswith(b'%PDF')
    data=bundle(fig,[],{'demo':True},area,{},[('test',im,area.bbox)])
    with zipfile.ZipFile(BytesIO(data)) as z:
        assert json.loads(z.read('metadatos.json'))['demo']
        world=list(map(float,z.read('capas/test.pgw').decode().splitlines()))
        assert world==pytest.approx([12.5,0,0,-12.5,349006.25,4200493.75])
    plt.close(fig)
