"""Acciones en circulación y float publicados en XBRL, con control point-in-time (F2.3).

Regla (F2.0, sección 4.5, y la misma de Fase 1): un hecho solo se usa para el mail del día d si su formulario se
aceptó en EDGAR antes de d (disponible desde el día siguiente a la aceptación; si no se conoce la aceptación, el día
siguiente a 'filed'). Entre los hechos disponibles se toma la fecha de referencia ('fin') más reciente y, dentro de
ella, el formulario presentado más tarde.

- Acciones: dei:EntityCommonStockSharesOutstanding (portada). Si el formulario elegido declara varias clases con la
  misma fecha de referencia, se suman (capitalización de todas las clases con el precio de la clase cotizada: es una
  aproximación y queda marcada con n_clases > 1). Si no hay dato de portada, us-gaap:CommonStockSharesOutstanding.
  Máximo 400 días entre la fecha de referencia y el mail; menos de 10.000 acciones se tratan como dato de relleno.
- Float (solo sensibilidad): dei:EntityPublicFloat en USD, máximo 640 días.
"""
import csv
import gzip
from collections import defaultdict
from datetime import date, timedelta

ACCIONES = ("dei", "EntityCommonStockSharesOutstanding")
ACCIONES_GAAP = ("us-gaap", "CommonStockSharesOutstanding")
FLOAT = ("dei", "EntityPublicFloat")
MIN_ACCIONES = 10_000
MAX_EDAD_ACCIONES = 400
MAX_EDAD_FLOAT = 640


def _filas(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


class XBRL:
    def __init__(self, ruta_hechos, ruta_presentaciones, ciks=None):
        acept = {}
        for p in _filas(ruta_presentaciones):
            if p["acceptanceDateTime"]:
                acept[p["accessionNumber"]] = p["acceptanceDateTime"]
        self.h = defaultdict(list)
        for r in _filas(ruta_hechos):
            c = int(r["cik"])
            if ciks is not None and c not in ciks:
                continue
            k = (r["taxonomia"], r["concepto"])
            if k not in (ACCIONES, ACCIONES_GAAP, FLOAT) or not r["fin"] or not r["filed"]:
                continue
            v = _num(r["valor"])
            if v is None:
                continue
            a = acept.get(r["accn"])
            base = date.fromisoformat(a[:10]) if a else date.fromisoformat(r["filed"])
            self.h[(c, k)].append({"valor": v, "fin": r["fin"], "filed": r["filed"], "accn": r["accn"],
                                   "aceptacion_utc": a or "", "disponible_desde": (base + timedelta(days=1)).isoformat()})

    def _pit(self, c, k, d):
        ok = [x for x in self.h.get((c, k), []) if x["disponible_desde"] <= d]
        if not ok:
            return None
        fin = max(x["fin"] for x in ok)
        mejor = max((x for x in ok if x["fin"] == fin), key=lambda x: (x["filed"], x["accn"]))
        mismas = [x for x in ok if x["fin"] == fin and x["accn"] == mejor["accn"]]
        # una misma clase repetida en el mismo formulario no se suma dos veces
        valores = sorted({x["valor"] for x in mismas})
        return {"valor": sum(valores), "n_clases": len(valores), "fin": fin, "filed": mejor["filed"],
                "accn": mejor["accn"], "aceptacion_utc": mejor["aceptacion_utc"],
                "disponible_desde": max(x["disponible_desde"] for x in mismas)}

    def acciones(self, c, d):
        """Acciones publicadas antes del mail d (ISO). Devuelve (dato o None, motivo si no hay dato)."""
        if c is None:
            return None, "sin CIK"
        for k, nombre in ((ACCIONES, "dei"), (ACCIONES_GAAP, "us-gaap")):
            x = self._pit(c, k, d)
            if x is None:
                continue
            edad = (date.fromisoformat(d) - date.fromisoformat(x["fin"])).days
            if x["valor"] < MIN_ACCIONES or edad > MAX_EDAD_ACCIONES:
                continue
            x["concepto"] = nombre
            x["edad_dias"] = edad
            return x, ""
        if not self.h.get((c, ACCIONES)) and not self.h.get((c, ACCIONES_GAAP)):
            return None, "el emisor no publica acciones en XBRL"
        return None, "sin dato publicado antes del mail con menos de 400 días"

    def float_usd(self, c, d):
        if c is None:
            return None
        x = self._pit(c, FLOAT, d)
        if x is None:
            return None
        if (date.fromisoformat(d) - date.fromisoformat(x["fin"])).days > MAX_EDAD_FLOAT:
            return None
        return x
