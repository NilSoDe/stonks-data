"""Compara dos ejecuciones de reproducir_original.py (p. ej. E0002 frente a E0001) sin escribir en ninguna de ellas.

Uso:
  python -I comparar_ejecuciones.py <trabajo_A> <resultados_A> <trabajo_B> <resultados_B> <salida_nueva>

Lee (solo lectura) prices.pkl y puntuadas.json de cada carpeta de trabajo, y curva_diaria.csv, operaciones.csv y
metricas.json de cada carpeta de resultados. Escribe solo en <salida_nueva>, que no puede existir.
"""
import csv
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

FIN_PERIODO = "2026-09-30"


def leer_csv(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def escribir_csv(p, filas, campos=None):
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, campos or (list(filas[0]) if filas else ["vacio"]))
        w.writeheader()
        w.writerows(filas)


def deriva_precios(pa, pb):
    filas = []
    for k in sorted(set(pa) | set(pb)):
        a, b = pa.get(k), pb.get(k)
        va = a is None or a.empty
        vb = b is None or b.empty
        f = {"ticker": k, "vacio_A": va, "vacio_B": vb, "filas_A": 0 if va else len(a), "filas_B": 0 if vb else len(b)}
        if not va and not vb:
            a2 = a[a.index <= FIN_PERIODO]
            b2 = b[b.index <= FIN_PERIODO]
            comun = a2.index.intersection(b2.index)
            f["fechas_solo_A"] = len(a2.index.difference(b2.index))
            f["fechas_solo_B"] = len(b2.index.difference(a2.index))
            for col in ("Close", "Adj Close", "Open"):
                x, y = a2.loc[comun, col].astype(float), b2.loc[comun, col].astype(float)
                rel = ((y - x).abs() / x.abs().replace(0, np.nan)).dropna()
                f[f"max_dif_rel_{col}"] = float(rel.max()) if len(rel) else None
                f[f"mediana_dif_rel_{col}"] = float(rel.median()) if len(rel) else None
            sa = a2["Stock Splits"] if "Stock Splits" in a2 else None
            sb = b2["Stock Splits"] if "Stock Splits" in b2 else None
            if sa is not None and sb is not None:
                f["splits_A"] = int((sa > 0).sum())
                f["splits_B"] = int((sb > 0).sum())
        filas.append(f)
    return filas


