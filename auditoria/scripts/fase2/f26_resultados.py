"""F2.6: resultados económicos y estadísticos de Stonks Reconstruido frente a sus comparadores, con las reglas fijadas.

Comparadores (esquema aprobado en F2.5, todos desde 10.000 EUR, 0,1 % por orden, acciones enteras, tipo BCE, retención
del 15 % solo en dividendos de EE. UU. pagados a la cuenta, cobro a 45 días, valoración a mercado y liquidable):
  C1  Stonks Reconstruido principal (E4 de F2.5)
  C2  Solo reserva: el mismo motor sin señales (mismo filtro IWM de 3 cierres, CSPX.L / IB01.L, órdenes netas, costes)
  C3  SPY comprar y mantener (USD, conversión inicial 0,25 %)
  C4  BIL comprar y mantener (USD, conversión inicial 0,25 %)
  C5  SXR8.DE comprar y mantener (EUR en Xetra: sin conversión)
  C6  Mismas señales con reserva SPY/BIL (C6b: solo reserva SPY/BIL, para aislar el efecto de las señales con esa reserva)
La comparación fundamental es C1 - C2: misma reserva, filtro, órdenes y costes; la diferencia incluye el coste de
oportunidad de sacar dinero de la reserva para financiar las posiciones.

También: métricas (F2.0 §4.11), bootstrap estacionario por bloques de 21 y 63 sesiones, Newey-West, errores agrupados por
emisor y mes, punto de equilibrio de costes por orden frente a C2, escenarios de supervivencia B y C, sensibilidades
aprobadas y distribución y concentración de operaciones. No cambia señales ni reglas, no elige configuraciones y no lee
el periodo sellado.

Uso: python3 -I f26_resultados.py <carpeta privada F2.2> <carpeta privada nueva F2.6>
"""
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f24_cartera as M  # noqa: E402
import f25_eur as F5  # noqa: E402
from motor import cartera as K  # noqa: E402
from motor import comparadores as CMP  # noqa: E402
from motor import divisa as V  # noqa: E402
from motor import metricas as MT  # noqa: E402
from motor import supervivencia as SV  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402

OUT = REPO / "auditoria" / "fase2" / "f26"
X0002 = REPO / "auditoria" / "datos_externos" / "X0002" / "estr_bce.csv"
CAPITAL_EUR = F5.CAPITAL_EUR
CONV = F5.COSTE_CONVERSION
PRINCIPAL = dict(F5.PRINCIPAL)
SPYBIL = {**PRINCIPAL, "activos_reserva": ("SPY", "BIL")}
INICIO = "2021-09-30"  # los 10.000 EUR se aportan antes de la primera apertura (01/10/2021)
SEMILLA = 20261213
REPS = 10_000
SORTEOS_B = 100
PRUEBAS_DSR = 1100


class TipoUno:
    """Instrumento en EUR: sin conversión."""

    def valoracion(self, d):
        return 1.0, d, False

    def antes_de_apertura(self, d):
        return 1.0, d


def r2(x):
    return None if x is None else round(float(x), 2)


def r6(x):
    return None if x is None else round(float(x), 6)


