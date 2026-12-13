"""Tests de F2.4: motor de cartera (reglas de ejecución, efectivo, splits, dividendos, salidas forzadas) y salidas
públicas (reproducción de E0001, conciliación al céntimo, puente y ausencia de precios)."""
import csv
import gzip
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

AUD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUD))
from motor import cartera as K  # noqa: E402

F24 = AUD / "fase2" / "f24"


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


# ---------- datos sintéticos con la interfaz de SerieF22 ----------
class Serie:
    def __init__(self, fechas, open_, close, splits=()):
        self.fechas = list(fechas)
        self.open_n = np.array(open_, dtype=float)
        self.close_n = np.array(close, dtype=float)
        self.close_tr = self.close_n.copy()
        self.close_aj = self.close_n.copy()
        self.high_n = self.close_n.copy()
        self.low_n = self.close_n.copy()
        self.splits = list(splits)


def calendario(n, inicio=date(2022, 1, 3)):
    return [(inicio + timedelta(days=k)).isoformat() for k in range(n)]


def datos(n, acciones, dividendos=None, spy=100.0, bil=50.0):
    """acciones: símbolo -> (open, close, splits) sobre el calendario; SPY y BIL planos salvo que se den listas."""
    cal = calendario(n)
    series = {"SPY": Serie(cal, *(spy if isinstance(spy, tuple) else ([spy] * n, [spy] * n))),
              "BIL": Serie(cal, [bil] * n, [bil] * n)}
    for sym, (o, c, sp) in acciones.items():
        k = len(o)
        series[sym] = Serie(cal[:k], o, c, sp)
    return K.DatosF22(lambda s: series.get(s), cal, dividendos or {}), cal


def senal(sym, i0, cik=None, mail=None):
    return {"clave": (mail or f"m{i0}", sym), "simbolo": sym, "cik": cik or sym, "mail": mail or f"m{i0}", "i0": i0}


def cuadra(res, capital=10_000.0):
    """El diario de efectivo explica el efectivo final al céntimo y el patrimonio es la suma de sus componentes."""
    total = round(capital * 100) + sum(round(f[2] * 100) for f in res["flujo"])
    assert total == round(res["efectivo_final"] * 100)
    for d in res["dias"]:
        comp = sum(round(float(d[c]) * 100) for c in ("efectivo", "posiciones", "reserva", "dividendos_pendientes"))
        assert comp == round(float(d["patrimonio"]) * 100)
        assert d["efectivo"] >= 0


C = dict(K.CORREGIDO)


def test_entrada_en_apertura_con_patrimonio_de_ayer():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())},
                   spy=([100.0] * n, [100.0, 150.0] + [150.0] * (n - 2)))
    r = K.simular([senal("AAA", 1)], D, C, [True] * n)
    op = r["operaciones"][0]
    # día 0: reserva 99 SPY (10.000 / 100,1), efectivo 90,10, patrimonio de cierre 9.990,10.
    # día 1: objetivo 2 % del patrimonio de AYER (199,80), no del cierre del día 1 (SPY +50 %)
    assert r["dias"][0]["patrimonio"] == pytest.approx(9990.10)
    assert op["sh_entrada"] == 19 and op["precio_entrada"] == 10.0
    assert op["importe"] == pytest.approx(190.0 + 0.19)
    cuadra(r)


def test_venta_al_cierre_y_efectivo_hasta_la_apertura_siguiente():
    n = 30
    o = [10.0] * n
    c = [10.0] * 21 + [12.0] * (n - 21)
    D, cal = datos(n, {"AAA": (o, c, ())}, spy=([100.0] * 22 + [110.0] * (n - 22), [100.0] * 21 + [105.0] + [110.0] * (n - 22)))
    r = K.simular([senal("AAA", 0)], D, C, [True] * n)
    op = r["operaciones"][0]
    assert op["salida"] == cal[21] and op["sesiones"] == 21 and op["motivo_salida"] == "TIME_EXIT_21"
    assert op["valor_salida"] == pytest.approx(19 * 12.0 - round(19 * 12.0 * 0.001, 2))
    d21, d22 = r["dias"][21], r["dias"][22]
    # el día de la venta el efectivo queda libre y no se compra reserva hasta la apertura siguiente
    assert d21["efectivo"] >= op["valor_salida"]
    compras22 = [f for f in r["flujo"] if f[0] == cal[22] and f[1] == "compra reserva"]
    assert compras22 and all(f[0] != cal[21] for f in r["flujo"] if f[1] == "compra reserva" and f[2] < -100)
    # el efectivo de la venta no gana la subida de SPY entre el cierre 21 y la apertura 22 (105 -> 110): compra a 110
    assert d22["efectivo"] < 110.0 * 1.002
    cuadra(r)


