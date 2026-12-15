import fitz, pytest
from geodoc.sources import Record, catalog_links, detail_links, igme_pdf_allowed, igme_search, openalex, crossref
from geodoc.library import Library, chunks

def pdf(texts):
    d=fitz.open()
    for t in texts:
        p=d.new_page();p.insert_text((72,72),t)
    b=d.tobytes();d.close();return b

def test_catalog():
    html='<table><tr><td><a href="Magna50Hoja.aspx?Id=923">Hoja 923</a></td><td>CÓRDOBA</td></tr></table>'
    result=catalog_links(html,'https://info.igme.es/cartografiadigital/geologica/Magna50.aspx','MAGNA')
    assert result[0][0]=='923' and 'CÓRDOBA' in result[0][1]

def test_detail():
    html='<a href="../memorias/MMagna0923.pdf">Memoria</a><a href="mapa.pdf">Mapa</a>'
    res=detail_links(html,'https://info.igme.es/x/hoja.aspx','MAGNA','923','Córdoba')
    assert len(res)==1 and res[0].pdf.endswith('MMagna0923.pdf')

def test_geode():
    res=detail_links('<a href="leyenda.pdf">Leyenda descriptiva</a>','https://info.igme.es/z.aspx','GEODE','Z2600','Guadalquivir')
    assert len(res)==1

def test_security():
    assert igme_pdf_allowed('https://info.igme.es/test.pdf')
    for url in ['http://localhost/test.pdf','https://info.igme.es.evil.org/test.pdf','https://x@info.igme.es/test.pdf','https://info.igme.es:999/test.pdf']:
        assert not igme_pdf_allowed(url)

def test_library():
    lib=Library(); data=pdf(['Margas azules del Guadalquivir. Arcillas expansivas.','Calizas y dolomias de prueba.'])
    key,new=lib.add(data,Record('Prueba','Sintético','https://example.com'))
    assert new and lib.add(data,Record('Prueba','Otra'))==(key,False)
    assert lib.search('márgas azules')[0]['page']==1
    assert lib.search('dolomias')[0]['page']==2
    assert len(lib.search('margas dolomias'))==0
    assert len(lib.search('margas dolomias','any'))==2
    assert lib.search('azules del','phrase')[0]['title']=='Sintético'
    assert lib.search('" OR *')==[]
    assert lib.pdf(key)==data
    lib.delete(key);assert not lib.search('margas')

def test_backup():
    lib=Library();lib.add(pdf(['Texto sintetico de prueba.','']),Record('Prueba','Documento'))
    assert 2 in __import__('json').loads(lib.list()[0]['empty_pages'])
    other=Library();assert other.restore(lib.backup())==1;assert other.restore(lib.backup())==0
    assert other.search('sintetico')[0]['page']==1

def test_invalid_pdf():
    with pytest.raises(ValueError):Library().add(b'not pdf',Record('x','x'))

def test_chunks():
    c=list(chunks(' '.join(str(i) for i in range(400))))
    assert len(c)==3 and c[1].split()[0]=='145'

def test_igme_mock(monkeypatch):
    class Response: text='<h1>Hoja 923 Córdoba</h1><a href="memoria.pdf">Memoria</a>'
    monkeypatch.setattr('geodoc.sources.get',lambda *a,**k:Response())
    assert igme_search('923','MAGNA')[0].identifier=='923'

def test_openalex_mock(monkeypatch):
    class Response:
        def json(self):return {'results':[{'id':'https://openalex.org/W1','display_name':'Geología de prueba','publication_year':2020,'best_oa_location':{'pdf_url':'https://example.org/a.pdf','license':'cc-by'}}]}
    monkeypatch.setattr('geodoc.sources.get',lambda *a,**k:Response())
    r=openalex('geologia')[0];assert r.year=='2020' and r.license=='cc-by'

def test_crossref_mock(monkeypatch):
    class Response:
        def json(self):return {'message':{'items':[{'title':['Prueba'],'DOI':'10.0/test','published':{'date-parts':[[2021]]}}]}}
    monkeypatch.setattr('geodoc.sources.get',lambda *a,**k:Response())
    assert crossref('test')[0].year=='2021'
