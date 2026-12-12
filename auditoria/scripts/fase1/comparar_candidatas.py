"""Compara candidatas.json (original, congelado) con los Form 4 reconstruidos línea a línea (S0001).

Para cada compra de cada ficha (accession + declarante) recalcula lo que hacía build_signals.py con las líneas P/A de ese
formulario (suma de acciones e importes, precio medio, acciones tras la última compra) y lo compara con lo guardado.
Además marca lo que esa agregación oculta: mezcla directa/indirecta, varias clases de acciones, enmiendas cuyo original
también está en las fichas y compras repetidas en varios formularios.

Uso: python3 -I comparar_candidatas.py S0001
Escribe en auditoria/fase1/comparacion/. Lee backtest/out/candidatas.json sin modificarlo.
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import FASE1, ORIG, cik, es_ordinaria, escribir_csv, escribir_json, fecha_sec, num, simbolo, tabla  # noqa: E402


def main(origen):
    out = FASE1 / "comparacion"
    cands = json.loads((ORIG / "candidatas.json").read_text())
    sub = {r["ACCESSION_NUMBER"]: r for r in tabla(origen, "SUBMISSION")}
    own = defaultdict(list)
    for r in tabla(origen, "REPORTINGOWNER"):
        own[r["ACCESSION_NUMBER"]].append(r)
    lin = defaultdict(list)
    for r in tabla(origen, "NONDERIV_TRANS"):
        lin[r["ACCESSION_NUMBER"]].append(r)
    enm = {}
    with open(FASE1 / "form345" / "enmiendas_formularios_P.csv", newline="") as f:
        for r in csv.DictReader(f):
            enm[r["accession_enmienda"]] = [x for x in r["originales_encontrados"].split(";") if x]
    dupl = defaultdict(set)
    with open(FASE1 / "form345" / "duplicidades_entre_formularios.csv", newline="") as f:
        for r in csv.DictReader(f):
            accs = r["accessions"].split(";")
            for a in accs:
                dupl[a].update(x for x in accs if x != a)
    acc_en_fichas = {i["sec_link"] for g in cands for i in g["insiders"]}
    filas, res = [], Counter()
    cik_por_ficha = {}
    for g in cands:
        ciks_g = set()
        accs_g = [i["sec_link"] for i in g["insiders"]]
        for i in g["insiders"]:
            a = i["sec_link"]
            s = sub.get(a)
            f = {"mail": g["mail_date"], "ticker": g["ticker"], "insider": i["name"], "accession": a,
                 "valor_original": i["value"], "precio_original": i["price"], "fecha_op_original": i["trade_date"],
                 "fecha_pres_original": i["filing_date"], "delta_original": i.get("delta_own", "")}
            if not s:
                f["estado"] = "accession no encontrada"
                filas.append(f)
                res["accession_no_encontrada"] += 1
                continue
            c = cik(s["ISSUERCIK"])
            ciks_g.add(c)
            ls = lin[a]
            buys = [r for r in ls if r["TRANS_CODE"].strip() == "P" and r["TRANS_ACQUIRED_DISP_CD"].strip() == "A"]
            qty = sum(num(r["TRANS_SHARES"]) or 0 for r in buys)
            val = sum((num(r["TRANS_SHARES"]) or 0) * (num(r["TRANS_PRICEPERSHARE"]) or 0) for r in buys)
            price = val / qty if qty else None
            fechas = [d for d in (fecha_sec(r["TRANS_DATE"]) for r in buys) if d]
            nombres = {o["RPTOWNERNAME"].strip() for o in own[a]}
            di = {r["DIRECT_INDIRECT_OWNERSHIP"].strip() for r in buys}
            clases = {r["SECURITY_TITLE"].strip().lower() for r in buys}
            f.update({
                "emisor_cik": c, "simbolo_form4": simbolo(s["ISSUERTRADINGSYMBOL"]), "tipo_formulario": s["DOCUMENT_TYPE"],
                "fecha_pres_sec": str(fecha_sec(s["FILING_DATE"])), "n_lineas_P_A": len(buys), "n_lineas_formulario": len(ls),
                "valor_recalculado": round(val), "precio_recalculado": price,
                "fecha_op_recalculada": str(min(fechas)) if fechas else "",
                "coincide_valor": abs(round(val) - i["value"]) <= 1,
                "coincide_precio": price is not None and abs(price - i["price"]) < 1e-4 * max(1, price),
                "coincide_fecha_op": bool(fechas) and str(min(fechas)) == i["trade_date"][:10],
                "coincide_fecha_pres": str(fecha_sec(s["FILING_DATE"])) == i["filing_date"][:10],
                "coincide_simbolo": simbolo(s["ISSUERTRADINGSYMBOL"]) == simbolo(g["ticker"]),
                "simbolo_mal_formado": bool(re.search(r"[^A-Z0-9.\-]", g["ticker"])),
                "declarante_en_formulario": i["name"].strip() in nombres,
                "n_declarantes": len(own[a]), "mezcla_directa_indirecta": len(di) > 1,
                "n_clases": len(clases), "clase_no_ordinaria": any(es_ordinaria(x) != "ordinaria" for x in clases),
                "es_enmienda": s["DOCUMENT_TYPE"].endswith("/A"),
                "original_de_la_enmienda_tambien_en_fichas": any(o in acc_en_fichas for o in enm.get(a, [])),
                "compra_repetida_en_otro_formulario_de_la_ficha": bool(dupl[a] & set(accs_g)),
                "compra_repetida_en_otro_formulario_de_fichas": bool(dupl[a] & acc_en_fichas),
                "lineas_P_con_D": sum(1 for r in ls if r["TRANS_CODE"].strip() == "P" and r["TRANS_ACQUIRED_DISP_CD"].strip() == "D"),
                "estado": "ok"})
            filas.append(f)
        cik_por_ficha[(g["mail_date"], g["ticker"])] = ciks_g
    escribir_csv(out / "compras_fichas_vs_form4.csv", filas)
    ok = [f for f in filas if f["estado"] == "ok"]
    for k in ("coincide_valor", "coincide_precio", "coincide_fecha_op", "coincide_fecha_pres", "coincide_simbolo",
              "declarante_en_formulario", "mezcla_directa_indirecta", "clase_no_ordinaria", "es_enmienda",
              "original_de_la_enmienda_tambien_en_fichas", "compra_repetida_en_otro_formulario_de_la_ficha",
              "compra_repetida_en_otro_formulario_de_fichas"):
        res[k] = sum(1 for f in ok if f[k])
    res["varias_clases"] = sum(1 for f in ok if f["n_clases"] > 1)
    res["simbolo_mal_formado"] = sum(1 for f in ok if f["simbolo_mal_formado"])
    res["tickers_mal_formados"] = sorted({f["ticker"] for f in ok if f["simbolo_mal_formado"]})
    res["formulario_conjunto"] = sum(1 for f in ok if f["n_declarantes"] > 1)
    res["compras_en_fichas"] = len(filas)
    res["fichas"] = len(cands)
    res["accessions_distintas_en_fichas"] = len(acc_en_fichas)
    res["fichas_con_varios_cik"] = sum(1 for v in cik_por_ficha.values() if len(v) > 1)
    tick_cik = defaultdict(set)
    for (m, t), v in cik_por_ficha.items():
        tick_cik[t].update(v)
    res["tickers_fichas"] = len(tick_cik)
    res["tickers_fichas_con_varios_cik"] = sum(1 for v in tick_cik.values() if len(v) > 1)
    escribir_csv(out / "tickers_fichas_con_varios_cik.csv",
                 [{"ticker": t, "ciks": ";".join(map(str, sorted(v)))} for t, v in sorted(tick_cik.items()) if len(v) > 1])
    escribir_csv(out / "ticker_cik_fichas.csv",
                 [{"ticker": t, "ciks": ";".join(map(str, sorted(v)))} for t, v in sorted(tick_cik.items())])
    # Cobertura inversa: formularios 4 y 4/A con líneas P/A presentados en la ventana del backtest que no están en las fichas
    d0, d1 = fecha_sec("2021-09-24"), fecha_sec("2026-09-30")
    fuera = []
    for a, s in sub.items():
        fd = fecha_sec(s["FILING_DATE"])
        if not (fd and d0 <= fd <= d1) or a in acc_en_fichas:
            continue
        buys = [r for r in lin[a] if r["TRANS_CODE"].strip() == "P" and r["TRANS_ACQUIRED_DISP_CD"].strip() == "A"]
        val = sum((num(r["TRANS_SHARES"]) or 0) * (num(r["TRANS_PRICEPERSHARE"]) or 0) for r in buys)
        fuera.append({"accession": a, "tipo": s["DOCUMENT_TYPE"], "emisor_cik": cik(s["ISSUERCIK"]),
                      "simbolo": simbolo(s["ISSUERTRADINGSYMBOL"]), "fecha_pres": str(fd), "valor_P_A": round(val),
                      "tramo_valor": ("0" if val <= 0 else "<100k" if val < 1e5 else "100k-250k" if val < 2.5e5 else ">=250k")})
    escribir_csv(out / "formularios_P_ventana_no_en_fichas.csv", fuera)
    en_ventana = sum(1 for s in sub.values() if (fd := fecha_sec(s["FILING_DATE"])) and d0 <= fd <= d1)
    res["formularios_P_en_ventana"] = en_ventana
    res["formularios_P_en_ventana_en_fichas"] = en_ventana - len(fuera)
    res["formularios_P_en_ventana_no_en_fichas"] = len(fuera)
    res["no_en_fichas_por_tipo"] = dict(Counter(f["tipo"] for f in fuera))
    res["no_en_fichas_por_tramo_valor"] = dict(Counter(f["tramo_valor"] for f in fuera))
    escribir_json(out / "resumen_comparacion_fichas.json", dict(res))
    print(json.dumps(dict(res), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
