"""Puntúa las candidatas con datos del día del mail y simula la cuenta de 10.000 $."""
import json
import os
import pickle
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import signals as S  # noqa: E402
from render_mail import level, score_us  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
FIRST = date.fromisoformat(os.environ.get("BT_FIRST", "2021-10-01"))
LAST = date.fromisoformat(os.environ.get("BT_LAST", "2026-09-30"))
# Zona de rebote del mapa de burbujas (templates/stonks_infografia.html): x = distancia al máximo de 52 semanas
# <= -40 %, y = potencial según el objetivo medio de los analistas >= +60 %.
ZONE_FROM_HIGH, ZONE_UPSIDE = -40.0, 60.0
CAPITAL = 10_000.0
FEE = 0.001
CASH = {}  # 0,10 % por operación (compra y venta)


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def load():
    cands = json.loads((OUT / "candidatas.json").read_text())
    prices = pickle.loads((OUT / "prices.pkl").read_bytes())
    meta = json.loads((OUT / "meta.json").read_text())
    return cands, prices, meta


def shares_at(m, d):
    h = m.get("shares_hist") or {}
    ks = sorted(k for k in h if k <= d.isoformat())
    if ks:
        return h[ks[-1]]
    return m.get("sharesOutstanding") or m.get("impliedSharesOutstanding")


def upside_at(m, px, d, price):
    """Potencial del objetivo medio de analistas el día d: último objetivo de cada casa en los 365 días previos.
    Los objetivos están en precio nominal de su fecha; se pasan a la base actual de Yahoo (ajustada por splits)."""
    tg = m.get("targets") or []
    lo = (d - timedelta(days=365)).isoformat()
    last = {}
    for day, firm, val in sorted(tg):
        if lo <= day < d.isoformat():
            last[firm] = (day, val)
    if not last or not price:
        return None
    sp = px["Stock Splits"] if "Stock Splits" in px.columns else None
    vals = []
    for day, val in last.values():
        f = 1.0
        if sp is not None:
            for k, r in sp[(sp.index > pd.Timestamp(day)) & (sp > 0)].items():
                f *= float(r)
        vals.append(val / f)
    up = 100 * (sum(vals) / len(vals) / price - 1)
    return up if -80 < up < 400 else None


def score_all(cands, prices, meta):
    log = {}
    out = []
    for g in sorted(cands, key=lambda g: g["mail_date"]):
        d = date.fromisoformat(g["mail_date"])
        t = g["ticker"]
        px = prices.get(ysym(t))
        m = meta.get(ysym(t), {})
        o = dict(g)
        o["status"] = "ok"
        if px is None or px.empty or px.index[px.index < pd.Timestamp(d)].empty:
            o["status"] = "sin precios"
            out.append(o)
            continue
        hist = px[px.index < pd.Timestamp(d)]
        if len(hist) < 22:
            o["status"] = "sin precios"
            out.append(o)
            continue
        price = float(hist["Close"].iloc[-1])
        avg_vol = float(hist["Volume"].iloc[-63:].mean())
        dollar_vol = avg_vol * price
        perf_month = 100 * (price / float(hist["Close"].iloc[-22]) - 1)
        shs = shares_at(m, d)
        cap = shs * price if shs else None
        so, fl = m.get("sharesOutstanding") or m.get("impliedSharesOutstanding"), m.get("floatShares")
        fv = 100 * fl / so if so and fl else None
        if fv is not None:
            fv = min(fv, 100.0)
        buy_price = sum(i["price"] * i["value"] for i in g["insiders"]) / max(g["total_value"], 1)
        local_ccy = bool(price and buy_price) and not (1 / S.LOCAL_CCY_RATIO <= buy_price / price <= S.LOCAL_CCY_RATIO)
        chase = 100 * (price / buy_price - 1) if buy_price and not local_ccy else None
        reason = None
        if fv is None:
            reason = "Float sin dato"
        elif fv < S.MIN_FLOAT_PCT:
            reason = "Float bajo el 50%"
        elif cap is not None and cap < S.MIN_MARKET_CAP:
            reason = "Capitalización < 50 M$"
        if not reason and dollar_vol < S.LOW_DOLLAR_VOLUME:
            reason = "Liquidez baja"
        if not reason and chase is not None and chase > S.MAX_CHASE_PCT:
            reason = "Cotiza >30 % sobre el insider"
        o.update(price=price, perf_month=f"{perf_month:.2f}%", market_cap=f"{cap / 1e6:.3f}M" if cap else "",
                 market_cap_num=cap, float_pct=fv, dollar_volume=dollar_vol, chase_pct=chase, importe_nd=local_ccy)
        if reason:
            o["status"] = "descartada: " + reason
            out.append(o)
            continue
        hi = float(hist["High"].iloc[-252:].max())
        o["from_high"] = 100 * (price / hi - 1) if hi else None
        o["upside"] = upside_at(m, px, d, price)
        o["zona_rebote"] = (o["from_high"] is not None and o["upside"] is not None
                            and o["from_high"] <= ZONE_FROM_HIGH and o["upside"] >= ZONE_UPSIDE)
        flags, positives = [], []
        if perf_month > 20:
            flags.append(f"Ya sube un {perf_month:.0f}% en un mes")
        if chase is not None and chase > S.CHASE_FLAG_PCT:
            flags.append(f"Cotiza un {chase:.0f}% por encima del precio del insider")
        deltas = [x for x in (S.delta_own(i["delta_own"]) for i in g["insiders"]) if x is not None]
        md = max(deltas) if deltas else None
        if md is not None and md < S.BIG_DELTA and md < S.SMALL_DELTA and g["total_value"] < 1_000_000:
            flags.append("Aumento de posición simbólico")
        if g.get("pattern") == "Rutinario":
            flags.append("Insider rutinario")
        prev = [x for x in log.get(t, []) if x < d.isoformat() and (d - date.fromisoformat(x)).days <= S.REPEAT_DAYS]
        o.update(flags=flags, positives=positives, max_delta_own="New" if md == float("inf") else md,
                 has_ceo_cfo=any(i["ceo_cfo"] for i in g["insiders"]), short_float_pct=None,
                 ya_salio=prev[-1] if prev else "",
                 tipo="Persona" if any(i["tipo"] == "Persona" for i in g["insiders"]) else "Fondo (consejo)")
        o["score"] = score_us(o)
        o["stars"] = level(o["score"], o["tipo"] == "Fondo (consejo)")
        log.setdefault(t, []).append(d.isoformat())
        out.append(o)
    return out


