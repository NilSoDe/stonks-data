"""Tarea sec_form345: zips trimestrales de Form 3/4/5 de la SEC a nivel de línea.

Para cada trimestre guarda en <salida>/form345/<trimestre>/:
- Cada tabla del zip (SUBMISSION, REPORTINGOWNER, NONDERIV_TRANS, ...) filtrada a los formularios con al menos una
  línea NONDERIV_TRANS con TRANS_CODE = P, con TODAS sus columnas y filas, sin agregar nada.
- indice_formularios.csv.gz: todos los formularios del zip (con o sin compras), columnas de identidad y fechas.
- indice_declarantes.csv.gz: todos los declarantes de todos los formularios del zip.
- zip.json: URL usada, estado HTTP, bytes y SHA-256 del zip, y recuento por tabla.
El zip no se guarda (es grande); se puede volver a bajar y comprobar con su SHA-256.
"""
import io
import json
import zipfile
from collections import Counter

from sec_comun import ClienteSEC, escribir_csv_gz, leer_tsv, sha256

RUTAS = ["https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{q}_form345.zip",
         "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/{q}_form345.zip"]
INDICE = ["ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT", "DATE_OF_ORIG_SUB", "DOCUMENT_TYPE", "ISSUERCIK",
          "ISSUERNAME", "ISSUERTRADINGSYMBOL"]


def bajar_zip(cli, q):
    intentos = []
    for url in RUTAS:
        st, data, n = cli.get(url.format(q=q))
        ok = st == 200 and zipfile.is_zipfile(io.BytesIO(data))
        intentos.append({"url": url.format(q=q), "estado": st, "bytes": len(data), "intentos": n, "zip_valido": ok})
        if ok:
            return data, intentos
    return None, intentos


def procesar(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    tablas = {}
    for n in z.namelist():
        if n.lower().endswith(".tsv"):
            nombre = n.rsplit("/", 1)[-1][:-4].upper()
            texto = z.read(n).decode("utf-8", errors="replace")
            cab, filas, info = leer_tsv(texto)
            info["caracteres_sustituidos"] = texto.count("�")
            tablas[nombre] = (cab, filas, info)
    return tablas


def main(par, salida, datos):
    cli = ClienteSEC()
    res = {"trimestres": {}, "faltan": []}
    for q in par["trimestres"]:
        data, intentos = bajar_zip(cli, q)
        r = {"intentos": intentos}
        if data is None:
            res["faltan"].append(q)
            res["trimestres"][q] = r
            continue
        r.update(bytes=len(data), sha256=sha256(data))
        tablas = procesar(data)
        cab_t, filas_t, _ = tablas["NONDERIV_TRANS"]
        i_acc, i_cod = cab_t.index("ACCESSION_NUMBER"), cab_t.index("TRANS_CODE")
        sel = {f[i_acc] for f in filas_t if len(f) > i_cod and f[i_cod].strip() == "P"}
        d = salida / "form345" / q
        d.mkdir(parents=True)
        r["tablas"] = {}
        for nombre, (cab, filas, info) in sorted(tablas.items()):
            ia = cab.index("ACCESSION_NUMBER") if "ACCESSION_NUMBER" in cab else None
            elegidas = [f for f in filas if ia is not None and len(f) > ia and f[ia] in sel]
            escribir_csv_gz(d / f"{nombre}.csv.gz", cab, elegidas)
            r["tablas"][nombre] = {"columnas": cab, "filas_zip": len(filas), "filas_guardadas": len(elegidas), **info}
        cab_s, filas_s, _ = tablas["SUBMISSION"]
        idx = [cab_s.index(c) if c in cab_s else None for c in INDICE]
        n_lin = Counter(f[i_acc] for f in filas_t)
        n_p = Counter(f[i_acc] for f in filas_t if len(f) > i_cod and f[i_cod].strip() == "P")
        escribir_csv_gz(d / "indice_formularios.csv.gz", INDICE + ["N_LINEAS_NONDERIV", "N_LINEAS_P"],
                        [[f[i] if i is not None and i < len(f) else "" for i in idx]
                         + [n_lin.get(f[idx[0]], 0), n_p.get(f[idx[0]], 0)] for f in filas_s])
        cab_o, filas_o, _ = tablas["REPORTINGOWNER"]
        io_ = [cab_o.index(c) for c in ("ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP")]
        escribir_csv_gz(d / "indice_declarantes.csv.gz", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"],
                        [[f[i] for i in io_] for f in filas_o])
        i_dt = cab_s.index("DOCUMENT_TYPE")
        r["formularios_zip"] = len(filas_s)
        r["formularios_con_P"] = len(sel)
        r["tipos_zip"] = dict(Counter(f[i_dt] for f in filas_s))
        r["tipos_con_P"] = dict(Counter(f[i_dt] for f in filas_s if f[idx[0]] in sel))
        (d / "zip.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
        res["trimestres"][q] = {k: v for k, v in r.items() if k != "tablas"}
        del tablas, data
    res["peticiones_http"] = cli.peticiones
    return res
