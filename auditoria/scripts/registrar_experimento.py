"""Registro central de experimentos (auditoria/EXPERIMENT_LOG.csv). Solo añade filas.

Reglas:
- Cada ejecución tiene un ID único con formato E0001, E0002...; un ID repetido se rechaza.
- La carpeta de resultados de una ejecución no puede ser la de otra ejecución ya registrada.
- Nunca se reescribe ni se borra una fila: las correcciones se registran como ejecuciones nuevas.
"""
import csv
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / "EXPERIMENT_LOG.csv"
CAMPOS = ["id", "utc", "commit_auditoria", "arbol_sucio", "commit_codigo_evaluado", "script", "script_sha256",
          "hash_datos", "manifiesto_datos", "parametros", "universo", "periodo", "benchmark", "costes",
          "metricas", "ruta_resultados", "estado", "notas"]


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def estado_git(repo):
    return git("rev-parse", "HEAD", cwd=repo), bool(git("status", "--porcelain", "--untracked-files=no", cwd=repo))


def hash_manifiesto(filas):
    """Hash único de un conjunto de datos: SHA-256 de las líneas 'sha256  ruta' ordenadas."""
    txt = "".join(f"{f['sha256']}  {f['ruta']}\n" for f in sorted(filas, key=lambda f: f["ruta"]))
    return hashlib.sha256(txt.encode()).hexdigest()


def leer(log=LOG):
    if not Path(log).exists():
        return []
    with open(log, newline="") as f:
        return list(csv.DictReader(f))


def registrar(fila, log=LOG):
    log = Path(log)
    previas = leer(log)
    if not re.fullmatch(r"E\d{4}", fila["id"]):
        raise ValueError(f"ID con formato incorrecto: {fila['id']}")
    if any(p["id"] == fila["id"] for p in previas):
        raise ValueError(f"El ID {fila['id']} ya está registrado")
    if any(p["ruta_resultados"] == fila["ruta_resultados"] for p in previas):
        raise ValueError(f"La ruta {fila['ruta_resultados']} ya pertenece a otra ejecución")
    fila = {k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v)
            for k, v in fila.items()}
    fila.setdefault("utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    extra = set(fila) - set(CAMPOS)
    if extra:
        raise ValueError(f"Campos desconocidos: {sorted(extra)}")
    nuevo = not log.exists()
    with log.open("a", newline="") as f:
        w = csv.DictWriter(f, CAMPOS)
        if nuevo:
            w.writeheader()
        w.writerow(fila)
    return fila
