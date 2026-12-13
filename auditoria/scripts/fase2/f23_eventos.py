"""F2.3, paso 4: saltos de precio sin split y eventos corporativos que afectan a señales concretas.

Para cada señal de Stonks Reconstruido (principal o con analistas) y cada operación de E0001:

1. Saltos sin split (F2-18) dentro de las 252 sesiones que usa la distancia al máximo. Un split que Yahoo no registró
   deja el máximo antiguo sin ajustar y crea una caída falsa; una caída real no. Para distinguirlos sin inventar nada
   se usan las acciones publicadas en XBRL antes y después del salto (dato de la SEC): si las acciones cambian en la
   proporción inversa del precio, el salto es un split no registrado; si no cambian, es un movimiento real.
   Se calcula también si la señal seguiría existiendo midiendo el máximo solo después del salto (diagnóstico).
2. Ventana de tenencia teórica (entrada y 21 sesiones): si la serie termina antes de la salida, saltos sin split y
   eventos corporativos del CIK (fusión, oferta, quiebra, exclusión, Form 25 o 15). Es información posterior a la
   decisión y solo sirve para revisar datos: no interviene en ninguna señal.

No se corrige ningún precio ni se inventa ninguna relación de canje. Uso:
    python3 -I f23_eventos.py <carpeta privada de F2.2> <carpeta privada de F2.3>
Escribe en auditoria/fase2/f23/eventos/.
"""
import csv
import gzip
import io
import json
import math
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor.precios import AlmacenF22  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F22 = PER.salida("f22")
F23 = PER.salida("f23")
OUT = F23 / "eventos"
DATOS = REPO / "auditoria" / "datos_fase1"
SESIONES_TENENCIA = 21
TIPOS_FIN = {"fusión o adquisición (documentación)", "oferta pública de adquisición", "8-K: adquisición o venta de activos completada",
             "8-K: aviso de exclusión de cotización", "baja de cotización (Form 25)", "baja del registro (Form 15)",
             "8-K: cambio de control", "operación de exclusión (going private)", "8-K: quiebra", "sucesión de emisor (8-K12/15D5)"}


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / nombre
    raw = open(p, "wb")
    g = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) if nombre.endswith(".gz") else None
    t = io.TextIOWrapper(g or raw, encoding="utf-8", newline="")
    w = csv.DictWriter(t, fieldnames=campos, lineterminator="\n")
    w.writeheader()
    for f in filas:
        w.writerow({c: (";".join(map(str, f[c])) if isinstance(f.get(c), list) else ("" if f.get(c) is None else f.get(c))) for c in campos})
    t.flush()
    t.detach()
    if g:
        g.close()
    raw.close()


def acciones_xbrl(ruta, ciks):
    h = defaultdict(list)
    for r in leer(ruta):
        c = int(r["cik"])
        if c in ciks and r["concepto"] in ("EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding") and r["fin"]:
            try:
                v = float(r["valor"])
            except ValueError:
                continue
            if v >= 10_000:
                h[c].append((r["fin"], v))
    for c in h:
        h[c].sort()
    return h


def clasificar_salto(acc, fecha, razon):
    """Compara la variación de acciones XBRL alrededor del salto con la variación del precio."""
    if not acc:
        return "sin acciones XBRL", None
    antes = [v for f, v in acc if f <= fecha and (date.fromisoformat(fecha) - date.fromisoformat(f)).days <= 200]
    despues = [v for f, v in acc if f > fecha and (date.fromisoformat(f) - date.fromisoformat(fecha)).days <= 200]
    if not antes or not despues:
        return "sin acciones XBRL a ambos lados", None
    ra = despues[0] / antes[-1]
    if abs(math.log(ra * razon)) < math.log(1.25) and abs(math.log(ra)) > math.log(1.5):
        return "split no registrado (las acciones XBRL cambian en proporción inversa)", ra
    if abs(math.log(ra)) < math.log(1.25):
        return "movimiento real de precio (acciones XBRL sin cambio)", ra
    return "no concluyente", ra


