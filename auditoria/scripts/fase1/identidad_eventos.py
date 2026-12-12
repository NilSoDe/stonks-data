"""Identidad histórica por CIK, casos sin correspondencia y eventos (bajas, cambios de nombre y de símbolo).

Uso: python3 -I identidad_eventos.py S0001 S0002
Lee: Form 345 reconstruidos (S0001), EDGAR submissions (S0002), fichas originales y claves de la caché de precios
congelada (solo los nombres de las claves). Escribe en auditoria/fase1/identidad/.
"""
import csv
import json
import pickle
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import DATOS, FASE1, ORIG, escribir_csv, escribir_json, filas_gz, simbolo, ysym  # noqa: E402

BAJA_COTIZACION = {"25", "25-NSE", "25/A", "25-NSE/A"}
PERIODICOS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT", "10-QT"}
CORTE_ACTIVO = "2026-03-01"  # último informe periódico en los ~9 meses previos a la descarga (12/12/2026)
BAJA_REGISTRO = {"15-12B", "15-12G", "15-15D", "15F-12B", "15F-12G", "15F-15D", "15-12B/A", "15-12G/A", "15-15D/A"}


def main(o345, osub):
    out = FASE1 / "identidad"
    ed = DATOS / osub / "edgar"
    ent = {int(r["cik"]): r for r in filas_gz(ed / "entidades.csv.gz")}
    nombres = defaultdict(list)
    for r in filas_gz(ed / "nombres_anteriores.csv.gz"):
        nombres[int(r["cik"])].append(r)
    pres = list(filas_gz(ed / "presentaciones.csv.gz"))
    reg = list(filas_gz(ed / "registro_descargas.csv.gz"))
    sec_map = defaultdict(set)
    dueno_actual = defaultdict(set)  # ticker -> CIK que lo tiene hoy según la SEC
    nombre_sec = {}
    if (ed / "company_tickers_exchange.json").is_file():
        j = json.loads((ed / "company_tickers_exchange.json").read_text())
        ci, ti = j["fields"].index("cik"), j["fields"].index("ticker")
        for row in j["data"]:
            sec_map[int(row[ci])].add(simbolo(row[ti]))
            dueno_actual[simbolo(row[ti])].add(int(row[ci]))
            nombre_sec.setdefault(int(row[ci]), row[j["fields"].index("name")])
    # símbolos declarados en los Form 4 (todas las presentaciones) por CIK
    ide = defaultdict(list)
    with open(FASE1 / "form345" / "identidad_cik_simbolo_form345.csv", newline="") as f:
        for r in csv.DictReader(f):
            ide[int(r["emisor_cik"])].append(r)
    # fichas: ticker -> CIK (por accession)
    cmp_ = list(csv.DictReader(open(FASE1 / "comparacion" / "compras_fichas_vs_form4.csv", newline="")))
    tick_cik = defaultdict(set)
    for r in cmp_:
        if r.get("emisor_cik"):
            tick_cik[r["ticker"]].add(int(r["emisor_cik"]))
    ciks_fichas = {c for v in tick_cik.values() for c in v}
    # eventos
    ev = []
    for p in pres:
        f = p["form"]
        if f in BAJA_COTIZACION or f in BAJA_REGISTRO:
            ev.append({"cik": int(p["cik"]), "fecha": p["filingDate"], "tipo": "baja de cotización" if f in BAJA_COTIZACION else "baja de registro",
                       "formulario": f, "accession": p["accessionNumber"], "aceptacion": p["acceptanceDateTime"], "detalle": ""})
    for c, lst in nombres.items():
        for n in lst:
            if n["to"]:
                ev.append({"cik": c, "fecha": n["to"][:10], "tipo": "cambio de nombre", "formulario": "", "accession": "",
                           "aceptacion": "", "detalle": f"nombre anterior: {n['name']} (desde {n['from'][:10]})"})
    for c, lst in ide.items():
        validos = sorted((r for r in lst if r["simbolo_declarado"] not in ("", "NONE", "N/A", "NA", "[NONE]")),
                         key=lambda r: r["primera_presentacion"])
        for a, b in zip(validos, validos[1:]):
            if b["primera_presentacion"] > a["primera_presentacion"]:
                ev.append({"cik": c, "fecha": b["primera_presentacion"], "tipo": "nuevo símbolo en Form 4", "formulario": "",
                           "accession": "", "aceptacion": "", "detalle": f"{a['simbolo_declarado']} -> {b['simbolo_declarado']}"})
    ev.sort(key=lambda e: (e["cik"], e["fecha"]))
    escribir_csv(out / "eventos_por_cik.csv", ev)
    ev_por_cik = defaultdict(list)
    for e in ev:
        ev_por_cik[e["cik"]].append(e)
    # tabla de identidad por CIK (emisores de las fichas y emisores pedidos a EDGAR)
    ciks_pedidos = {int(r["cik"]) for r in reg if r["url"].endswith(f"CIK{int(r['cik']):010d}.json")}
    filas = []
    for c in sorted(ciks_pedidos | ciks_fichas):
        e = ent.get(c, {})
        sims = sorted(ide.get(c, []), key=lambda r: r["primera_presentacion"])
        bajas = [x for x in ev_por_cik.get(c, []) if x["tipo"].startswith("baja")]
        filas.append({
            "cik": c, "nombre_actual_edgar": e.get("name", ""), "tickers_edgar": e.get("tickers", ""),
            "bolsas_edgar": e.get("exchanges", ""), "tickers_sec_actual": ";".join(sorted(sec_map.get(c, []))),
            "simbolos_form4": " | ".join(f"{r['simbolo_declarado']} ({r['primera_presentacion']} a {r['ultima_presentacion']})" for r in sims),
            "nombres_anteriores": " | ".join(f"{n['name']} ({n['from'][:10]} a {n['to'][:10]})" for n in nombres.get(c, [])),
            "primera_baja_cotizacion": min((x["fecha"] for x in bajas if x["tipo"] == "baja de cotización"), default=""),
            "primera_baja_registro": min((x["fecha"] for x in bajas if x["tipo"] == "baja de registro"), default=""),
            "ultima_baja_cotizacion": max((x["fecha"] for x in bajas if x["tipo"] == "baja de cotización"), default=""),
            "ultima_baja_registro": max((x["fecha"] for x in bajas if x["tipo"] == "baja de registro"), default=""),
            "en_fichas": c in ciks_fichas, "tickers_en_fichas": ";".join(sorted(t for t, v in tick_cik.items() if c in v)),
            "edgar_descargado": c in ent})
    ult_periodico = {}
    for p_ in pres:
        if p_["form"] in PERIODICOS:
            c = int(p_["cik"])
            ult_periodico[c] = max(ult_periodico.get(c, ""), p_["filingDate"])
    for f_ in filas:
        c = f_["cik"]
        f_["ultimo_informe_periodico"] = ult_periodico.get(c, "")
        tiene_ticker = bool(sec_map.get(c))
        baja = bool(f_["primera_baja_cotizacion"] or f_["primera_baja_registro"])
        reciente = f_["ultimo_informe_periodico"] >= CORTE_ACTIVO
        if tiene_ticker and reciente:
            f_["estado_probable"] = "cotiza y presenta informes" + (" (con algún Form 25/15: otra clase o cambio de bolsa)" if baja else "")
        elif tiene_ticker:
            f_["estado_probable"] = "tiene ticker pero sin informes periódicos recientes"
        elif baja:
            f_["estado_probable"] = "deslistada o dada de baja"
        elif f_["ultimo_informe_periodico"]:
            f_["estado_probable"] = "sin ticker y sin informes recientes (probable baja sin formulario 25/15 en EDGAR)" if not reciente else "presenta informes pero sin ticker en la SEC"
        else:
            f_["estado_probable"] = "sin informes periódicos en EDGAR (fondo, LP o no obligado)"
    escribir_csv(out / "identidad_por_cik.csv", filas)
    # sin correspondencia
    sc = json.loads((ORIG / "puntuadas.json").read_text())
    sin_precio = {o["ticker"] for o in sc if o["status"] == "sin precios"}
    fichas_sin_precio = Counter(o["ticker"] for o in sc if o["status"] == "sin precios")
    precios = pickle.loads((ORIG / "prices.pkl").read_bytes())
    claves_precio = set(precios.keys())
    # ficha a ficha: ¿el ticker pertenece hoy a otro CIK y aun así había precios de Yahoo en la fecha del mail?
    ficha_cik = defaultdict(set)
    for r in cmp_:
        if r.get("emisor_cik"):
            ficha_cik[(r["mail"], r["ticker"])].add(int(r["emisor_cik"]))
    otra = []
    for o in sc:
        k = (o["mail_date"], o["ticker"])
        cs = ficha_cik.get(k, set())
        duenos = dueno_actual.get(simbolo(o["ticker"]), set())
        if not cs or not duenos or cs & duenos:
            continue
        px = precios.get(ysym(o["ticker"]))
        inicio = str(px.index[0].date()) if px is not None and not px.empty else ""
        otra.append({"mail": o["mail_date"], "ticker": o["ticker"], "cik_ficha": ";".join(map(str, sorted(cs))),
                     "nombre_ficha": "; ".join(ent.get(c, {}).get("name", "") for c in sorted(cs)),
                     "cik_dueno_actual": ";".join(map(str, sorted(duenos))),
                     "nombre_dueno_actual": "; ".join(ent.get(c, {}).get("name", "") or nombre_sec.get(c, "") for c in sorted(duenos)),
                     "estado_original": o["status"].split(":")[0], "inicio_precios_yahoo": inicio,
                     "habia_precios_en_la_fecha": bool(inicio) and inicio < o["mail_date"]})
    escribir_csv(out / "fichas_ticker_de_otro_cik_hoy.csv", otra)
    sinc = []
    for t, cs in sorted(tick_cik.items()):
        actuales = set().union(*(sec_map.get(c, set()) for c in cs))
        motivo = []
        if len(cs) > 1:
            motivo.append("ticker con varios CIK")
        if re.search(r"[^A-Z0-9.\-]", t):
            motivo.append("símbolo mal formado")
        if not actuales:
            motivo.append("CIK sin ticker actual en la SEC")
        elif simbolo(t) not in actuales:
            motivo.append("ticker distinto del actual en la SEC")
        if any(ev_por_cik.get(c) and any(x["tipo"].startswith("baja") for x in ev_por_cik[c]) for c in cs):
            motivo.append("emisor con baja")
        if motivo:
            sinc.append({"ticker_fichas": t, "ciks": ";".join(map(str, sorted(cs))), "tickers_sec_actuales": ";".join(sorted(actuales)),
                         "motivos": "; ".join(motivo), "sin_precios_en_backtest": t in sin_precio,
                         "fichas_sin_precios": fichas_sin_precio.get(t, 0)})
    escribir_csv(out / "tickers_sin_correspondencia.csv", sinc)
    res = {"ciks_pedidos_edgar": len(ciks_pedidos), "ciks_edgar_ok": len(ent), "ciks_en_fichas": len(ciks_fichas),
           "ciks_en_fichas_sin_edgar": len(ciks_fichas - set(ent)),
           "tickers_fichas": len(tick_cik), "tickers_fichas_sin_cik": 0,
           "tickers_con_varios_cik": sum(1 for v in tick_cik.values() if len(v) > 1),
           "tickers_sin_correspondencia_por_motivo": dict(Counter(m for s in sinc for m in s["motivos"].split("; "))),
           "ciks_fichas_sin_ticker_actual_sec": sum(1 for c in ciks_fichas if not sec_map.get(c)),
           "eventos_por_tipo": dict(Counter(e["tipo"] for e in ev)),
           "ciks_con_baja_cotizacion": len({e["cik"] for e in ev if e["tipo"] == "baja de cotización"}),
           "ciks_con_baja_registro": len({e["cik"] for e in ev if e["tipo"] == "baja de registro"}),
           "ciks_fichas_con_alguna_baja": len({e["cik"] for e in ev if e["tipo"].startswith("baja") and e["cik"] in ciks_fichas}),
           "tickers_sin_precios_backtest": len(sin_precio), "fichas_sin_precios_backtest": sum(fichas_sin_precio.values())}
    # ¿cuántos tickers sin precios tienen explicación en los datos de la SEC?
    expl = Counter()
    for t in sorted(sin_precio):
        cs = tick_cik.get(t, set())
        tags = []
        if not cs:
            tags.append("sin CIK")
        if re.search(r"[^A-Z0-9.\-]", t):
            tags.append("símbolo mal formado")
        if any(x["tipo"].startswith("baja") for c in cs for x in ev_por_cik.get(c, [])):
            tags.append("con baja SEC")
        if cs and not set().union(*(sec_map.get(c, set()) for c in cs)):
            tags.append("sin ticker actual")
        elif cs and simbolo(t) not in set().union(*(sec_map.get(c, set()) for c in cs)):
            tags.append("ticker cambiado")
        expl[" + ".join(tags) or "sin explicación en la SEC"] += 1
    res["tickers_sin_precios_por_explicacion"] = dict(sorted(expl.items(), key=lambda kv: (-kv[1], kv[0])))
    res["estado_probable_ciks_fichas"] = dict(Counter(f_["estado_probable"] for f_ in filas if f_["en_fichas"]))
    res["deslistadas_fichas_por_anio_ultima_baja"] = dict(sorted(Counter(
        max(f_["ultima_baja_cotizacion"], f_["ultima_baja_registro"])[:4] for f_ in filas
        if f_["en_fichas"] and f_["estado_probable"] == "deslistada o dada de baja").items()))
    # tickers sin precios que la SEC no explica: ¿había historia suficiente (22 sesiones) en Yahoo antes del mail?
    sin_expl = []
    for o in sc:
        if o["status"] != "sin precios":
            continue
        t = o["ticker"]
        px = precios.get(ysym(t))
        if px is None:
            motivo = "sin clave en la caché"
        elif px.empty:
            motivo = "Yahoo no devolvió precios"
        else:
            n = int((px.index < o["mail_date"]).sum())
            motivo = "historia insuficiente antes del mail (<22 sesiones)" if n < 22 else "con precios (revisar)"
        sin_expl.append({"mail": o["mail_date"], "ticker": t, "motivo_yahoo": motivo})
    res["fichas_sin_precios_por_motivo_yahoo"] = dict(Counter(x["motivo_yahoo"] for x in sin_expl))
    escribir_csv(out / "fichas_sin_precios_motivo_yahoo.csv", sin_expl)
    res["fichas_ticker_de_otro_cik_hoy"] = len(otra)
    res["fichas_ticker_de_otro_cik_hoy_por_estado"] = dict(Counter(x["estado_original"] for x in otra))
    res["fichas_ticker_de_otro_cik_hoy_con_precios_en_fecha"] = sum(1 for x in otra if x["habia_precios_en_la_fecha"])
    res["fichas_ticker_de_otro_cik_hoy_ok_con_precios"] = sum(1 for x in otra if x["habia_precios_en_la_fecha"] and x["estado_original"] == "ok")
    res["claves_precio_yahoo"] = len(claves_precio)
    res["claves_precio_sin_ticker_en_fichas"] = len({k for k in claves_precio} - {ysym(t) for t in tick_cik} - {"SPY", "BIL", "SHY", "IWM", "SPY_LARGO"})
    escribir_json(out / "resumen_identidad.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:3])
