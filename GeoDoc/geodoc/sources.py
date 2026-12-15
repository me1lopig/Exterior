from dataclasses import dataclass, asdict
import re, unicodedata
from urllib.parse import urljoin, urlsplit
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup

BASE='https://info.igme.es/cartografiadigital/geologica/'
MAGNA=BASE+'Magna50.aspx?language=es'
GEODE=BASE+'Geode.aspx?language=es'
MANUAL={'SID - IGME':'https://info.igme.es/consultasid/index.asp','DIGITAL.CSIC':'https://digital.csic.es/','Geogaceta':'https://recyt.fecyt.es/index.php/geogaceta','Boletín Geológico y Minero':'https://bgm.revistas.csic.es/','CEDEX':'https://www.cedex.es/'}
MAX_BYTES=30*1024*1024
HEADERS={'User-Agent':'GeoDoc-Espana/0.2 (consulta documental bajo demanda)'}
@dataclass(frozen=True)
class Record:
    source:str
    title:str
    url:str=''
    pdf:str=''
    authors:str=''
    year:str=''
    license:str=''
    identifier:str=''
    def to_dict(self): return asdict(self)

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))

def words(s): return re.findall(r'[^\W_]+',norm(s),re.UNICODE)

def match(q,text):
    ts=words(q); text=norm(text)
    return bool(ts) and all(t in text for t in ts)

def get(url,params=None):
    r=requests.get(url,params=params,headers=HEADERS,timeout=(8,20)); r.raise_for_status(); return r

def catalog_links(html,base,kind):
    soup=BeautifulSoup(html,'html.parser'); out={}
    target='magna50hoja.aspx' if kind=='MAGNA' else 'geodezona.aspx'
    for a in soup.select('a[href]'):
        href=urljoin(base,a['href']); label=a.get_text(' ',strip=True)
        if target not in href.lower(): continue
        m=re.search(r'[?&]id=([A-Za-z0-9]+)',href,re.I)
        if not m: continue
        code=m.group(1).upper(); row=a.find_parent('tr'); context=row.get_text(' ',strip=True) if row else label
        if len(context)>250: context=label
        old=out.get(code,('',''))[0]
        if len(context)>len(old): out[code]=(context,href)
    return [(code,title,url) for code,(title,url) in out.items()]

def detail_links(html,url,kind,code,title):
    result=[]; seen=set()
    for a in BeautifulSoup(html,'html.parser').select('a[href]'):
        link=urljoin(url,a['href']); label=a.get_text(' ',strip=True) or a.get('title','')
        n=norm(label+' '+link)
        if not urlsplit(link).path.lower().endswith('.pdf'): continue
        if kind=='MAGNA' and not ('memoria' in n or 'mmagna' in n): continue
        if kind=='GEODE' and not ('leyenda' in n or 'referencia' in n): continue
        if link in seen: continue
        seen.add(link); result.append(Record(kind,f'{title} — {label or "Documento PDF"}',url,link,identifier=code))
    return result

