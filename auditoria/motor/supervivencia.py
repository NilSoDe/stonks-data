"""Escenarios de supervivencia B y C de F2.0 §4.9 en la cartera (F2.6).

Las fichas sin serie verificada (F2.3: sin precio, truncadas, identidad dudosa) entran como señales sintéticas en su
día de entrada, compiten por efectivo y huecos como una operación real (mismo tamaño, mismas comisiones, mismo filtro
IWM, mismo control de "ya en cartera" por CIK) y salen a las 21 sesiones con una rentabilidad supuesta, no observada.
El precio sintético va en línea recta de 100 en la apertura de entrada a 100 x (1 + r) en el cierre de salida, para que
la pérdida no aparezca de golpe en la curva. Una pérdida del 100 % se representa con un precio residual de 0,01
(el motor trata un precio nulo como dato ausente).
"""
from bisect import bisect_left

import numpy as np

PREFIJO = "__SINT__"
SESIONES = 21
PRECIO = 100.0


class SerieSintetica:
    def __init__(self, cal, i0, r):
        n = len(cal)
        c = np.full(n, PRECIO)
        for t in range(i0, n):
            k = min(t - i0, SESIONES)
            c[t] = max(PRECIO * (1 + r * k / SESIONES), 0.01)
        o = np.concatenate([[PRECIO], c[:-1]])
        o[i0] = PRECIO
        self.fechas = list(cal)
        self.open_n, self.close_n = o, c
        self.close_tr = c.copy()
        self.close_aj = c.copy()
        self.high_n = np.maximum(o, c)
        self.low_n = np.minimum(o, c)
        self.splits = []


def almacen_con_sinteticas(almacen, cal, sinteticas):
    """sinteticas: símbolo -> (i0, rentabilidad). Devuelve un almacén que sirve las series sintéticas y delega el resto."""
    cache = {}

    def a(sym):
        if sym in sinteticas:
            if sym not in cache:
                cache[sym] = SerieSintetica(cal, *sinteticas[sym])
            return cache[sym]
        return almacen(sym)
    return a


def senales(filas, cal, incluir, rentabilidad):
    """filas: fichas ausentes de F2.3 (mail, ticker, cik, categoria, año, dia_entrada, ...).
    incluir(fila) -> bool; rentabilidad(fila) -> r. Devuelve señales para el motor y el mapa de series sintéticas."""
    sen, sint = [], {}
    for k, f in enumerate(filas):
        if not incluir(f):
            continue
        i = bisect_left(cal, f["dia_entrada"])
        if i >= len(cal):
            continue
        sym = f"{PREFIJO}{k:05d}"
        r = rentabilidad(f)
        sint[sym] = (i, r)
        sen.append({"clave": (f["mail"], f["ticker"]), "simbolo": sym, "cik": f["cik"], "mail": f["mail"], "i0": i,
                    "sintetica": True, "categoria": f["categoria"], "rentabilidad_supuesta": r})
    return sen, sint


def es_sintetica(op):
    return op["s"]["simbolo"].startswith(PREFIJO)
