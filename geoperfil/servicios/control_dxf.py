"""Verificacion independiente del DXF profesional reabierto."""
from __future__ import annotations

from io import StringIO
import math
import ezdxf
from shapely.geometry import Polygon


def _metadatos(entidad):
    if not entidad.has_xdata('GEOPERFIL'):
        return {}
    return dict(tag.value.split('=',1) for tag in entidad.get_xdata('GEOPERFIL')
                if tag.code == 1000 and '=' in tag.value)


def verificar_dxf(raw, proyecto, sondeos, dpsh, zonas=(), tolerancia_m=1e-6):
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
    llamadas=0
    contornos={}
    huecos={}
    for e in entidades:
        m=_metadatos(e)
        if m.get('tipo')=='llamada_ensayo' and e.dxftype()=='LWPOLYLINE':
            llamadas+=1
            x,y=next(iter(e.get_points('xy')))
            if abs(x-float(m['pk_m']))>tolerancia_m or abs(y-float(m['cota_m']))>tolerancia_m:
                errores.append('Ancla de llamada desplazada.')
        if m.get('tipo')=='zona' and e.dxftype()=='LWPOLYLINE':
            contornos[m.get('zona_id')]=list(e.get_points('xy'))
            if not e.closed:
                errores.append('Contorno de zona no cerrado.')
        if m.get('tipo')=='hueco_zona' and e.dxftype()=='LWPOLYLINE':
            huecos.setdefault(m.get('zona_id'),[]).append(list(e.get_points('xy')))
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
    return {'correcto':not errores,'errores':errores,'avisos':avisos,'entidades_modelo':len(entidades),
            'anclas_esperadas':len(esperados),'llamadas_ensayo':llamadas,'areas':areas,'escalas_efectivas':escalas,
            'alcance':'Estructura y geometria del modelo reabierto; impresion fisica no verificada.'}
