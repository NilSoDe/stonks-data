"""F2.5: manifiesto SHA-256 de entradas, código y salidas públicas (auditoria/fase2/f25/MANIFEST_F25.csv).

Las salidas privadas (operaciones con precio y número de acciones de cada escenario guardado) tienen su propio fichero de hashes junto al tar en la
carpeta privada del proyecto.
"""
import csv
import hashlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
A = REPO / "auditoria"
ENTRADAS = ["datos_externos/X0001/eurusd_bce.csv", "datos_externos/X0001/resumen.json",
            "fase2/f22/precios/fichas_estado_precios.csv.gz", "fase2/f22/precios/registro_splits.csv.gz",
            "fase2/f22/precios/MANIFEST_PRECIOS_F22.csv", "fase2/f23/senales/senales_reconstruido_v3c.csv.gz",
            "fase2/f23/senales/puente_por_ficha.csv.gz", "fase2/f23/eventos/revision_saltos_y_eventos.csv",
            "fase2/f24/resumen_f24.json"]
CODIGO = ["scripts/fase2/f25_eur.py", "scripts/fase2/f25_manifiesto.py", "scripts/fase2/f24_cartera.py", "tests/test_f25.py",
          "motor"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ficheros(rel):
    p = A / rel
    if p.is_file():
        return [p]
    return sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts)


def main():
    filas = [("entrada", p) for rel in ENTRADAS for p in ficheros(rel)]
    filas += [("código", p) for rel in CODIGO for p in ficheros(rel)]
    out = A / "fase2" / "f25" / "MANIFEST_F25.csv"
    filas += [("salida", p) for p in sorted((A / "fase2" / "f25").rglob("*")) if p.is_file() and p != out]
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rol", "ruta", "bytes", "sha256"])
        for rol, p in filas:
            w.writerow([rol, p.relative_to(REPO).as_posix(), p.stat().st_size, sha(p)])
    print(f"{len(filas)} ficheros en {out.relative_to(REPO)}")


if __name__ == "__main__":
    main()
