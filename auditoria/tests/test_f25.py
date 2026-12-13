"""Tests de F2.5: cuenta multidivisa en EUR (tipos BCE con disponibilidad, conversión inicial, libro EUR y su
conciliación), costes completos del motor (comisión en cada orden, retención, deslizamiento, reserva sin sesión en
Londres, coste de liquidación), comparadores preparados para F2.6 y salidas públicas."""
import csv
import gzip
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

AUD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUD))
from motor import cartera as K  # noqa: E402
from motor import comparadores as CMP  # noqa: E402
from motor import divisa as FX  # noqa: E402

F25 = AUD / "fase2" / "f25"
C = dict(K.CORREGIDO)


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Serie:
    def __init__(self, fechas, open_, close, splits=(), high=None, low=None):
        self.fechas = list(fechas)
        self.open_n = np.array(open_, dtype=float)
        self.close_n = np.array(close, dtype=float)
        self.close_tr = self.close_n.copy()
        self.close_aj = self.close_n.copy()
        self.high_n = np.array(high if high is not None else close, dtype=float)
        self.low_n = np.array(low if low is not None else close, dtype=float)
        self.splits = list(splits)


def calendario(n, inicio=date(2022, 1, 3)):
    return [(inicio + timedelta(days=k)).isoformat() for k in range(n)]


def datos(n, acciones, dividendos=None, on=("SPY", 100.0), off=("BIL", 50.0)):
    """acciones: símbolo -> Serie o (open, close, splits). on/off: (símbolo, precio fijo) o (símbolo, (open, close))."""
    cal = calendario(n)
    series = {}
    for sym, p in (on, off):
        o, c = (p if isinstance(p, tuple) else ([p] * n, [p] * n))
        series[sym] = Serie(cal, o, c)
    for sym, v in acciones.items():
        series[sym] = v if isinstance(v, Serie) else Serie(cal[:len(v[0])], v[0], v[1], v[2])
    return K.DatosF22(lambda s: series.get(s), cal, dividendos or {}), cal


def senal(sym, i0, cik=None):
    return {"clave": (f"m{i0}", sym), "simbolo": sym, "cik": cik or sym, "mail": f"m{i0}", "i0": i0}


def cuadra(res, capital=10_000.0):
    total = round(capital * 100) + sum(round(f[2] * 100) for f in res["flujo"])
    assert total == round(res["efectivo_final"] * 100)
    for d in res["dias"]:
        comp = sum(round(float(d[c]) * 100) for c in ("efectivo", "posiciones", "reserva", "dividendos_pendientes"))
        assert comp == round(float(d["patrimonio"]) * 100)
        assert d["efectivo"] >= 0


# ---------- tipos BCE: disponibilidad ----------
@pytest.fixture
def tipos(tmp_path):
    p = tmp_path / "eurusd.csv"
    p.write_text("fecha_referencia,usd_por_eur\n2022-01-03,1.10\n2022-01-04,1.20\n2022-01-06,1.25\n2022-01-07,\n", encoding="utf-8")
    return FX.TiposBCE(p)


def test_tipo_de_apertura_es_el_del_dia_anterior(tipos):
    # a la apertura de EE. UU. el tipo del día aún no está publicado (16:00 CET)
    assert tipos.antes_de_apertura("2022-01-04") == (1.10, "2022-01-03")
    assert tipos.antes_de_apertura("2022-01-06") == (1.20, "2022-01-04")
    with pytest.raises(ValueError):
        tipos.antes_de_apertura("2022-01-03")


def test_tipo_de_valoracion_es_el_del_dia_o_el_ultimo_publicado_marcado(tipos):
    assert tipos.valoracion("2022-01-04") == (1.20, "2022-01-04", False)
    # 05/01 sin tipo (festivo TARGET): se hereda el del 04 y queda marcado; el vacío del 07 no cuenta como tipo
    assert tipos.valoracion("2022-01-05") == (1.20, "2022-01-04", True)
    assert tipos.valoracion("2022-01-07") == (1.25, "2022-01-06", True)


def test_conversion_inicial_cobra_el_coste_en_eur_y_usa_el_tipo_previo(tipos):
    c = FX.conversion_inicial(10_000.0, tipos, "2022-01-04", 0.0025)
    assert c["coste_eur"] == 25.0 and c["eur_convertidos"] == 9975.0
    assert c["usd_por_eur"] == 1.10 and c["fecha_tipo"] == "2022-01-03"
    assert c["usd"] == round(9975.0 * 1.10, 2)


