import sqlite3, hashlib, re, io, zipfile, json
from datetime import datetime, timezone
import fitz
from .sources import Record, words, MAX_BYTES

MAX_PAGES=500
MAX_LIBRARY=150*1024*1024

def chunks(text,size=180,overlap=35):
    tokens=text.split()
    for i in range(0,len(tokens),size-overlap):
        yield ' '.join(tokens[i:i+size])
        if i+size>=len(tokens): break

class Library:
    def __init__(self):
        self.db=sqlite3.connect(':memory:',check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE docs(id TEXT PRIMARY KEY, title TEXT, source TEXT,url TEXT,pdf_url TEXT,authors TEXT,year TEXT,license TEXT,identifier TEXT,pages INTEGER,empty_pages TEXT,added TEXT,data BLOB);
        CREATE VIRTUAL TABLE fragments USING fts5(doc UNINDEXED,page UNINDEXED,body,tokenize='unicode61 remove_diacritics 2');''')
    def add(self,data,record):
        if len(data)>MAX_BYTES or not data.startswith(b'%PDF-'): raise ValueError('PDF inválido o superior a 30 MB')
        key=hashlib.sha256(data).hexdigest()
        if self.db.execute('SELECT 1 FROM docs WHERE id=?',(key,)).fetchone(): return key,False
        if self.db.execute('SELECT coalesce(sum(length(data)),0) FROM docs').fetchone()[0]+len(data)>MAX_LIBRARY: raise ValueError('Límite de biblioteca: 150 MB por sesión')
        rows=[]; empty=[]
        with fitz.open(stream=data,filetype='pdf') as pdf:
            if pdf.needs_pass: raise ValueError('PDF protegido por contraseña')
            count=len(pdf)
            if count>MAX_PAGES: raise ValueError('PDF supera 500 páginas')
            for i,page in enumerate(pdf,1):
                text=page.get_text(sort=True).replace('\u00ad','')
                text=re.sub(r'(?<=\w)-\s*\n\s*(?=\w)','',text)
                if len(re.findall(r'\w',text))<30: empty.append(i)
                for fragment in chunks(text): rows.append((key,i,fragment))
        with self.db:
            self.db.execute('INSERT INTO docs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(key,record.title,record.source,record.url,record.pdf,record.authors,record.year,record.license,record.identifier,count,json.dumps(empty),datetime.now(timezone.utc).isoformat(),data))
            self.db.executemany('INSERT INTO fragments(doc,page,body) VALUES(?,?,?)',rows)
        return key,True
    def list(self):
        return [dict(r) for r in self.db.execute('SELECT id,title,source,url,pdf_url,authors,year,license,identifier,pages,empty_pages,added,length(data) AS bytes FROM docs ORDER BY title')]
    def pdf(self,key):
        r=self.db.execute('SELECT data FROM docs WHERE id=?',(key,)).fetchone(); return bytes(r[0]) if r else None
    def delete(self,key):
        with self.db:
            self.db.execute('DELETE FROM fragments WHERE doc=?',(key,));self.db.execute('DELETE FROM docs WHERE id=?',(key,))
    def search(self,query,mode='all',limit=30,doc=None):
        ts=list(dict.fromkeys(words(query)))[:30]
        if not ts:return []
        if mode=='phrase': expression='"'+' '.join(words(query)[:30])+'"'
        else: expression=(' AND ' if mode=='all' else ' OR ').join('"'+t+'"' for t in ts)
        sql='''SELECT d.id,d.title,d.source,d.url,d.pdf_url,d.authors,d.year,f.page,f.body, bm25(fragments) AS score FROM fragments f JOIN docs d ON d.id=f.doc WHERE fragments MATCH ?'''
        params=[expression]
        if doc:sql+=' AND d.id=?';params.append(doc)
        sql+=' ORDER BY score LIMIT ?';params.append(min(int(limit),200))
        return [dict(r) for r in self.db.execute(sql,params)]
    def backup(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            records=self.list();z.writestr('manifest.json',json.dumps({'format':1,'documents':records},ensure_ascii=False,indent=2))
            for d in records:z.writestr('pdf/'+d['id']+'.pdf',self.pdf(d['id']))
        return b.getvalue()
    def restore(self,data):
        if len(data)>MAX_LIBRARY+2*1024*1024: raise ValueError('Copia demasiado grande')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos=z.infolist()
            if len(infos)>1001 or sum(i.file_size for i in infos)>MAX_LIBRARY+2*1024*1024: raise ValueError('Copia excede límites')
            if z.getinfo('manifest.json').file_size>2*1024*1024:raise ValueError('Manifiesto demasiado grande')
            manifest=json.loads(z.read('manifest.json'))
            if manifest.get('format')!=1: raise ValueError('Formato de copia no compatible')
            added=0
            for d in manifest['documents']:
                key=d['id']
                if not re.fullmatch('[a-f0-9]{64}',key): raise ValueError('Identificador inválido')
                path='pdf/'+key+'.pdf'
                if z.getinfo(path).file_size>MAX_BYTES:raise ValueError('PDF demasiado grande')
                pdf=z.read(path)
                if hashlib.sha256(pdf).hexdigest()!=key:raise ValueError('Huella de PDF no coincide')
                _,new=self.add(pdf,Record(str(d['source']),str(d['title']),str(d.get('url','')),str(d.get('pdf_url','')),str(d.get('authors','')),str(d.get('year','')),str(d.get('license','')),str(d.get('identifier',''))));added+=new
            return added
