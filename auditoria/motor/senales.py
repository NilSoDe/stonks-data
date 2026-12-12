"""Filtros empresariales y señales (F2.3, módulos 7 y 9), con códigos de motivo y control point-in-time.

Reglas leídas en 1ccd517 (backtest/simulate.py: score_all y upside_at; scripts/signals.py: constantes) y reescritas
aquí sin importarlas. Una sola función, evaluar(), aplica las reglas con la configuración que se le pase:

    precios      "pkl"  caché original prices.pkl con el símbolo declarado (Stonks Original)
                 "f22"  series congeladas de F2.2 con la identidad por CIK de F2.2 (Stonks Reconstruido)
    acciones     "yahoo" acciones de Yahoo (meta.json) por precio ajustado, como el original
                 "xbrl"  acciones XBRL publicadas antes del mail por precio nominal (F2.0, 4.6)
    persecucion  "ajustada" precio ajustado por splits frente al precio del Form 4, como el original
                 "nominal"  precio nominal frente al precio del Form 4 (F2.0, 4.6)
    float        "actual"  float actual de Yahoo, como el original (dato futuro)
                 "ninguno" sin filtro de float (D9, desviación declarada)

Con la configuración original reproduce cada campo de backtest/out/puntuadas.json (se comprueba en el runner). Las
señales se dan en dos variantes (D6): sin analistas (Reconstruido principal) y con analistas (análisis separado).
Ningún parámetro es nuevo: todos los umbrales son los del original.
"""
from datetime import date, timedelta

import numpy as np

MIN_MARKET_CAP = 50e6
MIN_FLOAT_PCT = 50.0
LOW_DOLLAR_VOLUME = 500_000
MAX_CHASE_PCT = 30
LOCAL_CCY_RATIO = 5
MIN_SESIONES = 22
ZONE_FROM_HIGH, ZONE_UPSIDE = -40.0, 60.0

CONFIG_ORIGINAL = {"precios": "pkl", "acciones": "yahoo", "persecucion": "ajustada", "float": "actual"}
CONFIG_RECONSTRUIDO = {"precios": "f22", "acciones": "xbrl", "persecucion": "nominal", "float": "ninguno"}

TEXTO_ORIGINAL = {
    "FLOAT_UNAVAILABLE": "descartada: Float sin dato",
    "FLOAT_BELOW_THRESHOLD": "descartada: Float bajo el 50%",
    "MARKET_CAP_BELOW_THRESHOLD": "descartada: Capitalización < 50 M$",
    "INSUFFICIENT_LIQUIDITY": "descartada: Liquidez baja",
    "PRICE_TOO_FAR_ABOVE_INSIDER": "descartada: Cotiza >30 % sobre el insider",
    "MISSING_HISTORICAL_PRICE": "sin precios",
    "SHORT_HISTORY": "sin precios",
}

GRUPO_F22 = {
    "válida con el símbolo declarado": "verificada",
    "recuperada con otro símbolo del mismo CIK": "verificada",
    "hueco de cotización en la fecha del mail": "verificada",
    "serie empieza después del mail: salida a bolsa reciente (evidencia SEC)": "salida a bolsa",
    "serie empieza después del mail: el emisor ya existía (serie truncada o símbolo anterior no enlazado)": "truncada",
    "identidad dudosa: precios incoherentes": "dudosa",
    "identidad dudosa: solo coherente en banda amplia": "dudosa",
    "serie de otro emisor (símbolo reutilizado)": "dudosa",
    "cubierta sin poder verificar identidad por precio": "dudosa",
}


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def grupo_f22(estado):
    if estado.startswith("sin datos en Yahoo"):
        return "sin precio"
    return GRUPO_F22[estado]


def shares_at(m, d):
    h = m.get("shares_hist") or {}
    ks = sorted(k for k in h if k <= d)
    if ks:
        return h[ks[-1]]
    return m.get("sharesOutstanding") or m.get("impliedSharesOutstanding")


def objetivos_vigentes(m, d):
    """Último objetivo de cada casa en los 365 días anteriores al mail (fechas < d), como upside_at."""
    tg = m.get("targets") or []
    lo = (date.fromisoformat(d) - timedelta(days=365)).isoformat()
    last = {}
    for day, firm, val in sorted(tg):
        if lo <= day < d:
            last[firm] = (day, val)
    return last


