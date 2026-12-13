"""F2.4: motor de cartera USD, ejecución simulada y contabilidad (módulos 10 a 12), puente y sensibilidades.

1. Modo original (Stonks Original): las señales zona del motor de F2.3 en modo original (orden de fichas de
   original_v1, comprobado contra candidatas.json), caché prices.pkl y filtro iwm200 sin confirmación. Debe repetir
   las 557 operaciones de E0001 campo a campo y la curva diaria exacta (D16, sin tolerancia).
2. Puente B0-B11: cada paso cambia una sola regla de motor/cartera.py o de datos y señales; se explica el efecto.
3. Stonks Reconstruido principal (B11): señales sin analistas de F2.3, filtro IWM con 3 cierres, series de F2.2 en
   precio nominal, entradas en apertura con el patrimonio de ayer, salidas al cierre, reserva con órdenes en SPY/BIL,
   acciones enteras, 0,1 % en todas las órdenes, dividendos como efectivo 45 días después de la fecha ex.
4. Análisis con analistas (separado, no se usa para elegir) y Stonks Sensibilidad.
5. Conciliación al céntimo: diario de efectivo frente al efectivo de cada día, patrimonio frente a sus componentes y
   revaloración independiente de las posiciones a partir de las operaciones.

No calcula rentabilidades anualizadas, comparadores ni veredictos (F2.6). El periodo sellado (mails oct 2017 - sep 2021)
no se lee: todo empieza el 01/10/2021.

Uso: python3 -I f24_cartera.py <carpeta privada F2.2> <carpeta privada nueva F2.4>
Públicas: auditoria/fase2/f24/ (importes, fechas y motivos; sin precios ni número de acciones).
Privadas: operaciones con precio y acciones de cada escenario.
"""
import csv
import gzip
import io
import json
import math
import pickle
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor import cartera as K  # noqa: E402
from motor.datos_sec import FormulariosSEC  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.original_v1 import fichas_originales  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402
from motor.senales import ysym  # noqa: E402

ORIG = REPO / "backtest" / "out"
F22 = REPO / "auditoria" / "fase2" / "f22"
F23 = REPO / "auditoria" / "fase2" / "f23"
OUT = REPO / "auditoria" / "fase2" / "f24"
E0001 = REPO / "auditoria" / "runs" / "E0001_original"
CAP = 10_000.0
VERIFICADA = ("válida con el símbolo declarado", "recuperada con otro símbolo del mismo CIK")


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _fmt(v):
    if isinstance(v, (bool, np.bool_)):
        return str(bool(v))
    if isinstance(v, (float, np.floating)):
        return repr(float(v))
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return "" if v is None else str(v)