def adj_open(px, day):
    r = px.loc[day]
    return float(r["Open"]) * float(r["Adj Close"]) / float(r["Close"])


def simulate(sigs, prices, hold_days=63, weight=0.10, end=LAST, label="", cash_spy=False):
    """Compra en la apertura del día del mail (sale antes de la apertura de Nueva York); vende al cierre
    tras hold_days sesiones; las abiertas a 'end' se valoran a su cierre. weight = fracción del valor de la cuenta."""
    spy = prices["SPY"]
    cal = spy.index[(spy.index >= pd.Timestamp(FIRST)) & (spy.index <= pd.Timestamp(end))]
    by_day = {}
    for o in sigs:
        d = pd.Timestamp(o["mail_date"])
        nxt = cal[cal >= d]
        if len(nxt):
            by_day.setdefault(nxt[0], []).append(o)
    cash, pos, trades, curve, skipped = CAPITAL, [], [], [], []
    for i, day in enumerate(cal):
        if cash_spy and i:  # variante: el dinero sin invertir está en SPY (sin comisiones)
            cash *= float(spy.loc[day, "Adj Close"]) / float(spy.loc[cal[i - 1], "Adj Close"])
        # ventas de las posiciones que cumplen el plazo (al cierre)
        keep = []
        for p in pos:
            px = prices[p["sym"]]
            if day in px.index and i - p["i0"] >= hold_days:
                exit_px = float(px.loc[day, "Adj Close"])
                cash += p["sh"] * exit_px * (1 - FEE)
                trades.append(p | {"exit_day": day, "exit_px": exit_px, "ret": exit_px / p["entry_px"] * (1 - FEE) ** 2 - 1,
                                   "open": False})
            else:
                keep.append(p)
        pos = keep
        # compras (en la apertura)
        def value(at_close=False):
            v = cash
            for p in pos:
                px = prices[p["sym"]]
                upto = px[px.index <= day]
                v += p["sh"] * (float(upto["Adj Close"].iloc[-1]) if len(upto) else p["entry_px"])
            return v
        for o in by_day.get(day, []):
            sym = ysym(o["ticker"])
            px = prices[sym]
            if day not in px.index or any(p["sym"] == sym for p in pos):
                skipped.append((o["mail_date"], o["ticker"], "ya en cartera" if day in px.index else "sin precio"))
                continue
            target = value() * weight
            amt = min(target, cash)
            if amt < target * 0.5:
                skipped.append((o["mail_date"], o["ticker"], "sin liquidez"))
                continue
            entry = adj_open(px, day)
            sh = amt * (1 - FEE) / entry
            cash -= amt
            pos.append({"sym": sym, "ticker": o["ticker"], "company": o["company"], "mail_date": o["mail_date"],
                        "entry_day": day, "entry_px": entry, "sh": sh, "i0": i, "cost": amt})
        curve.append((day, value()))
        CASH[day] = cash
    for p in pos:  # abiertas a fin de periodo
        px = prices[p["sym"]]
        upto = px[px.index <= cal[-1]]
        last = float(upto["Adj Close"].iloc[-1])
        trades.append(p | {"exit_day": cal[-1], "exit_px": last, "ret": last / p["entry_px"] * (1 - FEE) - 1, "open": True})
    curve = pd.Series({d: v for d, v in curve})
    return curve, trades, skipped


