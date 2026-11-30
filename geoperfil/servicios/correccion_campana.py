"""Edicion reversible de la primera hoja de los libros de campana."""
from io import BytesIO
from hashlib import sha256

import openpyxl
import pandas as pd


def leer_tabla(contenido: bytes) -> pd.DataFrame:
    if len(contenido) > 15 * 1024 * 1024:
        raise ValueError('El libro supera el limite de 15 MB.')
    wb = openpyxl.load_workbook(BytesIO(contenido), read_only=True, data_only=False, keep_links=False)
    try:
        ws = wb.worksheets[0]
        ws.reset_dimensions()
        filas = []
        for i, fila in enumerate(ws.iter_rows(values_only=True), start=1):
            if i > 150001:
                raise ValueError('El libro supera el limite de 150000 filas de datos.')
            filas.append(['' if v is None else str(v) for v in fila])
        ancho = max((len(f) for f in filas), default=0)
        if not ancho:
            raise ValueError('La primera hoja esta vacia.')
        return pd.DataFrame([f + [''] * (ancho - len(f)) for f in filas],
                            index=range(1, len(filas) + 1),
                            columns=[openpyxl.utils.get_column_letter(i + 1) for i in range(ancho)])
    finally:
        wb.close()


def corregir_libro(original: bytes, tabla: pd.DataFrame, nombre: str) -> tuple[bytes, list[dict]]:
    """Aplica solo celdas modificadas y registra su posicion y valores originales."""
    base = leer_tabla(original)
    if tabla.shape != base.shape or list(tabla.columns) != list(base.columns):
        raise ValueError('No se pueden anadir ni eliminar filas o columnas.')
    wb = openpyxl.load_workbook(BytesIO(original), data_only=False, keep_links=False)
    try:
        ws = wb.worksheets[0]
        cambios = []
        for fila in range(len(base)):
            for col in range(len(base.columns)):
                antes = base.iat[fila, col]
                valor = tabla.iat[fila, col]
                despues = '' if pd.isna(valor) else str(valor)
                if antes == despues:
                    continue
                celda = ws.cell(fila + 1, col + 1)
                celda.value = despues if despues else None
                cambios.append({'archivo': nombre, 'hoja': ws.title, 'celda': celda.coordinate,
                                'fila': fila + 1, 'valor_original': antes, 'valor_corregido': despues,
                                'sha256_original': sha256(original).hexdigest()})
        salida = BytesIO()
        wb.save(salida)
        return salida.getvalue(), cambios
    finally:
        wb.close()
