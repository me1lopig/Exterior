#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Conversor de PDF vectoriales (registros de sondeos) a DXF.

Uso:
    pip install pymupdf ezdxf
    python pdf_sondeos_a_dxf.py sondeos.zip -o salida_dxf
    python pdf_sondeos_a_dxf.py /ruta/a/carpeta_con_pdfs -o salida_dxf

Genera un DXF por PDF con sus hojas alineadas de izquierda a derecha,
y otro DXF independiente por cada pagina. Unidades: milimetros.
Los logotipos raster se conservan como referencias externas PNG.

Limitaciones: no reconstruye tablas, textos multilinea ni entidades CAD
semanticas; representa geometricamente el contenido PDF.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import tempfile
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

import fitz  # pymupdf
import ezdxf
from ezdxf import bbox as dxf_bbox

MM_PER_PT = 25.4 / 72.0
PAGE_GAP_MM = 20.0


def safe_name(text: str) -> str:
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r'[^A-Za-z0-9._-]+', '_', text)
    return text.strip('._-')[:80]


def coord(point, page_height: float, xoffset: float = 0.0):
    return (xoffset + point[0] * MM_PER_PT, (page_height - point[1]) * MM_PER_PT)


def color_attribs(rgb, *, default_aci=7):
    if rgb is None:
        return {'color': default_aci}
    r, g, b = [max(0, min(255, round(c * 255))) for c in rgb]
    # El negro se traza con ACI 7 para que tambien se vea en el fondo
    # negro habitual de AutoCAD/BricsCAD.
    if r == 0 and g == 0 and b == 0:
        return {'color': 7}
    return {'color': 7, 'true_color': (r << 16) | (g << 8) | b}


def argb_color(color: int):
    if color == 0:  # el negro del PDF puede representarse con ACI 7
        return {'color': 7}
    return {'color': 7, 'true_color': color & 0xFFFFFF}


def line_attrs(path, layer):
    d = {'layer': layer, **color_attribs(path.get('color'))}
    lw = float(path.get('width') or 0) * MM_PER_PT * 100
    # Autocad admite espesores discretos (en centesimas de mm).
    allowed = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100, 106, 120, 140, 158, 200, 211]
    d['lineweight'] = min(allowed, key=lambda w: abs(w - lw))
    return d


def solid_rectangle(msp, rect, page_height, xoffset, layer, fill):
    x0 = xoffset + rect.x0 * MM_PER_PT
    x1 = xoffset + rect.x1 * MM_PER_PT
    y0 = (page_height - rect.y1) * MM_PER_PT
    y1 = (page_height - rect.y0) * MM_PER_PT
    # SOLID DXF ordena sus vertices 0-1-3-2, no 0-1-2-3.
    msp.add_solid([(x0,y0), (x1,y0), (x0,y1), (x1,y1)],
                  dxfattribs={'layer': layer, **color_attribs(fill)})


def polygon_fill(msp, pts, layer, fill):
    if len(pts) < 3:
        return False
    if math.dist(pts[0], pts[-1]) < 0.0001:
        pts = pts[:-1]
    if len(pts) < 3:
        return False
    if len(pts) in (3, 4):
        # El orden de vertices que consume SOLID es 0,1,3,2.
        points = [pts[0], pts[1], pts[2]] if len(pts)==3 else [pts[0], pts[1], pts[3], pts[2]]
        msp.add_solid(points, dxfattribs={'layer': layer, **color_attribs(fill)})
    else:
        h = msp.add_hatch(dxfattribs={'layer': layer})
        rgb = tuple(max(0, min(255,round(v*255))) for v in fill)
        h.set_solid_fill(rgb=rgb)
        h.paths.add_polyline_path(pts, is_closed=True)
    return True


