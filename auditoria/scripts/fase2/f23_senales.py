"""F2.3, paso 3: motor de señales (módulos 7 a 9) y comparación ficha a ficha con el original.

1. Modo original: las fichas v1 con prices.pkl y meta.json deben reproducir cada campo de puntuadas.json (estado,
   precio, liquidez, capitalización, float, persecución, distancia al máximo, potencial y zona). Si una sola ficha
   difiere, el script se detiene.
2. Puente paso a paso desde Stonks Original hasta Stonks Reconstruido principal, cambiando una sola cosa en cada paso:
     P1 original (prices.pkl, acciones de Yahoo, persecución con precio ajustado, float actual, analistas)
     P2 precios e identidad de F2.2 (serie del CIK verificada; dudosas, sin precio y truncadas quedan pendientes)
     P3 capitalización con acciones XBRL publicadas antes del mail por precio nominal
     P4 persecución y divisa local con precio nominal
     P5 sin filtro de float (D9)
     P6 fichas de v3 con clases resueltas en lugar de v1 (D2, F2.1 y F2.2)
     P7 señal sin filtro de analistas (D6) = Stonks Reconstruido principal
   Cada ficha queda explicada por el primer paso (y todos los pasos) en que cambia su estado o su señal.
3. Señales de Stonks Reconstruido con trazabilidad completa: estado, primer motivo y todos los motivos, alertas, datos
   usados con su fecha, día de entrada, filtro IWM con y sin confirmación y si el valor cotiza el día de entrada.

No ejecuta cartera ni backtest: no calcula rentabilidades. Uso:
    python3 -I f23_senales.py <carpeta privada de F2.2 (con series/)> <carpeta privada nueva de F2.3>
Escribe en auditoria/fase2/f23/senales/ solo estados, motivos, fechas y fuentes. Las métricas derivadas de los precios
de Yahoo (capitalización, liquidez, persecución, distancia al máximo y potencial) van a la carpeta privada.
"""
import csv
import gzip
import io
import json
import pickle
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor import senales as S  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402
from motor.xbrl import XBRL  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

ORIG = REPO / "backtest" / "out"
F21 = PER.salida("f21")
F22 = PER.salida("f22")
F23 = PER.salida("f23")
OUT = F23 / "senales"
DATOS = REPO / "auditoria" / "datos_fase1"
COMPARA = PER.P["compara_con_original"]   # sin original (prices.pkl, puntuadas) fuera del periodo de desarrollo

PASOS = [
    ("P1", "Stonks Original", dict(S.CONFIG_ORIGINAL), "v1", "con"),
    ("P2", "precios e identidad de F2.2", {"precios": "f22", "acciones": "yahoo", "persecucion": "ajustada", "float": "actual"}, "v1", "con"),
    ("P3", "capitalización XBRL point-in-time", {"precios": "f22", "acciones": "xbrl", "persecucion": "ajustada", "float": "actual"}, "v1", "con"),
    ("P4", "persecución con precio nominal", {"precios": "f22", "acciones": "xbrl", "persecucion": "nominal", "float": "actual"}, "v1", "con"),
    ("P5", "sin filtro de float (D9)", dict(S.CONFIG_RECONSTRUIDO), "v1", "con"),
    ("P6", "fichas v3 con clases resueltas", dict(S.CONFIG_RECONSTRUIDO), "v3c", "con"),
    ("P7", "sin filtro de analistas (D6): Reconstruido principal", dict(S.CONFIG_RECONSTRUIDO), "v3c", "sin"),
]
METRICAS_PRIVADAS = ("market_cap_num", "dollar_volume", "chase_pct", "from_high", "upside")
CAMPOS_ORIG = ("price", "dollar_volume", "market_cap_num", "float_pct", "chase_pct", "importe_nd")


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    escribir_en(OUT / nombre, filas, campos)


