"""Acciones en circulación y float XBRL point-in-time para cada ficha, y comparación con los datos de Yahoo usados.

Regla de disponibilidad: un hecho XBRL solo se usa para el mail del día d si su formulario se aceptó en EDGAR antes de
d. disponible_desde = día siguiente a la fecha de aceptación (EDGAR submissions); si no se conoce la aceptación, día
siguiente a 'filed'. Entre los hechos disponibles se toma el de fecha de referencia ('fin') más reciente.

Estimaciones (marcadas como tales en las columnas *_estimad*): capitalización con acciones XBRL y precio de la caché
congelada; float en % = EntityPublicFloat (USD, fecha de referencia propia) / (acciones XBRL más cercanas a esa fecha x
precio nominal de esa fecha). El precio de Yahoo viene ajustado por splits; se pasa a nominal con la columna Stock
Splits. No son datos publicados: sirven solo para medir cuánto difieren de los valores usados en el backtest original.

Uso: python3 -I xbrl_pit.py S0002 S0003
Escribe en auditoria/fase1/xbrl/. Lee meta.json y puntuadas.json originales sin modificarlos.
"""
import csv
import json
import pickle
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import DATOS, FASE1, ORIG, escribir_csv, escribir_json, filas_gz, num, ysym  # noqa: E402

ACCIONES = ("dei", "EntityCommonStockSharesOutstanding")
FLOAT = ("dei", "EntityPublicFloat")
ACCIONES_GAAP = ("us-gaap", "CommonStockSharesOutstanding")
MIN_ACCIONES = 10_000  # por debajo son valores de relleno (1, 100 o 1.000 acciones de sociedades recién creadas)
MAX_EDAD_ACCIONES = 400  # días entre la fecha de referencia y el mail para usar un número de acciones
MAX_EDAD_FLOAT = 640  # el float se publica una vez al año, unos 8-9 meses después de su fecha de referencia
MAX_DIAS_FLOAT_ACCIONES = 120


def disponibilidad(osub):
    acc = {}
    for p in filas_gz(DATOS / osub / "edgar" / "presentaciones.csv.gz"):
        if p["acceptanceDateTime"]:
            acc[p["accessionNumber"]] = date.fromisoformat(p["acceptanceDateTime"][:10])
    return acc


def cargar_hechos(oxb, acept):
    h = defaultdict(list)
    sin_aceptacion = 0
    for r in filas_gz(DATOS / oxb / "xbrl" / "hechos.csv.gz"):
        k = (r["taxonomia"], r["concepto"])
        if not r["fin"] or not r["filed"]:
            continue
        a = acept.get(r["accn"])
        if a is None:
            sin_aceptacion += 1
        disp = (a or date.fromisoformat(r["filed"])) + timedelta(days=1)
        h[(int(r["cik"]), k)].append({"valor": num(r["valor"]), "fin": r["fin"], "filed": r["filed"], "accn": r["accn"],
                                      "form": r["form"], "unidad": r["unidad"], "disponible_desde": disp.isoformat(),
                                      "aceptacion_conocida": a is not None})
    for v in h.values():
        v.sort(key=lambda x: (x["fin"], x["filed"]))
    return h, sin_aceptacion


def pit(lista, d):
    ok = [x for x in lista if x["disponible_desde"] <= d and x["valor"] is not None]
    if not ok:
        return None
    mejor_fin = max(x["fin"] for x in ok)
    return max((x for x in ok if x["fin"] == mejor_fin), key=lambda x: x["filed"])


def factor_splits_despues(px, dia):
    """Producto de los splits posteriores a 'dia' (para pasar un precio ajustado por splits a nominal)."""
    if px is None or "Stock Splits" not in px.columns:
        return 1.0
    sp = px["Stock Splits"]
    f = 1.0
    for r in sp[(sp.index > dia) & (sp > 0)]:
        f *= float(r)
    return f


def cierre_ajustado_antes(px, dia, incluido=False):
    if px is None or px.empty:
        return None, None
    h = px[px.index <= dia] if incluido else px[px.index < dia]
    if h.empty:
        return None, None
    return float(h["Close"].iloc[-1]), h.index[-1]