def main(priv22, priv23):
    almacen = AlmacenF22(Path(priv22) / "series", F22 / "precios" / "registro_splits.csv.gz")
    senales = [r for r in leer(Path(priv23) / "senales_reconstruido_v3c_completo.csv.gz")
               if r["senal_principal"] == "True" or r["senal_con_analistas"] == "True"]
    estado = {(r["mail"], r["ticker"]): r for r in leer(F22 / "precios" / "fichas_estado_precios.csv.gz")}
    e0001 = leer(REPO / "auditoria" / "runs" / "E0001_original" / "operaciones.csv") if PER.P["compara_con_original"] else []
    saltos = defaultdict(list)
    for r in leer(F22 / "precios" / "saltos_sin_split.csv.gz"):
        saltos[r["simbolo_yahoo"]].append((r["fecha"], float(r["razon_cierre"])))
    fin_serie = {r["simbolo_yahoo"]: r["ultimo_dia"] for r in leer(F22 / "precios" / "metadatos_series.csv.gz")}
    eventos = defaultdict(list)
    for r in leer(F22 / "identidad" / "eventos_corporativos.csv.gz"):
        if r["tipo"] in TIPOS_FIN:
            eventos[int(r["cik"])].append((r["fecha"], r["tipo"]))
    ciks = {int(r["cik"]) for r in senales if r["cik"]} | {int(estado[(r["mail"], r["ticker"])]["cik"])
                                                           for r in e0001 if estado.get((r["mail"], r["ticker"]), {}).get("cik", "").isdigit()}
    acc = acciones_xbrl(PER.datos("xbrl") / "xbrl" / "hechos.csv.gz", ciks)
    spy = almacen("SPY")

    def revisar(origen, mail, ticker, cik, sym, from_high, es_senal, entrada=None, salida=None):
        s = almacen(sym) if sym else None
        f = {"origen": origen, "mail": mail, "ticker": ticker, "cik": cik, "simbolo_serie": sym or ""}
        if s is None:
            f["revision"] = "sin serie verificada en F2.2"
            return f
        n = s.antes(mail)
        ini = s.fechas[max(0, n - 252)] if n else ""
        ult = s.fechas[n - 1] if n else ""
        en_ventana = [(d, r) for d, r in saltos.get(sym, []) if ini < d <= ult]
        f["saltos_en_252_sesiones"] = [f"{d} x{r:.3f}" for d, r in en_ventana]
        clas = []
        for d, r in en_ventana:
            c, ra = clasificar_salto(acc.get(cik, []), d, r)
            clas.append(c + (f" (acciones x{ra:.2f})" if ra else ""))
        f["clasificacion_saltos"] = clas
        f["depende_de_salto"] = ""
        if en_ventana and n:
            j = s.antes(en_ventana[-1][0])
            hi = float(np.nanmax(s.high_aj[j:n]))
            fh2 = 100 * (s.close_aj[n - 1] / hi - 1) if hi else None
            f["senal_con_maximo_tras_el_ultimo_salto"] = bool(fh2 is not None and fh2 <= -40)
            f["depende_de_salto"] = bool(es_senal and from_high is not None and from_high <= -40 and not f["senal_con_maximo_tras_el_ultimo_salto"])
        # tenencia teórica
        if entrada is None:
            i = spy.antes(mail)
            entrada = spy.fechas[i] if i < len(spy.fechas) else ""
            k = i + SESIONES_TENENCIA
            salida = spy.fechas[k] if k < len(spy.fechas) else ""
        f["entrada_teorica"], f["salida_teorica"] = entrada, salida
        fs = fin_serie.get(sym, "")
        f["serie_termina_antes_de_la_salida"] = bool(salida and fs and fs < salida)
        f["ultimo_dia_serie"] = fs
        f["saltos_en_tenencia"] = [f"{d} x{r:.3f}" for d, r in saltos.get(sym, []) if entrada and entrada <= d <= salida]
        f["eventos_en_tenencia"] = sorted({f"{d} {t}" for d, t in eventos.get(cik, []) if entrada and mail <= d <= salida})
        f["revision"] = resumen(f)
        return f

    filas = []
    for r in senales:
        fh = float(r["from_high"]) if r["from_high"] else None
        filas.append(revisar("Reconstruido " + ("principal" if r["senal_principal"] == "True" else "solo con analistas"),
                             r["mail"], r["ticker"], int(r["cik"]) if r["cik"] else None, r["simbolo_serie"], fh, True))
    for r in e0001:
        e = estado.get((r["mail"], r["ticker"]), {})
        verif = e.get("estado_precios_F22", "") in ("válida con el símbolo declarado", "recuperada con otro símbolo del mismo CIK")
        fh = float(r["from_high"]) if r["from_high"] else None
        f = revisar("E0001", r["mail"], r["ticker"], int(e["cik"]) if e.get("cik", "").isdigit() else None,
                    e.get("simbolo_serie_F22") if verif else None, fh, True, r["entrada"], r["salida"])
        f["estado_identidad_F22"] = e.get("estado_precios_F22", "")
        filas.append(f)
    campos = ["origen", "mail", "ticker", "cik", "simbolo_serie", "estado_identidad_F22", "saltos_en_252_sesiones",
              "clasificacion_saltos", "senal_con_maximo_tras_el_ultimo_salto", "depende_de_salto", "entrada_teorica",
              "salida_teorica", "ultimo_dia_serie", "serie_termina_antes_de_la_salida", "saltos_en_tenencia",
              "eventos_en_tenencia", "revision"]
    escribir("revision_saltos_y_eventos.csv", filas, campos)
    res = {}
    for o in sorted({f["origen"] for f in filas}):
        g = [f for f in filas if f["origen"] == o]
        res[o] = {"operaciones": len(g),
                  "con_salto_sin_split_en_252_sesiones": sum(1 for f in g if f.get("saltos_en_252_sesiones")),
                  "senal_depende_de_un_salto": sum(1 for f in g if f.get("depende_de_salto") is True),
                  "clasificacion_de_los_saltos_de_las_que_dependen": dict(Counter(c.split(" (")[0] for f in g if f.get("depende_de_salto") is True
                                                                                  for c in f["clasificacion_saltos"]).most_common()),
                  "serie_termina_antes_de_la_salida": sum(1 for f in g if f.get("serie_termina_antes_de_la_salida")),
                  "con_salto_en_tenencia": sum(1 for f in g if f.get("saltos_en_tenencia")),
                  "con_evento_corporativo_en_tenencia": sum(1 for f in g if f.get("eventos_en_tenencia")),
                  "por_revision": dict(Counter(f["revision"] for f in g).most_common())}
    (OUT / "resumen_saltos_y_eventos.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


def resumen(f):
    if f.get("depende_de_salto") is True:
        if any(c.startswith("split no registrado") for c in f["clasificacion_saltos"]):
            return "señal creada por un split no registrado"
        if all(c.startswith("movimiento real") for c in f["clasificacion_saltos"]):
            return "señal depende de una caída real verificada"
        return "señal depende de un salto no verificable"
    if f.get("serie_termina_antes_de_la_salida"):
        return "la serie termina antes de la salida (salida forzada en F2.4)"
    if f.get("eventos_en_tenencia"):
        return "evento corporativo durante la tenencia"
    if f.get("saltos_en_tenencia"):
        return "salto sin split durante la tenencia"
    return "sin incidencias"


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
