"""F2.8: prueba única fuera de muestra de Stonks Reconstruido (C1) frente a la reserva sola (C2).

Reglas congeladas en fase2/f28/PREREGISTRO_F28.md. Este script no contiene ninguna regla de la estrategia: usa el
motor y las funciones de F2.4, F2.5, F2.6 y F2.7 tal como cerraron (señales de F2.3, cartera CORREGIDO en la cuenta en
EUR, comisiones, conversión, retención, dividendos, reserva CSPX.L / IB01.L con el filtro IWM de 3 cierres).

El periodo se elige con AUDITORIA_PERIODO (scripts/fase2/periodo.py):
  desarrollo  comprobación de reproducción: C1 12.595,48 EUR, C2 17.872,89 EUR, intervalos de F2.6 y contrastes A y B
              de F2.7 idénticos. Salidas en fase2/f28/reproduccion_desarrollo.
  ensayo      el camino de código del periodo sellado (sin comparar con el original) con las fechas de desarrollo y
              salidas fuera del repositorio: debe dar los mismos números que desarrollo.
  sellado     la prueba: mails de oct 2017 a sep 2021. Se ejecuta una sola vez. Salidas en fase2/f28/sellado/resultados.

Métrica principal: C1 - C2 en patrimonio final en EUR (valoración a mercado). Veredicto con la regla del preregistro
(función `veredicto`), que no depende de los contrastes secundarios A y B.

Uso: AUDITORIA_PERIODO=<periodo> python3 -I f28_prueba.py <carpeta privada F2.2 del periodo> <carpeta privada nueva>
"""
import csv
import gzip
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402
import f24_cartera as M  # noqa: E402
import f25_eur as F5  # noqa: E402
import f26_resultados as F6  # noqa: E402
import f27_robustez as F7  # noqa: E402
from motor import cartera as K  # noqa: E402
from motor import divisa as V  # noqa: E402
from motor import metricas as MT  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402

A = REPO / "auditoria"
# las funciones de F2.4-F2.6 leen sus entradas de estas constantes de módulo: se apuntan al periodo
M.F22 = PER.salida("f22")
M.F23 = PER.salida("f23")
F21 = PER.salida("f21")
OUT = PER.salida("f28", "resultados") if not PER.ES_DESARROLLO else A / "fase2" / "f28" / "reproduccion_desarrollo"
F6.OUT = OUT  # supervivencia de F2.6 escribe en OUT/supervivencia
X0002 = A / "datos_externos" / "X0002" / "estr_bce.csv"
X0003 = A / "datos_externos" / "X0003" / "pre_estr_bce.csv"
X0003_DFR = A / "datos_externos" / "X0003" / "dfr_bce.csv"
INICIO_ESTR = "2019-10-01"  # primer día de referencia del €STR; antes, pre-€STR del BCE (misma metodología)
INICIO_IB01 = "2019-02-20"  # primera sesión de IB01.L (Yahoo, metadatos firstTradeDate)

CAPITAL_EUR = F5.CAPITAL_EUR
CONV = F5.COSTE_CONVERSION
PRINCIPAL = dict(F5.PRINCIPAL)
INICIO = PER.P["aportacion"]
SEMILLA = F6.SEMILLA
REPS = F6.REPS
BLOQUE_PRINCIPAL = 21
MIN_OPS, MIN_EMISORES, MIN_MESES = F7.MIN_OPS, F7.MIN_EMISORES, F7.MIN_MESES
# umbrales de calidad del preregistro (§7): por debajo, el veredicto es Inconcluso
MIN_OPERACIONES_C1 = 100
MAX_PARTE_FICHAS_AUSENTES = 0.50
r2, r6 = F6.r2, F6.r6

# valores de desarrollo que la comprobación de reproducción exige (F2.6 y F2.7)
REF_DESARROLLO = {"C1": 12595.48, "C2": 17872.89, "A": 1353.71, "B": 1369.54,
                  "C1_C2_b21_p2_5": -0.17530307004411408, "C1_C2_b21_p97_5": 0.036587975267294556}