def shares_yahoo_at(m, d):
    h = m.get("shares_hist") or {}
    ks = sorted(k for k in h if k <= d)
    if ks:
        return h[ks[-1]], "shares_hist"
    v = m.get("sharesOutstanding") or m.get("impliedSharesOutstanding")
    return v, "actual"


def main(osub, oxb):
    out = FASE1 / "xbrl"
    acept = disponibilidad(osub)
    hechos, sin_acept = cargar_hechos(oxb, acept)
    import pandas as pd
    meta = json.loads((ORIG / "meta.json").read_text())
    precios = pickle.loads((ORIG / "prices.pkl").read_bytes())
    sc = json.loads((ORIG / "puntuadas.json").read_text())
    tick_cik = defaultdict(set)
    for r in csv.DictReader(open(FASE1 / "comparacion" / "compras_fichas_vs_form4.csv", newline="")):
        if r.get("emisor_cik"):
            tick_cik[(r["mail"], r["ticker"])].add(int(r["emisor_cik"]))
    filas = []
    for o in sc:
        d, t = o["mail_date"], o["ticker"]
        cs = tick_cik.get((d, t), set())
        f = {"mail": d, "ticker": t, "estado_original": o["status"].split(":")[0], "ciks": ";".join(map(str, sorted(cs)))}
        if len(cs) == 1:
            c = next(iter(cs))
            for nombre, k in (("acciones", ACCIONES), ("float_usd", FLOAT), ("acciones_gaap", ACCIONES_GAAP)):
                x = pit(hechos.get((c, k), []), d)
                f[f"{nombre}_xbrl"] = x["valor"] if x else ""
                f[f"{nombre}_fin"] = x["fin"] if x else ""
                f[f"{nombre}_disponible_desde"] = x["disponible_desde"] if x else ""
                f[f"{nombre}_accn"] = x["accn"] if x else ""
                f[f"{nombre}_edad_dias"] = (date.fromisoformat(d) - date.fromisoformat(x["fin"])).days if x else ""
                # ¿había un hecho con esa fecha de referencia que aún no estaba publicado el día del mail?
                fut = [y for y in hechos.get((c, k), []) if y["fin"] <= d < y["disponible_desde"]]
                f[f"{nombre}_hechos_no_publicados_aun"] = len(fut)
        px = precios.get(ysym(t))
        if len(cs) == 1 and px is not None and not px.empty:
            c = next(iter(cs))
            # acciones para la estimación: el hecho publicado más reciente de dei o us-gaap, sin valores de relleno
            todas = [y for y in hechos.get((c, ACCIONES), []) + hechos.get((c, ACCIONES_GAAP), [])
                     if y["valor"] and y["valor"] >= MIN_ACCIONES]
            x = pit(todas, d)
            cierre, _ = cierre_ajustado_antes(px, pd.Timestamp(d))
            if not x:
                f["cap_estimada_motivo_sin_dato"] = "sin acciones XBRL publicadas"
            elif (date.fromisoformat(d) - date.fromisoformat(x["fin"])).days > MAX_EDAD_ACCIONES:
                f["cap_estimada_motivo_sin_dato"] = "acciones XBRL de más de 400 días"
            elif not cierre:
                f["cap_estimada_motivo_sin_dato"] = "sin cierre de Yahoo"
            else:
                f["acciones_estimacion"] = x["valor"]
                f["acciones_estimacion_fin"] = x["fin"]
                f["cap_estimada_xbrl"] = x["valor"] * cierre * factor_splits_despues(px, pd.Timestamp(x["fin"]))
            fl = pit(hechos.get((c, FLOAT), []), d)
            if fl and fl["valor"] <= 0:
                f["float_estimado_motivo_sin_dato"] = "float XBRL = 0 (no cotizaba en la fecha de referencia)"
            elif fl and (date.fromisoformat(d) - date.fromisoformat(fl["fin"])).days > MAX_EDAD_FLOAT:
                f["float_estimado_motivo_sin_dato"] = "float XBRL de más de 640 días"
            elif fl:
                cands = [y for y in todas if y["disponible_desde"] <= d and
                         abs((date.fromisoformat(y["fin"]) - date.fromisoformat(fl["fin"])).days) <= MAX_DIAS_FLOAT_ACCIONES]
                pc, _ = cierre_ajustado_antes(px, pd.Timestamp(fl["fin"]), incluido=True)
                if not cands:
                    f["float_estimado_motivo_sin_dato"] = "sin acciones XBRL a menos de 120 días de la fecha del float"
                elif not pc:
                    f["float_estimado_motivo_sin_dato"] = "sin cierre de Yahoo en la fecha del float"
                else:
                    y = min(cands, key=lambda y: abs((date.fromisoformat(y["fin"]) - date.fromisoformat(fl["fin"])).days))
                    nominal = pc * factor_splits_despues(px, pd.Timestamp(fl["fin"]))
                    acc_en_fecha_float = y["valor"] * (factor_splits_despues(px, pd.Timestamp(y["fin"])) /
                                                       factor_splits_despues(px, pd.Timestamp(fl["fin"])))
                    f["float_pct_estimado_xbrl"] = 100 * fl["valor"] / (nominal * acc_en_fecha_float)
                    f["dias_entre_float_y_acciones"] = abs((date.fromisoformat(y["fin"]) - date.fromisoformat(fl["fin"])).days)
            else:
                f["float_estimado_motivo_sin_dato"] = "sin float XBRL publicado"
        f["cap_original"] = o.get("market_cap_num") or ""
        m = meta.get(ysym(t), {})
        sy, fuente = shares_yahoo_at(m, d)
        f["acciones_yahoo_usadas"] = num(sy) if sy else ""
        f["fuente_acciones_yahoo"] = fuente if sy else ""
        f["acciones_yahoo_actual"] = num(m.get("sharesOutstanding")) or ""
        f["float_yahoo_actual"] = num(m.get("floatShares")) or ""
        f["float_pct_original"] = o.get("float_pct", "")
        ax, ay = f.get("acciones_xbrl"), f["acciones_yahoo_usadas"]
        f["ratio_acciones_yahoo_xbrl"] = (ay / ax) if ax and ay else ""
        filas.append(f)
    campos = list(dict.fromkeys(k for f in filas for k in f))
    escribir_csv(out / "fichas_acciones_float_pit.csv", filas, campos)
    n = len(filas)
    con_cik = [f for f in filas if f["ciks"] and ";" not in f["ciks"]]
    ratios = [f["ratio_acciones_yahoo_xbrl"] for f in filas if f["ratio_acciones_yahoo_xbrl"] != ""]
    res = {"fichas": n, "fichas_con_un_cik": len(con_cik),
           "hechos_xbrl_sin_hora_de_aceptacion": sin_acept,
           "fichas_con_acciones_xbrl_pit": sum(1 for f in con_cik if f.get("acciones_xbrl") != ""),
           "fichas_con_float_xbrl_pit": sum(1 for f in con_cik if f.get("float_usd_xbrl") != ""),
           "fichas_con_acciones_gaap_pit": sum(1 for f in con_cik if f.get("acciones_gaap_xbrl") != ""),
           "fichas_sin_ningun_dato_xbrl": sum(1 for f in con_cik if f.get("acciones_xbrl") == "" and f.get("float_usd_xbrl") == ""
                                              and f.get("acciones_gaap_xbrl") == ""),
           "edad_mediana_acciones_dias": statistics.median([f["acciones_edad_dias"] for f in con_cik if f.get("acciones_edad_dias") != ""] or [0]),
           "edad_mediana_float_dias": statistics.median([f["float_usd_edad_dias"] for f in con_cik if f.get("float_usd_edad_dias") != ""] or [0]),
           "fichas_con_dato_acciones_aun_no_publicado": sum(1 for f in con_cik if (f.get("acciones_hechos_no_publicados_aun") or 0) > 0),
           "comparables_acciones": len(ratios),
           "ratio_yahoo_xbrl_mediana": statistics.median(ratios) if ratios else None,
           "ratio_yahoo_xbrl_fuera_de_10pct": sum(1 for r in ratios if not 0.9 <= r <= 1.1),
           "ratio_yahoo_xbrl_fuera_de_x2": sum(1 for r in ratios if not 0.5 <= r <= 2),
           "ratio_yahoo_xbrl_fuera_de_x10": sum(1 for r in ratios if not 0.1 <= r <= 10),
           "fuente_acciones_yahoo": dict(Counter(f["fuente_acciones_yahoo"] or "sin dato" for f in filas)),
           "por_estado_original": {}}
    for st in ("ok", "descartada", "sin precios"):
        g = [f for f in con_cik if f["estado_original"] == st]
        res["por_estado_original"][st] = {"fichas": len(g), "con_acciones_xbrl": sum(1 for f in g if f.get("acciones_xbrl") != ""),
                                          "con_float_xbrl": sum(1 for f in g if f.get("float_usd_xbrl") != "")}
    # comparación con los valores usados en el backtest original (sin recalcular la estrategia)
    caps = [(f["cap_original"], f["cap_estimada_xbrl"]) for f in filas if f.get("cap_original") and f.get("cap_estimada_xbrl")]
    rc = [a / b for a, b in caps if b]
    causa = Counter()
    for f in filas:
        a, b = f.get("cap_original"), f.get("cap_estimada_xbrl")
        if not a or not b or 0.5 <= a / b <= 2:
            continue
        ay, ax = f.get("acciones_yahoo_usadas"), f.get("acciones_estimacion")
        if ay and ax and 0.9 <= ay / ax <= 1.1:
            causa["mismas acciones: el precio ajustado por splits posteriores no cuadra con las acciones de la fecha"] += 1
        else:
            causa["acciones de Yahoo distintas de las publicadas en XBRL"] += 1
    res["motivos_sin_cap_estimada"] = dict(Counter(f.get("cap_estimada_motivo_sin_dato", "") for f in filas if f.get("cap_estimada_motivo_sin_dato")))
    res["motivos_sin_float_estimado"] = dict(Counter(f.get("float_estimado_motivo_sin_dato", "") for f in filas if f.get("float_estimado_motivo_sin_dato")))
    res["cap_fuera_de_x2_por_causa"] = dict(causa)
    res["cap"] = {"comparables": len(caps), "ratio_original_xbrl_mediana": statistics.median(rc) if rc else None,
                  "fuera_de_x2": sum(1 for r in rc if not 0.5 <= r <= 2),
                  "original_mayor_100MM": sum(1 for a, b in caps if a > 1e11),
                  "xbrl_mayor_100MM": sum(1 for a, b in caps if b > 1e11),
                  "cruzan_umbral_50M_original_si_xbrl_no": sum(1 for a, b in caps if a >= 5e7 > b),
                  "cruzan_umbral_50M_original_no_xbrl_si": sum(1 for a, b in caps if b >= 5e7 > a)}
    fls = [(f["float_pct_original"], f["float_pct_estimado_xbrl"]) for f in filas
           if f.get("float_pct_original") not in ("", None) and f.get("float_pct_estimado_xbrl") not in ("", None)]
    dif = [b - a for a, b in fls]
    res["float_pct"] = {"comparables": len(fls), "diferencia_mediana_puntos_xbrl_menos_original": statistics.median(dif) if dif else None,
                        "estimado_fuera_de_0_120": sum(1 for a, b in fls if not 0 <= b <= 120),
                        "original_ge_50_estimado_lt_50": sum(1 for a, b in fls if a >= 50 > b),
                        "original_lt_50_estimado_ge_50": sum(1 for a, b in fls if b >= 50 > a),
                        "fichas_con_float_original": sum(1 for f in filas if f.get("float_pct_original") not in ("", None)),
                        "fichas_con_float_estimado": sum(1 for f in filas if f.get("float_pct_estimado_xbrl") not in ("", None))}
    # acciones y float históricos recuperados (todos los emisores pedidos)
    res["emisores_con_acciones_dei"] = len({c for (c, k) in hechos if k == ACCIONES})
    res["emisores_con_float_dei"] = len({c for (c, k) in hechos if k == FLOAT})
    res["emisores_con_acciones_gaap"] = len({c for (c, k) in hechos if k == ACCIONES_GAAP})
    res["hechos_acciones_dei"] = sum(len(v) for (c, k), v in hechos.items() if k == ACCIONES)
    res["hechos_float_dei"] = sum(len(v) for (c, k), v in hechos.items() if k == FLOAT)
    res["hechos_acciones_gaap"] = sum(len(v) for (c, k), v in hechos.items() if k == ACCIONES_GAAP)
    escribir_json(out / "resumen_xbrl.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main(*sys.argv[1:3])