def main(priv22, priv26):
    t0 = time.time()
    priv22, priv26 = Path(priv22), Path(priv26)
    if priv26.exists() and any(priv26.iterdir()):
        sys.exit(f"{priv26} ya tiene contenido: usa una carpeta nueva")
    priv26.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    alm = AlmacenF22(priv22 / "series", M.F22 / "precios" / "registro_splits.csv.gz")
    CAL = [d for d in alm("SPY").fechas if "2021-10-01" <= d <= "2026-09-30"]
    iwm = alm("IWM")
    FI = FiltroIWM(iwm.fechas, iwm.close_tr)
    est = [FI.tres_cierres(d)[0] for d in CAL]
    divs = defaultdict(list)
    for r in M.leer(priv22 / "registro_dividendos.csv.gz"):
        if CAL[0] <= r["fecha_ex"] <= CAL[-1]:
            divs[r["simbolo_yahoo"]].append((r["fecha_ex"], float(r["dividendo_nominal"])))
    divs = dict(divs)
    D = K.DatosF22(alm, CAL, divs)
    tipos = V.TiposBCE(F5.X0001)
    estr = MT.ESTR(X0002)
    rf = MT.rf_por_sesion(CAL, estr, INICIO)
    anios = MT._anios(INICIO, CAL[-1])

    # ---------------- señales (las mismas de F2.5)
    filas23 = sorted(M.leer(M.F23 / "senales" / "senales_reconstruido_v3c.csv.gz"), key=lambda r: (r["dia_entrada"], r["mail"], r["ticker"]))
    rev = {(r["mail"], r["ticker"]): r["revision"] for r in M.leer(M.F23 / "eventos" / "revision_saltos_y_eventos.csv")
           if r["origen"] == "Reconstruido principal"}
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
    sen, omit = M.preparar_f22(principal, CAL)
    sen_a, omit_a = M.preparar_f22(con_anal, CAL)
    sin_cap = {(r["mail"], r["ticker"]) for r in principal if "MARKET_CAP_UNAVAILABLE" in r["alertas"]}
    saltos = {(r["mail"], r["ticker"]) for r in principal if rev.get((r["mail"], r["ticker"])) == "señal depende de un salto no verificable"}
    assert len(sin_cap) == 545 and len(saltos) == 10

    resultados = {}

    def conv_de(coste):
        return V.conversion_inicial(CAPITAL_EUR, tipos, CAL[0], coste)

    def cartera(cod, cfg, sen_, omit_=(), coste=CONV, datos=None):
        """Motor de cartera en la cuenta EUR. Devuelve un registro con libro USD, libro EUR y resumen."""
        datos = datos or D
        conv = conv_de(coste)
        res = K.simular([dict(s) for s in sen_], datos, cfg, est, conv["usd"])
        libro = V.libro_eur(res["dias"], tipos, conv, coste)
        rs = M.resumen(res, len(sen_), list(omit_))
        rs.pop("ordenes_reserva", None)
        rs.update(F5.ordenes_y_costes(res, set(cfg.get("activos_reserva", ("SPY", "BIL")))))
        rs["resultado_reserva_y_efectivo_usd"] = round(rs["patrimonio_final_usd"] - conv["usd"] - rs["resultado_operaciones_usd"], 2)
        old = M.CAP
        M.CAP = conv["usd"]
        try:
            rs["conciliacion_usd"] = M.conciliar(res, datos, cfg)
        finally:
            M.CAP = old
        rs["conciliacion_eur"] = V.conciliar_eur(libro, conv)
        return {"codigo": cod, "res": res, "libro": libro, "conv": conv, "resumen": rs, "cfg": cfg}

    def comprar(cod, sym, eur, retencion=0.15, coste=CONV):
        if eur:
            conv = {"fecha": CAL[0], "tipo": "sin conversión (instrumento en EUR)", "eur": CAPITAL_EUR, "coste_eur": 0.0,
                    "eur_convertidos": CAPITAL_EUR, "usd_por_eur": 1.0, "fecha_tipo": "", "usd": CAPITAL_EUR}
            res = CMP.comprar_y_mantener(D, sym, CAPITAL_EUR, retencion=0.0)
            libro = V.libro_eur(res["dias"], TipoUno(), conv, 0.0)
        else:
            conv = conv_de(coste)
            res = CMP.comprar_y_mantener(D, sym, conv["usd"], retencion=retencion)
            libro = V.libro_eur(res["dias"], tipos, conv, coste)
        rs = conciliar_bh(res, conv["usd"])
        rs["conciliacion_eur"] = V.conciliar_eur(libro, conv)
        fl = Counter(f[1] for f in res["flujo"])
        sm = defaultdict(float)
        for f in res["flujo"]:
            sm[f[1]] += f[2]
        rs.update(ordenes_totales=fl["compra"], comisiones_totales=round(-sm["comisión"], 2),
                  dividendos_cobrados=round(sm["dividendo"], 2), retenciones_cobradas=round(-sm["retención"], 2),
                  dividendos_pendientes_final=res["dias"][-1]["dividendos_pendientes"], acciones_final=res["acciones_final"],
                  moneda_operativa="EUR" if eur else "USD")
        return {"codigo": cod, "res": res, "libro": libro, "conv": conv, "resumen": rs, "cfg": {"comprar_y_mantener": sym}}

    def conciliar_bh(res, cap):
        acum = M.cents(cap)
        por_dia = defaultdict(int)
        for f in res["flujo"]:
            por_dia[f[0]] += M.cents(f[2])
        dif_e = dif_c = neg = 0
        for d in res["dias"]:
            acum += por_dia.get(d["fecha"], 0)
            dif_e += int(acum != M.cents(d["efectivo"]))
            dif_c += int(M.cents(d["efectivo"]) + M.cents(d["posiciones"]) + M.cents(d["dividendos_pendientes"]) != M.cents(d["patrimonio"]))
            neg += int(float(d["efectivo"]) < 0)
        return {"conciliacion_usd": {"sesiones": len(res["dias"]), "sesiones_con_efectivo_distinto_del_diario": dif_e,
                                     "sesiones_con_patrimonio_distinto_de_componentes": dif_c, "efectivo_negativo": neg}}

    def medir(reg, etiqueta, nombre):
        libro, res = reg["libro"], reg["res"]
        eq = np.array([x["patrimonio_eur"] for x in libro])
        pu = np.array([float(d["patrimonio"]) for d in res["dias"]])
        acc = np.array([float(d["posiciones"]) for d in res["dias"]])
        rsv = np.array([float(d.get("reserva", 0.0)) for d in res["dias"]])
        m, anual, meses = MT.metricas(CAL, eq, CAPITAL_EUR, rf, INICIO, exposicion=acc / pu)
        m["exposicion_reserva_media"] = float((rsv / pu).mean())
        on = np.array([1.0 if (d.get("activo_reserva") in ("CSPX.L", "SPY")) else 0.0 for d in res["dias"]])
        if "comprar_y_mantener" in reg["cfg"]:  # BIL es renta fija: no cuenta como renta variable
            on = np.full(len(CAL), 0.0 if reg["cfg"]["comprar_y_mantener"] == "BIL" else 1.0)
            acc_rv = acc * on
        else:
            acc_rv = acc
        m["exposicion_renta_variable_media"] = float(((acc_rv + rsv * on) / pu).mean())
        u = libro[-1]
        d = res["dias"][-1]
        m.update(patrimonio_liquidable_final=u["patrimonio_liquidable_eur"],
                 diferencia_mercado_liquidable=round(u["patrimonio_eur"] - u["patrimonio_liquidable_eur"], 2),
                 coste_salida_final_usd=u["coste_liquidacion_usd"], coste_conversion_final_eur=u["coste_conversion_liquidacion_eur"],
                 dividendos_pendientes_final_usd=round(float(d["dividendos_pendientes"]), 2),
                 capital_medio_en_acciones_usd=float(acc.mean()), capital_medio_en_reserva_usd=float(rsv.mean()),
                 tipo_final=u["usd_por_eur"], coste_conversion_inicial_eur=reg["conv"]["coste_eur"])
        # rotación y costes
        sm = defaultdict(float)
        for f in res["flujo"]:
            sm[f[1]] += abs(f[2])
        media_usd = float(pu.mean())
        m.update(rotacion_anual_acciones=(sm["compra"] + sm["venta"]) / media_usd / anios,
                 rotacion_anual_reserva=(sm["compra reserva"] + sm["venta reserva"]) / media_usd / anios,
                 comisiones_usd=sm["comisión"], retenciones_usd=sm["retención"], dividendos_cobrados_brutos_usd=sm["dividendo"],
                 costes_totales_eur_aprox=reg["conv"]["coste_eur"] + (sm["comisión"] + sm["retención"]) / float(np.mean([x["usd_por_eur"] for x in libro])))
        reg.update(metricas=m, anual=anual, meses=meses, etiqueta=etiqueta, nombre=nombre, eq=eq,
                   r=MT.rendimientos(eq, CAPITAL_EUR))
        resultados[reg["codigo"]] = reg
        print(f"[{time.time() - t0:6.0f}s] {reg['codigo']}: {eq[-1]:.2f} EUR", flush=True)
        return reg

    # ================= comparadores
    c1 = medir(cartera("C1", PRINCIPAL, sen, omit), "Stonks Reconstruido", "Stonks Reconstruido principal")
    assert round(c1["eq"][-1], 2) == 12595.48, c1["eq"][-1]
    c2 = medir(cartera("C2", PRINCIPAL, []), "Comparador", "Solo reserva: mismo filtro, órdenes y costes")
    medir(comprar("C3", "SPY", False), "Comparador", "SPY comprar y mantener")
    medir(comprar("C4", "BIL", False), "Comparador", "BIL comprar y mantener")
    medir(comprar("C5", "SXR8.DE", True), "Comparador", "SXR8.DE comprar y mantener (EUR)")
    medir(cartera("C6", SPYBIL, sen, omit), "Stonks Sensibilidad", "Mismas señales con reserva SPY/BIL")
    medir(cartera("C6b", SPYBIL, []), "Comparador", "Solo reserva SPY/BIL (para C6)")
    medir(cartera("A1", PRINCIPAL, sen_a, omit_a), "Stonks Reconstruido (con analistas, análisis separado)",
          "Señales con filtro de analistas (análisis separado, D6: no se usa para elegir)")
    comps = ["C1", "C2", "C3", "C4", "C5", "C6", "C6b", "A1"]

    # ================= incremental C1 - C2
    def incremental(a, b):
        A, B = resultados[a], resultados[b]
        dif = A["eq"] - B["eq"]
        ra, rb = A["r"], B["r"]
        out = {"a": a, "b": b,
               "diferencia_final_mercado_eur": r2(dif[-1]),
               "diferencia_final_liquidable_eur": r2(A["metricas"]["patrimonio_liquidable_final"] - B["metricas"]["patrimonio_liquidable_final"]),
               "diferencia_maxima_eur": r2(dif.max()), "fecha_diferencia_maxima": CAL[int(dif.argmax())],
               "diferencia_minima_eur": r2(dif.min()), "fecha_diferencia_minima": CAL[int(dif.argmin())],
               "sesiones_con_a_por_encima": int((dif > 0).sum()), "sesiones": len(dif),
               "diferencia_cagr": A["metricas"]["cagr"] - B["metricas"]["cagr"],
               "diferencia_sharpe_estr": A["metricas"]["sharpe_estr"] - B["metricas"]["sharpe_estr"],
               "diferencia_maxima_caida": A["metricas"]["maxima_caida"] - B["metricas"]["maxima_caida"],
               "por_anio": [{"anio": x["periodo"], "a": x["rentabilidad"], "b": y["rentabilidad"], "diferencia": x["rentabilidad"] - y["rentabilidad"]}
                            for x, y in zip(A["anual"], B["anual"])],
               "newey_west_diferencia_rendimiento_diario": {str(L): MT.newey_west(ra - rb, L) for L in (21, 63)},
               "bootstrap": {str(L): MT.bootstrap(ra, rf, anios, L, REPS, SEMILLA, r2=rb) for L in (21, 63)},
               "dsr_diferencia": MT.sharpe_deflactado(ra - rb, PRUEBAS_DSR)}
        if "resultado_operaciones_usd" in A["resumen"] and "resultado_reserva_y_efectivo_usd" in B["resumen"]:
            sa, sb = A["resumen"], B["resumen"]
            out["descomposicion_usd"] = {
                "diferencia_final_usd": r2(sa["patrimonio_final_usd"] - sb["patrimonio_final_usd"]),
                "resultado_operaciones_con_senal": sa["resultado_operaciones_usd"],
                "reserva_y_efectivo_de_a_menos_de_b": r2(sa["resultado_reserva_y_efectivo_usd"] - sb["resultado_reserva_y_efectivo_usd"]),
                "de_ello_comisiones_extra_de_reserva": r2(-(sa["comisiones_reserva_usd"] - sb["comisiones_reserva_usd"])),
                "ordenes_extra_de_reserva": (sa["ordenes_compra_reserva"] + sa["ordenes_venta_reserva"]) - (sb["ordenes_compra_reserva"] + sb["ordenes_venta_reserva"]),
                "capital_medio_fuera_de_la_reserva_usd": r2(B["metricas"]["capital_medio_en_reserva_usd"] - A["metricas"]["capital_medio_en_reserva_usd"]),
            }
        return out

    inc = {"C1_C2": incremental("C1", "C2"), "C6_C6b": incremental("C6", "C6b"), "C1_C3": incremental("C1", "C3"),
           "C1_C5": incremental("C1", "C5"), "A1_C2": incremental("A1", "C2")}
    boot_c1 = {str(L): MT.bootstrap(c1["r"], rf, anios, L, REPS, SEMILLA) for L in (21, 63)}
    boot_c2 = {str(L): MT.bootstrap(c2["r"], rf, anios, L, REPS, SEMILLA) for L in (21, 63)}
    dsr = {c: MT.sharpe_deflactado(resultados[c]["r"] - rf, PRUEBAS_DSR) for c in ("C1", "C2")}
    print(f"[{time.time() - t0:6.0f}s] incremental y bootstrap", flush=True)

    # ================= operaciones de C1: distribución, concentración, exceso frente a la reserva
    ops = M.filas_operaciones(c1["res"], PRINCIPAL, info)
    M.escribir(priv26 / "C1_operaciones_completas.csv.gz", ops, M.CAMPOS_OP_PRIV)
    analisis_ops = analizar_operaciones(ops, c1, D, CAL, priv26)

    # ================= punto de equilibrio de costes por orden frente a C2
    costes = equilibrio_costes(cartera, medir_rapido, sen, omit)

    # ================= sensibilidades aprobadas (cada una frente a su C2 coherente)
    sens = []

    def sensible(cod, nombre, cfg, sen_, omit_=(), coste=CONV, cfg_c2=None, etiqueta="Stonks Sensibilidad"):
        a = cartera(cod, cfg, sen_, omit_, coste)
        b = cartera(cod + "_C2", cfg_c2 if cfg_c2 is not None else cfg, [], (), coste)
        fa, fb = a["libro"][-1], b["libro"][-1]
        ma, _, _ = MT.metricas(CAL, np.array([x["patrimonio_eur"] for x in a["libro"]]), CAPITAL_EUR, rf, INICIO)
        mb, _, _ = MT.metricas(CAL, np.array([x["patrimonio_eur"] for x in b["libro"]]), CAPITAL_EUR, rf, INICIO)
        sens.append({"codigo": cod, "nombre": nombre, "etiqueta": etiqueta, "operaciones": a["resumen"]["operaciones"],
                     "final_eur": fa["patrimonio_eur"], "liquidable_eur": fa["patrimonio_liquidable_eur"],
                     "c2_final_eur": fb["patrimonio_eur"], "c2_liquidable_eur": fb["patrimonio_liquidable_eur"],
                     "diferencia_frente_a_c2_eur": r2(fa["patrimonio_eur"] - fb["patrimonio_eur"]),
                     "cagr": r6(ma["cagr"]), "c2_cagr": r6(mb["cagr"]), "sharpe_estr": r6(ma["sharpe_estr"]),
                     "maxima_caida": r6(ma["maxima_caida"]), "conciliacion_ok": ok(a["resumen"]) and ok(b["resumen"])})
        print(f"[{time.time() - t0:6.0f}s] {cod}: {fa['patrimonio_eur']:.2f} frente a {fb['patrimonio_eur']:.2f}", flush=True)

    sensible("S1", "sin las 545 señales con capitalización no verificable", PRINCIPAL, [s for s in sen if s["clave"] not in sin_cap], omit)
    sensible("S2", "sin las 10 señales que dependen de un salto no verificable", PRINCIPAL, [s for s in sen if s["clave"] not in saltos], omit)
    sensible("S3", "sin las 545 y sin las 10", PRINCIPAL, [s for s in sen if s["clave"] not in sin_cap and s["clave"] not in saltos], omit)
    sensible("A1", "con filtro de analistas (análisis separado)", PRINCIPAL, sen_a, omit_a, etiqueta="Stonks Reconstruido (con analistas, análisis separado)")
    for dd in (30, 60):
        sensible(f"D{dd}", f"dividendos cobrados a {dd} días", {**PRINCIPAL, "dias_cobro_dividendo": dd}, sen, omit)
    for cc in (0.0, 0.001, 0.005):
        sensible(f"X{cc * 100:g}", f"coste de conversión {cc * 100:g} %".replace(".", ","), PRINCIPAL, sen, omit, coste=cc)
    for rt in (0.0, 0.30):
        sensible(f"R{rt * 100:g}", f"retención {rt * 100:g} %", {**PRINCIPAL, "retencion_dividendos": rt}, sen, omit)
    sensible("S4", "acciones fraccionadas", {**PRINCIPAL, "acciones": "fracciones"}, sen, omit)
    # comparadores comprar y mantener con los mismos supuestos alternativos
    for sym, cod in (("SPY", "C3"), ("BIL", "C4")):
        for rt in (0.0, 0.30):
            x = comprar(cod, sym, False, retencion=rt)
            sens.append({"codigo": f"{cod}_R{rt * 100:g}", "nombre": f"{sym} comprar y mantener con retención {rt * 100:g} %",
                         "etiqueta": "Comparador", "final_eur": x["libro"][-1]["patrimonio_eur"],
                         "liquidable_eur": x["libro"][-1]["patrimonio_liquidable_eur"], "conciliacion_ok": ok(x["resumen"])})
        for cc in (0.0, 0.001, 0.005):
            x = comprar(cod, sym, False, coste=cc)
            sens.append({"codigo": f"{cod}_X{cc * 100:g}", "nombre": f"{sym} comprar y mantener con conversión {cc * 100:g} %".replace(".", ","),
                         "etiqueta": "Comparador", "final_eur": x["libro"][-1]["patrimonio_eur"],
                         "liquidable_eur": x["libro"][-1]["patrimonio_liquidable_eur"], "conciliacion_ok": ok(x["resumen"])})

    # ================= supervivencia
    superv = supervivencia(cartera, sen, omit, analisis_ops["p25_por_anio"], alm, divs, CAL, priv26, resultados, t0)

    # ================= salidas
    escribir_salidas(resultados, comps, inc, boot_c1, boot_c2, dsr, analisis_ops, costes, sens, superv, CAL, rf, estr, anios, t0, priv26)


