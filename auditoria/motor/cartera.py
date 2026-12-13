"""Motor de cartera, ejecución simulada y contabilidad en USD (F2.4, módulos 10 a 12).

Un solo bucle diario con opciones. Con la configuración ORIGINAL repite la contabilidad de backtest/afinar.py run()
(leída en 1ccd517 y reescrita aquí sin importarla); con la configuración CORREGIDA aplica F2.0, sección 4.7, y las
decisiones D10 y D13. Cada opción cambia una sola regla, para poder medir su efecto por separado (puente).

Opciones (cfg):
    datos          "pkl": caché original, cierres ajustados por splits y dividendos (rentabilidad total implícita)
                   "f22": series de F2.2 en precio nominal; los splits cambian acciones y los dividendos son efectivo
    dimensionado   "cierre_mismo_dia": 2 % del patrimonio al cierre del mismo día, con las ventas de ese cierre (original)
                   "cierre_anterior": 2 % del patrimonio al cierre de ayer (corregido)
    ventas         "mismo_dia": las ventas del cierre se hacen antes de las compras y financian compras del mismo día
                   "apertura_siguiente": las compras se ejecutan en la apertura y las ventas al cierre; su efectivo
                   queda disponible en la apertura siguiente (corregido)
    reserva        "continua": todo el efectivo sigue a SPY o BIL de cierre a cierre, sin órdenes (original)
                   "continua_sin_intradia": igual, pero el efectivo gastado en la apertura no gana el tramo
                   apertura-cierre de ese día
                   "ordenes": acciones del ETF de reserva con una orden neta por sesión en la apertura (D13); el
                   efectivo de las ventas del cierre no gana nada hasta esa orden
    acciones       "fracciones" (original) | "enteras" (D13)
    comisiones     "original": 0,1 % descontado del importe en compras y ventas de valores, reserva sin coste
                   "todas": 0,1 % sobre el valor negociado en todas las órdenes, también las de reserva
    redondeo       False (original) | True: cada movimiento de efectivo se redondea al céntimo
    en_cartera     "simbolo" (original) | "cik": un cambio de ticker mantiene la posición
    castigo_forzada  fracción que se resta al valor de una salida forzada por fin de serie (sensibilidad; 0 por defecto)
    dias_cobro_dividendo  días naturales entre la fecha ex y la disponibilidad del efectivo (Yahoo no da la fecha
                   de pago; supuesto declarado). El derecho cuenta en el patrimonio desde la fecha ex (D10).

Las rentabilidades no se calculan aquí: el motor solo produce el libro diario y las operaciones.
"""
import math
from bisect import bisect_left
from datetime import date, timedelta

import numpy as np

FEE = 0.001
PESO = 0.02
SESIONES = 21
MIN_FRACCION = 0.5
MAXH = 130

ORIGINAL = {"datos": "pkl", "dimensionado": "cierre_mismo_dia", "ventas": "mismo_dia", "reserva": "continua",
            "acciones": "fracciones", "comisiones": "original", "redondeo": False, "en_cartera": "simbolo",
            "dias_cobro_dividendo": 0}
CORREGIDO = {"datos": "f22", "dimensionado": "cierre_anterior", "ventas": "apertura_siguiente", "reserva": "ordenes",
             "acciones": "enteras", "comisiones": "todas", "redondeo": True, "en_cartera": "cik",
             "dias_cobro_dividendo": 45}


class DatosPKL:
    """Caché original: entrada = apertura x cierre ajustado / cierre; valoración con el cierre ajustado (como afinar)."""

    def __init__(self, P, cal):
        import pandas as pd
        self.P, self.cal = P, cal
        self.idx = pd.DatetimeIndex(cal)
        self.fechas = [f"{d:%Y-%m-%d}" for d in cal]

    def preparar_senal(self, s):
        """Igual que la lista SIG de afinar: descarta la señal si no cotiza el día de entrada o le falta precio."""
        import pandas as pd
        px = self.P.get(s["simbolo"])
        if px is None or px.empty:
            return "MISSING_HISTORICAL_PRICE"
        i0 = self.idx.searchsorted(pd.Timestamp(s["mail"]))
        if i0 >= len(self.idx) or self.idx[i0] not in px.index:
            return "NO_TRADE_ON_ENTRY_DAY"
        r = px.loc[self.idx[i0]]
        entry = float(r["Open"]) * float(r["Adj Close"]) / float(r["Close"])
        closes = px["Adj Close"].reindex(self.idx[i0:i0 + MAXH]).ffill().to_numpy()
        if not entry > 0 or np.isnan(closes[0]):
            return "NO_TRADE_ON_ENTRY_DAY"
        s.update(i0=int(i0), entry=entry, path=closes / entry)
        return None

    def reserva(self, sym):
        px = self.P[sym]
        c = px["Adj Close"].reindex(self.idx).ffill().to_numpy()
        o = (px["Open"] * px["Adj Close"] / px["Close"]).reindex(self.idx).ffill().to_numpy()
        return o, c


