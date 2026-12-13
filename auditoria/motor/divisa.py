"""Cuenta multidivisa en EUR (F2.5, decisión D8): aportación en EUR, saldo operativo en USD y valoración diaria en EUR
con el tipo de referencia del BCE.

Disponibilidad del tipo (X0001): el BCE publica el tipo de referencia del día hacia las 16:00 CET (regla del BCE; la
hora no está observada dato a dato). La apertura de EE. UU. (15:30 CET, 14:30 en las semanas de desfase horario) es
anterior: lo que se decide en la apertura de la sesión d solo puede usar tipos con fecha de referencia anterior a d. El
cierre de EE. UU. (22:00 CET, 21:00 en desfase) es posterior: la valoración de cierre de d usa el tipo de d. Un día sin
tipo del BCE (festivo TARGET con mercado de EE. UU. abierto) usa el último publicado y queda marcado.

Las operaciones se ejecutan y liquidan en USD; el patrimonio no se convierte cada día. Solo hay conversiones reales al
principio (EUR -> USD) y, en el patrimonio liquidable, la conversión hipotética de vuelta (USD -> EUR). Su coste no es un
dato verificable: es un supuesto declarado (`coste_conversion`) con sensibilidades.
"""
import csv
from bisect import bisect_left, bisect_right


def _r(x):
    return round(x, 2)


def _c(x):
    return int(round(x * 100))


class TiposBCE:
    def __init__(self, ruta):
        with open(ruta, newline="", encoding="utf-8") as f:
            filas = [r for r in csv.DictReader(f) if r["usd_por_eur"] not in ("", "NaN")]
        filas.sort(key=lambda r: r["fecha_referencia"])
        self.fechas = [r["fecha_referencia"] for r in filas]
        self.tipos = [float(r["usd_por_eur"]) for r in filas]

    def valoracion(self, dia):
        """(USD por EUR, fecha de referencia, heredado) para valorar al cierre de EE. UU. del día."""
        k = bisect_right(self.fechas, dia) - 1
        if k < 0:
            raise ValueError(f"sin tipo del BCE hasta {dia}")
        return self.tipos[k], self.fechas[k], self.fechas[k] != dia

    def antes_de_apertura(self, dia):
        """(USD por EUR, fecha de referencia): último tipo publicado antes de la apertura de EE. UU. del día."""
        k = bisect_left(self.fechas, dia) - 1
        if k < 0:
            raise ValueError(f"sin tipo del BCE antes de {dia}")
        return self.tipos[k], self.fechas[k]


def conversion_inicial(capital_eur, tipos, primer_dia, coste_conversion):
    """EUR -> USD antes de la primera apertura. El coste se cobra en EUR sobre el importe convertido."""
    t, f = tipos.antes_de_apertura(primer_dia)
    coste = _r(capital_eur * coste_conversion)
    usd = _r((capital_eur - coste) * t)
    return {"fecha": primer_dia, "tipo": "EUR->USD", "eur": capital_eur, "coste_eur": coste, "eur_convertidos": capital_eur - coste,
            "usd_por_eur": t, "fecha_tipo": f, "usd": usd}