def test_libro_eur_componentes_y_descomposicion_del_tipo(tipos):
    conv = FX.conversion_inicial(10_000.0, tipos, "2022-01-04", 0.0)
    dias = [{"fecha": "2022-01-04", "patrimonio": 11000.0, "efectivo": 1000.0, "posiciones": 6000.0, "reserva": 4000.0,
             "dividendos_pendientes": 0.0, "comisiones_dia": 3.0, "coste_liquidacion_posiciones": 6.0,
             "coste_liquidacion_reserva": 4.0},
            {"fecha": "2022-01-05", "patrimonio": 11330.0, "efectivo": 1000.0, "posiciones": 6300.0, "reserva": 4000.0,
             "dividendos_pendientes": 30.0, "comisiones_dia": 0.0, "coste_liquidacion_posiciones": 6.3,
             "coste_liquidacion_reserva": 4.0}]
    f = FX.libro_eur(dias, tipos, conv, 0.005)
    # día 1: el patrimonio en USD no cambia; todo el cambio en EUR es efecto del tipo (1,10 -> 1,20)
    assert f[0]["resultado_dia_eur_tipo_anterior"] == 0.0
    assert f[0]["patrimonio_eur"] == round(1000 / 1.2, 2) + round(6000 / 1.2, 2) + round(4000 / 1.2, 2)
    assert f[0]["efecto_tipo_cambio_eur"] == pytest.approx(f[0]["patrimonio_eur"] - 10_000.0, abs=1e-9)
    # día 2: tipo heredado, el resultado en USD pasa a EUR al tipo anterior y no hay efecto del tipo
    assert f[1]["tipo_heredado"] and f[1]["resultado_dia_eur_tipo_anterior"] == round(330 / 1.2, 2)
    assert abs(f[1]["efecto_tipo_cambio_eur"]) <= 0.045
    # liquidable: costes de salida y conversión hipotética a EUR
    assert f[1]["patrimonio_liquidable_usd"] == round(11330 - 10.3, 2)
    bruto = round(f[1]["patrimonio_liquidable_usd"] / 1.2, 2)
    assert f[1]["patrimonio_liquidable_eur"] == round(bruto - round(bruto * 0.005, 2), 2)
    k = FX.conciliar_eur(f, conv)
    assert k["sesiones_con_componentes_distintos_del_patrimonio_eur"] == 0
    assert k["sesiones_donde_aportacion_mas_resultados_mas_tipo_no_da_el_patrimonio_eur"] == 0
    assert k["sesiones_con_desviacion_mayor_que_la_cota_de_redondeo"] == 0 and k["sesiones_con_tipo_heredado"] == 1


# ---------- motor: costes completos ----------
def test_comision_en_cada_orden_de_acciones_y_reserva():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 1)], D, C, [True] * n)
    com = [f for f in r["flujo"] if f[1] == "comisión"]
    ordenes = [f for f in r["flujo"] if f[1] in ("compra", "venta", "compra reserva", "venta reserva")]
    assert len(com) == len(ordenes)
    for o in ordenes:
        c = [f for f in com if f[0] == o[0] and f[3] == o[3]]
        assert c and any(round(abs(o[2]) * 0.001, 2) == -x[2] for x in c)
    cuadra(r)


def test_sin_comisiones_capa_bruta():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 1)], D, {**C, "comisiones": "ninguna"}, [True] * n)
    assert sum(abs(f[2]) for f in r["flujo"] if f[1] == "comisión") == 0
    assert r["dias"][-1]["patrimonio"] == pytest.approx(10_000.0)
    cuadra(r)


def test_retencion_de_dividendos_dos_apuntes_y_cobro_diferido():
    n = 60
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())}, dividendos={"AAA": [(calendario(n)[5], 1.0)]})
    cfg = {**C, "retencion_dividendos": 0.15, "dias_cobro_dividendo": 30}
    r = K.simular([senal("AAA", 1)], D, cfg, [True] * n)
    sh = r["operaciones"][0]["sh_entrada"]
    div = [f for f in r["flujo"] if f[1] == "dividendo"]
    ret = [f for f in r["flujo"] if f[1] == "retención"]
    assert div and ret and div[0][0] == ret[0][0] == cal[35]
    assert div[0][2] == pytest.approx(sh * 1.0) and ret[0][2] == pytest.approx(-round(sh * 0.15, 2))
    # derecho reconocido en la fecha ex, neto, como pendiente hasta el cobro
    assert r["dias"][5]["dividendos_pendientes"] == pytest.approx(sh - round(sh * 0.15, 2))
    assert r["dias"][34]["dividendos_pendientes"] > 0 and r["dias"][35]["dividendos_pendientes"] == 0
    cuadra(r)


def test_sin_retencion_un_solo_apunte_como_en_f24():
    n = 60
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())}, dividendos={"AAA": [(calendario(n)[5], 1.0)]})
    r = K.simular([senal("AAA", 1)], D, C, [True] * n)
    assert not [f for f in r["flujo"] if f[1] == "retención"]
    assert len([f for f in r["flujo"] if f[1] == "dividendo"]) == 1


