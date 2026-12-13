"""F2.8: congela el preregistro antes de abrir el periodo sellado.

1. Escribe fase2/f28/PREREGISTRO_F28_HASHES.csv: SHA-256 de cada fichero de código y de configuración que interviene en
   la prueba (motor, cadena F2.1-F2.3, F2.4-F2.7, F2.8, solicitudes). periodo.py se niega a ejecutar el periodo sellado
   si alguno cambia.
2. Comprueba que el periodo sellado no se ha abierto: no existen las salidas selladas ni los datos de las solicitudes
   del periodo sellado, y ninguna salida publicada de F2.1-F2.7 tiene mails, sesiones o señales del periodo sellado.
3. Calcula el efecto mínimo detectable de C1 - C2 con la volatilidad de la diferencia diaria del periodo de desarrollo.

Escribe fase2/f28/preregistro_comprobaciones.json. Solo lee datos de desarrollo.

Uso: python3 -I f28_preregistro.py
"""
import csv
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
A = REPO / "auditoria"
sys.path.insert(0, str(A))
from motor import metricas as MT  # noqa: E402

F28 = A / "fase2" / "f28"
CONGELADOS = sorted(
    [p for p in (A / "motor").glob("*.py")]
    + [A / "scripts" / "fase2" / f"{n}.py" for n in (
        "periodo", "f21_dedup", "f22_identidad", "f22_precios_descarga", "f22_precios", "f22_v3_clases", "f22_supervivencia",
        "f23_fichas", "f23_senales", "f23_eventos", "f23_supervivencia", "f24_cartera", "f25_eur", "f26_resultados",
        "f27_robustez", "f28_prueba", "f28_cadena")]
    + [A / "scripts" / "solicitud.py", A / "scripts" / "externos.py"]
    + sorted((A / "scripts" / "tareas").glob("*.py"))
    + sorted((F28 / "solicitudes_preparadas").glob("*.json"))
    + [A / "fase2" / "f27" / "CRITERIOS_F27.md", F28 / "PREREGISTRO_F28.md", F28 / "ensayo_cadena.log", F28 / "ensayo_comparacion.json",
       A / "scripts" / "fase2" / "f28_preregistro.py", A / "tests" / "test_f28.py"]
)
INICIO_SELLADO, FIN_SELLADO = "2017-10-01", "2021-09-30"
SESIONES_SELLADO_APROX = 4 * 252
REPS, SEMILLA = 10_000, 20261213


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def comprobar_no_abierto():
    c = {}
    c["salidas_selladas_inexistentes"] = not (F28 / "sellado").exists()
    c["datos_sellados_inexistentes"] = {s: not (A / "datos_fase1" / s).exists() for s in ("S0006", "S0007", "S0008", "S0009")}
    c["datos_sellados_inexistentes"]["X0003"] = not (A / "datos_externos" / "X0003").exists()
    c["solicitudes_selladas_no_enviadas"] = {s: not (A / "solicitudes" / f"{s}.json").exists() for s in ("S0006", "S0007", "S0008", "S0009")}
    c["solicitudes_selladas_no_enviadas"]["X0003"] = not (A / "solicitudes_externas" / "X0003.json").exists()
    # salidas publicadas de resultados: ninguna fecha anterior al 01/10/2021
    minimos = {}
    for ruta, campo in ((A / "fase2" / "f23" / "senales" / "senales_reconstruido_v3c.csv.gz", "mail"),
                        (A / "fase2" / "f23" / "fichas" / "fichas_v3c_motor.csv.gz", "mail"),
                        (A / "fase2" / "f26" / "patrimonio_eur_diario.csv", "fecha"),
                        (A / "fase2" / "f28" / "reproduccion_desarrollo" / "patrimonio_eur_diario.csv", "fecha")):
        if ruta.exists():
            minimos[str(ruta.relative_to(REPO))] = min(r[campo] for r in leer(ruta))
    c["primera_fecha_en_salidas_de_resultados"] = minimos
    c["ninguna_salida_de_resultados_en_el_periodo_sellado"] = all(v >= "2021-10-01" for v in minimos.values())
    # historial: ningún commit ha tocado salidas selladas
    log = subprocess.run(["git", "log", "--all", "--format=%H", "--", "auditoria/fase2/f28/sellado", "auditoria/datos_fase1/S0007",
                          "auditoria/datos_fase1/S0008", "auditoria/datos_fase1/S0009", "auditoria/datos_externos/X0003"],
                         cwd=REPO, capture_output=True, text=True).stdout.split()
    c["commits_con_datos_o_salidas_selladas"] = len(log)
    return c


def efecto_minimo():
    """Error típico de C1 - C2 en EUR al final de un periodo de ~4 años, con el bootstrap estacionario (bloque 21) de los
    rendimientos diarios emparejados de C1 y C2 del periodo de desarrollo; efecto mínimo detectable con un contraste
    bilateral al 5 % y potencia del 80 %: (1,96 + 0,84) x error típico."""
    filas = list(leer(F28 / "reproduccion_desarrollo" / "patrimonio_eur_diario.csv"))
    c1 = np.array([float(r["C1"]) for r in filas])
    c2 = np.array([float(r["C2"]) for r in filas])
    ra, rb = MT.rendimientos(c1, 10_000.0), MT.rendimientos(c2, 10_000.0)
    out = {"sesiones_desarrollo": len(filas), "sesiones_selladas_supuestas": SESIONES_SELLADO_APROX}
    for L in (21, 63):
        idx = MT.indices_estacionarios(len(ra), L, REPS, SEMILLA)[:, :SESIONES_SELLADO_APROX]
        d = 10_000.0 * (np.prod(1 + ra[idx], axis=1) - np.prod(1 + rb[idx], axis=1))
        d0 = d - d.mean()  # solo la dispersión: el efecto de desarrollo no se traslada
        se = float(d0.std(ddof=1))
        anual = float(np.std(np.log1p(ra[idx]).sum(axis=1) - np.log1p(rb[idx]).sum(axis=1), ddof=1)) / 4
        out[f"bloque_{L}"] = {"error_tipico_c1_menos_c2_eur": round(se, 2),
                              "efecto_minimo_detectable_eur": round((1.959964 + 0.841621) * se, 2),
                              "error_tipico_diferencia_rentabilidad_anual_log": round(anual, 4),
                              "efecto_minimo_detectable_rentabilidad_anual_log": round((1.959964 + 0.841621) * anual, 4)}
    sd = float(np.std(ra - rb, ddof=1))
    out["volatilidad_anual_de_la_diferencia_diaria"] = round(sd * np.sqrt(252), 4)
    return out


def main():
    repro = sorted(p for p in (F28 / "reproduccion_desarrollo").rglob("*") if p.is_file())
    filas = [{"rol": "código o regla", "ruta": str(p.relative_to(REPO)), "sha256": sha(p), "bytes": p.stat().st_size} for p in CONGELADOS] + \
        [{"rol": "reproducción de desarrollo", "ruta": str(p.relative_to(REPO)), "sha256": sha(p), "bytes": p.stat().st_size} for p in repro]
    with open(F28 / "PREREGISTRO_F28_HASHES.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["rol", "ruta", "sha256", "bytes"], lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    res = {"ficheros_congelados": len(filas), "no_abierto": comprobar_no_abierto(), "efecto_minimo_detectable": efecto_minimo(),
           "referencias_desarrollo_reproducidas": json.loads((F28 / "reproduccion_desarrollo" / "resumen_f28.json").read_text())["veredicto"]}
    (F28 / "preregistro_comprobaciones.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
