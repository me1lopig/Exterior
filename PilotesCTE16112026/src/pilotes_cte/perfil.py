"""Representación de resultados. La litología gráfica no interviene en el cálculo."""
from io import BytesIO
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle, Ellipse
from matplotlib.colors import to_rgba
import numpy as np
from .core import capas_con_cotas

TRAMAS = {"Automática": "", "Arcilla": "---", "Limo": "..-", "Arena": "...",
          "Grava": "Oo", "Relleno": "xx", "Roca": "//", "Sin trama": ""}
PALETA = {"Fino": ("#D7B5A3","#D99472","#B998AC","#DAB0AD"),
          "Granular": ("#F6E39A","#DCB567","#C8C98C","#E6C188")}


def automaticos(estratos):
    cuenta = dict.fromkeys(PALETA, 0)
    estilos = {}
    for e in estratos:
        paleta = PALETA[e.tipo]
        estilos[e.nombre] = (paleta[cuenta[e.tipo] % len(paleta)], "Automática")
        cuenta[e.tipo] += 1
    return estilos


def ventana(r):
    entorno = next(f["Entorno"] for f in r.detalles_punta if f.get("Estrato") == "Método B"
                   and f.get("Parámetro") == "qp medio antes de topes (kPa)")
    arriba, abajo = {"6D/3D": (6,3), "2D/2D": (2,2)}[entorno]
    return max(0,r.longitud-arriba*r.diametro), r.longitud+abajo*r.diametro, entorno


