"""Exportaciones tecnicas sin dependencias de CAD propietarias."""

from __future__ import annotations

from io import BytesIO, StringIO
import json

import numpy as np
import pandas as pd

from perfil_geologico.calculos.contactos import interpolar_contacto
from perfil_geologico.modelos.dominio import Contacto, Proyecto, opciones_exportacion
from perfil_geologico.calculos.presentacion_exportacion import dimensiones_papel, escala_barra, anexos_html
from perfil_geologico.calculos.presentacion import preparar_guitarra, niveles_guitarra
from perfil_geologico.calculos.rotulos import situar_rotulo
from perfil_geologico.calculos.leyenda import texto_publico, unidad_publica, codigo_publico, texto_unidad
from perfil_geologico.calculos.cajetin import altura_cajetin, celdas_cajetin
from perfil_geologico.calculos.composicion import guitarra_compuesta, espacios_papel, paso_impreso, medir_texto, detectar_colisiones, colocar_rotulo_papel, intervalos_hojas, envolver_texto, encajar_altura, cruce_llamadas, cruce_caja, leyenda_en_papel, PT_MM
from perfil_geologico.calculos.dpsh import separar_tramos_contiguos, distribucion_curvas, limite_grafico_dpsh, escalas_individuales


def contactos_a_csv(contactos: list[Contacto], huella: str = "") -> bytes:
    filas = []
    for contacto in contactos:
        for orden, punto in enumerate(contacto.vertices, start=1):
            filas.append(
                {
                    "contacto_id": contacto.contacto_id,
                    "nombre": contacto.nombre,
                    "unidad_superior": contacto.unidad_superior,
                    "unidad_inferior": contacto.unidad_inferior,
                    "color": contacto.color,
                    "evidencia": contacto.evidencia,
                    "incertidumbre_m": contacto.incertidumbre_m,
                    "orden": orden,
                    "s_m": punto.s_m,
                    "z_m": punto.z_m,
                    "origen": punto.origen,
                    "referencia": punto.referencia,
                    "interfaz_id": punto.interfaz_id,
                    "visible": contacto.visible,
                    "bloqueado": contacto.bloqueado,
                    "sha256_estado_canonico": huella,
                }
            )
    columnas = [
        "contacto_id", "nombre", "unidad_superior", "unidad_inferior", "color",
        "evidencia", "incertidumbre_m", "orden", "s_m", "z_m", "origen",
        "referencia", "interfaz_id", "visible", "bloqueado", "sha256_estado_canonico",
    ]
    return pd.DataFrame(filas, columns=columnas).to_csv(index=False).encode("utf-8-sig")


def zonas_a_csv(zonas: list[dict], huella: str = "") -> bytes:
    columnas = [
        "zona_id", "etiqueta", "unidad_id", "trama", "color", "area_m2",
        "centro_s_m", "centro_z_m", "sha256_estado_canonico",
    ]
    filas = [
        {**{columna: zona.get(columna, "") for columna in columnas[:-1]},
         "sha256_estado_canonico": huella}
        for zona in zonas
    ]
    return pd.DataFrame(filas, columns=columnas).to_csv(index=False).encode("utf-8-sig")


def vertices_zonas_a_csv(zonas: list[dict], huella: str = "") -> bytes:
    columnas = [
        "zona_id", "tipo_anillo", "numero_anillo", "orden", "s_m", "z_m",
        "sha256_estado_canonico",
    ]
    filas = []
    for zona in zonas:
        anillos = [("exterior", 0, zona.get("coordenadas", []))]
        anillos.extend(
            ("hueco", indice, anillo)
            for indice, anillo in enumerate(zona.get("huecos", []), start=1)
        )
        for tipo, numero, anillo in anillos:
            for orden, punto in enumerate(anillo, start=1):
                filas.append({
                    "zona_id": zona.get("zona_id", ""), "tipo_anillo": tipo,
                    "numero_anillo": numero, "orden": orden,
                    "s_m": punto[0], "z_m": punto[1],
                    "sha256_estado_canonico": huella,
                })
    return pd.DataFrame(filas, columns=columnas).to_csv(index=False).encode("utf-8-sig")


