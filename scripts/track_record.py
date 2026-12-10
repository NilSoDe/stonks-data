"""Registro de resultados de las señales (track record): ¿suben las acciones que salen en el mail?

Uso (en los workflows, tras generar las señales):  python scripts/track_record.py us|eu

Guarda en data/track_record.csv (data/eu/ en Europa) una fila por oportunidad del mail: fecha, ticker, símbolo de
TradingView, estrellas y cierre del día del mail. Cada día rellena la rentabilidad a 1, 4 y 12 semanas de las
filas que ya han llegado a ese plazo. Con 5 o más resultados a 4 semanas de los últimos 4 meses, añade una nota al
mail con la media por estrellas. Es un dato agregado de ~1 KB al día: no entra en la retención de 3 días.
Los precios salen de TradingView en su propia unidad (Londres en peniques): solo se comparan entre sí.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import net  # noqa: E402
from enrich import HEADERS, URL  # noqa: E402
from render_mail import level, score_eu, score_us  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CAMPOS = ["fecha", "ticker", "simbolo_tv", "estrellas", "cierre", "r_1s", "r_4s", "r_12s"]
PLAZOS = {"r_1s": 7, "r_4s": 28, "r_12s": 84}
VENTANA_NOTA = 120
MIN_NOTA = 5


def cierres(simbolos: list[str]) -> dict[str, float]:
    if not simbolos:
        return {}
    r = net.request("POST", URL.format(market="global"), headers=HEADERS, timeout=40,
                    json={"symbols": {"tickers": sorted(set(simbolos))}, "columns": ["close"], "range": [0, 500]})
    out = {}
    for it in r.json().get("data", []):
        v = it["d"][0]
        if isinstance(v, (int, float)) and v > 0:
            out[it["s"]] = float(v)
    return out


def leer(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def actualizar(kind: str, signals: Path, path: Path, hoy: date, precios=cierres) -> str | None:
    d = json.loads(signals.read_text(encoding="utf-8"))
    filas = leer(path)
    vistas = {(f["fecha"], f["ticker"]) for f in filas}
    nuevas = []
    if not d.get("holiday"):
        for o in d.get("opportunities") or []:
            sym = (o.get("extra") or {}).get("tv_symbol")
            if sym and (d["mail_date"], o["ticker"]) not in vistas:
                sc = score_eu(o) if kind == "eu" else score_us(o)
                nuevas.append({"fecha": d["mail_date"], "ticker": o["ticker"], "simbolo_tv": sym,
                               "estrellas": level(sc, o["tipo"] != "Persona"), "cierre": ""})
    pendientes = [f for f in filas if f["cierre"] and any(
        not f[k] and hoy >= date.fromisoformat(f["fecha"]) + timedelta(days=n) for k, n in PLAZOS.items())]
    px = precios([f["simbolo_tv"] for f in nuevas + pendientes])
    for f in nuevas:
        if f["simbolo_tv"] in px:
            f["cierre"] = px[f["simbolo_tv"]]
            filas.append({**{c: "" for c in CAMPOS}, **f})
    for f in pendientes:
        p = px.get(f["simbolo_tv"])
        for k, n in PLAZOS.items():
            if p and not f[k] and hoy >= date.fromisoformat(f["fecha"]) + timedelta(days=n):
                f[k] = round(100 * (p / float(f["cierre"]) - 1), 1)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(filas)

    desde = (hoy - timedelta(days=VENTANA_NOTA)).isoformat()
    hechas = [f for f in filas if f["r_4s"] != "" and f["fecha"] >= desde]
    if len(hechas) < MIN_NOTA:
        return None
    partes = []
    for n in (3, 2, 1):
        rs = [float(f["r_4s"]) for f in hechas if int(f["estrellas"]) == n]
        if rs:
            media = sum(rs) / len(rs)
            partes.append(f"{'★' * n} {'+' if media >= 0 else '−'}{abs(media):.1f} % ({len(rs)})".replace(".", ","))
    nota = "Historial de señales, rentabilidad media a 4 semanas (últimos 4 meses): " + " · ".join(partes) + "."
    notas = d.setdefault("notes", [])
    notas[:] = [x for x in notas if not x.startswith("Historial de señales")] + [nota]
    signals.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return nota


def main() -> int:
    kind = sys.argv[1]
    carpeta = DATA / ("eu" if kind == "eu" else "")
    from retencion import hoy
    nota = actualizar(kind, carpeta / "signals.json", carpeta / "track_record.csv", hoy())
    print(nota or "Track record actualizado (aún sin resultados suficientes para la nota).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