def main():
    cands, prices, meta = load()
    sc = score_all(cands, prices, meta)
    (OUT / "puntuadas.json").write_text(json.dumps(sc, ensure_ascii=False, default=str, indent=0))
    three = [o for o in sc if o.get("stars") == 3]
    print("candidatas", len(sc), "ok", sum(1 for o in sc if o["status"] == "ok"), "tres estrellas", len(three))
    from collections import Counter
    print(Counter(o["status"].split(":")[0] for o in sc))
    print(Counter(o.get("stars") for o in sc if o["status"] == "ok"))


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def max_dd(curve):
    peak = curve.cummax()
    dd = curve / peak - 1
    trough = dd.idxmin()
    return float(dd.min()), curve[:trough].idxmax(), trough


def spy_curve(prices, end=LAST):
    spy = prices["SPY"]
    cal = spy.index[(spy.index >= pd.Timestamp(FIRST)) & (spy.index <= pd.Timestamp(end))]
    entry = adj_open(spy, cal[0])
    return pd.Series({d: CAPITAL * (1 - FEE) * float(spy.loc[d, "Adj Close"]) / entry for d in cal})


def spy_ret(prices, a, b):
    spy = prices["SPY"]
    return float(spy.loc[b, "Adj Close"]) / adj_open(spy, a) - 1


def periods():
    """Tramos de 12 meses desde FIRST (oct-sep)."""
    out, a = [], FIRST
    while a <= LAST:
        b = min(date(a.year + 1, a.month, a.day) - timedelta(days=1), LAST)
        out.append((f"{a:%b %Y} - {b:%b %Y}", a.isoformat(), b.isoformat()))
        a = b + timedelta(days=1)
    return out


STRATS = {
    "tres_estrellas": lambda o: o.get("stars") == 3,
    "zona_rebote": lambda o: o.get("status") == "ok" and o.get("zona_rebote"),
    "union": lambda o: o.get("stars") == 3 or (o.get("status") == "ok" and o.get("zona_rebote")),
    "ambas": lambda o: o.get("stars") == 3 and o.get("zona_rebote"),
}