def clip_segment(a, b, rect):
    """Algoritmo Liang-Barsky: devuelve segmento recortado a un Rect PDF."""
    x0,y0 = a.x,a.y
    dx,dy = b.x-x0,b.y-y0
    u0,u1=0.0,1.0
    for pd,qd in ((-dx,x0-rect.x0),(dx,rect.x1-x0),(-dy,y0-rect.y0),(dy,rect.y1-y0)):
        if abs(pd)<1e-10:
            if qd<-1e-7:return None
        else:
            v=qd/pd
            if pd<0:u0=max(u0,v)
            else:u1=min(u1,v)
            if u0>u1:return None
    return fitz.Point(x0+dx*u0,y0+dy*u0),fitz.Point(x0+dx*u1,y0+dy*u1)


def add_drawings(msp, page, page_idx: int, xoffset: float):
    page_height = page.rect.height
    layers = {'lineas': f'H{page_idx:02d}_LINEAS', 'rellenos': f'H{page_idx:02d}_RELLENOS'}
    count = Counter()
    active_clips = {}
    for path in page.get_drawings(extended=True):
        level = path.get('level',0)
        active_clips = {n: r for n,r in active_clips.items() if n < level}
        if path['type'] == 'clip':
            active_clips[level] = path['scissor']
            continue
        if path['type'] == 'group':
            continue
        clip = None
        for r in active_clips.values():
            clip = fitz.Rect(r) if clip is None else (clip & r)
        if clip is not None and clip.is_empty:
            continue
        fill = path.get('fill')
        if fill is not None:
            # PDF admite alfa en trazados: para preservar su aspecto al
            # exportar a CAD, se precompone con el fondo blanco del A3.
            opacity = max(0.0, min(1.0, float(path.get('fill_opacity') or 1.0)))
            fill = tuple(opacity * c + (1-opacity) for c in fill)
        stroke = path.get('type') in ('s','fs') and path.get('color') is not None
        for item in path['items']:
            typ = item[0]
            if typ == 're':
                rect = fitz.Rect(item[1])
                if clip is not None:
                    rect = rect & clip
                if rect.is_empty:
                    continue
                if fill is not None:
                    solid_rectangle(msp, rect, page_height, xoffset, layers['rellenos'], fill)
                    count['rellenos'] += 1
                if stroke:
                    verts = [coord((rect.x0,rect.y0),page_height,xoffset),
                             coord((rect.x1,rect.y0),page_height,xoffset),
                             coord((rect.x1,rect.y1),page_height,xoffset),
                             coord((rect.x0,rect.y1),page_height,xoffset)]
                    msp.add_lwpolyline(verts,close=True,dxfattribs=line_attrs(path,layers['lineas']))
                    count['polilineas'] += 1
            elif typ == 'l':
                # Rutas de 'l' tambien pueden representar poligonos rellenos.
                pass
            elif typ in ('c','qu'):
                count['no_soportado'] += 1
        line_items = []
        for it in path['items']:
            if it[0]!='l':
                continue
            ab = (it[1],it[2]) if clip is None else clip_segment(it[1],it[2],clip)
            if ab is not None and math.dist(ab[0],ab[1]) > 0.0001:
                line_items.append(('l', ab[0], ab[1]))
        if line_items and fill is not None:
            # La mayoria de los rellenos de esta familia son contornos rectangulares.
            groups=[]; cur=[]
            for it in line_items:
                a,b=coord(it[1],page_height,xoffset),coord(it[2],page_height,xoffset)
                if cur and math.dist(cur[-1],a)>0.02:
                    groups.append(cur);cur=[]
                if not cur:cur=[a]
                cur.append(b)
            if cur:groups.append(cur)
            for vertices in groups:
                if polygon_fill(msp, vertices, layers['rellenos'], fill):
                    count['rellenos']+=1
        if stroke:
            for it in line_items:
                msp.add_line(coord(it[1], page_height, xoffset),coord(it[2],page_height,xoffset),
                             dxfattribs=line_attrs(path,layers['lineas']))
                count['lineas']+=1
    return count