def test_filtro_apagado_no_compra_y_reserva_en_bil():
    n = 25
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 3)], D, C, [False] * n)
    assert not r["operaciones"]
    assert r["omitidas"][0]["motivo"] == "MARKET_FILTER_OFF"
    assert r["reserva_final"]["BIL"] > 0 and r["reserva_final"]["SPY"] == 0
    cuadra(r)


def test_cambio_de_filtro_vende_un_activo_y_compra_el_otro_con_comision():
    n = 6
    D, cal = datos(n, {})
    r = K.simular([], D, C, [True, True, True, False, False, False])
    ventas = [f for f in r["flujo"] if f[0] == cal[3] and f[1] == "venta reserva"]
    compras = [f for f in r["flujo"] if f[0] == cal[3] and f[1] == "compra reserva"]
    comis = [f for f in r["flujo"] if f[0] == cal[3] and f[1] == "comisión"]
    assert ventas and ventas[0][3] == "SPY" and compras and compras[0][3] == "BIL" and len(comis) == 2
    # sin movimientos los demás días: una sola orden neta y ninguna orden cuando no hay efectivo nuevo
    assert not [f for f in r["flujo"] if f[0] in (cal[1], cal[2], cal[4], cal[5])]
    cuadra(r)


def test_accion_mas_cara_que_el_objetivo_no_se_compra():
    n = 25
    D, cal = datos(n, {"CARA": ([500.0] * n, [500.0] * n, ())})
    r = K.simular([senal("CARA", 1)], D, C, [True] * n)
    assert r["omitidas"][0]["motivo"] == "BELOW_ONE_SHARE"
    r2 = K.simular([senal("CARA", 1)], D, {**C, "acciones": "fracciones"}, [True] * n)
    assert len(r2["operaciones"]) == 1 and r2["operaciones"][0]["sh"] < 1


def test_ya_en_cartera_por_cik_aunque_cambie_el_simbolo():
    n = 30
    D, cal = datos(n, {"OLD": ([10.0] * n, [10.0] * n, ()), "NEW": ([10.0] * n, [10.0] * n, ())})
    sen = [senal("OLD", 1, cik="1"), senal("NEW", 3, cik="1")]
    r = K.simular(sen, D, C, [True] * n)
    assert len(r["operaciones"]) == 1 and r["omitidas"][0]["motivo"] == "ALREADY_HELD"
    r2 = K.simular(sen, D, {**C, "en_cartera": "simbolo"}, [True] * n)
    assert len(r2["operaciones"]) == 2


def test_contrasplit_ajusta_acciones_y_paga_la_fraccion():
    n = 30
    o = [10.0] * 5 + [100.0] * (n - 5)
    c = [10.0] * 5 + [100.0] * (n - 5)
    D, cal = datos(n, {"RS": (o, c, [(calendario(n)[5], 0.1)])})
    r = K.simular([senal("RS", 1)], D, C, [True] * n)
    op = r["operaciones"][0]
    assert op["sh_entrada"] == 19 and op["sh"] == 1  # 19 x 0,1 = 1,9 -> 1 acción y 0,9 en efectivo
    assert op["efectivo_fracciones"] == pytest.approx(0.9 * 100.0)
    assert op["splits"] == [f"{cal[5]} x0.1"]
    cuadra(r)


