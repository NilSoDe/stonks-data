"""Validación y ejecución de solicitudes del workflow de auditoría (rama auditoria).

  python3 -I solicitud.py validar <sha_antes> <sha_ahora>   # imprime id=, tarea=, grupo=, ruta= (para GITHUB_OUTPUT)
  python3 -I solicitud.py ejecutar <ruta_solicitud>          # vuelve a validar y ejecuta la tarea

Una solicitud es un JSON nuevo en auditoria/solicitudes/S####.json:
  {"id": "S0001", "tarea": "sec_form345", "parametros": {...}, "motivo": "texto opcional"}

Seguridad: lista cerrada de tareas; cada parámetro con su expresión regular; ningún valor llega a la shell; la tarea se
elige de un diccionario fijo; la carpeta de salida (auditoria/datos_fase1/S####) no puede existir.
"""
import importlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOLICITUDES = "auditoria/solicitudes"
DATOS = REPO / "auditoria" / "datos_fase1"
RE_RUTA = re.compile(r"auditoria/solicitudes/(S\d{4})\.json")
RE_SHA = re.compile(r"[0-9a-f]{40}")
FECHA = r"20(1[7-9]|2[0-6])-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"

# nombre: (grupo, módulo, {parámetro: (tipo, regex, mín, máx)})
TAREAS = {
    "sec_form345": ("sec", "sec_form345", {"trimestres": ("lista", r"20(1[7-9]|2[0-6])q[1-4]", 1, 40)}),
    "sec_submissions": ("sec", "sec_submissions", {"origen": ("valor", r"S\d{4}", 1, 1),
                                                   "desde": ("valor", FECHA, 1, 1), "hasta": ("valor", FECHA, 1, 1)}),
    "xbrl_companyfacts": ("sec", "xbrl_companyfacts", {"origen": ("valor", r"S\d{4}", 1, 1),
                                                       "desde": ("valor", FECHA, 1, 1), "hasta": ("valor", FECHA, 1, 1)}),
    "sec_form345_derivados": ("sec", "sec_form345_derivados", {"trimestres": ("lista", r"20(1[7-9]|2[0-6])q[1-4]", 1, 40)}),
    "sec_eventos": ("sec", "sec_eventos", {"origen": ("valor", r"S\d{4}", 1, 1), "identidad": ("valor", r"S\d{4}", 1, 1),
                                           "desde": ("valor", FECHA, 1, 1), "hasta": ("valor", FECHA, 1, 1)}),
}


class SolicitudInvalida(Exception):
    pass


def comprobar_contenido(ruta_rel, texto, datos=None):
    datos = DATOS if datos is None else datos  # se resuelve al llamar (los tests sustituyen DATOS)
    m = RE_RUTA.fullmatch(ruta_rel)
    if not m:
        raise SolicitudInvalida("ruta no permitida")
    if len(texto.encode()) > 4096:
        raise SolicitudInvalida("solicitud demasiado grande")
    try:
        sol = json.loads(texto)
    except json.JSONDecodeError:
        raise SolicitudInvalida("JSON no válido")
    if not isinstance(sol, dict) or not {"id", "tarea", "parametros"} <= set(sol) <= {"id", "tarea", "parametros", "motivo"}:
        raise SolicitudInvalida("claves no permitidas")
    if sol["id"] != m.group(1):
        raise SolicitudInvalida("el id no coincide con el nombre del fichero")
    if "motivo" in sol and (not isinstance(sol["motivo"], str) or len(sol["motivo"]) > 300):
        raise SolicitudInvalida("motivo no válido")
    if not isinstance(sol["tarea"], str) or sol["tarea"] not in TAREAS:
        raise SolicitudInvalida("tarea no permitida")
    grupo, modulo, spec = TAREAS[sol["tarea"]]
    par = sol["parametros"]
    if not isinstance(par, dict) or set(par) != set(spec):
        raise SolicitudInvalida("parámetros no permitidos")
    for k, (tipo, rx, lo, hi) in spec.items():
        v = par[k]
        vals = v if tipo == "lista" else [v]
        if tipo == "lista" and not isinstance(v, list):
            raise SolicitudInvalida(f"{k} debe ser una lista")
        if not lo <= len(vals) <= hi or len(set(map(str, vals))) != len(vals):
            raise SolicitudInvalida(f"{k}: número de valores no permitido")
        for x in vals:
            if not isinstance(x, str) or not re.fullmatch(rx, x):
                raise SolicitudInvalida(f"{k}: valor no permitido")
    if "desde" in par and par["desde"] > par["hasta"]:
        raise SolicitudInvalida("desde posterior a hasta")
    if "origen" in par:
        res = datos / par["origen"] / "resumen.json"
        if not res.is_file() or json.loads(res.read_text()).get("tarea") != "sec_form345":
            raise SolicitudInvalida("origen inexistente o de otra tarea")
    if "identidad" in par:
        res = datos / par["identidad"] / "resumen.json"
        if not res.is_file() or json.loads(res.read_text()).get("tarea") != "sec_submissions":
            raise SolicitudInvalida("identidad inexistente o de otra tarea")
    if (datos / sol["id"]).exists():
        raise SolicitudInvalida("la carpeta de salida ya existe")
    return sol, grupo, modulo


def validar(antes, ahora):
    if not RE_SHA.fullmatch(antes) or not RE_SHA.fullmatch(ahora):
        raise SolicitudInvalida("commits no válidos")
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", antes, ahora, "--", SOLICITUDES],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")
    cambios = [ln.split("\t") for ln in out if ln.strip()]
    if len(cambios) != 1 or cambios[0][0] != "A":
        raise SolicitudInvalida("el push debe añadir exactamente una solicitud nueva y no tocar otras")
    ruta = cambios[0][1]
    sol, grupo, _ = comprobar_contenido(ruta, (REPO / ruta).read_text())
    return {"id": sol["id"], "tarea": sol["tarea"], "grupo": grupo, "ruta": ruta}


def ejecutar(ruta):
    sol, grupo, modulo = comprobar_contenido(ruta, (REPO / ruta).read_text())
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tareas"))
    mod = importlib.import_module(modulo)
    salida = DATOS / sol["id"]
    salida.mkdir(parents=True)
    t0 = datetime.now(timezone.utc)
    resumen = mod.main(sol["parametros"], salida, DATOS)
    resumen.update({"id": sol["id"], "tarea": sol["tarea"], "parametros": sol["parametros"],
                    "inicio_utc": t0.isoformat(timespec="seconds"),
                    "fin_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    (salida / "resumen.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in resumen.items() if not isinstance(v, (dict, list))}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        if sys.argv[1] == "validar":
            for k, v in validar(sys.argv[2], sys.argv[3]).items():
                print(f"{k}={v}")
        elif sys.argv[1] == "ejecutar":
            ejecutar(sys.argv[2])
        else:
            sys.exit("acción desconocida")
    except SolicitudInvalida as e:
        sys.exit(f"Solicitud rechazada: {e}")
