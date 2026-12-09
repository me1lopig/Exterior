"""Etiquetas documentales: no modifican las claves internas de la geologia."""
import re

_EST=re.compile(r'\bEST_\d+\b',re.IGNORECASE)


def texto_publico(valor):
    texto=str(valor or '')
    if not _EST.search(texto): return texto
    texto=_EST.sub('',texto)
    return re.sub(r'\s{2,}',' ',texto).strip(' -·:/')


def unidad_publica(uid,nombres):
    clave=str(uid or '')
    nombre=texto_publico(nombres.get(clave,clave))
    if re.fullmatch(r'UG[-_ ]?\d+',clave,re.IGNORECASE) and not re.search(r'\b'+re.escape(clave)+r'\b',nombre,re.IGNORECASE):
        nombre=clave+' - '+nombre if nombre else clave
    return nombre or 'Unidad sin denominación'


def codigo_publico(uid,nombres):
    nombre=unidad_publica(uid,nombres)
    m=re.search(r'\bUG[-_ ]?\d+\b',nombre,re.IGNORECASE)
    return m.group(0) if m else nombre


def texto_unidad(valor,nombres):
    uid=str(valor or '')
    if _EST.fullmatch(uid):
        return unidad_publica(uid,nombres)
    return texto_publico(uid)
