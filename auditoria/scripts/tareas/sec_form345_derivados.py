"""Tarea sec_form345_derivados: formularios 3/4/5 cuyas compras P están solo en la tabla de derivados (hallazgo F2-11).

La tarea sec_form345 (S0001) solo guardó formularios con al menos una línea NONDERIV_TRANS con TRANS_CODE = P. Esta
tarea baja los mismos zips trimestrales de la SEC y guarda en <salida>/form345_derivados/<trimestre>/:
- Cada tabla del zip filtrada a los formularios con al menos una línea DERIV_TRANS con TRANS_CODE = P y ninguna línea
  NONDERIV_TRANS con TRANS_CODE = P (los que faltan en S0001), con TODAS sus columnas y filas.
- accesiones_P_derivados.csv.gz: todos los formularios con alguna línea P en derivados, con su número de líneas P en
  derivados y en no derivados (para cruzar con S0001).
- zip.json: URL, estado HTTP, bytes y SHA-256 del zip y recuentos.
"""
import json
from collections import Counter

from sec_comun import ClienteSEC, escribir_csv_gz, sha256
from sec_form345 import bajar_zip, procesar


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

        def con_p(nombre):
            cab, filas, _ = tablas[nombre]
            ia, ic = cab.index("ACCESSION_NUMBER"), cab.index("TRANS_CODE")
            return Counter(f[ia] for f in filas if len(f) > ic and f[ic].strip() == "P")

        p_nd, p_d = con_p("NONDERIV_TRANS"), con_p("DERIV_TRANS")
        solo_d = {a for a in p_d if a not in p_nd}
        d = salida / "form345_derivados" / q
        d.mkdir(parents=True)
        r["tablas"] = {}
        for nombre, (cab, filas, info) in sorted(tablas.items()):
            ia = cab.index("ACCESSION_NUMBER") if "ACCESSION_NUMBER" in cab else None
            elegidas = [f for f in filas if ia is not None and len(f) > ia and f[ia] in solo_d]
            escribir_csv_gz(d / f"{nombre}.csv.gz", cab, elegidas)
            r["tablas"][nombre] = {"columnas": cab, "filas_zip": len(filas), "filas_guardadas": len(elegidas), **info}
        escribir_csv_gz(d / "accesiones_P_derivados.csv.gz", ["ACCESSION_NUMBER", "N_LINEAS_P_DERIV", "N_LINEAS_P_NONDERIV"],
                        [[a, p_d[a], p_nd.get(a, 0)] for a in sorted(p_d)])
        cab_s, filas_s, _ = tablas["SUBMISSION"]
        i_a, i_dt = cab_s.index("ACCESSION_NUMBER"), cab_s.index("DOCUMENT_TYPE")
        r["formularios_zip"] = len(filas_s)
        r["formularios_con_P_no_derivados"] = len(p_nd)
        r["formularios_con_P_derivados"] = len(p_d)
        r["formularios_solo_P_derivados"] = len(solo_d)
        r["tipos_solo_P_derivados"] = dict(Counter(f[i_dt] for f in filas_s if f[i_a] in solo_d))
        (d / "zip.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
        res["trimestres"][q] = {k: v for k, v in r.items() if k != "tablas"}
        del tablas, data
    res["formularios_solo_P_derivados"] = sum(v.get("formularios_solo_P_derivados", 0) for v in res["trimestres"].values())
    res["peticiones_http"] = cli.peticiones
    return res
