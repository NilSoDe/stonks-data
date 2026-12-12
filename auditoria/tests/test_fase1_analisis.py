"""Tests de los análisis de la Fase 1: regla point-in-time de XBRL, conversión de precios y utilidades de lectura."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "fase1"))
import comun as C  # noqa: E402
import xbrl_pit as X  # noqa: E402


def _h(valor, fin, disp, filed=None):
    return {"valor": valor, "fin": fin, "filed": filed or disp, "disponible_desde": disp, "accn": f"a{fin}{disp}"}


def test_pit_no_usa_hechos_aun_no_publicados():
    lista = [_h(100, "2022-03-31", "2022-05-10"), _h(120, "2022-06-30", "2022-08-09")]
    assert X.pit(lista, "2022-08-08")["valor"] == 100  # el de junio aún no estaba publicado
    assert X.pit(lista, "2022-08-09")["valor"] == 120
    assert X.pit(lista, "2022-05-09") is None


def test_pit_prefiere_fecha_de_referencia_mas_reciente_y_luego_la_ultima_publicacion():
    lista = [_h(120, "2022-06-30", "2022-08-09"), _h(90, "2021-12-31", "2023-03-01"),  # 10-K tardío con dato antiguo
             _h(125, "2022-06-30", "2022-09-01", filed="2022-08-31")]  # enmienda del mismo periodo
    assert X.pit(lista, "2023-03-02")["valor"] == 125
    assert X.pit(lista, "2022-08-20")["valor"] == 120


def test_pit_ignora_valores_vacios():
    assert X.pit([_h(None, "2022-06-30", "2022-08-09")], "2023-01-01") is None


def _px():
    idx = pd.to_datetime(["2022-01-03", "2022-01-04", "2022-06-01", "2022-06-02"])
    return pd.DataFrame({"Close": [10.0, 11.0, 12.0, 13.0], "Stock Splits": [0.0, 0.0, 0.0, 2.0]}, index=idx)


def test_factor_splits_despues():
    px = _px()
    assert X.factor_splits_despues(px, pd.Timestamp("2022-01-04")) == 2.0
    assert X.factor_splits_despues(px, pd.Timestamp("2022-06-02")) == 1.0
    assert X.factor_splits_despues(None, pd.Timestamp("2022-06-02")) == 1.0


def test_cierre_anterior_al_dia_del_mail_sin_mirar_el_propio_dia():
    px = _px()
    assert X.cierre_ajustado_antes(px, pd.Timestamp("2022-01-04"))[0] == 10.0
    assert X.cierre_ajustado_antes(px, pd.Timestamp("2022-01-04"), incluido=True)[0] == 11.0
    assert X.cierre_ajustado_antes(px, pd.Timestamp("2022-01-01"))[0] is None


def test_shares_yahoo_igual_que_el_backtest_original():
    m = {"shares_hist": {"2022-01-01": 5.0, "2022-03-01": 6.0}, "sharesOutstanding": 9.0}
    assert X.shares_yahoo_at(m, "2022-02-01") == (5.0, "shares_hist")
    assert X.shares_yahoo_at(m, "2021-12-31") == (9.0, "actual")


def test_utilidades_de_lectura():
    assert C.fecha_sec("30-SEP-2021").isoformat() == "2021-09-30"
    assert C.fecha_sec("2021-09-30").isoformat() == "2021-09-30"
    assert C.fecha_sec("") is None
    assert C.num("1,234.5") == 1234.5 and C.num("x") is None
    assert C.cik("0000320193") == 320193 and C.cik("") is None
    assert C.simbolo(" brk.b ") == "BRK.B" and C.ysym("BRK.B") == "BRK-B"
    assert C.es_ordinaria("Common Stock") == "ordinaria"
    assert C.es_ordinaria("Class B Common Stock") == "ordinaria de otra clase"
    assert C.es_ordinaria("Series A Preferred Stock") == "otra"