def test_deslizamiento_encarece_la_compra_y_abarata_la_venta():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 1)], D, {**C, "deslizamiento_pb": 100}, [True] * n)
    op = r["operaciones"][0]
    assert op["precio_entrada"] == pytest.approx(10.1)
    assert op["precio_salida"] == pytest.approx(9.9)
    assert op["valor_salida"] == pytest.approx(round(op["sh"] * 9.9, 2) - round(round(op["sh"] * 9.9, 2) * 0.001, 2))
    cuadra(r)


def test_diferencial_estimado_solo_en_acciones_y_sin_mirar_adelante():
    n = 40
    hi = [10.2] * n
    lo = [9.8] * n
    D, cal = datos(n, {"AAA": Serie(calendario(n), [10.0] * n, [10.0] * n, (), hi, lo)})
    s0 = D.medio_diferencial("AAA", 0)
    assert s0 == 0.0 and ("AAA", 0) in D.sin_diferencial
    s = D.medio_diferencial("AAA", 25)
    assert 0 < s < 0.05
    # cambiar el futuro no cambia la estimación de la sesión 25
    hi2 = hi[:25] + [20.0] * (n - 25)
    D2, _ = datos(n, {"AAA": Serie(calendario(n), [10.0] * n, [10.0] * n, (), hi2, lo)})
    assert D2.medio_diferencial("AAA", 25) == pytest.approx(s)
    r = K.simular([senal("AAA", 30)], D, {**C, "diferencial_estimado": True}, [True] * n)
    assert r["operaciones"][0]["precio_entrada"] == pytest.approx(10.0 * (1 + D.medio_diferencial("AAA", 30)))
    compras_res = [f for f in r["flujo"] if f[1] == "compra reserva"]
    assert compras_res and compras_res[0][2] == pytest.approx(-round(99 * 100.0, 2))  # la reserva no paga diferencial


def test_reserva_sin_sesion_en_londres_no_hace_orden_y_se_valora_al_ultimo_cierre():
    n = 8
    o = [100.0, 100.0, np.nan, np.nan, 100.0, 100.0, 100.0, 100.0]
    c = [100.0, 102.0, np.nan, np.nan, 104.0, 104.0, 104.0, 104.0]
    D, cal = datos(n, {}, on=("CSPX.L", (o, c)), off=("IB01.L", 50.0))
    cfg = {**C, "activos_reserva": ("CSPX.L", "IB01.L")}
    r = K.simular([], D, cfg, [True, True, False, False, False, True, True, True])
    # días 2 y 3 el filtro cambia pero CSPX no cotiza: no se vende hasta el día 4 y se valora al último cierre (102);
    # IB01 sí cotiza y solo recibe el efectivo libre
    assert not [f for f in r["flujo"] if f[0] in (cal[2], cal[3]) and f[3] == "CSPX.L"]
    ib = sum(f[2] for f in r["flujo"] if f[0] in (cal[2], cal[3]) and f[1] == "compra reserva")
    assert -ib <= r["dias"][1]["efectivo"]
    assert r["dias"][3]["reserva"] == pytest.approx(99 * 102.0 + (-ib / 50.0) * 50.0)
    v4 = [f for f in r["flujo"] if f[0] == cal[4] and f[1] == "venta reserva"]
    assert v4 and v4[0][3] == "CSPX.L"
    cuadra(r)


def test_coste_de_liquidacion_de_posiciones_y_reserva():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 1)], D, C, [True] * n)
    d = r["dias"][5]
    assert d["coste_liquidacion_posiciones"] == pytest.approx(round(d["posiciones"] * 0.001, 2))
    assert d["coste_liquidacion_reserva"] == pytest.approx(round(d["reserva"] * 0.001, 2))


# ---------- comparadores preparados para F2.6 ----------
def test_comprar_y_mantener_cuadra_y_reinvierte_dividendos_netos():
    n = 80
    cal = calendario(n)
    D, _ = datos(n, {"XXX": ([100.0] * n, [100.0 + k for k in range(n)], ((cal[40], 2.0),))},
                 dividendos={"XXX": [(cal[10], 2.0)]})
    r = CMP.comprar_y_mantener(D, "XXX", 10_000.0, retencion=0.15, dias_cobro_dividendo=45)
    assert r["dias"][0]["posiciones"] > 0 and r["dias"][0]["efectivo"] < 100.0
    total = 1_000_000 + sum(round(f[2] * 100) for f in r["flujo"])
    assert total == round(r["efectivo_final"] * 100)
    for d in r["dias"]:
        assert round(d["efectivo"] * 100) + round(d["posiciones"] * 100) + round(d["dividendos_pendientes"] * 100) \
            == round(d["patrimonio"] * 100)
        assert d["efectivo"] >= 0
    tipos = [f[1] for f in r["flujo"]]
    assert "dividendo" in tipos and "retención" in tipos
    assert r["acciones_final"] >= 2 * 99  # split x2 en la sesión 40
    assert [f for f in r["flujo"] if f[0] == cal[55] and f[1] == "dividendo"]


