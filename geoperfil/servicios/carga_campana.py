"""Recepción de libros independiente del ciclo de vida de los widgets."""


def recibir_archivos(estado, clave):
    """Callback: copia los bytes al almacén; no cambia el widget ni fuerza un rerun."""
    almacen = dict(estado.get("archivos_campana", {}))
    conflictos = {}
    for archivo in estado.get(clave) or []:
        contenido = bytes(archivo.getvalue())
        if archivo.name in almacen and almacen[archivo.name] != contenido:
            conflictos[archivo.name] = contenido
        else:
            almacen[archivo.name] = contenido
    estado["archivos_campana"] = almacen
    estado["conflictos_campana"] = conflictos


def resolver_conflictos(estado, sustituir=False):
    """Solo una acción expresa puede sustituir un original del almacén de entrada."""
    if sustituir:
        almacen = dict(estado.get("archivos_campana", {}))
        almacen.update(estado.get("conflictos_campana", {}))
        estado["archivos_campana"] = almacen
    estado.pop("conflictos_campana", None)
    estado["carga_revision"] = estado.get("carga_revision", 0) + 1
