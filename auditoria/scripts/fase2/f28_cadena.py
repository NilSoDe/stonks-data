"""F2.8: ejecuta la cadena completa F2.1 -> F2.3 -> prueba de F2.8 para un periodo, en el orden fijado en el preregistro.

  AUDITORIA_PERIODO=<ensayo|sellado> python3 -I f28_cadena.py <carpetas Yahoo separadas por comas> <carpeta privada nueva>

Pasos (cada uno con el mismo entorno; se detiene en el primer error y no repite ninguno):
  1 f21_dedup           compras económicas y fichas por versión
  2 f22_identidad       identidad CIK-ticker con fecha
  3 f22_precios         series de Yahoo congeladas (privado/f22)
  4 f22_v3_clases       clases cotizadas de v3
  5 f22_supervivencia   supervivencia de las fichas
  6 f23_fichas          fichas de entrada al motor
  7 f23_senales         señales de Stonks Reconstruido (privado/f23)
  8 f23_eventos         revisión de saltos y eventos en la tenencia
  9 f23_supervivencia   fichas ausentes y escenarios
 10 f28_prueba          C1, C2, veredicto y contrastes secundarios (privado/f28)

En el periodo sellado, periodo.py comprueba antes de cada paso que el código es el del preregistro. El registro de la
ejecución (hora, paso, código de salida, duración) va a <carpeta privada>/cadena.log y a la salida estándar.
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[2]


def main(yahoo, priv):
    periodo = os.environ.get("AUDITORIA_PERIODO", "")
    if periodo not in ("ensayo", "sellado"):
        sys.exit("AUDITORIA_PERIODO debe ser ensayo o sellado (desarrollo ya está publicado)")
    priv = Path(priv)
    if priv.exists() and any(priv.iterdir()):
        sys.exit(f"{priv} ya tiene contenido: usa una carpeta nueva")
    priv.mkdir(parents=True, exist_ok=True)
    p22, p23, p28 = priv / "f22", priv / "f23", priv / "f28"
    pasos = [
        ("f21_dedup", []),
        ("f22_identidad", []),
        ("f22_precios", [yahoo, str(p22)]),
        ("f22_v3_clases", []),
        ("f22_supervivencia", []),
        ("f23_fichas", []),
        ("f23_senales", [str(p22), str(p23)]),
        ("f23_eventos", [str(p22), str(p23)]),
        ("f23_supervivencia", []),
        ("f28_prueba", [str(p22), str(p28)]),
    ]
    log = open(priv / "cadena.log", "a", encoding="utf-8")

    def anotar(msg):
        linea = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
        print(linea, flush=True)
        log.write(linea + "\n")
        log.flush()

    anotar(f"periodo {periodo}; repositorio en {subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}")
    for n, (nombre, args) in enumerate(pasos, 1):
        t = time.time()
        anotar(f"paso {n} {nombre}: inicio")
        with open(priv / f"{n:02d}_{nombre}.out", "w") as fo, open(priv / f"{n:02d}_{nombre}.err", "w") as fe:
            rc = subprocess.run([sys.executable, "-I", str(AQUI / f"{nombre}.py"), *args], cwd=REPO, stdout=fo, stderr=fe).returncode
        anotar(f"paso {n} {nombre}: código {rc}, {time.time() - t:.0f} s")
        if rc != 0:
            anotar("cadena detenida: el error se documenta (PREREGISTRO_F28.md §9) antes de cualquier corrección técnica")
            sys.exit(rc)
    anotar("cadena completa")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