def escribir_en(p, filas, campos):
    nombre = p.name
    if nombre.endswith(".gz"):
        with open(p, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
            t = io.TextIOWrapper(g, encoding="utf-8", newline="")
            _w(t, filas, campos)
            t.flush()
            t.detach()
    else:
        with open(p, "w", newline="", encoding="utf-8") as t:
            _w(t, filas, campos)


def _w(t, filas, campos):
    w = csv.DictWriter(t, fieldnames=campos, lineterminator="\n")
    w.writeheader()
    for f in filas:
        w.writerow({c: _fmt(f.get(c)) for c in campos})


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return ";".join(str(x) for x in v)
    return v


def ficha_entrada(r, estado):
    e = estado.get((r["mail"], r["ticker"]))
    cik = int(e["cik"]) if e and e["cik"].isdigit() else (int(r["ciks"].split(";")[0]) if r["ciks"] else None)
    return {"mail": r["mail"], "ticker": r["ticker"], "cik": cik, "precio_compra_ponderado": r["precio_compra_ponderado"],
            "total_value": r["total_value"], "ultima_presentacion": r["ultima_presentacion"],
            "max_aceptacion_utc": r["max_aceptacion_utc"]}


def clase_estado(o):
    if o is None:
        return "no está"
    return o["estado"] + (": " + o["motivo"] if o["estado"] != "ok" else "")


def senal(o, variante):
    if o is None:
        return False
    return o["senal_con_analistas"] if variante == "con" else o["senal_sin_analistas"]


def main(carpeta_series, privado):
    carpeta_series, privado = Path(carpeta_series), Path(privado)
    if (privado / "senales_reconstruido_v3c_completo.csv.gz").exists():
        sys.exit(f"{privado} ya tiene resultados: usa una carpeta nueva")
    estado = {(r["mail"], r["ticker"]): r for r in leer(F22 / "precios" / "fichas_estado_precios.csv.gz")}
    v1 = [r for r in leer(F23 / "fichas" / "fichas_v1_motor.csv.gz")]
    v3c = [r for r in leer(F23 / "fichas" / "fichas_v3c_motor.csv.gz") if r["pasa"] == "True"]
    fichas = {"v1": [ficha_entrada(r, estado) for r in v1], "v3c": [ficha_entrada(r, estado) for r in v3c]}
    ciks = {f["cik"] for fs in fichas.values() for f in fs if f["cik"]}
    ctx = {"pkl": pickle.loads((ORIG / "prices.pkl").read_bytes()) if COMPARA else {},
           "meta": json.loads((ORIG / "meta.json").read_text()) if COMPARA else {},
           "estado_f22": estado, "serie_f22": AlmacenF22(carpeta_series / "series", F22 / "precios" / "registro_splits.csv.gz"),
           "xbrl": XBRL(PER.datos("xbrl") / "xbrl" / "hechos.csv.gz", PER.datos("presentaciones") / "edgar" / "presentaciones.csv.gz",
                        ciks)}
    if not COMPARA:
        return principal(fichas, estado, ctx, privado)

    # 1. modo original frente a puntuadas.json
    punt = {(o["mail_date"], o["ticker"]): o for o in json.loads((ORIG / "puntuadas.json").read_text())}
    res = {}
    por_paso = {}
    for paso, nombre, cfg, version, _ in PASOS:
        if paso == "P7":
            por_paso[paso] = por_paso["P6"]
            continue
        por_paso[paso] = {(f["mail"], f["ticker"]): S.evaluar(f, cfg, ctx) for f in fichas[version]}
    difs = []
    for k, p in punt.items():
        o = por_paso["P1"][k]
        campos = []
        if S.texto_original(o) != p["status"]:
            campos.append("estado")
        elif p["status"] != "sin precios":
            campos += [c for c in CAMPOS_ORIG if o.get(c) != p.get(c)]
            if p["status"] == "ok":
                campos += [c for c in ("from_high", "upside") if o.get(c) != p.get(c)]
                if o["senal_con_analistas"] != p.get("zona_rebote"):
                    campos.append("zona_rebote")
        if campos:
            difs.append((k, campos))
    assert not difs, difs[:10]
    res["modo_original"] = {"fichas": len(punt), "fichas_identicas_a_puntuadas": len(punt) - len(difs),
                            "campos_comparados": list(CAMPOS_ORIG) + ["estado", "from_high", "upside", "zona_rebote"],
                            "senales_zona_original": sum(1 for p in punt.values() if p["status"] == "ok" and p.get("zona_rebote"))}

    # 2. puente por ficha
    causa_v3 = {(r["mail"], r["ticker"]): r for r in leer(F21 / "fichas_por_version.csv.gz")}
    claves = sorted(set(por_paso["P1"]) | set(por_paso["P6"]))
    puente, cuenta = [], Counter()
    for k in claves:
        fila = {"mail": k[0], "ticker": k[1], "en_v1": k in por_paso["P1"], "en_v3c": k in por_paso["P6"]}
        pasos_cambio = []
        prev = None
        for paso, nombre, cfg, version, var in PASOS:
            o = por_paso[paso].get(k)
            est, sen = clase_estado(o), senal(o, var)
            fila[f"{paso}_estado"] = est
            fila[f"{paso}_senal"] = sen
            if prev is not None and (est, sen) != prev:
                pasos_cambio.append(paso)
            prev = (est, sen)
        fila["pasos_que_cambian"] = pasos_cambio
        fila["primer_paso_que_cambia"] = pasos_cambio[0] if pasos_cambio else ""
        sen_cambia = [p for p in ("P2", "P3", "P4", "P5", "P6", "P7")
                      if fila[f"{p}_senal"] != fila[f"P{int(p[1]) - 1}_senal"]]
        fila["pasos_que_cambian_la_senal"] = sen_cambia
        fila["explicacion"] = explicar(fila, k, por_paso, causa_v3.get(k, {}))
        o1, o7 = por_paso["P1"].get(k), por_paso["P6"].get(k)
        fila["senal_original"] = fila["P1_senal"]
        fila["senal_reconstruido_principal"] = fila["P7_senal"]
        fila["senal_reconstruido_con_analistas"] = fila["P6_senal"]
        fila["estado_identidad_F22"] = (o7 or o1 or {}).get("estado_identidad_F22", estado.get(k, {}).get("estado_precios_F22", ""))
        puente.append(fila)
        cuenta[(fila["senal_original"], fila["senal_reconstruido_principal"])] += 1
    campos = ["mail", "ticker", "en_v1", "en_v3c"] + [f"{p[0]}_{x}" for p in PASOS for x in ("estado", "senal")] + [
        "pasos_que_cambian", "primer_paso_que_cambia", "pasos_que_cambian_la_senal", "senal_original",
        "senal_reconstruido_con_analistas", "senal_reconstruido_principal", "estado_identidad_F22", "explicacion"]
    escribir("puente_por_ficha.csv.gz", puente, campos)
    resumen_puente = []
    for i, (paso, nombre, cfg, version, var) in enumerate(PASOS):
        d = por_paso[paso]
        senales = sum(1 for o in d.values() if senal(o, var))
        c = Counter(o["estado"] for o in d.values())
        entra = sale = 0
        if i:
            for f in puente:
                a, b = f[f"{PASOS[i - 1][0]}_senal"], f[f"{paso}_senal"]
                entra += (not a) and b
                sale += a and not b
        resumen_puente.append({"paso": paso, "cambio": nombre, "version_fichas": version,
                               "variante_senal": "con analistas" if var == "con" else "sin analistas",
                               "fichas": len(d), "ok": c["ok"], "descartadas": c["descartada"], "pendientes": c["pendiente"],
                               "senales": senales, "senales_que_entran": entra, "senales_que_salen": sale})
    escribir("resumen_puente.csv", resumen_puente, list(resumen_puente[0].keys()))
    res["puente"] = resumen_puente
    res["original_frente_a_reconstruido_principal"] = {
        "senal en ambos": cuenta[(True, True)], "solo en el original": cuenta[(True, False)],
        "solo en reconstruido": cuenta[(False, True)], "en ninguno": cuenta[(False, False)]}
    res["explicaciones_senal_original_que_sale"] = dict(Counter(
        f["explicacion"].split(" | ")[0] for f in puente if f["senal_original"] and not f["senal_reconstruido_principal"]).most_common())

    # 3. señales de Stonks Reconstruido con trazabilidad
    filas, campos, filtro = trazabilidad(fichas, por_paso, ctx, privado)
    res["reconstruido"] = resumen_reconstruido(filas, por_paso, filtro)
    # 4. el modo original del filtro IWM frente al original (prices.pkl)
    res["modo_original_filtro"] = filtro_original_vs_pkl(ctx["pkl"], filtro)
    (OUT / "resumen_senales.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "puente"}, indent=1, ensure_ascii=False, default=str))
    for r in resumen_puente:
        print(r)


def principal(fichas, estado, ctx, privado):
    """Periodo sin original: solo Stonks Reconstruido (P6/P7 de desarrollo), con la misma configuración y trazabilidad."""
    cfg = dict(S.CONFIG_RECONSTRUIDO)
    por_paso = {"P6": {(f["mail"], f["ticker"]): S.evaluar(f, cfg, ctx) for f in fichas["v3c"]}}
    filas, campos, filtro = trazabilidad(fichas, por_paso, ctx, privado)
    res = {"periodo": PER.NOMBRE, "reconstruido": resumen_reconstruido(filas, por_paso, filtro)}
    (OUT / "resumen_senales.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


def trazabilidad(fichas, por_paso, ctx, privado):
    spy = ctx["serie_f22"]("SPY")
    iwm = ctx["serie_f22"]("IWM")
    filtro = FiltroIWM(iwm.fechas, iwm.close_tr)
    filas = []
    for f in fichas["v3c"]:
        k = (f["mail"], f["ticker"])
        o = por_paso["P6"][k]
        i = spy.antes(f["mail"])
        entrada = spy.fechas[i] if i < len(spy.fechas) else ""
        e3, d3 = filtro.tres_cierres(entrada) if entrada else (None, None)
        e1, d1 = filtro.sin_confirmacion(entrada) if entrada else (None, None)
        s = ctx["serie_f22"](o.get("simbolo_serie")) if o["estado"] == "ok" else None
        fila = dict(o)
        fila.update(cik=f["cik"], total_value=f["total_value"], ultima_presentacion=f["ultima_presentacion"],
                    max_aceptacion_utc=f["max_aceptacion_utc"], dia_entrada=entrada,
                    filtro_iwm_tres_cierres=e3, filtro_iwm_sin_confirmacion=e1, fecha_cierre_iwm_usado=d3 or d1 or "",
                    cotiza_dia_entrada=(s.cotiza(entrada) if s is not None and entrada else ""))
        sp = o["senal_sin_analistas"]
        fila["senal_principal"] = sp
        fila["estado_senal_principal"] = estado_senal(sp, o, e3, fila["cotiza_dia_entrada"])
        fila["estado_senal_con_analistas"] = estado_senal(o["senal_con_analistas"], o, e3, fila["cotiza_dia_entrada"],
                                                          analistas=True)
        fila["estado_senal_original_sin_confirmacion"] = estado_senal(o["senal_con_analistas"], o, e1, fila["cotiza_dia_entrada"],
                                                                      analistas=True)
        filas.append(fila)
    campos = ["mail", "ticker", "cik", "total_value", "estado", "motivo", "motivos", "alertas", "detalle",
              "estado_identidad_F22", "simbolo_serie", "fuente_precios", "fecha_ultimo_cierre", "precio_compra_ponderado",
              "market_cap_num", "fuente_acciones", "acciones_xbrl", "acciones_n_clases", "xbrl_fin", "xbrl_accn",
              "xbrl_aceptacion_utc", "xbrl_disponible_desde", "xbrl_sin_dato", "dollar_volume", "chase_pct", "importe_nd",
              "from_high", "upside", "n_objetivos", "fecha_ultimo_objetivo", "motivo_analistas", "ultima_presentacion",
              "max_aceptacion_utc", "dia_entrada", "fecha_cierre_iwm_usado", "filtro_iwm_tres_cierres",
              "filtro_iwm_sin_confirmacion", "cotiza_dia_entrada", "senal_principal", "estado_senal_principal",
              "senal_con_analistas", "estado_senal_con_analistas", "estado_senal_original_sin_confirmacion"]
    # salida privada: con las métricas derivadas de Yahoo (capitalización, liquidez, persecución, distancia al máximo,
    # potencial), que permitirían reconstruir precios; la pública solo lleva estados, motivos, fechas y fuentes
    privado.mkdir(parents=True, exist_ok=True)
    escribir_en(privado / "senales_reconstruido_v3c_completo.csv.gz", filas, campos)
    escribir("senales_reconstruido_v3c.csv.gz", filas, [c for c in campos if c not in METRICAS_PRIVADAS])
    return filas, campos, filtro


def resumen_reconstruido(filas, por_paso, filtro):
    return {
        "fichas": len(filas),
        "por_estado": dict(sorted(Counter(clase_estado(o) for o in por_paso["P6"].values()).items())),
        "senales_principal_sin_analistas": sum(1 for f in filas if f["senal_principal"]),
        "senales_con_analistas": sum(1 for f in filas if f["senal_con_analistas"]),
        "estado_senal_principal": dict(sorted(Counter(f["estado_senal_principal"] for f in filas if f["senal_principal"]).items())),
        "estado_senal_con_analistas": dict(sorted(Counter(f["estado_senal_con_analistas"] for f in filas if f["senal_con_analistas"]).items())),
        "alertas": dict(sorted(Counter(a for f in filas for a in f["alertas"]).items())),
        CLAVE_CAMBIOS: {"tres_cierres": filtro.cambios(PER.CAL_INI, PER.CAL_FIN),
                         "sin_confirmacion": filtro.cambios(PER.CAL_INI, PER.CAL_FIN, "sin")},
    }


CLAVE_CAMBIOS = ("cambios_filtro_iwm_oct2021_sep2026" if PER.ES_DESARROLLO
                 else f"cambios_filtro_iwm_{PER.CAL_INI}_{PER.CAL_FIN}")


def estado_senal(es, o, filtro, cotiza, analistas=False):
    if not es:
        if o["estado"] != "ok":
            return "sin señal: " + o["motivo"]
        return "sin señal: " + (o.get("motivo_analistas") or o["motivo"] if analistas else o["motivo"])
    if filtro is None:
        return "señal: filtro IWM sin dato"
    if not filtro:
        return "señal: MARKET_FILTER_OFF"
    if cotiza is False:
        return "señal: NO_TRADE_ON_ENTRY_DAY"
    return "señal: ejecutable"


def explicar(fila, k, por_paso, cv3):
    """Texto con el primer paso que cambia y su motivo concreto."""
    out = []
    for p in fila["pasos_que_cambian"]:
        i = int(p[1])
        a = por_paso[f"P{i - 1}"].get(k) if i > 1 else None
        b = por_paso[p].get(k)
        if p == "P2":
            if b and b.get("estado_identidad_F22", "").startswith("recuperada"):
                t = f"P2: serie recuperada con otro símbolo del mismo CIK ({b.get('simbolo_serie')})"
            elif b and b["estado"] == "pendiente":
                t = f"P2: {b['motivo']} ({b.get('estado_identidad_F22', '')})"
            elif a and a["estado"] != "ok" and a["motivo"] in ("MISSING_HISTORICAL_PRICE", "SHORT_HISTORY"):
                t = f"P2: el original no tenía precios; F2.2 sí ({b['estado'] if b else ''})"
            else:
                t = f"P2: misma identidad, datos de F2.2 distintos de prices.pkl ({clase_estado(a)} -> {clase_estado(b)})"
        elif p == "P6":
            if not fila["en_v3c"]:
                t = "P6: la ficha no pasa en v3c (" + (cv3.get("causa_cambio_v3") or "deduplicación o clase") + ")"
            elif not fila["en_v1"]:
                t = "P6: ficha nueva en v3c (" + (cv3.get("causa_cambio_v3") or "clase resuelta en F2.2") + ")"
            else:
                t = f"P6: importe o precio del insider distinto en v3c ({clase_estado(a)} -> {clase_estado(b)})"
        elif p == "P7":
            t = "P7: sin filtro de analistas (D6)"
        else:
            nombre = {"P3": "capitalización XBRL", "P4": "persecución nominal", "P5": "sin float (D9)"}[p]
            t = f"{p}: {nombre} ({clase_estado(a)} -> {clase_estado(b)})"
        out.append(t)
    return " | ".join(out)


def filtro_original_vs_pkl(P, filtro):
    """Comprueba que el filtro sin confirmación con IWM de F2.2 coincide con el iwm200 del original (prices.pkl)."""
    import numpy as np
    iw = P["IWM"]["Adj Close"]
    up = (iw > iw.rolling(200).mean())
    spy = P["SPY"]
    cal = spy.index[(spy.index >= "2021-10-01") & (spy.index <= "2026-09-30")]
    upc = up.reindex(cal).to_numpy()
    dif = []
    for i, d in enumerate(cal):
        orig = bool(upc[max(i - 1, 0)])
        nuevo, _ = filtro.sin_confirmacion(f"{d:%Y-%m-%d}")
        if i == 0:
            continue  # el original usa el estado del mismo día en la primera sesión (ver informe)
        if nuevo is None or bool(nuevo) != orig:
            dif.append(f"{d:%Y-%m-%d}")
    return {"sesiones": len(cal) - 1, "sesiones_distintas": len(dif), "ejemplos": dif[:10],
            "primera_sesion_usa_el_mismo_dia": f"{cal[0]:%Y-%m-%d}", "nota": "np" if np else ""}


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