def escribir(p, filas, campos):
    p.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(campos)
    for f in filas:
        w.writerow([_fmt(f.get(c)) for c in campos])
    data = buf.getvalue().encode("utf-8")
    if str(p).endswith(".gz"):
        with open(p, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as g:
            g.write(data)
    else:
        p.write_bytes(data)


def cents(x):
    return int(round(float(x) * 100))


# ------------------------------------------------------------------ señales
def senales_originales():
    """Señales zona de Stonks Original en el orden de las fichas de original_v1 (el de candidatas.json)."""
    o = fichas_originales(FormulariosSEC("S0001"))
    orden = [(g["mail_date"], g["ticker"]) for g in o["fichas"]]
    cand = [(g["mail_date"], g["ticker"]) for g in json.loads((ORIG / "candidatas.json").read_text())]
    assert orden == cand, "el orden de las fichas de original_v1 no es el de candidatas.json"
    p1 = {(r["mail"], r["ticker"]): r["P1_senal"] == "True" for r in leer(F23 / "senales" / "puente_por_ficha.csv.gz")}
    claves = [k for k in sorted(orden, key=lambda k: k[0]) if p1.get(k)]  # orden estable por mail, como afinar
    return claves, {"fichas_v1": len(orden), "orden_igual_a_candidatas": True, "senales_zona_P1": len(claves)}


def preparar_pkl(claves, D):
    sen, omit = [], []
    for mail, tk in claves:
        s = {"clave": (mail, tk), "simbolo": ysym(tk), "cik": "", "mail": mail}
        m = D.preparar_senal(s)
        if m:
            omit.append({"clave": s["clave"], "fecha": "", "motivo": m})
            continue
        sen.append(s)
    return sen, omit


def preparar_f22(claves_o_filas, CAL, estado_f22=None):
    """Señales para los datos de F2.2: de las claves originales (con la identidad de F2.2) o de filas de F2.3."""
    sen, omit = [], []
    for x in claves_o_filas:
        if estado_f22 is not None:  # claves del original
            mail, tk = x
            e = estado_f22.get(x, {})
            g = e.get("estado_precios_F22", "")
            if g not in VERIFICADA:
                omit.append({"clave": x, "fecha": "", "motivo": "SIN_SERIE_VERIFICADA_F22: " + (g or "sin estado")})
                continue
            simbolo, cik, dia = e["simbolo_serie_F22"], e["cik"], mail
        else:
            mail, tk = x["mail"], x["ticker"]
            simbolo, cik, dia = x["simbolo_serie"], x["cik"], x["dia_entrada"]
        i = bisect_left(CAL, dia)
        if i >= len(CAL):
            omit.append({"clave": (mail, tk), "fecha": "", "motivo": "ENTRY_AFTER_WINDOW"})
            continue
        sen.append({"clave": (mail, tk), "simbolo": simbolo, "cik": cik, "mail": mail, "i0": i})
    return sen, omit


# ------------------------------------------------------------------ resultados
def filas_operaciones(res, cfg, info):
    out = []
    for p in sorted(res["operaciones"], key=lambda p: (p["entrada"], p["id"])):
        div = p.get("dividendos", 0.0)
        frac = p.get("efectivo_fracciones", 0.0)
        abierta = p["motivo_salida"] == "OPEN_AT_END"
        neto = p["valor_salida"] + div + frac
        pnl = neto - p["importe"]
        mail, tk = p["s"]["clave"]
        x = info.get((mail, tk), {})
        out.append({
            "id": p["id"], "mail": mail, "ticker": tk, "cik": p["s"].get("cik", ""), "simbolo_serie": p["s"]["simbolo"],
            "entrada": p["entrada"], "salida": p["salida"], "sesiones": p["sesiones"], "motivo_salida": p["motivo_salida"],
            "abierta_al_final": abierta, "importe_compra_con_comision": p["importe"], "comision_entrada": p["comision_entrada"],
            "valor_salida_neto": p["valor_salida"], "comision_salida": p["comision_salida"],
            "dividendos_devengados": div, "efectivo_por_fracciones": frac, "resultado_usd": pnl,
            "resultado_pct": pnl / p["importe"] if p["importe"] else None, "splits": ";".join(p.get("splits", [])),
            "estado_capitalizacion_xbrl": x.get("estado_capitalizacion_xbrl", ""), "revision_saltos_y_eventos": x.get("revision", ""),
            # privadas
            "precio_entrada": p["precio_entrada"] if cfg["datos"] == "f22" else p["s"]["entry"],
            "acciones_entrada": p.get("sh_entrada", p["sh"]), "acciones_salida": p["sh"],
            "precio_salida": p.get("precio_salida", (p["last"] if cfg["datos"] == "f22" else p["last"] * p["s"]["entry"])),
        })
    return out


CAMPOS_OP_PUB = ["id", "mail", "ticker", "cik", "simbolo_serie", "entrada", "salida", "sesiones", "motivo_salida",
                 "abierta_al_final", "importe_compra_con_comision", "comision_entrada", "valor_salida_neto",
                 "comision_salida", "dividendos_devengados", "efectivo_por_fracciones", "resultado_usd", "resultado_pct",
                 "splits", "estado_capitalizacion_xbrl", "revision_saltos_y_eventos"]
CAMPOS_OP_PRIV = CAMPOS_OP_PUB + ["precio_entrada", "acciones_entrada", "acciones_salida", "precio_salida"]
CAMPOS_DIA = ["fecha", "patrimonio", "efectivo", "posiciones", "reserva", "dividendos_pendientes", "n_posiciones",
              "filtro", "activo_reserva", "comisiones_dia", "dividendos_cobrados_dia"]


def desglose(ops):
    """Operaciones y resultado por estado de capitalización, revisión de saltos y eventos, año de entrada y motivo."""
    out = {}
    for nombre, f in (("por_estado_capitalizacion_xbrl", lambda o: o["estado_capitalizacion_xbrl"].split(" (")[0] or "ficha fuera de v3c"),
                      ("por_revision_saltos_y_eventos", lambda o: o["revision_saltos_y_eventos"] or "sin revisión"),
                      ("por_anio_entrada", lambda o: o["entrada"][:4]), ("por_motivo_salida", lambda o: o["motivo_salida"])):
        g = defaultdict(lambda: [0, 0.0, 0.0, 0])
        for o in ops:
            x = g[f(o)]
            x[0] += 1
            x[1] += float(o["resultado_usd"])
            x[2] += float(o["importe_compra_con_comision"])
            x[3] += int(float(o["resultado_usd"]) > 0)
        out[nombre] = {k: {"operaciones": v[0], "resultado_usd": round(v[1], 2), "importe_usd": round(v[2], 2),
                           "resultado_sobre_importe": round(v[1] / v[2], 6) if v[2] else None, "positivas": v[3]}
                       for k, v in sorted(g.items())}
    return out


def resumen(res, n_senales, omit_previas):
    ops = res["operaciones"]
    dias = res["dias"]
    flujo = defaultdict(float)
    for f in res["flujo"]:
        flujo[f[1]] += f[2]
    mot = Counter(o["motivo"] for o in res["omitidas"]) + Counter(o["motivo"].split(":")[0] for o in omit_previas)
    r = {
        "senales_entrada": n_senales + len(omit_previas), "senales_al_simulador": n_senales,
        "operaciones": len(ops), "abiertas_al_final": sum(1 for p in ops if p["motivo_salida"] == "OPEN_AT_END"),
        "salidas_por_motivo": dict(sorted(Counter(p["motivo_salida"] for p in ops).items())),
        "no_ejecutadas_por_motivo": dict(sorted(mot.items())),
        "patrimonio_final_usd": round(float(dias[-1]["patrimonio"]), 2), "efectivo_final_usd": round(float(res["efectivo_final"]), 2),
        "posiciones_final_usd": round(float(dias[-1]["posiciones"]), 2), "reserva_final_usd": round(float(dias[-1]["reserva"]), 2),
        "dividendos_pendientes_final_usd": round(float(dias[-1]["dividendos_pendientes"]), 2),
        "comisiones_totales_usd": round(sum(float(d["comisiones_dia"]) for d in dias), 2),
        "comisiones_reserva_usd": round(-sum(f[2] for f in res["flujo"] if f[1] == "comisión" and f[3] in ("SPY", "BIL")), 2),
        "ordenes_reserva": sum(1 for f in res["flujo"] if f[1] == "comisión" and f[3] in ("SPY", "BIL")),
        "dividendos_cobrados_usd": round(flujo.get("dividendo", 0.0), 2),
        "rendimiento_reserva_continua_usd": round(flujo.get("rendimiento reserva", 0.0), 2),
        "efectivo_por_fracciones_usd": round(flujo.get("efectivo por fracción", 0.0), 2),
        "resultado_operaciones_usd": round(sum(p["valor_salida"] + p.get("dividendos", 0.0) + p.get("efectivo_fracciones", 0.0)
                                               - p["importe"] for p in ops), 2),
        "comisiones_operaciones_usd": round(sum(p["comision_entrada"] + p["comision_salida"] for p in ops), 2),
        "max_posiciones_simultaneas": max(d["n_posiciones"] for d in dias),
        "efectivo_medio_usd": round(sum(float(d["efectivo"]) for d in dias) / len(dias), 2),
        "reserva_media_usd": round(sum(float(d["reserva"]) for d in dias) / len(dias), 2),
        "posiciones_medias_usd": round(sum(float(d["posiciones"]) for d in dias) / len(dias), 2),
        "patrimonio_minimo_usd": round(min(float(d["patrimonio"]) for d in dias), 2),
        "fecha_patrimonio_minimo": min(dias, key=lambda d: float(d["patrimonio"]))["fecha"],
    }
    # el resto del resultado es la reserva (rendimiento del efectivo aparcado menos sus comisiones) y el efectivo
    # por fracciones de la reserva
    r["resultado_reserva_y_efectivo_usd"] = round(r["patrimonio_final_usd"] - CAP - r["resultado_operaciones_usd"], 2)
    return r


def conciliar(res, datos, cfg):
    """Conciliación al céntimo del modo corregido (redondeo activo)."""
    dias, flujo = res["dias"], res["flujo"]
    por_dia = defaultdict(int)
    for f in flujo:
        por_dia[f[0]] += cents(f[2])
    acum, dif_efectivo, dif_componentes = cents(CAP), [], []
    for d in dias:
        acum += por_dia.get(d["fecha"], 0)
        if acum != cents(d["efectivo"]):
            dif_efectivo.append(d["fecha"])
        comp = cents(d["efectivo"]) + cents(d["posiciones"]) + cents(d["reserva"]) + cents(d["dividendos_pendientes"])
        if comp != cents(d["patrimonio"]):
            dif_componentes.append(d["fecha"])
    # revaloración independiente de las posiciones con las operaciones (acciones de entrada, splits y cierres)
    fechas = datos.fechas
    reval = np.zeros(len(fechas), dtype=np.int64)
    for p in res["operaciones"]:
        s = datos.serie(p["s"]["simbolo"])
        sh = p["sh_entrada"]
        fin = fechas.index(p["salida"]) if p["salida"] else len(fechas)
        last = p["precio_entrada"]
        for i in range(p["i0"], len(fechas)):
            if i in s["splits"] and i > p["i0"]:
                r = s["splits"][i]
                sh = sh * r
                last = last / r
                if cfg["acciones"] == "enteras":
                    sh = float(math.floor(sh + 1e-9))
            c = s["close"][i]
            if not np.isnan(c):
                last = c
            if i >= fin:
                break
            reval[i] += cents(round(sh * last, 2))
        if p["salida"] == "" and abs(sh - p["sh"]) > 1e-9:
            dif_componentes.append("acciones " + p["id"])
    dif_reval = [d["fecha"] for i, d in enumerate(dias) if reval[i] != cents(d["posiciones"])]
    # cada operación: suma de sus movimientos de efectivo = resultado realizado
    mov = defaultdict(int)
    for f in flujo:
        mov[f[3]] += cents(f[2])
    pend = defaultdict(int)
    for x in res["pendientes_final"]:
        pend[x[2]] += cents(x[1])
    dif_op = []
    for p in res["operaciones"]:
        esperado = (cents(p["valor_salida"]) if p["salida"] else 0) - cents(p["importe"]) + cents(p["dividendos"]) \
            + cents(p.get("efectivo_fracciones", 0.0)) - pend.get(p["id"], 0)
        if mov.get(p["id"], 0) != esperado:
            dif_op.append(p["id"])
    tipos = Counter(f[1] for f in flujo)
    return {"sesiones": len(dias), "movimientos_de_efectivo": len(flujo), "movimientos_por_tipo": dict(sorted(tipos.items())),
            "sesiones_con_efectivo_distinto_del_diario": len(dif_efectivo), "primeras": dif_efectivo[:5],
            "sesiones_con_patrimonio_distinto_de_componentes": len(dif_componentes), "primeras_componentes": dif_componentes[:5],
            "sesiones_con_posiciones_distintas_de_la_revaloracion": len(dif_reval), "primeras_reval": dif_reval[:5],
            "operaciones_con_movimientos_distintos_de_su_resultado": len(dif_op), "primeras_op": dif_op[:5],
            "efectivo_negativo": sum(1 for d in dias if d["efectivo"] < 0)}


def comparar_e0001(res, D):
    ops = sorted(res["operaciones"], key=lambda p: (p["entrada"], p["id"]))
    ref = leer(E0001 / "operaciones.csv")
    ref = sorted(ref, key=lambda r: (r["entrada"], f"{r['mail']}|{r['ticker']}"))
    filas, dif = [], 0
    for a, r in zip(ops, ref):
        mail, tk = a["s"]["clave"]
        abierta = a["motivo_salida"] == "OPEN_AT_END"
        campos = {
            "ticker": tk == r["ticker"], "mail": mail == r["mail"], "entrada": a["entrada"] == r["entrada"],
            "importe": a["importe"] == float(r["importe"]), "salida": a["salida"] == r["salida"],
            "sesiones": a["sesiones"] == int(r["sesiones"]), "valor_salida": a["valor_salida"] == float(r["valor_salida"]),
            "abierta": abierta == (r["abierta"] == "True")}
        ok = all(campos.values())
        dif += not ok
        filas.append({"mail": r["mail"], "ticker": r["ticker"], "entrada": r["entrada"], "salida": r["salida"],
                      "identica": ok, "campos_distintos": ";".join(k for k, v in campos.items() if not v)})
    curva = leer(E0001 / "curva_diaria.csv")
    dcurva = [i for i, (x, c) in enumerate(zip(res["dias"], curva))
              if float(x["patrimonio"]) != float(c["patrimonio_usd"]) or float(x["efectivo"]) != float(c["efectivo_usd"])
              or x["n_posiciones"] != int(c["n_posiciones"])]
    return filas, {"operaciones_motor": len(ops), "operaciones_E0001": len(ref), "operaciones_identicas": len(ops) - dif if len(ops) == len(ref) else 0,
                   "campos_comparados": ["ticker", "mail", "entrada", "importe", "salida", "sesiones", "valor_salida", "abierta"],
                   "comparacion": "igualdad exacta de números de coma flotante, sin tolerancia",
                   "sesiones_curva": len(res["dias"]), "sesiones_E0001": len(curva),
                   "sesiones_con_patrimonio_efectivo_o_posiciones_distintos": len(dcurva),
                   "patrimonio_final_motor": float(res["dias"][-1]["patrimonio"]),
                   "patrimonio_final_E0001": float(curva[-1]["patrimonio_usd"])}


def comparar_puente(pasos, resultados):
    """Operación a operación entre pasos consecutivos: comunes, solo en el anterior, solo en el nuevo y su resultado."""
    filas, det = [], []
    for a in range(1, len(pasos)):
        def tabla(res):
            t = {}
            for p in res["operaciones"]:
                neto = p["valor_salida"] + p.get("dividendos", 0.0) + p.get("efectivo_fracciones", 0.0)
                t[p["id"]] = (p["entrada"], p["salida"], neto - p["importe"], p["importe"])
            return t
        A, B = tabla(resultados[a - 1]), tabla(resultados[a])
        comunes = sorted(set(A) & set(B))
        mismas_fechas = sum(1 for k in comunes if A[k][:2] == B[k][:2])
        x = {"desde": pasos[a - 1]["paso"], "hasta": pasos[a]["paso"],
             "operaciones_comunes": len(comunes), "comunes_con_mismas_fechas": mismas_fechas,
             "solo_en_anterior": len(set(A) - set(B)), "solo_en_nuevo": len(set(B) - set(A)),
             "resultado_comunes_anterior_usd": round(sum(A[k][2] for k in comunes), 2),
             "resultado_comunes_nuevo_usd": round(sum(B[k][2] for k in comunes), 2),
             "comunes_efecto_tamano_usd": round(sum((B[k][3] - A[k][3]) * A[k][2] / A[k][3] for k in comunes), 2),
             "comunes_efecto_rentabilidad_usd": round(sum(B[k][3] * (B[k][2] / B[k][3] - A[k][2] / A[k][3]) for k in comunes), 2),
             "resultado_solo_anterior_usd": round(sum(v[2] for k, v in A.items() if k not in B), 2),
             "resultado_solo_nuevo_usd": round(sum(v[2] for k, v in B.items() if k not in A), 2),
             "importe_medio_comunes_anterior_usd": round(sum(A[k][3] for k in comunes) / max(len(comunes), 1), 2),
             "importe_medio_comunes_nuevo_usd": round(sum(B[k][3] for k in comunes) / max(len(comunes), 1), 2),
             "resultado_pct_medio_comunes_anterior": sum(A[k][2] / A[k][3] for k in comunes) / max(len(comunes), 1),
             "resultado_pct_medio_comunes_nuevo": sum(B[k][2] / B[k][3] for k in comunes) / max(len(comunes), 1),
             "variacion_patrimonio_final_usd": round(pasos[a]["patrimonio_final_usd"] - pasos[a - 1]["patrimonio_final_usd"], 2),
             "variacion_resultado_operaciones_usd": round(pasos[a]["resultado_operaciones_usd"] - pasos[a - 1]["resultado_operaciones_usd"], 2),
             "variacion_resultado_reserva_y_efectivo_usd": round(pasos[a]["resultado_reserva_y_efectivo_usd"]
                                                                 - pasos[a - 1]["resultado_reserva_y_efectivo_usd"], 2)}
        pasos[a]["frente_al_paso_anterior"] = x
        filas.append(x)
        for k in sorted(set(A) | set(B)):
            a_, b_ = A.get(k), B.get(k)
            det.append({"desde": x["desde"], "hasta": x["hasta"], "id": k,
                        "estado": "ambos" if a_ and b_ else ("solo en anterior" if a_ else "solo en nuevo"),
                        "entrada_anterior": a_[0] if a_ else "", "salida_anterior": a_[1] if a_ else "",
                        "entrada_nuevo": b_[0] if b_ else "", "salida_nuevo": b_[1] if b_ else "",
                        "importe_anterior": round(a_[3], 2) if a_ else "", "importe_nuevo": round(b_[3], 2) if b_ else "",
                        "resultado_anterior_usd": round(a_[2], 2) if a_ else "", "resultado_nuevo_usd": round(b_[2], 2) if b_ else "",
                        "resultado_pct_anterior": a_[2] / a_[3] if a_ else "", "resultado_pct_nuevo": b_[2] / b_[3] if b_ else ""})
    escribir(OUT / "puente" / "pasos_consecutivos.csv", filas, list(filas[0].keys()))
    escribir(OUT / "puente" / "operaciones_por_paso.csv.gz", det, list(det[0].keys()))


# ------------------------------------------------------------------ principal
def main(priv22, priv24):
    priv22, priv24 = Path(priv22), Path(priv24)
    if priv24.exists() and any(priv24.iterdir()):
        sys.exit(f"{priv24} ya tiene contenido: usa una carpeta nueva")
    priv24.mkdir(parents=True, exist_ok=True)
    resumen_total = {}

    # calendario y filtros
    P = pickle.loads((ORIG / "prices.pkl").read_bytes())
    spy = P["SPY"]
    CALts = spy.index[(spy.index >= "2021-10-01") & (spy.index <= "2026-09-30")]
    CAL = [f"{d:%Y-%m-%d}" for d in CALts]
    iw = P["IWM"]["Adj Close"]
    up = (iw > iw.rolling(200).mean()).reindex(CALts).to_numpy()
    est_orig = [bool(up[0])] + [bool(up[i - 1]) for i in range(1, len(CAL))]
    alm = AlmacenF22(priv22 / "series", F22 / "precios" / "registro_splits.csv.gz")
    cal22 = [d for d in alm("SPY").fechas if CAL[0] <= d <= CAL[-1]]
    assert cal22 == CAL, "el calendario de SPY de F2.2 no coincide con el de prices.pkl"
    iwm = alm("IWM")
    FI = FiltroIWM(iwm.fechas, iwm.close_tr)
    est_3c = [FI.tres_cierres(d)[0] for d in CAL]
    est_sc = [FI.sin_confirmacion(d)[0] for d in CAL]
    assert all(e is not None for e in est_3c)
    resumen_total["calendario"] = {"sesiones": len(CAL), "primera": CAL[0], "ultima": CAL[-1],
                                   "filtro_original_igual_a_F22_sin_confirmacion": sum(a == b for a, b in zip(est_orig[1:], est_sc[1:])),
                                   "cambios_filtro_original": sum(est_orig[i] != est_orig[i - 1] for i in range(1, len(CAL))),
                                   "cambios_filtro_tres_cierres": sum(est_3c[i] != est_3c[i - 1] for i in range(1, len(CAL))),
                                   "sesiones_compras_permitidas_original": sum(est_orig), "sesiones_compras_permitidas_tres_cierres": sum(est_3c)}
    divs = defaultdict(list)
    for r in leer(priv22 / "registro_dividendos.csv.gz"):
        if CAL[0] <= r["fecha_ex"] <= CAL[-1]:
            divs[r["simbolo_yahoo"]].append((r["fecha_ex"], float(r["dividendo_nominal"])))
    D22 = K.DatosF22(alm, CAL, dict(divs))
    DP = K.DatosPKL(P, CALts)

    # señales
    claves_o, info_o = senales_originales()
    resumen_total["senales_originales"] = info_o
    estado_f22 = {(r["mail"], r["ticker"]): r for r in leer(F22 / "precios" / "fichas_estado_precios.csv.gz")}
    rev = {(r["mail"], r["ticker"]): r["revision"] for r in leer(F23 / "eventos" / "revision_saltos_y_eventos.csv")
           if r["origen"] == "Reconstruido principal"}
    filas23 = sorted(leer(F23 / "senales" / "senales_reconstruido_v3c.csv.gz"), key=lambda r: (r["dia_entrada"], r["mail"], r["ticker"]))
    info = {}
    for r in filas23:
        k = (r["mail"], r["ticker"])
        sin_cap = "MARKET_CAP_UNAVAILABLE" in r["alertas"]
        info[k] = {"estado_capitalizacion_xbrl": ("no verificable (" + r["xbrl_sin_dato"] + ")") if sin_cap else
                   ("inferior al umbral" if r["motivo"] == "MARKET_CAP_BELOW_THRESHOLD" else
                    ("verificada" if r["fuente_acciones"] else "no evaluada (la ficha no llegó al filtro)")),
                   "revision": rev.get(k, "")}
    principal = [r for r in filas23 if r["senal_principal"] == "True"]
    con_anal = [r for r in filas23 if r["senal_con_analistas"] == "True"]
    for r in principal + con_anal:  # el filtro que usa F2.3 y el de este motor deben coincidir
        i = bisect_left(CAL, r["dia_entrada"])
        if i < len(CAL):
            assert (r["filtro_iwm_tres_cierres"] == "True") == bool(est_3c[i]), (r["mail"], r["ticker"])
    estados_cap = Counter(info[(r["mail"], r["ticker"])]["estado_capitalizacion_xbrl"].split(" (")[0] for r in principal)
    estados_cap_fichas = Counter(info[(r["mail"], r["ticker"])]["estado_capitalizacion_xbrl"].split(" (")[0] for r in filas23
                                 if r["estado"] == "ok" or r["motivo"] == "MARKET_CAP_BELOW_THRESHOLD")
    resumen_total["senales_reconstruido"] = {
        "principal": len(principal), "con_analistas": len(con_anal),
        "principal_por_estado_capitalizacion": dict(sorted(estados_cap.items())),
        "fichas_con_capitalizacion_evaluada_por_estado": dict(sorted(estados_cap_fichas.items())),
        "principal_por_revision_saltos_y_eventos": dict(Counter(info[(r["mail"], r["ticker"])]["revision"] for r in principal).most_common())}

    # ---------------- B0: modo original frente a E0001
    sen_pkl, omit_pkl = preparar_pkl(claves_o, DP)
    r0 = K.simular(sen_pkl, DP, K.ORIGINAL, est_orig, CAP)
    filas_e, res_e = comparar_e0001(r0, DP)
    assert res_e["operaciones_identicas"] == 557 and res_e["sesiones_con_patrimonio_efectivo_o_posiciones_distintos"] == 0, res_e
    escribir(OUT / "original" / "reconciliacion_operaciones_E0001.csv", filas_e, list(filas_e[0].keys()))
    resumen_total["modo_original_vs_E0001"] = res_e

    # ---------------- puente
    cfg = dict(K.ORIGINAL)
    pasos, resultados = [], []

    def paso(cod, nombre, cambio, cfg, sen, omit, datos, estado, etiqueta, guardar=None):
        res = K.simular([dict(s) for s in sen], datos, cfg, estado, CAP)
        rs = resumen(res, len(sen), omit)
        rs.update(paso=cod, nombre=nombre, cambio=cambio, etiqueta=etiqueta, configuracion=dict(cfg))
        pasos.append(rs)
        resultados.append(res)
        if guardar:
            ops = filas_operaciones(res, cfg, info)
            rs["desglose_operaciones"] = desglose(ops)
            escribir(OUT / guardar / "operaciones.csv", ops, CAMPOS_OP_PUB)
            escribir(priv24 / guardar / "operaciones_completas.csv.gz", ops, CAMPOS_OP_PRIV)
            dias = [{**d, **{c: round(float(d[c]), 2) for c in ("patrimonio", "efectivo", "posiciones", "reserva",
                                                               "dividendos_pendientes", "comisiones_dia", "dividendos_cobrados_dia")}}
                    if cfg["redondeo"] else d for d in res["dias"]]
            escribir(OUT / guardar / "libro_diario.csv", dias, CAMPOS_DIA)
            om = [{"mail": o["clave"][0], "ticker": o["clave"][1], "fecha": o["fecha"], "motivo": o["motivo"]}
                  for o in sorted(omit + res["omitidas"], key=lambda o: (o["clave"], o["fecha"]))]
            escribir(OUT / guardar / "senales_no_ejecutadas.csv", om, ["mail", "ticker", "fecha", "motivo"])
            if cfg["datos"] == "f22":
                fl = [{"fecha": f[0], "tipo": f[1], "importe_usd": round(float(f[2]), 2), "referencia": f[3]} for f in res["flujo"]]
                escribir(OUT / guardar / "diario_efectivo.csv.gz", fl, ["fecha", "tipo", "importe_usd", "referencia"])
                rs["conciliacion"] = conciliar(res, datos, cfg)
        return res

    paso("B0", "Stonks Original (E0001)", "—", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Original", "original")
    cfg["dimensionado"] = "cierre_anterior"
    paso("B1", "tamaño con el patrimonio de ayer", "dimensionado = cierre_anterior", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Sensibilidad")
    cfg["ventas"] = "apertura_siguiente"
    paso("B2", "ventas al cierre disponibles en la apertura siguiente", "ventas = apertura_siguiente", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Sensibilidad")
    cfg["reserva"] = "continua_sin_intradia"
    paso("B3", "sin rendimiento intradía del efectivo gastado o recibido", "reserva = continua_sin_intradia", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Sensibilidad")
    cfg["reserva"] = "ordenes"
    paso("B4", "reserva con órdenes netas en la apertura", "reserva = ordenes", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Sensibilidad")
    cfg.update(comisiones="todas", redondeo=True)
    paso("B5", "0,1 % en todas las órdenes y céntimos", "comisiones = todas; redondeo", dict(cfg), sen_pkl, omit_pkl, DP, est_orig, "Stonks Sensibilidad")
    sen7, omit7 = preparar_f22(claves_o, CAL, estado_f22)
    ver = {s["clave"] for s in sen7}
    sen_pkl_v = [s for s in sen_pkl if s["clave"] in ver]
    omit_pkl_v = omit_pkl + [o for o in omit7]
    paso("B6", "solo señales con identidad verificada en F2.2", "señales = 1.532 menos las que no tienen serie verificada",
         dict(cfg), sen_pkl_v, omit_pkl_v, DP, est_orig, "Stonks Sensibilidad")
    cfg.update(datos="f22", en_cartera="cik", dias_cobro_dividendo=45)
    paso("B7", "series de F2.2 en precio nominal: splits y dividendos explícitos (efectivo a 45 días), cartera por CIK",
         "datos = f22; en_cartera = cik; dividendos +45 días", dict(cfg), sen7, omit7, D22, est_orig, "Stonks Sensibilidad")
    cfg["acciones"] = "enteras"
    paso("B8", "acciones enteras (sobre precio nominal)", "acciones = enteras", dict(cfg), sen7, omit7, D22, est_orig,
         "Stonks Sensibilidad")
    paso("B9", "filtro IWM con confirmación de 3 cierres", "estado = tres_cierres", dict(cfg), sen7, omit7, D22, est_3c,
         "Stonks Sensibilidad", "original_motor_corregido")
    assert cfg == K.CORREGIDO, (cfg, K.CORREGIDO)
    sen10, omit10 = preparar_f22(con_anal, CAL)
    paso("B10", "señales de Stonks Reconstruido con filtro de analistas (análisis separado)", "señales = v3c con analistas",
         dict(cfg), sen10, omit10, D22, est_3c, "Stonks Reconstruido (con analistas, análisis separado)", "con_analistas")
    sen11, omit11 = preparar_f22(principal, CAL)
    paso("B11", "Stonks Reconstruido principal (sin analistas)", "señales = v3c sin analistas", dict(cfg), sen11, omit11,
         D22, est_3c, "Stonks Reconstruido", "principal")
    comparar_puente(pasos, resultados)
    curvas = [{"fecha": d, **{p["paso"]: round(float(r["dias"][i]["patrimonio"]), 2) for p, r in zip(pasos, resultados)}}
              for i, d in enumerate(CAL)]
    escribir(OUT / "puente" / "patrimonio_por_paso.csv", curvas, ["fecha"] + [p["paso"] for p in pasos])

    # ---------------- sensibilidades sobre el principal
    sens = []

    def sensib(cod, nombre, cfg_s, sen, omit, guardar=None):
        res = K.simular([dict(s) for s in sen], D22, cfg_s, est_3c, CAP)
        rs = resumen(res, len(sen), omit)
        rs.update(escenario=cod, nombre=nombre, etiqueta="Stonks Sensibilidad", configuracion=dict(cfg_s))
        rs["conciliacion"] = conciliar(res, D22, cfg_s)
        sens.append(rs)
        if guardar:
            ops = filas_operaciones(res, cfg_s, info)
            rs["desglose_operaciones"] = desglose(ops)
            escribir(OUT / "sensibilidades" / guardar / "operaciones.csv", ops, CAMPOS_OP_PUB)
            escribir(priv24 / "sensibilidades" / guardar / "operaciones_completas.csv.gz", ops, CAMPOS_OP_PRIV)
        return res

    sin_cap = {(r["mail"], r["ticker"]) for r in principal if "MARKET_CAP_UNAVAILABLE" in r["alertas"]}
    saltos = {(r["mail"], r["ticker"]) for r in principal if rev.get((r["mail"], r["ticker"])) == "señal depende de un salto no verificable"}
    assert len(sin_cap) == 545 and len(saltos) == 10, (len(sin_cap), len(saltos))
    s1 = [s for s in sen11 if s["clave"] not in sin_cap]
    sensib("S1", "sin las 545 señales con capitalización no verificable", dict(cfg), s1, omit11, "S1_sin_cap_no_verificable")
    s2 = [s for s in sen11 if s["clave"] not in saltos]
    sensib("S2", "sin las 10 señales que dependen de un salto no verificable", dict(cfg), s2, omit11, "S2_sin_saltos_no_verificables")
    s3 = [s for s in sen11 if s["clave"] not in saltos and s["clave"] not in sin_cap]
    sensib("S3", "sin las 545 y sin las 10", dict(cfg), s3, omit11, "S3_sin_cap_ni_saltos")
    sensib("S4", "acciones fraccionadas", {**cfg, "acciones": "fracciones"}, sen11, omit11)
    sensib("S5", "dividendos disponibles en la fecha ex (0 días)", {**cfg, "dias_cobro_dividendo": 0}, sen11, omit11)
    sensib("S6", "salidas forzadas por fin de serie con -30 %", {**cfg, "castigo_forzada": 0.30}, sen11, omit11)
    sensib("S7", "salidas forzadas por fin de serie con -100 %", {**cfg, "castigo_forzada": 1.00}, sen11, omit11)

    resumen_total["puente"] = pasos
    resumen_total["sensibilidades"] = sens
    escribir(OUT / "puente" / "resumen_puente.csv",
             [{k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, dict) else v) for k, v in p.items()} for p in pasos],
             ["paso", "nombre", "cambio", "etiqueta", "senales_entrada", "senales_al_simulador", "operaciones", "abiertas_al_final",
              "patrimonio_final_usd", "resultado_operaciones_usd", "resultado_reserva_y_efectivo_usd",
              "comisiones_totales_usd", "comisiones_operaciones_usd", "comisiones_reserva_usd", "ordenes_reserva",
              "dividendos_cobrados_usd", "rendimiento_reserva_continua_usd",
              "efectivo_por_fracciones_usd", "max_posiciones_simultaneas", "patrimonio_minimo_usd", "fecha_patrimonio_minimo",
              "no_ejecutadas_por_motivo", "salidas_por_motivo"])
    escribir(OUT / "sensibilidades" / "resumen_sensibilidades.csv",
             [{k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, dict) else v) for k, v in p.items()} for p in sens],
             ["escenario", "nombre", "etiqueta", "senales_al_simulador", "operaciones", "abiertas_al_final", "patrimonio_final_usd",
              "resultado_operaciones_usd", "resultado_reserva_y_efectivo_usd", "comisiones_reserva_usd",
              "comisiones_totales_usd", "dividendos_cobrados_usd", "max_posiciones_simultaneas", "no_ejecutadas_por_motivo",
              "salidas_por_motivo"])
    (OUT / "resumen_f24.json").write_text(json.dumps(resumen_total, indent=1, ensure_ascii=False, sort_keys=False, default=_fmt) + "\n")
    print(json.dumps({"B0": res_e, "puente": [(p["paso"], p["operaciones"], p["patrimonio_final_usd"]) for p in pasos],
                      "sens": [(s["escenario"], s["operaciones"], s["patrimonio_final_usd"]) for s in sens],
                      "conc": pasos[-1].get("conciliacion")}, indent=1, ensure_ascii=False, default=_fmt))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