def evaluar(f, cfg, ctx):
    """Evalúa una ficha (dict con mail, ticker, cik, precio_compra_ponderado) con la configuración cfg.

    ctx: pkl (dict símbolo -> DataFrame), meta (dict), estado_f22 (dict (mail, ticker) -> fila), serie_f22 (callable),
    xbrl (XBRL o None), splits_f22 no hace falta: el factor de splits viene en la serie.
    """
    d, t = f["mail"], f["ticker"]
    o = {"mail": d, "ticker": t, "estado": "", "motivo": "", "motivos": [], "alertas": [], "fuente_precios": cfg["precios"]}
    sym_decl = ysym(t)
    meta_ok = True
    if cfg["precios"] == "pkl":
        o["simbolo_serie"] = sym_decl
        df = ctx["pkl"].get(sym_decl)
        if df is None or df.empty or df.index[df.index < np.datetime64(d)].empty:
            return _fin(o, "pendiente", "MISSING_HISTORICAL_PRICE")
        hist = df[df.index < np.datetime64(d)]
        if len(hist) < MIN_SESIONES:
            return _fin(o, "descartada", "SHORT_HISTORY")
        price = float(hist["Close"].iloc[-1])
        price_aj = price
        avg_vol = float(hist["Volume"].iloc[-63:].mean())
        hi = float(hist["High"].iloc[-252:].max())
        o["fecha_ultimo_cierre"] = f"{hist.index[-1]:%Y-%m-%d}"
        sp = df["Stock Splits"] if "Stock Splits" in df.columns else None
        fac_d = 1.0
        if sp is not None:
            for r in sp[(sp.index > hist.index[-1]) & (sp > 0)]:
                fac_d *= float(r)
        price_n = price * fac_d

        def fac_desde(day):
            g = 1.0
            if sp is not None:
                for r in sp[(sp.index > np.datetime64(day)) & (sp > 0)]:
                    g *= float(r)
            return g
    else:
        e = ctx["estado_f22"].get((d, t))
        if e is None:
            return _fin(o, "pendiente", "INVALID_ISSUER_IDENTITY", detalle="sin estado de identidad en F2.2")
        g = grupo_f22(e["estado_precios_F22"])
        o["estado_identidad_F22"] = e["estado_precios_F22"]
        if g == "dudosa":
            o["simbolo_serie"] = e["simbolo_serie_F22"]
            return _fin(o, "pendiente", "INVALID_ISSUER_IDENTITY")
        if g == "sin precio":
            return _fin(o, "pendiente", "MISSING_HISTORICAL_PRICE")
        if g == "truncada":
            return _fin(o, "pendiente", "TRUNCATED_PRICE_SERIES")
        if g == "salida a bolsa":
            return _fin(o, "descartada", "SHORT_HISTORY", detalle="salida a bolsa reciente (regla original de 22 sesiones)")
        sym = e["simbolo_serie_F22"]
        o["simbolo_serie"] = sym
        meta_ok = sym == sym_decl  # los datos de Yahoo por símbolo (meta.json) solo valen si es la misma serie
        s = ctx["serie_f22"](sym)
        if s is None:
            return _fin(o, "pendiente", "MISSING_HISTORICAL_PRICE", detalle="serie de F2.2 no encontrada")
        n = s.antes(d)
        if n == 0:
            return _fin(o, "pendiente", "MISSING_HISTORICAL_PRICE")
        if n < MIN_SESIONES:
            return _fin(o, "descartada", "SHORT_HISTORY")
        price_aj = float(s.close_aj[n - 1])
        price_n = float(s.close_n[n - 1])
        price = price_aj
        avg_vol = float(np.nanmean(s.vol_aj[max(0, n - 63):n]))
        hi = float(np.nanmax(s.high_aj[max(0, n - 252):n]))
        o["fecha_ultimo_cierre"] = s.fechas[n - 1]
        ultimo = s.fechas[n - 1]

        def fac_desde(day):
            return s.splits_entre(day, ultimo)  # splits entre la fecha del objetivo y el último cierre antes del mail
    m = ctx["meta"].get(sym_decl, {}) if meta_ok else {}
    dollar_vol = avg_vol * price
    if dollar_vol != dollar_vol:  # sin volumen en las 63 sesiones: como el original (media de pandas), no descarta
        o["alertas"].append("LIQUIDITY_UNAVAILABLE")
    # capitalización
    if cfg["acciones"] == "yahoo":
        shs = shares_at(m, d) if m else None
        cap = shs * price if shs else None
        o["fuente_acciones"] = "Yahoo (meta.json)" if shs else ""
    else:
        x, motivo_sin = ctx["xbrl"].acciones(f.get("cik"), d)
        cap = x["valor"] * price_n if x else None
        if x:
            o.update(fuente_acciones=f"XBRL {x['concepto']}", acciones_xbrl=x["valor"], acciones_n_clases=x["n_clases"],
                     xbrl_fin=x["fin"], xbrl_accn=x["accn"], xbrl_aceptacion_utc=x["aceptacion_utc"],
                     xbrl_disponible_desde=x["disponible_desde"])
        else:
            o["alertas"].append("MARKET_CAP_UNAVAILABLE")
            o["xbrl_sin_dato"] = motivo_sin
    # float (actual de Yahoo)
    so, fl = m.get("sharesOutstanding") or m.get("impliedSharesOutstanding"), m.get("floatShares")
    fv = 100 * fl / so if so and fl else None
    if fv is not None:
        fv = min(fv, 100.0)
    # persecución y divisa local
    bp = float(f["precio_compra_ponderado"])
    p_ch = price if cfg["persecucion"] == "ajustada" else price_n
    local_ccy = bool(p_ch and bp) and not (1 / LOCAL_CCY_RATIO <= bp / p_ch <= LOCAL_CCY_RATIO)
    chase = 100 * (p_ch / bp - 1) if bp and not local_ccy else None
    if local_ccy:
        o["alertas"].append("LOCAL_CURRENCY_PRICE")
    o.update(price=price, precio_nominal=price_n, market_cap_num=cap, float_pct=fv, dollar_volume=dollar_vol,
             chase_pct=chase, importe_nd=local_ccy, precio_compra_ponderado=bp)
    fallos = []
    if cfg["float"] == "actual":
        if fv is None:
            fallos.append("FLOAT_UNAVAILABLE")
        elif fv < MIN_FLOAT_PCT:
            fallos.append("FLOAT_BELOW_THRESHOLD")
    if cap is not None and cap < MIN_MARKET_CAP:
        fallos.append("MARKET_CAP_BELOW_THRESHOLD")
    if dollar_vol < LOW_DOLLAR_VOLUME:
        fallos.append("INSUFFICIENT_LIQUIDITY")
    if chase is not None and chase > MAX_CHASE_PCT:
        fallos.append("PRICE_TOO_FAR_ABOVE_INSIDER")
    # el original solo usa el primer motivo (float, después capitalización, liquidez y persecución)
    o["motivos"] = list(fallos)
    if fallos:
        o["estado"], o["motivo"] = "descartada", fallos[0]
        _zona(o, price, hi, m, d, fac_desde, price_n, cfg)  # métricas de zona para la trazabilidad, no deciden
        o["senal_sin_analistas"] = o["senal_con_analistas"] = False
        return o
    o["estado"] = "ok"
    _zona(o, price, hi, m, d, fac_desde, price_n, cfg)
    o["senal_sin_analistas"] = bool(o["from_high"] is not None and o["from_high"] <= ZONE_FROM_HIGH)
    o["senal_con_analistas"] = bool(o["senal_sin_analistas"] and o["upside"] is not None and o["upside"] >= ZONE_UPSIDE)
    if not o["senal_sin_analistas"]:
        o["motivo"] = "INSUFFICIENT_DRAWDOWN"
    elif not o["senal_con_analistas"]:
        o["motivo_analistas"] = "ANALYST_TARGET_UNAVAILABLE" if o["upside"] is None else "INSUFFICIENT_UPSIDE"
    return o


