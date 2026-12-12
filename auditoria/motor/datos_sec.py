"""Lectura de los conjuntos Form 345 de la SEC descargados en la solicitud S0001 (solo lectura).

Conserva el orden de las filas de cada trimestre, que es el orden de los zips de la SEC: el modo original lo necesita
para reproducir qué fila conservaba dedupe_rows.
"""
import csv
import gzip
from collections import defaultdict
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATOS = REPO / "auditoria" / "datos_fase1"
csv.field_size_limit(10**9)


def filas_gz(ruta):
    with gzip.open(ruta, "rt", newline="") as f:
        yield from csv.DictReader(f)


def fecha(s):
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


def trimestres(origen):
    return sorted(p for p in (DATOS / origen / "form345").iterdir() if p.is_dir())


class FormulariosSEC:
    """Formularios con al menos una compra P en la tabla de no derivados (criterio de S0001)."""

    def __init__(self, origen="S0001"):
        self.origen = origen
        self.sub = {}            # accession -> campos del formulario
        self.orden = []          # accessions en el orden en que aparecen en NONDERIV_TRANS (por trimestre)
        self.declarantes = defaultdict(list)
        self.notas = defaultdict(dict)   # accession -> {FOOTNOTE_ID: texto}
        self.lineas_nd = defaultdict(list)   # accession -> todas las líneas de no derivados (cualquier código)
        self.lineas_d = defaultdict(list)    # accession -> líneas de derivados con código P
        self.indice = {}         # accession -> fila del índice de TODOS los formularios
        self.declarantes_indice = defaultdict(set)  # accession -> CIK de declarantes, para todos los formularios
        self._leer()

    def _leer(self):
        for d in trimestres(self.origen):
            q = d.name
            for r in filas_gz(d / "SUBMISSION.csv.gz"):
                r["_q"] = q
                self.sub[r["ACCESSION_NUMBER"]] = r
            for r in filas_gz(d / "REPORTINGOWNER.csv.gz"):
                self.declarantes[r["ACCESSION_NUMBER"]].append(r)
            for r in filas_gz(d / "FOOTNOTES.csv.gz"):
                self.notas[r["ACCESSION_NUMBER"]][r["FOOTNOTE_ID"].strip()] = r.get("FOOTNOTE_TXT", "")
            vistos = set()
            for r in filas_gz(d / "NONDERIV_TRANS.csv.gz"):
                a = r["ACCESSION_NUMBER"]
                if a not in vistos:
                    vistos.add(a)
                    self.orden.append(a)
                r["_q"] = q
                self.lineas_nd[a].append(r)
            for r in filas_gz(d / "DERIV_TRANS.csv.gz"):
                if r.get("TRANS_CODE", "").strip() == "P":
                    r["_q"] = q
                    self.lineas_d[r["ACCESSION_NUMBER"]].append(r)
            for r in filas_gz(d / "indice_formularios.csv.gz"):
                self.indice[r["ACCESSION_NUMBER"]] = r
            for r in filas_gz(d / "indice_declarantes.csv.gz"):
                self.declarantes_indice[r["ACCESSION_NUMBER"]].add(cik(r["RPTOWNERCIK"]))

    def texto_notas(self, acc):
        """Todas las notas del formulario unidas, en el orden del fichero (como build_signals)."""
        return " ".join(self.notas.get(acc, {}).values())


def aceptaciones_edgar(origen="S0002"):
    """accession -> acceptanceDateTime (UTC) de EDGAR, solo para los emisores descargados en S0002."""
    p = DATOS / origen / "edgar" / "presentaciones.csv.gz"
    out = {}
    if p.is_file():
        for r in filas_gz(p):
            out[r["accessionNumber"]] = r["acceptanceDateTime"]
    return out
