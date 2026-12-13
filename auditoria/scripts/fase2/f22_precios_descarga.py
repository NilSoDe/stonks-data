"""F2.2: descarga congelada de series de Yahoo Finance (respuesta en bruto del endpoint chart v8).

Universo de símbolos (se escribe en <salida>/simbolos_pedidos.csv con el motivo de cada uno):
- todos los símbolos declarados en cualquier Form 3/4/5 (2017q3-2026q3, solo campos de identidad) por los emisores con
  compras P presentadas en la ventana 2021-09-01 a 2026-09-30;
- los tickers actuales de la SEC de esos mismos CIK (company_tickers.json y entidades de S0002), incluidas otras
  clases cotizadas del emisor;
- referencias: SPY, IWM, BIL, SHY y los UCITS de la decisión D7 (CSPX.L, SXR8.DE, IB01.L).

Para cada símbolo guarda la respuesta JSON completa (period1=0, intervalo diario, eventos de dividendos, splits y
ganancias de capital, cierre ajustado) comprimida en <salida>/crudo/<símbolo>.json.gz, y una fila en registro.csv
con URL, estado HTTP, bytes, SHA-256 y hora UTC. Nunca sobrescribe: con --continuar solo pide los que faltan.

Los precios de Yahoo no entran en el repositorio público: la salida va a una carpeta privada y en el repositorio solo
queda el manifiesto de hashes.

Uso: python3 -I f22_precios_descarga.py <repo> <salida> [--continuar] [--lista <fichero>]
Con --lista solo pide los símbolos del fichero (uno por línea): se usa para repetir, en una carpeta nueva y sin tocar la
primera descarga, las respuestas que llegaron truncadas.
"""
import csv
import gzip
import hashlib
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

REFERENCIAS = ["SPY", "IWM", "BIL", "SHY", "CSPX.L", "SXR8.DE", "IB01.L"]
URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=0&period2={p2}&interval=1d"
       "&events=div%2Csplits%2CcapitalGains&includeAdjustedClose=true")
NO_SIMBOLO = {"", "NONE", "N/A", "NA/", "NA.", "-", "--", "N.A.", "NOT APPLICABLE", "NULL"}
PAUSA = 0.35
HILOS = 4


def norm_yahoo(s):
    s = s.strip().upper()
    if s in REFERENCIAS:
        return s
    return s.replace(".", "-").replace("/", "-")


def partes(simbolo):
    """Separa símbolos múltiples declarados en un campo ('ABC, ABCW', 'ABC; ABC.WS')."""
    out = []
    for x in re.split(r"[,;&\s]+|\band\b", simbolo or "", flags=re.I):
        x = x.strip().strip("()").upper()
        if x and x not in NO_SIMBOLO and len(x) <= 10 and re.fullmatch(r"[A-Z][A-Z0-9.\-/^]*", x):
            out.append(x)
    return out


def leer_csv_gz(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def fecha_sec(s):
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11], fmt).date()
        except ValueError:
            pass
    return None


def universo(repo):
    base = repo / "auditoria" / "datos_fase1"
    ciks = set()
    for p in sorted((base / "S0001" / "form345").glob("*/SUBMISSION.csv.gz")):
        for r in leer_csv_gz(p):
            d = fecha_sec(r["FILING_DATE"])
            if d and PER.P["sec_desde"] <= d <= PER.P["sec_hasta"] and r["ISSUERCIK"].strip().isdigit():
                ciks.add(int(r["ISSUERCIK"]))
    motivos = {}

    def add(sym, motivo):
        y = norm_yahoo(sym)
        motivos.setdefault(y, set()).add(motivo)

    for p in sorted((base / "S0001" / "form345").glob("*/indice_formularios.csv.gz")):
        for r in leer_csv_gz(p):
            c = r["ISSUERCIK"].strip()
            if c.isdigit() and int(c) in ciks:
                for s in partes(r["ISSUERTRADINGSYMBOL"]):
                    add(s, "declarado en Form 345")
    ct = json.loads((base / PER.SOL["presentaciones"] / "edgar" / "company_tickers.json").read_text())
    for v in ct.values():
        if int(v["cik_str"]) in ciks:
            add(v["ticker"], "ticker actual SEC")
    for r in leer_csv_gz(base / PER.SOL["presentaciones"] / "edgar" / "entidades.csv.gz"):
        if r["cik"].isdigit() and int(r["cik"]) in ciks:
            for s in (r["tickers"] or "").split(";"):
                if s:
                    add(s, "ticker actual EDGAR")
    for s in REFERENCIAS:
        add(s, "referencia")
    return {s: sorted(m) for s, m in sorted(motivos.items())}


