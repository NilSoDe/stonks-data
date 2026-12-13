"""F2.7: robustez por grupos de Stonks Reconstruido y revisión de los 12 sesgos, con los criterios fijados de antemano
en fase2/f27/CRITERIOS_F27.md (commit 120c5b4). No cambia parámetros, filtros, reglas ni tamaño; no elige grupos por su
rentabilidad; no lee el periodo sellado. La versión con analistas va en tablas aparte (análisis separado, D6).

Por grupo: estadística de las operaciones de C1 (distribución, acierto, exceso frente a la reserva con error agrupado por
emisor y mes), subcartera con solo las señales del grupo frente a C2 (bootstrap 21/63 de la diferencia diaria, costes
de 25 y 50 pb por lado en acciones) y C1 sin el grupo (aportación marginal). Además, regresión descriptiva del exceso
por operación sobre todas las dimensiones, diagnóstico de selección con la rentabilidad hipotética de todas las señales
(ejecutadas o no) y las magnitudes de los 12 sesgos.

Uso: python3 -I f27_robustez.py <carpeta privada F2.2> <carpeta privada F2.3> <carpeta privada nueva F2.7>
"""
import csv
import gzip
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f24_cartera as M  # noqa: E402
import f25_eur as F5  # noqa: E402
import f26_resultados as F6  # noqa: E402
from motor import cartera as K  # noqa: E402
from motor import divisa as V  # noqa: E402
from motor import metricas as MT  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402

A = REPO / "auditoria"
OUT = A / "fase2" / "f27"
F21 = A / "fase2" / "f21"
ENTIDADES = A / "datos_fase1" / "S0002" / "edgar" / "entidades.csv.gz"
AFINADO = REPO / "backtest" / "out" / "afinado.json"
CAPITAL_EUR = F5.CAPITAL_EUR
CONV = F5.COSTE_CONVERSION
PRINCIPAL = dict(F5.PRINCIPAL)
INICIO = F6.INICIO
SEMILLA = F6.SEMILLA
REPS = F6.REPS
MIN_OPS, MIN_EMISORES, MIN_MESES = 30, 20, 12
NY = ZoneInfo("America/New_York")
r2, r6 = F6.r2, F6.r6

# dimensiones y grupos en el orden fijado en CRITERIOS_F27.md
DIMS = [
    ("anio", "Año de entrada", ["2021", "2022", "2023", "2024", "2025", "2026"]),
    ("tendencia", "Régimen: SPY frente a su media de 200 sesiones", ["por encima", "por debajo"]),
    ("volatilidad", "Régimen: volatilidad de SPY a 21 sesiones", ["menos de 15 %", "15 % a 25 %", "más de 25 %"]),
    ("margen_iwm", "Régimen: margen de IWM sobre su media de 200 sesiones", ["0 % a 5 %", "5 % a 10 %", "más de 10 %", "filtro desactivado"]),
    ("capitalizacion", "Capitalización XBRL", ["menos de 300 M USD", "300 M a 2.000 M USD", "2.000 M a 10.000 M USD", "más de 10.000 M USD", "no verificable"]),
    ("liquidez", "Volumen medio diario", ["0,5 M a 1 M USD", "1 M a 5 M USD", "5 M a 20 M USD", "más de 20 M USD"]),
    ("sector", "Sector (oficina de la SEC)", None),
    ("tipo_insider", "Tipo de insider", ["CEO o presidente", "CFO u otro directivo", "solo consejeros", "solo titulares del 10 %", "sin dato"]),
    ("importe", "Importe de la compra", ["100 k a 250 k USD", "250 k a 1 M USD", "1 M a 5 M USD", "más de 5 M USD"]),
    ("n_insiders", "Número de insiders", ["1", "2", "3 o más"]),
    ("cap_xbrl", "Calidad: capitalización XBRL", ["verificada", "no verificable"]),
    ("salto", "Calidad: salto de precio no verificable", ["no", "sí"]),
    ("identidad", "Calidad: identidad de F2.2", None),
    ("alertas", "Calidad: alertas de datos de la señal", ["sin alertas", "con alertas"]),
    ("emisor", "Emisor: primera señal o repetida", ["primera señal del emisor", "señal repetida del emisor"]),
]
DIMS_REGRESION = ["anio", "volatilidad", "margen_iwm", "capitalizacion", "liquidez", "sector", "tipo_insider", "importe", "n_insiders"]
RE_CEO = re.compile(r"\bCEO\b|CHIEF EXECUTIVE|(?<!VICE )(?<!VICE-)PRESIDENT")


