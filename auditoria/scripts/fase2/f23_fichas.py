"""F2.3, paso 2: fichas de entrada del motor de señales (módulos 3 a 6) para Stonks Original (v1) y Stonks
Reconstruido (v3 con clases resueltas, v3c), y estado de universo de cada línea P.

- v1 reproduce las fichas del original (F2.1) y se comprueba contra backtest/out/candidatas.json: mismo conjunto, mismo
  importe total y mismo precio medio ponderado del insider (el que usa el filtro de persecución).
- v3c repite la construcción de f22_v3_clases.py y guarda por ficha el CIK, el precio medio ponderado de las compras
  económicas, la última fecha de presentación y la última hora de aceptación en EDGAR (control point-in-time).
- estado_universo_lineas_v3c: para cada línea P de no derivados, la compra económica de v3c a la que pertenece, el
  primer motivo de universo que la deja fuera (códigos de F2.0, sección 4.4) o la ficha en la que entra.

Uso: python3 -I f23_fichas.py   (lee S0001, S0002, F2.1 y F2.2; ~3 min). Escribe en auditoria/fase2/f23/fichas/.
"""
import csv
import gzip
import io
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor import deduplicacion as D  # noqa: E402
from motor import enmiendas as E  # noqa: E402
from motor import normalizacion as N  # noqa: E402
from motor import reglas_originales as R  # noqa: E402
from motor.datos_sec import FormulariosSEC, aceptaciones_edgar  # noqa: E402
from motor.original_v1 import fichas_originales  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F22 = PER.salida("f22")
ORIG = REPO / "backtest" / "out"
OUT = PER.salida("f23", "fichas")
COMPARA = PER.P["compara_con_original"]

def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / nombre, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
        t = io.TextIOWrapper(g, encoding="utf-8", newline="")
        w = csv.DictWriter(t, fieldnames=campos, lineterminator="\n")
        w.writeheader()
        for f in filas:
            w.writerow({c: f.get(c, "") for c in campos})
        t.flush()
        t.detach()


def r6(x):
    return f"{x:.6f}" if isinstance(x, float) else x


def motivo_universo(C, l):
    """Primer motivo por el que Constructor.apto rechaza la línea (mismo orden que apto)."""
    f = C.form[l["accession"]]
    if f["plan"]:
        return "PLAN_10B5_1"
    if f["lieu"]:
        return "IN_LIEU"
    if f["spac"] or f["fondo"]:
        return "SPAC_OR_CLOSED_FUND"
    fop = l["fecha_operacion_min_formulario"]
    if fop and (l["fecha_presentacion"] - fop).days > R.MAX_TRADE_AGE_DAYS:
        return "LATE_FILING"
    if not l["declarantes_que_califican"]:
        return "NON_QUALIFYING_INSIDER"
    if l["estado_simbolo"] == "sin símbolo":
        return "INVALID_ISSUER_IDENTITY"
    return None


