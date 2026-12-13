"""Tests de F2.6: métricas, bootstrap, contrastes, señales sintéticas de supervivencia, coste adicional solo en acciones
y salidas públicas (comparadores conciliados, C1 = principal de F2.5, sin precios)."""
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
sys.path.insert(0, str(AUD / "tests"))
from motor import cartera as K  # noqa: E402
from motor import metricas as MT  # noqa: E402
from motor import supervivencia as SV  # noqa: E402
from test_f25 import Serie, calendario, cuadra, datos, senal  # noqa: E402

F26 = AUD / "fase2" / "f26"
C = dict(K.CORREGIDO)


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------- €STR y métricas
def test_estr_devengo_por_dias_naturales_act360(tmp_path):
    p = tmp_path / "estr.csv"
    p.write_text("fecha_referencia,estr_pct_anual\n2022-01-03,3.6\n2022-01-07,0\n", encoding="utf-8")
    e = MT.ESTR(p)
    # del lunes 03 al viernes 07: 4 días a 3,6 %; del 07 al lunes 10: 3 días a 0 %
    assert e.devengo("2022-01-03", "2022-01-07") == pytest.approx((1 + 0.036 / 360) ** 4 - 1)
    assert e.devengo("2022-01-07", "2022-01-10") == 0.0


def test_caidas_y_recuperacion():
    f = calendario(6)
    m = MT.caidas(f, [110, 99, 88, 100, 111, 105], 100)
    assert m["maxima_caida"] == pytest.approx(88 / 110 - 1)
    assert m["fecha_pico"] == f[0] and m["fecha_minimo"] == f[2] and m["fecha_recuperacion"] == f[4]
    assert m["sesiones_pico_a_recuperacion"] == 4 and m["caida_al_final"] == pytest.approx(105 / 111 - 1)
    m2 = MT.caidas(f, [90, 95, 99, 98, 97, 96], 100)
    assert m2["fecha_pico"] == "capital inicial" and m2["fecha_recuperacion"] == "sin recuperar al final"


def test_metricas_cagr_sharpe_y_periodos():
    f = [(date(2022, 1, 3) + timedelta(days=k)).isoformat() for k in range(400)]
    rng = np.random.default_rng(1)
    r = rng.normal(0.0004, 0.01, 400)
    eq = 10_000 * np.cumprod(1 + r)
    rf = np.full(400, 0.0001)
    m, anual, meses = MT.metricas(f, eq, 10_000, rf, "2022-01-02")
    assert m["cagr"] == pytest.approx((eq[-1] / 10_000) ** (1 / ((date.fromisoformat(f[-1]) - date(2022, 1, 2)).days / 365.25)) - 1)
    assert m["sharpe_sin_ajuste"] == pytest.approx(r.mean() / r.std(ddof=1) * math.sqrt(252))
    assert m["sharpe_estr"] == pytest.approx((r - 1e-4).mean() / (r - 1e-4).std(ddof=1) * math.sqrt(252))
    assert np.prod([1 + x["rentabilidad"] for x in anual]) == pytest.approx(eq[-1] / 10_000)
    assert np.prod([1 + x["rentabilidad"] for x in meses]) == pytest.approx(eq[-1] / 10_000)
    assert [x["periodo"] for x in anual] == ["2022", "2023"]


def test_bootstrap_estacionario_bloques_y_determinista():
    idx = MT.indices_estacionarios(500, 21, 200, 7)
    saltos = (np.diff(idx, axis=1) != 1) & (np.diff(idx, axis=1) != -499)
    assert 1 / 21 * 0.7 < saltos.mean() < 1 / 21 * 1.3  # longitud media de bloque ~21
    assert (idx == MT.indices_estacionarios(500, 21, 200, 7)).all()
    r = np.random.default_rng(3).normal(0.0005, 0.01, 500)
    b = MT.bootstrap(r, np.zeros(500), 2.0, 21, 500, 1, r2=r)
    assert b["diferencia_cagr"]["p2_5"] == 0 and b["diferencia_cagr"]["p97_5"] == 0  # diferencia consigo misma


def test_newey_west_y_agrupada():
    x = np.ones(100) * 0.01
    x[::2] = -0.01
    nw = MT.newey_west(x, 0)
    assert nw["error_tipico"] == pytest.approx(x.std() / math.sqrt(100))
    a = MT.media_agrupada([1.0, 1.0, -1.0, -1.0], ["a", "a", "b", "b"], ["m1", "m2", "m1", "m2"])
    assert a["media"] == 0 and a["grupos_a"] == 2 and a["error_tipico_a"] > 0 and "error_tipico_dos_vias" in a


def test_concentracion_y_sharpe_deflactado():
    c = MT.concentracion([5, -2, 3, -1])
    assert c["resultado_total"] == 5 and c["sin_las_mejores"]["1"] == 0 and c["peso_de_las_mejores_en_beneficio_bruto"]["1"] == 5 / 8
    r = np.random.default_rng(0).normal(0, 0.01, 1000)
    assert MT.sharpe_deflactado(r, 1100)["dsr"] < 0.5