def ok(rs):
    """Todas las comprobaciones de conciliación en USD y EUR a cero."""
    u, e = rs["conciliacion_usd"], rs["conciliacion_eur"]
    cu = [v for k, v in u.items() if k.startswith(("sesiones_con", "operaciones_con")) or k == "efectivo_negativo"]
    ce = [v for k, v in e.items() if k.startswith("sesiones_con") and k != "sesiones_con_tipo_heredado"] + \
        [e["sesiones_donde_aportacion_mas_resultados_mas_tipo_no_da_el_patrimonio_eur"]]
    return bool(cu) and all(v == 0 for v in cu + ce)


def medir_rapido(reg):
    return reg["libro"][-1]["patrimonio_eur"], reg["libro"][-1]["patrimonio_liquidable_eur"]


def analizar_operaciones(ops, c1, D, CAL, priv):
    """Distribución, concentración y exceso bruto de cada operación frente a la reserva activa (CSPX.L) en la misma
    ventana (apertura de entrada a cierre de salida, o último cierre si sigue abierta)."""
    pct = [float(o["resultado_pct"]) for o in ops]
    pnl = [float(o["resultado_usd"]) for o in ops]
    cspx = D.serie("CSPX.L")
    exc, filas = [], []
    sin_ref = 0
    for o in ops:
        i = CAL.index(o["entrada"])
        j = CAL.index(o["salida"]) if o["salida"] else len(CAL) - 1
        po = next((cspx["open"][k] for k in range(i, j + 1) if cspx["open"][k] > 0), None)
        pc = next((cspx["close"][k] for k in range(j, i - 1, -1) if cspx["close"][k] > 0), None)
        if po is None or pc is None:
            sin_ref += 1
            continue
        bruto = (float(o["precio_salida"]) * float(o["acciones_salida"]) + float(o["dividendos_devengados"]) + float(o["efectivo_por_fracciones"])) \
            / (float(o["precio_entrada"]) * float(o["acciones_entrada"])) - 1
        res_ret = pc / po - 1
        exc.append(bruto - res_ret)
        filas.append({"id": o["id"], "cik": o["cik"], "mes_entrada": o["entrada"][:7], "anio_entrada": o["entrada"][:4],
                      "rentabilidad_bruta": bruto, "rentabilidad_reserva": res_ret, "exceso_bruto": bruto - res_ret,
                      "motivo_salida": o["motivo_salida"]})
    M.escribir(priv / "C1_exceso_por_operacion.csv", filas, list(filas[0].keys()))
    por_anio = defaultdict(list)
    for f in filas:
        por_anio[f["anio_entrada"]].append(f["rentabilidad_bruta"])
    p25 = {a: float(np.percentile(v, 25)) for a, v in sorted(por_anio.items())}
    ex = np.array(exc)
    return {
        "resultado_neto_por_operacion": MT.distribucion(pct),
        "resultado_neto_por_operacion_por_anio": {a: MT.distribucion([float(o["resultado_pct"]) for o in ops if o["entrada"][:4] == a])
                                                  for a in sorted({o["entrada"][:4] for o in ops})},
        "resultado_neto_por_motivo_salida": {m: MT.distribucion([float(o["resultado_pct"]) for o in ops if o["motivo_salida"] == m])
                                             for m in sorted({o["motivo_salida"] for o in ops})},
        "concentracion_usd": MT.concentracion(pnl),
        "rentabilidad_bruta_por_operacion": MT.distribucion([f["rentabilidad_bruta"] for f in filas]),
        "exceso_bruto_frente_a_reserva": MT.distribucion(ex),
        "exceso_bruto_media_agrupada": MT.media_agrupada(ex, [f["cik"] for f in filas], [f["mes_entrada"] for f in filas]),
        "operaciones_sin_referencia_de_reserva": sin_ref,
        "p25_por_anio": p25,
        "nota": "La rentabilidad bruta incluye dividendos netos y efectivo por fracciones y excluye comisiones; el exceso es frente a CSPX.L en la misma ventana.",
    }


