from io import BytesIO
import json, csv, textwrap, zipfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, FuncFormatter, MaxNLocator
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image
from .gis import nice_step, symbol_bytes

WARNING='Cartografía regional: no sustituye el reconocimiento geotécnico. Ampliar no aumenta la precisión original.'

def map_figure(area,images,project,grid=0,grid_on=True,center=True,notes='',sources='IGME-CSIC / PNOA IGN-CNIG'):
    fig,ax=plt.subplots(figsize=(11.7,8.3),layout='constrained')
    x,y,X,Y=area.bbox
    for im,ext,alpha in images:
        a,b,A,B=ext
        ax.imshow(im,extent=(a,A,b,B),origin='upper',alpha=alpha,interpolation='nearest')
    ax.set(xlim=(x,X),ylim=(y,Y),aspect='equal',xlabel='UTM Este (m)',ylabel='UTM Norte (m)')
    for axis,span in ((ax.xaxis,area.width),(ax.yaxis,area.height)):
        axis.set_major_locator(MultipleLocator(grid or nice_step(span)))
        axis.set_major_formatter(FuncFormatter(lambda v,p:f'{v:,.0f}'.replace(',',' ')))
    ax.tick_params(top=True,right=True,labeltop=True,labelright=True,labelsize=8)
    if grid_on: ax.grid(True,linestyle=':',color='white',alpha=.8); ax.set_axisbelow(False)
    if center: ax.plot(area.x,area.y,marker='+',color='red',markersize=12,markeredgewidth=2)
    # North of UTM grid, not true north.
    ax.annotate('N UTM',xy=(.94,.96),xytext=(.94,.82),xycoords='axes fraction',ha='center',color='black',fontsize=8,bbox=dict(facecolor='white',alpha=.85,edgecolor='none'),arrowprops=dict(arrowstyle='-|>',color='black',lw=1.5))
    length=nice_step(area.width*.8); bx=x+area.width*.05; by=y+area.height*.06
    ax.plot([bx,bx+length],[by,by],color='white',lw=5,solid_capstyle='butt'); ax.plot([bx,bx+length],[by,by],color='black',lw=2,solid_capstyle='butt'); ax.text(bx+length/2,by+area.height*.012,f'{length:g} m',ha='center',va='bottom',fontsize=8,bbox=dict(facecolor='white',alpha=.8,edgecolor='none'))
    fig.suptitle(f'{project[:100] or "Consulta geológica"}\nEPSG:{area.epsg}  |  {area.width:g} × {area.height:g} m',fontsize=13)
    fig.supxlabel(f'{sources}\n{WARNING}\n{notes[:220]}',fontsize=8)
    return fig

def png(fig):
    b=BytesIO(); fig.savefig(b,format='png',dpi=180); return b.getvalue()

def legend_pages(legends):
    for group in legends:
        entries=group['entries']; lines=entries[:120] or [(dict(label='—'),group['status'])]
        for start in range(0,len(lines),12):
            fig=plt.figure(figsize=(8.27,11.69)); fig.text(.07,.96,'LEYENDA CARTOGRÁFICA',fontsize=17,weight='bold'); fig.text(.07,.925,group['title'][:110],fontsize=10,weight='bold'); fig.text(.07,.89,'\n'.join(textwrap.wrap(group['status'],95)),fontsize=8)
            for i,(entry,desc) in enumerate(lines[start:start+12]):
                y=.82-i*.061
                data=symbol_bytes(entry)
                if data:
                    ax=fig.add_axes([.07,y-.015,.07,.045]); ax.imshow(Image.open(BytesIO(data)).convert('RGBA')); ax.axis('off')
                fig.text(.17,y+.013,str(entry.get('label',''))[:100] or '(sin etiqueta)',fontsize=9,weight='bold')
                d=textwrap.wrap(desc,95); fig.text(.17,y-.005,'\n'.join(d[:3])+(' … (ver JSON)' if len(d)>3 else ''),fontsize=8,va='top')
            suffix='Ver catálogo completo en JSON' if len(entries)>120 else 'Símbolos sin transparencia aplicada'
            fig.text(.07,.045,f'{start+1}–{min(start+12,len(lines))} de {len(entries) or 1} | {suffix}',fontsize=8)
            yield fig

def pdf(fig,legends):
    b=BytesIO()
    with PdfPages(b) as p:
        p.savefig(fig)
        for page in legend_pages(legends): p.savefig(page); plt.close(page)
    return b.getvalue()

def bundle(fig,legends,metadata,area,attrs,raw_images):
    b=BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mapa.png',png(fig)); z.writestr('mapa_y_leyenda.pdf',pdf(fig,legends))
        z.writestr('metadatos.json',json.dumps(metadata,ensure_ascii=False,indent=2)); z.writestr('area.geojson',json.dumps(area.geojson(),ensure_ascii=False))
        z.writestr('leyendas.json',json.dumps(legends,ensure_ascii=False))
        for name,rows in attrs.items():
            if rows is None: continue
            z.writestr(f'atributos/{name}.json',json.dumps(rows,ensure_ascii=False))
        for name,im,extent in raw_images:
            img=BytesIO(); im.save(img,format='PNG'); z.writestr(f'capas/{name}.png',img.getvalue())
            x,y,X,Y=extent; dx=(X-x)/im.width; dy=(Y-y)/im.height
            z.writestr(f'capas/{name}.pgw',f'{dx}\n0\n0\n{-dy}\n{x+dx/2}\n{Y-dy/2}\n')
            from pyproj import CRS
            z.writestr(f'capas/{name}.prj',CRS.from_epsg(area.epsg).to_wkt())
    return b.getvalue()
