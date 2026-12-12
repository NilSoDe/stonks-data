"""Lectura de los datasets de la Fase 1 (auditoria/datos_fase1) y de los datos originales congelados. Solo lectura."""
import csv
import gzip
import json
import re
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATOS = REPO / "auditoria" / "datos_fase1"
FASE1 = REPO / "auditoria" / "fase1"
ORIG = REPO / "backtest" / "out"  # datos originales: solo se leen
csv.field_size_limit(10**9)


def filas_gz(ruta):
    with gzip.open(ruta, "rt", newline="") as f:
        yield from csv.DictReader(f)


def tabla(origen, nombre):
    """Todas las filas de una tabla Form 345 de todos los trimestres, con el trimestre en '_q'."""
    for d in sorted((DATOS / origen / "form345").iterdir()):
        p = d / f"{nombre}.csv.gz"
        if p.is_file():
            for r in filas_gz(p):
                r["_q"] = d.name
                yield r


def fecha_sec(s):
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11], fmt).date()
        except ValueError:
            pass
    return None


def num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def cik(s):
    s = (s or "").strip()
    return int(s) if s.isdigit() else None


def simbolo(s):
    return re.sub(r"\s+", "", (s or "").upper())


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def es_ordinaria(titulo):
    """Clasificación orientativa del SECURITY_TITLE (no se usa para filtrar nada, solo para describir)."""
    t = (titulo or "").lower()
    if re.search(r"prefer|warrant|unit|right|note|debenture|option|depositary|ads|adr|partnership|lp interest|bond", t):
        return "otra"
    if re.search(r"class\s+[b-z]\b|series\s+[b-z]\b", t):
        return "ordinaria de otra clase"
    if re.search(r"common|ordinary|class a|shares|stock", t):
        return "ordinaria"
    return "sin clasificar"


def escribir_csv(ruta, filas, campos=None):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    campos = campos or (list(filas[0]) if filas else ["vacio"])
    with open(ruta, "w", newline="") as f:
        w = csv.DictWriter(f, campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def escribir_json(ruta, obj):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str))
