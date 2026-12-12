"""F2.2: manifiesto SHA-256 de entradas, código y salidas públicas (auditoria/fase2/f22/MANIFEST_F22.csv).

Los precios de Yahoo son privados: sus hashes están en auditoria/fase2/f22/precios/MANIFEST_PRECIOS_F22.csv (una fila
por respuesta cruda y por serie derivada), que este manifiesto a su vez incluye.
"""
import csv
import hashlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
A = REPO / "auditoria"
ENTRADAS = ["datos_fase1/S0002", "datos_fase1/S0004", "datos_fase1/S0005", "datos_externos/X0001",
            "fase2/f21/lineas_P_clasificadas.csv.gz", "fase2/f21/fichas_por_version.csv.gz",
            "fase1/identidad/fichas_sin_precios_motivo_yahoo.csv", "fase2/f20/fichas_historia_corta_clasificadas.csv"]
INDICES_S0001 = "datos_fase1/S0001/form345"
CODIGO = ["scripts/fase2/f22_precios_descarga.py", "scripts/fase2/f22_identidad.py", "scripts/fase2/f22_derivados.py",
          "scripts/fase2/f22_precios.py", "scripts/fase2/f22_v3_clases.py", "scripts/fase2/f22_supervivencia.py",
          "scripts/fase2/f22_manifiesto.py", "scripts/tareas/sec_form345_derivados.py", "scripts/tareas/sec_eventos.py",
          "scripts/solicitud.py", "scripts/externos.py", "tests/test_f22.py", "tests/test_f22_tareas.py", "motor"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ficheros(rel):
    p = A / rel
    if p.is_file():
        return [p]
    return sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts)


def main():
    filas = []
    for rel in ENTRADAS:
        for p in ficheros(rel):
            filas.append(("entrada", p))
    for p in sorted((A / INDICES_S0001).glob("*/indice_formularios.csv.gz")):
        filas.append(("entrada", p))
    for p in sorted((A / INDICES_S0001).glob("*/SUBMISSION.csv.gz")):
        filas.append(("entrada", p))
    filas.append(("código", REPO / ".github" / "workflows" / "auditoria_externos.yml"))
    for rel in CODIGO:
        for p in ficheros(rel):
            filas.append(("código", p))
    out = A / "fase2" / "f22" / "MANIFEST_F22.csv"
    for p in sorted((A / "fase2" / "f22").rglob("*")):
        if p.is_file() and p != out:
            filas.append(("salida", p))
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rol", "ruta", "bytes", "sha256"])
        for rol, p in filas:
            w.writerow([rol, p.relative_to(REPO).as_posix(), p.stat().st_size, sha(p)])
    print(f"{len(filas)} ficheros en {out.relative_to(REPO)}")


if __name__ == "__main__":
    main()