def equilibrio_costes(cartera, medir_rapido, sen, omit):
    """Coste adicional por lado en órdenes de acciones (deslizamiento o diferencial) que iguala C1 con C2. C2 no opera
    acciones, así que no cambia. Si C1 ya queda por debajo de C2 sin coste adicional, se busca la mejora de precio por
    lado que haría falta para igualarlo (valor negativo). Además, capas de deslizamiento sobre todas las órdenes en C1 y
    en C2 y el diferencial Corwin-Schultz por separado (nunca sumados)."""
    c2 = medir_rapido(cartera("eq_C2", PRINCIPAL, []))[0]

    def f(pb):
        return medir_rapido(cartera("eq", {**PRINCIPAL, "deslizamiento_acciones_pb": pb}, sen, omit))[0] - c2
    puntos = [{"pb_por_lado_acciones": pb, "c1_menos_c2_eur": r2(f(pb))} for pb in (-100, -50, -25, -10, 0, 10, 25, 50, 100)]
    f0 = next(p["c1_menos_c2_eur"] for p in puntos if p["pb_por_lado_acciones"] == 0)
    lo, hi = (0.0, 400.0) if f0 > 0 else (-400.0, 0.0)
    flo, fhi = f(lo), f(hi)
    busqueda = []
    if flo * fhi < 0:
        for _ in range(14):
            mid = (lo + hi) / 2
            fm = f(mid)
            busqueda.append((round(mid, 3), r2(fm)))
            if (fm > 0) == (flo > 0):
                lo, flo = mid, fm
            else:
                hi, fhi = mid, fm
        eq_pb = (lo + hi) / 2
    else:
        eq_pb = None
    capas = []
    for pb in (10, 25, 50, 100):
        a = medir_rapido(cartera("ca", {**PRINCIPAL, "deslizamiento_pb": pb}, sen, omit))
        b = medir_rapido(cartera("cb", {**PRINCIPAL, "deslizamiento_pb": pb}, []))
        capas.append({"capa": f"deslizamiento {pb} pb por lado en todas las órdenes", "c1_eur": a[0], "c2_eur": b[0],
                      "c1_menos_c2_eur": r2(a[0] - b[0]), "c1_liquidable_eur": a[1], "c2_liquidable_eur": b[1]})
    a = medir_rapido(cartera("cs", {**PRINCIPAL, "diferencial_estimado": True}, sen, omit))
    capas.append({"capa": "medio diferencial Corwin-Schultz en acciones (estimado)", "c1_eur": a[0], "c2_eur": c2,
                  "c1_menos_c2_eur": r2(a[0] - c2), "c1_liquidable_eur": a[1], "c2_liquidable_eur": None})
    a = medir_rapido(cartera("cg", {**PRINCIPAL, "comisiones": "ninguna"}, sen, omit))
    b = medir_rapido(cartera("cgb", {**PRINCIPAL, "comisiones": "ninguna"}, []))
    capas.append({"capa": "bruta sin comisiones en ninguna orden (referencia)", "c1_eur": a[0], "c2_eur": b[0],
                  "c1_menos_c2_eur": r2(a[0] - b[0]), "c1_liquidable_eur": a[1], "c2_liquidable_eur": b[1]})
    return {"c2_eur": c2, "puntos": puntos, "equilibrio_pb_por_lado_acciones": None if eq_pb is None else round(eq_pb, 2),
            "busqueda": busqueda, "capas": capas}


