"""F2.0: reconciliación de fichas sin precios frente a compras sin precio, y perfil de las fichas sin precios.

Solo lee salidas de la Fase 1, datos de S0001-S0003 y la copia congelada de backtest/out. Escribe en auditoria/fase2/f20/.
Uso: python3 -I f20_reconciliacion.py
"""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F1 = REPO / "auditoria" / "fase1"
D = REPO / "auditoria" / "datos_fase1"
OUT = REPO / "auditoria" / "fase2" / "f20"
csv.field_size_limit(10**9)


def leer(p):
    return list(csv.DictReader(open(p, newline="")))


def escribir(p, filas):
    p.parent.mkdir(parents=True, exist_ok=True)
    campos = list(dict.fromkeys(k for f in filas for k in f)) or ["vacio"]
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, campos)
        w.writeheader()
        w.writerows(filas)


def orden(c):
    return dict(sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0]))))


def main():
    sc = json.loads((REPO / "backtest" / "out" / "puntuadas.json").read_text())
    estado = {(o["mail_date"], o["ticker"]): o["status"].split(":")[0] for o in sc}
    motivo = {(r["mail"], r["ticker"]): r["motivo_yahoo"] for r in leer(F1 / "identidad" / "fichas_sin_precios_motivo_yahoo.csv")}
    compras = leer(F1 / "coherencia" / "compras_publicacion_y_precio.csv")
    flags = {r["accession"]: r for r in leer(F1 / "comparacion" / "compras_fichas_vs_form4.csv")}

    def grupo(k):
        return estado[k] if estado[k] != "sin precios" else "sin precios: " + motivo[k]

    # 1. reconciliación
    tabla = Counter((grupo((r["mail"], r["ticker"])), r["precio"]) for r in compras)
    fichas_g = Counter(grupo(k) for k in estado)
    compras_g = Counter(grupo((r["mail"], r["ticker"])) for r in compras)
    filas = [{"grupo_ficha": g, "categoria_precio_compra": c, "compras": n, "fichas_del_grupo": fichas_g[g]}
             for (g, c), n in sorted(tabla.items())]
    escribir(OUT / "reconciliacion_fichas_compras.csv", filas)
    sin = [r for r in compras if grupo((r["mail"], r["ticker"])) == "sin precios: Yahoo no devolvió precios"]
    res = {"fichas_por_grupo": dict(sorted(fichas_g.items())), "compras_por_grupo": dict(sorted(compras_g.items())),
           "compras_sin_precio_de_yahoo": sum(1 for r in compras if r["precio"] == "sin precio de Yahoo"),
           "compras_sin_precio_de_yahoo_fuera_de_las_1697": sum(1 for r in compras if r["precio"] == "sin precio de Yahoo"
                                                                 and grupo((r["mail"], r["ticker"])) != "sin precios: Yahoo no devolvió precios"),
           "compras_por_ficha_en_las_1697": round(len(sin) / max(1, fichas_g["sin precios: Yahoo no devolvió precios"]), 3),
           "de_las_2336": {
               "accessions_distintas": len({r["accession"] for r in sin}),
               "tickers_distintos": len({r["ticker"] for r in sin}),
               "ciks_distintos": len({r["emisor_cik"] for r in sin if r["emisor_cik"]}),
               "repetidas_en_otro_formulario_de_la_ficha": sum(1 for r in sin if flags[r["accession"]]["compra_repetida_en_otro_formulario_de_la_ficha"] == "True"),
               "enmiendas": sum(1 for r in sin if flags[r["accession"]]["es_enmienda"] == "True"),
               "formulario_conjunto": sum(1 for r in sin if flags[r["accession"]]["n_declarantes"] not in ("", "1"))}}
    # 2. perfil de las 1.697 fichas sin precios (y de las 609 con historia corta)
    ent = {int(r["cik"]): r for r in csv.DictReader(gzip.open(D / "S0002" / "edgar" / "entidades.csv.gz", "rt", newline=""))}
    ident = {int(r["cik"]): r for r in leer(F1 / "identidad" / "identidad_por_cik.csv")}
    xb = {(r["mail"], r["ticker"]): r for r in leer(F1 / "xbrl" / "fichas_acciones_float_pit.csv")}
    ficha_cik = defaultdict(set)
    for r in compras:
        if r["emisor_cik"]:
            ficha_cik[(r["mail"], r["ticker"])].add(int(r["emisor_cik"]))

    def division(sic):
        try:
            s = int(sic)
        except (TypeError, ValueError):
            return "sin SIC"
        for lo, hi, n in ((100, 999, "agricultura"), (1000, 1499, "minería"), (1500, 1799, "construcción"),
                          (2000, 3999, "manufactura"), (4000, 4999, "transporte y servicios públicos"),
                          (5000, 5199, "comercio mayorista"), (5200, 5999, "comercio minorista"),
                          (6000, 6799, "finanzas, seguros e inmobiliario"), (7000, 8999, "servicios"),
                          (9100, 9999, "administración y otros")):
            if lo <= s <= hi:
                return n
        return "otro"

    def tramo_float(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return "sin float XBRL"
        if v <= 0:
            return "float 0 (no cotizaba en la fecha de referencia)"
        for lim, n in ((50e6, "< 50 M$"), (250e6, "50-250 M$"), (1e9, "250 M$ - 1.000 M$"), (1e10, "1.000-10.000 M$")):
            if v < lim:
                return n
        return ">= 10.000 M$"

    perfiles = {}
    detalle = []
    for g in ("sin precios: Yahoo no devolvió precios", "sin precios: historia insuficiente antes del mail (<22 sesiones)"):
        ks = sorted(k for k in estado if grupo(k) == g)
        p = {"fichas": len(ks), "por_anio_mail": orden(Counter(k[0][:4] for k in ks)),
             "por_sector_sic": orden(Counter(division(ent.get(next(iter(ficha_cik[k])), {}).get("sic")) if len(ficha_cik[k]) == 1 else "varios CIK" for k in ks)),
             "por_float_publicado_xbrl": orden(Counter(tramo_float(xb.get(k, {}).get("float_usd_xbrl")) for k in ks)),
             "por_estado_del_emisor": orden(Counter(ident.get(next(iter(ficha_cik[k])), {}).get("estado_probable", "sin dato") if len(ficha_cik[k]) == 1 else "varios CIK" for k in ks)),
             "tickers_distintos": len({k[1] for k in ks}),
             "top_tickers": dict(Counter(k[1] for k in ks).most_common(15))}
        perfiles[g] = p
        for k in ks:
            c = next(iter(ficha_cik[k])) if len(ficha_cik[k]) == 1 else None
            detalle.append({"grupo": g, "mail": k[0], "ticker": k[1], "cik": c or "", "sector_sic": division(ent.get(c, {}).get("sic")) if c else "",
                            "float_publicado_xbrl_usd": xb.get(k, {}).get("float_usd_xbrl", ""),
                            "estado_emisor": ident.get(c, {}).get("estado_probable", "") if c else "",
                            "ultima_baja": max(ident.get(c, {}).get("ultima_baja_cotizacion", ""), ident.get(c, {}).get("ultima_baja_registro", "")) if c else ""})
    # 3. ¿las 609 fichas con "historia insuficiente" son salidas a bolsa o series de Yahoo truncadas?
    import pickle
    from datetime import date, timedelta
    precios = pickle.loads((REPO / "backtest" / "out" / "prices.pkl").read_bytes())
    PER = {"10-K", "10-Q", "20-F", "40-F", "10-K/A", "10-Q/A", "20-F/A", "40-F/A", "10-KT", "10-QT"}
    primer_periodico = {}
    for r in csv.DictReader(gzip.open(D / "S0002" / "edgar" / "presentaciones.csv.gz", "rt", newline="")):
        if r["form"] in PER:
            c = int(r["cik"])
            if c not in primer_periodico or r["filingDate"] < primer_periodico[c]:
                primer_periodico[c] = r["filingDate"]
    corta = []
    for k in sorted(k for k in estado if grupo(k) == "sin precios: historia insuficiente antes del mail (<22 sesiones)"):
        c = next(iter(ficha_cik[k])) if len(ficha_cik[k]) == 1 else None
        px = precios.get(k[1].replace(".", "-").replace("/", "-"))
        ini = str(px.index[0].date()) if px is not None and not px.empty else ""
        pp = primer_periodico.get(c, "") if c else ""
        limite = (date.fromisoformat(k[0]) - timedelta(days=90)).isoformat()
        if not c:
            cls = "sin CIK único"
        elif pp and pp <= limite:
            cls = "serie de Yahoo truncada: el emisor ya presentaba informes periódicos"
        else:
            cls = "probable salida a bolsa reciente"
        corta.append({"mail": k[0], "ticker": k[1], "cik": c or "", "inicio_yahoo": ini, "primer_informe_periodico_edgar": pp,
                      "clasificacion": cls})
    escribir(OUT / "fichas_historia_corta_clasificadas.csv", corta)
    res["historia_insuficiente_609"] = {"por_clasificacion": orden(Counter(x["clasificacion"] for x in corta)),
                                        "tickers_por_clasificacion": {c: len({x["ticker"] for x in corta if x["clasificacion"] == c})
                                                                      for c in sorted({x["clasificacion"] for x in corta})},
                                        "regla": "truncada si el primer 10-K/10-Q/20-F/40-F en EDGAR es al menos 90 días anterior al mail"}
    res["perfil"] = perfiles
    escribir(OUT / "fichas_sin_precios_perfil.csv", detalle)
    (OUT / "resumen_f20.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
