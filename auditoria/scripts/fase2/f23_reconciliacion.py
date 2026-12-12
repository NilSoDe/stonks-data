"""F2.3, paso 1: reconciliación exacta de las fichas de Stonks Reconstruido v3 con clases resueltas (v3c).

Cruza cada ficha de v3c (fase2/f22/clases/fichas_v3_clases_resueltas.csv.gz) con su estado de identidad y precios de
F2.2 (fase2/f22/precios/fichas_estado_precios.csv.gz) y comprueba ficha a ficha la intersección con las 122 fichas de
F2-13 (estado original "ok" sin serie verificable del emisor). No resta nada automáticamente.

Escribe en auditoria/fase2/f23/reconciliacion/:
- reconciliacion_v3c_por_estado.csv: estado F2.2 y grupo de tratamiento, con recuento en v1, v3 (F2.1) y v3c.
- fichas_v3c_con_estado.csv.gz: cada ficha de v3c con su estado, grupo y tratamiento en F2.3.
- interseccion_122_F2-13.csv: las 122 fichas, si están en v3c y por qué no cuando no están.
- resumen_reconciliacion.json
"""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F21 = REPO / "auditoria" / "fase2" / "f21"
F22 = REPO / "auditoria" / "fase2" / "f22"
OUT = REPO / "auditoria" / "fase2" / "f23" / "reconciliacion"

