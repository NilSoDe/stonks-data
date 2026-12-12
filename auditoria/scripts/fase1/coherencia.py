"""Coherencia temporal y de precios de las compras de las fichas originales.

1. Publicación: hora de aceptación en EDGAR (S0002, en UTC) de cada Form 4 frente al envío del mail en que se usó. El
   mail sale a las 08:15 de Madrid (06:15 o 07:15 UTC); se toma como corte conservador las 06:00 UTC del día del mail.
   Un Form 4 aceptado después del corte no podía estar en ese mail (dato futuro).
2. Precio: precio de compra del Form 4 frente al cierre de Yahoo de ese día (caché congelada), pasado a nominal con los
   splits posteriores. Una razón lejos de 1 indica que la serie de Yahoo no corresponde a ese valor (ticker reutilizado,
   otra clase, divisa local) o que el split no está bien recogido.

Uso: python3 -I coherencia.py S0002
Escribe en auditoria/fase1/coherencia/. No modifica los datos originales.
"""
import csv
import json
import pickle
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import DATOS, FASE1, ORIG, escribir_csv, escribir_json, filas_gz, num, ysym  # noqa: E402
from xbrl_pit import factor_splits_despues  # noqa: E402

BANDA = (2 / 3, 1.5)


def main(osub):
    out = FASE1 / "coherencia"
    acept = {}
    for p in filas_gz(DATOS / osub / "edgar" / "presentaciones.csv.gz"):
        if p["acceptanceDateTime"]:
            acept[p["accessionNumber"]] = p["acceptanceDateTime"]
    compras = list(csv.DictReader(open(FASE1 / "comparacion" / "compras_fichas_vs_form4.csv", newline="")))
    sc = {(o["mail_date"], o["ticker"]): o["status"].split(":")[0] for o in json.loads((ORIG / "puntuadas.json").read_text())}
    precios = pickle.loads((ORIG / "prices.pkl").read_bytes())
    filas = []
    for r in compras:
        f = {k: r[k] for k in ("mail", "ticker", "insider", "accession", "emisor_cik", "tipo_formulario")}
        f["estado_original"] = sc.get((r["mail"], r["ticker"]), "")
        a = acept.get(r["accession"], "")
        f["aceptacion_edgar"] = a
        if not a:
            f["publicacion"] = "sin hora de aceptación"
        elif a[:19] < f"{r['mail']}T06:00:00":
            f["publicacion"] = "antes del envío del mail" + (" (víspera tras el cierre, de madrugada en UTC)" if a[:10] == r["mail"] else "")
        else:
            f["publicacion"] = "después del envío del mail"
        px = precios.get(ysym(r["ticker"]))
        pf, fo = num(r["precio_recalculado"]), r["fecha_op_recalculada"]
        f["precio_form4"] = pf
        if px is None or px.empty or not pf or not fo:
            f["precio"] = "sin precio de Yahoo" if (px is None or px.empty) else "sin precio en el Form 4"
        else:
            h = px[px.index <= pd.Timestamp(fo)]
            if h.empty:
                f["precio"] = "Yahoo empieza después de la compra"
            else:
                nominal = float(h["Close"].iloc[-1]) * factor_splits_despues(px, h.index[-1])
                f["cierre_yahoo_nominal"] = nominal
                f["dias_desfase"] = (pd.Timestamp(fo) - h.index[-1]).days
                f["razon_form4_yahoo"] = pf / nominal if nominal else ""
                if not nominal:
                    f["precio"] = "cierre de Yahoo nulo"
                elif BANDA[0] <= pf / nominal <= BANDA[1]:
                    f["precio"] = "coherente"
                else:
                    f["precio"] = "incoherente"
        filas.append(f)
    campos = list(dict.fromkeys(k for f in filas for k in f))
    escribir_csv(out / "compras_publicacion_y_precio.csv", filas, campos)
    # por ficha: una ficha es incoherente si todas sus compras con precio comparable lo son
    por_ficha = defaultdict(list)
    for f in filas:
        por_ficha[(f["mail"], f["ticker"])].append(f)
    fichas = []
    for (m, t), lst in por_ficha.items():
        comp = [f for f in lst if f["precio"] in ("coherente", "incoherente")]
        razones = [f["razon_form4_yahoo"] for f in comp]
        fichas.append({"mail": m, "ticker": t, "estado_original": lst[0]["estado_original"], "compras": len(lst),
                       "compras_comparables": len(comp), "compras_incoherentes": sum(1 for f in comp if f["precio"] == "incoherente"),
                       "razon_mediana": statistics.median(razones) if razones else "",
                       "alguna_publicada_despues_del_mail": any(f["publicacion"] == "después del envío del mail" for f in lst)})
    escribir_csv(out / "fichas_coherencia_precio.csv", fichas)
    inco = [x for x in fichas if x["compras_comparables"] and x["compras_incoherentes"] == x["compras_comparables"]]
    res = {"compras": len(filas), "publicacion": dict(Counter(f["publicacion"] for f in filas)),
           "precio": dict(Counter(f["precio"] for f in filas)),
           "fichas": len(fichas), "fichas_comparables": sum(1 for x in fichas if x["compras_comparables"]),
           "fichas_todas_incoherentes": len(inco),
           "fichas_todas_incoherentes_por_estado": dict(Counter(x["estado_original"] for x in inco)),
           "fichas_todas_incoherentes_razon_mayor_que_1": sum(1 for x in inco if x["razon_mediana"] > 1),
           "fichas_con_compra_publicada_despues_del_mail": sum(1 for x in fichas if x["alguna_publicada_despues_del_mail"]),
           "hora_aceptacion_utc_mas_tardia_en_el_dia_del_mail": max((f["aceptacion_edgar"][11:19] for f in filas
                                                                    if f["aceptacion_edgar"][:10] == f["mail"]), default=""),
           "banda_coherencia": list(BANDA)}
    escribir_json(out / "resumen_coherencia.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
