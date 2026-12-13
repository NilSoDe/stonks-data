"""Solicitudes de fuentes externas públicas que no son la SEC (decisión D12): workflow separado, sin secretos.

  python3 -I externos.py validar <sha_antes> <sha_ahora>   # imprime id=, tarea=, ruta= (para GITHUB_OUTPUT)
  python3 -I externos.py ejecutar <ruta_solicitud>          # vuelve a validar y ejecuta la tarea

Una solicitud es un JSON nuevo en auditoria/solicitudes_externas/X####.json:
  {"id": "X0001", "tarea": "ecb_eurusd", "parametros": {}, "motivo": "texto opcional"}

Lista cerrada de tareas y de hosts; ningún valor de la solicitud llega a la shell ni a una URL; la carpeta de salida
(auditoria/datos_externos/X####) no puede existir. Solo datos públicos: nada privado entra en el repositorio.
"""
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[2]
SOLICITUDES = "auditoria/solicitudes_externas"
DATOS = REPO / "auditoria" / "datos_externos"
RE_RUTA = re.compile(r"auditoria/solicitudes_externas/(X\d{4})\.json")
RE_SHA = re.compile(r"[0-9a-f]{40}")
HOSTS = {"data-api.ecb.europa.eu", "www.ecb.europa.eu"}
TAREAS = {"ecb_eurusd": {}, "ecb_estr": {}}

URL_API = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=csvdata"
URL_HIST = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
URL_ESTR = "https://data-api.ecb.europa.eu/service/data/EST/B.EU000A2X2A25.WT?format=csvdata"


class SolicitudInvalida(Exception):
    pass


def comprobar_contenido(ruta_rel, texto, datos=None):
    datos = DATOS if datos is None else datos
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
    if sol["parametros"] != {}:
        raise SolicitudInvalida("parámetros no permitidos")
    if (datos / sol["id"]).exists():
        raise SolicitudInvalida("la carpeta de salida ya existe")
    return sol


def validar(antes, ahora):
    if not RE_SHA.fullmatch(antes) or not RE_SHA.fullmatch(ahora):
        raise SolicitudInvalida("commits no válidos")
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", antes, ahora, "--", SOLICITUDES],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")
    cambios = [ln.split("\t") for ln in out if ln.strip()]
    if len(cambios) != 1 or cambios[0][0] != "A":
        raise SolicitudInvalida("el push debe añadir exactamente una solicitud nueva y no tocar otras")
    ruta = cambios[0][1]
    sol = comprobar_contenido(ruta, (REPO / ruta).read_text())
    return {"id": sol["id"], "tarea": sol["tarea"], "ruta": ruta}


