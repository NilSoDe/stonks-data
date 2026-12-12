"""Recupera una copia congelada desde los ficheros del proyecto y verifica cada fichero con su SHA-256.

  python -I recuperar_congelado.py <origen> <destino_nuevo> <manifiesto>

<manifiesto> puede ser una ruta local o una URL https (por ejemplo, el manifiesto versionado en la rama auditoria:
https://raw.githubusercontent.com/NilSoDe/stonks-data/auditoria/auditoria/fase0/MANIFEST_CONGELADO.csv).
Usar el manifiesto de Git, y no el que está junto a los datos, hace que la verificación no dependa de la propia copia.
El destino no puede existir. Código de salida 1 si falta algo o algún hash no coincide.
"""
import csv
import io
import json
import shutil
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as MF  # noqa: E402


def leer_manifiesto(ref):
    if ref.startswith("https://"):
        with urllib.request.urlopen(ref, timeout=60) as r:
            texto = r.read().decode()
    else:
        texto = Path(ref).read_text()
    return list(csv.DictReader(io.StringIO(texto)))


def main(origen, destino, ref):
    origen, destino = Path(origen), Path(destino)
    if destino.exists():
        sys.exit(f"{destino} ya existe: no sobrescribo")
    filas = leer_manifiesto(ref)
    destino.mkdir(parents=True)
    t0 = datetime.now(timezone.utc)
    res = []
    for f in filas:
        src, dst = origen / f["ruta"], destino / f["ruta"]
        if not src.is_file():
            res.append({"ruta": f["ruta"], "ok": False, "motivo": "falta en el origen"})
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        h = MF.sha256(dst)
        res.append({"ruta": f["ruta"], "bytes": dst.stat().st_size, "sha256": h, "ok": h == f["sha256"]
                    and dst.stat().st_size == int(f["bytes"])})
    informe = {"origen": str(origen), "destino": str(destino), "manifiesto": ref, "inicio_utc": t0.isoformat(timespec="seconds"),
               "fin_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ficheros": len(filas),
               "verificados": sum(r["ok"] for r in res), "todo_ok": all(r["ok"] for r in res) and len(res) == len(filas),
               "detalle": res}
    print(json.dumps(informe, indent=1))
    sys.exit(0 if informe["todo_ok"] else 1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