def libro_eur(dias, tipos, conv, coste_conversion):
    """Libro diario en EUR a partir del libro en USD del motor de cartera.

    Cada componente (efectivo, posiciones, reserva, dividendos pendientes) se pasa a EUR al tipo de valoración y se
    redondea al céntimo; el patrimonio en EUR es su suma. La variación diaria en EUR se separa en resultado en USD
    pasado al tipo del día anterior y diferencia de valoración por tipo de cambio. El patrimonio liquidable descuenta
    los costes de salida de posiciones y reserva y la conversión hipotética a EUR."""
    filas = []
    prev_usd, prev_t, prev_eur = conv["usd"], conv["usd_por_eur"], _r(conv["eur_convertidos"])
    for d in dias:
        t, f, her = tipos.valoracion(d["fecha"])
        comp = {k: _r(float(d[k]) / t) for k in ("efectivo", "posiciones", "reserva", "dividendos_pendientes")}
        eq_eur = _r(sum(comp.values()))
        eq_usd = _r(float(d["patrimonio"]))
        res_eur = _r((eq_usd - prev_usd) / prev_t)
        fx = _r(eq_eur - prev_eur - res_eur)
        fx_teorico = eq_usd * (1 / t - 1 / prev_t)
        coste_liq = _r(float(d.get("coste_liquidacion_posiciones", 0.0)) + float(d.get("coste_liquidacion_reserva", 0.0)))
        liq_usd = _r(eq_usd - coste_liq)
        liq_eur_bruto = _r(liq_usd / t)
        liq_eur = _r(liq_eur_bruto - _r(liq_eur_bruto * coste_conversion))
        filas.append({
            "fecha": d["fecha"], "usd_por_eur": t, "fecha_tipo_bce": f, "tipo_heredado": her,
            "patrimonio_usd": eq_usd, "efectivo_eur": comp["efectivo"], "posiciones_eur": comp["posiciones"],
            "reserva_eur": comp["reserva"], "dividendos_pendientes_eur": comp["dividendos_pendientes"],
            "patrimonio_eur": eq_eur, "resultado_dia_usd": _r(eq_usd - prev_usd), "resultado_dia_eur_tipo_anterior": res_eur,
            "efecto_tipo_cambio_eur": fx, "efecto_tipo_cambio_teorico_eur": fx_teorico,
            "comisiones_dia_usd": _r(float(d.get("comisiones_dia", 0.0))), "comisiones_dia_eur": _r(float(d.get("comisiones_dia", 0.0)) / t),
            "coste_liquidacion_usd": coste_liq, "patrimonio_liquidable_usd": liq_usd,
            "patrimonio_liquidable_eur": liq_eur, "coste_conversion_liquidacion_eur": _r(liq_eur_bruto - liq_eur)})
        prev_usd, prev_t, prev_eur = eq_usd, t, eq_eur
    return filas


def conciliar_eur(filas, conv):
    """Comprobaciones al céntimo del libro en EUR."""
    dif_comp = sum(1 for r in filas if _c(r["efectivo_eur"]) + _c(r["posiciones_eur"]) + _c(r["reserva_eur"])
                   + _c(r["dividendos_pendientes_eur"]) != _c(r["patrimonio_eur"]))
    acum = _c(conv["eur_convertidos"])
    dif_puente = 0
    for r in filas:
        acum += _c(r["resultado_dia_eur_tipo_anterior"]) + _c(r["efecto_tipo_cambio_eur"])
        dif_puente += acum != _c(r["patrimonio_eur"])
    desv = [abs(r["efecto_tipo_cambio_eur"] - r["efecto_tipo_cambio_teorico_eur"]) for r in filas]
    return {"sesiones": len(filas), "sesiones_con_componentes_distintos_del_patrimonio_eur": dif_comp,
            "sesiones_donde_aportacion_mas_resultados_mas_tipo_no_da_el_patrimonio_eur": dif_puente,
            "desviacion_maxima_efecto_tipo_frente_al_teorico_eur": round(max(desv), 4),
            # cota del redondeo: 4 componentes redondeados hoy y ayer (8 x 0,005) más el resultado redondeado (0,005)
            "sesiones_con_desviacion_mayor_que_la_cota_de_redondeo": sum(1 for x in desv if x > 0.045 + 1e-9),
            "sesiones_con_tipo_heredado": sum(1 for r in filas if r["tipo_heredado"]),
            "efecto_tipo_cambio_acumulado_eur": _r(sum(r["efecto_tipo_cambio_eur"] for r in filas)),
            "resultado_en_usd_pasado_a_eur_acumulado": _r(sum(r["resultado_dia_eur_tipo_anterior"] for r in filas))}
