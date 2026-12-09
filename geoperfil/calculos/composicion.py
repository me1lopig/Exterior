"""Composicion de papel y guitarra, sin modificar coordenadas geologicas."""
from __future__ import annotations

from functools import lru_cache
import math
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextToPath

PT_MM = 25.4 / 72
MARGEN = 10.0
SEPARACION = 4.0
FONT = "DejaVu Sans"


@lru_cache(maxsize=8192)
def medir_texto(texto, fuente_pt):
    """Ancho y alto de texto en mm, incluyendo margen tipografico."""
    prop = FontProperties(family=FONT, size=float(fuente_pt))
    ancho, alto, descenso = TextToPath().get_text_width_height_descent(str(texto), prop, False)
    return (max(ancho, 0.)*PT_MM, max(alto+descenso, float(fuente_pt))*PT_MM)


def paso_impreso(limites, paso, ancho_mm, fuente_pt):
    """Paso de guitarra comun: no fuerza marcas que no caben."""
    inicio, fin = limites
    largo=fin-inicio
    ancho_texto=max(medir_texto(f"{inicio:g}",fuente_pt)[0],
                    medir_texto(f"{fin:g}",fuente_pt)[0],
                    medir_texto("-1234.56",fuente_pt)[0])+2
    capacidad=max(1,int(ancho_mm/max(ancho_texto,1)))
    minimo=largo/capacidad
    objetivo=max(float(paso),minimo)
    potencia=10**math.floor(math.log10(objetivo))
    return next((n*potencia for n in (1,2,5,10) if n*potencia>=objetivo-1e-10),objetivo)


def guitarra_compuesta(guitarra, ancho_mm, fuente_pt):
    """Carriles sin limite fijo. PK anclado, texto de extremo desplazado solo si necesario.

    Coordenadas en mm de papel, origen arriba izquierda del area de datos.
    Cada fila crece segun el numero de carriles ocupados.
    """
    inicio,fin=map(float,guitarra["limites"])
    if not fin>inicio or ancho_mm<=0: raise ValueError("Guitarra sin extension util.")
    grupos=[("PK (m)",[(m["pk_m"],f'{m["pk_m"]:g}') for m in guitarra["marcas"]]),
            ("Cota (m)",[(m["pk_m"],f'{m["terreno_m"]:.2f}' if m["terreno_m"] is not None else "—") for m in guitarra["marcas"]]),
            ("Sondeos / calicatas",[(r["pk_m"],r["nombre"]) for r in guitarra["reconocimientos"] if r["tipo"]!="DPSH"]),
            ("Penetrómetros",[(r["pk_m"],r["nombre"]) for r in guitarra["reconocimientos"] if r["tipo"]=="DPSH"])]
    alto_carril=max(3.2,float(fuente_pt)*PT_MM*1.35)
    filas=[]; y=0.
    for nombre, datos in grupos:
        ocupados=[]; rotulos=[]
        for pk, texto in sorted(datos,key=lambda r:(r[0],str(r[1]))):
            ancho,_=medir_texto(str(texto),fuente_pt)
            ancho+=.9
            x_real=(pk-inicio)/(fin-inicio)*ancho_mm
            if ancho>ancho_mm:
                raise ValueError(f"El rotulo {texto} no cabe en la guitarra; amplie papel o reduzca letra.")
            x=max(ancho/2,min(ancho_mm-ancho/2,x_real))
            a,b=x-ancho/2,x+ancho/2
            carril=next((i for i,intervalos in enumerate(ocupados)
                         if all(b<=l or a>=r for l,r in intervalos)),len(ocupados))
            if carril==len(ocupados): ocupados.append([])
            ocupados[carril].append((a,b))
            rotulos.append(dict(pk=float(pk),texto=str(texto),x=x,x_real=x_real,
                                y=y+(carril+.5)*alto_carril,carril=carril,ancho=ancho))
        alto=max(1,len(ocupados))*alto_carril
        filas.append(dict(nombre=nombre,y=y,alto=alto,rotulos=rotulos))
        y+=alto
    return dict(filas=filas,alto=y,ancho=ancho_mm,
                encabezado=max(medir_texto(n,fuente_pt)[0] for n,_ in grupos)+5)


def espacios_papel(ancho,alto,alto_cajetin,alto_guitarra,encabezado,leyenda):
    """Reservas fisicas en mm: perfil, guitarra, leyenda, titulo y cajetin."""
    izquierda=max(MARGEN+encabezado,28.)
    derecha=ancho-MARGEN
    ancho_leyenda=min(82.,max(44.,(ancho-2*MARGEN)*.23)) if leyenda else 0.
    if leyenda: derecha-=ancho_leyenda+SEPARACION
    base=MARGEN+alto_cajetin+(9 if alto_cajetin else 5)
    ancho_perfil=derecha-izquierda
    fondo=base+alto_guitarra+(SEPARACION if alto_guitarra else 0.)
    techo=alto-MARGEN-18.
    if ancho_perfil<30 or techo-fondo<25:
        raise ValueError("La composicion no cabe con los textos actuales. Amplie papel o reduzca letra.")
    return dict(perfil=(izquierda,fondo,ancho_perfil,techo-fondo),
                guitarra=(izquierda,base,ancho_perfil,alto_guitarra),
                leyenda=(derecha+SEPARACION,base,ancho_leyenda,techo-base),
                titulo=(MARGEN,techo+3,ancho-2*MARGEN,15.))


