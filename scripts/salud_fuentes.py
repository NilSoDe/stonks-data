"""Salud de las fuentes: detecta las que fallan o devuelven 0 registros varios días seguidos.

Uso (en los workflows, tras generar las señales):  python scripts/salud_fuentes.py us|eu

Lee el "status" del signals.json del día y guarda en data/salud_fuentes.json (data/eu/ en Europa), por fuente, si cada día fue bien
(últimos 14 días). Si una fuente lleva DIAS_AVISO días seguidos mal, añade una nota al signals.json, que sale en
el mail. Las fuentes sin contrato (CNMV, Investegate, TradingView...) pueden cambiar de formato sin aviso: así se
ve pronto, en lugar de días después.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DIAS_AVISO = 3
GUARDAR_DIAS = 14
NOMBRE = {"openinsider": "OpenInsider", "sec_form4": "SEC (Form 4)", "finviz_tradingview": "Finviz/TradingView",
          "ficha_tradingview": "Ficha de TradingView", "DE": "BaFin (Alemania)", "CH": "SIX (Suiza)",
          "FR": "AMF (Francia)", "ES": "CNMV (España)", "IT": "eMarket Storage (Italia)",
          "GB": "Investegate (Reino Unido)", "tradingview": "TradingView", "fx": "Tipos de cambio (BCE)"}
# Campo con el número de registros leídos: 0 es anómalo en estas fuentes (en Italia, 0 avisos es normal).
CUENTA = {"openinsider": "rows", "DE": "persons", "CH": "notifications", "FR": "documents", "GB": "announcements"}


def bien(clave: str, st) -> bool | None:
    if not isinstance(st, dict) or "ok" not in st:
        return None  # no es una fuente (p. ej. "duplicadas" o "http")
    if not st["ok"]:
        return False
    campo = CUENTA.get(clave)
    return not (campo and st.get(campo) == 0)


def actualizar(kind: str, signals: Path, salud_path: Path) -> list[str]:
    d = json.loads(signals.read_text(encoding="utf-8"))
    if d.get("holiday"):
        return []
    hoy = d["mail_date"]
    try:
        salud = json.loads(salud_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        salud = {}
    fuentes = salud.setdefault(kind, {})
    for clave, st in (d.get("status") or {}).items():
        ok = bien(clave, st)
        if ok is not None:
            fuentes.setdefault(clave, {})[hoy] = ok
    limite = (date.fromisoformat(hoy) - timedelta(days=GUARDAR_DIAS)).isoformat()
    avisos = []
    for clave, dias in fuentes.items():
        for k in [k for k in dias if k < limite]:
            del dias[k]
        seguidos = 0
        for k in sorted(dias, reverse=True):
            if dias[k]:
                break
            seguidos += 1
        if seguidos >= DIAS_AVISO:
            avisos.append(f"{NOMBRE.get(clave, clave)} lleva {seguidos} días seguidos fallando o sin datos: "
                          "puede haber cambiado de formato.")
    salud_path.write_text(json.dumps(salud, indent=1, sort_keys=True), encoding="utf-8")
    if avisos:
        notas = d.setdefault("notes", [])
        nuevas = [a for a in avisos if a not in notas]
        if nuevas:
            notas.extend(nuevas)
            signals.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return avisos


def main() -> int:
    kind = sys.argv[1]
    carpeta = DATA / ("eu" if kind == "eu" else "")  # un archivo por workflow: sin conflictos al hacer push
    for a in actualizar(kind, carpeta / "signals.json", carpeta / "salud_fuentes.json"):
        print("AVISO:", a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