# ---------- señales sintéticas y coste solo en acciones
def test_senal_sintetica_sale_a_las_21_sesiones_con_la_rentabilidad_supuesta():
    n = 40
    cal = calendario(n)
    fila = {"mail": "m", "ticker": "AUS", "cik": "9", "categoria": "serie truncada", "dia_entrada": cal[2]}
    sen, sint = SV.senales([fila], cal, lambda f: True, lambda f: -0.5)
    series = {"SPY": Serie(cal, [100.0] * n, [100.0] * n), "BIL": Serie(cal, [50.0] * n, [50.0] * n)}
    D = K.DatosF22(SV.almacen_con_sinteticas(lambda s: series.get(s), cal, sint), cal, {})
    r = K.simular(sen, D, C, [True] * n)
    op = r["operaciones"][0]
    assert SV.es_sintetica(op) and op["salida"] == cal[23] and op["precio_entrada"] == 100.0
    assert op["valor_salida"] == pytest.approx(round(op["sh"] * 50.0, 2) - round(round(op["sh"] * 50.0, 2) * 0.001, 2))
    assert r["dias"][12]["posiciones"] < r["dias"][2]["posiciones"]  # la pérdida se reparte en la tenencia
    cuadra(r)
    sen0, _ = SV.senales([fila], cal, lambda f: True, lambda f: -1.0)
    s100 = SV.SerieSintetica(cal, 2, -1.0)
    assert s100.close_n[23] == 0.01 and s100.close_n[1] == 100.0 and sen0[0]["rentabilidad_supuesta"] == -1.0


def test_deslizamiento_solo_en_acciones_no_toca_la_reserva():
    n = 30
    D, cal = datos(n, {"AAA": ([10.0] * n, [10.0] * n, ())})
    r = K.simular([senal("AAA", 1)], D, {**C, "deslizamiento_acciones_pb": 100}, [True] * n)
    assert r["operaciones"][0]["precio_entrada"] == pytest.approx(10.1)
    compras = [f for f in r["flujo"] if f[1] == "compra reserva"]
    assert compras[0][2] == pytest.approx(-99 * 100.0)
    r2 = K.simular([senal("AAA", 1)], D, {**C, "deslizamiento_acciones_pb": -100}, [True] * n)
    assert r2["operaciones"][0]["precio_entrada"] == pytest.approx(9.9)
    cuadra(r)


# ---------- salidas públicas
def _r():
    return json.loads((F26 / "resumen_f26.json").read_text(encoding="utf-8"))


def test_c1_es_el_principal_y_todos_los_comparadores_concilian():
    t = {f["codigo"]: f for f in leer(F26 / "comparadores.csv")}
    assert float(t["C1"]["patrimonio_final"]) == 12595.48
    assert set(t) >= {"C1", "C2", "C3", "C4", "C5", "C6", "C6b"}
    assert all(f["conciliacion_ok"] == "True" for f in t.values())
    for f in leer(F26 / "sensibilidades.csv"):
        assert f["conciliacion_ok"] == "True", f["codigo"]


def test_todos_parten_de_10000_eur():
    r = _r()
    for c, v in r["comparadores"].items():
        conv = v["conversion"]
        assert conv["eur"] == 10000.0, c
        assert conv["coste_eur"] == (0.0 if c == "C5" else 25.0), c


def test_incremental_c1_c2_cuadra_con_las_curvas():
    r = _r()
    eq = leer(F26 / "patrimonio_eur_diario.csv")
    d = float(eq[-1]["C1"]) - float(eq[-1]["C2"])
    assert r["incremental"]["C1_C2"]["diferencia_final_mercado_eur"] == pytest.approx(d, abs=0.006)
    des = r["incremental"]["C1_C2"]["descomposicion_usd"]
    assert des["diferencia_final_usd"] == pytest.approx(des["resultado_operaciones_con_senal"] + des["reserva_y_efectivo_de_a_menos_de_b"], abs=0.011)
    for L in ("21", "63"):
        b = r["incremental"]["C1_C2"]["bootstrap"][L]
        assert b["replicas"] == 10000 and b["diferencia_cagr"]["p2_5"] <= b["diferencia_cagr"]["punto"] <= b["diferencia_cagr"]["p97_5"]


def test_supervivencia_conciliada_y_categorias():
    s = _r()["supervivencia"]
    assert s["fichas_ausentes"] == 1698 and s["B"]["todos_conciliados"]
    c = leer(F26 / "supervivencia" / "escenario_C.csv")
    assert {f["perdida_supuesta"] for f in c} == {"-0.25", "-0.5", "-1.0"}
    assert all(f["conciliacion_ok"] == "True" for f in c)
    assert len({f["categoria"] for f in c}) == len(s["categorias"]) + 1


def test_sin_precios_ni_acciones_en_salidas_publicas():
    prohibidas = {"precio_entrada", "precio_salida", "acciones_entrada", "acciones_salida", "precio", "close", "open",
                  "rentabilidad_reserva", "exceso_bruto"}
    for p in F26.rglob("*.csv*"):
        filas = leer(p)
        cab = set(filas[0].keys()) if filas else set()
        assert not (cab & prohibidas), (p, cab & prohibidas)