def report(hold=21, weight=0.02, strat="tres_estrellas", data=None, cash_spy=False):
    cands, prices, meta = (data or load())[:3]
    sc = data[3] if data and len(data) > 3 else score_all(cands, prices, meta)
    three = [o for o in sc if STRATS[strat](o)]
    CASH.clear()
    curve, trades, skipped = simulate(three, prices, hold, weight, cash_spy=cash_spy)
    spy = spy_curve(prices)
    years = (curve.index[-1] - curve.index[0]).days / 365.25
    res = {"strat": strat, "hold": hold, "weight": weight, "n_senales": len(three), "n_trades": len(trades),
           "skipped": skipped, "final": float(curve.iloc[-1]), "ret": float(curve.iloc[-1] / CAPITAL - 1),
           "cagr": float((curve.iloc[-1] / CAPITAL) ** (1 / years) - 1),
           "spy_final": float(spy.iloc[-1]), "spy_ret": float(spy.iloc[-1] / CAPITAL - 1),
           "spy_cagr": float((spy.iloc[-1] / CAPITAL) ** (1 / years) - 1)}
    dd, a, b = max_dd(curve)
    sdd, sa, sb = max_dd(spy)
    res.update(dd=dd, dd_from=str(a.date()), dd_to=str(b.date()), spy_dd=sdd, spy_dd_from=str(sa.date()), spy_dd_to=str(sb.date()))
    q = []
    prev, prev_s = CAPITAL, CAPITAL
    for name, a, b in periods():
        c = curve[(curve.index >= a) & (curve.index <= b)]
        s = spy[(spy.index >= a) & (spy.index <= b)]
        if c.empty:
            continue
        n_sig = sum(1 for o in three if a <= o["mail_date"] <= b)
        n_buy = sum(1 for t in trades if a <= str(t["entry_day"].date()) <= b)
        q.append({"q": name, "senales": n_sig, "compras": n_buy, "valor_fin": float(c.iloc[-1]),
                  "ret": float(c.iloc[-1] / prev - 1), "spy_ret": float(s.iloc[-1] / prev_s - 1),
                  "dd": max_dd(c)[0]})
        prev, prev_s = float(c.iloc[-1]), float(s.iloc[-1])
    res["periodos"] = q
    tl = []
    for t in trades:
        pnl = t["sh"] * t["exit_px"] * (1 - (0 if t["open"] else FEE)) - t["cost"]
        tl.append({"ticker": t["ticker"], "company": t["company"], "mail": t["mail_date"], "entrada": str(t["entry_day"].date()),
                   "salida": str(t["exit_day"].date()), "abierta": t["open"], "ret": t["ret"], "pnl": pnl, "coste": t["cost"],
                   "spy": spy_ret(prices, t["entry_day"], t["exit_day"])})
    res["trades"] = sorted(tl, key=lambda x: x["entrada"])
    rets = [t["ret"] for t in tl]
    if rets:
        res["hit"] = sum(r > 0 for r in rets) / len(rets)
        res["avg_ret"] = sum(rets) / len(rets)
        res["avg_spy"] = sum(t["spy"] for t in tl) / len(tl)
        res["median_ret"] = sorted(rets)[len(rets) // 2]
        res["beat_spy"] = sum(t["ret"] > t["spy"] for t in tl) / len(tl)
        ex = [t["ret"] - t["spy"] for t in tl]
        mu = sum(ex) / len(ex)
        sd = (sum((x - mu) ** 2 for x in ex) / (len(ex) - 1)) ** 0.5 if len(ex) > 1 else 0
        res["exceso_medio"] = mu
        res["t_exceso"] = mu / (sd / len(ex) ** 0.5) if sd else None
    cs = pd.Series(CASH).reindex(curve.index)
    res["exposicion_media"] = float((1 - cs / curve).mean())
    res["curve"] = {str(d.date()): round(v, 2) for d, v in curve.items()}
    res["spy_curve"] = {str(d.date()): round(v, 2) for d, v in spy.items()}
    return res, sc


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "report":
    cands, prices, meta = load()
    sc = score_all(cands, prices, meta)
    data = (cands, prices, meta, sc)
    out = {"principal": {}, "sensibilidad": []}
    for st in STRATS:
        r, _ = report(21, 0.02, st, data)
        out["principal"][st] = r
        rc, _ = report(21, 0.02, st, data, cash_spy=True)
        out.setdefault("liquidez_en_spy", {})[st] = {k: rc[k] for k in ("final", "ret", "cagr", "dd", "periodos")}
        print(st, json.dumps({k: v for k, v in r.items() if k not in ("trades", "curve", "spy_curve", "skipped", "periodos")}, default=str))
        for h, w in ((21, 0.03), (42, 0.015), (63, 0.015), (126, 0.006)):
            r2, _ = report(h, w, st, data)
            out["sensibilidad"].append({"strat": st, "hold": h, "weight": w, "final": r2["final"], "ret": r2["ret"],
                                        "cagr": r2["cagr"], "dd": r2["dd"], "n_trades": r2["n_trades"],
                                        "hit": r2.get("hit"), "avg_ret": r2.get("avg_ret"), "avg_spy": r2.get("avg_spy"),
                                        "expo": r2["exposicion_media"], "exceso_medio": r2.get("exceso_medio"),
                                        "t_exceso": r2.get("t_exceso"), "hit": r2.get("hit"), "median_ret": r2.get("median_ret")})
    (OUT / "resultado.json").write_text(json.dumps(out, ensure_ascii=False, default=str, indent=1))
    (OUT / "puntuadas.json").write_text(json.dumps(sc, ensure_ascii=False, default=str))
