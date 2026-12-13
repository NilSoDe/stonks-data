"""F2.7: atributos, pruebas múltiples, regresión agrupada y salidas de la robustez por grupos."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
sys.path.insert(0, str(A / "scripts" / "fase2"))
from motor import metricas as MT  # noqa: E402

OUT = A / "fase2" / "f27"


def _f27():
    import f27_robustez as F7
    return F7


def test_tipo_insider_jerarquia():
    F7 = _f27()
    assert F7.tipo_insider(["President and CEO, Dir"]) == "CEO o presidente"
    assert F7.tipo_insider(["Executive Vice President"]) == "CFO u otro directivo"
    assert F7.tipo_insider(["EVP, CFO"]) == "CFO u otro directivo"
    assert F7.tipo_insider(["Dir, 10% | 10%"]) == "solo consejeros"
    assert F7.tipo_insider(["10% | 10%"]) == "solo titulares del 10 %"
    assert F7.tipo_insider([" |  | "]) == "sin dato"
    assert F7.tipo_insider(["Dir", "CFO"]) == "CFO u otro directivo"
    assert F7.tipo_insider(["Co-CEO, Dir"]) == "CEO o presidente"


def test_tramos():
    F7 = _f27()
    n = ["a", "b", "c"]
    assert F7.tramo(0.149, [0.15, 0.25], n) == "a"
    assert F7.tramo(0.15, [0.15, 0.25], n) == "b"
    assert F7.tramo(0.30, [0.15, 0.25], n) == "c"


def test_pruebas_multiples_y_chi2():
    h = MT.holm([0.01, 0.04, 0.03, None])
    assert h[3] is None and h[0] == pytest.approx(0.03) and h[1] == pytest.approx(0.06) and h[2] == pytest.approx(0.06)
    b = MT.benjamini_hochberg([0.01, 0.04, 0.03, None])
    assert b[0] == pytest.approx(0.03) and b[1] == pytest.approx(0.04) and b[2] == pytest.approx(0.04)
    assert MT.chi2_sf(3.841459, 1) == pytest.approx(0.05, abs=1e-5)
    assert MT.chi2_sf(10.0, 5) == pytest.approx(0.075235, abs=1e-5)
    assert MT.p_normal(1.959964) == pytest.approx(0.05, abs=1e-5)


def test_ols_agrupada_recupera_coeficientes():
    rng = np.random.default_rng(1)
    n = 2000
    x = rng.integers(0, 2, n)
    g1 = rng.integers(0, 200, n)
    g2 = rng.integers(0, 40, n)
    y = 0.5 + 0.2 * x + rng.normal(0, 0.1, n)
    X = np.column_stack([np.ones(n), x])
    r = MT.ols_agrupada(y, X, ["c", "x"], list(g1), list(g2))
    assert r["coeficientes"][1]["coef"] == pytest.approx(0.2, abs=0.02)
    assert r["coeficientes"][1]["error_tipico"] > 0
    w = MT.wald(np.array([c["coef"] for c in r["coeficientes"]]), np.diag([c["error_tipico"] ** 2 for c in r["coeficientes"]]), [1])
    assert w["gl"] == 1 and w["p"] < 1e-6


def test_criterios_sin_cambios_desde_su_commit():
    h = hashlib.sha256((OUT / "CRITERIOS_F27.md").read_bytes()).hexdigest()
    assert h == "79341215b52a67e47cab37e6995132080af95c30831fa79cab7b5ba2ddaf0f08"


@pytest.fixture(scope="module")
def grupos():
    p = OUT / "grupos_C1.csv"
    if not p.exists():
        pytest.skip("sin salidas de F2.7")
    return list(csv.DictReader(p.open()))


def test_cada_dimension_reparte_todas_las_senales_y_operaciones(grupos):
    dims = {r["dimension"] for r in grupos}
    assert len(dims) == 15
    for d in dims:
        g = [r for r in grupos if r["dimension"] == d]
        assert sum(int(r["senales"]) for r in g) == 3495, d
        assert sum(int(r["operaciones"]) for r in g) == 1101, d


def test_muestra_minima_aplicada(grupos):
    for r in grupos:
        if int(r["operaciones"]) == 0:
            continue
        suf = int(r["operaciones"]) >= 30 and int(r["emisores"]) >= 20 and int(r["meses_de_entrada"]) >= 12
        assert (r["muestra_suficiente"] == "True") == suf, r["grupo"]


def test_subcarteras_conciliadas(grupos):
    con = [r for r in grupos if r["conciliacion_ok"] != ""]
    assert con and all(r["conciliacion_ok"] == "True" for r in con)


def test_reproduccion_y_analistas_separados():
    r = json.loads((OUT / "resumen_f27.json").read_text())
    assert r["reproduccion"]["C1_final_eur"] == 12595.48
    assert r["reproduccion"]["C2_final_eur"] == 17872.89
    assert all(r["reproduccion"]["conciliacion_ok"].values())
    a = list(csv.DictReader((OUT / "grupos_A1_con_analistas_analisis_separado.csv").open()))
    assert a and all(x["cartera"] == "A1" for x in a)
    assert all(x["cartera"] == "C1" for x in csv.DictReader((OUT / "grupos_C1.csv").open()))


def test_sin_datos_de_yahoo_por_senal_en_salidas_publicas():
    prohibidas = {"capitalizacion_usd", "volumen_medio_usd", "precio_entrada", "precio_salida", "acciones_entrada", "market_cap_num", "dollar_volume"}
    for p in OUT.glob("*.csv"):
        cab = set(next(csv.reader(p.open())))
        assert not (cab & prohibidas), p.name


def test_sin_publicacion_anterior_a_la_entrada():
    r = json.loads((OUT / "resumen_f27.json").read_text())
    ap = r["sesgos"]["anticipacion_publicacion"]
    assert ap["aceptacion_sec_en_o_despues_de_la_apertura_de_entrada"] == 0
    assert ap["xbrl_disponible_despues_del_mail"] == 0
