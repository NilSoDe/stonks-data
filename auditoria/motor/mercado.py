"""Filtro de mercado IWM (F2.3, módulo 8).

Las dos variantes aprobadas (D1), calculadas con el cierre ajustado por splits y dividendos de IWM (el mismo tipo de
cierre que usaba el original, "Adj Close") y su media simple de 200 sesiones:

- sin confirmación (Stonks Original): una sesión de entrada t permite compras si el cierre de t-1 está por encima de
  su media de 200 sesiones.
- confirmación de 3 cierres (Stonks Reconstruido, principal): se activa cuando t-1, t-2 y t-3 están por encima de su
  media, se desactiva cuando los tres están por debajo y si no mantiene el estado anterior. El estado inicial es el
  de la primera sesión con 3 medias calculadas.

Solo usa cierres anteriores a la sesión de entrada: estado_para(t) nunca lee el cierre de t.
"""
from bisect import bisect_left

import numpy as np


class FiltroIWM:
    def __init__(self, fechas, cierres):
        self.fechas = list(fechas)
        c = np.asarray(cierres, dtype=float)
        n = len(c)
        sma = np.full(n, np.nan)
        if n >= 200:
            cs = np.cumsum(np.insert(c, 0, 0.0))
            sma[199:] = (cs[200:] - cs[:-200]) / 200.0
        self.cierre, self.sma = c, sma
        self.encima = np.where(np.isnan(sma), np.nan, (c > sma).astype(float))
        # estado confirmado "al cierre de s": decide la sesión s+1
        est = np.full(n, np.nan)
        actual = None
        for s in range(n):
            if s < 2 or np.isnan(self.encima[s - 2]):
                continue
            tres = self.encima[s - 2:s + 1]
            if actual is None:
                actual = bool(tres[-1])
            if np.all(tres == 1):
                actual = True
            elif np.all(tres == 0):
                actual = False
            est[s] = float(actual)
        self.confirmado = est

    def _previa(self, dia_iso):
        i = bisect_left(self.fechas, dia_iso)  # sesiones con fecha < dia
        return i - 1

    def sin_confirmacion(self, dia_iso):
        s = self._previa(dia_iso)
        if s < 0 or np.isnan(self.encima[s]):
            return None, None
        return bool(self.encima[s]), self.fechas[s]

    def tres_cierres(self, dia_iso):
        s = self._previa(dia_iso)
        if s < 0 or np.isnan(self.confirmado[s]):
            return None, None
        return bool(self.confirmado[s]), self.fechas[s]

    def cambios(self, desde, hasta, variante="tres_cierres"):
        """Número de cambios de estado entre dos fechas (para el informe)."""
        f = self.tres_cierres if variante == "tres_cierres" else self.sin_confirmacion
        prev, n = None, 0
        for d in self.fechas:
            if d < desde or d > hasta:
                continue
            e, _ = f(d)
            if prev is not None and e is not None and e != prev:
                n += 1
            prev = e if e is not None else prev
        return n