def figura_html_autocontenida(figura, proyecto_json: bytes, manifest: dict) -> bytes:
    """HTML sin dependencias de red y con estado maestro embebido para auditoria."""
    html = figura.to_html(include_plotlyjs=True, full_html=True)
    proyecto_texto = proyecto_json.decode("utf-8").replace("</", "<\\/")
    manifest_texto = json.dumps(manifest, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    metadatos = (
        '<script id="geoperfil-proyecto" type="application/json">'
        + proyecto_texto + "</script>"
        + '<script id="geoperfil-manifest" type="application/json">'
        + manifest_texto + "</script>"
    )
    cabecera, anexos = anexos_html(proyecto_json)
    html = html.replace("<body>", "<body>" + cabecera, 1)
    return html.replace("</body>", anexos + metadatos + "</body>").encode("utf-8")


def contactos_a_dxf(
    contactos: list[Contacto], zonas: list[dict] | None = None, *,
    proyecto: Proyecto | None = None, sondeos: pd.DataFrame | None = None,
    dpsh: pd.DataFrame | None = None, lecturas_dpsh: pd.DataFrame | None = None,
    intervalos: pd.DataFrame | None = None, unidades: pd.DataFrame | None = None,
    rango_pk: tuple[float,float] | None = None, escala_dpsh: float = 0.12,
    terreno_puntos: pd.DataFrame | None = None,
    spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None,
    laboratorio: pd.DataFrame | None = None,
    huella_proyecto: str = "",
    unidades_originales: pd.DataFrame | None = None,
    elementos: list[dict] | None = None,
) -> bytes:
    """DXF R2010 con entidades editables, HATCH y guitarra en coordenadas PK/cota."""
    # Compatibilidad con la exportacion geometrica de versiones anteriores.
    if proyecto is None and sondeos is None:
        salida=StringIO()
        salida.write("0\nSECTION\n2\nHEADER\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n")
        for contacto in contactos:
            if not contacto.visible:
                continue
            if len(contacto.vertices)<2:
                continue
            capa=contacto.contacto_id.upper()[:31]
            puntos=[(p.s_m,p.z_m) for p in contacto.vertices]
            cerrado=(len(puntos)>=4 and abs(puntos[0][0]-puntos[-1][0])<1e-8
                      and abs(puntos[0][1]-puntos[-1][1])<1e-8)
            salida.write(f"0\nPOLYLINE\n8\n{capa}\n66\n1\n70\n{1 if cerrado else 0}\n")
            for x,y in puntos:
                salida.write(f"0\nVERTEX\n8\n{capa}\n10\n{x:.6f}\n20\n{y:.6f}\n30\n0.0\n")
            salida.write("0\nSEQEND\n")
        for zona in zonas or []:
            capa=f"ZONA_{zona.get('unidad_id') or 'SIN_ASIGNAR'}".upper()[:31]
            for anillo in [zona.get('coordenadas',[]),*zona.get('huecos',[])]:
                if len(anillo)<3:
                    continue
                salida.write(f"0\nPOLYLINE\n8\n{capa}\n66\n1\n70\n1\n")
                for x,y in anillo:
                    salida.write(f"0\nVERTEX\n8\n{capa}\n10\n{float(x):.6f}\n20\n{float(y):.6f}\n30\n0.0\n")
                salida.write("0\nSEQEND\n")
        salida.write("0\nENDSEC\n0\nEOF\n")
        return salida.getvalue().encode('ascii',errors='replace')
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    from ezdxf.colors import rgb2int
    doc = ezdxf.new('R2010', setup=True)
    doc.units = 6  # metros
    doc.header['$SORTENTS'] = int(doc.header.get('$SORTENTS', 0)) | 16
    proyecto = proyecto or Proyecto()
    opciones = opciones_exportacion(proyecto.exportacion)
    if sondeos is None:
        sondeos = pd.DataFrame(columns=['sondeo_id','s_m','cota_boca_m','profundidad_m'])
    fuente = terreno_puntos if terreno_puntos is not None and not terreno_puntos.empty else sondeos
    model = doc.modelspace()
    capas = ('TERRENO','SONDEOS','CONTACTOS','LENTEJONES','UNIDADES',
             'TRAMAS','DPSH','GUITARRA','TEXTOS','SPT','MUESTRAS','LABORATORIO',
             'METADATOS','LEYENDA','CAJETIN','ESCALA_GRAFICA','EJES','CUADRICULA',
             'ROTULOS_UG','SIMBOLOGIA','VENTANA_GRAFICA','ESCALAS_DPSH')
    for capa in capas:
        if not doc.layers.has_entry(capa):
            doc.layers.new(name=capa)
    for capa, color in {'TERRENO': 7, 'DPSH': 1, 'SPT': 5, 'MUESTRAS': 30,
                        'LABORATORIO': 30}.items():
        doc.layers.get(capa).color = color
    # Espesores de impresión (centésimas de milímetro), independientes del modelo.
    for capa, peso in {'TERRENO':35,'SONDEOS':18,'DPSH':18,'SPT':18,'GUITARRA':13,
                       'EJES':18,'CUADRICULA':9,'CAJETIN':25,'ESCALA_GRAFICA':18,
                       'ROTULOS_UG':18,'SIMBOLOGIA':18}.items():
        doc.layers.get(capa).dxf.lineweight = peso
    doc.layers.get('VENTANA_GRAFICA').dxf.plot = 0
    doc.layers.get('CUADRICULA').color = 8
    if not doc.appids.has_entry('GEOPERFIL'):
        doc.appids.add('GEOPERFIL')
    def nombre_capa(prefijo, identificador):
        limpio=''.join(c if c.isalnum() or c in '_-' else '_' for c in str(identificador).upper())
        return f'{prefijo}_{limpio}'[:31]
    def capa_ug(uid):
        from hashlib import sha1
        uid = str(uid)
        return nombre_capa('UG', uid)[:22] + '_' + sha1(uid.encode()).hexdigest()[:8]
    def asegurar_capa(capa):
        if not doc.layers.has_entry(capa):
            doc.layers.new(name=capa)
        return capa
    def xdata(entidad, tipo, valores):
        if entidad is None:
            return
        etiquetas=[(1000,f'tipo={tipo}')]
        for clave,valor in valores.items():
            if valor is None or (isinstance(valor,float) and not np.isfinite(valor)):
                continue
            texto_valor=json.dumps(valor,ensure_ascii=False,default=str) if isinstance(valor,(dict,list,tuple)) else str(valor)
            if len(texto_valor) <= 220:
                etiquetas.append((1000,f'{clave}={texto_valor}'))
                continue
            trozos=[texto_valor[i:i+200] for i in range(0,len(texto_valor),200)]
            etiquetas.extend(
                (1000,f'{clave}[{indice}/{len(trozos)}]={trozo}')
                for indice,trozo in enumerate(trozos,start=1)
            )
        entidad.set_xdata('GEOPERFIL',etiquetas)
    def linea(puntos, capa, cerrado=False):
        if len(puntos) < 2:
            return None
        asegurar_capa(capa)
        return model.add_lwpolyline([(float(x),float(y)) for x,y in puntos], close=cerrado,
                                    dxfattribs={'layer':capa})
    extension = (float(rango_pk[1] - rango_pk[0]) if rango_pk else
                 float(fuente['s_m'].max() - fuente['s_m'].min()) if not fuente.empty else 100.0)
    # Tamaño relativo al encuadre, no al zoom del visor. Conserva PK/cotas.
    ancho_papel, alto_papel = dimensiones_papel(opciones)
    relieve = float(fuente['cota_boca_m'].max()-fuente['cota_boca_m'].min()) if not fuente.empty else 0.
    profundidades = [float(t['profundidad_m'].max()) for t in (sondeos, dpsh)
                     if t is not None and not t.empty and 'profundidad_m' in t]
    altura_ref = max(1., relieve + max(profundidades, default=0.))
    m_por_mm = max(max(extension,1.) / max(ancho_papel*.72,1.),
                   altura_ref / max(alto_papel*.55,1.))
    # Los patrones DXF de referencia están en mm; el modelo está en metros.
    escala_trama = max(1e-6, m_por_mm * .5)
    tam_general = max(.12, m_por_mm * 2.8 * float(proyecto.texto_general_pt)/10)
    tam_ensayo = max(.10, m_por_mm * 2.5 * float(proyecto.texto_ensayos_pt)/9)
    tam_guitarra = max(.10, m_por_mm * 2.5 * float(proyecto.texto_guitarra_pt)/8)
    def texto(valor, x, y, tam=None, capa='TEXTOS', alineacion='LEFT'):
        asegurar_capa(capa)
        entidad = model.add_text(texto_publico(valor), dxfattribs={'layer':capa,'height':tam if tam is not None else tam_general})
        entidad.set_placement((float(x), float(y)), align=TextEntityAlignment[alineacion])
        return entidad

    def simbolo_reconocimiento(tipo, x, y, capa):
        nombre = 'GP_' + tipo
        if nombre not in doc.blocks:
            b = doc.blocks.new(nombre)
            if tipo == 'CALICATA':
                b.add_lwpolyline([(-1,-1),(1,-1),(1,1),(-1,1)],close=True)
            elif tipo == 'PENETROMETRO':
                b.add_lwpolyline([(0,1),(1,0),(0,-1),(-1,0)],close=True)
            else:
                b.add_circle((0,0),1)
        return model.add_blockref(nombre,(float(x),float(y)),dxfattribs={
            'layer':capa,'xscale':.10,'yscale':.10,'zscale':.10})
    def rgb(entidad, color):
        entidad.dxf.true_color = rgb2int(tuple(int(color[i:i+2],16) for i in (0,2,4)))

    # Desplazar solo las etiquetas, nunca las cotas medidas; conectar las desplazadas.
    cajas_texto = []
    def etiqueta_ensayo(valor, x, y, tam, capa, lado=1, separacion=.7):
        ensayo = capa in ('SPT','MUESTRAS','LABORATORIO')
        if ensayo:
            separacion = max(separacion, extension*.007, .55) + tam*.8
        ancho_real=medir_texto(str(valor),tam/PT_MM)[0]*1.35
        ancho_caracter=max(tam*.25,ancho_real/max(len(str(valor)),1))
        xx,yy,lado = situar_rotulo(cajas_texto,x,y,valor,ancho_caracter,tam*1.25,separacion,lado,
                                  rango_pk if ensayo else None)
        if ensayo:
            guia = linea([(x,y),(xx-lado*tam*.6,y),(xx,yy)],capa)
            xdata(guia,'llamada_ensayo',{'pk_m':x,'cota_m':y})
        elif abs(yy-y) > 1e-8:
            linea([(x,y),(xx,yy)],capa)
        return texto(valor,xx,yy,tam,capa,'MIDDLE_LEFT' if lado>0 else 'MIDDLE_RIGHT')

    for contacto in contactos if proyecto.capas.get('contactos', True) else []:
        if not contacto.visible:
            continue
        if len(contacto.vertices)<2:
            continue
        vertices=[(p.s_m,p.z_m) for p in contacto.vertices]
        cerrado = len(vertices)>=3 and abs(vertices[0][0]-vertices[-1][0])<1e-7 and abs(vertices[0][1]-vertices[-1][1])<1e-7
        capa_contacto=nombre_capa('LENTE' if cerrado else 'CONT',contacto.contacto_id)
        entidad=linea(vertices,capa_contacto,cerrado=cerrado)
        try:
            from ezdxf.colors import rgb2int
            color_contacto=str(contacto.color).lstrip('#')
            if len(color_contacto)==6:
                entidad.dxf.true_color=rgb2int(tuple(int(color_contacto[i:i+2],16) for i in (0,2,4)))
        except ValueError:
            pass
        entidad.dxf.linetype = {'observado':'Continuous','proyectado':'DOT','interpretado':'DASHED'}.get(contacto.evidencia,'DASHED')
        entidad.dxf.ltscale = max(.01, extension/100.)
        entidad.dxf.lineweight = 25
        xdata(entidad,'contacto',{
            'contacto_id':contacto.contacto_id,'nombre':contacto.nombre,
            'unidad_superior':contacto.unidad_superior,'unidad_inferior':contacto.unidad_inferior,
            'color':contacto.color,'visible':contacto.visible,'bloqueado':contacto.bloqueado,
            'evidencia':contacto.evidencia,'incertidumbre_m':contacto.incertidumbre_m,
            'vertices':[{
                'orden':i,'origen':p.origen,'referencia':p.referencia,'interfaz_id':p.interfaz_id,
            } for i,p in enumerate(contacto.vertices,start=1)],
            'sha256_estado_canonico':huella_proyecto,
        })
    patrones={'horizontal':'ANSI31','vertical':'ANSI31','diagonal_45':'ANSI31',
              'diagonal_135':'ANSI31','cruzada':'ANSI32','puntos':'DOTS',
              'grava':'AR-SAND','roca':'ANSI37'}
    angulos_trama = {'vertical':45,'horizontal':-45,'diagonal_45':0,'diagonal_135':90}
    for zona in (zonas or []) if proyecto.capas.get('rellenos',True) else []:
        exterior=zona.get('coordenadas',[])
        if len(exterior)<3:
            continue
        huecos=[h for h in zona.get('huecos',[]) if len(h)>=3]
        capa_zona = capa_ug(zona['unidad_id']) if zona.get('unidad_id') else nombre_capa('ZONA',zona.get('zona_id','SIN_ID'))
        entidad_zona=linea(exterior,capa_zona,cerrado=True)
        xdata(entidad_zona,'zona',{
            'zona_id':zona.get('zona_id',''),'etiqueta':zona.get('etiqueta',''),
            'unidad_id':zona.get('unidad_id',''),'trama':zona.get('trama',''),
            'color':zona.get('color',''),'area_m2':zona.get('area_m2'),
            'centro_s_m':zona.get('centro_s_m'),'centro_z_m':zona.get('centro_z_m'),
            'sha256_estado_canonico':huella_proyecto,
        })
        for numero_hueco,hueco in enumerate(huecos,start=1):
            entidad_hueco=linea(hueco,capa_zona,cerrado=True)
            xdata(entidad_hueco,'hueco_zona',{
                'zona_id':zona.get('zona_id',''),'numero_hueco':numero_hueco,
                'sha256_estado_canonico':huella_proyecto,
            })
        if not zona.get('unidad_id'):
            continue   # No se rellena una zona no clasificada.
        color_hex=str(zona.get('color','#B7BEC8')).lstrip('#')
        patron=str(zona.get('trama','sin_trama'))
        if patron in patrones:
            fondo=model.add_hatch(color=8,dxfattribs={'layer':capa_zona})
            fondo.set_solid_fill(color=8)
            if len(color_hex)==6:
                try:
                    from ezdxf.colors import rgb2int
                    fondo.dxf.true_color=rgb2int(tuple(int(color_hex[i:i+2],16) for i in (0,2,4)))
                except ValueError:
                    pass
            fondo.transparency = .42
            fondo.paths.add_polyline_path([(float(x),float(y)) for x,y in exterior], is_closed=True, flags=1)
            for hueco in huecos:
                fondo.paths.add_polyline_path([(float(x),float(y)) for x,y in hueco], is_closed=True, flags=0)
        hatch=model.add_hatch(color=8,dxfattribs={'layer':capa_zona})
        if patron in patrones:
            angulo=angulos_trama.get(patron,0)
            try:
                hatch.set_pattern_fill(patrones[patron],color=7,scale=escala_trama,angle=angulo)
            except ValueError:
                hatch.set_pattern_fill('ANSI31',scale=escala_trama)
        else:
            hatch.set_solid_fill(color=8)
        if patron not in patrones and len(color_hex)==6:
            try:
                from ezdxf.colors import rgb2int
                hatch.dxf.true_color=rgb2int(tuple(int(color_hex[i:i+2],16) for i in (0,2,4)))
            except ValueError:
                pass
        if patron not in patrones:
            hatch.transparency = .42
        hatch.paths.add_polyline_path([(float(x),float(y)) for x,y in exterior], is_closed=True, flags=1)
        for hueco in huecos:
            hatch.paths.add_polyline_path([(float(x),float(y)) for x,y in hueco], is_closed=True, flags=0)
        xdata(hatch,'relleno_zona',{
            'zona_id':zona.get('zona_id',''),'unidad_id':zona.get('unidad_id',''),
            'trama':zona.get('trama',''),'color':zona.get('color',''),
            'sha256_estado_canonico':huella_proyecto,
        })
    if not fuente.empty:
        terreno = fuente.groupby('s_m',as_index=False)['cota_boca_m'].mean().sort_values('s_m')
        if proyecto.capas.get('terreno',True):
            entidad_terreno=linea(terreno[['s_m','cota_boca_m']].to_numpy(float).tolist(),'TERRENO')
            if entidad_terreno is not None:
                rgb(entidad_terreno,'0A2239')
            xdata(entidad_terreno,'terreno',{'sha256_estado_canonico':huella_proyecto})
        originales = unidades_originales if unidades_originales is not None else unidades
        colores_unidad = dict(zip(
            originales['unidad_id'].astype(str), originales['color'].astype(str)
        )) if originales is not None and not originales.empty else {}
        nombres_unidad = dict(zip(
            originales['unidad_id'].astype(str), originales['nombre'].astype(str)
        )) if originales is not None and not originales.empty else {}
        ancho_lito=max(float(terreno['s_m'].max()-terreno['s_m'].min())*.007,.55)
        for fila in sondeos.itertuples(index=False) if proyecto.capas.get('sondeos',True) else []:
            eje_sondeo=linea([(fila.s_m,fila.cota_boca_m),(fila.s_m,fila.cota_boca_m-fila.profundidad_m)],'SONDEOS')
            xdata(eje_sondeo,'sondeo',{
                'sondeo_id':fila.sondeo_id,'tipo_reconocimiento':getattr(fila,'tipo_reconocimiento','Sondeo'),'cota_boca_m':fila.cota_boca_m,
                'profundidad_m':fila.profundidad_m,'descripcion':getattr(fila,'descripcion',''),
                'sha256_estado_canonico':huella_proyecto,
            })
            boca=simbolo_reconocimiento('CALICATA' if getattr(fila,'tipo_reconocimiento','Sondeo')=='Calicata' else 'SONDEO',fila.s_m,fila.cota_boca_m,'SONDEOS')
            xdata(boca,'boca_sondeo',{'sondeo_id':fila.sondeo_id})
            rgb(texto(fila.sondeo_id, fila.s_m, fila.cota_boca_m+0.65, alineacion='BOTTOM_CENTER'),'0A2239')
            if intervalos is not None and not intervalos.empty:
                tramos=intervalos[intervalos['sondeo_id']==fila.sondeo_id].sort_values('desde_m')
                for tramo in tramos.itertuples(index=False):
                    techo=float(fila.cota_boca_m)-float(tramo.desde_m)
                    muro=float(fila.cota_boca_m)-float(tramo.hasta_m)
                    unidad_id=str(tramo.unidad_id)
                    capa_lito=nombre_capa('LITO',unidad_id)
                    rectangulo=[
                        (fila.s_m-ancho_lito,techo),(fila.s_m+ancho_lito,techo),
                        (fila.s_m+ancho_lito,muro),(fila.s_m-ancho_lito,muro),
                    ]
                    entidad = None
                    bordes = []
                    if proyecto.capas.get('lito_vertical',True):
                        bordes.extend(linea([rectangulo[a],rectangulo[b]], 'LITO_VERTICAL') for a,b in ((0,3),(1,2)))
                    if proyecto.capas.get('lito_horizontal',True):
                        bordes.extend(linea([rectangulo[a],rectangulo[b]], 'LITO_HORIZONTAL') for a,b in ((0,1),(3,2)))
                    entidad = next(iter(bordes),None)
                    color_hex=colores_unidad.get(unidad_id,'#C7CBD1').lstrip('#')
                    if proyecto.capas.get('lito_relleno',True) and proyecto.modo_sondeos in ('original','sin_relleno') and len(color_hex)==6:
                        try:
                            from ezdxf.colors import rgb2int
                            relleno=model.add_hatch(dxfattribs={'layer':asegurar_capa('LITO_RELLENO')})
                            relleno.set_solid_fill(color=8)
                            relleno.dxf.true_color=rgb2int(tuple(int(color_hex[i:i+2],16) for i in (0,2,4)) if proyecto.modo_sondeos == 'original' else (255,255,255))
                            relleno.paths.add_polyline_path(rectangulo, is_closed=True, flags=1)
                        except ValueError:
                            pass
                    if entidad is not None and len(color_hex)==6:
                        try:
                            from ezdxf.colors import rgb2int
                            for borde in bordes:
                                borde.dxf.true_color=rgb2int((255,255,255) if proyecto.modo_sondeos == 'original' else (68,81,94))
                        except ValueError:
                            pass
                    xdata(entidad,'intervalo_litologico',{
                        'sondeo_id':fila.sondeo_id,'desde_m':tramo.desde_m,'hasta_m':tramo.hasta_m,
                        'unidad_id':unidad_id,'nombre_unidad':nombres_unidad.get(unidad_id,''),
                        'descripcion':getattr(tramo,'descripcion',''),
                        'archivo':getattr(tramo,'archivo',''),'fila':getattr(tramo,'fila',''),
                        'sha256_estado_canonico':huella_proyecto,
                    })
                    if unidad_id and any(proyecto.capas.get(k,True) for k in ('lito_vertical','lito_horizontal','lito_relleno')):
                        etiqueta_ensayo(codigo_publico(unidad_id,nombres_unidad), float(fila.s_m), (techo+muro)/2, max(.10,tam_general*.70), capa_lito, lado=-1, separacion=ancho_lito+tam_general*.3)
        if dpsh is not None and not dpsh.empty and proyecto.capas.get('penetracion',True):
            escala_efectiva, sentidos = distribucion_curvas(dpsh,lecturas_dpsh,escala_dpsh,sondeos,rango_pk or
                    (float(terreno['s_m'].min()),float(terreno['s_m'].max())))
            for ensayo in dpsh.itertuples(index=False):
                profundidad=float(ensayo.profundidad_m)
                eje_penetro=linea([(ensayo.s_m,ensayo.cota_inicio_m),
                                   (ensayo.s_m,ensayo.cota_inicio_m-profundidad)],'DPSH')
                if eje_penetro is not None:
                    rgb(eje_penetro,'E45658')
                    eje_penetro.dxf.linetype = 'DOT'
                    eje_penetro.dxf.ltscale = max(.01, extension/100.)
                xdata(eje_penetro,'penetracion',{
                    'ensayo_id':ensayo.ensayo_id,'cota_inicio_m':ensayo.cota_inicio_m,
                    'profundidad_m':ensayo.profundidad_m,'fecha':getattr(ensayo,'fecha',''),
                    'tipo_ensayo':getattr(ensayo,'tipo_ensayo',''),
                    'sha256_estado_canonico':huella_proyecto,
                })
                inicio_penetro=simbolo_reconocimiento('PENETROMETRO',ensayo.s_m,ensayo.cota_inicio_m,'DPSH')
                xdata(inicio_penetro,'inicio_penetracion',{'ensayo_id':ensayo.ensayo_id})
                if lecturas_dpsh is not None and not lecturas_dpsh.empty:
                    lecturas = lecturas_dpsh[lecturas_dpsh['ensayo_id']==ensayo.ensayo_id]
                    tramos=separar_tramos_contiguos(lecturas)
                    if tramos:
                        primera=tramos[0].iloc[0]
                        z0=float(ensayo.cota_inicio_m)-float(primera.profundidad_m)
                        guia=linea([(ensayo.s_m,z0),(ensayo.s_m+float(primera.n20)*escala_efectiva,z0)],'DPSH')
                        rgb(guia,'E45658')
                        guia.dxf.linetype='DOT'
                    for tramo in tramos:
                        puntos_curva=[
                            (ensayo.s_m+sentidos.get(str(ensayo.ensayo_id),1)*float(v)*escala_efectiva,
                             ensayo.cota_inicio_m-float(depth))
                            for depth,v in zip(tramo['profundidad_m'],tramo['n20'])
                        ]
                        curva=(linea(puntos_curva,'DPSH') if len(puntos_curva)>1 else
                               model.add_point(puntos_curva[0],dxfattribs={'layer':'DPSH'}))
                        rgb(curva,'E45658')
                        xdata(curva,'lecturas_penetracion',{
                            'ensayo_id':ensayo.ensayo_id,
                            'profundidad_m':tramo['profundidad_m'].tolist(),
                            'n20':tramo['n20'].tolist(),
                            'estado':tramo['estado'].tolist() if 'estado' in tramo else [],
                            'observaciones':tramo['observaciones'].tolist() if 'observaciones' in tramo else [],
                            'escala_m_golpe':escala_efectiva,
                            'sentido':sentidos.get(str(ensayo.ensayo_id),1),
                        })
                rgb(texto(ensayo.ensayo_id, ensayo.s_m, ensayo.cota_inicio_m+0.65, alineacion='BOTTOM_CENTER'),'B6383B')
        if proyecto.capas.get('penetracion',True) and proyecto.capas.get('escalas_penetracion',True):
            for r in escalas_individuales(dpsh,lecturas_dpsh,escala_dpsh,rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max())),sondeos):
                rgb(linea([(r['pk'],r['fondo']),(r['pk'],r['y'])],'ESCALAS_DPSH'),'E45658')
                e=linea([(r['pk'],r['y']),(r['extremo'],r['y'])],'ESCALAS_DPSH')
                rgb(e,'E45658')
                xdata(e,'escala_individual_dpsh',{'ensayo_id':r['ensayo_id'],'pk_m':r['pk'],'escala_m_golpe':escala_dpsh})
                h=min(tam_guitarra,max(.06,(r['y']-r['titulo_y'])*.35))
                for m in r['marcas']:
                    rgb(linea([(m['x'],r['y']-r['tick']),(m['x'],r['y']+r['tick'])],'ESCALAS_DPSH'),'E45658')
                    rgb(texto(str(m['n20']),m['x'],r['etiqueta_y'],h,'ESCALAS_DPSH','MIDDLE_CENTER'),'B6383B')
                rgb(texto(r['ensayo_id']+' · N20 (golpes)',(r['pk']+r['extremo'])/2,r['titulo_y'],h,'ESCALAS_DPSH','MIDDLE_CENTER'),'B6383B')
        for e in elementos or []:
            capa = asegurar_capa(e["capa"])
            puntos = e["puntos"]
            entidad = linea(puntos,capa) if len(puntos)>1 else model.add_circle(puntos[0], radius=max(.08,tam_general*.25), dxfattribs={"layer":capa})
            rgb(entidad,e["color"].lstrip("#"))
            if len(puntos)>1 and e["trazo"]=="dash":
                entidad.dxf.linetype = "DASHED"
                entidad.dxf.ltscale = max(.01,extension/100.)
            xdata(entidad,"elemento_auxiliar",{k:v for k,v in e.items() if k!="puntos"})
            rgb(etiqueta_ensayo(e["nombre"],*puntos[0],tam_ensayo,capa),e["color"].lstrip("#"))
        if rango_pk is None:
            rango_pk=(float(terreno['s_m'].min()),float(terreno['s_m'].max()))
        paso = paso_impreso(rango_pk,proyecto.guitarra_paso_m,ancho_papel*.72,proyecto.texto_guitarra_pt)
        guitarra=preparar_guitarra(sondeos,dpsh if dpsh is not None else pd.DataFrame(),
                   rango_pk,paso,terreno_puntos=terreno_puntos)
        inicio,fin=guitarra['limites']
        cotas_fondo = [float(terreno['cota_boca_m'].min())]
        if not sondeos.empty:
            cotas_fondo.append(float((sondeos['cota_boca_m']-sondeos['profundidad_m']).min()))
        if dpsh is not None and not dpsh.empty:
            cotas_fondo.append(float((dpsh['cota_inicio_m']-dpsh['profundidad_m']).min()))
        cotas_fondo.extend(float(p[1]) for zona in (zonas or []) for p in zona.get('coordenadas',[]))
        cotas_fondo.extend(p[1] for e in elementos or [] for p in e['puntos'])
    # Las anotaciones de ensayo son texto CAD real, en capas independientes.
    if sondeos is not None and not sondeos.empty:
        ubicaciones={str(x.sondeo_id):(float(x.s_m),float(x.cota_boca_m)) for x in sondeos.itertuples(index=False)}
        alto=tam_ensayo
        if spt is not None and len(spt) and proyecto.capas.get('spt',True):
            for r in spt.itertuples(index=False):
                if r.sondeo_id in ubicaciones:
                    x,z=ubicaciones[r.sondeo_id]
                    cota_spt = z-float(r.profundidad_m)
                    marca_spt = linea([(x-alto*.45,cota_spt),(x+alto*.45,cota_spt)],'SPT')
                    rgb(marca_spt,'365E9C')
                    entidad=etiqueta_ensayo('SPT '+str(r.secuencia),x,cota_spt,alto,'SPT')
                    rgb(entidad,'365E9C')
                    xdata(entidad,'spt',{**r._asdict(),'sha256_estado_canonico':huella_proyecto})
        if muestras is not None and len(muestras) and proyecto.capas.get('muestras',False):
            for r in muestras.itertuples(index=False):
                if r.reconocimiento in ubicaciones:
                    x,z=ubicaciones[r.reconocimiento]
                    entidad=etiqueta_ensayo(str(r.tipo)+' '+texto_unidad(r.unidad_geotecnica,nombres_unidad),x,z-float(r.profundidad_m),alto,'MUESTRAS',lado=-1)
                    xdata(entidad,'muestra',{**r._asdict(),'sha256_estado_canonico':huella_proyecto})
        if laboratorio is not None and len(laboratorio) and proyecto.capas.get('laboratorio',False):
            for r in laboratorio.itertuples(index=False):
                if r.reconocimiento not in ubicaciones: continue
                x,z=ubicaciones[r.reconocimiento]
                from perfil_geologico.calculos.laboratorio import texto_laboratorio
                seleccion = proyecto.campos_laboratorio
                if r.tipo == 'SPT' and not texto_laboratorio(r, [k for k in seleccion if k not in ('unidad_geotecnica','uscs')]):
                    continue
                contenido=texto_laboratorio(r, seleccion)
                if not contenido: continue
                entidad=etiqueta_ensayo(contenido,x,z-float(r.profundidad_m),alto,'LABORATORIO')
                rgb(entidad,'6A5B4B')
                xdata(entidad,'laboratorio',{**r._asdict(),'sha256_estado_canonico':huella_proyecto})
    if not fuente.empty:
        # Guitarra DESPUES de colocar las anotaciones. Su parte superior queda
        # bajo toda la geometria y todas las cajas de rotulos.
        if proyecto.capas.get('guitarra',True):
            from ezdxf import bbox
            caja_previa=bbox.extents(model,fast=True)
            limites_inferiores=cotas_fondo+[b[2]-b[3] for b in cajas_texto]
            if caja_previa.has_data: limites_inferiores.append(float(caja_previa.extmin.y))
            base=min(limites_inferiores)-max(4*tam_general,extension*.035,.5)
            mm_modelo=tam_guitarra/(proyecto.texto_guitarra_pt*PT_MM)
            ancho_util=max(35.,(fin-inicio)/mm_modelo)
            mm_modelo=(fin-inicio)/ancho_util
            tam_guitarra=mm_modelo*proyecto.texto_guitarra_pt*PT_MM
            composicion=guitarra_compuesta(guitarra,ancho_util,proyecto.texto_guitarra_pt)
            # La altura de las filas es independiente de la escala horizontal
            # del perfil: en CAD necesita mas aire para que los textos se lean.
            alto_filas=mm_modelo*1.6
            tam_rotulo=tam_guitarra*.8
            for fila in composicion['filas']:
                superior=base-fila['y']*alto_filas
                inferior=superior-fila['alto']*alto_filas
                linea([(inicio,superior),(fin,superior)],'GUITARRA')
                texto(fila['nombre'],inicio-mm_modelo, (superior+inferior)/2,tam_rotulo,'GUITARRA','MIDDLE_RIGHT')
                for r in fila['rotulos']:
                    xx=inicio+r['x']*mm_modelo
                    yy=base-r['y']*alto_filas
                    entidad=texto(r['texto'],xx,yy,tam_rotulo,'GUITARRA','MIDDLE_CENTER')
                    xdata(entidad,'rotulo_guitarra',{'pk_m':r['pk'],'fila':fila['nombre']})
                    if abs(xx-r['pk'])>1e-8:
                        linea([(r['pk'],superior),(xx,yy+tam_rotulo*.6)],'GUITARRA')
            abajo=base-composicion['alto']*alto_filas
            linea([(inicio,abajo),(fin,abajo)],'GUITARRA')
            for pk in (inicio,fin):
                linea([(pk,base),(pk,abajo)],'GUITARRA')
        import math
        # Ejes y rótulos auxiliares: nunca transforman los puntos geológicos.
        izquierda, derecha = map(float, rango_pk)
        fondo = min(cotas_fondo)
        techo = max(float(terreno['cota_boca_m'].max()),
                    float(dpsh['cota_inicio_m'].max()) if dpsh is not None and not dpsh.empty else -math.inf)
        techo = max([techo]+[p[1] for e in elementos or [] for p in e['puntos']])
        paso_z = escala_barra(max(techo-fondo, .5))
        z0 = math.floor(fondo/paso_z)*paso_z
        z1 = math.ceil(techo/paso_z)*paso_z
        x_eje = izquierda - max(tam_general*2, extension*.018)
        linea([(x_eje,z0),(x_eje,z1)],'EJES')
        linea([(izquierda,fondo),(derecha,fondo)],'EJES')
        texto('COTA (m)',x_eje,z1+tam_general*.6,tam_general,'EJES','BOTTOM_RIGHT')
        for k in range(int(round((z1-z0)/paso_z))+1):
            z = z0+k*paso_z
            linea([(x_eje-tam_general*.35,z),(x_eje+tam_general*.35,z)],'EJES')
            texto(f'{z:.2f}'.rstrip('0').rstrip('.'),x_eje-tam_general*.6,z,tam_guitarra,'EJES','MIDDLE_RIGHT')
            if opciones['cuadricula'] and fondo <= z <= techo:
                e = linea([(izquierda,z),(derecha,z)],'CUADRICULA')
                rgb(e,'A7B3BF')
                e.transparency = .60
        for marca in guitarra['marcas']:
            pk = float(marca['pk_m'])
            linea([(pk,fondo),(pk,fondo-tam_general*.45)],'EJES')
            if not proyecto.capas.get('guitarra',True):
                texto(f'{pk:g}',pk,fondo-tam_general*.75,tam_guitarra,'EJES','TOP_CENTER')
            if opciones['cuadricula']:
                e = linea([(pk,fondo),(pk,techo)],'CUADRICULA')
                rgb(e,'A7B3BF')
                e.transparency = .60
        if opciones['cajetin']:
            titulo = texto('PERFIL GEOLÓGICO-GEOTÉCNICO',izquierda,z1+tam_general*5.0,tam_general*1.7,'CAJETIN')
            rgb(titulo,'005EB8')
            texto(f'PK {izquierda:g} - {derecha:g} m | Plano {opciones["plano"]} | Rev. {opciones["revision"]}',
                  izquierda,z1+tam_general*3.0,tam_general,'CAJETIN')
        if opciones['escala_grafica']:
            metros = escala_barra(derecha-izquierda)
            if metros > 0:
                x,y = izquierda,z1+tam_general*1.8
                linea([(x,y),(x+metros,y)],'ESCALA_GRAFICA')
                for i in range(3):
                    xx = x+metros*i/2
                    linea([(xx,y-tam_general*.2),(xx,y+tam_general*.2)],'ESCALA_GRAFICA')
                    texto(f'{metros*i/2:g}'+(' m' if i==2 else ''),xx,y+tam_general*.35,tam_guitarra,'ESCALA_GRAFICA','BOTTOM_CENTER')
        # Etiquetas interiores solo si hay espacio libre y la geometría las contiene.
        if proyecto.capas.get('rellenos',True):
            from shapely.geometry import Polygon, box
            nombres_rotulos=dict(zip(unidades['unidad_id'].astype(str),unidades['nombre'].astype(str))) if unidades is not None and not unidades.empty else {}
            for zona in zonas or []:
                uid = str(zona.get('unidad_id') or '')
                if not uid or len(zona.get('coordenadas',[])) < 3:
                    continue
                pol = Polygon(zona['coordenadas'], holes=zona.get('huecos',[]))
                if not pol.is_valid or pol.is_empty:
                    continue
                p = pol.representative_point()
                t = tam_general*1.1
                rotulo=codigo_publico(uid,nombres_rotulos)
                w = len(rotulo)*t*.55
                rect = box(p.x-w,p.y-t,p.x+w,p.y+t)
                if pol.covers(rect) and not any(rect.bounds[0]<b[1] and rect.bounds[2]>b[0] and abs(p.y-b[2])<t+b[3] for b in cajas_texto) and not any(abs(p.x-float(f.s_m))<w+ancho_lito for f in sondeos.itertuples(index=False)):
                    rgb(texto(rotulo,p.x,p.y,t,'ROTULOS_UG','MIDDLE_CENTER'),'344054')
        punto_meta=model.add_point((float(terreno['s_m'].min()),float(terreno['cota_boca_m'].min())),
                                   dxfattribs={'layer':'METADATOS'})
        xdata(punto_meta,'proyecto',{
            'nombre':proyecto.nombre,'localizacion':proyecto.localizacion,'autor':proyecto.autor,
            'sistema_referencia':proyecto.sistema_referencia,
            'escala_horizontal':proyecto.escala_horizontal,'escala_vertical':proyecto.escala_vertical,
            'exageracion_vertical':proyecto.exageracion_vertical,
            'sha256_estado_canonico':huella_proyecto,
        })
        if opciones['leyenda'] and proyecto.capas.get('rellenos', True) and zonas:
            nombres = dict(zip(unidades['unidad_id'].astype(str), unidades['nombre'].astype(str))) if unidades is not None and not unidades.empty else {}
            mostradas = set()
            extremo = max([limite_grafico_dpsh(dpsh,lecturas_dpsh,escala_dpsh,rango_pk) if proyecto.capas.get('penetracion',True) else derecha, float(terreno['s_m'].max()), *[b[1] for b in cajas_texto], *[float(p[0]) for zona in zonas for p in zona.get('coordenadas',[])]])
            x_leyenda = extremo + max(extension * .04, 1.0)
            y_leyenda = float(terreno['cota_boca_m'].max())
            alto_muestra = max(tam_general * 1.5, .3)
            ancho_muestra = alto_muestra * 2
            rgb(texto('UNIDADES GEOTÉCNICAS INTERPRETADAS', x_leyenda, y_leyenda + alto_muestra, tam_general, 'LEYENDA'),'005EB8')
            for zona in zonas:
                unidad = str(zona.get('unidad_id') or '')
                if not unidad or unidad in mostradas or len(zona.get('coordenadas',[])) < 3:
                    continue
                mostradas.add(unidad)
                y = y_leyenda - (len(mostradas) - 1) * alto_muestra * 2
                rect = [(x_leyenda,y), (x_leyenda+ancho_muestra,y),
                        (x_leyenda+ancho_muestra,y-alto_muestra), (x_leyenda,y-alto_muestra)]
                linea(rect, 'LEYENDA', cerrado=True)
                try:
                    from ezdxf.colors import rgb2int
                    color_hex = str(zona.get('color', '#B7BEC8')).lstrip('#')
                    relleno = model.add_hatch(dxfattribs={'layer':'LEYENDA'})
                    relleno.set_solid_fill(color=8)
                    relleno.paths.add_polyline_path(rect, is_closed=True, flags=1)
                    try:
                        if len(color_hex) == 6:
                            rgb(relleno,color_hex)
                    except ValueError:
                        pass
                    relleno.transparency = .42
                    xdata(relleno, 'leyenda_unidad', {'unidad_id':unidad, 'color':zona.get('color',''), 'trama':zona.get('trama','')})
                    patron = str(zona.get('trama', 'sin_trama'))
                    if patron in patrones:
                        tramado = model.add_hatch(color=7, dxfattribs={'layer':'LEYENDA'})
                        angulo = angulos_trama.get(patron,0)
                        try:
                            tramado.set_pattern_fill(patrones[patron], scale=escala_trama, angle=angulo)
                        except ValueError:
                            tramado.set_pattern_fill('ANSI31', scale=escala_trama)
                        tramado.paths.add_polyline_path(rect, is_closed=True, flags=1)
                except (ValueError, IndexError):
                    pass
                texto(unidad_publica(unidad,nombres), x_leyenda+ancho_muestra+tam_general,
                      y-alto_muestra*.75, tam_general, 'LEYENDA')
        if opciones['leyenda']:
            x = max([limite_grafico_dpsh(dpsh,lecturas_dpsh,escala_dpsh,rango_pk) if proyecto.capas.get('penetracion',True) else derecha,derecha,*[b[1] for b in cajas_texto],*[float(p[0]) for zona in (zonas or []) for p in zona.get('coordenadas',[])]])+max(extension*.04,1.)
            y = techo - (len(mostradas)*alto_muestra*2 if proyecto.capas.get('rellenos',True) and zonas else 0) - tam_general*3
            rgb(texto('SIMBOLOGÍA Y REFERENCIAS',x,y,tam_general,'SIMBOLOGIA'),'005EB8')
            evidencias={c.evidencia for c in contactos if c.visible} if proyecto.capas.get('contactos',True) else set()
            filas = [('Superficie del terreno','Continuous')] if proyecto.capas.get('terreno',True) else []
            filas += [(rotulo,tipo) for evidencia,rotulo,tipo in (
                ('observado','Contacto observado','Continuous'),('interpretado','Contacto interpretado','DASHED'),
                ('proyectado','Contacto proyectado','DOT')) if evidencia in evidencias]
            for i,(rotulo,tipo) in enumerate(filas,1):
                yy = y-i*tam_general*1.8
                e = linea([(x,yy),(x+tam_general*3,yy)],'SIMBOLOGIA')
                e.dxf.linetype = tipo
                if rotulo=='Superficie del terreno': rgb(e,'0A2239')
                e.dxf.ltscale = max(.01,extension/100.)
                texto(rotulo,x+tam_general*4,yy,tam_guitarra,'SIMBOLOGIA','MIDDLE_LEFT')
            yy = y-(len(filas)+1)*tam_general*1.8
            if spt is not None and not spt.empty and proyecto.capas.get('spt',True):
                texto('SPT R: rechazo registrado; no equivale a N=0.',x,yy,tam_guitarra,'SIMBOLOGIA')
                yy-=tam_general*1.8
            simbolos = []
            if proyecto.capas.get('sondeos',True) and not sondeos.empty:
                tipos = {getattr(r,'tipo_reconocimiento','Sondeo') for r in sondeos.itertuples(index=False)}
                if 'Sondeo' in tipos: simbolos.append(('SONDEO','Sondeo'))
                if 'Calicata' in tipos: simbolos.append(('CALICATA','Calicata'))
            if proyecto.capas.get('penetracion',True) and dpsh is not None and not dpsh.empty:
                simbolos.append(('PENETROMETRO','Penetración dinámica'))
            for tipo,rotulo_simbolo in simbolos:
                simbolo_reconocimiento(tipo,x+tam_general,yy,'SIMBOLOGIA')
                texto(rotulo_simbolo,x+tam_general*4,yy,tam_guitarra,'SIMBOLOGIA','MIDDLE_LEFT')
                yy-=tam_general*1.8
            for elemento in elementos or []:
                texto(str(elemento['tipo'])+' · '+str(elemento['nombre']),x,yy,tam_guitarra,'SIMBOLOGIA')
                yy-=tam_general*1.8
    if not fuente.empty:
        from ezdxf import bbox
        caja = bbox.extents(model, fast=True)
        if caja.has_data:
            xmin, ymin = float(caja.extmin.x), float(caja.extmin.y)
            xmax, ymax = float(caja.extmax.x), float(caja.extmax.y)
            ancho, alto = dimensiones_papel(opciones)
            modo_encaje=opciones["modo_encaje"] if opciones["escalas_independientes"] else "ajustar"
            def factor_encaje(a,b):
                reserva=altura_cajetin(a,proyecto,opciones)+8 if opciones["cajetin"] else 12
                sx,sy=1000/proyecto.escala_horizontal,1000/proyecto.escala_vertical
                return min(1.,(a-24)*.90/max((xmax-xmin)*sx,1e-9),
                           (b-24-reserva)*.90/max((ymax-ymin)*sy,1e-9))
            if modo_encaje=="papel_auto":
                for formato in ("A4","A3","A2","A1","A0"):
                    a,b=dimensiones_papel({**opciones,"papel":formato})
                    if factor_encaje(a,b)>=1.-1e-9:
                        ancho,alto=a,b
                        opciones["papel"]=formato
                        break
                else:
                    raise ValueError("El perfil no cabe en A0 a las escalas fijas solicitadas. Cambie escalas o intervalo PK.")
            if modo_encaje=="escala_fija" and factor_encaje(ancho,alto)<1.-1e-9:
                raise ValueError("El perfil no cabe en el papel elegido a las escalas H/V fijas. Cambie el formato, las escalas o el intervalo PK.")
            papel = doc.layouts.new("GeoPerfil")
            papel.page_setup(size=(ancho, alto), margins=(10,10,10,10), units="mm", scale=(1,1))
            # Vista ajustada al papel: el modelo permanece en metros y sin deformación.
            cajetin_h = altura_cajetin(ancho,proyecto,opciones)+8 if opciones["cajetin"] else 12
            vw, vh = ancho-24, alto-24-cajetin_h
            if vw<30 or vh<25:
                raise ValueError("El cajetin no deja espacio suficiente para el perfil. Amplie el formato.")
            altura_vista = max(ymax-ymin, (xmax-xmin)*vh/vw, 1e-3)*1.12
            # Ventana isotrópica: denominador real del dibujo en papel = 1000*m/mm.
            if not opciones['escalas_independientes']:
                ventana = papel.add_viewport(center=(ancho/2, 12+cajetin_h+vh/2),
                size=(vw,vh), view_center_point=((xmin+xmax)/2,(ymin+ymax)/2),
                view_height=altura_vista, dxfattribs={"layer":"VENTANA_GRAFICA"})
                ventana.dxf.flags |= 16384  # bloqueo de escala de la ventana
            escala_real = 1000*altura_vista/vh
            escala_h = escala_v = escala_real
            if opciones["escalas_independientes"]:
                # Copia gráfica en papel: el modelo original conserva metros reales.
                sx, sy = 1000/proyecto.escala_horizontal, 1000/proyecto.escala_vertical
                ajuste = min(1., vw*.90/max((xmax-xmin)*sx,1e-9), vh*.90/max((ymax-ymin)*sy,1e-9))
                if modo_encaje in ("escala_fija","papel_auto"):
                    ajuste=1.
                sx *= ajuste; sy *= ajuste
                bloque = doc.blocks.new("GP_PRESENTACION")
                for entidad in model:
                    bloque.add_entity(entidad.copy())
                papel.add_blockref(bloque.name,(ancho/2-(xmin+xmax)/2*sx,12+cajetin_h+vh/2-(ymin+ymax)/2*sy),
                    dxfattribs={"xscale":sx,"yscale":sy,"zscale":1.})
                escala_h, escala_v = 1000/sx, 1000/sy
            doc.set_modelspace_vport(height=max(ymax-ymin, (xmax-xmin)*.6,1.)*1.2, center=((xmin+xmax)/2,(ymin+ymax)/2))
            papel.add_lwpolyline([(10,10),(ancho-10,10),(ancho-10,alto-10),(10,alto-10)],close=True,
                                 dxfattribs={"layer":"CAJETIN"})
            def rotulo(valor, x, y, h=2.5):
                return papel.add_text(str(valor).replace("\\n"," ")[:180],
                    dxfattribs={"height":h,"layer":"CAJETIN","insert":(x,y)})
            if opciones["cajetin"]:
                from perfil_geologico.calculos.logo import logo_oficial, dibujar_logo_cad
                logo=logo_oficial()
                bloque_cajetin = doc.blocks.new("GP_CAJETIN")
                estilo = {"layer":"CAJETIN"}
                valores = {}
                celdas = celdas_cajetin(proyecto,opciones,ancho,escala_h,escala_v)
                h = altura_cajetin(ancho,proyecto,opciones)
                bloque_cajetin.add_lwpolyline([(0,0),(ancho-20,0),(ancho-20,h),(0,h)],close=True,dxfattribs=estilo)
                for c in celdas:
                    x = c["x"]
                    if x>0:
                        bloque_cajetin.add_line((x,0),(x,h),dxfattribs=estilo)
                    bloque_cajetin.add_text(c["titulo"],dxfattribs={**estilo,"height":c["titulo_h"],"insert":(x+1,h-c["titulo_h"]-1)})
                    if logo and c['tag']=='CONSULTORA':
                        dibujar_logo_cad(bloque_cajetin,logo,(x+1,2,c['ancho']-2,h-7),estilo)
                        continue
                    for i,valor in enumerate(c["lineas"]):
                        tag = c["tag"]+"_"+str(i+1)
                        yy = c["valor_y"]-i*c["valor_h"]*c["paso_linea"]
                        bloque_cajetin.add_attdef(tag,insert=(x+1,yy),height=c["valor_h"],dxfattribs=estilo)
                        valores[tag]=valor
                papel.add_blockref("GP_CAJETIN",(10,10),dxfattribs=estilo).add_auto_attribs(valores)
            if opciones["escala_grafica"]:
                metros = escala_barra(vw*escala_h/1000)
                longitud = metros*1000/escala_h
                x, y = ancho-18-longitud, (10+altura_cajetin(ancho,proyecto,opciones)+3 if opciones["cajetin"] else 14)
                papel.add_line((x,y),(x+longitud,y),dxfattribs={"layer":"ESCALA_GRAFICA"})
                for xx in (x,x+longitud):
                    papel.add_line((xx,y-1),(xx,y+1),dxfattribs={"layer":"ESCALA_GRAFICA"})
                rotulo(f"{metros:g} m",x,y+2)
                # Referencias de contraste fisico, fuera de la ventana.
                # 20 mm de papel equivalen a 20*denominador/1000 metros.
                if ancho>=150:
                    for eje,denom,xx in (('H',escala_h,14.),('V',escala_v,66.)):
                        barra=papel.add_line((xx,y),(xx+20.,y),dxfattribs={"layer":"ESCALA_GRAFICA"})
                        xdata(barra,'calibracion_papel',{'eje':eje,'longitud_mm':20.,'equivalente_m':20.*denom/1000})
                        rotulo(f'{eje}: {20.*denom/1000:.3g} m / 20 mm',xx,y+2,1.8)
    # HATCH de zonas al fondo; contornos, contactos y etiquetas siempre encima.
    def prioridad_dibujo(e):
        capa = e.dxf.layer
        if e.dxftype() == 'HATCH':
            if capa == 'TRAMAS' or capa.startswith('UG_'): return 0
            if capa.startswith('LITO_'): return 3
            if capa == 'LEYENDA': return 3
        if capa == 'CUADRICULA': return 1
        if capa.startswith(('ZONA_','UG_')): return 2
        return 4
    entidades = list(model)
    orden = sorted(entidades, key=prioridad_dibujo)
    handles = sorted((e.dxf.handle for e in entidades), key=lambda h:int(h,16))
    model.set_redraw_order([(e.dxf.handle,h) for e,h in zip(orden,handles)])
    out=StringIO()
    doc.write(out)
    return out.getvalue().encode('utf-8')