def main(repo, salida, continuar, lista=None):
    repo, salida = Path(repo), Path(salida)
    if salida.exists() and not continuar:
        sys.exit(f"{salida} ya existe: no sobrescribo (usa --continuar para pedir solo lo que falta)")
    (salida / "crudo").mkdir(parents=True, exist_ok=True)
    uni = universo(repo)
    if lista:
        pedir = [x.strip() for x in Path(lista).read_text().split("\n") if x.strip()]
        uni = {x: ["reintento: respuesta truncada en la primera descarga"] for x in pedir}
    p_sim = salida / "simbolos_pedidos.csv"
    if not p_sim.exists():
        with open(p_sim, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["simbolo_yahoo", "motivos"])
            for s, m in uni.items():
                w.writerow([s, ";".join(m)])
    p_reg = salida / "registro.csv"
    hechos = set()
    if p_reg.exists():
        with open(p_reg, newline="") as f:
            hechos = {r["simbolo_yahoo"] for r in csv.DictReader(f)}
    nuevo = not p_reg.exists()
    f2 = PER.fecha("fin_descarga_yahoo") + timedelta(days=2)
    p2 = int(datetime(f2.year, f2.month, f2.day, tzinfo=timezone.utc).timestamp())
    with open(p_reg, "a", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if nuevo:
            w.writerow(["simbolo_yahoo", "url", "estado", "bytes", "sha256", "descargado_utc", "intentos"])
        pend = [s for s in uni if s not in hechos]
        print(f"símbolos: {len(uni)}, pendientes: {len(pend)}", file=sys.stderr, flush=True)
        candado = threading.Lock()

        def uno(k_s):
            k, s = k_s
            url = URL.format(s=urllib.parse.quote(s, safe=""), p2=p2)
            estado, data, n = 0, b"", 0
            for n in range(1, 6):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        estado, data = r.status, r.read()
                    break
                except urllib.error.HTTPError as e:
                    estado, data = e.code, e.read() or b""
                    if e.code in (429, 500, 502, 503, 504):
                        time.sleep(min(120, 5 * 2 ** n))
                        continue
                    break
                except Exception:
                    estado = 0
                    time.sleep(min(60, 2 ** n))
            ruta = salida / "crudo" / f"{s}.json.gz"
            if data and not ruta.exists():
                with open(ruta, "wb") as g, gzip.GzipFile(filename="", fileobj=g, mode="wb", mtime=0) as z:
                    z.write(data)
            with candado:
                w.writerow([s, url, estado, len(data), hashlib.sha256(data).hexdigest() if data else "",
                            datetime.now(timezone.utc).isoformat(timespec="seconds"), n])
                f.flush()
                if k % 200 == 0:
                    print(f"{k}/{len(pend)} {s} {estado}", file=sys.stderr, flush=True)
            time.sleep(PAUSA)

        with ThreadPoolExecutor(HILOS) as ex:
            list(ex.map(uno, enumerate(pend)))


if __name__ == "__main__":
    args = sys.argv[3:]
    main(sys.argv[1], sys.argv[2], "--continuar" in args, args[args.index("--lista") + 1] if "--lista" in args else None)
