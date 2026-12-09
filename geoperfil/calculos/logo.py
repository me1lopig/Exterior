"""Anagrama vectorial aprobado: se lee un DXF aislado, nunca se inventa el logo.

Si no hay activo corporativo, el cajetin conserva el texto CEMOSA.
Solo se admiten entidades geometricas sencillas, sin referencias externas.
"""
from pathlib import Path
from functools import lru_cache
import math


@lru_cache(maxsize=4)
def cargar_logo(ruta):
    import ezdxf
    from ezdxf.path import make_path, from_hatch
    from ezdxf.colors import aci2rgb
    ruta=Path(ruta)
    if not ruta.is_file(): return None
    if ruta.stat().st_size>2*1024*1024:
        raise ValueError("Anagrama DXF demasiado grande: exporte solo el logo.")
    doc=ezdxf.readfile(ruta)
    modelo=doc.modelspace()
    if not len(modelo) or len(modelo)>5000: raise ValueError("Anagrama vacio o demasiado complejo.")
    figuras=[]
    for e in modelo:
        tipo=e.dxftype()
        if tipo not in ('LINE','LWPOLYLINE','POLYLINE','CIRCLE','ARC','ELLIPSE','SPLINE','HATCH'):
            raise ValueError(f"Entidad {tipo} no admitida en el anagrama; descomponga bloques y convierta textos en contornos.")
        rgb=e.rgb
        if rgb is None:
            aci=e.dxf.color
            if aci==256:
                capa=doc.layers.get(e.dxf.layer)
                rgb=capa.rgb
                aci=abs(capa.color)
            if rgb is None:
                rgb=aci2rgb(aci if 1<=aci<=255 else 7)
        color=tuple(rgb)
        if color==(255,255,255) and e.dxf.color in (7,256): color=(0,0,0)
        if tipo=='HATCH':
            if not e.dxf.solid_fill: raise ValueError("Anagrama: solo rellenos solidos.")
            paths=list(from_hatch(e))
        else:
            paths=[make_path(e)]
        rings=[]
        for path in paths:
            puntos=[(float(v.x),float(v.y)) for v in path.flattening(.02,segments=8)]
            if len(puntos)>=2: rings.append(puntos)
        if rings: figuras.append({'anillos':rings,'relleno':tipo=='HATCH','color':color})
    puntos=[p for f in figuras for a in f['anillos'] for p in a]
    if not puntos or len(puntos)>100000 or not all(math.isfinite(v) for p in puntos for v in p):
        raise ValueError("Anagrama sin geometria valida.")
    xmin=min(p[0] for p in puntos); xmax=max(p[0] for p in puntos)
    ymin=min(p[1] for p in puntos); ymax=max(p[1] for p in puntos)
    if xmax<=xmin or ymax<=ymin: raise ValueError("Anagrama de extension nula.")
    return {'figuras':figuras,'bounds':(xmin,ymin,xmax,ymax)}


def logo_oficial():
    return cargar_logo(str(Path(__file__).resolve().parents[1]/'assets'/'cemosa_logo.dxf'))


def ajustar_logo(logo,rect):
    x,y,w,h=rect
    a,b,c,d=logo['bounds']
    k=min(w/(c-a),h/(d-b))
    ox=x+(w-(c-a)*k)/2; oy=y+(h-(d-b)*k)/2
    for f in logo['figuras']:
        yield {**f,'anillos':[[(ox+(u-a)*k,oy+(v-b)*k) for u,v in ring] for ring in f['anillos']]}


def dibujar_logo_cad(layout,logo,rect,estilo):
    from ezdxf.colors import rgb2int
    for f in ajustar_logo(logo,rect):
        if f['relleno']:
            e=layout.add_hatch(dxfattribs=estilo)
            e.set_solid_fill(color=7)
            for i,ring in enumerate(f['anillos']):
                e.paths.add_polyline_path(ring,is_closed=True,flags=1 if i==0 else 0)
            e.dxf.true_color=rgb2int(f['color'])
        else:
            for ring in f['anillos']:
                e=layout.add_lwpolyline(ring,close=ring[0]==ring[-1],dxfattribs=estilo)
                e.dxf.true_color=rgb2int(f['color'])


def dibujar_logo_figura(fig,logo,rect,papel):
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    from matplotlib.lines import Line2D
    ancho,alto=papel
    for f in ajustar_logo(logo,rect):
        color=tuple(v/255 for v in f['color'])
        if f['relleno']:
            vertices=[];codigos=[]
            for ring in f['anillos']:
                pts=[(x/ancho,y/alto) for x,y in ring]
                if pts[-1]!=pts[0]: pts.append(pts[0])
                vertices.extend(pts);codigos.extend([Path.MOVETO]+[Path.LINETO]*(len(pts)-2)+[Path.CLOSEPOLY])
            fig.add_artist(PathPatch(Path(vertices,codigos),transform=fig.transFigure,facecolor=color,edgecolor='none'))
        else:
            for ring in f['anillos']:
                fig.add_artist(Line2D([x/ancho for x,y in ring],[y/alto for x,y in ring],
                    transform=fig.transFigure,color=color,linewidth=.4))
