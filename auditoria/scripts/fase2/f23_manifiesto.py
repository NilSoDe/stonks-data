"""F2.3: manifiesto SHA-256 de entradas, código y salidas públicas (auditoria/fase2/f23/MANIFEST_F23.csv).

Las salidas privadas (métricas derivadas de los precios de Yahoo) tienen su propio fichero de hashes junto al tar en la
carpeta privada del proyecto.
"""
import csv
import hashlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
A = REPO / "auditoria"
ENTRADAS = ["datos_fase1/S0002/edgar/presentaciones.csv.gz", "datos_fase1/S0003/xbrl/hechos.csv.gz",
            "fase2/f21/lineas_P_clasificadas.csv.gz", "fase2/f21/fichas_por_version.csv.gz",
            "fase2/f22/precios/fichas_estado_precios.csv.gz", "fase2/f22/precios/clases_resueltas.csv.gz",
            "fase2/f22/precios/registro_splits.csv.gz", "fase2/f22/precios/saltos_sin_split.csv.gz",
            "fase2/f22/precios/metadatos_series.csv.gz", "fase2/f22/precios/MANIFEST_PRECIOS_F22.csv",
            "fase2/f22/identidad/eventos_corporativos.csv.gz", "fase2/f22/clases/fichas_v3_clases_resueltas.csv.gz",
            "runs/E0001_original/operaciones.csv"]
CODIGO = ["scripts/fase2/f23_reconciliacion.py", "scripts/fase2/f23_fichas.py", "scripts/fase2/f23_senales.py",
          "scripts/fase2/f23_eventos.py", "scripts/fase2/f23_e0001.py", "scripts/fase2/f23_supervivencia.py",
          "scripts/fase2/f23_manifiesto.py", "tests/test_f23.py", "motor"]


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
    out = A / "fase2" / "f23" / "MANIFEST_F23.csv"
    filas += [("salida", p) for p in sorted((A / "fase2" / "f23").rglob("*")) if p.is_file() and p != out]
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rol", "ruta", "bytes", "sha256"])
        for rol, p in filas:
            w.writerow([rol, p.relative_to(REPO).as_posix(), p.stat().st_size, sha(p)])
    print(f"{len(filas)} ficheros en {out.relative_to(REPO)}")


if __name__ == "__main__":
    main()
