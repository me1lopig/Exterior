"""Presentacion CAD derivada del mismo dibujo Matplotlib que PNG/PDF/SVG.

El modelo geologico original no se modifica. Los trazos y rellenos son
entidades vectoriales de papel; los rotulos son TEXT editables. Las curvas
Bezier se discretizan y las tramas CAD aproximan el patron Matplotlib.
"""
from __future__ import annotations

import math
from io import StringIO
import numpy as np
from matplotlib.backend_bases import RendererBase
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.textpath import TextPath
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from shapely.validation import make_valid
from ezdxf.colors import rgb2int


def _partes(g,tipo):
    if g.is_empty: return []
    if g.geom_type==tipo: return [g]
    return [p for h in getattr(g,'geoms',[]) for p in _partes(h,tipo)]


def _color(rgba):
    return rgb2int(tuple(max(0,min(255,round(float(x)*255))) for x in rgba[:3]))


class RenderPapelCAD(RendererBase):
    def __init__(self,layout,fig):
        super().__init__()
        self.layout=layout
        self.dpi=float(fig.dpi)
        self.width,self.height=map(float,fig.bbox.size)
        self.mm=25.4/self.dpi
        self.metricas=RendererAgg(self.width,self.height,self.dpi)
        self.avisos=set()
        self.n=0
        self.limite=100000
        self.marco=box(0,0,self.width*self.mm,self.height*self.mm)

    def flipy(self): return False
    def get_canvas_width_height(self): return self.width,self.height
    def points_to_pixels(self,p): return p*self.dpi/72
    def get_text_width_height_descent(self,s,prop,ismath):
        return self.metricas.get_text_width_height_descent(s,prop,ismath)
    def option_scale_image(self): return False
    def option_image_nocomposite(self): return True

    def _emitir(self,e,rgba):
        self.n+=1
        if self.n>self.limite:
            raise ValueError("La composicion CAD supera 100000 entidades.")
        e.dxf.true_color=_color(rgba)
        if len(rgba)>3 and rgba[3]<1:
            e.transparency=max(0.,min(1.,1.-rgba[3]))
        return e

    def _clip(self,gc):
        c=self.marco
        rect=gc.get_clip_rectangle()
        if rect is not None:
            c=c.intersection(box(*(float(x)*self.mm for x in rect.extents)))
        p,t=gc.get_clip_path()
        if p is not None:
            polys=[]
            for ring in p.to_polygons(t):
                if len(ring)>=4:
                    polys.extend(_partes(make_valid(Polygon(np.asarray(ring)*self.mm)),'Polygon'))
            if polys: c=c.intersection(unary_union(polys))
        return c

    def draw_path(self,gc,path,transform,rgbFace=None):
        polilineas=[]
        for p in path.to_polygons(transform,closed_only=False):
            q=np.asarray(p,dtype=float)*self.mm
            if len(q)>=2 and np.isfinite(q).all(): polilineas.append(q)
        if not polilineas: return
        c=self._clip(gc)
        if c.is_empty: return
        alpha=gc.get_alpha()
        if rgbFace is not None:
            rgba=tuple(rgbFace) if len(rgbFace)==4 else (*rgbFace,1.)
            if gc.get_forced_alpha(): rgba=(*rgba[:3],alpha)
            if rgba[3]>0:
                forma=None
                for q in polilineas:
                    if len(q)>=3:
                        p=make_valid(Polygon(q))
                        if not p.is_empty:
                            forma=p if forma is None else forma.symmetric_difference(p)
                if forma is not None:
                    for p in _partes(forma.intersection(c),'Polygon'):
                        if p.area<=1e-10: continue
                        h=self.layout.add_hatch(dxfattribs={'layer':'GP_PAPEL_RELLENOS'})
                        h.set_solid_fill(color=7)
                        h.paths.add_polyline_path(list(p.exterior.coords)[:-1],is_closed=True,flags=1)
                        for hueco in p.interiors:
                            h.paths.add_polyline_path(list(hueco.coords)[:-1],is_closed=True,flags=0)
                        self._emitir(h,rgba)
                        patron=gc.get_hatch()
                        if patron:
                            patrones={'/':('ANSI31',0),'\\':('ANSI31',90),'-':('ANSI31',-45),'|':('ANSI31',45),'x':('ANSI32',0),'+':('ANSI37',0),'.':('DOTS',0),'o':('AR-SAND',0),'O':('AR-SAND',0)}
                            nombre,angulo=patrones.get(patron[0],('ANSI31',0))
                            h=self.layout.add_hatch(dxfattribs={'layer':'GP_PAPEL_TRAMAS'})
                            try: h.set_pattern_fill(nombre,scale=.65,angle=angulo)
                            except ValueError: h.set_pattern_fill('ANSI31',scale=.65)
                            h.paths.add_polyline_path(list(p.exterior.coords)[:-1],is_closed=True,flags=1)
                            for hueco in p.interiors:
                                h.paths.add_polyline_path(list(hueco.coords)[:-1],is_closed=True,flags=0)
                            self._emitir(h,(.35,.39,.43,.65))
        rgba=tuple(gc.get_rgb())
        if len(rgba)==3: rgba=(*rgba,alpha)
        if gc.get_forced_alpha(): rgba=(*rgba[:3],alpha)
        peso=float(gc.get_linewidth())*25.4/72*100
        if peso<=0 or rgba[3]<=0: return
        pesos=(0,5,9,13,15,18,20,25,30,35,40,50,53,60,70,80,90,100,106,120,140,158,200,211)
        attrs={'layer':'GP_PAPEL_LINEAS','lineweight':min(pesos,key=lambda x:abs(x-peso))}
        offset,dashes=gc.get_dashes()
        if dashes:
            attrs['linetype']='DOT' if max(dashes)<3 else 'DASHED'
            attrs['ltscale']=max(.1,float(np.mean(dashes))*25.4/72)
        for q in polilineas:
            for l in _partes(LineString(q).intersection(c),'LineString'):
                if l.length>1e-8:
                    pts=list(l.coords)
                    self._emitir(self.layout.add_lwpolyline(pts,close=pts[0]==pts[-1],dxfattribs=attrs),rgba)

    def draw_text(self,gc,x,y,s,prop,angle,ismath=False,mtext=None):
        if not s: return
        if ismath:
            self.avisos.add("Texto matematico convertido a contorno.")
            return super().draw_text(gc,x,y,s,prop,angle,ismath,mtext)
        if not all(math.isfinite(v) for v in (x,y,angle)): return
        rgba=tuple(gc.get_rgb())
        if len(rgba)==3: rgba=(*rgba,gc.get_alpha())
        if rgba[3]<=0: return
        altura=TextPath((0,0),'H',prop=prop).get_extents().height*25.4/72
        e=self.layout.add_text(str(s),dxfattribs={'layer':'GP_PAPEL_TEXTOS','style':'GP_SANS',
            'insert':(x*self.mm,y*self.mm),'height':max(.1,altura),'rotation':angle})
        self._emitir(e,rgba)

    def draw_image(self,gc,x,y,im,transform=None):
        raise ValueError("El plano comun contiene una imagen raster no soportada por el motor CAD vectorial.")


