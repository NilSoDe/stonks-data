"""Retención de datos: solo se guardan los informes de los últimos 3 días (hoy incluido).

Si hoy es 10/12, se quedan los del 10, 9 y 8 y se borra todo lo anterior. Lo usan:
  - los dos workflows, al empezar: borra de data/historico/ y data/eu/historico/ los archivos con fecha
    (signals-, mail-, infografia-AAAA-MM-DD...) anteriores a esa ventana;
  - publish_site.py: borra de la rama gh-pages las carpetas us/<fecha>/ y eu/<fecha>/ anteriores.
La fecha de hoy es la de Madrid, la misma que usan los scripts de señales.

Uso:  python scripts/retencion.py   (imprime lo que borra)
"""
from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DIAS = 3  # hoy + los 2 anteriores
ROOT = Path(__file__).resolve().parent.parent
CARPETAS = (ROOT / "data" / "historico", ROOT / "data" / "eu" / "historico")
FECHA = re.compile(r"(\d{4}-\d{2}-\d{2})")


def hoy() -> date:
    return datetime.now(ZoneInfo("Europe/Madrid")).date()


def caducada(d: date, today: date) -> bool:
    """True si la fecha queda fuera de los últimos DIAS días (hoy incluido)."""
    return d < today - timedelta(days=DIAS - 1)


def limpiar(carpetas=CARPETAS, today: date | None = None) -> list[Path]:
    today = today or hoy()
    borrados = []
    for carpeta in carpetas:
        for f in sorted(carpeta.iterdir()) if carpeta.is_dir() else ():
            m = FECHA.search(f.name)
            if not (f.is_file() and m):
                continue
            try:
                d = date.fromisoformat(m.group(1))
            except ValueError:
                continue
            if caducada(d, today):
                f.unlink()
                borrados.append(f)
    return borrados


def main() -> int:
    borrados = limpiar()
    for f in borrados:
        print(f"Borrado {f.relative_to(ROOT)}")
    print(f"Retención: {len(borrados)} archivos de más de {DIAS} días borrados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
