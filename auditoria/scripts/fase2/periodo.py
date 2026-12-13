"""Periodo de evaluación de la cadena F2.1-F2.6 (preparado en F2.8).

La cadena se escribió para el periodo de desarrollo (mails de octubre de 2021 a septiembre de 2026). F2.8 la ejecuta una
sola vez sobre el periodo sellado (mails de octubre de 2017 a septiembre de 2021) con las mismas reglas. Este módulo
reúne lo único que cambia entre los dos: fechas del periodo, solicitudes de datos de la SEC y carpetas de salida.
Ninguna regla de la estrategia (umbrales, filtros, tamaño, plazo, costes, reserva) está aquí.

El periodo se elige con la variable de entorno AUDITORIA_PERIODO ("desarrollo" por defecto). Con "desarrollo" todas las
rutas y fechas son las de F2.1-F2.6, y las salidas son idénticas byte a byte a las ya publicadas (lo comprueba
tests/test_f28.py con los manifiestos).
"""
import os
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

PERIODOS = {
    "desarrollo": {
        "primer_mail": date(2021, 10, 1),
        "ultimo_mail": date(2026, 9, 30),
        # primer día de presentación que leía el original (primer mail - 7 días); solo para recuentos de F2.1
        "ini_ventana": date(2021, 9, 24),
        # sesiones de la cuenta: del primer al último mail
        "cal_ini": "2021-10-01",
        "cal_fin": "2026-09-30",
        # día de la aportación (antes de la primera apertura); el tipo BCE es el último publicado antes de abrir
        "aportacion": "2021-09-30",
        # filtro de emisores de las solicitudes de la SEC (fecha de presentación de los formularios con compras)
        "sec_desde": date(2021, 9, 1),
        "sec_hasta": date(2026, 9, 30),
        # fecha de las tablas ticker-CIK actuales (vigencia abierta) y de la descarga de Yahoo
        "fecha_identidad": date(2026, 12, 12),
        "fin_descarga_yahoo": date(2026, 12, 11),
        # inicio de la búsqueda de saltos sin split (solo marca datos; no cambia qué es señal)
        "inicio_util_precios": date(2017, 1, 1),
        "solicitudes": {"formularios": "S0001", "presentaciones": "S0002", "xbrl": "S0003", "derivados": "S0004",
                        "eventos": "S0005"},
        "raiz_salidas": REPO / "auditoria" / "fase2",
        "compara_con_original": True,
    },
    "sellado": {
        "primer_mail": date(2017, 10, 1),
        "ultimo_mail": date(2021, 9, 30),
        "ini_ventana": date(2017, 9, 24),
        "cal_ini": "2017-10-01",
        "cal_fin": "2021-09-30",
        "aportacion": "2017-09-29",
        "sec_desde": date(2017, 9, 1),
        "sec_hasta": date(2021, 9, 30),
        "fecha_identidad": None,      # se fija con la fecha real de la descarga (registro en el preregistro)
        "fin_descarga_yahoo": None,   # idem
        "inicio_util_precios": date(2016, 1, 1),
        "solicitudes": {"formularios": "S0001", "presentaciones": "S0007", "xbrl": "S0008", "derivados": None,  # no alimenta señales (F2-11)
                        "eventos": "S0009"},
        "raiz_salidas": REPO / "auditoria" / "fase2" / "f28" / "sellado",
        "compara_con_original": False,
    },
}

# ensayo: el camino de código del periodo sellado (sin comparaciones con el original) con las fechas y los datos de
# desarrollo y las salidas fuera del repositorio (AUDITORIA_RAIZ_ENSAYO). Debe dar los mismos resultados que desarrollo;
# así se prueba el código del periodo sellado antes de abrirlo, sin leer ni un dato sellado.
PERIODOS["ensayo"] = {**PERIODOS["desarrollo"], "compara_con_original": False,
                      "raiz_salidas": Path(os.environ.get("AUDITORIA_RAIZ_ENSAYO", "/nonexistent-ensayo"))}

NOMBRE = os.environ.get("AUDITORIA_PERIODO", "desarrollo")
if NOMBRE not in PERIODOS:
    raise SystemExit(f"AUDITORIA_PERIODO desconocido: {NOMBRE}")
P = dict(PERIODOS[NOMBRE])
if NOMBRE == "ensayo" and not os.environ.get("AUDITORIA_RAIZ_ENSAYO"):
    raise SystemExit("Periodo ensayo: falta AUDITORIA_RAIZ_ENSAYO (carpeta de salidas fuera del repositorio)")
if NOMBRE == "sellado":
    for k in ("fecha_identidad", "fin_descarga_yahoo"):
        v = os.environ.get("AUDITORIA_" + k.upper())
        if v:
            P[k] = date.fromisoformat(v)


HASHES_PREREGISTRO = REPO / "auditoria" / "fase2" / "f28" / "PREREGISTRO_F28_HASHES.csv"


def comprobar_congelado():
    """Periodo sellado: el código y las reglas deben ser byte a byte los del preregistro de F2.8. Si algún fichero de la
    lista cambió o falta, se detiene antes de leer ningún dato."""
    import csv
    import hashlib
    if not HASHES_PREREGISTRO.exists():
        raise SystemExit("Periodo sellado: falta PREREGISTRO_F28_HASHES.csv (el preregistro debe estar subido antes)")
    distintos = []
    with open(HASHES_PREREGISTRO, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q = REPO / r["ruta"]
            if not q.exists() or hashlib.sha256(q.read_bytes()).hexdigest() != r["sha256"]:
                distintos.append(r["ruta"])
    if distintos:
        raise SystemExit("Periodo sellado: código distinto del preregistro: " + ", ".join(distintos))


if NOMBRE == "sellado":
    comprobar_congelado()

ES_DESARROLLO = NOMBRE == "desarrollo"
PRIMER_MAIL = P["primer_mail"]
ULTIMO_MAIL = P["ultimo_mail"]
CAL_INI = P["cal_ini"]
CAL_FIN = P["cal_fin"]
SOL = P["solicitudes"]
DATOS = REPO / "auditoria" / "datos_fase1"


def salida(*partes):
    """Carpeta de salida de un bloque: fase2/<bloque>/... en desarrollo, fase2/f28/sellado/<bloque>/... en sellado."""
    return Path(P["raiz_salidas"]).joinpath(*partes)


def datos(clave):
    return DATOS / SOL[clave]


def fecha(clave):
    """fecha_identidad o fin_descarga_yahoo; en el periodo sellado se pasa por entorno con la fecha real de la descarga."""
    if P[clave] is None:
        raise SystemExit(f"Periodo sellado: falta AUDITORIA_{clave.upper()} (fecha real de la descarga, AAAA-MM-DD)")
    return P[clave]
