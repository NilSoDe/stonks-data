"""Utilidades comunes de las tareas: cliente HTTP para la SEC, lectura de TSV y escritura de CSV comprimidos.

El cliente solo habla con www.sec.gov y data.sec.gov, a 6 peticiones por segundo como máximo, con un User-Agent que
incluye el contacto del secreto SEC_CONTACT. El contacto nunca se imprime ni se guarda.
"""
import csv
import gzip
import hashlib
import io
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from urllib.parse import urlparse

HOSTS = {"www.sec.gov", "data.sec.gov"}
csv.field_size_limit(10**9)


class ClienteSEC:
    def __init__(self, ritmo=6.0):
        contacto = os.environ.get("SEC_CONTACT", "").strip()
        if not contacto:
            raise SystemExit("falta SEC_CONTACT")
        self._cabeceras = {"User-Agent": f"Stonks auditoria {contacto}", "Accept-Encoding": "gzip, deflate"}
        self._espera = 1.0 / ritmo
        self._ultima = 0.0
        self.peticiones = 0

    def get(self, url, intentos=6):
        """Devuelve (estado_http, bytes, intentos_usados). 404 devuelve (404, b'', n) sin reintentar."""
        if urlparse(url).hostname not in HOSTS or not url.startswith("https://"):
            raise ValueError("host no permitido")
        for i in range(1, intentos + 1):
            pausa = self._espera - (time.monotonic() - self._ultima)
            if pausa > 0:
                time.sleep(pausa)
            self._ultima = time.monotonic()
            self.peticiones += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=self._cabeceras), timeout=120) as r:
                    data = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        data = gzip.decompress(data)
                    return r.status, data, i
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return 404, b"", i
                if e.code in (403, 429, 500, 502, 503, 504) and i < intentos:
                    time.sleep(min(60, 2 ** i))
                    continue
                return e.code, b"", i
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if i < intentos:
                    time.sleep(min(60, 2 ** i))
                    continue
                return 0, b"", i
        return 0, b"", intentos


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def leer_tsv(texto):
    """Lee un TSV de la SEC. Devuelve (cabecera, filas, info). Primero sin comillas (QUOTE_NONE); si alguna fila no
    tiene el número de campos de la cabecera, repite con el lector por defecto (el que usaba build_signals.py)."""
    filas = list(csv.reader(io.StringIO(texto, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE))
    cab, cuerpo = (filas[0], filas[1:]) if filas else ([], [])
    malas = sum(1 for f in cuerpo if len(f) != len(cab))
    info = {"filas_sin_comillas": len(cuerpo), "filas_mal_formadas_sin_comillas": malas,
            "campos_que_empiezan_por_comilla": sum(1 for f in cuerpo for x in f if x.startswith('"'))}
    if malas:
        filas2 = list(csv.reader(io.StringIO(texto, newline=""), delimiter="\t"))
        cab, cuerpo = filas2[0], filas2[1:]
        info["lector_usado"] = "csv por defecto (comillas)"
        info["filas_con_comillas"] = len(cuerpo)
        info["filas_mal_formadas_con_comillas"] = sum(1 for f in cuerpo if len(f) != len(cab))
    else:
        info["lector_usado"] = "QUOTE_NONE"
    return cab, cuerpo, info


def escribir_csv_gz(ruta, cabecera, filas):
    """CSV comprimido y reproducible (gzip con mtime=0)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cabecera)
    w.writerows(filas)
    with open(ruta, "wb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0, compresslevel=9) as g:
            g.write(buf.getvalue().encode())
    return len(filas)


def leer_csv_gz(ruta):
    with gzip.open(ruta, "rt", newline="") as f:
        r = csv.reader(f)
        cab = next(r)
        return cab, list(r)


def fecha_sec(s):
    """Fechas de los data sets de la SEC: '30-SEP-2021' o '2021-09-30'."""
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11], fmt).date()
        except ValueError:
            pass
    return None


def ciks_de_origen(datos, origen, desde, hasta):
    """CIK de los emisores con formularios de compra (P) presentados entre desde y hasta, según la tarea sec_form345."""
    d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)
    ciks = set()
    for sub in sorted((datos / origen / "form345").glob("*/SUBMISSION.csv.gz")):
        cab, filas = leer_csv_gz(sub)
        i_f, i_c = cab.index("FILING_DATE"), cab.index("ISSUERCIK")
        for f in filas:
            fd = fecha_sec(f[i_f])
            if fd and d0 <= fd <= d1 and f[i_c].strip().isdigit():
                ciks.add(int(f[i_c]))
    return sorted(ciks)