def get(url, intentos=5):
    if urlparse(url).hostname not in HOSTS or not url.startswith("https://"):
        raise ValueError("host no permitido")
    for i in range(1, intentos + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Stonks auditoria (datos publicos del BCE)"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and i < intentos:
                time.sleep(2 ** i)
                continue
            return e.code, b"", {}
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i < intentos:
                time.sleep(2 ** i)
                continue
            return 0, b"", {}
    return 0, b"", {}


def ecb_eurusd(salida):
    """Tipo de referencia del BCE USD por EUR: serie diaria de la API SDMX y fichero histórico completo, en bruto,
    más una tabla derivada con fecha de referencia y fecha de publicación según la regla del BCE (en torno a las 16:00
    CET de cada día hábil TARGET; la API no da la hora de publicación de cada dato)."""
    res = {"ficheros": {}}
    st, api, cab = get(URL_API)
    (salida / "ecb_api_EXR_D.USD.EUR.SP00.A.csv").write_bytes(api)
    res["ficheros"]["ecb_api_EXR_D.USD.EUR.SP00.A.csv"] = {"url": URL_API, "estado": st, "bytes": len(api),
                                                          "sha256": hashlib.sha256(api).hexdigest(),
                                                          "last_modified": cab.get("Last-Modified", "")}
    st2, hist, cab2 = get(URL_HIST)
    (salida / "eurofxref-hist.zip").write_bytes(hist)
    res["ficheros"]["eurofxref-hist.zip"] = {"url": URL_HIST, "estado": st2, "bytes": len(hist),
                                            "sha256": hashlib.sha256(hist).hexdigest(),
                                            "last_modified": cab2.get("Last-Modified", "")}
    filas = {}
    if st == 200 and api:
        for r in csv.DictReader(io.StringIO(api.decode("utf-8"))):
            if r.get("OBS_VALUE"):
                filas[r["TIME_PERIOD"]] = {"api": r["OBS_VALUE"], "estado_obs": r.get("OBS_STATUS", "")}
    if st2 == 200 and hist:
        z = zipfile.ZipFile(io.BytesIO(hist))
        texto = z.read(z.namelist()[0]).decode("utf-8")
        for r in csv.DictReader(io.StringIO(texto)):
            v = (r.get("USD") or "").strip()
            if v and v != "N/A":
                filas.setdefault(r["Date"], {})["hist"] = v
    with open(salida / "eurusd_bce.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["fecha_referencia", "usd_por_eur", "usd_por_eur_fichero_historico", "coinciden", "estado_obs",
                    "publicacion_segun_regla_bce", "fuente_publicacion"])
        for d in sorted(filas):
            x = filas[d]
            v = x.get("api", "")
            w.writerow([d, v, x.get("hist", ""), "" if not v or "hist" not in x else str(float(v) == float(x["hist"])),
                        x.get("estado_obs", ""), f"{d}T16:00 Europe/Berlin",
                        "regla del BCE (no observada dato a dato)"])
    res["observaciones"] = len(filas)
    res["primera"] = min(filas) if filas else ""
    res["ultima"] = max(filas) if filas else ""
    res["discrepancias_api_vs_historico"] = sum(1 for x in filas.values() if "api" in x and "hist" in x
                                                and float(x["api"]) != float(x["hist"]))
    return res


def ecb_estr(salida):
    """€STR (euro short-term rate) del BCE, serie diaria SDMX en bruto y tabla derivada (decisión D8: tipo libre de
    riesgo de la cuenta en EUR). El BCE publica el €STR de cada día hábil TARGET a las 08:00 CET del día hábil siguiente;
    la API no da la hora de cada dato. Tipo en % anual, convención act/360."""
    res = {"ficheros": {}}
    st, api, cab = get(URL_ESTR)
    (salida / "ecb_api_EST_B.EU000A2X2A25.WT.csv").write_bytes(api)
    res["ficheros"]["ecb_api_EST_B.EU000A2X2A25.WT.csv"] = {"url": URL_ESTR, "estado": st, "bytes": len(api),
                                                           "sha256": hashlib.sha256(api).hexdigest(),
                                                           "last_modified": cab.get("Last-Modified", "")}
    filas = {}
    if st == 200 and api:
        for r in csv.DictReader(io.StringIO(api.decode("utf-8"))):
            if r.get("OBS_VALUE"):
                filas[r["TIME_PERIOD"]] = (r["OBS_VALUE"], r.get("OBS_STATUS", ""))
    with open(salida / "estr_bce.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["fecha_referencia", "estr_pct_anual", "estado_obs", "publicacion_segun_regla_bce"])
        for d in sorted(filas):
            w.writerow([d, filas[d][0], filas[d][1], "08:00 Europe/Berlin del día hábil TARGET siguiente"])
    res["observaciones"] = len(filas)
    res["primera"] = min(filas) if filas else ""
    res["ultima"] = max(filas) if filas else ""
    return res


def ejecutar(ruta):
    sol = comprobar_contenido(ruta, (REPO / ruta).read_text())
    salida = DATOS / sol["id"]
    salida.mkdir(parents=True)
    t0 = datetime.now(timezone.utc)
    resumen = {"ecb_eurusd": ecb_eurusd, "ecb_estr": ecb_estr}[sol["tarea"]](salida)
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
