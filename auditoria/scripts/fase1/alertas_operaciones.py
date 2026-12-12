"""Cruza las operaciones de la estrategia afinada reproducida en E0001 con las alertas de datos de la Fase 1.

No recalcula la estrategia ni cambia ninguna regla: solo dice cuántas operaciones (y cuánto P&L registrado) descansan
en fichas con algún problema de datos detectado. Una operación puede tener varias alertas.

Uso: python3 -I alertas_operaciones.py
Lee auditoria/runs/E0001_original/operaciones.csv y las salidas de auditoria/fase1/. Escribe en auditoria/fase1/alertas/.
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import FASE1, REPO, escribir_csv, escribir_json, num  # noqa: E402


def leer(ruta):
    return list(csv.DictReader(open(ruta, newline=""))) if ruta.is_file() else []


def main():
    ops = leer(REPO / "auditoria" / "runs" / "E0001_original" / "operaciones.csv")
    alertas = defaultdict(set)
    incoherentes = set()
    for r in leer(FASE1 / "coherencia" / "fichas_coherencia_precio.csv"):
        if r["compras_comparables"] != "0" and r["compras_incoherentes"] == r["compras_comparables"]:
            alertas[(r["mail"], r["ticker"])].add("precio del Form 4 incoherente con Yahoo")
            incoherentes.add((r["mail"], r["ticker"]))
    for r in leer(FASE1 / "identidad" / "fichas_ticker_de_otro_cik_hoy.csv"):
        k = (r["mail"], r["ticker"])
        alertas[k].add("ticker de otro CIK hoy y precio incoherente (probable serie de otra empresa)" if k in incoherentes
                       else "ticker de otro CIK hoy con precio coherente (probable reorganización)")
    for r in leer(FASE1 / "comparacion" / "compras_fichas_vs_form4.csv"):
        k = (r["mail"], r["ticker"])
        if r["clase_no_ordinaria"] == "True":
            alertas[k].add("compra de una clase no ordinaria")
        if r["es_enmienda"] == "True":
            alertas[k].add("incluye una enmienda (4/A)")
        if r["compra_repetida_en_otro_formulario_de_la_ficha"] == "True":
            alertas[k].add("compra contada dos veces en la ficha")
        if r["simbolo_mal_formado"] == "True":
            alertas[k].add("símbolo mal formado")
    xb = {(r["mail"], r["ticker"]): r for r in leer(FASE1 / "xbrl" / "fichas_acciones_float_pit.csv")}
    for k, r in xb.items():
        a, b = num(r.get("cap_original")), num(r.get("cap_estimada_xbrl"))
        if a and b and not 0.5 <= a / b <= 2:
            alertas[k].add("capitalización original fuera de x2 de la estimada con XBRL")
        if a and b and a >= 5e7 > b:
            alertas[k].add("capitalización original >= 50 M$ pero estimada con XBRL < 50 M$")
        fo, fe = num(r.get("float_pct_original")), num(r.get("float_pct_estimado_xbrl"))
        if fo is not None and fe is not None and fo >= 50 > fe:
            alertas[k].add("float actual >= 50 % pero estimado con XBRL < 50 %")
    filas = []
    for o in ops:
        k = (o["mail"], o["ticker"])
        filas.append({**{c: o[c] for c in ("ticker", "mail", "entrada", "salida", "pnl", "abierta")},
                      "alertas": "; ".join(sorted(alertas.get(k, set())))})
    escribir_csv(FASE1 / "alertas" / "operaciones_E0001_con_alertas.csv", filas)
    pnl = lambda lst: round(sum(num(x["pnl"]) or 0 for x in lst), 2)  # noqa: E731
    con = [f for f in filas if f["alertas"]]
    por = defaultdict(list)
    for f in con:
        for a in f["alertas"].split("; "):
            por[a].append(f)
    res = {"operaciones": len(filas), "pnl_total_registrado": pnl(filas),
           "operaciones_con_alguna_alerta": len(con), "pnl_operaciones_con_alerta": pnl(con),
           "pnl_operaciones_sin_alerta": pnl([f for f in filas if not f["alertas"]]),
           "por_alerta": {a: {"operaciones": len(v), "pnl": pnl(v)} for a, v in sorted(por.items())},
           "nota": "El P&L es el registrado por el motor original con los datos originales (incluida la caché de Yahoo). "
                   "Si la serie de precios es de otra empresa, ese P&L tampoco es real; no se recalcula aquí."}
    # todas las fichas (no solo las operadas) con ticker que hoy es de otro CIK, según la coherencia del precio
    estado = {(r["mail"], r["ticker"]): r["estado_original"] for r in leer(FASE1 / "coherencia" / "fichas_coherencia_precio.csv")}
    reuso = Counter()
    for r in leer(FASE1 / "identidad" / "fichas_ticker_de_otro_cik_hoy.csv"):
        if r["habia_precios_en_la_fecha"] == "True":
            k = (r["mail"], r["ticker"])
            reuso[("precio incoherente" if k in incoherentes else "precio coherente") + " / " + estado.get(k, "")] += 1
    res["fichas_ticker_de_otro_cik_con_precios_por_coherencia_y_estado"] = dict(sorted(reuso.items()))
    escribir_json(FASE1 / "alertas" / "resumen_alertas_operaciones.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