def anexar_plano(doc,fig,escala_h,escala_v):
    """Genera una segunda presentacion CAD de papel, sin tocar modelspace."""
    nombre='GeoPerfil_Comun'
    if nombre in doc.layout_names(): doc.layouts.delete(nombre)
    layout=doc.layouts.new(nombre)
    ancho,alto=(float(v)*25.4 for v in fig.get_size_inches())
    layout.page_setup(size=(ancho,alto),margins=(0,0,0,0),units='mm',scale=(1,1))
    for capa in ('GP_PAPEL_LINEAS','GP_PAPEL_TEXTOS','GP_PAPEL_RELLENOS','GP_PAPEL_TRAMAS','GP_PAPEL_QC'):
        if not doc.layers.has_entry(capa): doc.layers.new(capa)
    doc.layers.get('GP_PAPEL_QC').dxf.plot=0
    if not doc.styles.has_entry('GP_SANS'): doc.styles.new('GP_SANS',dxfattribs={'font':'DejaVuSans.ttf'})
    r=RenderPapelCAD(layout,fig)
    fig.draw(r)
    if not doc.appids.has_entry('GEOPERFIL'): doc.appids.new('GEOPERFIL')
    # Dos lineas de control no imprimibles, en mm de papel. Las magnitudes
    # de modelo se calculan de la transformacion efectiva de la figura.
    ax=fig.axes[0]
    x,y=ax.get_xlim()[0],ax.get_ylim()[0]
    origen=np.asarray(ax.transData.transform((x,y)))*r.mm
    for eje,denom,delta in (('H',escala_h,(20*escala_h/1000,0.)),('V',escala_v,(0.,20*escala_v/1000))):
        extremo=np.asarray(ax.transData.transform((x+delta[0],y+delta[1])))*r.mm
        e=layout.add_line(tuple(origen),tuple(extremo),dxfattribs={'layer':'GP_PAPEL_QC'})
        e.set_xdata('GEOPERFIL',[(1000,'tipo=calibracion_comun'),(1000,f'eje={eje}'),
            (1000,f'denominador={denom:.12g}'),(1000,f'equivalente_m={20*denom/1000:.12g}')])
    return {'layout':nombre,'entidades':r.n,'escalas_efectivas':{'horizontal':escala_h,'vertical':escala_v},
            'avisos':sorted(r.avisos),'nota':'Geometria vectorial compartida; fuentes, tramas y trazos CAD pueden variar.'}


def dxf_con_plano_comun(raw,*args,control=None,**kwargs):
    import ezdxf
    from perfil_geologico.servicios.exportacion import _figura_perfil_documento
    doc=ezdxf.read(StringIO(raw.decode('utf-8')))
    qc={}
    _figura_perfil_documento(*args,formato='svg',destino_cad=doc,control_grafico=qc,**kwargs)
    if control is not None: control.update(qc.get('plano_cad_comun',{}))
    salida=StringIO(); doc.write(salida)
    return salida.getvalue().encode('utf-8')
