"""Precios (Yahoo Finance) y acciones en circulación/float de las candidatas. Caché en /home/user/bt/out."""
import json
import pickle
import sys
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

OUT = Path(__file__).resolve().parent / "out"


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def main():
    cands = json.loads((OUT / "candidatas.json").read_text())
    syms = sorted({ysym(g["ticker"]) for g in cands} | {"SPY"})
    faltan = OUT / "faltan.txt"
    if faltan.exists():  # segunda pasada: solo los valores líquidos que se quedaron sin float/objetivos
        return meta_for(sorted(set(faltan.read_text().split())), force=True)
    pp = OUT / "prices.pkl"
    prices = pickle.loads(pp.read_bytes()) if pp.exists() else {}
    todo = [s for s in syms if s not in prices]
    for i in range(0, len(todo), 60):
        chunk = todo[i:i + 60]
        df = yf.download(chunk, start="2020-09-01", end="2026-12-12", group_by="ticker", auto_adjust=False, actions=True,
                         threads=True, progress=False)
        for s in chunk:
            try:
                sub = df[s].dropna(subset=["Close"])
            except KeyError:
                sub = pd.DataFrame()
            prices[s] = sub
        pp.write_bytes(pickle.dumps(prices))
        print("precios", i + len(chunk), "/", len(todo), flush=True)
        time.sleep(2)
    keep = set()
    for g in cands:
        px = prices.get(ysym(g["ticker"]))
        if px is None or px.empty:
            continue
        h = px[px.index < pd.Timestamp(g["mail_date"])]
        if len(h) < 22:
            continue
        price = float(h["Close"].iloc[-1])
        bp = sum(i["price"] * i["value"] for i in g["insiders"]) / max(g["total_value"], 1)
        if float(h["Volume"].iloc[-63:].mean()) * price >= 500_000 and not (bp and 0.2 < bp / price < 5 and price / bp > 1.3):
            keep.add(ysym(g["ticker"]))
    print("meta para", len(keep), "de", len(syms), flush=True)
    meta_for(sorted(keep))


def meta_for(keep, force=False):
    mp = OUT / "meta.json"
    meta = json.loads(mp.read_text()) if mp.exists() else {}
    for n, s in enumerate(sorted(keep)):
        if s == "SPY" or (s in meta and not (force and not meta[s].get("floatShares"))):
            continue
        m = {}
        for attempt in range(3):
            try:
                tk = yf.Ticker(s)
                info = tk.info or {}
                for k in ("sharesOutstanding", "floatShares", "impliedSharesOutstanding", "shortPercentOfFloat", "quoteType"):
                    m[k] = info.get(k)
                try:
                    sh = tk.get_shares_full(start="2020-06-01", end="2026-12-12")
                    if sh is not None and len(sh):
                        m["shares_hist"] = {f"{k:%Y-%m-%d}": float(v) for k, v in sh.items()}
                except Exception:  # noqa: BLE001
                    pass
                try:  # historial de objetivos de precio por casa de análisis (para la "zona de rebote")
                    ud = tk.upgrades_downgrades
                    if ud is not None and len(ud) and "currentPriceTarget" in ud.columns:
                        m["targets"] = [[f"{k:%Y-%m-%d}", str(r.get("Firm", "")), float(r["currentPriceTarget"])]
                                        for k, r in ud.iterrows() if r.get("currentPriceTarget") and r["currentPriceTarget"] > 0]
                except Exception:  # noqa: BLE001
                    pass
                m["targetMeanPrice_hoy"] = info.get("targetMeanPrice")
                if not info.get("sharesOutstanding") and not info.get("quoteType") and attempt < 2:
                    time.sleep(45)  # Yahoo corta el "crumb" tras muchas consultas: esperar y reintentar
                    continue
                break
            except Exception as e:  # noqa: BLE001
                m = {"error": str(e)[:150]}
                time.sleep(5 * (attempt + 1))
        meta[s] = m
        if n % 25 == 0:
            mp.write_text(json.dumps(meta))
            print("meta", n, "/", len(keep), flush=True)
        time.sleep(0.3)
    mp.write_text(json.dumps(meta))


if __name__ == "__main__":
    sys.exit(main())