def main(ta, ra, tb, rb, salida):
    salida = Path(salida)
    if salida.exists():
        sys.exit(f"{salida} ya existe: no sobrescribo")
    ta, ra, tb, rb = map(Path, (ta, ra, tb, rb))
    pa = pickle.loads((ta / "src/backtest/out/prices.pkl").read_bytes())
    pb = pickle.loads((tb / "src/backtest/out/prices.pkl").read_bytes())
    dp = deriva_precios(pa, pb)
    del pa, pb
    sa = json.loads((ta / "src/backtest/out/puntuadas.json").read_text())
    sb = json.loads((tb / "src/backtest/out/puntuadas.json").read_text())
    clave = lambda o: (o["mail_date"], o["ticker"])  # noqa: E731
    da, db = {clave(o): o for o in sa}, {clave(o): o for o in sb}
    sen = []
    for k in sorted(set(da) | set(db)):
        a, b = da.get(k, {}), db.get(k, {})
        za = bool(a.get("status") == "ok" and a.get("zona_rebote"))
        zb = bool(b.get("status") == "ok" and b.get("zona_rebote"))
        if a.get("status") != b.get("status") or za != zb or a.get("stars") != b.get("stars"):
            sen.append({"mail": k[0], "ticker": k[1], "estado_A": a.get("status"), "estado_B": b.get("status"),
                        "zona_A": za, "zona_B": zb, "estrellas_A": a.get("stars"), "estrellas_B": b.get("stars"),
                        "from_high_A": a.get("from_high"), "from_high_B": b.get("from_high"),
                        "upside_A": a.get("upside"), "upside_B": b.get("upside")})
    oa = {(o["ticker"], o["mail"], o["entrada"]): o for o in leer_csv(ra / "operaciones.csv")}
    ob = {(o["ticker"], o["mail"], o["entrada"]): o for o in leer_csv(rb / "operaciones.csv")}
    ops = []
    for k in sorted(set(oa) | set(ob)):
        a, b = oa.get(k), ob.get(k)
        pnl_a = float(a["pnl"]) if a else None
        pnl_b = float(b["pnl"]) if b else None
        if a and b and abs(pnl_a - pnl_b) < 1e-9 and a["salida"] == b["salida"]:
            continue
        ops.append({"ticker": k[0], "mail": k[1], "entrada": k[2], "en_A": bool(a), "en_B": bool(b),
                    "salida_A": a["salida"] if a else "", "salida_B": b["salida"] if b else "",
                    "pnl_A": pnl_a, "pnl_B": pnl_b,
                    "dif_pnl": (pnl_b or 0) - (pnl_a or 0)})
    ca = {r["fecha"]: float(r["patrimonio_usd"]) for r in leer_csv(ra / "curva_diaria.csv")}
    cb = {r["fecha"]: float(r["patrimonio_usd"]) for r in leer_csv(rb / "curva_diaria.csv")}
    cur = [{"fecha": d, "patrimonio_A": ca.get(d), "patrimonio_B": cb.get(d),
            "dif_usd": (cb[d] - ca[d]) if d in ca and d in cb else None} for d in sorted(set(ca) | set(cb))]
    ma = json.loads((ra / "metricas.json").read_text())["metricas"]
    mb = json.loads((rb / "metricas.json").read_text())["metricas"]
    met = {k: {"A": ma[k], "B": mb.get(k), "dif": (mb[k] - ma[k]) if isinstance(ma[k], (int, float)) and
                not isinstance(ma[k], bool) and isinstance(mb.get(k), (int, float)) else None}
           for k in ma if not isinstance(ma[k], dict)}
    con = [f for f in dp if not f["vacio_A"] and not f["vacio_B"]]
    umbral = lambda col, u: sum(1 for f in con if (f.get(f"max_dif_rel_{col}") or 0) > u)  # noqa: E731
    resumen = {
        "tickers": len(dp), "vacios_A": sum(f["vacio_A"] for f in dp), "vacios_B": sum(f["vacio_B"] for f in dp),
        "vacios_solo_A": sum(f["vacio_A"] and not f["vacio_B"] for f in dp),
        "vacios_solo_B": sum(f["vacio_B"] and not f["vacio_A"] for f in dp),
        "con_datos_en_ambas": len(con),
        "tickers_con_fechas_distintas": sum(1 for f in con if f["fechas_solo_A"] or f["fechas_solo_B"]),
        "tickers_splits_distintos": sum(1 for f in con if f.get("splits_A") != f.get("splits_B")),
        **{f"tickers_dif_{col}_mayor_{u}": umbral(col, u) for col in ("Close", "Adj Close") for u in (1e-9, 1e-3, 1e-2, 1e-1)},
        "fichas_A": len(sa), "fichas_B": len(sb),
        "ok_A": sum(o["status"] == "ok" for o in sa), "ok_B": sum(o["status"] == "ok" for o in sb),
        "zona_A": sum(1 for o in sa if o.get("status") == "ok" and o.get("zona_rebote")),
        "zona_B": sum(1 for o in sb if o.get("status") == "ok" and o.get("zona_rebote")),
        "fichas_con_diferencias": len(sen),
        "operaciones_A": len(oa), "operaciones_B": len(ob),
        "operaciones_solo_A": sum(1 for o in ops if o["en_A"] and not o["en_B"]),
        "operaciones_solo_B": sum(1 for o in ops if o["en_B"] and not o["en_A"]),
        "operaciones_comunes_distintas": sum(1 for o in ops if o["en_A"] and o["en_B"]),
        "max_dif_diaria_patrimonio_usd": max((abs(c["dif_usd"]) for c in cur if c["dif_usd"] is not None), default=None),
        "metricas": met,
    }
    salida.mkdir(parents=True)
    (salida / "resumen.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False, default=str))
    escribir_csv(salida / "deriva_precios_por_ticker.csv", dp,
                 sorted({k for f in dp for k in f}, key=lambda k: (k != "ticker", k)))
    escribir_csv(salida / "fichas_diferentes.csv", sen, None if sen else ["sin_diferencias"])
    escribir_csv(salida / "operaciones_diferentes.csv", ops, None if ops else ["sin_diferencias"])
    escribir_csv(salida / "curvas_comparadas.csv", cur)
    print(json.dumps({k: v for k, v in resumen.items() if k != "metricas"}, indent=1, default=str))


if __name__ == "__main__":
    main(*sys.argv[1:6])
