"""Afina la cuenta de señales: filtro de mercado, stop-loss, tamaño de posición y dónde aparcar el efectivo.
Usa out/puntuadas.json (simulate.py report) y out/prices.pkl. Ajuste en oct 2021 - sep 2024, validación oct 2024 - sep 2026."""
import itertools
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
FEE, CAP, MAXH = 0.001, 10_000.0, 130
ysym = lambda t: t.replace(".", "-").replace("/", "-")  # noqa: E731

sc = json.loads((OUT / "puntuadas.json").read_text())
P = pickle.loads((OUT / "prices.pkl").read_bytes())
spy = P["SPY"]
CAL = spy.index[(spy.index >= "2021-10-01") & (spy.index <= "2026-09-30")]
N = len(CAL)
spy_c = spy["Adj Close"].reindex(CAL).to_numpy()
sma200 = spy["Adj Close"].rolling(200).mean().reindex(CAL).to_numpy()


def _banda(c, m, up=1.02, dn=0.98):
    out, st = [], False
    for x, y in zip(c, m):
        st = (x > y * up) if not st else not (x < y * dn)
        out.append(st)
    return np.array(out)


_sl = P["SPY_LARGO"]["Adj Close"]
_iw = P["IWM"]["Adj Close"]
REG = {  # filtros de mercado: True = se permiten compras nuevas (y el efectivo puede ir a SPY)
    "spy200": spy_c > sma200,
    "spy200_banda": _banda(spy_c, sma200),
    "spy_cruce": (_sl.rolling(50).mean() > _sl.rolling(200).mean()).reindex(CAL).to_numpy(),
    "iwm200": (_iw > _iw.rolling(200).mean()).reindex(CAL).to_numpy(),
}
regime_up = REG["spy200"]
bil_c = P["BIL"]["Adj Close"].reindex(CAL).ffill().to_numpy()

SETS = {
    "tres_estrellas": lambda o: o.get("stars") == 3,
    "zona_rebote": lambda o: o.get("status") == "ok" and o.get("zona_rebote"),
    "union": lambda o: o.get("stars") == 3 or (o.get("status") == "ok" and o.get("zona_rebote")),
}

# Señales precalculadas: día de entrada (índice del calendario), precio de entrada y cierres ajustados siguientes.
SIG = []
for o in sorted(sc, key=lambda o: o["mail_date"]):
    if not (o.get("stars") == 3 or (o.get("status") == "ok" and o.get("zona_rebote"))):
        continue
    px = P.get(ysym(o["ticker"]))
    if px is None or px.empty:
        continue
    i0 = CAL.searchsorted(pd.Timestamp(o["mail_date"]))
    if i0 >= N or CAL[i0] not in px.index:
        continue
    r = px.loc[CAL[i0]]
    entry = float(r["Open"]) * float(r["Adj Close"]) / float(r["Close"])
    closes = px["Adj Close"].reindex(CAL[i0:i0 + MAXH]).ffill().to_numpy()
    if not entry > 0 or np.isnan(closes[0]):
        continue
    SIG.append({"i0": i0, "sym": ysym(o["ticker"]), "entry": entry, "path": closes / entry, "o": o})


def run(strat, w, hold=21, regime=None, stop=None, idle="cash", a=0, b=N - 1):
    """Devuelve la curva diaria (entre los índices a y b) y la exposición media a señales."""
    pick = SETS[strat]
    by_day = {}
    for s in SIG:
        if a <= s["i0"] <= b and pick(s["o"]):
            by_day.setdefault(s["i0"], []).append(s)
    up = REG[regime] if regime else REG["spy200"]
    cash, pos, curve, expo, ntr = CAP, [], [], [], 0
    for i in range(a, b + 1):
        if i > a:  # el efectivo aparcado sigue a su activo
            if idle == "spy" or (idle == "spy_regime" and up[i - 1]):
                cash *= spy_c[i] / spy_c[i - 1]
            elif idle in ("bil", "spy_regime"):
                cash *= bil_c[i] / bil_c[i - 1]
        keep = []
        for p in pos:
            k = i - p["s"]["i0"]
            rel = p["s"]["path"][min(k, len(p["s"]["path"]) - 1)]
            if np.isnan(rel):
                rel = p["last"]
            p["last"] = rel
            if k >= hold or (stop is not None and rel / 1.0 <= 1 + stop):
                cash += p["sh"] * rel * p["s"]["entry"] * (1 - FEE)
            else:
                keep.append(p)
        pos = keep
        val = cash + sum(p["sh"] * p["last"] * p["s"]["entry"] for p in pos)
        if not (regime and not up[max(i - 1, 0)]):
            for s in by_day.get(i, []):
                if any(p["s"]["sym"] == s["sym"] for p in pos):
                    continue
                amt = min(val * w, cash)
                if amt < val * w * 0.5:
                    continue
                cash -= amt
                pos.append({"s": s, "sh": amt * (1 - FEE) / s["entry"], "last": s["path"][0] if not np.isnan(s["path"][0]) else 1.0})
                ntr += 1
        val = cash + sum(p["sh"] * p["last"] * p["s"]["entry"] for p in pos)
        curve.append(val)
        expo.append(1 - cash / val)
    return pd.Series(curve, index=CAL[a:b + 1]), float(np.mean(expo)), ntr


def stats(c):
    yrs = (c.index[-1] - c.index[0]).days / 365.25
    cagr = (c.iloc[-1] / c.iloc[0]) ** (1 / yrs) - 1
    dd = float((c / c.cummax() - 1).min())
    return {"final": float(c.iloc[-1] / c.iloc[0] * CAP), "cagr": cagr, "dd": dd, "calmar": cagr / abs(dd) if dd else 0}


def spy_stats(a, b, regime=None):
    s = pd.Series(spy_c[a:b + 1], index=CAL[a:b + 1])
    if regime:
        v = [CAP]
        for i in range(a + 1, b + 1):
            r = spy_c[i] / spy_c[i - 1] if REG[regime][i - 1] else bil_c[i] / bil_c[i - 1]
            v.append(v[-1] * r)
        s = pd.Series(v, index=CAL[a:b + 1])
    return stats(s)


if __name__ == "__main__":
    split = CAL.searchsorted(pd.Timestamp("2024-10-01"))
    TR, VA, ALL = (0, split - 1), (split, N - 1), (0, N - 1)
    grid = list(itertools.product(SETS, (0.02, 0.03, 0.04, 0.05), (21,), (None, "spy200", "spy200_banda", "spy_cruce", "iwm200"), (None, -0.15, -0.25),
                                  ("cash", "bil", "spy", "spy_regime")))
    rows = []
    for st, w, h, reg, stop, idle in grid:
        r = {"strat": st, "w": w, "hold": h, "regime": reg, "stop": stop, "idle": idle}
        for name, (a, b) in (("tr", TR), ("va", VA), ("all", ALL)):
            c, ex, n = run(st, w, h, reg, stop, idle, a, b)
            s = stats(c)
            r.update({f"{name}_{k}": v for k, v in s.items()})
            r[f"{name}_expo"] = ex
            r[f"{name}_n"] = n
        rows.append(r)
        print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()
                          if not k.startswith(("tr_n", "va_n"))}), flush=True)
    ref = {name: {"spy": spy_stats(*ab), **{f"spy_{k}": spy_stats(*ab, regime=k) for k in REG}}
           for name, ab in (("tr", TR), ("va", VA), ("all", ALL))}
    (OUT / "afinado.json").write_text(json.dumps({"grid": rows, "ref": ref}, indent=0, default=str))
    print(json.dumps(ref))
