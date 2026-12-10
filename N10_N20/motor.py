"""Correlaciones del libro Correlaciones_N10.xlsx, sin correcciones implícitas."""
import csv
import math
from bisect import bisect_left
from pathlib import Path
from statistics import linear_regression

VERSION = '1.0.0'
ROOT = Path(__file__).resolve().parent
with (ROOT / 'tabla.csv').open(encoding='utf-8', newline='') as f:
    reader = csv.reader(f)
    HEADERS = next(reader)[1:]
    TABLE = tuple(tuple(map(float, r)) for r in reader)
X = tuple(r[0] for r in TABLE)
assert X == tuple(range(1, 26)) + tuple(range(51, 76))
FIT = tuple(linear_regression(X[25:], [r[j] for r in TABLE[25:]]) for j in range(1, 7))


def calculate(raw):
    """Devuelve N10 usado, seis valores, método y aviso; conserva el dato original fuera del motor."""
    empty = (None,) * 6
    if raw is None or not str(raw).strip():
        return None, empty, 'Vacío', ''
    try:
        x = float(str(raw).strip().replace(',', '.'))
    except (ValueError, TypeError, OverflowError):
        return None, empty, 'Inválido', 'Introducir un número.'
    if not math.isfinite(x) or x < 0 or 0 < x < 1:
        return None, empty, 'Inválido', 'Solo cero o valores desde 1; número finito.'
    n = min(x, 100.)
    if n == 0:
        return n, (0.,) * 6, 'Cero', ''
    if n > 75:
        warning = ('N10 > 100: limitado a 100. ' if x > 100 else '') + 'Extrapolación 51–75; sin datos originales.'
        return n, tuple(a + b*n for b, a in FIT), 'Extrapolado', warning
    i = bisect_left(X, n)
    if X[i] == n:
        values, method = TABLE[i][1:], 'Tabulado'
    else:
        lo, hi = TABLE[i-1], TABLE[i]
        t = (n-lo[0])/(hi[0]-lo[0])
        values = tuple(a+t*(b-a) for a,b in zip(lo[1:],hi[1:]))
        method = 'Interpolado (hueco)' if 25 < n < 51 else 'Interpolado'
    notes = []
    if method == 'Interpolado (hueco)': notes.append('Sin datos originales entre 25 y 51.')
    if 18 <= n <= 23: notes.append('Tramo no monótono 20–21.')
    if 12 <= n <= 13: notes.append('N30 repetido en 12–13.')
    if 62 < n < 64: notes.append('DPSH C anómalo en 63, conservado.')
    return n, values, method, ' '.join(notes)