def detectar_colisiones(cajas, tolerancia=.15):
    """Cajas (identificador,x0,y0,x1,y1) en mm o unidades homogeneas."""
    hallazgos=[]
    for i,(n,x0,y0,x1,y1) in enumerate(cajas):
        for m,a,b,c,d in cajas[:i]:
            if min(x1,c)-max(x0,a)>tolerancia and min(y1,d)-max(y0,b)>tolerancia:
                hallazgos.append((m,n))
    return hallazgos


def colocar_rotulo_papel(cajas, x, y, ancho, alto, separacion, limites, lado=1, llamadas=()):
    """Busqueda determinista de posiciones libres en mm de papel.

    Las cajas de obstaculos y etiquetas tienen formato (id,x0,y0,x1,y1).
    Devuelve posicion de texto y lado, o None cuando no hay encaje.
    Nunca modifica el punto observado (x,y).
    """
    izq, abajo, der, arriba = limites
    if ancho<=0 or alto<=0 or der<=izq or arriba<=abajo:
        raise ValueError("Dimensiones de rotulo o reserva no validas.")
    lado=1 if lado>=0 else -1
    paso=alto+1.
    n=int((arriba-abajo)/paso)+1
    for i in range(n+1):
        for dy in (0.,) if i==0 else (-i*paso,i*paso):
            yy=y+dy
            for sentido in (lado,-lado):
                xx=x+sentido*separacion
                a,b=(xx,xx+ancho) if sentido>0 else (xx-ancho,xx)
                c,d=yy-alto/2,yy+alto/2
                if a<izq or b>der or c<abajo or d>arriba:
                    continue
                if any(min(b,r)-max(a,l)>0 and min(d,t)-max(c,q)>0 for _,l,q,r,t in cajas):
                    continue
                enlace=((x,y),(xx,yy))
                if any(cruce_llamadas(enlace,l) for l in llamadas):
                    continue
                if any(cruce_caja(enlace,bb[1:]) for bb in cajas if not (bb[1]<=x<=bb[3] and bb[2]<=y<=bb[4])):
                    continue
                if any(cruce_caja(l,(a,c,b,d)) for l in llamadas):
                    continue
                return xx,yy,sentido,(a,c,b,d)
    return None


def intervalos_hojas(limites, longitud_maxima, max_hojas=100):
    """Intervalos consecutivos, sin renumerar el PK ni perder el extremo final."""
    a,b=map(float,limites)
    longitud_maxima=float(longitud_maxima)
    if not all(map(math.isfinite,(a,b,longitud_maxima))) or b<=a or longitud_maxima<=0:
        raise ValueError("Intervalo o longitud de hoja no validos.")
    n=max(1,math.ceil((b-a)/longitud_maxima-1e-12))
    if n>max_hojas:
        raise ValueError(f"Se requieren {n} hojas; limite {max_hojas}.")
    puntos=[a+i*(b-a)/n for i in range(n)]+[b]
    return list(zip(puntos,puntos[1:]))


def envolver_texto(texto, ancho_mm, fuente_pt):
    """Envuelve por ancho tipografico, sin descartar palabras ni caracteres."""
    if ancho_mm<=0: raise ValueError("Ancho de texto no valido.")
    filas=[]; actual=""
    for palabra in str(texto).split():
        propuesta=(actual+" "+palabra).strip()
        if medir_texto(propuesta,fuente_pt)[0]<=ancho_mm:
            actual=propuesta
            continue
        if actual: filas.append(actual); actual=""
        for letra in palabra:
            if actual and medir_texto(actual+letra,fuente_pt)[0]>ancho_mm:
                filas.append(actual); actual=""
            actual+=letra
    if actual: filas.append(actual)
    return filas or [""]


def encajar_altura(rect, rango_x, rango_y, exageracion):
    """Conserva el ancho y la alineacion PK con la guitarra.

    Se respeta la EV solicitada cuando cabe; los limites fisicos y una
    altura minima de lectura pueden obligar a ajustar SOLO la presentacion.
    """
    x,y,w,h=rect
    objetivo=w*rango_y*exageracion/rango_x
    altura=min(h,max(min(35.,h),objetivo))
    return x,y,w,altura


def cruce_llamadas(a,b):
    """Cruce interior de segmentos; un origen compartido no es colision."""
    from shapely.geometry import LineString
    if a[0]==a[1] or b[0]==b[1]: return False
    return LineString(a).crosses(LineString(b))


def cruce_caja(enlace,caja):
    from shapely.geometry import LineString, box
    if enlace[0]==enlace[1]: return False
    x0,y0,x1,y1=caja
    if x1<=x0 or y1<=y0: return False
    return LineString(enlace).intersects(box(x0,y0,x1,y1).buffer(-.01))


def leyenda_en_papel(etiquetas, ancho, alto, fuente=8., minimo=6.):
    """Ajusta columnas y letra sin truncar contenido; avisa si no cabe."""
    for tam in (float(fuente),7.,float(minimo)):
        if tam<minimo: continue
        for n in (1,2,3):
            w=ancho/n-10
            if w<12: continue
            filas=[envolver_texto(t,w,tam) for t in etiquetas]
            alturas=[max(3.,len(f)*tam*PT_MM*1.35)+1.2 for f in filas]
            grupos=[[] for _ in range(n)]; usados=[0.]*n
            for i,h in enumerate(alturas):
                j=min(range(n),key=lambda j:usados[j])
                grupos[j].append(i); usados[j]+=h
            if max(usados,default=0)<=alto-8:
                return dict(fuente=tam,grupos=grupos,filas=filas,cabe=True)
    return dict(fuente=minimo,grupos=[list(range(len(etiquetas)))],
                filas=[envolver_texto(t,max(12,ancho-10),minimo) for t in etiquetas],cabe=False)