def igme_search(query,kind,limit=10):
    base=MAGNA if kind=='MAGNA' else GEODE
    # Direct identifier lookup avoids downloading the complete catalog.
    q=query.strip(); clean=q.upper()
    if kind=='MAGNA' and re.fullmatch(r'\d{1,4}[A-Z]?',clean):
        code=clean.lstrip('0') or '0'; items=[(code,'Hoja '+code,BASE+'Magna50Hoja.aspx?Id='+code)]
    elif kind=='GEODE' and re.fullmatch(r'Z\d{4}',clean):
        items=[(clean,'Zona '+clean,BASE+'geodezona.aspx?Id='+clean)]
    else:
        catalog=catalog_links(get(base).text,base,kind)
        if not catalog: raise ValueError('No se han reconocido registros del catálogo; posible cambio de estructura.')
        items=[(c,t,u) for c,t,u in catalog if match(q,c+' '+t)]
    items=items[:min(limit,12)]
    def fetch(item):
        code,title,url=item
        try:
            html=get(url).text; soup=BeautifulSoup(html,'html.parser')
            heading=next((x.get_text(' ',strip=True) for x in soup.select('h1,h2') if code in x.get_text()),'')
            if heading: title=heading
            docs=detail_links(html,url,kind,code,title)
            if docs: return docs
            return [Record(kind,title+' — ficha sin PDF identificado',url,identifier=code)]
        except (requests.RequestException,ValueError) as e:
            return [Record(kind,title+' — ficha no comprobada',url,identifier=code)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [r for group in pool.map(fetch,items) for r in group]

def openalex(query,limit=15,key='',year_min=None,year_max=None,oa=False):
    params={'search':query,'per_page':min(limit,50)}; filters=[]
    if year_min: filters.append('from_publication_date:'+str(year_min)+'-01-01')
    if year_max: filters.append('to_publication_date:'+str(year_max)+'-12-31')
    if oa: filters.append('is_oa:true')
    if filters: params['filter']=','.join(filters)
    if key: params['api_key']=key
    try: data=get('https://api.openalex.org/works',params).json()
    except requests.RequestException as e:
        # Do not expose API keys in the UI via request exception URLs.
        raise RuntimeError('OpenAlex no disponible o cuota/API key inválida.') from None
    if 'results' not in data: raise ValueError('Respuesta OpenAlex no reconocida')
    out=[]
    for w in data['results']:
        loc=w.get('best_oa_location') or {}; primary=w.get('primary_location') or {}
        author=', '.join(a.get('author',{}).get('display_name','') for a in w.get('authorships',[])[:8])
        out.append(Record('OpenAlex',w.get('display_name') or 'Sin título',loc.get('landing_page_url') or primary.get('landing_page_url') or w.get('doi') or w['id'],loc.get('pdf_url') or '',author,str(w.get('publication_year') or ''),loc.get('license') or '',w.get('doi') or w['id']))
    return out

def crossref(query,limit=15,year_min=None,year_max=None):
    p={'query.bibliographic':query,'rows':min(limit,50)}; filters=[]
    if year_min: filters.append(f'from-pub-date:{year_min}-01-01')
    if year_max: filters.append(f'until-pub-date:{year_max}-12-31')
    if filters:p['filter']=','.join(filters)
    data=get('https://api.crossref.org/works',p).json()['message']['items']; out=[]
    for w in data:
        author=', '.join(' '.join(filter(None,[a.get('given'),a.get('family')])) for a in w.get('author',[])[:8]); parts=(w.get('published') or {}).get('date-parts',[[None]])
        year=str(parts[0][0] or '') if parts and parts[0] else ''
        doi=w.get('DOI',''); out.append(Record('Crossref',(w.get('title') or ['Sin título'])[0],w.get('URL') or 'https://doi.org/'+doi,'',author,year,'',doi))
    return out

def igme_pdf_allowed(url):
    try:
        p=urlsplit(url); return p.scheme in ('http','https') and p.hostname in ('info.igme.es','www.igme.es','web.igme.es') and not p.username and not p.password and p.port in (None,80,443) and p.path.lower().endswith('.pdf')
    except ValueError:
        return False

def download_pdf(url):
    # No arbitrary remote fetches: cloud app only downloads official IGME PDFs.
    for _ in range(5):
        if not igme_pdf_allowed(url): raise ValueError('Solo descarga automática de PDF oficiales IGME. Otros PDF: descarga manual y carga local.')
        if url.startswith('http://'): url='https://'+url[7:]
        with requests.get(url,headers=HEADERS,timeout=(8,35),stream=True,allow_redirects=False) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location']); continue
            r.raise_for_status(); data=bytearray()
            if int(r.headers.get('Content-Length') or 0)>MAX_BYTES: raise ValueError('PDF supera 30 MB')
            for block in r.iter_content(65536):
                data.extend(block)
                if len(data)>MAX_BYTES: raise ValueError('PDF supera 30 MB')
            if not data.startswith(b'%PDF-'): raise ValueError('El servidor no ha devuelto un PDF válido')
            return bytes(data)
    raise ValueError('Demasiadas redirecciones')
