"""Descarga nueva de precios de Yahoo Finance para la reproducción E0002 (Fase 0).

Reproduce el universo y los rangos de la caché original (backtest/out/prices.pkl):
- Tickers de candidatas.json + SPY: 2020-09-01 a 2026-12-12 (fin exclusivo), auto_adjust=False, actions=True,
  como el script auxiliar original (congelado como auxiliares/prices.py).
- BIL y SHY: 2020-09-01 a 2026-12-12, sin acciones corporativas.
- IWM y SPY_LARGO (= SPY): 2020-01-01 a 2026-12-12, sin acciones corporativas.
  Los rangos y columnas de estos cuatro se infieren de la forma de la caché original: se añadieron con comandos
  sueltos que no se guardaron (hallazgo F0-03).

Uso: python -I descargar_precios.py <candidatas.json> <directorio_salida_nuevo>
El directorio de salida no puede existir: el script nunca sobrescribe datos.
"""
import json
import pickle
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

CHUNK, PAUSE, RETRIES = 10, 4, 3


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def fetch(chunk, **kw):
    df = yf.download(chunk, group_by="ticker", auto_adjust=False, threads=True, progress=False, **kw)
    out = {}
    for s in chunk:
        try:
            sub = df[s].dropna(subset=["Close"])
        except (KeyError, TypeError):
            sub = pd.DataFrame()
        out[s] = sub
    return out


def main(cands_path, out_dir):
    out_dir = Path(out_dir)
    if out_dir.exists():
        sys.exit(f"{out_dir} ya existe: no sobrescribo")
    out_dir.mkdir(parents=True)
    log = (out_dir / "descarga.log").open("w")
    cands = json.loads(Path(cands_path).read_text())
    syms = sorted({ysym(g["ticker"]) for g in cands} | {"SPY"})
    prices, status = {}, {}
    t0 = datetime.now(timezone.utc)
    print(json.dumps({"inicio_utc": t0.isoformat(), "tickers": len(syms), "yfinance": yf.__version__}), file=log, flush=True)
    for i in range(0, len(syms), CHUNK):
        chunk = syms[i:i + CHUNK]
        for intento in range(RETRIES + 1):
            got = fetch(chunk, start="2020-09-01", end="2026-12-12", actions=True)
            if any(not v.empty for v in got.values()) or intento == RETRIES:
                break
            print(f"tanda {i} vacía entera, reintento {intento + 1} tras 60 s", file=log, flush=True)
            time.sleep(60)
        for s, v in got.items():
            prices[s] = v
            status[s] = {"filas": len(v), "intentos": intento + 1}
        print(f"precios {i + len(chunk)}/{len(syms)} vacíos_tanda={sum(v.empty for v in got.values())}", file=log, flush=True)
        time.sleep(PAUSE)
    extra = {"BIL": ("BIL", "2020-09-01"), "SHY": ("SHY", "2020-09-01"),
             "IWM": ("IWM", "2020-01-01"), "SPY_LARGO": ("SPY", "2020-01-01")}
    for key, (sym, start) in extra.items():
        for intento in range(RETRIES + 1):
            v = fetch([sym], start=start, end="2026-12-12", actions=False)[sym]
            if not v.empty or intento == RETRIES:
                break
            time.sleep(60)
        prices[key] = v
        status[key] = {"filas": len(v), "intentos": intento + 1, "simbolo": sym, "inicio": start}
        time.sleep(PAUSE)
    (out_dir / "prices.pkl").write_bytes(pickle.dumps(prices))
    t1 = datetime.now(timezone.utc)
    (out_dir / "descarga.json").write_text(json.dumps({
        "inicio_utc": t0.isoformat(), "fin_utc": t1.isoformat(), "yfinance": yf.__version__, "pandas": pd.__version__,
        "tickers": len(prices), "vacios": sorted(k for k, v in prices.items() if v.empty), "estado": status}, indent=1))
    print(json.dumps({"fin_utc": t1.isoformat(), "vacios": sum(v.empty for v in prices.values())}), file=log, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
