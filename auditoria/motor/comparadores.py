"""Comparadores de F2.6 preparados en F2.5 (sin calcular sobre datos reales en F2.5).

- Solo reserva (C2): `cartera.simular([], ...)` con la misma configuración que Stonks Reconstruido: mismo filtro, mismas
  órdenes netas y mismos costes. No necesita código propio.
- Comprar y mantener (C3 SPY, C4 BIL, C5 SXR8.DE): `comprar_y_mantener`. Compra en la primera apertura con acciones
  enteras y 0,1 % de comisión; los splits cambian acciones; los dividendos, netos de retención, cuentan desde la fecha ex
  y se cobran `dias_cobro_dividendo` días después; el efectivo se reinvierte en la apertura en cuanto alcanza para una
  acción. Devuelve el libro diario con los mismos campos que `simular` para pasarlo a `divisa.libro_eur` (instrumentos
  en USD) o leerlo directamente en EUR (SXR8.DE cotiza en EUR y no necesita conversión).
"""
import math
from datetime import date, timedelta

from .cartera import FEE, _r


def comprar_y_mantener(datos, sym, capital, retencion=0.15, dias_cobro_dividendo=45, comision=FEE):
    s = datos.serie(sym)
    fechas = datos.fechas
    cash, sh, pend, dias, flujo, last = _r(capital, True), 0.0, [], [], [], 0.0

    def mover(tipo, imp, d):
        nonlocal cash
        imp = _r(imp, True)
        cash = _r(cash + imp, True)
        flujo.append((d, tipo, imp, sym))

    for i, d in enumerate(fechas):
        com_dia = 0.0
        if sh and i in s["splits"]:
            sh = float(math.floor(sh * s["splits"][i] + 1e-9))
            last /= s["splits"][i]
        if sh and i in s["div"]:
            bruto = _r(sh * s["div"][i], True)
            ret = _r(bruto * retencion, True)
            pend.append([(date.fromisoformat(d) + timedelta(days=dias_cobro_dividendo)).isoformat(), bruto, ret])
        keep = []
        for x in pend:
            if x[0] <= d:
                mover("dividendo", x[1], d)
                if x[2]:
                    mover("retención", -x[2], d)
            else:
                keep.append(x)
        pend = keep
        o = s["open"][i]
        if o > 0:
            n = math.floor(cash / (o * (1 + comision)) + 1e-9)
            while n > 0 and cash - _r(n * o, True) - _r(_r(n * o, True) * comision, True) < 0:
                n -= 1
            if n > 0:
                v = _r(n * o, True)
                mover("compra", -v, d)
                c = _r(v * comision, True)
                if c:
                    mover("comisión", -c, d)
                    com_dia += c
                sh += n
                if not last:
                    last = o
        c = s["close"][i]
        if c > 0:
            last = c
        pos = _r(sh * last, True)
        pdte = _r(sum(x[1] - x[2] for x in pend), True)
        dias.append({"fecha": d, "patrimonio": _r(cash + pos + pdte, True), "efectivo": cash, "posiciones": pos, "reserva": 0.0,
                     "dividendos_pendientes": pdte, "n_posiciones": 1 if sh else 0, "comisiones_dia": com_dia,
                     "coste_liquidacion_posiciones": _r(pos * comision, True), "coste_liquidacion_reserva": 0.0})
    return {"dias": dias, "flujo": flujo, "acciones_final": sh, "efectivo_final": cash}