def supervivencia(cartera, sen, omit, p25, alm, divs, CAL, priv, resultados, t0):
    aus = M.leer(M.F23 / "supervivencia" / "fichas_ausentes_escenarios.csv.gz")
    c2 = resultados["C2"]["eq"][-1]
    c1 = resultados["C1"]["eq"][-1]

    def correr(sint_sen, sint):
        D2 = K.DatosF22(SV.almacen_con_sinteticas(alm, CAL, sint), CAL, divs)
        todas = sorted([dict(s) for s in sen] + sint_sen, key=lambda s: (s["i0"], s["mail"], s["clave"][1]))
        reg = cartera("SV", PRINCIPAL, todas, omit, datos=D2)
        ops = reg["res"]["operaciones"]
        n_s = sum(1 for p in ops if SV.es_sintetica(p))
        pnl_s = sum(p["valor_salida"] + p.get("dividendos", 0.0) - p["importe"] for p in ops if SV.es_sintetica(p))
        return reg, n_s, pnl_s

    clave = lambda s: (s["i0"], s["mail"], s["clave"][1])  # noqa: E731
    assert [s["clave"] for s in sorted(sen, key=clave)] == [s["clave"] for s in sen], "el orden de las señales reales cambiaría"
    # escenario B: cada ausente es señal con la probabilidad observada (año y cuartil), rentabilidad del p25 de su año
    rng = np.random.default_rng(SEMILLA)
    sorteos = []
    for k in range(SORTEOS_B):
        u = rng.random(len(aus))
        incl = {id(f): u[j] < float(f["prob_senal_principal_B"]) for j, f in enumerate(aus)}
        ss, sint = SV.senales(aus, CAL, lambda f: incl[id(f)], lambda f: p25[f["año"]] if f["año"] in p25 else p25[min(p25)])
        reg, n_s, pnl_s = correr(ss, sint)
        okk = ok(reg["resumen"])
        sorteos.append({"sorteo": k, "senales_sinteticas": len(ss), "operaciones_sinteticas": n_s, "resultado_sinteticas_usd": r2(pnl_s),
                        "final_eur": reg["libro"][-1]["patrimonio_eur"], "liquidable_eur": reg["libro"][-1]["patrimonio_liquidable_eur"],
                        "menos_c2_eur": r2(reg["libro"][-1]["patrimonio_eur"] - c2), "conciliacion_ok": okk})
    print(f"[{time.time() - t0:6.0f}s] supervivencia B ({SORTEOS_B} sorteos)", flush=True)
    fb = np.array([s["final_eur"] for s in sorteos])
    B = {"sorteos": SORTEOS_B, "semilla": SEMILLA, "p25_por_anio_rentabilidad_bruta": p25,
         "final_eur": {"mediana": float(np.median(fb)), "p5": float(np.percentile(fb, 5)), "p95": float(np.percentile(fb, 95))},
         "menos_c1_eur_mediana": float(np.median(fb) - c1), "menos_c2_eur_mediana": float(np.median(fb) - c2),
         "sorteos_por_encima_de_c2": int((fb > c2).sum()),
         "operaciones_sinteticas_mediana": float(np.median([s["operaciones_sinteticas"] for s in sorteos])),
         "todos_conciliados": all(s["conciliacion_ok"] for s in sorteos)}
    M.escribir(OUT / "supervivencia" / "escenario_B_sorteos.csv", sorteos, list(sorteos[0].keys()))

    # escenario C: todas las ausentes entran con pérdidas fijas; por categoría y en total
    cats = sorted({f["categoria"] for f in aus})
    filas_c = []
    for L in (-0.25, -0.50, -1.00):
        for cat in ["todas"] + cats:
            ss, sint = SV.senales(aus, CAL, lambda f: cat == "todas" or f["categoria"] == cat, lambda f: L)
            reg, n_s, pnl_s = correr(ss, sint)
            filas_c.append({"perdida_supuesta": L, "categoria": cat, "fichas": len(ss), "operaciones_sinteticas": n_s,
                            "resultado_sinteticas_usd": r2(pnl_s), "final_eur": reg["libro"][-1]["patrimonio_eur"],
                            "liquidable_eur": reg["libro"][-1]["patrimonio_liquidable_eur"],
                            "menos_c1_eur": r2(reg["libro"][-1]["patrimonio_eur"] - c1),
                            "menos_c2_eur": r2(reg["libro"][-1]["patrimonio_eur"] - c2), "conciliacion_ok": ok(reg["resumen"])})
    print(f"[{time.time() - t0:6.0f}s] supervivencia C", flush=True)
    M.escribir(OUT / "supervivencia" / "escenario_C.csv", filas_c, list(filas_c[0].keys()))

    # punto de equilibrio: rentabilidad común de todas las ausentes que iguala C1+ausentes con C2
    def g(R):
        ss, sint = SV.senales(aus, CAL, lambda f: True, lambda f: R)
        return correr(ss, sint)[0]["libro"][-1]["patrimonio_eur"] - c2
    lo, hi = -1.0, 2.0
    glo, ghi = g(lo), g(hi)
    eq = None
    if glo * ghi < 0:
        for _ in range(14):
            mid = (lo + hi) / 2
            gm = g(mid)
            if (gm > 0) == (glo > 0):
                lo, glo = mid, gm
            else:
                hi, ghi = mid, gm
        eq = (lo + hi) / 2
    print(f"[{time.time() - t0:6.0f}s] equilibrio de supervivencia", flush=True)
    return {"B": B, "C": filas_c, "equilibrio_C_rentabilidad_comun_ausentes": eq,
            "equilibrio_extremos": {"R=-100 %": r2(glo if eq is None else g(-1.0)), "R=+200 %": r2(ghi if eq is None else g(2.0))},
            "categorias": cats, "fichas_ausentes": len(aus)}


