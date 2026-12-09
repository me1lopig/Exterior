"""Construccion del perfil interactivo con Plotly."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from perfil_geologico.calculos.contactos import interpolar_contacto
from perfil_geologico.calculos.leyenda import texto_publico, unidad_publica, texto_unidad
from perfil_geologico.calculos.dpsh import separar_tramos_contiguos, distribucion_curvas, limite_grafico_dpsh, escalas_individuales
from perfil_geologico.modelos.dominio import Contacto, Proyecto
from perfil_geologico.calculos.presentacion import preparar_guitarra
from perfil_geologico.calculos.composicion import guitarra_compuesta, paso_impreso
from perfil_geologico.calculos.presentacion_exportacion import dimensiones_papel
from perfil_geologico.calculos.rotulos import situar_rotulo


def _rgba(hex_color: str, alpha: float) -> str:
    color = hex_color.lstrip("#")
    if len(color) != 6:
        return f"rgba(160,160,160,{alpha})"
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return f"rgba(160,160,160,{alpha})"
    return f"rgba({r},{g},{b},{alpha})"


def crear_figura_perfil(
    proyecto: Proyecto,
    sondeos: pd.DataFrame,
    intervalos: pd.DataFrame,
    unidades: pd.DataFrame,
    contactos: list[Contacto],
    dpsh: pd.DataFrame,
    lecturas_dpsh: pd.DataFrame,
    zonas: list[dict] | None = None,
    escala_dpsh: float = 0.12,
    mostrar_rellenos: bool = True,
    mostrar_dpsh: bool = True,
    rango_pk: tuple[float, float] | None = None,
    paso_guitarra: float | None = None,
    terreno_puntos: pd.DataFrame | None = None,
    spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None,
    laboratorio: pd.DataFrame | None = None,
    unidades_originales: pd.DataFrame | None = None,
    elementos: list[dict] | None = None,
) -> go.Figure:
    """Crea la vista tecnica principal del perfil."""
    figura = go.Figure()
    if sondeos.empty and (terreno_puntos is None or terreno_puntos.empty):
        figura.update_layout(template='plotly_white')
        return figura
    capas = proyecto.capas
    opciones = proyecto.exportacion
    mostrar_rellenos = mostrar_rellenos and capas.get('rellenos', True)
    mostrar_dpsh = mostrar_dpsh and capas.get('penetracion', True)

    unidades_orden = unidades.sort_values("orden")
    originales = unidades_originales if unidades_originales is not None else unidades
    colores = dict(zip(originales["unidad_id"].astype(str), originales["color"].astype(str)))
    nombres = dict(zip(unidades["unidad_id"].astype(str), unidades["nombre"].astype(str)))
    orden = dict(zip(unidades["unidad_id"].astype(str), unidades["orden"].astype(float)))
    sondeos_orden = sondeos.sort_values("s_m")
    fuente = terreno_puntos if terreno_puntos is not None and not terreno_puntos.empty else sondeos_orden
    terreno = fuente.groupby("s_m", as_index=False)["cota_boca_m"].mean()
    s_terreno = terreno["s_m"].to_numpy(float)
    z_terreno = terreno["cota_boca_m"].to_numpy(float)
    xmin, xmax = float(s_terreno.min()), float(s_terreno.max())
    ancho = max(xmax - xmin, 1.0)
    estaciones = np.linspace(xmin, xmax, 501)
    z_sup = np.interp(estaciones, s_terreno, z_terreno)

    contactos_orden = sorted(contactos, key=lambda c: orden.get(c.unidad_inferior, 1e9))
    zonas = zonas or []
    if mostrar_rellenos and zonas:
        tramas = {
            "sin_trama": "", "horizontal": "-", "vertical": "|", "diagonal_45": "/",
            "diagonal_135": "\\", "cruzada": "x", "puntos": ".", "grava": "o", "roca": "+",
        }
        unidades_mostradas: set[str] = set()
        for zona in sorted(zonas, key=lambda item: float(item.get("area_m2", 0.0)), reverse=True):
            coordenadas = zona.get("coordenadas", [])
            if len(coordenadas) < 3:
                continue
            unidad = str(zona.get("unidad_id", ""))
            huecos = [h for h in zona.get("huecos", []) if len(h) >= 3]
            if huecos:
                def trazar_anillo(anillo):
                    return "M " + " L ".join(f"{float(a):.8f},{float(b):.8f}" for a, b in anillo) + " Z"
                figura.add_shape(
                    type="path",
                    path=" ".join([trazar_anillo(coordenadas), *(trazar_anillo(h) for h in huecos)]),
                    fillrule="evenodd", fillcolor=_rgba(str(zona.get("color", "#D9DDE2")), 0.58),
                    line={"color": "rgba(70,80,90,0.45)", "width": 0.7}, layer="below",
                )
                figura.add_trace(go.Scatter(
                    x=[zona.get("centro_s_m")], y=[zona.get("centro_z_m")],
                    mode="markers", marker={"opacity": 0, "size": 1},
                    name=unidad_publica(unidad,nombres) if unidad else "Sin asignar",
                    legendgroup=f"unidad-{unidad}", showlegend=unidad not in unidades_mostradas,
                    hovertemplate=f"{texto_publico(zona.get('etiqueta',''))}<br>{unidad_publica(unidad,nombres)}<extra></extra>",
                ))
                unidades_mostradas.add(unidad)
                continue
            x = [p[0] for p in coordenadas] + [coordenadas[0][0]]
            y = [p[1] for p in coordenadas] + [coordenadas[0][1]]
            figura.add_trace(
                go.Scatter(
                    x=x, y=y, mode="lines", fill="toself",
                    line={"color": "rgba(70,80,90,0.45)", "width": 0.7},
                    fillcolor=_rgba(str(zona.get("color", "#D9DDE2")), 0.58),
                    fillpattern={"shape": tramas.get(str(zona.get("trama", "sin_trama")), "")},
                    name=unidad_publica(unidad,nombres) if unidad else "Sin asignar",
                    legendgroup=f"unidad-{unidad}", showlegend=unidad not in unidades_mostradas,
                    customdata=[[texto_publico(zona.get("etiqueta", "")), unidad_publica(unidad,nombres)]] * len(x),
                    hovertemplate="%{customdata[0]}<br>unidad=%{customdata[1]}<extra></extra>",
                )
            )
            unidades_mostradas.add(unidad)
    # Sin poligonos validados no se inventan unidades por orden de contactos.

    if capas.get("terreno", True):
        figura.add_trace(
        go.Scatter(
            x=s_terreno,
            y=z_terreno,
            mode="lines",
            line={"color": "#0A2239", "width": 2.2},
            name="Terreno (puntos PERFIL1)",
            hovertemplate="s=%{x:.2f} m<br>cota=%{y:.2f} m<extra></extra>",
        )
    )

    ancho_sondeo = max(ancho * 0.007, 0.55)
    for sondeo in sondeos_orden.itertuples(index=False) if capas.get("sondeos",True) else []:
        grupo = intervalos[intervalos["sondeo_id"] == sondeo.sondeo_id].sort_values("desde_m")
        for tramo in grupo.itertuples(index=False):
            techo = float(sondeo.cota_boca_m) - float(tramo.desde_m)
            muro = float(sondeo.cota_boca_m) - float(tramo.hasta_m)
            unidad = str(tramo.unidad_id)
            x0, x1 = float(sondeo.s_m)-ancho_sondeo, float(sondeo.s_m)+ancho_sondeo
            color_borde = "white" if proyecto.modo_sondeos == "original" else "#44515e"
            if capas.get("lito_relleno", True):
                figura.add_shape(type="rect", x0=x0, x1=x1, y0=muro, y1=techo,
                    line={"width": 0},
                    fillcolor=colores.get(unidad, "#C7CBD1") if proyecto.modo_sondeos == "original" else ("white" if proyecto.modo_sondeos == "sin_relleno" else "rgba(0,0,0,0)"),
                    layer="above")
            if capas.get("lito_vertical", True):
                for x in (x0, x1):
                    figura.add_shape(type="line", x0=x, x1=x, y0=muro, y1=techo, line={"color":color_borde,"width":0.6})
            if capas.get("lito_horizontal", True):
                for y in (muro, techo):
                    figura.add_shape(type="line", x0=x0, x1=x1, y0=y, y1=y, line={"color":color_borde,"width":0.6})
        if capas.get("lito_horizontal", True):
            figura.add_shape(type="line", x0=float(sondeo.s_m)-ancho_sondeo, x1=float(sondeo.s_m)+ancho_sondeo,
                y0=float(sondeo.cota_boca_m), y1=float(sondeo.cota_boca_m), line={"color":"#0A2239","width":2})
        figura.add_trace(go.Scatter(x=[float(sondeo.s_m)], y=[float(sondeo.cota_boca_m)],
            mode="markers", marker={"symbol":"square-open" if getattr(sondeo,"tipo_reconocimiento","Sondeo")=="Calicata" else "circle-open","size":8,"color":"#0A2239"},
            name=str(sondeo.sondeo_id), showlegend=False))
        figura.add_annotation(
            x=float(sondeo.s_m), y=float(sondeo.cota_boca_m) + 0.65,
            text=str(sondeo.sondeo_id), showarrow=False, yanchor="bottom",
            font={"size": proyecto.texto_general_pt, "color": "#0A2239"},
        )

    for contacto in contactos_orden if capas.get("contactos",True) else []:
        if not contacto.visible:
            continue
        if len(contacto.vertices) < 2:
            continue
        estilos = ["solid" if punto.origen == "observado" else "dot" for punto in contacto.vertices]
        dash = {
            "observado": "solid", "proyectado": "dot", "interpretado": "dash",
        }.get(contacto.evidencia, "solid" if all(estilo == "solid" for estilo in estilos) else "dash")
        figura.add_trace(
            go.Scatter(
                x=[punto.s_m for punto in contacto.vertices],
                y=[punto.z_m for punto in contacto.vertices],
                mode="lines+markers",
                line={"color": contacto.color, "width": 2.0, "dash": dash},
                marker={
                    "size": 7,
                    "color": ["#0A2239" if p.origen == "observado" else "white" for p in contacto.vertices],
                    "line": {"color": contacto.color, "width": 1.5},
                },
                name=texto_publico(contacto.nombre),
                customdata=[[
                    p.origen, p.referencia, contacto.contacto_id,
                    texto_unidad(contacto.unidad_superior,nombres), texto_unidad(contacto.unidad_inferior,nombres),
                    contacto.evidencia, contacto.incertidumbre_m,
                ] for p in contacto.vertices],
                hovertemplate=(
                    "s=%{x:.2f} m<br>cota=%{y:.2f} m<br>"
                    "ID=%{customdata[2]}<br>%{customdata[3]} / %{customdata[4]}<br>"
                    "%{customdata[0]} %{customdata[1]}<br>"
                    "evidencia=%{customdata[5]} · incertidumbre=%{customdata[6]:.2f} m"
                    "<extra></extra>"
                ),
            )
        )

    if mostrar_dpsh and not dpsh.empty:
        escala_efectiva, sentidos = distribucion_curvas(dpsh, lecturas_dpsh, escala_dpsh,
                                                       sondeos, rango_pk or (xmin,xmax))
        leyenda_dpsh=False
        for ensayo in dpsh.sort_values("s_m").itertuples(index=False):
            a_pk,b_pk=rango_pk or (xmin,xmax)
            if not a_pk-1e-8<=ensayo.s_m<=b_pk+1e-8: continue
            grupo = lecturas_dpsh[lecturas_dpsh["ensayo_id"] == ensayo.ensayo_id]
            tramos=separar_tramos_contiguos(grupo)
            if tramos:
                primera=tramos[0].iloc[0]
                z0=float(ensayo.cota_inicio_m)-float(primera.profundidad_m)
                figura.add_shape(type='line',x0=float(ensayo.s_m),x1=float(ensayo.s_m)+float(primera.n20)*escala_efectiva,
                    y0=z0,y1=z0,line={'color':'#E45658','dash':'dot','width':.8})
            for indice, tramo in enumerate(tramos):
                x = float(ensayo.s_m) + sentidos.get(str(ensayo.ensayo_id),1) * tramo["n20"].to_numpy(float) * escala_efectiva
                z = float(ensayo.cota_inicio_m) - tramo["profundidad_m"].to_numpy(float)
                figura.add_trace(
                    go.Scatter(
                        x=x,
                        y=z,
                        mode="lines+markers",
                        line={"color": "#E45658", "width": 1.7, "shape": "linear"},
                        marker={"size": 4, "color": "#E45658"},
                        name=str(ensayo.ensayo_id),
                        legendgroup='penetracion',
                        showlegend=False,
                        customdata=np.column_stack(
                            [tramo["profundidad_m"].to_numpy(float), tramo["n20"].to_numpy(float)]
                        ),
                        hovertemplate="prof.=%{customdata[0]:.2f} m<br>N20=%{customdata[1]:.0f}<extra></extra>",
                    )
                )
            profundidad = float(grupo["profundidad_m"].max()) if len(grupo) else float(ensayo.profundidad_m)
            figura.add_shape(
                type="line", x0=float(ensayo.s_m), x1=float(ensayo.s_m),
                y0=float(ensayo.cota_inicio_m), y1=float(ensayo.cota_inicio_m) - profundidad,
                line={"color": "rgba(228,86,88,0.85)", "width": 1.3, "dash": "dot"},
            )
            figura.add_trace(go.Scatter(
                x=[float(ensayo.s_m)], y=[float(ensayo.cota_inicio_m)],
                mode="markers", marker={"symbol":"diamond", "size": 8, "color": "white",
                                         "line": {"color": "#E45658", "width": 2}},
                showlegend=False, name="Inicio penetrómetro",
                hovertemplate="Inicio de penetrómetro · PK %{x:.2f} m · cota %{y:.2f} m<extra></extra>",
            ))
            if not leyenda_dpsh:
                figura.add_trace(go.Scatter(x=[None],y=[None],mode='markers',
                    marker={'symbol':'diamond-open','size':8,'color':'#E45658'},
                    name='Penetración dinámica',legendgroup='penetracion',hoverinfo='skip',showlegend=True))
            leyenda_dpsh=True
            figura.add_annotation(
                x=float(ensayo.s_m), y=float(ensayo.cota_inicio_m) + 0.65,
                text=str(ensayo.ensayo_id), showarrow=False, yanchor="bottom",
                font={"size": proyecto.texto_ensayos_pt, "color": "#B6383B"},
            )

    # Capas de ensayos puntuales: profundidad y cota originales de los registros.
    cajas_ensayos = []
    rango_rotulos = rango_pk or (xmin,xmax)
    ancho_letra = max(.001,ancho*proyecto.texto_ensayos_pt/1400)
    cotas_rotulos = list(z_terreno) + [float(r.cota_boca_m)-float(r.profundidad_m) for r in sondeos.itertuples(index=False)]
    alto_letra = max(.01,(max(cotas_rotulos)-min(cotas_rotulos))*proyecto.texto_ensayos_pt/400)
    def rotulo_ensayo(valor,x,y,color,lado=1,origen=None):
        xx,yy,lado = situar_rotulo(cajas_ensayos,x,y,valor,ancho_letra,alto_letra,
                                   ancho_sondeo+ancho_letra*2,lado,rango_rotulos)
        figura.add_annotation(x=x,y=y,ax=xx,ay=yy,xref='x',yref='y',axref='x',ayref='y',
            text=valor,hovertext=origen,showarrow=True,arrowhead=0,arrowwidth=1,arrowcolor=color,
            xanchor='left' if lado>0 else 'right',font={'size':proyecto.texto_ensayos_pt,'color':color})
    if spt is not None and len(spt) and capas.get('spt', True):
        sp = spt.sort_values(['pk_m', 'profundidad_m'])
        figura.add_trace(go.Scatter(
            x=sp['pk_m'], y=sp['cota_m'], mode='markers',
            text=['SPT '+str(v) for v in sp['secuencia']],
            textposition='middle right',
            textfont={'size':proyecto.texto_ensayos_pt,'color':'#365E9C'},
            marker={'symbol':'line-ew','size':13,'line':{'color':'#365E9C','width':2}},
            name='SPT (golpes)',
            customdata=np.column_stack([sp['sondeo_id'],sp['profundidad_m'],sp['n_central'].fillna(-1)]),
            hovertemplate='%{customdata[0]} · prof. %{customdata[1]:.2f} m<br>%{text}<extra></extra>',
        ))
        for r in sp.itertuples(index=False):
            if np.isfinite(r.pk_m) and np.isfinite(r.cota_m):
                rotulo_ensayo('SPT '+str(r.secuencia),r.pk_m,r.cota_m,'#365E9C')
    if muestras is not None and len(muestras) and capas.get('muestras',False):
        grupos=muestras.copy()
        grupos['pk'] = grupos['reconocimiento'].map(
            {str(r.sondeo_id):float(r.s_m) for r in sondeos.itertuples(index=False)}).fillna(np.nan)
        grupos['z'] = grupos['reconocimiento'].map(
            {str(r.sondeo_id):float(r.cota_boca_m) for r in sondeos.itertuples(index=False)})-grupos['profundidad_m']
        grupos=grupos.dropna(subset=['pk','z'])
        figura.add_trace(go.Scatter(
            x=grupos['pk'],y=grupos['z'],mode='markers',
            text=[str(t)+' · '+texto_unidad(u,nombres) for t,u in zip(grupos['tipo'],grupos['unidad_geotecnica'])],
            textposition='middle left',textfont={'size':proyecto.texto_ensayos_pt,'color':'#855F2E'},
            marker={'symbol':'square','size':7,'color':'#855F2E'}, name='Muestras'))
        for r in grupos.itertuples(index=False):
            rotulo_ensayo(str(r.tipo)+' · '+texto_unidad(r.unidad_geotecnica,nombres),r.pk,r.z,'#855F2E',lado=-1)
    if laboratorio is not None and len(laboratorio) and capas.get('laboratorio',False):
        labs=laboratorio
        ubi={str(r.sondeo_id):(float(r.s_m),float(r.cota_boca_m)) for r in sondeos.itertuples(index=False)}
        from perfil_geologico.calculos.laboratorio import texto_laboratorio
        for r in labs.itertuples(index=False):
            if r.reconocimiento not in ubi: continue
            pk,cota=ubi[r.reconocimiento]
            seleccion = proyecto.campos_laboratorio
            if r.tipo == 'SPT' and not texto_laboratorio(r, [k for k in seleccion if k not in ('unidad_geotecnica','uscs')]):
                continue
            contenido=texto_laboratorio(r, seleccion)
            if not contenido: continue
            origen=f"{getattr(r, 'archivo', '')}, fila {getattr(r, 'fila', '')}; {getattr(r, 'tipo', '')}"
            rotulo_ensayo(contenido,pk,cota-float(r.profundidad_m),'#6A5B4B',origen=origen)

    # Elementos auxiliares: no participan en los contactos ni en la topología.
    for e in elementos or []:
        puntos = e["puntos"]
        figura.add_trace(go.Scatter(x=[p[0] for p in puntos], y=[p[1] for p in puntos],
            mode="markers" if len(puntos)==1 else "lines+markers",
            name=e["nombre"], line={"color":e["color"],"dash":e["trazo"],"width":2},
            marker={"color":e["color"],"size":7},
            text=[f"{e['tipo']} · {e['evidencia']} · {e['fuente']} · {e['fecha']}"]*len(puntos),
            hovertemplate="%{text}<br>PK %{x:.2f} m · cota %{y:.2f} m<extra></extra>"))

    # La guitarra comparte exactamente los PK del dibujo (x2 coincide con x).
    if rango_pk is not None:
        inicio, fin = float(rango_pk[0]), float(rango_pk[1])
    else:
        inicio, fin = xmin, xmax
    fin_grafico=limite_grafico_dpsh(dpsh,lecturas_dpsh,escala_dpsh,(inicio,fin)) if mostrar_dpsh else fin
    ancho_g=max(35.,dimensiones_papel(opciones)[0]*.72*(fin-inicio)/(fin_grafico-inicio))
    paso=paso_impreso((inicio,fin),paso_guitarra or proyecto.guitarra_paso_m,ancho_g,proyecto.texto_guitarra_pt)
    guitarra=preparar_guitarra(sondeos,dpsh,(inicio,fin),paso,terreno_puntos=terreno_puntos)
    alto_g=0.; proporcion_g=0.; inicio_perfil=0.; alto_figura=650
    if capas.get("guitarra",True):
        comp=guitarra_compuesta(guitarra,ancho_g,proyecto.texto_guitarra_pt)
        alto_g=comp['alto']
        pix_g=max(100.,alto_g*4.6)
        alto_figura=int(650+pix_g)
        proporcion_g=pix_g/(alto_figura-100.)
        inicio_perfil=proporcion_g+.06
        for fila in comp['filas']:
            arriba=alto_g-fila['y']
            abajo=arriba-fila['alto']
            figura.add_trace(go.Scatter(x=[inicio,fin],y=[arriba,arriba],mode='lines',xaxis='x2',yaxis='y2',
                line={'color':'#7B8793','width':.8},hoverinfo='skip',showlegend=False))
            figura.add_annotation(xref='paper',yref='y2',x=0,y=(arriba+abajo)/2,xanchor='right',
                xshift=-7,showarrow=False,text=fila['nombre'],font={'size':proyecto.texto_guitarra_pt,'color':'#344960'})
            for r in fila['rotulos']:
                xx=inicio+r['x']/ancho_g*(fin-inicio)
                yy=alto_g-r['y']
                if abs(xx-r['pk'])>1e-8:
                    figura.add_trace(go.Scatter(x=[r['pk'],xx],y=[arriba,yy],mode='lines',xaxis='x2',yaxis='y2',
                        line={'color':'#A3AFBA','width':.6},hoverinfo='skip',showlegend=False))
                figura.add_trace(go.Scatter(x=[xx],y=[yy],mode='text',text=[r['texto']],xaxis='x2',yaxis='y2',
                    textfont={'size':proyecto.texto_guitarra_pt,'color':'#B6383B' if fila['nombre']=='Penetrómetros' else '#283849'},
                    customdata=[[r['pk']]],hovertemplate='PK real %{customdata[0]:.2f} m<extra></extra>',showlegend=False))
        for x in (inicio,fin):
            figura.add_trace(go.Scatter(x=[x,x],y=[0,alto_g],mode='lines',xaxis='x2',yaxis='y2',
                line={'color':'#7B8793','width':.8},hoverinfo='skip',showlegend=False))
        figura.add_trace(go.Scatter(x=[inicio,fin],y=[0,0],mode='lines',xaxis='x2',yaxis='y2',
                line={'color':'#7B8793','width':.8},hoverinfo='skip',showlegend=False))
    if fin_grafico>fin:
        figura.add_shape(type='line',x0=fin,x1=fin,yref='paper',y0=inicio_perfil,y1=1,
                         line={'color':'#8C9BA8','width':1,'dash':'dash'})
    if mostrar_dpsh and capas.get('escalas_penetracion',True):
        for r in escalas_individuales(dpsh,lecturas_dpsh,escala_dpsh,(inicio,fin),sondeos):
            figura.add_shape(type='line',x0=r['pk'],x1=r['pk'],y0=r['fondo'],y1=r['y'],line={'color':'#E45658','dash':'dot','width':.8})
            figura.add_trace(go.Scatter(x=[r['pk'],r['extremo']],y=[r['y']]*2,mode='lines',
                line={'color':'#E45658','width':1},showlegend=False,hoverinfo='skip'))
            for m in r['marcas']:
                figura.add_shape(type='line',x0=m['x'],x1=m['x'],y0=r['y']-r['tick'],y1=r['y']+r['tick'],line={'color':'#E45658','width':1})
            figura.add_trace(go.Scatter(x=[m['x'] for m in r['marcas']],y=[r['etiqueta_y']]*len(r['marcas']),
                text=[str(m['n20']) for m in r['marcas']],mode='text',showlegend=False,hoverinfo='skip',
                textfont={'size':9,'color':'#B6383B'}))
            figura.add_trace(go.Scatter(x=[(r['pk']+r['extremo'])/2],y=[r['titulo_y']],
                text=[r['ensayo_id']+' · N20 (golpes)'],mode='text',showlegend=False,hoverinfo='skip',
                textfont={'size':9,'color':'#B6383B'}))
    figura.update_layout(
        template="plotly_white",
        height=alto_figura,
        showlegend=opciones.get("leyenda", True),
        margin={"l": 125, "r": 25, "t": 45, "b": 55},
        paper_bgcolor="white",
        plot_bgcolor="#FAFBFC",
        font={"family": "Arial, sans-serif", "color": "#243447", "size": 12},
        hovermode="closest",
        dragmode="pan",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.01, "x": 0.0, "font": {"size": 10}},
        xaxis={
            "title": "",
            "gridcolor": "#E1E5EA",
            "showgrid": opciones.get("cuadricula", True),
            "zeroline": False,
            "domain": [0, 1],
            "range": [inicio, fin_grafico],
        },
        yaxis={
            "title": "Cota (m)",
            "domain": [inicio_perfil, 1],
            "scaleanchor": "x",
            "scaleratio": float(proyecto.exageracion_vertical),
            "gridcolor": "#E1E5EA",
            "showgrid": opciones.get("cuadricula", True),
            "zeroline": False,
        },
        xaxis2={"visible":capas.get("guitarra",True),"anchor":"y2", "domain":[0,1], "matches":"x", "range":[inicio,fin_grafico],
                "title":"Distancia sobre el perfil / PK (m)","showgrid":False,"zeroline":False},
        yaxis2={"visible":capas.get("guitarra",True),"anchor":"x2", "domain":[0,max(.001,proporcion_g)], "range":[-.05,max(.05,alto_g+.05)],
                "showticklabels":False,"showgrid":False,"zeroline":False,"fixedrange":True},
        modebar={"bgcolor": "rgba(255,255,255,0.85)"},
    )
    return figura

