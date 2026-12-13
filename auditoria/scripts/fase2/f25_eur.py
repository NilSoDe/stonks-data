"""F2.5: cuenta multidivisa en EUR, reserva UCITS, retenciones y capas de costes sobre el motor de cartera de F2.4.

Modelo principal (Stonks Reconstruido, EUR):
- 10.000 EUR convertidos a USD antes de la primera apertura con el último tipo del BCE publicado (D8) y un coste de
  conversión supuesto del 0,25 % (no hay dato verificable; sensibilidades 0 %, 0,1 % y 0,5 %).
- Saldo operativo en USD; las operaciones se ejecutan y liquidan en USD. Valoración diaria en EUR con el tipo del BCE
  del día (o el último publicado, marcado). No se convierte el patrimonio cada día.
- Motor `CORREGIDO` de F2.4 con reserva UCITS en USD (D7): CSPX.L (iShares Core S&P 500, acumulación) con el filtro IWM
  de 3 cierres activado e IB01.L (iShares $ Treasury Bond 0-1yr, acumulación) con el filtro desactivado. Sin sesión en
  Londres no hay orden de reserva ese día.
- 0,1 % por orden ejecutada en acciones y en ETF (cada compra y cada venta es una orden).
- Dividendos de acciones de EE. UU. con retención del 15 % (convenio con W-8BEN, F2.0 §4.8; sensibilidades 0 % y 30 %);
  derecho en la fecha ex y efectivo 45 días naturales después (sensibilidades 30 y 60).

Capas de costes (F2.0 §4.8): bruta sin comisiones (referencia), tras comisiones (principal), tras costes estimados
(más la mitad del diferencial de Corwin-Schultz en cada orden de acciones; en los ETF de reserva el estimador da valores
inverosímiles con los datos de Yahoo de Londres y no se aplica) y deslizamiento fijo de 10, 25, 50 y 100 pb por lado.

No calcula rentabilidades anualizadas, comparadores ni veredictos (F2.6); deja preparado el esquema de comparación.
El periodo sellado no se lee.

Uso: python3 -I f25_eur.py <carpeta privada F2.2> <carpeta privada nueva F2.5>
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f24_cartera as M  # noqa: E402
from motor import cartera as K  # noqa: E402
from motor import divisa as V  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.precios import AlmacenF22  # noqa: E402

OUT = REPO / "auditoria" / "fase2" / "f25"
X0001 = REPO / "auditoria" / "datos_externos" / "X0001" / "eurusd_bce.csv"
CAPITAL_EUR = 10_000.0
COSTE_CONVERSION = 0.0025
UCITS = ("CSPX.L", "IB01.L")
PRINCIPAL = {**K.CORREGIDO, "activos_reserva": UCITS, "retencion_dividendos": 0.15}
CAMPOS_EUR = ["fecha", "usd_por_eur", "fecha_tipo_bce", "tipo_heredado", "patrimonio_usd", "efectivo_eur", "posiciones_eur",
              "reserva_eur", "dividendos_pendientes_eur", "patrimonio_eur", "resultado_dia_usd",
              "resultado_dia_eur_tipo_anterior", "efecto_tipo_cambio_eur", "efecto_tipo_cambio_teorico_eur",
              "comisiones_dia_usd", "comisiones_dia_eur", "coste_liquidacion_usd", "patrimonio_liquidable_usd",
              "patrimonio_liquidable_eur", "coste_conversion_liquidacion_eur"]
CAMPOS_DIA_USD = M.CAMPOS_DIA + ["coste_liquidacion_posiciones", "coste_liquidacion_reserva"]


def ordenes_y_costes(res, reserva):
    """Órdenes ejecutadas y costes por tipo: cada compra y cada venta es una orden."""
    n = Counter(f[1] for f in res["flujo"])
    com = defaultdict(float)
    for f in res["flujo"]:
        if f[1] == "comisión":
            com["reserva" if f[3] in reserva else "acciones"] -= f[2]
    ret = -sum(f[2] for f in res["flujo"] if f[1] == "retención")
    d = res["dias"][-1]
    return {"ordenes_compra_acciones": n["compra"], "ordenes_venta_acciones": n["venta"],
            "ordenes_compra_reserva": n["compra reserva"], "ordenes_venta_reserva": n["venta reserva"],
            "ordenes_totales": n["compra"] + n["venta"] + n["compra reserva"] + n["venta reserva"],
            "comisiones_acciones_usd": round(com["acciones"], 2), "comisiones_reserva_usd": round(com["reserva"], 2),
            "comisiones_totales_usd": round(com["acciones"] + com["reserva"], 2),
            "retenciones_cobradas_usd": round(ret, 2),
            "retenciones_devengadas_operaciones_usd": round(sum(p.get("retencion", 0.0) for p in res["operaciones"]), 2),
            "coste_hipotetico_liquidacion_final_posiciones_usd": round(float(d["coste_liquidacion_posiciones"]), 2),
            "coste_hipotetico_liquidacion_final_reserva_usd": round(float(d["coste_liquidacion_reserva"]), 2)}


def main(priv22, priv25):
    priv22, priv25 = Path(priv22), Path(priv25)
    if priv25.exists() and any(priv25.iterdir()):
        sys.exit(f"{priv25} ya tiene contenido: usa una carpeta nueva")
    priv25.mkdir(parents=True, exist_ok=True)
    alm = AlmacenF22(priv22 / "series", M.F22 / "precios" / "registro_splits.csv.gz")
    CAL = [d for d in alm("SPY").fechas if "2021-10-01" <= d <= "2026-09-30"]
    iwm = alm("IWM")
    FI = FiltroIWM(iwm.fechas, iwm.close_tr)
    est = [FI.tres_cierres(d)[0] for d in CAL]
    divs = defaultdict(list)
    for r in M.leer(priv22 / "registro_dividendos.csv.gz"):
        if CAL[0] <= r["fecha_ex"] <= CAL[-1]:
            divs[r["simbolo_yahoo"]].append((r["fecha_ex"], float(r["dividendo_nominal"])))
    D = K.DatosF22(alm, CAL, dict(divs))
    tipos = V.TiposBCE(X0001)
    res_total = {"supuestos": {"capital_eur": CAPITAL_EUR, "coste_conversion_principal": COSTE_CONVERSION,
                               "reserva": {"filtro_activado": UCITS[0], "filtro_desactivado": UCITS[1]},
                               "comision_por_orden": K.FEE, "retencion_dividendos_principal": 0.15,
                               "dias_cobro_dividendo_principal": 45, "tipo_bce": "X0001 (eurusd_bce.csv)"}}
    # sesiones de EE. UU. sin sesión de la reserva en Londres
    res_total["reserva_sin_sesion_en_londres"] = {s: sum(1 for i in range(len(CAL)) if not D.serie(s)["open"][i] > 0) for s in UCITS}
    res_total["sesiones_con_tipo_bce_heredado"] = sum(1 for d in CAL if tipos.valoracion(d)[2])

    # señales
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
    claves_o, _ = M.senales_originales()
    estado_f22 = {(r["mail"], r["ticker"]): r for r in M.leer(M.F22 / "precios" / "fichas_estado_precios.csv.gz")}
    sen_o, omit_o = M.preparar_f22(claves_o, CAL, estado_f22)

    escenarios = []
    curvas = {}

    def correr(cod, grupo, nombre, cfg, sen_, omit_, coste_conv=COSTE_CONVERSION, capital_usd=None, guardar=None, etiqueta="Stonks Sensibilidad"):
        conv = V.conversion_inicial(CAPITAL_EUR, tipos, CAL[0], coste_conv)
        cap = capital_usd if capital_usd is not None else conv["usd"]
        res = K.simular([dict(s) for s in sen_], D, cfg, est, cap)
        rs = M.resumen(res, len(sen_), omit_)
        rs["resultado_reserva_y_efectivo_usd"] = round(rs["patrimonio_final_usd"] - cap - rs["resultado_operaciones_usd"], 2)
        rs.update(codigo=cod, grupo=grupo, nombre=nombre, etiqueta=etiqueta, configuracion=dict(cfg),
                  capital_inicial_usd=cap, coste_conversion=coste_conv if capital_usd is None else None)
        rs.pop("ordenes_reserva", None)
        rs.update(ordenes_y_costes(res, set(cfg.get("activos_reserva", ("SPY", "BIL")))))
        if cfg.get("diferencial_estimado"):
            rs["medio_diferencial_aplicado"] = diferencial_aplicado(res, cfg)
        rs["conciliacion_usd"] = conciliar_usd(res, cfg, cap)
        if capital_usd is None:
            libro = V.libro_eur(res["dias"], tipos, conv, coste_conv)
            rs["conversion_inicial"] = conv
            rs["conciliacion_eur"] = V.conciliar_eur(libro, conv)
            u = libro[-1]
            rs.update(patrimonio_final_eur=u["patrimonio_eur"], patrimonio_liquidable_final_eur=u["patrimonio_liquidable_eur"],
                      patrimonio_liquidable_final_usd=u["patrimonio_liquidable_usd"], tipo_final=u["usd_por_eur"],
                      patrimonio_minimo_eur=min(r["patrimonio_eur"] for r in libro),
                      fecha_patrimonio_minimo_eur=min(libro, key=lambda r: r["patrimonio_eur"])["fecha"])
        else:
            libro = None
        escenarios.append(rs)
        if libro is not None:
            curvas[cod] = [r["patrimonio_eur"] for r in libro]
        if guardar:
            ops = M.filas_operaciones(res, cfg, info)
            rs["desglose_operaciones"] = M.desglose(ops)
            M.escribir(OUT / guardar / "operaciones.csv", ops, M.CAMPOS_OP_PUB)
            M.escribir(priv25 / guardar / "operaciones_completas.csv.gz", ops, M.CAMPOS_OP_PRIV)
            if libro is not None:
                M.escribir(OUT / guardar / "libro_diario_eur.csv", libro, CAMPOS_EUR)
                M.escribir(OUT / guardar / "conversiones.csv", [conv], list(conv.keys()))
            dias = [{**d, **{c: round(float(d[c]), 2) for c in ("patrimonio", "efectivo", "posiciones", "reserva", "dividendos_pendientes",
                                                               "comisiones_dia", "dividendos_cobrados_dia", "coste_liquidacion_posiciones",
                                                               "coste_liquidacion_reserva")}} for d in res["dias"]]
            M.escribir(OUT / guardar / "libro_diario_usd.csv", dias, CAMPOS_DIA_USD)
            fl = [{"fecha": f[0], "tipo": f[1], "importe_usd": round(float(f[2]), 2), "referencia": f[3]} for f in res["flujo"]]
            M.escribir(OUT / guardar / "diario_efectivo_usd.csv.gz", fl, ["fecha", "tipo", "importe_usd", "referencia"])
            om = [{"mail": o["clave"][0], "ticker": o["clave"][1], "fecha": o["fecha"], "motivo": o["motivo"]}
                  for o in sorted(omit_ + res["omitidas"], key=lambda o: (o["clave"], o["fecha"]))]
            M.escribir(OUT / guardar / "senales_no_ejecutadas.csv", om, ["mail", "ticker", "fecha", "motivo"])
        return res, libro

    def diferencial_aplicado(res, cfg):
        """Mitad del diferencial estimado en las órdenes de acciones (entrada y salida) y de la reserva."""
        import numpy as np
        acc = []
        for p in res["operaciones"]:
            acc.append(D.medio_diferencial(p["s"]["simbolo"], p["i0"]))
            if p["salida"]:
                acc.append(D.medio_diferencial(p["s"]["simbolo"], CAL.index(p["salida"])))
        resv = [D.medio_diferencial(f[3], CAL.index(f[0])) for f in res["flujo"] if f[1] in ("compra reserva", "venta reserva")]
        def q(x):
            x = np.array(x)
            return {"ordenes": len(x), "media": round(float(x.mean()), 6), "mediana": round(float(np.median(x)), 6),
                    "p90": round(float(np.percentile(x, 90)), 6)}
        return {"acciones": q(acc), "reserva_diagnostico_no_aplicado": q(resv)}

    def conciliar_usd(res, cfg, cap):
        old = M.CAP
        M.CAP = cap
        try:
            return M.conciliar(res, D, cfg)
        finally:
            M.CAP = old

    # ---------------- puente F2.4 -> F2.5
    r0, _ = correr("E0", "puente", "F2.4 Reconstruido principal (10.000 USD, SPY/BIL, sin retención)", dict(K.CORREGIDO), sen, omit,
                   capital_usd=10_000.0)
    assert escenarios[-1]["patrimonio_final_usd"] == 12528.60, escenarios[-1]["patrimonio_final_usd"]
    correr("E1", "puente", "10.000 EUR convertidos al tipo BCE sin coste", dict(K.CORREGIDO), sen, omit, coste_conv=0.0)
    correr("E2", "puente", "coste de conversión supuesto del 0,25 %", dict(K.CORREGIDO), sen, omit)
    correr("E3", "puente", "reserva UCITS en USD (CSPX.L / IB01.L)", {**K.CORREGIDO, "activos_reserva": UCITS}, sen, omit)
    rp, libro_p = correr("E4", "puente", "retención del 15 % en dividendos de EE. UU. = Stonks Reconstruido principal EUR",
                         dict(PRINCIPAL), sen, omit, guardar="principal", etiqueta="Stonks Reconstruido")
    # ---------------- capas de costes
    correr("C1", "capas", "bruta: sin comisiones (solo referencia)", {**PRINCIPAL, "comisiones": "ninguna"}, sen, omit)
    D.sin_diferencial.clear()
    correr("C3", "capas", "tras costes estimados: más medio diferencial de Corwin-Schultz por orden de acciones",
           {**PRINCIPAL, "diferencial_estimado": True}, sen, omit, guardar="capa_costes_estimados")
    escenarios[-1]["ordenes_sin_estimacion_de_diferencial"] = len(D.sin_diferencial)
    for pb in (10, 25, 50, 100):
        correr(f"C4_{pb}", "capas", f"deslizamiento de {pb} pb por lado en cada orden", {**PRINCIPAL, "deslizamiento_pb": pb}, sen, omit)
    # ---------------- sensibilidades
    for dias in (30, 60):
        correr(f"D{dias}", "sensibilidades", f"dividendos cobrados {dias} días después de la fecha ex", {**PRINCIPAL, "dias_cobro_dividendo": dias}, sen, omit)
    for cc in (0.0, 0.001, 0.005):
        correr(f"X{cc * 100:g}", "sensibilidades", f"coste de conversión del {cc * 100:g} %".replace(".", ","), dict(PRINCIPAL), sen, omit, coste_conv=cc)
    for rt in (0.0, 0.30):
        correr(f"R{rt * 100:g}", "sensibilidades", f"retención de dividendos del {rt * 100:g} %", {**PRINCIPAL, "retencion_dividendos": rt}, sen, omit)
    sin_cap = {(r["mail"], r["ticker"]) for r in principal if "MARKET_CAP_UNAVAILABLE" in r["alertas"]}
    saltos = {(r["mail"], r["ticker"]) for r in principal if rev.get((r["mail"], r["ticker"])) == "señal depende de un salto no verificable"}
    assert len(sin_cap) == 545 and len(saltos) == 10
    correr("S1", "sensibilidades", "sin las 545 señales con capitalización no verificable", dict(PRINCIPAL),
           [s for s in sen if s["clave"] not in sin_cap], omit, guardar="sensibilidades/S1_sin_cap_no_verificable")
    correr("S2", "sensibilidades", "sin las 10 señales que dependen de un salto no verificable", dict(PRINCIPAL),
           [s for s in sen if s["clave"] not in saltos], omit)
    correr("S3", "sensibilidades", "sin las 545 y sin las 10", dict(PRINCIPAL),
           [s for s in sen if s["clave"] not in sin_cap and s["clave"] not in saltos], omit)
    correr("S4", "sensibilidades", "acciones fraccionadas", {**PRINCIPAL, "acciones": "fracciones"}, sen, omit)
    correr("S6", "sensibilidades", "salidas forzadas por fin de serie con -30 %", {**PRINCIPAL, "castigo_forzada": 0.30}, sen, omit)
    correr("S7", "sensibilidades", "salidas forzadas por fin de serie con -100 %", {**PRINCIPAL, "castigo_forzada": 1.00}, sen, omit)
    # ---------------- análisis separados
    correr("A1", "separados", "señales con filtro de analistas (análisis separado, no se usa para elegir)", dict(PRINCIPAL), sen_a, omit_a,
           guardar="con_analistas", etiqueta="Stonks Reconstruido (con analistas, análisis separado)")
    correr("O1", "separados", "señales de Stonks Original con identidad verificada y el modelo EUR", dict(PRINCIPAL), sen_o, omit_o,
           guardar="original_senales_modelo_eur", etiqueta="Stonks Sensibilidad (señales originales)")

    # ---------------- esquema de comparación de F2.6 (sin calcular)
    esquema = esquema_f26()
    (OUT / "esquema_comparacion_F26.json").write_text(json.dumps(esquema, indent=1, ensure_ascii=False) + "\n")

    res_total["escenarios"] = escenarios
    princ = next(e for e in escenarios if e["codigo"] == "E4")
    base = princ["patrimonio_final_eur"]
    filas = []
    for e in escenarios:
        filas.append({k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, dict) else v) for k, v in e.items()
                      if k in ("codigo", "grupo", "nombre", "etiqueta", "senales_al_simulador", "operaciones", "abiertas_al_final",
                               "capital_inicial_usd", "patrimonio_final_usd", "patrimonio_final_eur", "patrimonio_liquidable_final_usd",
                               "patrimonio_liquidable_final_eur", "resultado_operaciones_usd", "resultado_reserva_y_efectivo_usd",
                               "ordenes_totales", "comisiones_acciones_usd", "comisiones_reserva_usd", "retenciones_cobradas_usd",
                               "dividendos_cobrados_usd", "no_ejecutadas_por_motivo")})
        filas[-1]["frente_al_principal_eur"] = round(e["patrimonio_final_eur"] - base, 2) if "patrimonio_final_eur" in e else ""
    M.escribir(OUT / "resumen_escenarios.csv", filas, list(filas[0].keys()))
    M.escribir(OUT / "patrimonio_eur_por_escenario.csv", [{"fecha": d, **{k: v[i] for k, v in curvas.items()}} for i, d in enumerate(CAL)],
               ["fecha"] + list(curvas))
    (OUT / "resumen_f25.json").write_text(json.dumps(res_total, indent=1, ensure_ascii=False, default=M._fmt) + "\n")
    print(json.dumps([(e["codigo"], e["operaciones"], e["patrimonio_final_usd"], e.get("patrimonio_final_eur"),
                       e.get("patrimonio_liquidable_final_eur")) for e in escenarios], ensure_ascii=False, default=M._fmt))


def esquema_f26():
    comunes = {"periodo": "01/10/2021 - 30/09/2026 (sesiones de EE. UU.)", "capital": "10.000 EUR",
               "cuenta": "multidivisa, saldo operativo en la divisa del instrumento, valoración diaria en EUR con el tipo BCE (motor/divisa.py)",
               "comision": "0,1 % por orden ejecutada, cada compra y cada venta", "coste_conversion": "0,25 % (supuesto), sensibilidades 0 / 0,1 / 0,5 %",
               "acciones": "enteras", "dividendos": "retención 15 % en EE. UU., cobro 45 días después de la fecha ex",
               "valoracion": "a mercado y liquidable (costes de salida y conversión)", "periodo_sellado": "no se usa"}
    return {
        "objetivo": "Aislar el valor incremental de las señales frente a mantener el capital en la reserva, después de todos los costes.",
        "condiciones_comunes": comunes,
        "comparacion_fundamental": {"a": "C1 Stonks Reconstruido principal (E4)", "b": "C2 Solo reserva",
                                    "medida": "diferencia diaria de patrimonio en EUR (a - b), su acumulado y su distribución; "
                                              "bootstrap por bloques de 21 y 63 sesiones (F2.0 §4.11)",
                                    "motivo": "misma reserva, mismo filtro, mismas órdenes y costes: la diferencia solo se debe a las señales"},
        "comparadores": [
            {"id": "C1", "nombre": "Stonks Reconstruido principal", "definicion": "escenario E4 de F2.5, sin cambios"},
            {"id": "C2", "nombre": "Solo reserva con el mismo filtro, órdenes y costes",
             "definicion": "motor/cartera.simular sin señales con la configuración de E4: CSPX.L con el filtro IWM de 3 cierres activado, IB01.L desactivado, una orden neta por sesión en Londres, 0,1 % por orden"},
            {"id": "C3", "nombre": "SPY comprar y mantener", "definicion": "compra de SPY en la primera apertura con todo el USD convertido; dividendos netos del 15 % cobrados a 45 días y reinvertidos cuando alcanzan una acción (F2.0 §4.10, 1)"},
            {"id": "C4", "nombre": "BIL comprar y mantener", "definicion": "igual que C3 con BIL (referencia histórica de EE. UU., D7)"},
            {"id": "C5", "nombre": "Comparador UCITS para un inversor europeo",
             "definicion": "SXR8.DE (iShares Core S&P 500 UCITS, acumulación, en EUR en Xetra) comprado en la primera apertura con los 10.000 EUR, sin conversión de divisa; 0,1 % por orden"},
            {"id": "C6", "nombre": "Mismas señales con la reserva original SPY/BIL", "definicion": "escenario E3 menos el cambio de reserva (E2), para separar el efecto UCITS"}],
        "metricas_previstas": "F2.0 §4.11 (CAGR, volatilidad, máxima caída, Sharpe y Sortino con €STR, bootstrap, concentración, DSR como indicio)",
        "sesgos": "escenarios B y C de supervivencia de F2.3 incorporados como operaciones simuladas; B no es libre de sesgo y C es extremo",
        "estado": "preparado, sin calcular: los resultados se entregan en F2.6"}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