def escribir_salidas(resultados, comps, inc, boot_c1, boot_c2, dsr, analisis_ops, costes, sens, superv, CAL, rf, estr, anios, t0, priv):
    tabla = []
    for c in comps:
        R = resultados[c]
        m = R["metricas"]
        fila = {"codigo": c, "nombre": R["nombre"], "etiqueta": R["etiqueta"]}
        fila.update({k: (r6(v) if isinstance(v, float) else v) for k, v in m.items()})
        rs = R["resumen"]
        fila["operaciones"] = rs.get("operaciones", "")
        fila["ordenes_totales"] = rs.get("ordenes_totales", "")
        fila["conciliacion_ok"] = ok(rs)
        tabla.append(fila)
    M.escribir(OUT / "comparadores.csv", tabla, list(tabla[0].keys()))
    M.escribir(OUT / "patrimonio_eur_diario.csv",
               [{"fecha": d, "estr_devengo": r6(rf[i]), **{c: resultados[c]["libro"][i]["patrimonio_eur"] for c in comps},
                 **{c + "_liquidable": resultados[c]["libro"][i]["patrimonio_liquidable_eur"] for c in comps}} for i, d in enumerate(CAL)],
               ["fecha", "estr_devengo"] + comps + [c + "_liquidable" for c in comps])
    anual = [{"anio": x["periodo"], **{c: r6(resultados[c]["anual"][k]["rentabilidad"]) for c in comps}} for k, x in enumerate(resultados["C1"]["anual"])]
    M.escribir(OUT / "rentabilidad_anual.csv", anual, ["anio"] + comps)
    mens = [{"mes": x["periodo"], **{c: r6(resultados[c]["meses"][k]["rentabilidad"]) for c in comps}} for k, x in enumerate(resultados["C1"]["meses"])]
    M.escribir(OUT / "rentabilidad_mensual.csv", mens, ["mes"] + comps)
    campos = list(dict.fromkeys(k for f in sens for k in f))
    M.escribir(OUT / "sensibilidades.csv", sens, campos)
    M.escribir(OUT / "costes_punto_de_equilibrio.csv", costes["puntos"], ["pb_por_lado_acciones", "c1_menos_c2_eur"])
    M.escribir(OUT / "costes_capas_frente_a_c2.csv", costes["capas"], list(costes["capas"][0].keys()))
    for c in comps:
        R = resultados[c]
        M.escribir(OUT / "libros" / f"{c}_libro_diario_eur.csv", R["libro"], F5.CAMPOS_EUR)
        fl = [{"fecha": f[0], "tipo": f[1], "importe": round(float(f[2]), 2), "referencia": f[3]} for f in R["res"]["flujo"]]
        M.escribir(OUT / "libros" / f"{c}_diario_efectivo.csv.gz", fl, ["fecha", "tipo", "importe", "referencia"])
        M.escribir(OUT / "libros" / f"{c}_conversion.csv", [R["conv"]], list(R["conv"].keys()))
    ops = analisis_ops.copy()
    resumen = {
        "periodo": {"inicio_aportacion": "2021-09-30 (antes de la apertura del 01/10/2021)", "primera_sesion": CAL[0], "ultima_sesion": CAL[-1],
                    "sesiones": len(CAL), "anios": anios},
        "tipo_libre_de_riesgo": {"fuente": "X0002 €STR del BCE (EST.B.EU000A2X2A25.WT)", "convencion": "act/360, días naturales entre sesiones",
                                 "devengo_acumulado": float(np.prod(1 + rf) - 1)},
        "comparadores": {c: {"nombre": resultados[c]["nombre"], "etiqueta": resultados[c]["etiqueta"], "configuracion": resultados[c]["cfg"],
                             "conversion": resultados[c]["conv"], "resumen": resultados[c]["resumen"], "metricas": resultados[c]["metricas"]}
                         for c in comps},
        "incremental": inc, "bootstrap_C1": boot_c1, "bootstrap_C2": boot_c2, "sharpe_deflactado": dsr,
        "operaciones_C1": ops, "costes": costes, "supervivencia": superv,
    }
    (OUT / "resumen_f26.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False, default=M._fmt) + "\n")
    print(f"[{time.time() - t0:6.0f}s] fin", flush=True)
    print(json.dumps({c: [round(resultados[c]["eq"][-1], 2), round(resultados[c]["metricas"]["cagr"], 4),
                          round(resultados[c]["metricas"]["maxima_caida"], 4)] for c in comps}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