def test_dividendo_cuenta_desde_la_fecha_ex_y_se_cobra_45_dias_despues():
    n = 80
    cal = calendario(n)
    D, _ = datos(n, {"DIV": ([10.0] * n, [10.0] * n, ())}, dividendos={"DIV": [(cal[5], 0.5)]})
    r = K.simular([senal("DIV", 1)], D, C, [True] * n)
    op = r["operaciones"][0]
    assert op["dividendos"] == pytest.approx(19 * 0.5)
    assert r["dias"][5]["dividendos_pendientes"] == pytest.approx(9.5)
    cobro = [f for f in r["flujo"] if f[1] == "dividendo"]
    assert len(cobro) == 1 and cobro[0][0] == cal[50]  # 45 días naturales después de la fecha ex
    assert r["dias"][49]["dividendos_pendientes"] == pytest.approx(9.5) and r["dias"][50]["dividendos_pendientes"] == 0
    cuadra(r)
    r0 = K.simular([senal("DIV", 1)], D, {**C, "dias_cobro_dividendo": 0}, [True] * n)
    assert [f for f in r0["flujo"] if f[1] == "dividendo"][0][0] == cal[5]


def test_compra_en_fecha_ex_no_cobra_el_dividendo():
    n = 30
    cal = calendario(n)
    D, _ = datos(n, {"DIV": ([10.0] * n, [10.0] * n, ())}, dividendos={"DIV": [(cal[1], 0.5)]})
    r = K.simular([senal("DIV", 1)], D, C, [True] * n)
    assert r["operaciones"][0]["dividendos"] == 0


def test_salida_forzada_por_fin_de_serie_y_castigo():
    n = 30
    D, cal = datos(n, {"END": ([10.0] * 6, [10.0] * 5 + [8.0], ())})
    r = K.simular([senal("END", 1)], D, C, [True] * n)
    op = r["operaciones"][0]
    assert op["motivo_salida"] == "FORCED_EXIT_END_OF_SERIES" and op["salida"] == cal[6]
    assert op["valor_salida"] == pytest.approx(19 * 8.0 - round(19 * 8.0 * 0.001, 2))
    r30 = K.simular([senal("END", 1)], D, {**C, "castigo_forzada": 0.30}, [True] * n)
    assert r30["operaciones"][0]["valor_salida"] == pytest.approx(19 * 8.0 * 0.7 - round(19 * 8.0 * 0.7 * 0.001, 2))
    r100 = K.simular([senal("END", 1)], D, {**C, "castigo_forzada": 1.0}, [True] * n)
    assert r100["operaciones"][0]["valor_salida"] == 0
    cuadra(r)


def test_sin_precio_el_dia_21_espera_al_siguiente_cierre():
    n = 30
    c = [10.0] * 21 + [np.nan] + [11.0] * (n - 22)
    D, cal = datos(n, {"GAP": ([10.0] * n, c, ())})
    r = K.simular([senal("GAP", 0)], D, C, [True] * n)
    op = r["operaciones"][0]
    assert op["salida"] == cal[22] and op["sesiones"] == 22 and op["motivo_salida"] == "TIME_EXIT_21"


def test_sin_apertura_el_dia_de_entrada_no_compra():
    n = 25
    o = [10.0, np.nan] + [10.0] * (n - 2)
    D, cal = datos(n, {"NOO": (o, [10.0] * n, ())})
    r = K.simular([senal("NOO", 1)], D, C, [True] * n)
    assert r["omitidas"][0]["motivo"] == "NO_TRADE_ON_ENTRY_DAY"


def test_efectivo_insuficiente_con_cartera_llena():
    n = 40
    acc = {f"S{k}": ([10.0] * n, [10.0] * n, ()) for k in range(60)}
    D, cal = datos(n, acc)
    sen = [senal(f"S{k}", 1) for k in range(60)]
    r = K.simular(sen, D, C, [True] * n)
    motivos = {o["motivo"] for o in r["omitidas"]}
    assert "INSUFFICIENT_CASH" in motivos and len(r["operaciones"]) < 60
    cuadra(r)


# ---------- salidas públicas ----------
@pytest.fixture(scope="module")
def resumen():
    return json.loads((F24 / "resumen_f24.json").read_text())


def test_modo_original_repite_E0001(resumen):
    e = resumen["modo_original_vs_E0001"]
    assert e["operaciones_identicas"] == 557 == e["operaciones_E0001"] == e["operaciones_motor"]
    assert e["sesiones_con_patrimonio_efectivo_o_posiciones_distintos"] == 0
    assert e["patrimonio_final_motor"] == e["patrimonio_final_E0001"]
    filas = leer(F24 / "original" / "reconciliacion_operaciones_E0001.csv")
    assert len(filas) == 557 and all(f["identica"] == "True" for f in filas)


