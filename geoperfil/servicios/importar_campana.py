"""Adaptador de libros de campana a GeoPerfil.

No ejecuta formulas ni macros; conserva trazabilidad por archivo/hoja/fila.
Las estaciones se expresan como PK acumulado (m) y cota real (m).
Los golpes del penetrometro se conservan sin atribuirles norma DPSH.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import math
import json
import re
import unicodedata
from typing import Mapping

import pandas as pd
import openpyxl
from zipfile import BadZipFile
from openpyxl.utils.exceptions import InvalidFileException

from perfil_geologico.servicios.datos_demo import crear_datos_demo
from perfil_geologico.utiles.validacion import validar_datos

PALETA = ('#D1A979','#9DAF93','#C7B68C','#929CA9','#BE9D81','#9CA7B4','#DDC799','#9EB4AE')
LIBROS = ('PERFIL1','BKFL','DPRG','ISPT','ListadoLab')


def _norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s).strip().lower()) if not unicodedata.combining(c))


def _numero(v, campo, fila, archivo, *, permitir_vacio=False):
    if v is None or (isinstance(v, str) and not v.strip()):
        if permitir_vacio:
            return None
        raise ValueError(f'{archivo}, fila {fila}: {campo} vacio (el cero es un valor valido).')
    try:
        result = float(v.strip().replace(' ', '').replace(',', '.') if isinstance(v,str) else v)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{archivo}, fila {fila}: {campo} no numerico ({v!r}).') from exc
    if not math.isfinite(result):
        raise ValueError(f'{archivo}, fila {fila}: {campo} no finito.')
    return result


def _es_rechazo_spt(valor):
    """Equivalencia literal R/RECHAZO, sin confundir rechazo con cero golpes."""
    return isinstance(valor, str) and _norm(valor).strip().rstrip('.') in {'r', 'rechazo'}


def _golpe_spt(valor, campo, fila, archivo):
    """Devuelve (numero o None, estado) preservando el rechazo como cualitativo."""
    if _es_rechazo_spt(valor):
        return None, 'rechazo'
    numero = _numero(valor, campo, fila, archivo, permitir_vacio=True)
    if numero is None:
        return None, 'sin_dato'
    if numero < 0:
        raise ValueError(f'{archivo}, fila {fila}: {campo} no puede tener golpes negativos.')
    return numero, 'registrado'


def _texto_original(valor):
    """Conserva el valor legible de la celda, diferenciando 0 de vacio."""
    return '' if valor is None else str(valor)


def _cabecera_columnas(row):
    used = Counter()
    cols=[]
    for j, val in enumerate(row):
        key=str(val).strip() if val is not None and str(val).strip() else f'Columna_{j+1}'
        used[key] += 1
        cols.append(key if used[key]==1 else f'{key}__{used[key]}')
    return cols


def _filas(contenido: bytes, nombre: str):
    if len(contenido) > 15*1024*1024:
        raise ValueError(f'{nombre}: libro demasiado grande (limite 15 MB).')
    if len(contenido)<4 or contenido[:2]!=b'PK':
        raise ValueError(f'{nombre}: no es un libro XLSX valido.')
    try:
        wb=openpyxl.load_workbook(BytesIO(contenido), read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, InvalidFileException, OSError, KeyError) as exc:
        raise ValueError(f'{nombre}: libro XLSX dañado o no válido.') from exc
    try:
        ws=wb.worksheets[0]
        ws.reset_dimensions()
        data=ws.iter_rows(values_only=True)
        header=next(data, None)
        if not header:
            raise ValueError(f'{nombre}: no tiene encabezados.')
        # El informe "Listado de Suelos" incorpora una cabecera documental
        # antes de la tabla. Buscar solo en este formato y exigir los cuatro
        # campos identificadores; no inferir tipos a partir del nombre.
        fila_cabecera = 1
        if _norm(header[0]) == 'listado de suelos':
            requeridos = {'unidad geotecnica', 'descripcion muestra',
                          'ensayo geotecnia', 'profundidad inicial'}
            for nro in range(2, 31):
                valores = next(data, None)
                if valores is None:
                    break
                if any(isinstance(v, str) and v.startswith('=') for v in valores):
                    raise ValueError(f'{nombre}, fila {nro}: contiene formula; exporte valores antes de importar.')
                if requeridos.issubset({_norm(v) for v in valores if v is not None}):
                    header = valores
                    fila_cabecera = nro
                    break
            if fila_cabecera == 1:
                raise ValueError(f'{nombre}: Listado de Suelos sin cabecera de laboratorio válida en las primeras 30 filas.')
        encabezados=_cabecera_columnas(header)
        registros=[]
        for nro, values in enumerate(data,start=fila_cabecera+1):
            if nro>fila_cabecera+150000:
                raise ValueError(f'{nombre}: limite de 150000 filas superado.')
            if not any(v is not None and str(v).strip() for v in values):
                continue
            if any(isinstance(v,str) and v.startswith('=') for v in values):
                raise ValueError(f'{nombre}, fila {nro}: contiene formula; exporte valores antes de importar.')
            valores = list(values) + [None] * max(0, len(encabezados)-len(values))
            registros.append((nro,dict(zip(encabezados,valores))))
        return ws.title, encabezados, registros
    finally:
        wb.close()


def _v(registro, nombre, archivo):
    wanted=_norm(nombre)
    for k,v in registro.items():
        if _norm(k)==wanted:
            return v
    raise ValueError(f'{archivo}: falta la columna {nombre!r}.')


def _id(v, nombre, fila):
    s=str(v).strip().upper() if v is not None else ''
    if not s:
        raise ValueError(f'{nombre}, fila {fila}: identificador vacio.')
    return s


def _fecha(value):
    if value is None: return ''
    return value.isoformat() if hasattr(value,'isoformat') else str(value)


def importar_campana(archivos: Mapping[str,bytes]) -> tuple[dict[str,pd.DataFrame],list[str]]:
    """Admite los archivos independientemente del orden; exige PERFIL1.

    Retorna tablas del motor v0.7 + estaciones, SPT, muestras, laboratorio y fuentes.
    """
    registros={}
    fuentes=[]
    avisos=[]
    for nombre, contenido in archivos.items():
        hoja,columnas,items=_filas(bytes(contenido),nombre)
        cab={_norm(c) for c in columnas}
        es_perfil = ('estaciones' in cab or 'estacion' in cab) and {'distancia','cota'}.issubset(cab)
        if 'perfil' in nombre.casefold() and not es_perfil:
            raise ValueError(f'{nombre}: archivo de perfil; faltan cabeceras obligatorias Estacion/Estaciones, Distancia o Cota.')
        if es_perfil: clave='PERFIL1'
        elif {'profundidad inicial','profundidad final','estrato'}.issubset(cab): clave='BKFL'
        elif {'numero de golpes','profundidad','descripcion muestra'}.issubset(cab): clave='DPRG'
        elif {'ispt_inc1','ispt_pen1','spt (valores centrales)'}.issubset(cab): clave='ISPT'
        elif {'unidad geotecnica','ensayo geotecnia'}.issubset(cab): clave='ListadoLab'
        else:
            raise ValueError(f'{nombre}: no se identifica ninguno de los cinco formatos por sus encabezados.')
        if clave in registros:
            if clave == 'PERFIL1':
                raise ValueError('Hay varios archivos candidatos de perfil; seleccione solo uno.')
            raise ValueError(f'Hay dos archivos de tipo {clave}; seleccione solo uno.')
        registros[clave]=items
        fuentes.append({'archivo':nombre,'tipo':clave,'hoja':hoja,'filas':len(items),
                        'sha256':sha256(contenido).hexdigest()})
    if 'PERFIL1' not in registros:
        raise ValueError('Falta PERFIL1 (archivo de perfil), obligatorio para posiciones y cotas.')
    estaciones=[]
    ids=set()
    for n, row in registros['PERFIL1']:
        idrec=_id(_v(row,'Estación' if any(_norm(k)=='estacion' for k in row) else 'ESTACIONES','PERFIL1'), 'PERFIL1',n)
        es_sta = idrec == 'STA'
        if not es_sta and idrec in ids:
            raise ValueError(f'PERFIL1: identificador repetido {idrec}.')
        if not es_sta:
            ids.add(idrec)
        pk=_numero(_v(row,'Distancia','PERFIL1'),'Distancia',n,'PERFIL1')
        z=_numero(_v(row,'Cota','PERFIL1'),'Cota',n,'PERFIL1')
        if pk<0: raise ValueError(f'PERFIL1, fila {n}: PK negativo.')
        estaciones.append({'reconocimiento':idrec,'pk_m':pk,'cota_m':z,
                           'tipo_punto':'terreno' if idrec=='STA' else 'reconocimiento','archivo':'PERFIL1','fila':n})
    if not estaciones: raise ValueError('PERFIL1 no contiene estaciones.')
    distancias=[x['pk_m'] for x in estaciones]
    if any(b < a for a,b in zip(distancias,distancias[1:])):
        avisos.append('PERFIL1: las estaciones se ordenaron por PK acumulado.')
    estaciones.sort(key=lambda x:x['pk_m'])
    if len(set(distancias))<len(distancias):
        avisos.append('PERFIL1: existen estaciones en el mismo PK; revise si es intencionado.')
    if max(distancias)<=min(distancias):
        raise ValueError('PERFIL1: la longitud del perfil debe ser positiva.')
    for pk in set(distancias):
        cotas = [p['cota_m'] for p in estaciones if p['pk_m'] == pk]
        if max(cotas) - min(cotas) > 1e-5:
            raise ValueError(f'PERFIL1: cotas incompatibles en el PK {pk:g} m.')
    ubicaciones={p['reconocimiento']:p for p in estaciones if p['tipo_punto'] != 'terreno'}
    sondeos_info={}
    sin_ubicacion=[]
    fuentes_por_tipo={f['tipo']:f for f in fuentes}

    def validar_reconocimiento(idrec, fuente, n, row):
        if idrec == 'STA':
            raise ValueError(f'{fuente}, fila {n}: STA es un punto topografico, no un reconocimiento de campo.')
        if idrec not in ubicaciones:
            origen=fuentes_por_tipo[fuente]
            motivo='No figura en PERFIL1; registro conservado sin ubicacion y excluido del perfil.'
            avisos.append(f"{origen['archivo']} ({fuente}), hoja {origen['hoja']}, fila {n}: {idrec} no figura en PERFIL1. No se representa.")
            sin_ubicacion.append({
                'reconocimiento':idrec, 'tipo_archivo':fuente,
                'archivo':origen['archivo'], 'hoja':origen['hoja'], 'fila':n,
                'motivo':motivo,
                'datos_originales':json.dumps(row,ensure_ascii=False,default=_fecha),
            })
            return False
        if ubicaciones[idrec]['tipo_punto']=='terreno':
            raise ValueError(f'{fuente}, fila {n}: {idrec} es un punto topografico, no un reconocimiento de campo.')
        return True
    intervalos=[]
    unidad_detalles={}
    for n,row in registros.get('BKFL',[]):
        idrec=_id(_v(row,'Descripción Muestra','BKFL'),'BKFL',n)
        if not validar_reconocimiento(idrec,'BKFL',n,row):
            continue
        desde=_numero(_v(row,'Profundidad inicial','BKFL'),'Profundidad inicial',n,'BKFL')
        hasta=_numero(_v(row,'Profundidad final','BKFL'),'Profundidad final',n,'BKFL')
        if desde<0 or hasta<=desde: raise ValueError(f'BKFL, fila {n}: intervalo de profundidad incorrecto.')
        estrato=_v(row,'Estrato','BKFL')
        estrato_limpio = str(estrato).strip() if estrato is not None else ''
        if not estrato_limpio: raise ValueError(f'BKFL, fila {n}: codigo de estrato vacio.')
        codigo=f'EST_{estrato_limpio}'
        nombre=str(_v(row,'Descripción','BKFL') or codigo).strip()
        descripcion=str(row.get('Descripción__2') or nombre).strip()
        if codigo not in unidad_detalles:
            unidad_detalles[codigo]=nombre
        elif unidad_detalles[codigo]!=nombre:
            avisos.append(f'BKFL: el estrato {codigo} tiene descripciones diferentes; revise correspondencia.')
        intervalos.append({'sondeo_id':idrec,'desde_m':desde,'hasta_m':hasta,'unidad_id':codigo,
                           'descripcion':descripcion,'archivo':'BKFL','fila':n})
        sondeos_info[idrec]=max(sondeos_info.get(idrec,0.0),hasta)
    sondeos=[]
    for idrec,prof in sondeos_info.items():
        p=ubicaciones[idrec]
        # Se conserva la tabla histórica Sondeos como catálogo de columnas litológicas.
        tipo = 'Calicata' if re.match(r'^C(?:$|[-_\s]|\d)', idrec) or idrec.startswith('CALICATA') else 'Sondeo'
        sondeos.append({'sondeo_id':idrec,'x_m':p['pk_m'],'y_m':0.0,
                        'cota_boca_m':p['cota_m'],'profundidad_m':prof,
                        'descripcion':f'{tipo} - BKFL','tipo_reconocimiento':tipo})
    if not sondeos: avisos.append('No se han importado intervalos BKFL de sondeos o calicatas; el perfil puede mostrar terreno y penetraciones sin columnas litologicas.')
    unidades=[{'unidad_id':codigo,'nombre':nombre,'orden':i,'color':PALETA[(i-1)%len(PALETA)]}
             for i,(codigo,nombre) in enumerate(unidad_detalles.items(),start=1)]
    penetraciones={}
    lecturas=[]
    for n,row in registros.get('DPRG',[]):
        idrec=_id(_v(row,'Descripción Muestra','DPRG'),'DPRG',n)
        if not validar_reconocimiento(idrec,'DPRG',n,row):
            continue
        prof=_numero(_v(row,'Profundidad','DPRG'),'Profundidad',n,'DPRG')
        golpe=_numero(_v(row,'Número de Golpes','DPRG'),'Numero de Golpes',n,'DPRG')
        if prof<0 or golpe<0: raise ValueError(f'DPRG, fila {n}: profundidades y golpes deben ser >= 0.')
        if idrec not in penetraciones:
            p=ubicaciones[idrec]
            penetraciones[idrec]={'ensayo_id':idrec,'x_m':p['pk_m'],'y_m':0.,
                         'cota_inicio_m':p['cota_m'],'profundidad_m':prof,
                         'fecha':_fecha(_v(row,'Fecha Entrada','DPRG')),
                         'tipo_ensayo':'PENETROMETRO (subtipo no confirmado)'}
        penetraciones[idrec]['profundidad_m']=max(penetraciones[idrec]['profundidad_m'],prof)
        lecturas.append({'ensayo_id':idrec,'profundidad_m':prof,'n20':golpe,
                         'estado':'registrado','observaciones':'Golpes originales DPRG; subtipo por confirmar',
                         'archivo':'DPRG','fila':n})
    if penetraciones:
        avisos.append('DPRG: el subtipo de penetracion no esta documentado. Se muestran golpes/20 cm sin asumir norma DPSH ni rechazo.')
    sptraw={}
    def _spt(n,row,fuente,overwrite=False):
        idrec=_id(_v(row,'Descripción Muestra',fuente),fuente,n)
        if not validar_reconocimiento(idrec,fuente,n,row):
            return
        profundidad=_numero(_v(row,'Profundidad inicial',fuente),'Profundidad inicial',n,fuente)
        if profundidad<0: raise ValueError(f'{fuente}, fila {n}: profundidad negativa.')
        golpes=[]
        estados=[]
        originales=[]
        for i in range(1,5):
            original=_v(row,f'ISPT_INC{i}',fuente)
            valor,estado=_golpe_spt(original,f'ISPT_INC{i}',n,fuente)
            golpes.append(valor)
            estados.append(estado)
            originales.append(_texto_original(original))
        llave=(idrec,round(profundidad,5))
        central_original=_v(row,'SPT (valores centrales)',fuente)
        central,central_estado=_golpe_spt(central_original,'SPT central',n,fuente)
        rechazo=any(estado=='rechazo' for estado in estados) or central_estado=='rechazo'
        asiento_original=row.get('ISPT_SEAT') if fuente=='ISPT' else None
        if _es_rechazo_spt(asiento_original):
            rechazo=True
        secuencia_original=_texto_original(row.get('Valores ensayos')) if fuente=='ISPT' else ''
        if llave in sptraw and not overwrite:
            anterior=sptraw[llave]
            if (tuple(golpes),tuple(estados),central_estado) != (
                tuple(anterior['golpes']),tuple(anterior['estados']),anterior['central_estado']
            ):
                avisos.append(f'{fuente}, fila {n}: SPT duplicado con golpes distintos ({idrec}, {profundidad:g} m). Se mantiene ISPT.')
            return
        if all(estado=='sin_dato' for estado in estados):
            avisos.append(f'{fuente}, fila {n}: SPT sin incrementos documentados.')
        if central is not None and golpes[1] is not None and golpes[2] is not None and abs(central-(golpes[1]+golpes[2]))>.01:
            avisos.append(f'{fuente}, fila {n}: N central no coincide con incrementos 2+3; se conservan ambos.')
        if rechazo and central is not None:
            avisos.append(f'{fuente}, fila {n}: hay rechazo SPT pero N central numerico; se mantienen ambos valores originales sin reinterpretar.')
        sptraw[llave]={'id':idrec,'prof':profundidad,'golpes':golpes,'estados':estados,
                       'originales':originales,'central':central,'central_estado':central_estado,
                       'central_original':_texto_original(central_original),
                       'rechazo':rechazo,'origen':fuente,'fila':n,
                       'secuencia_original':secuencia_original,
                       'asiento_original':_texto_original(asiento_original),
                       'espesor_ensayo_mm':(_numero(row.get('Espesor en milímetros'),
                                         'Espesor en milimetros',n,fuente,permitir_vacio=True)
                                         if fuente=='ISPT' else None),
                       'pen':[(_numero(_v(row,f'ISPT_PEN{i}',fuente),f'ISPT_PEN{i}',n,fuente,permitir_vacio=True)
                               if fuente=='ISPT' else None) for i in range(1,5)]}
    for n,row in registros.get('ISPT',[]): _spt(n,row,'ISPT',True)
    laboratorio=[]
    muestras=[]
    labs_raw=[]
    for n,row in registros.get('ListadoLab',[]):
        idrec=_id(_v(row,'Descripción Muestra','ListadoLab'),'ListadoLab',n)
        if not validar_reconocimiento(idrec,'ListadoLab',n,row):
            continue
        tipo=str(_v(row,'Ensayo geotecnia','ListadoLab') or '').strip().upper()
        prof=_numero(_v(row,'Profundidad inicial','ListadoLab'),'Profundidad inicial',n,'ListadoLab')
        if prof<0: raise ValueError(f'ListadoLab, fila {n}: profundidad negativa.')
        if tipo=='SPT': _spt(n,row,'ListadoLab')
        ug=str(_v(row,'Unidad geotécnica','ListadoLab') or '').strip()
        out={'reconocimiento':idrec,'profundidad_m':prof,'tipo':tipo,'unidad_geotecnica':ug,
             'uscs':str(row.get('Clasificación USCS') or '').strip(),
             'finos_pct':_numero(row.get('Tamiz Finos'),'Finos',n,'ListadoLab',permitir_vacio=True),
             'll_pct':_numero(row.get('LL'),'LL',n,'ListadoLab',permitir_vacio=True),
             'lp_pct':_numero(row.get('LP'),'LP',n,'ListadoLab',permitir_vacio=True),
             'ip_pct':_numero(row.get('IP'),'IP',n,'ListadoLab',permitir_vacio=True),
             'sulfatos_mg_kg':_numero(row.get('Sulfatos (mg/kg de suelo) Media.'),'Sulfatos',n,'ListadoLab',permitir_vacio=True),
             'rcs_kpa':_numero(row.get('RCS (kpa)'),'RCS (kPa)',n,'ListadoLab',permitir_vacio=True),
             'densidad_seca_kn_m3':_numero(row.get('Densidad Seca Kn/m3'),'Densidad seca',n,'ListadoLab',permitir_vacio=True),
             'densidad_humeda_kn_m3':_numero(row.get('Densidad Húmeda KN/m3'),'Densidad humeda',n,'ListadoLab',permitir_vacio=True),
             'humedad_pct':_numero(row.get('Humedad'),'Humedad',n,'ListadoLab',permitir_vacio=True),
             'phi_cd_grados':_numero(row.get('Ángulo de Rozamiento con denaje'),'Angulo rozamiento',n,'ListadoLab',permitir_vacio=True),
             'cohesion_cd_kpa':_numero(row.get('Cohesión KPa con drenaje'),'Cohesion',n,'ListadoLab',permitir_vacio=True),
             'archivo':'ListadoLab','fila':n}
        laboratorio.append(out)
        labs_raw.append({'archivo':'ListadoLab','fila':n, **{k:_fecha(v) for k,v in row.items()}})
        if tipo!='SPT': muestras.append(out.copy())
    if not registros.get('ISPT') and any(r['tipo']=='SPT' for r in laboratorio):
        avisos.append('ISPT no incluido: los SPT proceden de ListadoLab, sin incrementos de penetracion documentados.')
    spt=[]
    for _,it in sorted(sptraw.items()):
        p=ubicaciones[it['id']]
        def token(valor, estado):
            if estado=='rechazo': return 'R'
            if valor is None: return '?'
            return str(int(valor)) if valor.is_integer() else f'{valor:g}'
        ultima=max((i for i,s in enumerate(it['estados']) if s!='sin_dato'),default=-1)
        secuencia='/'.join(token(v,s) for v,s in zip(it['golpes'][:ultima+1],it['estados'][:ultima+1]))
        if not secuencia:
            secuencia=it['secuencia_original'] or '?'
        referencia=next((f for f in fuentes if f['tipo']==it['origen']),{})
        spt.append({'sondeo_id':it['id'],'profundidad_m':it['prof'],'pk_m':p['pk_m'],
                    'cota_m':p['cota_m']-it['prof'],'secuencia':secuencia,'n_central':it['central'],
                    **{f'inc{i}':it['golpes'][i-1] for i in range(1,5)},
                    **{f'pen{i}_mm':it['pen'][i-1] for i in range(1,5)},
                    'archivo':it['origen'],'fila':it['fila'],
                    'estado':'rechazo' if it['rechazo'] else 'registrado',
                    'rechazo':it['rechazo'],
                    'n_central_estado':it['central_estado'],
                    'n_central_original':it['central_original'],
                    'secuencia_original':it['secuencia_original'],
                    'ispt_seat_original':it['asiento_original'],
                    'espesor_ensayo_mm':it['espesor_ensayo_mm'],
                    'archivo_origen':referencia.get('archivo',it['origen']),
                    'hoja_origen':referencia.get('hoja',''),
                    **{f'inc{i}_estado':it['estados'][i-1] for i in range(1,5)},
                    **{f'inc{i}_original':it['originales'][i-1] for i in range(1,5)}})
    # Tablas de v0.7 con su esquema original para compatibilidad.
    base=crear_datos_demo()
    def tabla(nombre,rows):
        columnas=list(base[nombre].columns)
        extra=[c for r in rows for c in r if c not in columnas]
        return pd.DataFrame(rows,columns=columnas+list(dict.fromkeys(extra)))
    datos={
        'Sondeos':tabla('Sondeos',sondeos),
        'Intervalos':tabla('Intervalos',intervalos),
        'Unidades':tabla('Unidades',unidades),
        'Ensayos_DPSH':tabla('Ensayos_DPSH',list(penetraciones.values())),
        'Lecturas_DPSH':tabla('Lecturas_DPSH',lecturas),
        'Eje':pd.DataFrame([{'orden':1,'x_m':0.0,'y_m':0.},
                           {'orden':2,'x_m':max(distancias),'y_m':0.}]),
        'Estaciones':pd.DataFrame(estaciones,columns=['reconocimiento','pk_m','cota_m','tipo_punto','archivo','fila']),
        'SPT':pd.DataFrame(spt,columns=['sondeo_id','profundidad_m','pk_m','cota_m','secuencia','n_central',
                 'inc1','inc2','inc3','inc4','pen1_mm','pen2_mm','pen3_mm','pen4_mm','archivo','fila',
                 'estado','rechazo','n_central_estado','n_central_original','secuencia_original',
                 'ispt_seat_original','espesor_ensayo_mm','archivo_origen','hoja_origen',
                 *[f'inc{i}_estado' for i in range(1,5)],
                 *[f'inc{i}_original' for i in range(1,5)]]),
        'Muestras':pd.DataFrame(muestras,columns=list(laboratorio[0]) if laboratorio else [
            'reconocimiento','profundidad_m','tipo','unidad_geotecnica','uscs','finos_pct',
            'll_pct','lp_pct','ip_pct','sulfatos_mg_kg','rcs_kpa','densidad_seca_kn_m3','densidad_humeda_kn_m3','humedad_pct','phi_cd_grados','cohesion_cd_kpa','archivo','fila']),
        'Laboratorio':pd.DataFrame(laboratorio,columns=list(laboratorio[0]) if laboratorio else [
            'reconocimiento','profundidad_m','tipo','unidad_geotecnica','uscs','finos_pct','ll_pct',
            'lp_pct','ip_pct','sulfatos_mg_kg','rcs_kpa','densidad_seca_kn_m3','densidad_humeda_kn_m3','humedad_pct','phi_cd_grados','cohesion_cd_kpa','archivo','fila']),
        'Laboratorio_original':pd.DataFrame(labs_raw),
        'Fuentes':pd.DataFrame(fuentes,columns=['archivo','tipo','hoja','filas','sha256']),
    }
    if sin_ubicacion:
        datos['Reconocimientos_sin_ubicacion']=pd.DataFrame(sin_ubicacion)
    errores, warnings=validar_datos(*(datos[x] for x in ('Sondeos','Intervalos','Unidades','Ensayos_DPSH','Lecturas_DPSH')))
    if errores: raise ValueError('Datos importados incompatibles: '+'; '.join(errores))
    orden_unidades = dict(zip(datos['Unidades']['unidad_id'].astype(str), datos['Unidades']['orden'].astype(int)))
    for sondeo_id, grupo in datos['Intervalos'].groupby('sondeo_id'):
        secuencia = grupo.sort_values('desde_m')['unidad_id'].astype(str).tolist()
        inversiones = [
            (superior, inferior)
            for superior, inferior in zip(secuencia, secuencia[1:])
            if superior != inferior and orden_unidades.get(inferior, 0) <= orden_unidades.get(superior, 0)
        ]
        if inversiones:
            avisos.append(
                f'{sondeo_id}: secuencia no monotona respecto al orden de unidades; '
                'revise lentejones, repeticiones o el orden estratigrafico en Unidades.'
            )
    return datos,avisos+warnings

