"""Manifiestos SHA-256: crear y verificar.

  python -I manifest.py crear <directorio> <manifiesto.csv>   # falla si el manifiesto ya existe
  python -I manifest.py verificar <directorio> <manifiesto.csv> # código de salida 1 si algo no cuadra

El manifiesto lista ruta relativa, bytes y SHA-256 de cada fichero. Las rutas van ordenadas y con '/'.
"""
import csv
import hashlib
import sys
from pathlib import Path

CAMPOS = ["ruta", "bytes", "sha256"]


def sha256(path, bloque=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(bloque):
            h.update(chunk)
    return h.hexdigest()


def listar(base, excluir=()):
    base = Path(base)
    return sorted(p for p in base.rglob("*") if p.is_file() and p.name not in excluir)


def crear(base, manifiesto, excluir=()):
    base, manifiesto = Path(base), Path(manifiesto)
    if manifiesto.exists():
        raise FileExistsError(f"{manifiesto} ya existe: no sobrescribo")
    filas = [{"ruta": p.relative_to(base).as_posix(), "bytes": p.stat().st_size, "sha256": sha256(p)}
             for p in listar(base, excluir + (manifiesto.name,))]
    with manifiesto.open("w", newline="") as f:
        w = csv.DictWriter(f, CAMPOS)
        w.writeheader()
        w.writerows(filas)
    return filas


def leer(manifiesto):
    with open(manifiesto, newline="") as f:
        return list(csv.DictReader(f))


def verificar(base, manifiesto):
    """Devuelve la lista de problemas (vacía = todo cuadra). Solo comprueba los ficheros del manifiesto."""
    base, problemas = Path(base), []
    for fila in leer(manifiesto):
        p = base / fila["ruta"]
        if not p.is_file():
            problemas.append(f"falta {fila['ruta']}")
            continue
        if p.stat().st_size != int(fila["bytes"]):
            problemas.append(f"tamaño distinto {fila['ruta']}")
            continue
        if sha256(p) != fila["sha256"]:
            problemas.append(f"hash distinto {fila['ruta']}")
    return problemas


if __name__ == "__main__":
    accion, base, man = sys.argv[1:4]
    if accion == "crear":
        for fila in crear(base, man):
            print(fila["sha256"], fila["bytes"], fila["ruta"])
    elif accion == "verificar":
        probs = verificar(base, man)
        print("\n".join(probs) if probs else f"OK: {len(leer(man))} ficheros verificados")
        sys.exit(1 if probs else 0)
    else:
        sys.exit("acción desconocida")