def test_conciliacion_al_centimo(resumen):
    escenarios = [p for p in resumen["puente"] if "conciliacion" in p] + resumen["sensibilidades"]
    assert len(escenarios) >= 10
    for p in escenarios:
        c = p["conciliacion"]
        assert c["sesiones_con_efectivo_distinto_del_diario"] == 0
        assert c["sesiones_con_patrimonio_distinto_de_componentes"] == 0
        assert c["sesiones_con_posiciones_distintas_de_la_revaloracion"] == 0
        assert c["operaciones_con_movimientos_distintos_de_su_resultado"] == 0
        assert c["efectivo_negativo"] == 0


def test_puente_termina_en_la_configuracion_corregida(resumen):
    pasos = resumen["puente"]
    assert [p["paso"] for p in pasos] == [f"B{k}" for k in range(12)]
    assert pasos[0]["configuracion"] == K.ORIGINAL
    for p in pasos[9:]:
        assert p["configuracion"] == K.CORREGIDO
    assert pasos[11]["senales_entrada"] == resumen["senales_reconstruido"]["principal"] == 3495
    assert pasos[10]["senales_entrada"] == resumen["senales_reconstruido"]["con_analistas"] == 1766


def test_descomposicion_del_puente_suma():
    for r in leer(F24 / "puente" / "pasos_consecutivos.csv"):
        d_pat = float(r["variacion_patrimonio_final_usd"])
        assert d_pat == pytest.approx(float(r["variacion_resultado_operaciones_usd"])
                                      + float(r["variacion_resultado_reserva_y_efectivo_usd"]), abs=0.011)
        d_ops = float(r["variacion_resultado_operaciones_usd"])
        partes = (float(r["comunes_efecto_tamano_usd"]) + float(r["comunes_efecto_rentabilidad_usd"])
                  + float(r["resultado_solo_nuevo_usd"]) - float(r["resultado_solo_anterior_usd"]))
        assert d_ops == pytest.approx(partes, abs=0.05)


def test_sensibilidades_excluyen_lo_aprobado(resumen):
    s = {x["escenario"]: x for x in resumen["sensibilidades"]}
    principal = resumen["puente"][11]
    assert s["S1"]["senales_al_simulador"] == principal["senales_al_simulador"] - 545
    assert s["S2"]["senales_al_simulador"] == principal["senales_al_simulador"] - 10
    assert s["S3"]["senales_al_simulador"] == principal["senales_al_simulador"] - 555
    assert resumen["senales_reconstruido"]["principal_por_estado_capitalizacion"] == {"no verificable": 545, "verificada": 2950}


def test_salidas_publicas_sin_precios_ni_acciones():
    prohibidas = {"precio_entrada", "precio_salida", "acciones_entrada", "acciones_salida", "rel_salida",
                  "market_cap_num", "dollar_volume", "chase_pct", "from_high", "upside"}
    for p in sorted(F24.rglob("*.csv*")):
        op = gzip.open if p.suffix == ".gz" else open
        with op(p, "rt", newline="") as f:
            cab = set(next(csv.reader(f)))
        assert not (cab & prohibidas), (p, cab & prohibidas)


def test_operaciones_publicas_cuadran_con_el_libro():
    ops = leer(F24 / "principal" / "operaciones.csv")
    dias = leer(F24 / "principal" / "libro_diario.csv")
    assert len(ops) == 1098
    for o in ops:
        neto = float(o["valor_salida_neto"]) + float(o["dividendos_devengados"]) + float(o["efectivo_por_fracciones"])
        assert float(o["resultado_usd"]) == pytest.approx(neto - float(o["importe_compra_con_comision"]), abs=1e-6)
    abiertas = [o for o in ops if o["abierta_al_final"] == "True"]
    assert int(dias[-1]["n_posiciones"]) == len(abiertas)
    assert round(sum(float(o["valor_salida_neto"]) for o in abiertas), 2) == pytest.approx(float(dias[-1]["posiciones"]), abs=0.01)
