"""Paquete de hojas a escalas H/V fijas, sin modificar el proyecto original."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from io import BytesIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
import pandas as pd
from shapely.geometry import LineString, Polygon, box

from perfil_geologico.modelos.dominio import VerticeContacto
from perfil_geologico.calculos.composicion import intervalos_hojas
from perfil_geologico.servicios.exportacion import contactos_a_dxf, figura_perfil_imagen, _figura_perfil_documento


def _partes(g, tipo):
    if g.is_empty:
        return []
    if g.geom_type==tipo:
        return [g]
    return [p for h in getattr(g,'geoms',[]) for p in _partes(h,tipo)]


def recortar_hoja(sondeos,dpsh,terreno,contactos,zonas,elementos,rango):
    """Copias de presentacion, conservando PK/cota y vertices observados.

    Los nuevos vertices de corte son interpolaciones de geometria existente,
    no reconocimientos ni nuevas observaciones.
    """
    a,b=map(float,rango)
    t=terreno.groupby('s_m',as_index=False)['cota_boca_m'].mean().sort_values('s_m')
    sx=t['s_m'].to_numpy(float); sy=t['cota_boca_m'].to_numpy(float)
    if len(sx)<2 or a<sx[0]-1e-8 or b>sx[-1]+1e-8:
        raise ValueError("La hoja requiere terreno observado en todo su intervalo; no se extrapola.")
    xs=np.unique([a,*sx[(sx>a)&(sx<b)],b])
    perfil=pd.DataFrame({'s_m':xs,'cota_boca_m':np.interp(xs,sx,sy)})
    s=sondeos.loc[sondeos['s_m'].between(a-1e-8,b+1e-8)].copy()
    d=dpsh.loc[dpsh['s_m'].between(a-1e-8,b+1e-8)].copy()
    recorte=box(a,-1e12,b,1e12)
    cs=[]
    for c in contactos:
        if len(c.vertices)<2: continue
        origen={(float(v.s_m),float(v.z_m)):v for v in c.vertices}
        partes=_partes(LineString([(v.s_m,v.z_m) for v in c.vertices]).intersection(recorte),'LineString')
        for i,p in enumerate(partes,1):
            vertices=[deepcopy(origen[(x,y)]) if (x,y) in origen else VerticeContacto(x,y,origen='interpretado',referencia='Corte de hoja: '+c.contacto_id) for x,y in p.coords]
            cs.append(replace(c,contacto_id=c.contacto_id if len(partes)==1 else f'{c.contacto_id}-h{i}',vertices=vertices))
    zs=[]
    for z in zonas or []:
        if len(z.get('coordenadas',[]))<3: continue
        original=Polygon(z['coordenadas'],z.get('huecos',[]))
        if not original.is_valid: raise ValueError("Zona invalida antes del recorte de hoja.")
        partes=_partes(original.intersection(recorte),'Polygon')
        for i,p in enumerate(partes,1):
            uid=str(z.get('zona_id',''))
            centro=p.representative_point()
            zs.append({**z,'zona_id':uid if len(partes)==1 else f'{uid}-h{i}',
                'zona_origen_id':uid,'coordenadas':list(p.exterior.coords)[:-1],
                'huecos':[list(h.coords)[:-1] for h in p.interiors],
                'area_m2':p.area,'centro_s_m':centro.x,'centro_z_m':centro.y})
    es=[]
    for e in elementos or []:
        puntos=e['puntos']
        if len(puntos)==1:
            if a<=puntos[0][0]<=b: es.append(deepcopy(e))
        elif len(puntos)>1:
            for p in _partes(LineString(puntos).intersection(recorte),'LineString'):
                es.append({**e,'puntos':list(p.coords)})
    return s,d,perfil,cs,zs,es


def paquete_hojas(proyecto,sondeos,intervalos,unidades,contactos,dpsh,lecturas,escala, *,
                  rango_pk,longitud_hoja_m,terreno_puntos,zonas=None,elementos=None,
                  spt=None,muestras=None,laboratorio=None,unidades_originales=None,huella_proyecto="",
                  formatos=('dxf','png','pdf')):
    """ZIP de hojas independientes DXF/PNG/SVG y PDF multipagina.

    Las escalas son las seleccionadas por el usuario; si una hoja no cabe,
    se rechaza el paquete completo en vez de modificar la escala sin aviso.
    """
    from matplotlib.backends.backend_pdf import PdfPages
    from contextlib import nullcontext
    from perfil_geologico.servicios.control_dxf import verificar_dxf
    hojas=intervalos_hojas(rango_pk,longitud_hoja_m,max_hojas=30)
    formatos=tuple(dict.fromkeys(formatos))
    if not formatos or set(formatos)-{'dxf','png','pdf','svg'}:
        raise ValueError("Formatos de paquete no validos.")
    escalas=(float(proyecto.escala_horizontal),float(proyecto.escala_vertical))
    salida=BytesIO(); pdf=BytesIO(); manifest=[]
    with ZipFile(salida,'w',ZIP_DEFLATED) as z, (PdfPages(pdf) if 'pdf' in formatos else nullcontext(None)) as paginas:
        for i,rango in enumerate(hojas,1):
            s,d,t,c,zs,es=recortar_hoja(sondeos,dpsh,terreno_puntos,contactos,zonas,elementos,rango)
            pr=deepcopy(proyecto)
            pr.exportacion.update(hoja=f"{i} de {len(hojas)}",escalas_independientes=True,modo_encaje='escala_fija')
            extras=dict(terreno_puntos=t,spt=spt,muestras=muestras,laboratorio=laboratorio,
                        unidades_originales=unidades_originales,elementos=es,huella_proyecto=huella_proyecto)
            args=(pr,s,intervalos,unidades,c,d,lecturas,escala)
            ficha={'hoja':i,'pk_inicio_m':rango[0],'pk_fin_m':rango[1],'controles':{}}
            pref=f"hoja_{i:02d}"
            try:
                if 'dxf' in formatos:
                    raw=contactos_a_dxf(c,zs,proyecto=pr,sondeos=s,dpsh=d,lecturas_dpsh=lecturas,
                        intervalos=intervalos,unidades=unidades,rango_pk=rango,escala_dpsh=escala,**extras)
                    control=verificar_dxf(raw,pr,s,d,zs,spt=spt,muestras=muestras,laboratorio=laboratorio,terreno_puntos=t)
                    if not control['correcto']: raise ValueError(str(control['errores']))
                    ficha['controles']['dxf']=control
                    from perfil_geologico.servicios.papel_dxf import dxf_con_plano_comun
                    comun={}
                    raw=dxf_con_plano_comun(raw,*args,zonas=zs,rango_pk=rango,
                        escala_papel=escalas,control=comun,**extras)
                    control=verificar_dxf(raw,pr,s,d,zs,spt=spt,muestras=muestras,laboratorio=laboratorio,terreno_puntos=t)
                    if not control['correcto']: raise ValueError(str(control['errores']))
                    if not all(np.isclose(comun.get('escalas_efectivas',{}).get(k,np.nan),v,rtol=1e-7)
                               for k,v in zip(('horizontal','vertical'),escalas)):
                        raise ValueError("Escalas de la composicion comun incoherentes.")
                    ficha['controles']['dxf']=control
                    ficha['controles']['dxf']['plano_comun']=comun
                    z.writestr(pref+'.dxf',raw)
                for fmt in ('png','svg'):
                    if fmt in formatos:
                        control={}
                        raw=figura_perfil_imagen(*args,zonas=zs,rango_pk=rango,formato=fmt,
                            escala_papel=escalas,control_grafico=control,**extras)
                        ficha['controles'][fmt]=control
                        z.writestr(pref+'.'+fmt,raw)
                if paginas is not None:
                    control={}
                    _figura_perfil_documento(*args,zonas=zs,rango_pk=rango,formato='pdf',
                        escala_papel=escalas,control_grafico=control,pdf_paginas=paginas,**extras)
                    ficha['controles']['pdf']=control
            except Exception as exc:
                raise ValueError(f"Hoja {i} (PK {rango[0]:g}–{rango[1]:g}): {exc}") from exc
            for fmt,control in ficha['controles'].items():
                e=control.get('escalas_efectivas',{})
                if not all(np.isclose(e.get(k,np.nan),v,rtol=1e-7) for k,v in zip(('horizontal','vertical'),escalas)):
                    raise ValueError(f"Escalas inconsistentes en hoja {i}, formato {fmt}.")
            manifest.append(ficha)
        z.writestr('hojas.json',json.dumps({'escalas':dict(horizontal=escalas[0],vertical=escalas[1]),
            'sha256_estado_canonico':huella_proyecto,'hojas':manifest,
            'nota':'Cortes de presentacion, no nuevas mediciones. Impresion al 100 %. Revisar avisos graficos.'},
            ensure_ascii=False,indent=2))
    if 'pdf' in formatos:
        with ZipFile(salida,'a',ZIP_DEFLATED) as z: z.writestr('perfil_hojas.pdf',pdf.getvalue())
    return salida.getvalue()