# ---------- salidas públicas ----------
def _resumen():
    return json.loads((F25 / "resumen_f25.json").read_text(encoding="utf-8"))


def _esc(codigo):
    return next(e for e in _resumen()["escenarios"] if e["codigo"] == codigo)


def test_puente_parte_del_principal_de_f24():
    assert _esc("E0")["patrimonio_final_usd"] == 12528.60
    assert _esc("E4")["etiqueta"] == "Stonks Reconstruido"
    assert _esc("E4")["configuracion"]["activos_reserva"] == ["CSPX.L", "IB01.L"]


def test_conciliacion_a_cero_en_todos_los_escenarios():
    for e in _resumen()["escenarios"]:
        u = e["conciliacion_usd"]
        for k in ("sesiones_con_efectivo_distinto_del_diario", "sesiones_con_patrimonio_distinto_de_componentes",
                  "sesiones_con_posiciones_distintas_de_la_revaloracion", "operaciones_con_movimientos_distintos_de_su_resultado",
                  "efectivo_negativo"):
            assert u[k] == 0, (e["codigo"], k)
        if "conciliacion_eur" in e:
            x = e["conciliacion_eur"]
            assert x["sesiones_con_componentes_distintos_del_patrimonio_eur"] == 0, e["codigo"]
            assert x["sesiones_donde_aportacion_mas_resultados_mas_tipo_no_da_el_patrimonio_eur"] == 0, e["codigo"]
            assert x["sesiones_con_desviacion_mayor_que_la_cota_de_redondeo"] == 0, e["codigo"]


def test_ordenes_y_comision_cuadran_con_el_diario():
    e = _esc("E4")
    assert e["ordenes_totales"] == e["ordenes_compra_acciones"] + e["ordenes_venta_acciones"] \
        + e["ordenes_compra_reserva"] + e["ordenes_venta_reserva"]
    assert e["conciliacion_usd"]["movimientos_por_tipo"]["comisión"] == e["ordenes_totales"]
    assert e["comisiones_totales_usd"] == pytest.approx(e["comisiones_acciones_usd"] + e["comisiones_reserva_usd"], abs=0.011)


def test_libro_eur_principal_cuadra_fila_a_fila():
    f = leer(F25 / "principal" / "libro_diario_eur.csv")
    conv = leer(F25 / "principal" / "conversiones.csv")[0]
    acum = round(float(conv["eur_convertidos"]) * 100)
    for r in f:
        comp = sum(round(float(r[k]) * 100) for k in ("efectivo_eur", "posiciones_eur", "reserva_eur", "dividendos_pendientes_eur"))
        assert comp == round(float(r["patrimonio_eur"]) * 100)
        acum += round(float(r["resultado_dia_eur_tipo_anterior"]) * 100) + round(float(r["efecto_tipo_cambio_eur"]) * 100)
        assert acum == round(float(r["patrimonio_eur"]) * 100)
    assert float(f[-1]["patrimonio_eur"]) == _esc("E4")["patrimonio_final_eur"]


def test_sensibilidades_de_exclusion_y_analistas():
    assert _esc("S1")["operaciones"] < _esc("E4")["operaciones"]
    assert _esc("S6")["patrimonio_final_eur"] == _esc("E4")["patrimonio_final_eur"]
    assert _esc("A1")["etiqueta"] != "Stonks Reconstruido" and _esc("O1")["etiqueta"].startswith("Stonks Sensibilidad")
    for c in ("D30", "D60", "X0", "X0.1", "X0.5", "R0", "R30", "C1", "C3", "C4_10", "C4_25", "C4_50", "C4_100"):
        assert _esc(c)["etiqueta"] == "Stonks Sensibilidad", c


def test_sin_precios_ni_acciones_en_salidas_publicas():
    prohibidas = {"precio_entrada", "precio_salida", "sh", "sh_entrada", "acciones", "precio", "close", "open",
                  "capitalizacion", "volumen_dolares", "from_high", "upside", "persecucion"}
    for p in F25.rglob("*.csv*"):
        cab = set(leer(p)[0].keys()) if leer(p) else set()
        assert not (cab & prohibidas), (p, cab & prohibidas)


def test_esquema_f26_preparado_sin_calcular():
    e = json.loads((F25 / "esquema_comparacion_F26.json").read_text(encoding="utf-8"))
    assert e["estado"].startswith("preparado, sin calcular")
    assert [c["id"] for c in e["comparadores"]][:5] == ["C1", "C2", "C3", "C4", "C5"]
    assert "C2" in e["comparacion_fundamental"]["b"]