def add_text(msp, page, page_idx, xoffset):
    count = 0
    height = page.rect.height
    for block in page.get_text('dict')['blocks']:
        if block['type'] != 0:
            continue
        for line in block.get('lines',[]):
            dirx,diry = line.get('dir',(1,0))
            rotation = (math.degrees(math.atan2(-diry,dirx))) % 360
            for span in line['spans']:
                text = unicodedata.normalize('NFKC',span['text'])
                if not text.strip():
                    continue
                text = text.replace('\n',' ').replace('\r',' ').replace('\x00','')
                text = text.replace('\\','\\\\') if False else text
                orig = span['origin']
                # PDF se mide desde la parte superior, DXF desde la inferior;
                # el origen de span es la linea base, no la esquina del recuadro.
                pos = coord(orig,height,xoffset)
                font = span.get('font','').lower()
                bold = ('bold' in font or 'black' in font)
                style = 'CALIBRI_B' if bold else 'CALIBRI'
                attr = {'layer':f'H{page_idx:02d}_TEXTO',
                        'style':style, 'height':max(.1,span['size']*MM_PER_PT*0.78),
                        'rotation':rotation, 'insert':pos, **argb_color(span.get('color',0))}
                try:
                    entity = msp.add_text(text, dxfattribs=attr)
                    # La altura de PDF mide el cuerpo tipografico, mientras que
                    # DXF TEXT dimensiona la altura de las mayusculas. Se
                    # corrige el ancho de cada span frente a su caja original.
                    pdf_bbox = span['bbox']
                    intended_length = ((pdf_bbox[2]-pdf_bbox[0]) if abs(dirx)>=abs(diry)
                                       else (pdf_bbox[3]-pdf_bbox[1])) * MM_PER_PT
                    box = dxf_bbox.extents([entity])
                    calculated_length = box.size.x if abs(dirx)>=abs(diry) else box.size.y
                    if calculated_length > .01 and intended_length > .01:
                        entity.dxf.width = max(0.25, min(2.0, intended_length / calculated_length))
                    count += 1
                except Exception as e:
                    print(f'Aviso: texto omitido {text!r}: {e}')
    return count


def prepare_assets(source: fitz.Document, folder: Path, global_assets: dict, *, short_names=False):
    out = {}
    for i in range(len(source)):
        for row in source[i].get_images(full=True):
            xref = row[0]
            if xref in out:
                continue
            try:
                pm = fitz.Pixmap(source, xref)
                if pm.n - pm.alpha > 3:
                    pm = fitz.Pixmap(fitz.csRGB,pm)
                raw = pm.tobytes('png')
            except Exception as e:
                print(f'Aviso: no se puede extraer imagen {xref}: {e}')
                continue
            key=hashlib.sha1(raw).hexdigest()[:14]
            if key not in global_assets:
                asset = folder / (f'i{len(global_assets) + 1}.png' if short_names else f'logo_{key}.png')
                asset.write_bytes(raw)
                global_assets[key] = asset
            out[xref] = (global_assets[key],pm.width,pm.height)
    return out


def add_images(dxf_doc, msp, page, page_idx, xoffset, assets, dst_folder):
    count = 0
    imgdefs={}
    for image_row in page.get_images(full=True):
        xref = image_row[0]
        if xref not in assets:
            continue
        asset,pxw,pxh = assets[xref]
        for rect,_transform in page.get_image_rects(xref,transform=True):
            if rect.is_empty:
                continue
            if xref not in imgdefs:
                ref = os.path.relpath(asset, dst_folder).replace('\\','/')
                imgdefs[xref] = dxf_doc.add_image_def(filename=ref,size_in_pixel=(pxw,pxh))
            x0,y0=coord((rect.x0,rect.y1),page.rect.height,xoffset)
            w,h=rect.width*MM_PER_PT,rect.height*MM_PER_PT
            msp.add_image(imgdefs[xref],insert=(x0,y0),size_in_units=(w,h),
                         dxfattribs={'layer':f'H{page_idx:02d}_IMAGENES'})
            count+=1
    return count


