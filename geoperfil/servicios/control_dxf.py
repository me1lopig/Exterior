"""Verificacion independiente del DXF profesional reabierto."""
from __future__ import annotations

from io import StringIO
import math
import ezdxf
from shapely.geometry import Polygon
from perfil_geologico.calculos.laboratorio import texto_laboratorio


def _metadatos(entidad):
    if not entidad.has_xdata('GEOPERFIL'):
        return {}
    return dict(tag.value.split('=',1) for tag in entidad.get_xdata('GEOPERFIL')
                if tag.code == 1000 and '=' in tag.value)


def verificar_dxf(raw, proyecto, sondeos, dpsh, zonas=(), tolerancia_m=1e-6, *,
                  spt=None, muestras=None, laboratorio=None, terreno_puntos=None):
    """Comprueba estructura, anclas de reconocimientos, llamadas, areas y escala de papel.

    No sustituye una inspeccion en CAD ni acredita la impresion fisica.
    """
    doc=ezdxf.read(StringIO(raw.decode('utf-8')))
    entidades=list(doc.modelspace())
    auditor=doc.audit()
    errores=[str(e.message) for e in auditor.errors]
    avisos=[str(e.message) for e in auditor.fixes]
    if doc.dxfversion!='AC1024' or doc.units!=6:
        errores.append('Formato o unidades de modelo incorrectos.')
    for e in entidades:
        if e.dxftype()=='LWPOLYLINE':
            if any(not math.isfinite(float(v)) for p in e.get_points('xy') for v in p):
                errores.append(f'Polilinea no finita: {e.dxf.handle}')
        if not doc.layers.has_entry(e.dxf.layer):
            errores.append(f'Capa no definida: {e.dxf.layer}')
    esperados=[]
    if proyecto.capas.get('sondeos',True):
        esperados.extend(('GP_CALICATA' if getattr(r,'tipo_reconocimiento','Sondeo')=='Calicata' else 'GP_SONDEO',float(r.s_m),float(r.cota_boca_m)) for r in sondeos.itertuples(index=False))
    if proyecto.capas.get('penetracion',True):
        esperados.extend(('GP_PENETROMETRO',float(r.s_m),float(r.cota_inicio_m)) for r in dpsh.itertuples(index=False))
    reales=[(e.dxf.name,float(e.dxf.insert.x),float(e.dxf.insert.y)) for e in entidades
            if e.dxftype()=='INSERT' and e.dxf.layer in ('SONDEOS','DPSH') and e.dxf.name in ('GP_SONDEO','GP_CALICATA','GP_PENETROMETRO')]
    for nombre,x,y in esperados:
        candidato=next((i for i,(n,xx,yy) in enumerate(reales) if n==nombre and abs(x-xx)<=tolerancia_m and abs(y-yy)<=tolerancia_m),None)
        if candidato is None:
            errores.append(f'Ancla ausente o desplazada: {nombre} PK {x:g}, cota {y:g}')
        else:
            reales.pop(candidato)
    if reales:
        errores.append(f'Anclas adicionales: {len(reales)}')
    if terreno_puntos is not None and not terreno_puntos.empty and proyecto.capas.get('terreno',True):
        esperados_terreno=list(terreno_puntos.groupby('s_m',as_index=False)['cota_boca_m'].mean().sort_values('s_m').itertuples(index=False,name=None))
        observado=next((list(e.get_points('xy')) for e in entidades if e.dxftype()=='LWPOLYLINE' and e.dxf.layer=='TERRENO'),[])
        if len(observado)!=len(esperados_terreno) or any(abs(a-b)>tolerancia_m for p,q in zip(observado,esperados_terreno) for a,b in zip(p,q)):
            errores.append('Puntos de terreno alterados.')
    llamadas=0
    llamadas_reales=[]
    contornos={}
    huecos={}
    for e in entidades:
        m=_metadatos(e)
        if m.get('tipo')=='llamada_ensayo' and e.dxftype()=='LWPOLYLINE':
            llamadas+=1
            x,y=next(iter(e.get_points('xy')))
            llamadas_reales.append((e.dxf.layer,x,y))
            if abs(x-float(m['pk_m']))>tolerancia_m or abs(y-float(m['cota_m']))>tolerancia_m:
                errores.append('Ancla de llamada desplazada.')
        if m.get('tipo')=='zona' and e.dxftype()=='LWPOLYLINE':
            contornos[m.get('zona_id')]=list(e.get_points('xy'))
            if not e.closed:
                errores.append('Contorno de zona no cerrado.')
        if m.get('tipo')=='hueco_zona' and e.dxftype()=='LWPOLYLINE':
            huecos.setdefault(m.get('zona_id'),[]).append(list(e.get_points('xy')))
    ubicaciones={str(r.sondeo_id):(float(r.s_m),float(r.cota_boca_m)) for r in sondeos.itertuples(index=False)}
    esperadas_llamadas=[]
    for capa,tabla,campo in (('SPT',spt,'sondeo_id'),('MUESTRAS',muestras,'reconocimiento'),('LABORATORIO',laboratorio,'reconocimiento')):
        if tabla is None or not proyecto.capas.get(capa.lower(),capa=='SPT'):
            continue
        for r in tabla.itertuples(index=False):
            uid=str(getattr(r,campo))
            if uid not in ubicaciones: continue
            if capa=='LABORATORIO':
                seleccion=proyecto.campos_laboratorio
                if r.tipo=='SPT' and not texto_laboratorio(r,[k for k in seleccion if k not in ('unidad_geotecnica','uscs')]):
                    continue
                if not texto_laboratorio(r,seleccion): continue
            x,z=ubicaciones[uid]
            esperadas_llamadas.append((capa,x,z-float(r.profundidad_m)))
    for capa,x,y in esperadas_llamadas:
        candidato=next((i for i,(c,xx,yy) in enumerate(llamadas_reales) if c==capa and abs(x-xx)<=tolerancia_m and abs(y-yy)<=tolerancia_m),None)
        if candidato is None:
            errores.append(f'Llamada de ensayo ausente o desplazada: {capa} PK {x:g}, cota {y:g}')
        else:
            llamadas_reales.pop(candidato)
    for capa,tabla in (('SPT',spt),('MUESTRAS',muestras),('LABORATORIO',laboratorio)):
        if tabla is not None and any(c==capa for c,_,_ in llamadas_reales):
            errores.append(f'Llamadas adicionales en {capa}')
    areas=[]
    if proyecto.capas.get('rellenos',True):
        for z in zonas or []:
            exterior=z.get('coordenadas',[])
            if len(exterior)<3:
                continue
            uid=str(z.get('zona_id',''))
            origen=Polygon(exterior,z.get('huecos',[]))
            if uid not in contornos:
                errores.append(f'Zona ausente: {uid}')
                continue
            salida=Polygon(contornos[uid],huecos.get(uid,[]))
            if not salida.is_valid or not origen.is_valid:
                errores.append(f'Poligono invalido: {uid}')
            diferencia=abs(origen.area-salida.area)
            areas.append({'zona':uid,'area_origen_m2':origen.area,'area_dxf_m2':salida.area,'diferencia_m2':diferencia})
            if diferencia>max(tolerancia_m**2,origen.area*1e-9):
                errores.append(f'Area alterada: {uid}')
            if origen.is_valid and salida.is_valid and origen.symmetric_difference(salida).area>max(tolerancia_m**2,origen.area*1e-9):
                errores.append(f'Geometria alterada: {uid}')
    escalas={}
    if 'GeoPerfil' in doc.layout_names():
        papel=doc.layout('GeoPerfil')
        insert=next((e for e in papel.query('INSERT') if e.dxf.name=='GP_PRESENTACION'),None)
        if insert is not None:
            escalas={'horizontal':1000/abs(insert.dxf.xscale),'vertical':1000/abs(insert.dxf.yscale)}
        else:
            vista=next((e for e in papel.query('VIEWPORT') if e.dxf.layer=='VENTANA_GRAFICA'),None)
            if vista is not None:
                denom=1000*vista.dxf.view_height/vista.dxf.height
                escalas={'horizontal':denom,'vertical':denom}
        if escalas and proyecto.exportacion.get('escalas_independientes'):
            for eje,nominal in (('horizontal',proyecto.escala_horizontal),('vertical',proyecto.escala_vertical)):
                if not math.isclose(escalas[eje],nominal,rel_tol=1e-6):
                    avisos.append(f'Escala {eje} ajustada: 1:{escalas[eje]:.2f}; solicitada 1:{nominal:g}.')
    # Auditoria grafica separada de la exactitud geologica. Las cajas de
    # ezdxf son aproximadas segun la fuente CAD disponible.
    from ezdxf import bbox
    from perfil_geologico.calculos.composicion import detectar_colisiones
    cajas=[]
    capas_rotulos={}
    for e in entidades:
        if e.dxftype()!='TEXT' or e.dxf.layer not in ('GUITARRA','SPT','MUESTRAS','LABORATORIO'):
            continue
        bb=bbox.extents([e],fast=True)
        if bb.has_data:
            identificador=str(e.dxf.handle)+': '+e.dxf.text
            capas_rotulos[identificador]=e.dxf.layer
            cajas.append((identificador,bb.extmin.x,bb.extmin.y,bb.extmax.x,bb.extmax.y))
    colisiones=detectar_colisiones(cajas,tolerancia=tolerancia_m)
    guitarra=[c for c in cajas if capas_rotulos[c[0]]=='GUITARRA']
    ensayos=[c for c in cajas if capas_rotulos[c[0]]!='GUITARRA']
    if guitarra and ensayos and max(c[4] for c in guitarra)>min(c[2] for c in ensayos):
        avisos.append('Revisar separacion vertical de guitarra y ensayos.')
    if colisiones:
        avisos.append(f'Revisar {len(colisiones)} posibles colisiones de textos CAD.')
    # Cruces de llamadas, medidos sobre las polilineas CAD, y contraste
    # de las barras fisicas de papel; nunca se certifica una impresion real.
    from shapely.geometry import LineString
    guias=[]
    for e in entidades:
        if e.dxftype()=='LWPOLYLINE' and _metadatos(e).get('tipo')=='llamada_ensayo':
            puntos=list(e.get_points('xy'))
            if len(puntos)>1: guias.append((e.dxf.handle,LineString(puntos)))
    cruces=[(a,b) for i,(a,g) in enumerate(guias) for b,h in guias[:i] if g.crosses(h)]
    if cruces: avisos.append(f'Revisar {len(cruces)} cruces de llamadas CAD.')
    calibracion=[]
    if 'GeoPerfil' in doc.layout_names():
        for e in doc.layout('GeoPerfil').query('LINE'):
            m=_metadatos(e)
            if m.get('tipo')!='calibracion_papel': continue
            longitud=float(e.dxf.start.distance(e.dxf.end))
            eje=m['eje']
            denom=escalas.get('horizontal' if eje=='H' else 'vertical')
            esperado=float(m['equivalente_m'])
            ok=math.isclose(longitud,float(m['longitud_mm']),abs_tol=1e-6) and denom is not None and math.isclose(longitud*denom/1000,esperado,rel_tol=1e-6)
            calibracion.append({'eje':eje,'longitud_mm':longitud,'equivalente_m':esperado,'correcto':ok})
            if not ok: errores.append('Referencia de calibracion incoherente.')
    comun=None
    if 'GeoPerfil_Comun' in doc.layout_names():
        layout=doc.layout('GeoPerfil_Comun')
        referencias={}
        for e in layout.query('LINE'):
            m=_metadatos(e)
            if m.get('tipo')!='calibracion_comun': continue
            longitud=float(e.dxf.start.distance(e.dxf.end))
            denom=float(m['denominador'])
            esperado=float(m['equivalente_m'])
            ok=math.isclose(longitud,20.,abs_tol=1e-5) and math.isclose(longitud*denom/1000,esperado,rel_tol=1e-6)
            referencias[m['eje']]={'denominador':denom,'longitud_mm':longitud,'equivalente_m':esperado,'correcto':ok}
        if set(referencias)!={'H','V'} or not all(v['correcto'] for v in referencias.values()):
            errores.append('Calibracion de la composicion comun incoherente.')
        comun={'calibracion':referencias,'entidades':len(layout)}
    grafica={'plano_comun':comun,'colisiones':colisiones,'rotulos_revisados':len(cajas),'cruces_llamadas':cruces,
             'calibracion_papel':calibracion,'alcance':'Cajas estimadas por ezdxf; verificar fuentes y aspecto en CAD.'}
    return {'control_grafico':grafica,'correcto':not errores,'errores':errores,'avisos':avisos,'entidades_modelo':len(entidades),
            'anclas_esperadas':len(esperados),'llamadas_ensayo':llamadas,'areas':areas,'escalas_efectivas':escalas,
            'alcance':'Estructura y geometria del modelo reabierto; impresion fisica no verificada.'}