def _figura_perfil_documento(
    proyecto: Proyecto,
    sondeos_proyectados: pd.DataFrame,
    intervalos: pd.DataFrame,
    unidades: pd.DataFrame,
    contactos: list[Contacto],
    dpsh_proyectados: pd.DataFrame,
    lecturas_dpsh: pd.DataFrame,
    escala_dpsh: float,
    zonas: list[dict] | None = None,
    rango_pk: tuple[float, float] | None = None,
    formato: str = 'pdf',
    terreno_puntos: pd.DataFrame | None = None,
    spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None,
    laboratorio: pd.DataFrame | None = None,
    huella_proyecto: str = "",
    unidades_originales: pd.DataFrame | None = None,
    elementos: list[dict] | None = None,
    control_grafico: dict | None = None,
    pdf_paginas=None,
    escala_papel: tuple[float,float] | None = None,
    destino_cad=None,
) -> bytes:
    """Composicion unica Matplotlib para PDF, PNG y SVG."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch, Rectangle
    from matplotlib.path import Path

    opciones = opciones_exportacion(proyecto.exportacion)
    ancho_mm, alto_mm = dimensiones_papel(opciones)
    if ancho_mm * alto_mm * (opciones['dpi']/25.4)**2 > 80_000_000 and formato == 'png':
        raise ValueError('La resolución y el papel superan 80 megapíxeles. Reduzca DPI o formato.')
    fig = plt.figure(figsize=(ancho_mm/25.4, alto_mm/25.4))
    ax = fig.add_axes([.1,.2,.7,.65])
    ax_g = fig.add_axes([.1,.1,.7,.1],sharex=ax)
    ax_g.set_axis_off()
    originales = unidades_originales if unidades_originales is not None else unidades
    colores = dict(zip(originales["unidad_id"].astype(str), originales["color"].astype(str)))
    nombres = dict(zip(unidades["unidad_id"].astype(str), unidades["nombre"].astype(str)))
    orden_unidades = dict(zip(unidades["unidad_id"].astype(str), unidades["orden"].astype(float)))
    sondeos_orden = sondeos_proyectados.sort_values("s_m")
    fuente_terreno = terreno_puntos if terreno_puntos is not None and not terreno_puntos.empty else sondeos_orden
    terreno = fuente_terreno.groupby("s_m", as_index=False)["cota_boca_m"].mean().sort_values("s_m")
    estaciones = np.linspace(float(terreno["s_m"].min()), float(terreno["s_m"].max()), 501)
    superficie = np.interp(estaciones, terreno["s_m"], terreno["cota_boca_m"])
    fondos = [float(terreno['cota_boca_m'].min())]
    if not sondeos_proyectados.empty:
        fondos.append(float((sondeos_proyectados['cota_boca_m'] - sondeos_proyectados['profundidad_m']).min()))
    if not dpsh_proyectados.empty:
        fondos.append(float((dpsh_proyectados['cota_inicio_m'] - dpsh_proyectados['profundidad_m']).min()))
    fondos.extend(p[1] for e in elementos or [] for p in e['puntos'])
    fondo = min(fondos) - 2.0
    contactos_orden = sorted(contactos, key=lambda c: orden_unidades.get(c.unidad_inferior, 1e9))
    zonas = zonas or []
    if zonas and proyecto.capas.get('rellenos',True):
        tramas = {
            "sin_trama": None, "horizontal": "---", "vertical": "|||", "diagonal_45": "///",
            "diagonal_135": "\\\\\\", "cruzada": "xxx", "puntos": "...", "grava": "OO", "roca": "++",
        }
        unidades_mostradas: set[str] = set()
        for zona in sorted(zonas, key=lambda item: float(item.get("area_m2", 0.0)), reverse=True):
            coordenadas = zona.get("coordenadas", [])
            if len(coordenadas) < 3:
                continue
            unidad = str(zona.get("unidad_id", ""))
            etiqueta = unidad_publica(unidad,nombres) if unidad else "Sin asignar"
            vertices_path = []
            codigos_path = []
            for indice_anillo, anillo in enumerate([coordenadas, *zona.get("huecos", [])]):
                if len(anillo) < 3:
                    continue
                vertices_anillo = [tuple(p) for p in anillo]
                area_orientada = sum(
                    a[0] * b[1] - b[0] * a[1]
                    for a, b in zip(vertices_anillo, vertices_anillo[1:] + vertices_anillo[:1])
                )
                # El relleno no-cero de Matplotlib exige orientar los huecos
                # al contrario de su contorno exterior.
                if (indice_anillo == 0 and area_orientada < 0) or (indice_anillo > 0 and area_orientada > 0):
                    vertices_anillo.reverse()
                vertices_path.extend(vertices_anillo + [vertices_anillo[0]])
                codigos_path.extend([Path.MOVETO] + [Path.LINETO] * (len(vertices_anillo) - 1) + [Path.CLOSEPOLY])
            parche = PathPatch(
                Path(vertices_path, codigos_path), facecolor=zona.get("color", "#D9DDE2"),
                alpha=0.48, edgecolor="#667281", linewidth=0.4,
                hatch=tramas.get(zona.get("trama", "sin_trama")),
                label=etiqueta if unidad not in unidades_mostradas else None, zorder=1,
            )
            # Evita rellenar huecos interiores (regla par-impar).
            if hasattr(parche, 'set_fillrule'):
                parche.set_fillrule('evenodd')
            ax.add_patch(parche)
            unidades_mostradas.add(unidad)
    # Sin zonas topologicas clasificadas no se infieren rellenos desde contactos.
    # El terreno observado debe dibujarse incluso si no hay zonas interpretadas.
    if proyecto.capas.get('terreno',True):
        ax.plot(terreno['s_m'].to_numpy(float),terreno['cota_boca_m'].to_numpy(float),
            color='#0A2239',linewidth=1.7,
            zorder=5,label='Superficie del terreno')
    ancho_sondeo = max(float(terreno['s_m'].max()-terreno['s_m'].min()) * .007, .55)
    for sondeo in sondeos_proyectados.itertuples(index=False) if proyecto.capas.get('sondeos',True) else []:
        grupo = intervalos[intervalos["sondeo_id"] == sondeo.sondeo_id]
        for tramo in grupo.itertuples(index=False):
            techo = sondeo.cota_boca_m - tramo.desde_m
            muro = sondeo.cota_boca_m - tramo.hasta_m
            ax.add_patch(Rectangle((sondeo.s_m - ancho_sondeo, muro), 2 * ancho_sondeo, techo - muro,
                                   facecolor=colores.get(str(tramo.unidad_id), "#cccccc") if proyecto.modo_sondeos == "original" else ("white" if proyecto.modo_sondeos == "sin_relleno" else "none"),
                                   edgecolor="none", linewidth=0, zorder=4))
            if not proyecto.capas.get('lito_relleno',True):
                ax.patches[-1].set_facecolor('none')
            color_borde = "white" if proyecto.modo_sondeos == "original" else "#44515e"
            if proyecto.capas.get('lito_vertical',True):
                for x in (sondeo.s_m-ancho_sondeo,sondeo.s_m+ancho_sondeo):
                    ax.plot([x,x],[muro,techo],color=color_borde,linewidth=.4,zorder=5)
            if proyecto.capas.get('lito_horizontal',True):
                for y in (muro,techo):
                    ax.plot([sondeo.s_m-ancho_sondeo,sondeo.s_m+ancho_sondeo],[y,y],color=color_borde,linewidth=.4,zorder=5)
        if proyecto.capas.get('lito_horizontal',True):
            ax.plot([sondeo.s_m - ancho_sondeo, sondeo.s_m + ancho_sondeo],
                    [sondeo.cota_boca_m, sondeo.cota_boca_m],color='#0A2239',linewidth=1.3,zorder=6)
        ax.plot([sondeo.s_m],[sondeo.cota_boca_m],marker='s' if getattr(sondeo,'tipo_reconocimiento','Sondeo')=='Calicata' else 'o',
                markersize=4,markerfacecolor='white',markeredgecolor='#0A2239',zorder=7)
        ax.text(sondeo.s_m, sondeo.cota_boca_m + 0.8, sondeo.sondeo_id,
                ha="center", va="bottom", fontsize=proyecto.texto_general_pt, fontweight="bold")
    for contacto in contactos_orden if proyecto.capas.get('contactos',True) else []:
        if not contacto.visible:
            continue
        estilo = {"observado": "-", "proyectado": ":", "interpretado": "--"}.get(
            contacto.evidencia, "-"
        )
        if contacto.incertidumbre_m > 0 and len(contacto.vertices) >= 2:
            xs = np.array([p.s_m for p in contacto.vertices], dtype=float)
            if np.all(np.diff(xs) > 0):
                zs = np.array([p.z_m for p in contacto.vertices], dtype=float)
                ax.fill_between(
                    xs, zs - contacto.incertidumbre_m, zs + contacto.incertidumbre_m,
                    color=contacto.color, alpha=0.10, linewidth=0, zorder=2,
                )
        ax.plot([p.s_m for p in contacto.vertices], [p.z_m for p in contacto.vertices],
                color=contacto.color, linewidth=1.6, linestyle=estilo,
                marker="o", markersize=2.5, zorder=3, label={'observado':'Contacto observado','interpretado':'Contacto interpretado','proyectado':'Contacto proyectado'}.get(contacto.evidencia,texto_publico(contacto.nombre)))
    geometria_base=[*ax.lines,*ax.patches,*ax.collections]
    escala_efectiva, sentidos = distribucion_curvas(dpsh_proyectados,lecturas_dpsh,escala_dpsh,
        sondeos_proyectados,rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max())))
    escalas_dibujo=escalas_individuales(dpsh_proyectados,lecturas_dpsh,escala_dpsh,
        rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max())),sondeos_proyectados) if proyecto.capas.get('penetracion',True) and proyecto.capas.get('escalas_penetracion',True) else []
    for ensayo in dpsh_proyectados.itertuples(index=False) if proyecto.capas.get('penetracion',True) else []:
        a_pk,b_pk=rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max()))
        if not a_pk-1e-8<=ensayo.s_m<=b_pk+1e-8: continue
        grupo = lecturas_dpsh[lecturas_dpsh["ensayo_id"] == ensayo.ensayo_id].sort_values("profundidad_m")
        profundidad = float(grupo["profundidad_m"].max()) if len(grupo) else float(ensayo.profundidad_m)
        tramos=separar_tramos_contiguos(grupo)
        if tramos:
            primera=tramos[0].iloc[0]
            z0=float(ensayo.cota_inicio_m)-float(primera.profundidad_m)
            ax.plot([ensayo.s_m,ensayo.s_m+float(primera.n20)*escala_efectiva],[z0,z0],
                    color='#E45658',linewidth=.6,linestyle=':',zorder=5)
        for tramo in tramos:
            x = ensayo.s_m + sentidos.get(str(ensayo.ensayo_id),1)*tramo["n20"].to_numpy(float) * escala_efectiva
            z = ensayo.cota_inicio_m - tramo["profundidad_m"].to_numpy(float)
            ax.plot(x, z, color="#E45658", linewidth=1.2, marker="o", markersize=1.8, zorder=5)
        ax.plot(
            [ensayo.s_m, ensayo.s_m],
            [ensayo.cota_inicio_m, ensayo.cota_inicio_m - profundidad],
            color="#E45658", linewidth=0.8, alpha=0.85, linestyle=":", zorder=5,
        )
        ax.plot([ensayo.s_m], [ensayo.cota_inicio_m], marker='D', markersize=4,
                markerfacecolor='white', markeredgecolor='#E45658', zorder=7)
        ax.text(ensayo.s_m, ensayo.cota_inicio_m + 0.8, ensayo.ensayo_id,
                ha="center", va="bottom", fontsize=proyecto.texto_ensayos_pt, color="#B6383B")
    for r in escalas_dibujo:
        ax.plot([r['pk'],r['pk']],[r['fondo'],r['y']],color='#E45658',linestyle=':',linewidth=.6)
        ax.plot([r['pk'],r['extremo']],[r['y']]*2,color='#E45658',linewidth=.75)
        for m in r['marcas']:
            ax.plot([m['x']]*2,[r['y']-r['tick'],r['y']+r['tick']],color='#E45658',linewidth=.6)
            ax.text(m['x'],r['etiqueta_y'],str(m['n20']),fontsize=6,ha='center',va='center',color='#B6383B')
        ax.text((r['pk']+r['extremo'])/2,r['titulo_y'],r['ensayo_id']+' · N20 (golpes)',fontsize=6,ha='center',va='center',color='#B6383B')
    ubicaciones={str(r.sondeo_id):(float(r.s_m),float(r.cota_boca_m)) for r in sondeos_proyectados.itertuples(index=False)}
    rotulos_pendientes=[]
    rango_rotulos = rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max()))
    def rotulo_ensayo(valor,x,y,color,lado=1):
        if rango_rotulos[0]-1e-8<=x<=rango_rotulos[1]+1e-8:
            rotulos_pendientes.append((texto_publico(valor),float(x),float(y),color,lado))
    if spt is not None and len(spt) and proyecto.capas.get('spt',True):
        for r in spt.itertuples(index=False):
            if r.sondeo_id not in ubicaciones: continue
            x,z=ubicaciones[r.sondeo_id]; y=z-float(r.profundidad_m)
            ax.plot([x],[y],marker='_',color='#365E9C',markersize=8,zorder=7)
            rotulo_ensayo('SPT '+str(r.secuencia),x,y,'#365E9C')
    if muestras is not None and len(muestras) and proyecto.capas.get('muestras',False):
        for r in muestras.itertuples(index=False):
            if r.reconocimiento not in ubicaciones: continue
            x,z=ubicaciones[r.reconocimiento]
            rotulo_ensayo(str(r.tipo)+' '+str(r.unidad_geotecnica),x,z-float(r.profundidad_m),'#855F2E',lado=-1)
    if laboratorio is not None and len(laboratorio) and proyecto.capas.get('laboratorio',False):
        for r in laboratorio.itertuples(index=False):
            if r.reconocimiento not in ubicaciones: continue
            x,z=ubicaciones[r.reconocimiento]
            from perfil_geologico.calculos.laboratorio import texto_laboratorio
            seleccion = proyecto.campos_laboratorio
            if r.tipo == 'SPT' and not texto_laboratorio(r, [k for k in seleccion if k not in ('unidad_geotecnica','uscs')]):
                continue
            contenido=texto_laboratorio(r, seleccion)
            if not contenido: continue
            rotulo_ensayo(contenido,x,z-float(r.profundidad_m),'#6A5B4B')
    for e in elementos or []:
        puntos = e["puntos"]
        ax.plot([p[0] for p in puntos],[p[1] for p in puntos],
                color=e["color"],linestyle="--" if e["trazo"]=="dash" else "-",
                marker="o",markersize=3,linewidth=1.5,zorder=8,label=e["nombre"])
    titulo='PERFIL GEOLÓGICO-GEOTÉCNICO' if opciones["cajetin"] else ' '.join(str(proyecto.nombre).split())
    lineas_titulo=envolver_texto(titulo,ancho_mm-20.,11.)
    if len(lineas_titulo)>2:
        plt.close(fig)
        raise ValueError("El titulo no cabe en la cabecera; active el cajetin o amplie papel.")
    fig.text(10/ancho_mm,1-10/alto_mm,'\n'.join(lineas_titulo),ha="left",va="top",fontsize=11,
             fontweight="bold",color="#0A2239")
    referencia = " · ".join(valor for valor in (proyecto.localizacion,proyecto.sistema_referencia,proyecto.autor) if valor)
    rango_titulo=rango_pk or (float(terreno['s_m'].min()),float(terreno['s_m'].max()))
    referencia=f"PK {rango_titulo[0]:g} – {rango_titulo[1]:g} m" + (" · "+referencia if referencia else "")
    if medir_texto(referencia,7)[0]>ancho_mm-20.:
        referencia=f"PK {rango_titulo[0]:g} – {rango_titulo[1]:g} m"
    fig.text(10/ancho_mm,1-22/alto_mm,referencia,ha="left",va="top",fontsize=7,color="#536579")
    if huella_proyecto:
        fig.text(.97,.005,f"SHA-256 {huella_proyecto[:16]}…",ha="right",va="bottom",fontsize=6,color="#687487")
    ax.set_xlabel("")
    ax.set_ylabel("Cota (m)")
    if opciones["cuadricula"]:
        ax.grid(True, color="#E5E9ED", linewidth=0.25)
    else:
        ax.grid(False)
    ax.set_facecolor("#FAFBFC")
    handles, labels = ax.get_legend_handles_labels()
    from matplotlib.lines import Line2D
    if proyecto.capas.get('sondeos',True):
        tipos={getattr(r,'tipo_reconocimiento','Sondeo') for r in sondeos_proyectados.itertuples(index=False)}
        for tipo,marca in (('Sondeo','o'),('Calicata','s')):
            if tipo in tipos:
                handles.append(Line2D([],[],marker=marca,color='#0A2239',linestyle='none',markerfacecolor='white'))
                labels.append(tipo)
    if proyecto.capas.get('penetracion',True) and not dpsh_proyectados.empty:
        handles.append(Line2D([],[],color='#E45658',marker='D',linestyle='none',markerfacecolor='white',markersize=4))
        labels.append('Penetración dinámica')
    pares=list(dict(zip(labels,handles)).items())
    unidades_leyenda={unidad_publica(str(z.get('unidad_id') or ''),nombres) for z in zonas or []}
    def grupo_leyenda(item):
        t=item[0]
        if t in ('Sondeo','Calicata','Penetración dinámica'): return 1
        if t=='Superficie del terreno' or t.startswith('Contacto'): return 2
        if t in unidades_leyenda: return 0
        return 3
    pares.sort(key=grupo_leyenda)
    labels=[t for t,h in pares]; handles=[h for t,h in pares]
    # La leyenda se coloca en su reserva de papel, fuera del perfil.
    if rango_pk is None:
        x_min = float(terreno['s_m'].min())
        x_max = float(terreno['s_m'].max())
    else:
        x_min, x_max = map(float,rango_pk)
    y_min = min(fondos + [fondo] + [r['titulo_y'] for r in escalas_dibujo]) - 0.6
    y_max = max(float(sondeos_proyectados["cota_boca_m"].max()) if not sondeos_proyectados.empty else -np.inf,
                float(terreno["cota_boca_m"].max()),
                float(dpsh_proyectados["cota_inicio_m"].max()) if not dpsh_proyectados.empty else -np.inf) + 2.0
    x_grafico=limite_grafico_dpsh(dpsh_proyectados,lecturas_dpsh,escala_dpsh,(x_min,x_max)) if proyecto.capas.get('penetracion',True) else x_max
    ax.set_xlim(x_min, x_grafico)
    if x_grafico>x_max:
        from matplotlib.transforms import blended_transform_factory
        corte=Rectangle((x_min,0),x_max-x_min,1,transform=blended_transform_factory(ax.transData,ax.transAxes))
        for artista in geometria_base: artista.set_clip_path(corte)
        ax.axvline(x_max,color='#8C9BA8',linewidth=.65,linestyle='--',zorder=2)
    ax.set_ylim(min([y_min]+[y-.5 for _,_,y,_,_ in rotulos_pendientes]), max([y_max]+[p[1]+.5 for e in elementos or [] for p in e['puntos']]))
    if opciones["escala_grafica"]:
        from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar
        barra = escala_barra(x_max-x_min)
        if barra:
            ax.add_artist(AnchoredSizeBar(ax.transData, barra, f"{barra:g} m", "upper right", pad=.5, color="#243447", frameon=True))
    # Reserva de papel: la guitarra crece con sus carriles y comparte la
    # abscisa exacta del perfil. Sin guitarra no se reserva una fila vacia.
    fuente_g=proyecto.texto_guitarra_pt
    alto_caj=altura_cajetin(ancho_mm,proyecto,opciones) if opciones["cajetin"] else 0.
    encabezado=max(medir_texto(t,fuente_g)[0] for t in ('PK (m)','Cota (m)','Sondeos / calicatas','Penetrómetros'))+5
    mostrar_g=proyecto.capas.get('guitarra',True)
    hay_leyenda=bool(handles and opciones["leyenda"])
    reserva=espacios_papel(ancho_mm,alto_mm,alto_caj,0.,encabezado if mostrar_g else 18.,hay_leyenda)
    ancho_total=reserva['perfil'][2]
    if escala_papel is not None:
        eh,ev=map(float,escala_papel)
        if not all(np.isfinite(v) and v>0 for v in (eh,ev)):
            plt.close(fig)
            raise ValueError("Escalas de papel no validas.")
        ancho_total=(x_grafico-x_min)*1000/eh
        if ancho_total>reserva['perfil'][2]+1e-8:
            plt.close(fig)
            raise ValueError("El tramo no cabe horizontalmente a escala fija. Reduzca longitud o aumente denominador.")
    ancho_dibujo=ancho_total*(x_max-x_min)/(x_grafico-x_min)
    paso=paso_impreso((x_min,x_max),proyecto.guitarra_paso_m,ancho_dibujo,fuente_g)
    guitarra=preparar_guitarra(sondeos_proyectados,dpsh_proyectados,(x_min,x_max),paso,terreno_puntos=terreno_puntos)
    comp=guitarra_compuesta(guitarra,ancho_dibujo,fuente_g) if mostrar_g else dict(alto=0.,filas=[])
    reserva=espacios_papel(ancho_mm,alto_mm,alto_caj,comp['alto'],encabezado if mostrar_g else 18.,hay_leyenda)
    def normalizar(rect):
        x,y,w,h=rect
        return [x/ancho_mm,y/alto_mm,w/ancho_mm,h/alto_mm]
    rect_perfil=encajar_altura(reserva['perfil'],x_grafico-x_min,ax.get_ylim()[1]-ax.get_ylim()[0],proyecto.exageracion_vertical)
    if escala_papel is not None:
        px,py,pw,ph=reserva['perfil']
        altura=(ax.get_ylim()[1]-ax.get_ylim()[0])*1000/ev
        if altura>ph+1e-8:
            plt.close(fig)
            raise ValueError("El tramo no cabe verticalmente a escala fija. Aumente denominador o formato.")
        rect_perfil=(px,py,ancho_total,altura)
    ax.set_position(normalizar(rect_perfil))
    # La caja de perfil ocupa la reserva, con exageracion efectiva declarada.
    if mostrar_g:
        gx,gy,gw,gh=reserva['guitarra']
        ax_g.set_position(normalizar((gx,gy,rect_perfil[2],gh)))
        ax_g.set_ylim(0,comp['alto'])
        ax_g.set_xlim(x_min,x_grafico)
        fin_tabla=(x_max-x_min)/(x_grafico-x_min)
        ax_g.set_axis_off()
        from matplotlib.transforms import blended_transform_factory
        izquierda=blended_transform_factory(ax_g.transAxes,ax_g.transData)
        borde=-encabezado/rect_perfil[2]
        for fila in comp['filas']:
            superior=comp['alto']-fila['y']
            inferior=superior-fila['alto']
            ax_g.plot([borde,fin_tabla],[superior,superior],transform=izquierda,color='#8C9BA8',linewidth=.5,clip_on=False)
            ax_g.text(borde+2/rect_perfil[2],(superior+inferior)/2,fila['nombre'],transform=izquierda,
                      ha='left',va='center',fontsize=fuente_g,clip_on=False)
            for r in fila['rotulos']:
                xx=x_min+r['x']/ancho_dibujo*(x_max-x_min)
                yy=comp['alto']-r['y']
                if abs(xx-r['pk'])>1e-8:
                    ax_g.plot([r['pk'],xx],[superior,yy+fuente_g*PT_MM*.5],color='#8C9BA8',linewidth=.4)
                ax_g.text(xx,yy,r['texto'],ha='center',va='center',fontsize=fuente_g,
                          color='#B6383B' if fila['nombre']=='Penetrómetros' else '#243447')
        ax_g.plot([borde,fin_tabla],[0,0],transform=izquierda,color='#8C9BA8',linewidth=.5,clip_on=False)
        for x in (borde,0,fin_tabla):
            ax_g.plot([x,x],[0,comp['alto']],transform=izquierda,color='#8C9BA8',linewidth=.5,clip_on=False)
    else:
        ax_g.set_visible(False)
    ax.tick_params(axis='x',bottom=not mostrar_g,labelbottom=not mostrar_g)
    if x_grafico>x_max and not mostrar_g:
        ax.set_xticks([m['pk_m'] for m in guitarra['marcas']])
    leyendas=[]
    if hay_leyenda:
        lx,ly,lw,lh=reserva['leyenda']
        plan_leyenda=leyenda_en_papel(labels,lw,lh)
        for j,grupo in enumerate(plan_leyenda['grupos']):
            w=lw/len(plan_leyenda['grupos'])
            ax_l=fig.add_axes(normalizar((lx+j*w,ly,w,lh)))
            ax_l.set_axis_off()
            leyendas.append(ax_l.legend([handles[i] for i in grupo],
                ['\n'.join(plan_leyenda['filas'][i]) for i in grupo],loc='upper left',
                fontsize=plan_leyenda['fuente'],frameon=False,title='LEYENDA' if j==0 else None,
                borderaxespad=.2,handlelength=1.6,labelspacing=.6))
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    mm_px=25.4/fig.dpi
    # Colisiones medidas en papel, no en PK/cota. Se reservan columnas y
    # cabeceras reales; la llamada conserva la coordenada observada.
    px0,py0,pw,ph=ax.get_window_extent(renderer).bounds
    limites=(px0*mm_px+1,py0*mm_px+1,(px0+pw)*mm_px-1,(py0+ph)*mm_px-1)
    cajas=[]
    for t in ax.texts:
        if not (x_min-1e-8<=t.get_position()[0]<=x_grafico+1e-8):
            t.set_visible(False)
            continue
        bb=t.get_window_extent(renderer)
        cajas.append((str(t.get_text()),*(float(v)*mm_px for v in bb.extents)))
    if proyecto.capas.get('sondeos',True):
        for r in sondeos_proyectados.itertuples(index=False):
            if x_min-1e-8<=r.s_m<=x_max+1e-8:
                a,b=ax.transData.transform((r.s_m-ancho_sondeo,r.cota_boca_m-r.profundidad_m))*mm_px
                c,d=ax.transData.transform((r.s_m+ancho_sondeo,r.cota_boca_m))*mm_px
                cajas.append(("columna "+str(r.sondeo_id),a,b,c,d))
    avisos_rotulos=[]
    llamadas=[]
    for valor,x,y,color,lado in sorted(rotulos_pendientes,key=lambda r:(r[1],-r[2],r[0])):
        x_mm,y_mm=ax.transData.transform((x,y))*mm_px
        ancho,alto=medir_texto(valor,proyecto.texto_ensayos_pt)
        ancho+=1.; alto+=.8
        separacion=abs(ax.transData.transform((x+ancho_sondeo,y))[0]*mm_px-x_mm)+2.
        pos=colocar_rotulo_papel(cajas,x_mm,y_mm,ancho,alto,separacion,limites,lado,llamadas)
        if pos is None:
            # No eliminar el dato por falta de espacio: mantenerlo visible
            # y declarar explicitamente que el plano requiere revision.
            avisos_rotulos.append(f"Sin encaje libre: {valor} · PK {x:g} · cota {y:g}")
            xx=x_mm+lado*separacion; yy=y_mm
        else:
            xx,yy,lado,bb=pos
            cajas.append((valor,*bb))
        llamadas.append(((x_mm,y_mm),(xx,yy)))
        punto=ax.transData.inverted().transform((xx/mm_px,yy/mm_px))
        ax.annotate(valor,(x,y),xytext=punto,textcoords='data',ha='left' if lado>0 else 'right',
                    va='center',arrowprops={'arrowstyle':'-','color':color,'linewidth':.5,'shrinkA':1,'shrinkB':0},
                    fontsize=proyecto.texto_ensayos_pt,color=color,zorder=9)
    superior=ax.get_position()
    rango_x=max(np.diff(ax.get_xlim())[0],1e-9)
    rango_y=max(np.diff(ax.get_ylim())[0],1e-9)
    escala_h = 1000*rango_x/(superior.width*ancho_mm)
    escala_v = 1000*rango_y/(superior.height*alto_mm)
    ev_real=escala_h/escala_v
    fig.text(rect_perfil[0]/ancho_mm,
             (rect_perfil[1]+rect_perfil[3]+1)/alto_mm,
             f"EV efectiva {ev_real:.2f}x",ha="left",va="bottom",fontsize=6,color="#536579")
    if x_grafico>x_max:
        fig.text((rect_perfil[0]+rect_perfil[2])/ancho_mm,
                 (rect_perfil[1]+rect_perfil[3]+1)/alto_mm,'Margen gráfico DPSH',
                 ha='right',va='bottom',fontsize=6,color='#536579')
    if opciones["cajetin"]:
        from perfil_geologico.calculos.logo import logo_oficial, dibujar_logo_figura
        logo=logo_oficial()
        h=altura_cajetin(ancho_mm,proyecto,opciones)
        for c in celdas_cajetin(proyecto,opciones,ancho_mm,escala_h,escala_v):
            x=(10+c["x"])/ancho_mm
            fig.add_artist(Rectangle((x,10/alto_mm),c["ancho"]/ancho_mm,h/alto_mm,
                          transform=fig.transFigure,fill=False,edgecolor="#243447",linewidth=.5))
            fig.text(x+1/ancho_mm,(10+h-c["titulo_h"]-1)/alto_mm,c["titulo"],
                     fontsize=c["titulo_h"]*72/25.4,va="baseline",color="#243447")
            if logo and c['tag']=='CONSULTORA':
                dibujar_logo_figura(fig,logo,(10+c['x']+1,12,c['ancho']-2,h-7),(ancho_mm,alto_mm))
                continue
            for i,valor in enumerate(c["lineas"]):
                fig.text(x+1/ancho_mm,(10+c["valor_y"]-i*c["valor_h"]*c["paso_linea"])/alto_mm,valor,
                         fontsize=c["valor_h"]*72/25.4,va="baseline",color="#243447")
        fig.text(.97,(10+h+2)/alto_mm,f"Rev. {opciones['revision']} · {proyecto.autor} · Impresión a tamaño original",
                 ha="right",va="bottom",fontsize=6,color="#687487")
    else:
        fig.text(.97,.015,f"H 1:{escala_h:.1f} / V 1:{escala_v:.1f} (tamaño original)",ha="right",fontsize=7)
    fig.canvas.draw()
    from matplotlib.text import Text, Annotation
    renderer=fig.canvas.get_renderer()
    cajas_reales=[]
    for i,t in enumerate([*fig.texts,*ax.texts,*ax_g.texts]):
        if not t.get_visible() or not t.get_text(): continue
        # Annotation.get_window_extent incluye la flecha; medir solo el texto.
        bb=Text.get_window_extent(t,renderer) if isinstance(t,Annotation) else t.get_window_extent(renderer)
        cajas_reales.append((f"{i}: {t.get_text()}",*(float(v)*25.4/fig.dpi for v in bb.extents)))
    colisiones=detectar_colisiones(cajas_reales)
    fuera=[n for n,a,b,c,d in cajas_reales if a<0 or b<0 or c>ancho_mm or d>alto_mm]
    cruces=sum(cruce_llamadas(a,b) for i,a in enumerate(llamadas) for b in llamadas[:i])
    if cruces: avisos_rotulos.append(f"{cruces} cruces de llamadas.")
    if hay_leyenda:
        lx,ly,lw,lh=reserva['leyenda']
        for ley in leyendas:
            a,b,c,d=[v*25.4/fig.dpi for v in ley.get_window_extent(renderer).extents]
            if a<lx-.5 or b<ly-.5 or c>lx+lw+.5 or d>ly+lh+.5:
                avisos_rotulos.append("La leyenda excede su reserva de papel.")
        if not plan_leyenda['cabe']:
            avisos_rotulos.append("Leyenda extensa: amplie papel para conservar legibilidad.")
    if control_grafico is not None:
        control_grafico.update(formato=formato,papel_mm=[ancho_mm,alto_mm],rotulos=len(cajas_reales),
            colisiones=colisiones,fuera_papel=fuera,avisos=avisos_rotulos,cruces_llamadas=cruces,
            escalas_efectivas={"horizontal":escala_h,"vertical":escala_v},
            correcto=not(colisiones or fuera or avisos_rotulos))
    if colisiones or fuera or avisos_rotulos:
        fig.text(10/ancho_mm,3/alto_mm,"REVISAR COMPOSICIÓN: existen avisos gráficos",fontsize=6,color="#B6383B")
    salida = BytesIO()
    if formato not in ('pdf','png','svg'):
        raise ValueError('Formato de imagen no admitido.')
    parametros={'format':formato,'dpi':opciones['dpi'],'transparent':opciones['transparente'] if formato=='png' else False}
    if formato=='pdf':
        parametros['metadata']={
            'Title':proyecto.nombre, 'Author':proyecto.autor,
            'Subject':f'Perfil geologico · {proyecto.sistema_referencia}',
            'Keywords':f'GeoPerfil 2D; {huella_proyecto}',
        }
    try:
        if destino_cad is not None:
            from perfil_geologico.servicios.papel_dxf import anexar_plano
            informe=anexar_plano(destino_cad,fig,escala_h,escala_v)
            if control_grafico is not None: control_grafico['plano_cad_comun']=informe
            return b""
        if pdf_paginas is not None:
            pdf_paginas.savefig(fig)
            return b""
        fig.savefig(salida,**parametros)
        return salida.getvalue()
    finally:
        plt.close(fig)


def figura_perfil_pdf(
    proyecto: Proyecto, sondeos_proyectados: pd.DataFrame, intervalos: pd.DataFrame,
    unidades: pd.DataFrame, contactos: list[Contacto], dpsh_proyectados: pd.DataFrame,
    lecturas_dpsh: pd.DataFrame, escala_dpsh: float, zonas: list[dict] | None = None,
    rango_pk: tuple[float,float] | None = None,
    terreno_puntos: pd.DataFrame | None = None, spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None, laboratorio: pd.DataFrame | None = None,
    huella_proyecto: str = "",
    unidades_originales: pd.DataFrame | None = None,
    elementos: list[dict] | None = None,
    longitud_hoja_m: float | None = None,
) -> bytes:
    if longitud_hoja_m is not None:
        from copy import deepcopy
        from matplotlib.backends.backend_pdf import PdfPages
        fuente=terreno_puntos if terreno_puntos is not None and not terreno_puntos.empty else sondeos_proyectados
        limites=rango_pk or (float(fuente['s_m'].min()),float(fuente['s_m'].max()))
        hojas=intervalos_hojas(limites,longitud_hoja_m)
        salida=BytesIO()
        with PdfPages(salida,metadata={'Title':proyecto.nombre,'Author':proyecto.autor}) as archivo:
            for i,rango in enumerate(hojas,1):
                copia=deepcopy(proyecto)
                copia.exportacion['hoja']=f"{i} de {len(hojas)}"
                _figura_perfil_documento(copia,sondeos_proyectados,intervalos,unidades,contactos,
                    dpsh_proyectados,lecturas_dpsh,escala_dpsh,zonas=zonas,rango_pk=rango,formato='pdf',
                    terreno_puntos=terreno_puntos,spt=spt,muestras=muestras,laboratorio=laboratorio,
                    huella_proyecto=huella_proyecto,unidades_originales=unidades_originales,
                    elementos=elementos,pdf_paginas=archivo)
        return salida.getvalue()

    return _figura_perfil_documento(proyecto,sondeos_proyectados,intervalos,unidades,
                                   contactos,dpsh_proyectados,lecturas_dpsh,escala_dpsh,
                                   zonas=zonas,rango_pk=rango_pk,formato='pdf',
                                   terreno_puntos=terreno_puntos,spt=spt,muestras=muestras,laboratorio=laboratorio,
                                   huella_proyecto=huella_proyecto, unidades_originales=unidades_originales, elementos=elementos)


def figura_perfil_imagen(
    proyecto: Proyecto, sondeos_proyectados: pd.DataFrame, intervalos: pd.DataFrame,
    unidades: pd.DataFrame, contactos: list[Contacto], dpsh_proyectados: pd.DataFrame,
    lecturas_dpsh: pd.DataFrame, escala_dpsh: float, zonas: list[dict] | None = None,
    rango_pk: tuple[float,float] | None = None, formato: str = 'png',
    terreno_puntos: pd.DataFrame | None = None, spt: pd.DataFrame | None = None,
    muestras: pd.DataFrame | None = None, laboratorio: pd.DataFrame | None = None,
    huella_proyecto: str = "",
    unidades_originales: pd.DataFrame | None = None,
    elementos: list[dict] | None = None,
    control_grafico: dict | None = None,
    escala_papel: tuple[float,float] | None = None,
) -> bytes:
    if formato not in ('png','svg'):
        raise ValueError('La salida de imagen debe ser PNG o SVG.')
    return _figura_perfil_documento(proyecto,sondeos_proyectados,intervalos,unidades,
                                   contactos,dpsh_proyectados,lecturas_dpsh,escala_dpsh,
                                   zonas=zonas,rango_pk=rango_pk,formato=formato,
                                   terreno_puntos=terreno_puntos,spt=spt,muestras=muestras,laboratorio=laboratorio,
                                   huella_proyecto=huella_proyecto, unidades_originales=unidades_originales, elementos=elementos,control_grafico=control_grafico,escala_papel=escala_papel)