def new_doc(num_pages):
    d = ezdxf.new('R2013',setup=True)
    d.header['$INSUNITS']=4
    d.header['$MEASUREMENT']=1
    d.header['$LUNITS']=2
    # Calibri es TrueType. Si falta en el equipo CAD, este lo sustituira.
    d.styles.new('CALIBRI',dxfattribs={'font':'calibri.ttf'})
    d.styles.new('CALIBRI_B',dxfattribs={'font':'calibrib.ttf'})
    for page_num in range(1,num_pages+1):
        for k,col in [('LINEAS',7),('RELLENOS',7),('TEXTO',7),('IMAGENES',7)]:
            d.layers.new(f'H{page_num:02d}_{k}',dxfattribs={'color':col})
    return d


def convert_pdf(filename: Path, output: Path, global_assets, *, short_prefix=None):
    src=fitz.open(filename)
    label=safe_name(filename.stem)
    image_folder=output if short_prefix is not None else output/'imagenes'
    sheet_folder=output if short_prefix is not None else output/'hojas'
    assets=prepare_assets(src,image_folder,global_assets,short_names=short_prefix is not None)
    combined=new_doc(len(src))
    counts=Counter()
    for j,p in enumerate(src,1):
        offset=(j-1)*(p.rect.width*MM_PER_PT+PAGE_GAP_MM)
        # Un DXF completo, con las cinco hojas colocadas horizontalmente.
        counts.update(add_drawings(combined.modelspace(),p,j,offset))
        counts['textos'] += add_text(combined.modelspace(),p,j,offset)
        counts['imagenes'] += add_images(combined,combined.modelspace(),p,j,offset,assets,output)
        # Un DXF por hoja, a escala A3 real y en coordenadas locales.
        one=new_doc(1)
        add_drawings(one.modelspace(),p,1,0)
        add_text(one.modelspace(),p,1,0)
        add_images(one,one.modelspace(),p,1,0,assets,sheet_folder)
        single=(output/f'{short_prefix}-{j}.dxf' if short_prefix is not None
                else output/'hojas'/f'{label}_hoja_{j:02d}.dxf')
        one.saveas(single)
        errors=one.audit().errors
        if errors:print(f'Aviso: {single.name}: {len(errors)} errores de auditoria')
    filepath=(output/f'{short_prefix}.dxf' if short_prefix is not None
              else output/f'{label}_todas_las_hojas.dxf')
    combined.saveas(filepath)
    errors=combined.audit().errors
    if errors:print(f'Aviso: {filepath.name}: {len(errors)} errores de auditoria')
    print(f'{filename.name} -> {filepath.name}: {len(src)} paginas, {dict(counts)}')
    src.close()
    return filepath


def main():
    cli=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawTextHelpFormatter)
    cli.add_argument('origen',type=Path,help='Archivo PDF, directorio de PDF o ZIP que contenga PDF')
    cli.add_argument('-o','--salida',type=Path,default=Path('salida_dxf'))
    opts=cli.parse_args()
    origin=opts.origen
    output=opts.salida
    output.mkdir(parents=True,exist_ok=True)
    (output/'hojas').mkdir(exist_ok=True)
    (output/'imagenes').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pdf_sondeos_') as tmp:
        if origin.is_dir():
            pdfs=sorted(origin.glob('*.pdf'))
        elif origin.suffix.lower()=='.pdf':
            pdfs=[origin]
        elif origin.suffix.lower()=='.zip':
            pdfs=[]
            with zipfile.ZipFile(origin) as z:
                for member in z.infolist():
                    if not member.filename.lower().endswith('.pdf') or member.is_dir():continue
                    target=Path(tmp)/Path(member.filename).name
                    # No se extrae ninguna ruta del ZIP: evita path traversal.
                    with z.open(member) as source, target.open('wb') as dest:
                        import shutil
                        shutil.copyfileobj(source,dest)
                    pdfs.append(target)
        else:
            cli.error('El origen debe ser .pdf, .zip o un directorio.')
        if not pdfs: cli.error('No se encontraron archivos PDF.')
        asset_cache={}
        for filename in pdfs:
            convert_pdf(filename,output,asset_cache)
    print(f'DXF guardados en: {output.resolve()}')

if __name__=='__main__':
    main()