GRUPOS = {
    "válida con el símbolo declarado": ("identidad verificada", "entra en el motor (Reconstruido principal)"),
    "recuperada con otro símbolo del mismo CIK": ("identidad verificada", "entra en el motor con el símbolo del mismo CIK"),
    "hueco de cotización en la fecha del mail": ("identidad verificada", "entra en el motor; el hueco decide sus reglas de precio"),
    "serie empieza después del mail: salida a bolsa reciente (evidencia SEC)": (
        "salida a bolsa reciente", "SHORT_HISTORY por la regla original de 22 sesiones; no es sesgo"),
    "serie empieza después del mail: el emisor ya existía (serie truncada o símbolo anterior no enlazado)": (
        "serie truncada", "TRUNCATED_PRICE_SERIES; supervivencia (escenarios B y C)"),
    "identidad dudosa: precios incoherentes": ("identidad dudosa", "INVALID_ISSUER_IDENTITY; fuera del principal, Stonks Sensibilidad"),
    "identidad dudosa: solo coherente en banda amplia": ("identidad dudosa", "INVALID_ISSUER_IDENTITY; fuera del principal, Stonks Sensibilidad"),
    "serie de otro emisor (símbolo reutilizado)": ("identidad dudosa", "INVALID_ISSUER_IDENTITY; fuera del principal, Stonks Sensibilidad"),
    "cubierta sin poder verificar identidad por precio": ("identidad dudosa", "INVALID_ISSUER_IDENTITY; fuera del principal, Stonks Sensibilidad"),
    "sin datos en Yahoo para ningún símbolo del CIK: fusión, adquisición u oferta": ("sin precio", "MISSING_HISTORICAL_PRICE; supervivencia (B y C)"),
    "sin datos en Yahoo para ningún símbolo del CIK: quiebra": ("sin precio", "MISSING_HISTORICAL_PRICE; supervivencia (B y C)"),
    "sin datos en Yahoo para ningún símbolo del CIK: baja de cotización o del registro sin causa estructurada": (
        "sin precio", "MISSING_HISTORICAL_PRICE; supervivencia (B y C)"),
    "sin datos en Yahoo para ningún símbolo del CIK: sin evento SEC localizado": ("sin precio", "MISSING_HISTORICAL_PRICE; supervivencia (B y C)"),
}
ESTADOS_122 = {"identidad dudosa: precios incoherentes", "identidad dudosa: solo coherente en banda amplia",
               "serie de otro emisor (símbolo reutilizado)", "cubierta sin poder verificar identidad por precio",
               "serie empieza después del mail: el emisor ya existía (serie truncada o símbolo anterior no enlazado)"}


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / nombre
    if nombre.endswith(".gz"):
        raw = open(p, "wb")
        fh = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0)
        import io
        t = io.TextIOWrapper(fh, encoding="utf-8", newline="")
    else:
        raw = fh = None
        t = open(p, "w", newline="", encoding="utf-8")
    w = csv.DictWriter(t, fieldnames=campos, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    t.close()
    if raw:
        raw.close()


def main():
    est = {(r["mail"], r["ticker"]): r for r in leer(F22 / "precios" / "fichas_estado_precios.csv.gz")}
    v3c = leer(F22 / "clases" / "fichas_v3_clases_resueltas.csv.gz")
    base = {(r["mail"], r["ticker"]): r for r in leer(F21 / "fichas_por_version.csv.gz")}
    en_v3c = {(r["mail"], r["ticker"]) for r in v3c if r["pasa_v3c"] == "True"}
    sin_estado = sorted(k for k in en_v3c if k not in est)
    assert not sin_estado, sin_estado[:5]
    estados_desconocidos = sorted({est[k]["estado_precios_F22"] for k in en_v3c} - set(GRUPOS))
    assert not estados_desconocidos, estados_desconocidos

    cnt = {"v1": Counter(), "v3": Counter(), "v3c": Counter()}
    for k, r in est.items():
        if r["pasa_v1"] == "True":
            cnt["v1"][r["estado_precios_F22"]] += 1
        if r["pasa_v3"] == "True":
            cnt["v3"][r["estado_precios_F22"]] += 1
    for k in en_v3c:
        cnt["v3c"][est[k]["estado_precios_F22"]] += 1
    filas = []
    for e, (g, trat) in GRUPOS.items():
        filas.append({"grupo": g, "estado_F22": e, "tratamiento_F23": trat, "fichas_v1": cnt["v1"][e],
                      "fichas_v3_F21": cnt["v3"][e], "fichas_v3c": cnt["v3c"][e]})
    filas.append({"grupo": "TOTAL", "estado_F22": "", "tratamiento_F23": "", "fichas_v1": sum(cnt["v1"].values()),
                  "fichas_v3_F21": sum(cnt["v3"].values()), "fichas_v3c": sum(cnt["v3c"].values())})
    escribir("reconciliacion_v3c_por_estado.csv", filas, list(filas[0].keys()))

    det = []
    for k in sorted(en_v3c):
        r = est[k]
        g, trat = GRUPOS[r["estado_precios_F22"]]
        det.append({"mail": k[0], "ticker": k[1], "cik": r["cik"], "pasa_v1": r["pasa_v1"], "pasa_v3_F21": r["pasa_v3"],
                    "estado_original": r["estado_original"], "estado_F22": r["estado_precios_F22"], "grupo": g,
                    "tratamiento_F23": trat, "simbolo_serie_F22": r["simbolo_serie_F22"],
                    "operada_en_E0001": r["operada_en_E0001"], "es_una_de_las_122": r["estado_original"] == "ok" and r["estado_precios_F22"] in ESTADOS_122})
    escribir("fichas_v3c_con_estado.csv.gz", det, list(det[0].keys()))

    f122 = sorted(k for k, r in est.items() if r["estado_original"] == "ok" and r["estado_precios_F22"] in ESTADOS_122)
    i122 = []
    for k in f122:
        r = est[k]
        b = base.get(k, {})
        dentro = k in en_v3c
        i122.append({"mail": k[0], "ticker": k[1], "cik": r["cik"], "estado_F22": r["estado_precios_F22"],
                     "operada_en_E0001": r["operada_en_E0001"], "en_v3c": dentro, "pasa_v3_F21": r["pasa_v3"],
                     "motivo_si_no_esta_en_v3c": "" if dentro else (b.get("causa_cambio_v3") or b.get("primer_paso_en_que_deja_de_pasar") or "no pasa en v3"),
                     "tratamiento_F23": GRUPOS[r["estado_precios_F22"]][1] if dentro else "no está en la versión principal"})
    escribir("interseccion_122_F2-13.csv", i122, list(i122[0].keys()))

    res = {
        "fichas_v3c": len(en_v3c),
        "por_grupo_v3c": dict(sorted(Counter(GRUPOS[est[k]["estado_precios_F22"]][0] for k in en_v3c).items())),
        "por_estado_v3c": dict(sorted(cnt["v3c"].items())),
        "fichas_122": len(f122),
        "fichas_122_en_v3c": sum(1 for x in i122 if x["en_v3c"]),
        "fichas_122_fuera_de_v3c": sum(1 for x in i122 if not x["en_v3c"]),
        "fichas_122_en_v3c_por_estado": dict(sorted(Counter(x["estado_F22"] for x in i122 if x["en_v3c"]).items())),
        "fichas_122_fuera_por_motivo": dict(sorted(Counter(x["motivo_si_no_esta_en_v3c"] for x in i122 if not x["en_v3c"]).items())),
        "fichas_122_operadas_E0001": sum(1 for x in i122 if x["operada_en_E0001"] == "True"),
    }
    assert sum(res["por_grupo_v3c"].values()) == len(en_v3c) == 12233
    (OUT / "resumen_reconciliacion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