class TipoLibre(MT.ESTR):
    """€STR del BCE (X0002) y, antes del 01/10/2019, pre-€STR del BCE (X0003). Misma convención act/360."""

    def __init__(self, estr, previo):
        filas = {}
        for ruta, usar in ((estr, lambda d: d >= INICIO_ESTR), (previo, lambda d: d < INICIO_ESTR)):
            with open(ruta, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["estr_pct_anual"] and usar(r["fecha_referencia"]):
                        filas[r["fecha_referencia"]] = float(r["estr_pct_anual"])
        self.fechas = sorted(filas)
        self.tipos = [filas[d] for d in self.fechas]


def leer_gz(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


class SerieEmpalmada:
    """IB01.L con los rendimientos totales de BIL antes de su primera sesión (sensibilidad del hueco de reserva, §5.3
    del preregistro). Precio = primer cierre de IB01.L x (BIL rendimiento total hasta ese día / hasta la primera sesión
    de IB01.L). BIL reparte dividendos e IB01.L acumula: se usa el cierre con dividendos de BIL, sin retención."""

    def __init__(self, ib01, bil, desde):
        k0 = next(k for k, d in enumerate(ib01.fechas) if d >= desde)
        j0 = next(j for j, d in enumerate(bil.fechas) if d >= ib01.fechas[k0])
        base_ib, base_bil = ib01.close_n[k0], bil.close_tr[j0]
        f_bil = [d for d in bil.fechas[:j0] if d < ib01.fechas[k0]]
        esc = base_ib / base_bil
        tr = bil.close_tr[:len(f_bil)]
        with np.errstate(divide="ignore", invalid="ignore"):
            aj_o = np.where(bil.close_n[:len(f_bil)] > 0, bil.open_n[:len(f_bil)] * tr / bil.close_n[:len(f_bil)], np.nan)
        self.fechas = f_bil + list(ib01.fechas[k0:])
        self.open_n = np.concatenate([aj_o * esc, ib01.open_n[k0:]])
        self.close_n = np.concatenate([tr * esc, ib01.close_n[k0:]])
        self.close_aj = self.close_n.copy()
        self.close_tr = self.close_n.copy()
        self.high_n = np.maximum(self.open_n, self.close_n)
        self.low_n = np.minimum(self.open_n, self.close_n)
        self.splits = []


def veredicto(dif_final_eur, ic_eur, calidad, superv_b_mediana_menos_c2):
    """Regla del preregistro (§6). ic_eur: intervalo del 95 % (bootstrap estacionario, bloque 21) de C1 - C2 en EUR."""
    if not calidad["datos_suficientes"]:
        return "Inconcluso", "la calidad o cobertura de los datos no alcanza los mínimos del preregistro: " + "; ".join(calidad["incumplidos"])
    lo, hi = ic_eur
    if dif_final_eur > 0 and lo > 0:
        if superv_b_mediana_menos_c2 > 0:
            return "Ventaja respaldada", "C1 > C2, el intervalo del 95 % excluye el cero y la ventaja resiste el escenario B de supervivencia"
        return "Inconcluso", "C1 > C2 con intervalo positivo, pero la ventaja desaparece en el escenario B de supervivencia"
    if dif_final_eur < 0 and hi < 0:
        return "Resultado desfavorable", "C1 < C2 y el intervalo del 95 % excluye el cero"
    return "Sin ventaja demostrada", "el intervalo del 95 % de C1 - C2 incluye el cero"


def main(priv22, priv):
    t0 = time.time()
    priv22, priv = Path(priv22), Path(priv)
    if priv.exists() and any(priv.iterdir()):
        sys.exit(f"{priv} ya tiene contenido: usa una carpeta nueva")
    priv.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    def log(msg):
        print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)

    log(f"periodo {PER.NOMBRE}: mails {PER.PRIMER_MAIL} a {PER.ULTIMO_MAIL}; salidas en {OUT.relative_to(REPO) if OUT.is_relative_to(REPO) else OUT}")
    alm = AlmacenF22(priv22 / "series", M.F22 / "precios" / "registro_splits.csv.gz")
    spy_s, iwm_s = alm("SPY"), alm("IWM")
    CAL = [d for d in spy_s.fechas if PER.CAL_INI <= d <= PER.CAL_FIN]
    FI = FiltroIWM(iwm_s.fechas, iwm_s.close_tr)
    est = [FI.tres_cierres(d)[0] for d in CAL]
    divs = defaultdict(list)
    for r in M.leer(priv22 / "registro_dividendos.csv.gz"):
        if CAL[0] <= r["fecha_ex"] <= CAL[-1]:
            divs[r["simbolo_yahoo"]].append((r["fecha_ex"], float(r["dividendo_nominal"])))
    divs = dict(divs)
    D = K.DatosF22(alm, CAL, divs)
    tipos = V.TiposBCE(F5.X0001)
    if INICIO < INICIO_ESTR:
        tl = TipoLibre(X0002, X0003)
        fuente_rf = "X0003 pre-€STR del BCE hasta el 30/09/2019 y X0002 €STR desde el 01/10/2019"
        if not tl.fechas or tl.fechas[0] > INICIO or not any(d < INICIO_ESTR for d in tl.fechas):  # respaldo del preregistro §8: facilidad de depósito del BCE
            tl = TipoLibre(X0002, X0003_DFR)
            fuente_rf = "X0003 facilidad de depósito del BCE hasta el 30/09/2019 (respaldo: sin pre-€STR) y X0002 €STR desde el 01/10/2019"
    else:
        tl = MT.ESTR(X0002)
        fuente_rf = "X0002 €STR del BCE (EST.B.EU000A2X2A25.WT)"
    rf = MT.rf_por_sesion(CAL, tl, INICIO)
    anios = MT._anios(INICIO, CAL[-1])

    # ---------------- señales de F2.3 (principal, sin analistas: A1 queda fuera de F2.8)
    filas23 = sorted(M.leer(M.F23 / "senales" / "senales_reconstruido_v3c.csv.gz"), key=lambda r: (r["dia_entrada"], r["mail"], r["ticker"]))
    principal = [r for r in filas23 if r["senal_principal"] == "True"]
    sen, omit = M.preparar_f22(principal, CAL)
    log(f"{len(principal)} señales principales, {len(sen)} al motor")

    resultados = {}

    def cartera(cod, cfg, sen_, omit_=(), coste=CONV, datos=None):
        """La misma cartera de F2.6 (cuenta EUR, conversión inicial, motor CORREGIDO, conciliación USD y EUR)."""
        datos = datos or D
        conv = V.conversion_inicial(CAPITAL_EUR, tipos, CAL[0], coste)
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
        eq = np.array([x["patrimonio_eur"] for x in libro])
        return {"codigo": cod, "res": res, "libro": libro, "conv": conv, "resumen": rs, "cfg": cfg, "eq": eq,
                "r": MT.rendimientos(eq, CAPITAL_EUR)}

    def medir(reg):
        res = reg["res"]
        pu = np.array([float(d["patrimonio"]) for d in res["dias"]])
        acc = np.array([float(d["posiciones"]) for d in res["dias"]])
        rsv = np.array([float(d.get("reserva", 0.0)) for d in res["dias"]])
        m, anual, meses = MT.metricas(CAL, reg["eq"], CAPITAL_EUR, rf, INICIO, exposicion=acc / pu)
        on = np.array([1.0 if d.get("activo_reserva") == "CSPX.L" else 0.0 for d in res["dias"]])
        m["exposicion_reserva_media"] = float((rsv / pu).mean())
        m["exposicion_renta_variable_media"] = float(((acc + rsv * on) / pu).mean())
        m["efectivo_medio_sobre_patrimonio"] = float((np.array([float(d["efectivo"]) for d in res["dias"]]) / pu).mean())
        u = reg["libro"][-1]
        m.update(patrimonio_final_eur=u["patrimonio_eur"], patrimonio_liquidable_final=u["patrimonio_liquidable_eur"],
                 capital_medio_en_acciones_usd=float(acc.mean()), capital_medio_en_reserva_usd=float(rsv.mean()),
                 coste_conversion_inicial_eur=reg["conv"]["coste_eur"], tipo_final=u["usd_por_eur"])
        sm = defaultdict(float)
        for f in res["flujo"]:
            sm[f[1]] += abs(f[2])
        m.update(comisiones_usd=sm["comisión"], retenciones_usd=sm["retención"], dividendos_cobrados_brutos_usd=sm["dividendo"])
        reg.update(metricas=m, anual=anual, meses=meses)
        resultados[reg["codigo"]] = reg
        log(f"{reg['codigo']}: {reg['eq'][-1]:.2f} EUR")
        return reg

    # ================= C1 y C2
    c1 = medir(cartera("C1", PRINCIPAL, sen, omit))
    c2 = medir(cartera("C2", PRINCIPAL, []))
    if PER.NOMBRE in ("desarrollo", "ensayo"):
        assert round(c1["eq"][-1], 2) == REF_DESARROLLO["C1"], c1["eq"][-1]
        assert round(c2["eq"][-1], 2) == REF_DESARROLLO["C2"], c2["eq"][-1]

    # ================= incremental C1 - C2 (métrica principal)
    dif = c1["eq"] - c2["eq"]
    ra, rb = c1["r"], c2["r"]
    boot = {str(L): MT.bootstrap(ra, rf, anios, L, REPS, SEMILLA, r2=rb) for L in (21, 63)}
    for L in boot.values():  # el bootstrap da la diferencia por EUR inicial: se pasa a EUR
        x = L["diferencia_patrimonio_final_por_eur_inicial"]
        L["diferencia_patrimonio_final_eur"] = {k: (v * CAPITAL_EUR if k != "prob_mayor_que_cero" else v) for k, v in x.items()}
    b = boot[str(BLOQUE_PRINCIPAL)]["diferencia_patrimonio_final_eur"]
    ic = (b["p2_5"], b["p97_5"])
    if PER.NOMBRE in ("desarrollo", "ensayo"):
        bc = boot["21"]["diferencia_cagr"]
        assert (bc["p2_5"], bc["p97_5"]) == (REF_DESARROLLO["C1_C2_b21_p2_5"], REF_DESARROLLO["C1_C2_b21_p97_5"]), bc
    sa, sb = c1["resumen"], c2["resumen"]
    inc = {
        "diferencia_final_mercado_eur": r2(dif[-1]),
        "diferencia_final_liquidable_eur": r2(c1["metricas"]["patrimonio_liquidable_final"] - c2["metricas"]["patrimonio_liquidable_final"]),
        "ic95_bloque_21_eur": [r2(ic[0]), r2(ic[1])],
        "diferencia_maxima_eur": r2(dif.max()), "fecha_diferencia_maxima": CAL[int(dif.argmax())],
        "diferencia_minima_eur": r2(dif.min()), "fecha_diferencia_minima": CAL[int(dif.argmin())],
        "sesiones_con_c1_por_encima": int((dif > 0).sum()), "sesiones": len(dif),
        "diferencia_cagr": c1["metricas"]["cagr"] - c2["metricas"]["cagr"],
        "diferencia_sharpe_estr": c1["metricas"]["sharpe_estr"] - c2["metricas"]["sharpe_estr"],
        "diferencia_maxima_caida": c1["metricas"]["maxima_caida"] - c2["metricas"]["maxima_caida"],
        "por_anio": [{"anio": x["periodo"], "c1": x["rentabilidad"], "c2": y["rentabilidad"], "diferencia": x["rentabilidad"] - y["rentabilidad"]}
                     for x, y in zip(c1["anual"], c2["anual"])],
        "newey_west_diferencia_rendimiento_diario": {str(L): MT.newey_west(ra - rb, L) for L in (21, 63)},
        "bootstrap": boot,
        "descomposicion_usd": {
            "diferencia_final_usd": r2(sa["patrimonio_final_usd"] - sb["patrimonio_final_usd"]),
            "resultado_operaciones_con_senal": sa["resultado_operaciones_usd"],
            "reserva_y_efectivo_de_c1_menos_de_c2": r2(sa["resultado_reserva_y_efectivo_usd"] - sb["resultado_reserva_y_efectivo_usd"]),
            "de_ello_comisiones_extra_de_reserva": r2(-(sa["comisiones_reserva_usd"] - sb["comisiones_reserva_usd"])),
            "capital_medio_fuera_de_la_reserva_usd": r2(c2["metricas"]["capital_medio_en_reserva_usd"] - c1["metricas"]["capital_medio_en_reserva_usd"]),
        },
    }
    log("incremental y bootstrap")

    # ================= operaciones de C1 (distribución, emisores, exceso agrupado por emisor y mes)
    ops = M.filas_operaciones(c1["res"], PRINCIPAL, {})
    M.escribir(priv / "C1_operaciones_completas.csv.gz", ops, M.CAMPOS_OP_PRIV)
    analisis_ops = F6.analizar_operaciones(ops, c1, D, CAL, priv)
    analisis_ops["emisores_independientes"] = len({str(int(o["cik"])) for o in ops})
    analisis_ops["emisores_con_una_operacion"] = sum(1 for v in Counter(str(int(o["cik"])) for o in ops).values() if v == 1)
    analisis_ops["senales_principales"] = len(principal)
    analisis_ops["senales_con_filtro_activado"] = sum(1 for r in principal if r["filtro_iwm_tres_cierres"] == "True")
    analisis_ops["operaciones"] = len(ops)
    analisis_ops["resultado_neto_operaciones_usd"] = sa["resultado_operaciones_usd"]
    analisis_ops["comisiones_operaciones_usd"] = sa["comisiones_operaciones_usd"]

    # ================= supervivencia (escenarios B y C de F2.6, mismos supuestos)
    superv = F6.supervivencia(lambda cod, cfg, sen_, omit_=(), coste=CONV, datos=None: cartera(cod, cfg, sen_, omit_, coste, datos),
                              sen, omit, analisis_ops["p25_por_anio"], alm, divs, CAL, priv, resultados, t0)

    # ================= costes: equilibrio por orden frente a C2 (descriptivo)
    costes = F6.equilibrio_costes(lambda cod, cfg, sen_, omit_=(): cartera(cod, cfg, sen_, omit_), F6.medir_rapido, sen, omit)
    log("costes")

    # ================= sensibilidad del hueco de reserva (solo si el periodo empieza antes de IB01.L)
    hueco = None
    if CAL[0] < INICIO_IB01:
        ib01, bil = alm("IB01.L"), alm("BIL")

        def alm_emp(sym):
            return SerieEmpalmada(ib01, bil, INICIO_IB01) if sym == "IB01.L" else alm(sym)
        D_emp = K.DatosF22(alm_emp, CAL, divs)
        a_ = cartera("C1_BIL", PRINCIPAL, sen, omit, datos=D_emp)
        b_ = cartera("C2_BIL", PRINCIPAL, [], datos=D_emp)
        sesiones_hueco = sum(1 for d, e in zip(CAL, est) if d < INICIO_IB01 and not e)
        hueco = {"sesiones_con_filtro_desactivado_antes_de_IB01": sesiones_hueco,
                 "principal": "efectivo USD sin remunerar hasta el 20/02/2019 (el motor no da orden sin precio de IB01.L)",
                 "sensibilidad": "BIL empalmado por rendimiento total hasta el 20/02/2019, IB01.L después",
                 "c1_eur": a_["eq"][-1], "c2_eur": b_["eq"][-1], "c1_menos_c2_eur": r2(a_["eq"][-1] - b_["eq"][-1]),
                 "conciliacion_ok": F6.ok(a_["resumen"]) and F6.ok(b_["resumen"])}
        log("sensibilidad del hueco de reserva")

    # ================= contrastes secundarios A y B (exploratorios, F2.7: no cambian el veredicto)
    secundarios = contrastes_secundarios(filas23, principal, sen, omit, ops, CAL, FI, iwm_s, cartera, c2, rf, anios, D, log)
    if PER.NOMBRE in ("desarrollo", "ensayo"):
        assert secundarios["A"]["subcartera"]["diferencia_frente_a_c2_eur"] == REF_DESARROLLO["A"], secundarios["A"]["subcartera"]
        assert secundarios["B"]["subcartera"]["diferencia_frente_a_c2_eur"] == REF_DESARROLLO["B"], secundarios["B"]["subcartera"]

    # ================= calidad de datos y veredicto
    calidad = calidad_datos(c1, c2, superv)
    v, motivo = veredicto(inc["diferencia_final_mercado_eur"], ic, calidad, superv["B"]["menos_c2_eur_mediana"])
    log(f"veredicto: {v}")

    escribir_salidas(CAL, rf, fuente_rf, anios, resultados, inc, analisis_ops, superv, costes, hueco, secundarios, calidad, v, motivo, t0)


def contrastes_secundarios(filas23, principal, sen, omit, ops, CAL, FI, iwm_s, cartera, c2, rf, anios, D, log):
    """A: margen de IWM sobre su media de 200 sesiones de más del 10 % (filtro activado). B: CFO u otro directivo (jerarquía
    fija de F2.7). Subcartera con solo las señales del grupo frente a C2 y exceso por operación agrupado por emisor y mes."""
    claves = {(r["mail"], r["ticker"]) for r in principal}
    fichas = {(r["mail"], r["ticker"]): r for r in leer_gz(M.F23 / "fichas" / "fichas_v3c_motor.csv.gz") if (r["mail"], r["ticker"]) in claves}
    ids = set()
    for f in fichas.values():
        ids.update(x for x in f["compras"].split(";") if x)
    cargos = {r["id_linea"]: r["cargos"] for r in leer_gz(F21 / "lineas_P_clasificadas.csv.gz") if r["id_linea"] in ids}
    assert ids <= set(cargos), "faltan líneas de compra de alguna señal"
    grupo = {}
    for r in principal:
        k = (r["mail"], r["ticker"])
        dia = r["dia_entrada"]
        j = next(q for q in range(len(iwm_s.fechas) - 1, -1, -1) if iwm_s.fechas[q] < dia)
        margen = FI.cierre[j] / FI.sma[j] - 1
        a = r["filtro_iwm_tres_cierres"] == "True" and not margen < 0.10
        b = F7.tipo_insider([cargos[x] for x in fichas[k]["compras"].split(";") if x]) == "CFO u otro directivo"
        grupo[k] = {"A": a, "B": b}
    cspx = D.serie("CSPX.L")
    exc_op = {}
    for o in ops:
        i = CAL.index(o["entrada"])
        j = CAL.index(o["salida"]) if o["salida"] else len(CAL) - 1
        po = next((cspx["open"][q] for q in range(i, j + 1) if cspx["open"][q] > 0), None)
        pc = next((cspx["close"][q] for q in range(j, i - 1, -1) if cspx["close"][q] > 0), None)
        if po is None or pc is None:
            continue
        bruto = (float(o["precio_salida"]) * float(o["acciones_salida"]) + float(o["dividendos_devengados"]) + float(o["efectivo_por_fracciones"])) \
            / (float(o["precio_entrada"]) * float(o["acciones_entrada"])) - 1
        exc_op[(o["mail"], o["ticker"])] = (bruto - (pc / po - 1), str(int(o["cik"])), o["entrada"][:7])
    out = {}
    nombres = {"A": "Margen de IWM sobre su media de 200 sesiones de más del 10 %",
               "B": "Compras de CFO u otros directivos (sin el grupo de solo consejeros)"}
    for g in ("A", "B"):
        kg = {k for k, v in grupo.items() if v[g]}
        sen_g = [s for s in sen if s["clave"] in kg]
        ops_g = [o for o in ops if (o["mail"], o["ticker"]) in kg]
        x = [exc_op[(o["mail"], o["ticker"])] for o in ops_g if (o["mail"], o["ticker"]) in exc_op]
        fila = {"nombre": nombres[g], "senales": len(kg), "operaciones_en_c1": len(ops_g),
                "emisores": len({e for _, e, _ in x}), "meses_de_entrada": len({m for _, _, m in x})}
        sub = cartera("S" + g, PRINCIPAL, sen_g) if sen_g else None
        if sub is not None:
            mg, _, _ = MT.metricas(CAL, sub["eq"], CAPITAL_EUR, rf, INICIO)
            st = {"final_eur": sub["eq"][-1], "diferencia_frente_a_c2_eur": r2(sub["eq"][-1] - c2["eq"][-1]),
                  "diferencia_liquidable_frente_a_c2_eur": r2(sub["libro"][-1]["patrimonio_liquidable_eur"] - c2["libro"][-1]["patrimonio_liquidable_eur"]),
                  "operaciones": sub["resumen"]["operaciones"], "cagr": mg["cagr"], "sharpe_estr": mg["sharpe_estr"],
                  "maxima_caida": mg["maxima_caida"], "sesiones_por_encima_de_c2": int((sub["eq"] > c2["eq"]).sum()),
                  "conciliacion_ok": F6.ok(sub["resumen"]), "bootstrap": {}}
            for L in (21, 63):
                bb = MT.bootstrap(sub["r"], rf, anios, L, REPS, SEMILLA, r2=c2["r"])
                st["bootstrap"][str(L)] = {"diferencia_cagr": bb["diferencia_cagr"],
                                           "diferencia_patrimonio_final_eur": {k: (v * CAPITAL_EUR if k != "prob_mayor_que_cero" else v)
                                                                               for k, v in bb["diferencia_patrimonio_final_por_eur_inicial"].items()}}
            fila["subcartera"] = st
            fila["operaciones"] = st["operaciones"]
        if len(x) > 1:
            ag = MT.media_agrupada(np.array([e for e, _, _ in x]), [c for _, c, _ in x], [m for _, _, m in x])
            se = ag.get("error_tipico_dos_vias")
            fila["exceso_por_operacion_agrupado"] = {**ag, "ic95": [ag["media"] - 1.96 * se, ag["media"] + 1.96 * se] if se else None,
                                                     "p": MT.p_normal(ag.get("t_dos_vias"))}
        n_ops = fila.get("operaciones", 0)
        fila["muestra_suficiente"] = n_ops >= MIN_OPS and fila["emisores"] >= MIN_EMISORES and fila["meses_de_entrada"] >= MIN_MESES
        fila["nota"] = "Exploratorio: no cambia el veredicto, no justifica cambios de parámetros ni crea una versión nueva."
        out[g] = fila
        log(f"contraste secundario {g}: {fila.get('subcartera', {}).get('diferencia_frente_a_c2_eur')}")
    return out


def calidad_datos(c1, c2, superv):
    """Mínimos del preregistro (§7). Cobertura: fichas v3c sin serie verificada sobre el total de fichas v3c."""
    rs = json.loads((M.F23 / "senales" / "resumen_senales.json").read_text())["reconstruido"]
    total = rs["fichas"]
    aus = superv["fichas_ausentes"]
    inc = []
    if c1["resumen"]["operaciones"] < MIN_OPERACIONES_C1:
        inc.append(f"C1 con {c1['resumen']['operaciones']} operaciones (mínimo {MIN_OPERACIONES_C1})")
    if aus / total > MAX_PARTE_FICHAS_AUSENTES:
        inc.append(f"{aus} de {total} fichas v3c sin serie verificada (máximo {MAX_PARTE_FICHAS_AUSENTES:.0%})")
    if not (F6.ok(c1["resumen"]) and F6.ok(c2["resumen"])):
        inc.append("diferencias de conciliación sin explicar en C1 o C2")
    return {"fichas_v3c": total, "fichas_sin_serie_verificada": aus, "parte_sin_serie": aus / total,
            "por_estado": rs["por_estado"], "operaciones_c1": c1["resumen"]["operaciones"],
            "conciliacion_c1_ok": F6.ok(c1["resumen"]), "conciliacion_c2_ok": F6.ok(c2["resumen"]),
            "datos_suficientes": not inc, "incumplidos": inc}


def escribir_salidas(CAL, rf, fuente_rf, anios, resultados, inc, analisis_ops, superv, costes, hueco, secundarios, calidad, v, motivo, t0):
    comps = ["C1", "C2"]
    tabla = []
    for c in comps:
        R = resultados[c]
        fila = {"codigo": c, "nombre": {"C1": "Stonks Reconstruido principal", "C2": "Solo reserva: mismo filtro, órdenes y costes"}[c]}
        fila.update({k: (r6(x) if isinstance(x, float) else x) for k, x in R["metricas"].items()})
        fila["operaciones"] = R["resumen"]["operaciones"]
        fila["ordenes_totales"] = R["resumen"].get("ordenes_totales", "")
        fila["conciliacion_ok"] = F6.ok(R["resumen"])
        tabla.append(fila)
    M.escribir(OUT / "c1_c2.csv", tabla, list(tabla[0].keys()))
    M.escribir(OUT / "patrimonio_eur_diario.csv",
               [{"fecha": d, "rf_devengo": r6(rf[i]), "filtro": resultados["C1"]["res"]["dias"][i]["filtro"],
                 **{c: resultados[c]["libro"][i]["patrimonio_eur"] for c in comps},
                 **{c + "_liquidable": resultados[c]["libro"][i]["patrimonio_liquidable_eur"] for c in comps}} for i, d in enumerate(CAL)],
               ["fecha", "rf_devengo", "filtro"] + comps + [c + "_liquidable" for c in comps])
    M.escribir(OUT / "rentabilidad_anual.csv", [{"anio": x["periodo"], **{c: r6(resultados[c]["anual"][k]["rentabilidad"]) for c in comps}}
                                                for k, x in enumerate(resultados["C1"]["anual"])], ["anio"] + comps)
    M.escribir(OUT / "rentabilidad_mensual.csv", [{"mes": x["periodo"], **{c: r6(resultados[c]["meses"][k]["rentabilidad"]) for c in comps}}
                                                  for k, x in enumerate(resultados["C1"]["meses"])], ["mes"] + comps)
    M.escribir(OUT / "costes_punto_de_equilibrio.csv", costes["puntos"], ["pb_por_lado_acciones", "c1_menos_c2_eur"])
    for c in comps:
        R = resultados[c]
        M.escribir(OUT / "libros" / f"{c}_libro_diario_eur.csv", R["libro"], F5.CAMPOS_EUR)
        fl = [{"fecha": f[0], "tipo": f[1], "importe": round(float(f[2]), 2), "referencia": f[3]} for f in R["res"]["flujo"]]
        M.escribir(OUT / "libros" / f"{c}_diario_efectivo.csv.gz", fl, ["fecha", "tipo", "importe", "referencia"])
    resumen = {
        "periodo": {"nombre": PER.NOMBRE, "primer_mail": str(PER.PRIMER_MAIL), "ultimo_mail": str(PER.ULTIMO_MAIL),
                    "aportacion": INICIO, "primera_sesion": CAL[0], "ultima_sesion": CAL[-1], "sesiones": len(CAL), "anios": anios},
        "tipo_libre_de_riesgo": {"fuente": fuente_rf, "convencion": "act/360, días naturales entre sesiones",
                                 "devengo_acumulado": float(np.prod(1 + rf) - 1)},
        "veredicto": {"categoria": v, "motivo": motivo, "regla": "PREREGISTRO_F28.md §6",
                      "metrica_principal_c1_menos_c2_eur": inc["diferencia_final_mercado_eur"],
                      "ic95_bloque_21_eur": inc["ic95_bloque_21_eur"],
                      "supervivencia_B_mediana_menos_c2_eur": superv["B"]["menos_c2_eur_mediana"]},
        "calidad_datos": calidad,
        "C1": {"resumen": resultados["C1"]["resumen"], "metricas": resultados["C1"]["metricas"], "conversion": resultados["C1"]["conv"]},
        "C2": {"resumen": resultados["C2"]["resumen"], "metricas": resultados["C2"]["metricas"], "conversion": resultados["C2"]["conv"]},
        "incremental_C1_C2": inc, "operaciones_C1": analisis_ops, "supervivencia": superv, "costes": costes,
        "hueco_reserva_IB01": hueco, "contrastes_secundarios": secundarios,
    }
    (OUT / "resumen_f28.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False, default=M._fmt) + "\n")
    print(f"[{time.time() - t0:6.0f}s] fin", flush=True)
    print(json.dumps({"C1": round(resultados["C1"]["eq"][-1], 2), "C2": round(resultados["C2"]["eq"][-1], 2),
                      "C1-C2": inc["diferencia_final_mercado_eur"], "ic95": inc["ic95_bloque_21_eur"], "veredicto": v}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
