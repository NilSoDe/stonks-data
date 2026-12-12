"""Acceso a series de precios para el motor de señales (F2.3).

Dos fuentes con la misma interfaz:
- SerieF22: series congeladas de F2.2 (carpeta privada, fuera del repositorio). Guardan OHLC y volumen nominales y el
  factor de splits posteriores; de ahí salen el cierre, el máximo y el volumen en base ajustada por splits (la base de
  Yahoo), que son los que usa el original para cocientes (máximo de 52 semanas, liquidez).
- SeriePKL: la caché original backtest/out/prices.pkl (Close, High y Volume ajustados por splits; Stock Splits), solo
  para el modo original y el puente de comparación.

Ninguna de las dos se modifica. Una serie solo se consulta con datos anteriores a la fecha de decisión (antes()).
"""
import csv
import gzip
from bisect import bisect_left, bisect_right
from pathlib import Path

import numpy as np


class SerieF22:
    fuente = "F2.2"

    def __init__(self, simbolo, ruta, splits=()):
        self.simbolo = simbolo
        self.splits = sorted(splits)  # [(fecha ISO, numerador / denominador)] del registro de splits de F2.2
        with gzip.open(ruta, "rt", newline="") as f:
            filas = list(csv.DictReader(f))
        self.fechas = [r["fecha"] for r in filas]

        def col(nombre):
            return np.array([float(r[nombre]) if r[nombre] not in ("", None) else np.nan for r in filas], dtype=float)

        self.open_n = col("open_nominal")
        self.high_n = col("high_nominal")
        self.low_n = col("low_nominal")
        self.close_n = col("close_nominal")
        self.vol_n = col("volumen_nominal")
        self.factor = col("factor_splits_posterior")
        # La base ajustada sale del cierre ajustado por splits guardado en F2.2 (precisión completa) y de los cocientes
        # nominales del mismo día. No se divide por el factor: está redondeado a 6 decimales y, tras contrasplits
        # acumulados muy grandes, pierde precisión o vale 0 en fechas antiguas (62 series).
        self.close_aj = col("close_ajustado_splits")
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(self.close_n > 0, self.close_aj / self.close_n, np.nan)  # = 1 / factor
            self.high_aj = self.high_n * r
            self.vol_aj = np.where(r > 0, self.vol_n / r, np.nan)
        self.close_tr = col("close_ajustado_splits_dividendos")

    def antes(self, dia_iso):
        """Número de sesiones con fecha estrictamente anterior a dia_iso."""
        return bisect_left(self.fechas, dia_iso)

    def hasta(self, dia_iso):
        return bisect_right(self.fechas, dia_iso)

    def cotiza(self, dia_iso):
        i = bisect_left(self.fechas, dia_iso)
        return i < len(self.fechas) and self.fechas[i] == dia_iso

    def splits_entre(self, desde_iso, hasta_iso):
        """Producto de los splits registrados con fecha en (desde, hasta] (razones exactas del registro de F2.2)."""
        f = 1.0
        for d, r in self.splits:
            if desde_iso < d <= hasta_iso:
                f *= r
        return f

    def factor_en(self, dia_iso):
        """Producto de los splits con fecha posterior a dia_iso (factor de la última sesión <= dia_iso)."""
        i = self.hasta(dia_iso)
        if i == 0:
            return float(self.factor[0]) if len(self.factor) else 1.0
        return float(self.factor[i - 1])


class SeriePKL:
    fuente = "prices.pkl"

    def __init__(self, simbolo, df):
        self.simbolo = simbolo
        self.df = df
        self.fechas = [f"{d:%Y-%m-%d}" for d in df.index]

    def antes(self, dia_iso):
        return bisect_left(self.fechas, dia_iso)

    def cotiza(self, dia_iso):
        i = bisect_left(self.fechas, dia_iso)
        return i < len(self.fechas) and self.fechas[i] == dia_iso

    def splits_despues(self, dia_iso):
        """Producto de los Stock Splits con fecha posterior a dia_iso (como upside_at del original)."""
        if "Stock Splits" not in self.df.columns:
            return 1.0
        f = 1.0
        sp = self.df["Stock Splits"].to_numpy()
        for d, r in zip(self.fechas, sp):
            if d > dia_iso and r > 0:
                f *= float(r)
        return f


class AlmacenF22:
    """Carga perezosa de las series privadas de F2.2 por símbolo de Yahoo."""

    def __init__(self, carpeta, registro_splits=None):
        self.carpeta = Path(carpeta)
        self._c = {}
        self.splits = {}
        if registro_splits:
            with gzip.open(registro_splits, "rt", newline="") as f:
                for r in csv.DictReader(f):
                    n, d = float(r["numerador"]), float(r["denominador"])
                    if n > 0 and d > 0:
                        self.splits.setdefault(r["simbolo_yahoo"], []).append((r["fecha"], n / d))

    def __call__(self, simbolo):
        if not simbolo:
            return None
        if simbolo not in self._c:
            p = self.carpeta / f"{simbolo}.csv.gz"
            self._c[simbolo] = SerieF22(simbolo, p, self.splits.get(simbolo, ())) if p.exists() else None
        return self._c[simbolo]