def main():
    F = FormulariosSEC("S0001")
    acept = aceptaciones_edgar(PER.SOL["presentaciones"])

    # ---- v1 (Stonks Original) ----
    o = fichas_originales(F, PER.PRIMER_MAIL, PER.ULTIMO_MAIL)
    filas_v1 = []
    for g in o["fichas"]:
        tot = g["total_value"]
        bp = sum(i["price"] * i["value"] for i in g["insiders"]) / max(tot, 1)
        accs = sorted({i["sec_link"] for i in g["insiders"]})
        filas_v1.append({"mail": g["mail_date"], "ticker": g["ticker"],
                         "ciks": ";".join(str(c) for c in sorted({i["emisor_cik"] for i in g["insiders"] if i["emisor_cik"]})),
                         "total_value": tot, "max_individual": max(i["value"] for i in g["insiders"]),
                         "precio_compra_ponderado": repr(bp), "n_insiders": len(g["insiders"]),
                         "accessions": ";".join(accs),
                         "ultima_presentacion": max(F.sub[a]["FILING_DATE"] for a in accs),
                         "max_aceptacion_utc": max(acept.get(a, "") for a in accs)})
    cand = json.loads((ORIG / "candidatas.json").read_text()) if COMPARA else []
    cmap = {(g["mail_date"], g["ticker"]): g for g in cand}
    vmap = {(f["mail"], f["ticker"]): f for f in filas_v1}
    assert set(cmap) == set(vmap) or not COMPARA, (len(set(cmap) ^ set(vmap)))
    dif = 0
    for k, g in cmap.items():
        bp = sum(i["price"] * i["value"] for i in g["insiders"]) / max(g["total_value"], 1)
        if g["total_value"] != vmap[k]["total_value"] or bp != float(vmap[k]["precio_compra_ponderado"]):
            dif += 1
    assert dif == 0, dif
    campos = list(filas_v1[0].keys())
    escribir("fichas_v1_motor.csv.gz", sorted(filas_v1, key=lambda f: (f["mail"], f["ticker"])), campos)

    # ---- v3c (Stonks Reconstruido) ----
    res_cl = {r["id_linea"]: r for r in leer(F22 / "precios" / "clases_resueltas.csv.gz")}
    lineas = N.construir_lineas(F, acept)
    E.resolver(F, lineas)
    aristas = D.Vinculos(F, lineas).calcular()
    for l in lineas:
        r = res_cl.get(l["id_linea"])
        if not r:
            continue
        nueva = {"ordinaria de la clase cotizada": "ordinaria de la clase cotizada",
                 "ordinaria de otra clase cotizada": "ordinaria de otra clase"}.get(r["resolucion"])
        if nueva and nueva != l["categoria"]:
            l["categoria"] = nueva
    C = D.Constructor(F, lineas)
    gr = D.grupos(lineas, aristas, D.incluida_principal, D.ARISTAS_V3)
    fichas, conteo = C.fichas(gr, PER.PRIMER_MAIL, PER.ULTIMO_MAIL)
    filas_v3c = []
    for k in sorted(fichas, key=lambda k: (k[0], k[1])):
        f = fichas[k]
        det = f["detalle"]
        sv = sum(d["valor"] for d in det)
        bp = sum(d["valor"] * d["precio"] for d in det) / sv if sv else 0.0
        filas_v3c.append({"mail": f["mail"].isoformat(), "ticker": f["ticker"], "pasa": f["pasa"],
                          "ciks": ";".join(str(c) for c in sorted({d["emisor_cik"] for d in det if d["emisor_cik"]})),
                          "total_value": r6(f["importe"]), "max_individual": r6(f["max_individual"]),
                          "precio_compra_ponderado": repr(bp), "n_insiders": f["insiders"], "n_compras": len(f["compras"]),
                          "compras": ";".join(sorted(f["compras"])),
                          "ultima_presentacion": max(d["ultima_presentacion"] for d in det).isoformat(),
                          "max_aceptacion_utc": max(d["max_aceptacion_utc"] for d in det)})
    v3c_ref = {(r["mail"], r["ticker"]) for r in leer(F22 / "clases" / "fichas_v3_clases_resueltas.csv.gz") if r["pasa_v3c"] == "True"}
    v3c_new = {(f["mail"], f["ticker"]) for f in filas_v3c if f["pasa"]}
    assert v3c_ref == v3c_new and (len(v3c_new) == 12233 or not COMPARA), (len(v3c_ref ^ v3c_new))
    escribir("fichas_v3c_motor.csv.gz", filas_v3c, list(filas_v3c[0].keys()))

    # ---- estado de universo por línea (v3c) ----
    casos = {r["id_linea"]: r["caso_principal"] for r in leer(PER.salida("f21") / "lineas_P_clasificadas.csv.gz")}
    ficha_de_compra = {g: (m.isoformat(), t, v) for g, (m, t, v) in conteo.items()}
    pasa_ficha = {(f["mail"], f["ticker"]): f["pasa"] for f in filas_v3c}
    est = []
    cnt = Counter()
    for l in sorted(lineas, key=lambda l: l["id_linea"]):
        if not D.incluida_original(l):
            continue
        g = gr.get(l["id_linea"])
        fila = {"id_linea": l["id_linea"], "accession": l["accession"], "emisor_cik": l["emisor_cik"],
                "simbolo_declarado": l["simbolo_declarado"], "fecha_presentacion": l["fecha_presentacion"].isoformat(),
                "categoria": l["categoria"], "caso_principal_F21": casos.get(l["id_linea"], ""), "compra_v3c": g or ""}
        if g is None:
            if l["motivo_h"]:
                m = "INSUFFICIENT_DATA_LINE"
            elif l["categoria"] != "ordinaria de la clase cotizada":
                m = "NON_ORDINARY_SECURITY"
            else:
                m = "LINEA_FUERA_DE_V3C"
            fila.update(estado="no entra", motivo=m)
        elif g in ficha_de_compra:
            m, t, v = ficha_de_compra[g]
            ok = pasa_ficha.get((m, t))
            if g != l["id_linea"]:
                # agrupada con otra línea de la misma compra económica (duplicado o versión enmendada)
                fila.update(estado="agrupada", motivo="AMENDED_FILING" if casos.get(l["id_linea"], "").startswith("C") else "DUPLICATE_TRANSACTION")
            else:
                fila.update(estado="en ficha" if ok else "no entra", motivo="" if ok else "INSUFFICIENT_PURCHASE_AMOUNT")
            fila.update(mail=m, ticker=t)
        else:
            mot = motivo_universo(C, l)
            if mot is None:
                pres = l["fecha_presentacion"]
                mail = D.mail_de(pres)
                mot = "FUERA_DEL_PERIODO" if not (PER.PRIMER_MAIL <= mail <= PER.ULTIMO_MAIL) else "SIN_IMPORTE"
            fila.update(estado="no entra", motivo=mot)
        cnt[(fila["estado"], fila["motivo"])] += 1
        est.append(fila)
    campos = ["id_linea", "accession", "emisor_cik", "simbolo_declarado", "fecha_presentacion", "categoria",
              "caso_principal_F21", "compra_v3c", "estado", "motivo", "mail", "ticker"]
    escribir("estado_universo_lineas_v3c.csv.gz", est, campos)
    res = {"fichas_v1": len(filas_v1), "v1_igual_a_candidatas": True if COMPARA else "sin original en este periodo", "fichas_v3c_construidas": len(filas_v3c),
           "fichas_v3c_que_pasan": len(v3c_new),
           "lineas_P_incluidas_por_el_original": len(est),
           "lineas_por_estado_y_motivo": {f"{a} | {b}": n for (a, b), n in sorted(cnt.items())}}
    (OUT / "resumen_fichas.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