def imagen_perfil(estratos,cfg,r,estilos=None):
    estilos = estilos or automaticos(estratos)
    fondo = sum(e.espesor for e in estratos)
    inicio,fin,entorno = ventana(r)
    L = r.longitud
    tinta,verde,azul,naranja = "#18334A","#006A58","#1556A2","#B6480B"
    fig = Figure(figsize=(11,8.5),dpi=165,facecolor="white")
    ax = fig.add_axes([.075,.115,.61,.765])
    ax.set(xlim=(0,100),ylim=(fondo,0),ylabel="Profundidad (m)",xticks=[])
    ax.tick_params(colors=tinta)
    fig.text(.055,.949,f"Sección del pilote    ·    D eq = {r.diametro:.3f} m    ·    L = {L:g} m",
             fontsize=16,weight="bold",color=tinta)
    nf = cfg.nivel_freatico
    fig.text(.055,.91,("Sin nivel freático" if nf is None else f"Nivel freático a {nf:g} m")+
             f"     |     Fuste nulo: {min(cfg.fuste_nulo,L):g} m",color=azul)
    for a,b,e in capas_con_cotas(estratos):
        color,lit = estilos[e.nombre]
        trama = ("--" if e.tipo=="Fino" else "..") if lit=="Automática" else TRAMAS[lit]
        ax.axhspan(a,b,color=color,alpha=.72,lw=0)
        ax.add_patch(Rectangle((0,a),6,b-a,fc=color,ec="#485463",lw=.4,hatch=trama))
        ax.axhline(a,color=tinta,lw=.5,alpha=.6)
        fr = (b-a)/fondo
        if fr>.024:
            par = f"cu = {e.cu:g} kPa" if e.condicion=="Corto Plazo" else f"φ = {e.phi:g}°"
            nombre = e.nombre if len(e.nombre)<=19 else e.nombre[:17]+"…"
            etiqueta = e.tipo if lit=="Automática" or lit=="Sin trama" else lit
            ax.text(8,(a+b)/2,nombre+(f"  ·  {etiqueta}\n{par}" if fr>.065 else ""),
                    va="center",fontsize=9,color=tinta,parse_math=False,
                    bbox=dict(fc="white",alpha=.85,ec="none",pad=2))
    # Un contorno común, como en la figura 5.5. Compensar la escala gráfica
    # horizontal y limitar el ancho al espacio reservado para la sección.
    centro = (inicio+fin)/2
    radio = (fin-inicio)/2
    rx = min(21, 100*radio/fondo*ax.bbox.height/ax.bbox.width)
    eje = 67.5
    ancho = max(1.6,rx*r.diametro/radio)
    x,y = np.meshgrid(np.linspace(-1,1,320),np.linspace(inicio,fin,320))
    mascara = x*x+((y-centro)/radio)**2 <= 1
    rgba = np.where((y<L)[:,:,None],to_rgba(verde),to_rgba(azul))
    rgba[:,:,3] = mascara*np.where(y<L,.18,.27)
    ax.imshow(rgba,extent=(eje-rx,eje+rx,fin,inicio),origin="upper",aspect="auto",zorder=1.1)
    ax.add_patch(Ellipse((eje,centro),2*rx,2*radio,fc="none",ec=tinta,lw=1.15,zorder=1.3))
    for extremo,c in ((inicio,verde),(fin,azul)):
        alto = abs(extremo-L)
        if alto == 0:
            continue
        ax.plot([eje,91],[extremo]*2,ls=":",color=c,lw=.7)
        ax.plot([91,91],[L,extremo],color=c,lw=1.1)
        ax.plot([89.8,92.2],[extremo]*2,color=c,lw=1.1)

        if alto/fondo>.028:
            ax.text(93,(extremo+L)/2,f"{alto/r.diametro:g}D",va="center",
                    fontsize=8,color=c,weight="bold")
    ax.plot([eje-rx,92.2],[L,L],color=tinta,lw=.85,ls="--")
    if nf is not None:
        ax.axhline(nf,color="#0679BD",ls="--",lw=1.5)
        ax.plot(97,nf,"v",color="#0679BD",clip_on=False)
    ax.add_patch(Rectangle((eje-ancho,0),2*ancho,L,zorder=1.6,fc="#EEF2F5",ec=tinta,lw=1.7))
    ax.add_patch(Rectangle((eje-ancho,0),2*ancho,min(cfg.fuste_nulo,L),zorder=1.7,fc="#CBD4DC",ec="#657383",hatch="///"))
    ax.plot([67.5]*2,[0,L],ls="-.",lw=.75,color=tinta)
    def flecha(x,y,dy,c):
        ax.annotate("",(x,y+dy),(x,y),arrowprops=dict(arrowstyle="-|>",color=c,lw=1.7))
    for filas,signo,c in [(r.detalles_fuste,-1,verde),(r.detalles_rn,1,naranja)]:
        for fila in filas:
            a,b = fila["Desde (m)"],fila["Hasta (m)"]
            if signo==1:
                ax.add_patch(Rectangle((52,a),31,b-a,fc="#FF9D384D",ec=naranja))
            if (b-a)/fondo>.02:
                dy=signo*min(.05*fondo,(b-a)*.8)
                for x in [57,78]:
                    centro = (a+b)/2
                    if a < inicio < b and abs(centro-inicio)<abs(dy):
                        lo,hi = (a,inicio) if inicio-a >= b-inicio else (inicio,b)
                        centro = (lo+hi)/2
                        dy = signo*min(abs(dy),.75*(hi-lo))
                    flecha(x,centro-dy/2,dy,c)
    for x in ([eje] if ancho<2.5 else [eje-.75*ancho,eje,eje+.75*ancho]):
        h=min(.06*fondo,.85*(fin-L))
        flecha(x,L+h,-h,azul)
    def txt(y,s,c=tinta,size=10,bold=False):
        fig.text(.714,y,s,color=c,fontsize=size,weight="bold" if bold else "normal",parse_math=False)
    txt(.855,"INFLUENCIA DE PUNTA",tinta,11,True)
    txt(.81,f"Ventana {entorno}  ·  {fin-inicio:.2f} m")
    txt(.757,f"Pasiva superior   |   {inicio:.2f} m",verde,10,True)
    txt(.711,f"Punta     {L:.2f} m",tinta,12,True)
    txt(.665,f"Activa inferior     |   {fin:.2f} m",azul,10,True)
    txt(.595,"MÉTODO B   /   ESPESORES",tinta,10,True)
    for i,f in enumerate(r.aportes_punta[:6]):
        y=.55-i*.038
        txt(y,f["Estrato"][:11],size=9)
        fig.text(.97,y,f'{f["h (m)"]:.2f} m   ·   {f["Peso (%)"]:.1f} %',ha="right",fontsize=9,color=tinta)
    if len(r.aportes_punta)>6:
        txt(.316,f"+ {len(r.aportes_punta)-6} tramos en tabla",size=9)
    txt(.259,"↑  Fuste positivo",verde)
    txt(.217,"↑  Resistencia de punta",azul)
    if r.detalles_rn:
        txt(.175,"↓  Rozamiento negativo",naranja)
    txt(.125,f"qp adoptada   {r.q_p:.1f} kPa",tinta,11,True)
    fig.text(.055,.044,"Ancho esquemático. El contorno indica el intervalo de cálculo, no isobaras. Flechas sin escala de fuerzas.",fontsize=9,color=tinta)
    out=BytesIO()
    fig.savefig(out,format="png")
    return out.getvalue()