class DatosF22:
    """Series de F2.2 en precio nominal alineadas con el calendario, con splits y dividendos por sesión."""

    def __init__(self, almacen, cal, dividendos):
        self.almacen, self.fechas = almacen, list(cal)
        self.dividendos = dividendos  # símbolo -> [(fecha ex, dividendo nominal)]
        self._c = {}

    def serie(self, sym):
        if sym in self._c:
            return self._c[sym]
        s = self.almacen(sym)
        if s is None:
            self._c[sym] = None
            return None
        n = len(self.fechas)
        o = np.full(n, np.nan)
        c = np.full(n, np.nan)
        pos = {d: k for k, d in enumerate(s.fechas)}
        for i, d in enumerate(self.fechas):
            k = pos.get(d)
            if k is not None:
                o[i], c[i] = s.open_n[k], s.close_n[k]
        sp, dv = {}, {}
        for d, r in s.splits:
            i = bisect_left(self.fechas, d)
            if i < n and self.fechas[i] == d:
                sp[i] = sp.get(i, 1.0) * r
        for d, a in self.dividendos.get(sym, []):
            i = bisect_left(self.fechas, d)
            if i < n and self.fechas[i] == d:
                dv[i] = dv.get(i, 0.0) + a
        ultimo = s.fechas[-1] if s.fechas else ""
        self._c[sym] = {"open": o, "close": c, "splits": sp, "div": dv, "ultimo_dia": ultimo,
                        "ultimo_idx": bisect_left(self.fechas, ultimo) if ultimo and ultimo < self.fechas[-1] else n,
                        "close_tr": None}
        return self._c[sym]

    def reserva(self, sym):
        s = self.almacen(sym)
        pos = {d: k for k, d in enumerate(s.fechas)}
        n = len(self.fechas)
        o, c = np.full(n, np.nan), np.full(n, np.nan)
        for i, d in enumerate(self.fechas):
            k = pos[d]
            c[i] = s.close_tr[k]
            o[i] = s.open_n[k] * s.close_tr[k] / s.close_n[k]
        return o, c


def _r(x, redondeo):
    return round(x, 2) if redondeo else x