def leer_gz(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def tramo(x, cortes, nombres):
    for c, nm in zip(cortes, nombres):
        if x < c:
            return nm
    return nombres[-1]


def tipo_insider(cargos):
    """Jerarquía fija de CRITERIOS_F27.md §2 sobre los cargos de los declarantes de las compras de la señal."""
    partes = [p.strip() for c in cargos for p in c.split("|")]
    titulos, dir_, diez = [], False, False
    for p in partes:
        for t in (x.strip() for x in p.split(",")):
            if not t:
                continue
            if t == "Dir":
                dir_ = True
            elif t == "10%":
                diez = True
            else:
                titulos.append(t.upper())
    if any(RE_CEO.search(t) for t in titulos):
        return "CEO o presidente"
    if titulos:
        return "CFO u otro directivo"
    if dir_:
        return "solo consejeros"
    if diez:
        return "solo titulares del 10 %"
    return "sin dato"


def main(priv22, priv23, priv27):
    t0 = time.time()
    priv22, priv23, priv27 = Path(priv22), Path(priv23), Path(priv27)
    if priv27.exists() and any(priv27.iterdir()):
        sys.exit(f"{priv27} ya tiene contenido: usa una carpeta nueva")
    priv27.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    def log(msg):
        print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)

    # ---------------- datos y motor (igual que F2.6)
    alm = AlmacenF22(priv22 / "series", M.F22 / "precios" / "registro_splits.csv.gz")
    spy_s, iwm_s = alm("SPY"), alm("IWM")
    CAL = [d for d in spy_s.fechas if "2021-10-01" <= d <= "2026-09-30"]
    FI = FiltroIWM(iwm_s.fechas, iwm_s.close_tr)
    est = [FI.tres_cierres(d)[0] for d in CAL]
    divs = defaultdict(list)
    for r in M.leer(priv22 / "registro_dividendos.csv.gz"):
        if CAL[0] <= r["fecha_ex"] <= CAL[-1]:
            divs[r["simbolo_yahoo"]].append((r["fecha_ex"], float(r["dividendo_nominal"])))
    D = K.DatosF22(alm, CAL, dict(divs))
    tipos = V.TiposBCE(F5.X0001)
    rf = MT.rf_por_sesion(CAL, MT.ESTR(F6.X0002), INICIO)
    anios = MT._anios(INICIO, CAL[-1])

    filas23 = sorted(M.leer(M.F23 / "senales" / "senales_reconstruido_v3c.csv.gz"), key=lambda r: (r["dia_entrada"], r["mail"], r["ticker"]))
    rev = {(r["mail"], r["ticker"]): r["revision"] for r in M.leer(M.F23 / "eventos" / "revision_saltos_y_eventos.csv")
           if r["origen"] == "Reconstruido principal"}
    principal = [r for r in filas23 if r["senal_principal"] == "True"]
    con_anal = [r for r in filas23 if r["senal_con_analistas"] == "True"]
    sen, omit = M.preparar_f22(principal, CAL)
    sen_a, omit_a = M.preparar_f22(con_anal, CAL)
    assert len(principal) == 3495

    # ---------------- atributos por señal (solo información anterior a la apertura de entrada)
    claves = {(r["mail"], r["ticker"]) for r in principal} | {(r["mail"], r["ticker"]) for r in con_anal}
    priv_sen = {(r["mail"], r["ticker"]): r for r in leer_gz(priv23 / "senales_reconstruido_v3c_completo.csv.gz")
                if (r["mail"], r["ticker"]) in claves}
    sector = {}
    for r in leer_gz(ENTIDADES):
        sector[str(int(r["cik"]))] = (r["ownerOrg"] or "sin oficina asignada").strip()
    fichas = {(r["mail"], r["ticker"]): r for r in leer_gz(M.F23 / "fichas" / "fichas_v3c_motor.csv.gz") if (r["mail"], r["ticker"]) in claves}
    ids = set()
    for f in fichas.values():
        ids.update(x for x in f["compras"].split(";") if x)
    cargos = {}
    for r in leer_gz(F21 / "lineas_P_clasificadas.csv.gz"):
        if r["id_linea"] in ids:
            cargos[r["id_linea"]] = r["cargos"]
    assert ids <= set(cargos), "faltan líneas de compra de alguna señal"

    def previa(serie, dia):
        i = next(k for k in range(len(serie.fechas) - 1, -1, -1) if serie.fechas[k] < dia)
        return i

    spy_tr = spy_s.close_tr
    cs = np.cumsum(np.insert(spy_tr, 0, 0.0))
    atr = {}
    vistos = set()
    for r in sorted((r for r in filas23 if (r["mail"], r["ticker"]) in claves), key=lambda r: (r["dia_entrada"], r["mail"], r["ticker"])):
        k = (r["mail"], r["ticker"])
        p = priv_sen[k]
        f = fichas[k]
        dia = r["dia_entrada"]
        i = previa(spy_s, dia)
        sma_spy = (cs[i + 1] - cs[i - 199]) / 200
        lr = np.diff(np.log(spy_tr[i - 21:i + 1]))
        vol = float(lr.std(ddof=1) * math.sqrt(252))
        j = previa(iwm_s, dia)
        margen = FI.cierre[j] / FI.sma[j] - 1
        filtro_on = r["filtro_iwm_tres_cierres"] == "True"
        sin_cap = "MARKET_CAP_UNAVAILABLE" in r["alertas"]
        cap = float(p["market_cap_num"]) if p["market_cap_num"] not in ("", "None") else None
        dv = float(p["dollar_volume"]) if p["dollar_volume"] not in ("", "None") else None
        ni = int(f["n_insiders"])
        cik = str(int(r["cik"]))
        a = {
            "anio": dia[:4],
            "tendencia": "por encima" if spy_tr[i] > sma_spy else "por debajo",
            "volatilidad": tramo(vol, [0.15, 0.25], ["menos de 15 %", "15 % a 25 %", "más de 25 %"]),
            "margen_iwm": "filtro desactivado" if not filtro_on else tramo(margen, [0.05, 0.10], ["0 % a 5 %", "5 % a 10 %", "más de 10 %"]),
            "capitalizacion": "no verificable" if (sin_cap or cap is None) else
            tramo(cap, [300e6, 2e9, 10e9], ["menos de 300 M USD", "300 M a 2.000 M USD", "2.000 M a 10.000 M USD", "más de 10.000 M USD"]),
            "liquidez": "sin dato" if dv is None else tramo(dv, [1e6, 5e6, 20e6], ["0,5 M a 1 M USD", "1 M a 5 M USD", "5 M a 20 M USD", "más de 20 M USD"]),
            "sector": sector.get(cik, "sin dato en submissions"),
            "tipo_insider": tipo_insider([cargos[x] for x in f["compras"].split(";") if x]),
            "importe": tramo(float(r["total_value"]), [250e3, 1e6, 5e6], ["100 k a 250 k USD", "250 k a 1 M USD", "1 M a 5 M USD", "más de 5 M USD"]),
            "n_insiders": "3 o más" if ni >= 3 else str(ni),
            "cap_xbrl": "no verificable" if sin_cap else "verificada",
            "salto": "sí" if rev.get(k) == "señal depende de un salto no verificable" else "no",
            "identidad": r["estado_identidad_F22"] or "sin estado",
            "alertas": "con alertas" if r["alertas"].strip() else "sin alertas",
            "emisor": "señal repetida del emisor" if cik in vistos else "primera señal del emisor",
            # valores privados (no se publican por señal)
            "_cap": cap, "_dv": dv, "_vol": vol, "_margen": margen, "_cik": cik,
        }
        atr[k] = a
        if r["senal_principal"] == "True":
            vistos.add(cik)
    # el orden "primera señal / repetida" se fija sobre las señales principales; en A1 se usa la misma etiqueta
    grupos_dim = {}
    for dim, _, orden in DIMS:
        presentes = sorted({atr[k][dim] for k in atr})
        grupos_dim[dim] = (orden + [g for g in presentes if g not in orden]) if orden else presentes
    log(f"atributos de {len(atr)} señales")

    # ---------------- motor
    def cartera(sen_, cfg=PRINCIPAL, omit_=()):
        reg = F6_cartera(sen_, cfg, omit_)
        return reg

    def F6_cartera(sen_, cfg, omit_):
        conv = V.conversion_inicial(CAPITAL_EUR, tipos, CAL[0], CONV)
        res = K.simular([dict(s) for s in sen_], D, cfg, est, conv["usd"])
        libro = V.libro_eur(res["dias"], tipos, conv, CONV)
        rs = M.resumen(res, len(sen_), list(omit_))
        rs.update(F5.ordenes_y_costes(res, set(cfg.get("activos_reserva", ("SPY", "BIL")))))
        old = M.CAP
        M.CAP = conv["usd"]
        try:
            rs["conciliacion_usd"] = M.conciliar(res, D, cfg)
        finally:
            M.CAP = old
        rs["conciliacion_eur"] = V.conciliar_eur(libro, conv)
        eq = np.array([x["patrimonio_eur"] for x in libro])
        return {"res": res, "libro": libro, "resumen": rs, "eq": eq, "r": MT.rendimientos(eq, CAPITAL_EUR), "conv": conv}

    c1 = cartera(sen, omit_=omit)
    assert round(c1["eq"][-1], 2) == 12595.48, c1["eq"][-1]
    c2 = cartera([])
    a1 = cartera(sen_a, omit_=omit_a)
    assert round(a1["eq"][-1], 2) == 18489.17, a1["eq"][-1]
    log("C1, C2 y A1 reproducidos")
    conciliaciones = {"C1": F6.ok(c1["resumen"]), "C2": F6.ok(c2["resumen"]), "A1": F6.ok(a1["resumen"])}

    # ---------------- operaciones con su exceso frente a la reserva activa (CSPX.L) en la misma ventana
    cspx = D.serie("CSPX.L")

    def operaciones(reg):
        ops = M.filas_operaciones(reg["res"], PRINCIPAL, {})
        for o in ops:
            i = CAL.index(o["entrada"])
            j = CAL.index(o["salida"]) if o["salida"] else len(CAL) - 1
            po = next((cspx["open"][q] for q in range(i, j + 1) if cspx["open"][q] > 0), None)
            pc = next((cspx["close"][q] for q in range(j, i - 1, -1) if cspx["close"][q] > 0), None)
            bruto = (float(o["precio_salida"]) * float(o["acciones_salida"]) + float(o["dividendos_devengados"]) + float(o["efectivo_por_fracciones"])) \
                / (float(o["precio_entrada"]) * float(o["acciones_entrada"])) - 1
            o["_bruta"] = bruto
            o["_reserva"] = pc / po - 1
            o["_exceso"] = bruto - (pc / po - 1)
            o["_clave"] = (o["mail"], o["ticker"])
        return ops

    ops_c1, ops_a1 = operaciones(c1), operaciones(a1)
    omitidas = {"C1": c1["res"]["omitidas"], "A1": a1["res"]["omitidas"]}

    def stats_ops(ops, senales_g, omit_g):
        out = {"senales": len(senales_g), "operaciones": len(ops)}
        mot = Counter(o["motivo"] for o in omit_g)
        out["no_ejecutadas_por_motivo"] = dict(sorted(mot.items()))
        if not ops:
            out.update(emisores=0, meses=0, muestra_suficiente=False)
            return out
        pct = np.array([float(o["resultado_pct"]) for o in ops])
        exc = np.array([o["_exceso"] for o in ops])
        emis = [str(int(o["cik"])) for o in ops]
        meses = [o["entrada"][:7] for o in ops]
        anios_ = Counter(o["entrada"][:4] for o in ops)
        out.update(
            emisores=len(set(emis)), meses=len(set(meses)),
            resultado_neto_usd=float(sum(float(o["resultado_usd"]) for o in ops)),
            comisiones_usd=float(sum(float(o["comision_entrada"]) + float(o["comision_salida"]) for o in ops)),
            capital_medio_por_operacion_usd=float(np.mean([float(o["importe_compra_con_comision"]) for o in ops])),
            rentabilidad_neta=MT.distribucion(pct) if len(pct) > 1 else {"n": 1, "media": float(pct[0])},
            exceso_bruto_frente_a_reserva=MT.distribucion(exc) if len(exc) > 1 else {"n": 1, "media": float(exc[0])},
            parte_en_el_anio_con_mas_operaciones=max(anios_.values()) / len(ops),
            anio_con_mas_operaciones=max(sorted(anios_), key=lambda a: anios_[a]),
        )
        if len(exc) > 1:
            ag = MT.media_agrupada(exc, emis, meses)
            se = ag.get("error_tipico_dos_vias")
            out["exceso_agrupado"] = {**ag, "ic95": [ag["media"] - 1.96 * se, ag["media"] + 1.96 * se] if se else None,
                                      "p": MT.p_normal(ag.get("t_dos_vias"))}
        out["muestra_suficiente"] = len(ops) >= MIN_OPS and out["emisores"] >= MIN_EMISORES and out["meses"] >= MIN_MESES
        return out

    def metr(reg):
        m, _, _ = MT.metricas(CAL, reg["eq"], CAPITAL_EUR, rf, INICIO,
                              exposicion=np.array([float(d["posiciones"]) / float(d["patrimonio"]) for d in reg["res"]["dias"]]))
        return m

    def subcartera(sen_g, sen_todas, base):
        """Subcartera del grupo frente a C2 y aportación marginal dentro de la cartera completa."""
        claves_g = {s["clave"] for s in sen_g}
        g = cartera(sen_g)
        mg = metr(g)
        out = {"final_eur": r2(g["eq"][-1]), "liquidable_eur": g["libro"][-1]["patrimonio_liquidable_eur"],
               "diferencia_frente_a_c2_eur": r2(g["eq"][-1] - c2["eq"][-1]),
               "diferencia_liquidable_frente_a_c2_eur": r2(g["libro"][-1]["patrimonio_liquidable_eur"] - c2["libro"][-1]["patrimonio_liquidable_eur"]),
               "cagr": mg["cagr"], "volatilidad": mg["volatilidad_anual"], "maxima_caida": mg["maxima_caida"], "sharpe_estr": mg["sharpe_estr"],
               "exposicion_media": mg.get("exposicion_media"), "operaciones": g["resumen"]["operaciones"],
               "comisiones_usd": g["resumen"]["comisiones_totales_usd"],
               "capital_medio_en_acciones_usd": g["resumen"]["posiciones_medias_usd"],
               "sesiones_por_encima_de_c2": int((g["eq"] > c2["eq"]).sum())}
        out["bootstrap"] = {}
        for L in (21, 63):
            b = MT.bootstrap(g["r"], rf, anios, L, REPS, SEMILLA, r2=c2["r"])
            out["bootstrap"][str(L)] = {"diferencia_cagr": b["diferencia_cagr"], "diferencia_sharpe_estr": b["diferencia_sharpe_estr"]}
        pmas = out["bootstrap"]["21"]["diferencia_cagr"]["prob_mayor_que_cero"]
        out["p_bootstrap_21"] = float(min(1.0, 2 * min(pmas, 1 - pmas)))
        for pb in (25, 50):
            x = cartera(sen_g, {**PRINCIPAL, "deslizamiento_acciones_pb": pb})
            out[f"diferencia_frente_a_c2_con_{pb}_pb_eur"] = r2(x["eq"][-1] - c2["eq"][-1])
            out.setdefault("conciliacion_ok", True)
            out["conciliacion_ok"] = out["conciliacion_ok"] and F6.ok(x["resumen"])
        sin = cartera([s for s in sen_todas if s["clave"] not in claves_g])
        out["base_sin_el_grupo_eur"] = r2(sin["eq"][-1])
        out["aportacion_marginal_eur"] = r2(base["eq"][-1] - sin["eq"][-1])
        out["conciliacion_ok"] = out["conciliacion_ok"] and F6.ok(g["resumen"]) and F6.ok(sin["resumen"])
        return out

    def por_grupos(cod, sen_x, filas_x, ops_x, omit_sim, omit_pre, base):
        filas = []
        for dim, nombre, _ in DIMS:
            for gname in grupos_dim[dim]:
                sen_g = [s for s in sen_x if atr[s["clave"]][dim] == gname]
                filas_g = [r for r in filas_x if atr[(r["mail"], r["ticker"])][dim] == gname]
                if not filas_g:
                    continue
                kg = {(r["mail"], r["ticker"]) for r in filas_g}
                ops_g = [o for o in ops_x if o["_clave"] in kg]
                om = [o for o in omit_sim if o["clave"] in kg] + [{"motivo": o["motivo"].split(":")[0]} for o in omit_pre if o["clave"] in kg]
                st = stats_ops(ops_g, filas_g, om)
                fila = {"cartera": cod, "dimension": dim, "nombre_dimension": nombre, "grupo": gname, **st}
                if sen_g and ops_g:
                    fila["subcartera"] = subcartera(sen_g, sen_x, base)
                filas.append(fila)
            log(f"{cod}: {dim}")
        # pruebas múltiples: exceso por operación y diferencia de la subcartera
        for clave_p, getter in (("exceso", lambda f: f.get("exceso_agrupado", {}).get("p")),
                                ("subcartera", lambda f: f.get("subcartera", {}).get("p_bootstrap_21"))):
            ps = [getter(f) for f in filas]
            bh = MT.benjamini_hochberg(ps)
            for f, v in zip(filas, bh):
                f[f"p_{clave_p}_bh"] = v
            for dim, _, _ in DIMS:
                idx = [i for i, f in enumerate(filas) if f["dimension"] == dim]
                hm = MT.holm([ps[i] for i in idx])
                for i, v in zip(idx, hm):
                    filas[i][f"p_{clave_p}_holm"] = v
        return filas

    grupos_c1 = por_grupos("C1", sen, principal, ops_c1, omitidas["C1"], omit, c1)
    grupos_a1 = por_grupos("A1", sen_a, con_anal, ops_a1, omitidas["A1"], omit_a, a1)

    # ---------------- regresión descriptiva del exceso por operación
    def regresion(ops):
        dims = DIMS_REGRESION
        # niveles con menos de MIN_OPS operaciones se absorben en la referencia (la primera con muestra suficiente):
        # un indicador con 1 o 2 operaciones deja la covarianza agrupada singular
        cuenta = {d: Counter(atr[o["_clave"]][d] for o in ops) for d in dims}
        niveles = {d: [g for g in grupos_dim[d] if cuenta[d][g] >= MIN_OPS] for d in dims}
        absorbidos = {d: [g for g in grupos_dim[d] if 0 < cuenta[d][g] < MIN_OPS] for d in dims}
        nombres, cols_dim = ["constante"], {}
        for d in dims:
            cols_dim[d] = []
            for g in niveles[d][1:]:
                cols_dim[d].append(len(nombres))
                nombres.append(f"{d}={g}")
        X = np.zeros((len(ops), len(nombres)))
        X[:, 0] = 1
        for i, o in enumerate(ops):
            for d in dims:
                nm = f"{d}={atr[o['_clave']][d]}"
                if nm in nombres:
                    X[i, nombres.index(nm)] = 1
        keep = [0] + [c for c in range(1, len(nombres)) if X[:, c].sum() > 0]
        X = X[:, keep]
        nombres = [nombres[c] for c in keep]
        cols_dim = {d: [keep.index(c) for c in v if c in keep] for d, v in cols_dim.items()}
        y = [o["_exceso"] for o in ops]
        res = MT.ols_agrupada(y, X, nombres, [o["cik"] for o in ops], [o["entrada"][:7] for o in ops])
        res["referencias"] = {d: niveles[d][0] for d in dims}
        res["niveles_absorbidos_en_la_referencia"] = {d: v for d, v in absorbidos.items() if v}
        res["wald_por_dimension"] = {d: MT.wald(res["_b"], res["_V"], cols_dim[d]) for d in dims if cols_dim[d]}
        res.pop("_b")
        res.pop("_V")
        return res

    reg_c1, reg_a1 = regresion(ops_c1), regresion(ops_a1)
    log("regresiones")

    # ---------------- diagnóstico de selección: rentabilidad hipotética de todas las señales principales
    # (apertura de la sesión de entrada a cierre 21 sesiones después, precios ajustados por splits, sin dividendos ni
    # comisiones), frente a CSPX.L en la misma ventana, según lo que hizo el motor con cada señal.
    ejec = {o["_clave"] for o in ops_c1}
    mot_om = {o["clave"]: o["motivo"] for o in omitidas["C1"]}
    mot_om.update({o["clave"]: o["motivo"].split(":")[0] for o in omit})
    seleccion, sel_priv = defaultdict(list), []
    for s in sen:
        k = s["clave"]
        ser = alm(s["simbolo"])
        i0 = s["i0"]
        if i0 + 21 >= len(CAL):
            continue
        d0, d1 = CAL[i0], CAL[i0 + 21]
        try:
            a_ = ser.fechas.index(d0)
            b_ = ser.fechas.index(d1)
        except ValueError:
            continue
        rto = ser.close_aj / np.where(ser.close_n > 0, ser.close_n, np.nan)
        po = ser.open_n[a_] * rto[a_]
        pc = ser.close_aj[b_]
        if not (po > 0 and pc > 0):
            continue
        rr = cspx["close"][i0 + 21] / cspx["open"][i0] - 1 if cspx["open"][i0] > 0 and cspx["close"][i0 + 21] > 0 else None
        if rr is None:
            continue
        estado = "ejecutada" if k in ejec else ({"MARKET_FILTER_OFF": "filtro desactivado", "ALREADY_HELD": "ya en cartera",
                                                 "INSUFFICIENT_CASH": "sin efectivo"}.get(mot_om.get(k, ""), "otro motivo"))
        exc = float(pc / po - 1 - rr)
        seleccion[estado].append((exc, s["cik"], d0[:7]))
        seleccion["todas"].append((exc, s["cik"], d0[:7]))
        sel_priv.append({"mail": k[0], "ticker": k[1], "estado": estado, "exceso_hipotetico_21": exc})
    M.escribir(priv27 / "seleccion_exceso_hipotetico_por_senal.csv", sel_priv, ["mail", "ticker", "estado", "exceso_hipotetico_21"])
    diag_sel = {}
    for e, v in sorted(seleccion.items()):
        x = np.array([a for a, _, _ in v])
        diag_sel[e] = {"distribucion": MT.distribucion(x), "agrupada": MT.media_agrupada(x, [b for _, b, _ in v], [c for _, _, c in v])}
    log("diagnóstico de selección")

    # ---------------- concentración por emisor
    por_emisor = defaultdict(list)
    for o in ops_c1:
        por_emisor[str(int(o["cik"]))].append(float(o["resultado_usd"]))
    cont = sorted(por_emisor.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    emisores = {"emisores": len(por_emisor), "operaciones": len(ops_c1),
                "emisores_con_una_operacion": sum(1 for v in por_emisor.values() if len(v) == 1),
                "operaciones_de_los_10_emisores_mas_repetidos": sum(len(v) for _, v in cont[:10]),
                "resultado_de_los_10_emisores_mas_repetidos_usd": float(sum(sum(v) for _, v in cont[:10])),
                "max_operaciones_un_emisor": len(cont[0][1]),
                "concentracion_por_emisor_usd": MT.concentracion([sum(v) for v in por_emisor.values()])}

    # ---------------- magnitudes de los 12 sesgos
    sesgos = revisar_sesgos(principal, sen, ops_c1, atr, c1, c2, tipos, CAL, D, alm, log)

    # ---------------- salidas
    escribir(grupos_c1, grupos_a1, reg_c1, reg_a1, diag_sel, emisores, sesgos, conciliaciones, c1, c2, a1, ops_c1, atr, priv27, t0)


def revisar_sesgos(principal, sen, ops, atr, c1, c2, tipos, CAL, D, alm, log):
    s = {}
    # 1 y 8. Anticipación y momento de publicación: la última aceptación SEC frente a la apertura de entrada (09:30 de
    # Nueva York) y la disponibilidad XBRL frente a la fecha del mail.
    lag_h, despues, xbrl_mal, sin_xbrl = [], 0, 0, 0
    tras_cierre = 0
    for r in principal:
        acc = datetime.strptime(r["max_aceptacion_utc"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        y, m, d = map(int, r["dia_entrada"].split("-"))
        apertura = datetime(y, m, d, 9, 30, tzinfo=NY).astimezone(timezone.utc)
        h = (apertura - acc).total_seconds() / 3600
        lag_h.append(h)
        despues += int(h <= 0)
        loc = acc.astimezone(NY)
        tras_cierre += int(loc.hour >= 16 or loc.hour < 9 or (loc.hour == 9 and loc.minute < 30))
        if r["xbrl_disponible_desde"]:
            xbrl_mal += int(r["xbrl_disponible_desde"] > r["mail"])
        else:
            sin_xbrl += 1
    q = np.percentile(lag_h, [0, 5, 50, 95])
    s["anticipacion_publicacion"] = {
        "senales": len(principal), "aceptacion_sec_en_o_despues_de_la_apertura_de_entrada": despues,
        "horas_entre_ultima_aceptacion_y_apertura": {"minimo": float(q[0]), "p5": float(q[1]), "mediana": float(q[2]), "p95": float(q[3])},
        "aceptaciones_fuera_de_horario_de_mercado": tras_cierre,
        "xbrl_disponible_despues_del_mail": xbrl_mal, "senales_sin_xbrl": sin_xbrl}
    # 5. Sobreajuste y 4. data snooping: la configuración original entre las 720 de afinado.json (Stonks Original)
    if AFINADO.exists():
        g = json.loads(AFINADO.read_text())["grid"]
        elegida = {"strat": "zona_rebote", "w": 0.02, "hold": 21, "regime": "iwm200", "stop": None, "idle": "spy_regime"}
        fin = np.array([x["all_final"] for x in g])
        e = next(x for x in g if all(x.get(k) == v for k, v in elegida.items()))
        vecinas = [x for x in g if sum(x.get(k) != v for k, v in elegida.items()) == 1]
        s["sobreajuste"] = {
            "configuraciones": len(g), "final_elegida_usd": e["all_final"],
            "posicion_de_la_elegida": int((fin > e["all_final"]).sum()) + 1,
            "percentiles_final_usd": {p: float(np.percentile(fin, p)) for p in (10, 25, 50, 75, 90)},
            "vecinas_un_parametro": len(vecinas),
            "vecinas_final_usd": MT.distribucion([x["all_final"] for x in vecinas]) if vecinas else None,
            "nota": "Stonks Original: finales de afinado.json con la normalización original (F0); solo para medir la selección."}
    # 7. Eventos corporativos: operaciones con split durante la tenencia
    con_split = [o for o in ops if o["splits"]]
    sin_split = [o for o in ops if not o["splits"]]
    s["eventos_corporativos"] = {
        "operaciones_con_split": len(con_split),
        "exceso_medio_con_split": float(np.mean([o["_exceso"] for o in con_split])) if con_split else None,
        "exceso_medio_sin_split": float(np.mean([o["_exceso"] for o in sin_split])),
        "salidas_forzadas_por_fin_de_serie": sum(1 for o in ops if o["motivo_salida"] not in ("TIME_EXIT_21", "OPEN_AT_END"))}
    # 10. Liquidez: tamaño de la posición frente al volumen medio diario de la señal
    part = [float(o["importe_compra_con_comision"]) / atr[o["_clave"]]["_dv"] for o in ops if atr[o["_clave"]]["_dv"]]
    s["liquidez"] = {"participacion_en_volumen_diario": {"mediana": float(np.median(part)), "p95": float(np.percentile(part, 95)),
                                                          "maximo": float(np.max(part))}}
    # 12. Divisa: diferencia C1 - C2 en USD y en EUR
    pu1, pu2 = float(c1["res"]["dias"][-1]["patrimonio"]), float(c2["res"]["dias"][-1]["patrimonio"])
    s["divisa"] = {"c1_menos_c2_usd": r2(pu1 - pu2), "c1_menos_c2_eur": r2(c1["eq"][-1] - c2["eq"][-1]),
                   "tipo_final_usd_por_eur": c1["libro"][-1]["usd_por_eur"], "tipo_inicial_usd_por_eur": c1["conv"]["usd_por_eur"],
                   "c1_menos_c2_usd_al_tipo_final_eur": r2((pu1 - pu2) / c1["libro"][-1]["usd_por_eur"])}
    # 2, 3, 6, 9, 11: de F2.2, F2.4 y F2.6 (se citan con su fichero)
    s["de_bloques_anteriores"] = {"fuente": "fase2/f26/resumen_f26.json (supervivencia, costes), fase2/INFORME_F2.4.md (puente B0-B11), fase2/f22 (identidad y supervivencia)"}
    log("sesgos")
    return s


def escribir(grupos_c1, grupos_a1, reg_c1, reg_a1, diag_sel, emisores, sesgos, conciliaciones, c1, c2, a1, ops_c1, atr, priv, t0):
    def plano(f):
        st = f.get("subcartera", {})
        rn = f.get("rentabilidad_neta", {})
        ex = f.get("exceso_bruto_frente_a_reserva", {})
        ag = f.get("exceso_agrupado", {})
        b21 = st.get("bootstrap", {}).get("21", {}).get("diferencia_cagr", {})
        b63 = st.get("bootstrap", {}).get("63", {}).get("diferencia_cagr", {})
        return {
            "cartera": f["cartera"], "dimension": f["dimension"], "nombre_dimension": f["nombre_dimension"], "grupo": f["grupo"],
            "senales": f["senales"], "operaciones": f["operaciones"], "emisores": f.get("emisores"), "meses_de_entrada": f.get("meses"),
            "muestra_suficiente": f.get("muestra_suficiente"),
            "no_ejecutadas_filtro": f["no_ejecutadas_por_motivo"].get("MARKET_FILTER_OFF", 0),
            "no_ejecutadas_ya_en_cartera": f["no_ejecutadas_por_motivo"].get("ALREADY_HELD", 0),
            "no_ejecutadas_sin_efectivo": f["no_ejecutadas_por_motivo"].get("INSUFFICIENT_CASH", 0),
            "no_ejecutadas_otras": sum(v for k, v in f["no_ejecutadas_por_motivo"].items() if k not in ("MARKET_FILTER_OFF", "ALREADY_HELD", "INSUFFICIENT_CASH")),
            "resultado_neto_usd": r2(f.get("resultado_neto_usd")), "comisiones_usd": r2(f.get("comisiones_usd")),
            "capital_medio_por_operacion_usd": r2(f.get("capital_medio_por_operacion_usd")),
            "rentabilidad_media": r6(rn.get("media")), "rentabilidad_mediana": r6(rn.get("mediana")),
            "p5": r6(rn.get("p5")), "p25": r6(rn.get("p25")), "p75": r6(rn.get("p75")), "p95": r6(rn.get("p95")),
            "acierto": r6(rn.get("tasa_acierto")),
            "exceso_medio": r6(ex.get("media")), "exceso_error_tipico_dos_vias": r6(ag.get("error_tipico_dos_vias")),
            "exceso_t": r6(ag.get("t_dos_vias")), "exceso_ic95_inf": r6((ag.get("ic95") or [None, None])[0]),
            "exceso_ic95_sup": r6((ag.get("ic95") or [None, None])[1]), "exceso_p": r6(ag.get("p")),
            "exceso_p_holm": r6(f.get("p_exceso_holm")), "exceso_p_bh": r6(f.get("p_exceso_bh")),
            "parte_en_el_anio_principal": r6(f.get("parte_en_el_anio_con_mas_operaciones")), "anio_principal": f.get("anio_con_mas_operaciones"),
            "sub_final_eur": st.get("final_eur"), "sub_menos_c2_eur": st.get("diferencia_frente_a_c2_eur"),
            "sub_menos_c2_liquidable_eur": st.get("diferencia_liquidable_frente_a_c2_eur"),
            "sub_cagr": r6(st.get("cagr")), "sub_volatilidad": r6(st.get("volatilidad")), "sub_maxima_caida": r6(st.get("maxima_caida")),
            "sub_sharpe_estr": r6(st.get("sharpe_estr")), "sub_exposicion_media": r6(st.get("exposicion_media")),
            "sub_capital_medio_acciones_usd": st.get("capital_medio_en_acciones_usd"), "sub_comisiones_usd": st.get("comisiones_usd"),
            "sub_sesiones_por_encima_de_c2": st.get("sesiones_por_encima_de_c2"),
            "sub_dif_cagr": r6(b21.get("punto")), "sub_dif_cagr_ic95_inf_b21": r6(b21.get("p2_5")), "sub_dif_cagr_ic95_sup_b21": r6(b21.get("p97_5")),
            "sub_prob_positiva_b21": r6(b21.get("prob_mayor_que_cero")),
            "sub_dif_cagr_ic95_inf_b63": r6(b63.get("p2_5")), "sub_dif_cagr_ic95_sup_b63": r6(b63.get("p97_5")),
            "sub_prob_positiva_b63": r6(b63.get("prob_mayor_que_cero")),
            "sub_p_holm": r6(f.get("p_subcartera_holm")), "sub_p_bh": r6(f.get("p_subcartera_bh")),
            "sub_menos_c2_con_25_pb_eur": st.get("diferencia_frente_a_c2_con_25_pb_eur"),
            "sub_menos_c2_con_50_pb_eur": st.get("diferencia_frente_a_c2_con_50_pb_eur"),
            "aportacion_marginal_en_c1_eur": st.get("aportacion_marginal_eur"),
            "conciliacion_ok": st.get("conciliacion_ok"),
        }
    filas = [plano(f) for f in grupos_c1]
    M.escribir(OUT / "grupos_C1.csv", filas, list(filas[0].keys()))
    filas_a = [plano(f) for f in grupos_a1]
    M.escribir(OUT / "grupos_A1_con_analistas_analisis_separado.csv", filas_a, list(filas_a[0].keys()))
    for nombre, reg in (("regresion_exceso_C1.csv", reg_c1), ("regresion_exceso_A1_analisis_separado.csv", reg_a1)):
        M.escribir(OUT / nombre, reg["coeficientes"], ["variable", "coef", "error_tipico", "t", "p"])
    # atributos por operación (privado: incluye valores derivados de Yahoo)
    priv_ops = [{"id": o["id"], "mail": o["mail"], "ticker": o["ticker"], "exceso": o["_exceso"],
                 **{d: atr[o["_clave"]][d] for d, _, _ in DIMS}, "capitalizacion_usd": atr[o["_clave"]]["_cap"],
                 "volumen_medio_usd": atr[o["_clave"]]["_dv"]} for o in ops_c1]
    M.escribir(priv / "C1_operaciones_con_atributos.csv.gz", priv_ops, list(priv_ops[0].keys()))
    resumen = {
        "criterios": "fase2/f27/CRITERIOS_F27.md (commit 120c5b4, sha256 79341215b52a67e47cab37e6995132080af95c30831fa79cab7b5ba2ddaf0f08)",
        "muestra_minima": {"operaciones": MIN_OPS, "emisores": MIN_EMISORES, "meses_de_entrada": MIN_MESES},
        "reproduccion": {"C1_final_eur": r2(c1["eq"][-1]), "C2_final_eur": r2(c2["eq"][-1]), "A1_final_eur": r2(a1["eq"][-1]),
                         "conciliacion_ok": conciliaciones},
        "grupos_C1": grupos_c1, "grupos_A1_analisis_separado": grupos_a1,
        "regresion_C1": reg_c1, "regresion_A1_analisis_separado": reg_a1,
        "seleccion_exceso_hipotetico": diag_sel, "emisores": emisores, "sesgos": sesgos,
    }
    (OUT / "resumen_f27.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False, default=M._fmt) + "\n")
    print(f"[{time.time() - t0:6.0f}s] fin", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
