"""Tests de F2.2: identidad, continuidad de precios, splits, eventos corporativos y salidas (sin red)."""
import csv
import gzip
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

AUD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUD / "scripts" / "fase2"))
sys.path.insert(0, str(AUD))
import f22_identidad as I  # noqa: E402
import f22_precios as P  # noqa: E402

F22 = AUD / "fase2" / "f22"


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def _ts(d):
    return int(datetime(d.year, d.month, d.day, 14, 30, tzinfo=timezone.utc).timestamp())


def _yahoo(cierres, splits=(), divs=()):
    fechas = [date(2023, 8, 14 + i) for i in range(len(cierres))]
    return json.dumps({"chart": {"result": [{
        "meta": {"gmtoffset": -14400, "longName": "Acme", "exchangeName": "NMS", "instrumentType": "EQUITY"},
        "timestamp": [_ts(d) for d in fechas],
        "events": {"splits": {str(_ts(d)): {"date": _ts(d), "numerator": n, "denominator": m} for d, n, m in splits},
                   "dividends": {str(_ts(d)): {"date": _ts(d), "amount": a} for d, a in divs}},
        "indicators": {"quote": [{"open": cierres, "high": cierres, "low": cierres, "close": cierres,
                                  "volume": [300] * len(cierres)}],
                       "adjclose": [{"adjclose": cierres}]}}]}}).encode(), fechas


# --- identidad ---

def test_simbolos_normalizados_y_multiples():
    assert I.partes("ABC, ABCW") == ["ABC", "ABCW"]
    assert I.partes("NONE") == [] and I.partes("N/A") == [] and I.partes("0001234") == []
    assert I.norm("BRK.B") == I.norm("BRK/B") == I.norm("brk-b") == "BRK-B"
    assert I.clase_de_simbolo("BRK.B") == "B" and I.clase_de_simbolo("GOOGL") == ""


def test_tipos_de_evento():
    assert I.tipo_evento("25-NSE", "").startswith("baja de cotización")
    assert I.tipo_evento("15-12G", "").startswith("baja del registro")
    assert I.tipo_evento("8-K", "2.01,9.01") == "8-K: adquisición o venta de activos completada"
    assert I.tipo_evento("8-K", "1.03") == "8-K: quiebra"
    assert I.tipo_evento("DEFM14A", "").startswith("fusión")
    assert I.tipo_evento("424B4", "").startswith("oferta registrada")


# --- precios: nominal frente a ajustado, splits, coherencia ---

def test_nominal_deshace_los_splits_posteriores():
    # 3:2 el día 17: Yahoo sirve 63 antes del split (ajustado); el nominal era 94,5
    data, fechas = _yahoo([64.0, 63.0, 63.0, 60.82, 61.75], splits=[(date(2023, 8, 17), 3.0, 2.0)],
                          divs=[(date(2023, 8, 15), 0.1)])
    meta, filas, splits, divs = P.parsear("ACME", data)
    F = P.factor_posterior(splits)
    assert [d for d, _ in filas] == fechas
    assert F(date(2023, 8, 16)) == 1.5 and F(date(2023, 8, 17)) == 1.0
    assert filas[2][1][3] * F(filas[2][0]) == pytest.approx(94.5)
    assert divs[0][1] * F(divs[0][0]) == pytest.approx(0.15)  # dividendo nominal


def test_serie_sin_resultado():
    meta, filas, s, d = P.parsear("X", json.dumps({"chart": {"result": None, "error": {"description": "No data found"}}}).encode())
    assert filas == [] and meta["error"] == "No data found"


def test_coherencia_precio_form4():
    ohlc = (10.0, 10.5, 9.5, 10.0)
    assert P.coherencia(10.2, ohlc)[0] == "en rango del día"
    assert P.coherencia(11.5, ohlc)[0] == "cercano"
    assert P.coherencia(14.0, ohlc)[0] == "banda amplia"
    assert P.coherencia(30.0, ohlc)[0] == "incoherente"
    assert P.coherencia(10.0, None) is None


def test_serie_busca_el_ultimo_dia_cotizado():
    s = P.Serie("X", [date(2024, 1, 2), date(2024, 1, 5)], [(1, 1, 1, 1.0), (2, 2, 2, 2.0)], {})
    assert s.en(date(2024, 1, 4))[3] == 1.0 and s.en(date(2024, 1, 5))[3] == 2.0
    assert s.en(date(2024, 1, 1)) is None and s.en(date(2024, 1, 20)) is None


# --- salidas reales (si existen) ---

pytestmark_salidas = pytest.mark.skipif(not (F22 / "precios" / "resumen_precios.json").exists(), reason="sin salidas F2.2")


@pytestmark_salidas
def test_salidas_publicas_sin_precios():
    for p in sorted((F22 / "precios").glob("*.csv*")) + sorted((F22 / "identidad").glob("*.csv*")):
        opener = gzip.open if p.name.endswith(".gz") else open
        with opener(p, "rt") as f:
            cab = f.readline().lower()
        assert "close" not in cab and "open_nominal" not in cab and "adjclose" not in cab, p.name


@pytestmark_salidas
def test_splits_registrados_y_verificados():
    sp = leer(F22 / "precios" / "registro_splits.csv.gz")
    assert sp, "sin splits"
    ok = sum(1 for x in sp if x["verificado_con_precio"] == "sí")
    assert ok / len(sp) > 0.8
    for x in sp:
        assert float(x["salto_nominal_esperado"]) == pytest.approx(float(x["denominador"]) / float(x["numerador"]), rel=1e-4, abs=1e-6)


@pytestmark_salidas
def test_todas_las_fichas_tienen_estado_y_ninguna_desaparece():
    fichas = leer(F22 / "precios" / "fichas_estado_precios.csv.gz")
    ident = leer(F22 / "identidad" / "identidad_por_ficha.csv.gz")
    assert len(fichas) == len(ident) and all(x["estado_precios_F22"] for x in fichas)
    assert sum(1 for x in fichas if x["en_las_2098"] == "True") == 2098


@pytestmark_salidas
def test_identidad_tcbi_y_reutilizacion_doc():
    ident = leer(F22 / "identidad" / "identidad_por_ficha.csv.gz")
    tcbi = [x for x in ident if x["ticker"] == "TCBI"]
    assert tcbi and all("TXCP" in x["candidatos_yahoo"].split(";") for x in tcbi)
    reut = [x for x in leer(F22 / "identidad" / "reutilizacion_simbolos.csv.gz") if x["simbolo"] == "DOC"]
    assert {x["cik"] for x in reut} == {"1574540", "765880"}  # Physicians Realty y después Healthpeak


@pytestmark_salidas
def test_clases_no_se_fuerzan():
    cl = leer(F22 / "precios" / "clases_resueltas.csv.gz")
    for x in cl:
        if x["resolucion"] != "sigue incierta":
            assert x["clase_asignada"] and x["motivo"]
            assert "coherente" in x["motivo"] or "letra" in x["motivo"]


@pytestmark_salidas
def test_manifiesto_publico_de_f22():
    man = F22 / "MANIFEST_F22.csv"
    if not man.exists():
        pytest.skip("manifiesto aún no generado")
    repo = AUD.parent
    for r in csv.DictReader(open(man)):
        if r["rol"].startswith("salida") or r["rol"].startswith("código"):
            assert hashlib.sha256((repo / r["ruta"]).read_bytes()).hexdigest() == r["sha256"], r["ruta"]