def _zona(o, price, hi, m, d, fac_desde, price_n, cfg):
    o["from_high"] = 100 * (price / hi - 1) if hi else None
    last = objetivos_vigentes(m, d) if m else {}
    o["upside"] = None
    o["n_objetivos"] = len(last)
    o["fecha_ultimo_objetivo"] = max((v[0] for v in last.values()), default="")
    if not last or not price:
        return
    if cfg["precios"] == "pkl":
        vals = [val / fac_desde(day) for day, val in last.values()]  # base actual de Yahoo, como upside_at
        up = 100 * (sum(vals) / len(vals) / price - 1)
    else:
        # objetivo nominal de su fecha, pasado a la base del último cierre antes del mail; frente al precio nominal
        vals = [val / fac_desde(day) for day, val in last.values()]
        up = 100 * (sum(vals) / len(vals) / price_n - 1)
    o["upside"] = up if -80 < up < 400 else None


def _fin(o, estado, motivo, detalle=""):
    o["estado"], o["motivo"] = estado, motivo
    o["motivos"] = [motivo]
    o["senal_sin_analistas"] = o["senal_con_analistas"] = False
    if detalle:
        o["detalle"] = detalle
    return o


def texto_original(o):
    """Estado en el formato de puntuadas.json."""
    if o["estado"] == "ok":
        return "ok"
    return TEXTO_ORIGINAL.get(o["motivo"], o["motivo"])