def simular(senales, datos, cfg, estado, capital=10_000.0):
    """senales: lista ordenada de dicts con clave, simbolo, cik, mail, i0 (sesión de entrada) y, en pkl, entry/path.
    estado[i]: filtro de mercado para la sesión i (decide compras y activo de reserva de esa sesión).
    Devuelve dict con libro diario, operaciones, señales no ejecutadas y diario de efectivo."""
    fechas = datos.fechas
    n = len(fechas)
    red = cfg["redondeo"]
    by_day = {}
    for s in senales:
        by_day.setdefault(s["i0"], []).append(s)
    res_o, res_c = {}, {}
    for sym in ("SPY", "BIL"):
        res_o[sym], res_c[sym] = datos.reserva(sym) if cfg["reserva"] != "ordenes" or cfg["datos"] == "pkl" else (None, None)
    cash = capital
    pos, ops, omitidas, dias, flujo = [], [], [], [], []
    reserva = {"SPY": 0.0, "BIL": 0.0}  # acciones del ETF de reserva (modo órdenes)
    res_ult = {"SPY": 0.0, "BIL": 0.0}  # último cierre conocido del ETF de reserva
    pendientes = []  # dividendos devengados: (fecha disponible, importe, origen)
    eq_prev = capital

    def mover(tipo, importe, fecha, ref=""):
        nonlocal cash
        importe = _r(importe, red)
        cash = _r(cash + importe, red)
        flujo.append((fecha, tipo, importe, ref))
        return importe

    def crecer(ratio, fecha, activo):
        """Rendimiento de la reserva continua: en el modo original se multiplica el efectivo tal cual (afinar)."""
        nonlocal cash
        antes = cash
        if red:
            cash = _r(cash + _r(cash * (ratio - 1), red), red)
        else:
            cash *= ratio
        flujo.append((fecha, "rendimiento reserva", cash - antes, activo))

    def serie(sym):
        return datos.serie(sym) if cfg["datos"] == "f22" else None

    def valor_pos(p):
        if cfg["datos"] == "pkl":
            return _r(p["sh"] * p["last"] * p["s"]["entry"], red)
        return _r(p["sh"] * p["last"], red)

    def valor_reserva():
        return sum(_r(reserva[s] * precio_res(s, i, "close"), red) for s in reserva if reserva[s])

    def precio_res(sym, i, cual):
        if cfg["datos"] == "pkl" or cfg["reserva"] != "ordenes":
            return (res_o if cual == "open" else res_c)[sym][i]
        s = serie(sym)
        return s[cual][i]

    for i in range(n):
        d = fechas[i]
        div_dia = com_dia = 0.0
        activo = "SPY" if estado[i] else "BIL"
        # --- antes de la apertura: splits, dividendos devengados y cobros ---
        if cfg["datos"] == "f22":
            for p in pos:
                s = serie(p["s"]["simbolo"])
                if i in s["splits"]:
                    r = s["splits"][i]
                    p["sh"] *= r
                    p["last"] /= r
                    p["splits"].append(f"{d} x{r:g}")
                    if cfg["acciones"] == "enteras" and abs(p["sh"] - round(p["sh"])) > 1e-9:
                        # fracción resultante (contrasplit): se liquida en efectivo al último cierre en términos del split
                        frac = p["sh"] - math.floor(p["sh"] + 1e-9)
                        p["sh"] = float(math.floor(p["sh"] + 1e-9))
                        imp = mover("efectivo por fracción", frac * p["last"], d, p["id"])
                        p["efectivo_fracciones"] += imp
                    elif cfg["acciones"] == "enteras":
                        p["sh"] = float(round(p["sh"]))
                if i in s["div"] and p["sh"] > 0:
                    imp = _r(p["sh"] * s["div"][i], red)
                    disp = (date.fromisoformat(d) + timedelta(days=cfg["dias_cobro_dividendo"])).isoformat()
                    pendientes.append([disp, imp, p["id"]])
                    p["dividendos"] += imp
            if cfg["reserva"] == "ordenes":
                for sym in reserva:
                    s = serie(sym)
                    if reserva[sym] and i in s["splits"]:
                        reserva[sym] *= s["splits"][i]
                        if cfg["acciones"] == "enteras":
                            frac = reserva[sym] - math.floor(reserva[sym] + 1e-9)
                            reserva[sym] = float(math.floor(reserva[sym] + 1e-9))
                            if frac > 1e-9:
                                mover("efectivo por fracción", frac * res_ult[sym] / s["splits"][i], d, sym)
                    if reserva[sym] and i in s["div"]:
                        imp = _r(reserva[sym] * s["div"][i], red)
                        disp = (date.fromisoformat(d) + timedelta(days=cfg["dias_cobro_dividendo"])).isoformat()
                        pendientes.append([disp, imp, sym])
            keep = []
            for x in pendientes:
                if x[0] <= d:
                    mover("dividendo", x[1], d, x[2])
                    div_dia += x[1]
                else:
                    keep.append(x)
            pendientes = keep
        # --- reserva continua: rendimiento nocturno o del día completo ---
        if cfg["reserva"] == "continua" and i > 0:
            crecer(res_c[activo][i] / res_c[activo][i - 1], d, activo)
        elif cfg["reserva"] == "continua_sin_intradia" and i > 0:
            crecer(res_o[activo][i] / res_c[activo][i - 1], d, activo)
        # --- reserva con órdenes: las compras de la apertura pueden usar la reserva (neta de su comisión de venta);
        #     la orden neta del ETF se calcula después de las compras ---
        fr = FEE if cfg["comisiones"] == "todas" else 0.0
        extra = 0.0
        if cfg["reserva"] == "ordenes":
            extra = sum(reserva[x] * precio_res(x, i, "open") * (1 - fr) for x in reserva if reserva[x])

        def salidas():
            nonlocal com_dia
            keep = []
            for p in pos:
                k = i - p["i0"]
                if cfg["datos"] == "pkl":
                    path = p["s"]["path"]
                    rel = path[min(k, len(path) - 1)]
                    if np.isnan(rel):
                        rel = p["last"]
                    p["last"] = rel
                    if k >= SESIONES:
                        if cfg["comisiones"] == "original":  # afinar: la comisión va descontada del importe
                            bruto = p["sh"] * rel * p["s"]["entry"] * (1 - FEE)
                            com = p["sh"] * rel * p["s"]["entry"] * FEE
                            mover("venta", bruto, d, p["id"])
                        else:
                            valor = _r(p["sh"] * rel * p["s"]["entry"], red)
                            com = _r(valor * FEE, red)
                            mover("venta", valor, d, p["id"])
                            mover("comisión", -com, d, p["id"])
                            bruto = valor - com
                        com_dia += com
                        p.update(salida=d, sesiones=k, valor_salida=bruto, comision_salida=com,
                                 motivo_salida="TIME_EXIT_21", precio_salida=rel * p["s"]["entry"])
                        ops.append(p)
                        continue
                    keep.append(p)
                    continue
                s = serie(p["s"]["simbolo"])
                c = s["close"][i]
                if not np.isnan(c):
                    p["last"] = c
                forzada = i >= s["ultimo_idx"] and np.isnan(c)
                if k >= SESIONES and (not np.isnan(c) or forzada):
                    valor = _r(p["sh"] * p["last"] * ((1 - cfg.get("castigo_forzada", 0.0)) if np.isnan(c) else 1.0), red)
                    com = _r(valor * FEE, red)
                    mover("venta", valor, d, p["id"])
                    mover("comisión", -com, d, p["id"])
                    com_dia += com
                    p.update(salida=d, sesiones=k, valor_salida=valor - com, comision_salida=com,
                             motivo_salida="FORCED_EXIT_END_OF_SERIES" if np.isnan(c) else "TIME_EXIT_21",
                             precio_salida=p["last"])
                    ops.append(p)
                else:
                    if forzada and k < SESIONES:  # la serie terminó: se cierra al último cierre conocido
                        valor = _r(p["sh"] * p["last"] * (1 - cfg.get("castigo_forzada", 0.0)), red)
                        com = _r(valor * FEE, red)
                        mover("venta", valor, d, p["id"])
                        mover("comisión", -com, d, p["id"])
                        com_dia += com
                        p.update(salida=d, sesiones=k, valor_salida=valor - com, comision_salida=com,
                                 motivo_salida="FORCED_EXIT_END_OF_SERIES", precio_salida=p["last"])
                        ops.append(p)
                        continue
                    keep.append(p)
            pos[:] = keep

        def valor_cartera():
            v = cash + sum(valor_pos(p) for p in pos)
            if cfg["reserva"] == "ordenes":
                v += valor_reserva()
            return _r(v + sum(x[1] for x in pendientes), red)

        if cfg["ventas"] == "mismo_dia":
            salidas()
        ref = valor_cartera() if cfg["dimensionado"] == "cierre_mismo_dia" else eq_prev
        # --- compras en la apertura ---
        for s in by_day.get(i, []):
            motivo = None
            if not estado[i]:
                motivo = "MARKET_FILTER_OFF"
            elif any((p["s"]["simbolo"] == s["simbolo"]) if cfg["en_cartera"] == "simbolo" else (p["s"]["cik"] == s["cik"]) for p in pos):
                motivo = "ALREADY_HELD"
            if motivo:
                omitidas.append({"clave": s["clave"], "fecha": d, "motivo": motivo})
                continue
            objetivo = ref * PESO
            amt = min(objetivo, cash + extra)
            if amt < objetivo * MIN_FRACCION:
                omitidas.append({"clave": s["clave"], "fecha": d, "motivo": "INSUFFICIENT_CASH"})
                continue
            if cfg["datos"] == "pkl":
                precio = s["entry"]
            else:
                precio = serie(s["simbolo"])["open"][i]
                if not precio > 0:
                    omitidas.append({"clave": s["clave"], "fecha": d, "motivo": "NO_TRADE_ON_ENTRY_DAY"})
                    continue
            if cfg["comisiones"] == "original":
                sh = amt * (1 - FEE) / precio
                if cfg["acciones"] == "enteras":
                    sh = math.floor(sh)
                coste, com = (amt * (1 - FEE), amt * FEE) if cfg["acciones"] == "fracciones" else (sh * precio, sh * precio * FEE / (1 - FEE))
            else:
                sh = amt / (precio * (1 + FEE))
                if cfg["acciones"] == "enteras":
                    sh = math.floor(sh)
                coste = _r(sh * precio, red)
                com = _r(coste * FEE, red)
            if sh <= 0 or (cfg["acciones"] == "enteras" and sh < 1):
                omitidas.append({"clave": s["clave"], "fecha": d, "motivo": "BELOW_ONE_SHARE"})
                continue
            pid = f"{s['clave'][0]}|{s['clave'][1]}"
            if cfg["comisiones"] == "original" and cfg["acciones"] == "fracciones":
                mover("compra", -amt, d, pid)
                importe = amt
            else:
                mover("compra", -coste, d, pid)
                mover("comisión", -com, d, pid)
                importe = coste + com
            com_dia += com
            last = (s["path"][0] if not np.isnan(s["path"][0]) else 1.0) if cfg["datos"] == "pkl" else precio
            pos.append({"id": pid, "s": s, "i0": i, "sh": sh, "sh_entrada": sh, "last": last, "entrada": d, "precio_entrada": precio,
                        "importe": importe, "comision_entrada": com, "dividendos": 0.0, "splits": [],
                        "efectivo_fracciones": 0.0})
        # --- reserva con órdenes: una orden neta por activo en la apertura (D13) ---
        if cfg["reserva"] == "ordenes":
            for x in reserva:  # cambio de filtro: se vende entero el activo que deja de ser la reserva
                if x != activo and reserva[x]:
                    v = mover("venta reserva", reserva[x] * precio_res(x, i, "open"), d, x)
                    c = _r(v * fr, red)
                    if c:
                        mover("comisión", -c, d, x)
                        com_dia += c
                    reserva[x] = 0.0
            po = precio_res(activo, i, "open")
            assert po > 0, (d, activo)
            R = reserva[activo]
            A = cash + R * po  # efectivo si se vendiera toda la reserva sin coste
            N = (A + R * po * fr) / (po * (1 + fr))
            if N < R:
                N = (A - R * po * fr) / (po * (1 - fr))
            if cfg["acciones"] == "enteras":
                N = float(math.floor(N + 1e-9))
            elif cash >= 0 and 0 < (N - R) * po < 1.0:
                N = R  # sin orden por menos de 1 USD de efectivo libre
            N = max(N, 0.0)

            def efectivo_tras(N):
                v = _r(-(N - R) * po, red)
                return cash + v - _r(abs(v) * fr, red)
            while N > 0 and efectivo_tras(N) < 0:  # céntimos de redondeo: se reduce la orden hasta no descubrir la cuenta
                N = max(N - (1.0 if cfg["acciones"] == "enteras" else 0.01 / po), 0.0)
            if N != R:
                v = mover("compra reserva" if N > R else "venta reserva", -(N - R) * po, d, activo)
                c = _r(abs(v) * fr, red)
                if c:
                    mover("comisión", -c, d, activo)
                    com_dia += c
            reserva[activo] = N
        elif cfg["reserva"] == "continua_sin_intradia":
            crecer(res_c[activo][i] / res_o[activo][i], d, activo)
        # --- ventas al cierre ---
        if cfg["ventas"] == "apertura_siguiente":
            salidas()
        if cfg["reserva"] == "ordenes":
            for sym in reserva:
                c = precio_res(sym, i, "close")
                if c > 0:
                    res_ult[sym] = c
        eq = valor_cartera()
        dias.append({"fecha": d, "patrimonio": eq, "efectivo": cash, "posiciones": sum(valor_pos(p) for p in pos),
                     "reserva": valor_reserva() if cfg["reserva"] == "ordenes" else 0.0,
                     "dividendos_pendientes": sum(x[1] for x in pendientes), "n_posiciones": len(pos),
                     "filtro": bool(estado[i]), "activo_reserva": activo, "comisiones_dia": com_dia, "dividendos_cobrados_dia": div_dia})
        eq_prev = eq
    for p in pos:
        p.update(salida="", sesiones=n - 1 - p["i0"], valor_salida=valor_pos(p), comision_salida=0.0, motivo_salida="OPEN_AT_END")
        ops.append(p)
    return {"dias": dias, "operaciones": ops, "omitidas": omitidas, "flujo": flujo, "efectivo_final": cash,
            "pendientes_final": pendientes, "reserva_final": reserva}
