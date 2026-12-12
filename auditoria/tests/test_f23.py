"""Tests de F2.3: motor de señales, control point-in-time, filtro IWM, XBRL, reconciliaciones y salidas públicas."""
import csv
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest

AUD = Path(__file__).resolve().parents[1]
REPO = AUD.parent
sys.path.insert(0, str(AUD))
from motor import senales as S  # noqa: E402
from motor.mercado import FiltroIWM  # noqa: E402
from motor.xbrl import XBRL  # noqa: E402

F23 = AUD / "fase2" / "f23"
ORIG = REPO / "backtest" / "out"


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


# ---------- serie sintética con la interfaz de SerieF22 ----------
class SerieFalsa:
    def __init__(self, fechas, cierres, factor=None, volumen=None, splits=()):
        self.fechas = list(fechas)
        n = len(fechas)
        self.close_n = np.array(cierres, dtype=float)
        self.factor = np.array(factor if factor is not None else [1.0] * n, dtype=float)
        self.close_aj = self.close_n / self.factor
        self.high_n = self.close_n.copy()
        self.high_aj = self.close_aj.copy()
        self.vol_n = np.array(volumen if volumen is not None else [100_000.0] * n, dtype=float)
        self.vol_aj = self.vol_n * self.factor
        self.splits = list(splits)

    def antes(self, d):
        return sum(1 for x in self.fechas if x < d)

    def cotiza(self, d):
        return d in self.fechas

    def splits_entre(self, a, b):
        f = 1.0
        for d, r in self.splits:
            if a < d <= b:
                f *= r
        return f


def _fechas(n, inicio=1):
    import datetime as dt
    d0 = dt.date(2023, 1, 2)
    out, d = [], d0
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def _ctx(serie, estado="válida con el símbolo declarado", meta=None, xbrl=None):
    k = ("2024-06-03", "ACME")
    return {"pkl": {}, "meta": meta or {}, "serie_f22": lambda s: serie,
            "estado_f22": {k: {"estado_precios_F22": estado, "simbolo_serie_F22": "ACME", "cik": "1"}},
            "xbrl": xbrl or _XbrlFalso(None)}


class _XbrlFalso:
    def __init__(self, acciones):
        self.a = acciones

    def acciones(self, c, d):
        if self.a is None:
            return None, "sin dato"
        return {"valor": self.a, "n_clases": 1, "fin": "2024-03-31", "accn": "x", "aceptacion_utc": "2024-04-20T20:00:00Z",
                "disponible_desde": "2024-04-21", "concepto": "dei", "edad_dias": 60}, ""


def _ficha(bp=10.0):
    return {"mail": "2024-06-03", "ticker": "ACME", "cik": 1, "precio_compra_ponderado": str(bp)}


def test_historia_corta_y_sin_identidad():
    s = SerieFalsa(_fechas(10), [10.0] * 10)
    o = S.evaluar(_ficha(), S.CONFIG_RECONSTRUIDO, _ctx(s))
    assert (o["estado"], o["motivo"]) == ("descartada", "SHORT_HISTORY")
    for est, mot in (("identidad dudosa: precios incoherentes", "INVALID_ISSUER_IDENTITY"),
                     ("serie empieza después del mail: el emisor ya existía (serie truncada o símbolo anterior no enlazado)", "TRUNCATED_PRICE_SERIES"),
                     ("sin datos en Yahoo para ningún símbolo del CIK: quiebra", "MISSING_HISTORICAL_PRICE")):
        o = S.evaluar(_ficha(), S.CONFIG_RECONSTRUIDO, _ctx(s, est))
        assert (o["estado"], o["motivo"]) == ("pendiente", mot)
        assert not o["senal_sin_analistas"] and not o["senal_con_analistas"]


def test_solo_datos_anteriores_al_mail():
    f = _fechas(400)
    cierres = [100.0] * 300 + [40.0] * 100
    s = SerieFalsa(f, cierres)
    ficha = _ficha(40.0)
    ficha["mail"] = f[350]
    ctx = _ctx(s)
    ctx["estado_f22"] = {(f[350], "ACME"): ctx["estado_f22"][("2024-06-03", "ACME")]}
    o1 = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    s.close_n[350:] *= 100  # el futuro no debe cambiar nada
    s.close_aj = s.close_n / s.factor
    s.high_aj = s.close_aj.copy()
    o2 = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    assert o1["fecha_ultimo_cierre"] < ficha["mail"]
    assert (o1["estado"], o1["from_high"], o1["senal_sin_analistas"]) == (o2["estado"], o2["from_high"], o2["senal_sin_analistas"])
    assert o1["senal_sin_analistas"] is True  # 40 frente a un máximo de 100 en 252 sesiones = -60 %


def test_persecucion_nominal_tras_split():
    """Split 2:1 después del mail: el precio ajustado es la mitad del nominal. El original comparaba el ajustado con el
    precio del Form 4 (nominal) y no veía la persecución; el reconstruido usa el nominal."""
    f = _fechas(60)
    factor = [2.0] * 60  # un split 2:1 posterior a toda la serie
    s = SerieFalsa(f, [14.0] * 60, factor=factor)
    ficha = _ficha(10.0)
    ficha["mail"] = f[-1]
    ctx = _ctx(s)
    ctx["estado_f22"] = {(f[-1], "ACME"): ctx["estado_f22"][("2024-06-03", "ACME")]}
    cfg_aj = dict(S.CONFIG_RECONSTRUIDO, persecucion="ajustada")
    o_aj = S.evaluar(ficha, cfg_aj, ctx)
    o_n = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    assert o_aj["motivo"] != "PRICE_TOO_FAR_ABOVE_INSIDER"  # 7 frente a 10: -30 %
    assert o_n["motivo"] == "PRICE_TOO_FAR_ABOVE_INSIDER"   # 14 frente a 10: +40 %


def test_divisa_local_no_descarta_y_capitalizacion_xbrl():
    f = _fechas(60)
    s = SerieFalsa(f, [10.0] * 60, volumen=[1_000_000.0] * 60)
    ficha = _ficha(1000.0)
    ficha["mail"] = f[-1]
    ctx = _ctx(s, xbrl=_XbrlFalso(1_000_000))
    ctx["estado_f22"] = {(f[-1], "ACME"): ctx["estado_f22"][("2024-06-03", "ACME")]}
    o = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    assert "LOCAL_CURRENCY_PRICE" in o["alertas"] and o["chase_pct"] is None
    assert o["motivo"] == "MARKET_CAP_BELOW_THRESHOLD"  # 1 M de acciones x 10 = 10 M USD
    ctx["xbrl"] = _XbrlFalso(None)
    o = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    assert "MARKET_CAP_UNAVAILABLE" in o["alertas"] and o["estado"] == "ok"  # como el original: sin dato no descarta


def test_sin_filtro_de_float_en_reconstruido():
    f = _fechas(60)
    s = SerieFalsa(f, [10.0] * 60, volumen=[1_000_000.0] * 60)
    ficha = _ficha(10.0)
    ficha["mail"] = f[-1]
    ctx = _ctx(s, meta={"ACME": {"sharesOutstanding": 100, "floatShares": 10}})
    ctx["estado_f22"] = {(f[-1], "ACME"): ctx["estado_f22"][("2024-06-03", "ACME")]}
    assert S.evaluar(ficha, dict(S.CONFIG_RECONSTRUIDO, float="actual"), ctx)["motivo"] == "FLOAT_BELOW_THRESHOLD"
    assert S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)["estado"] == "ok"


def test_objetivo_de_analista_ajustado_por_split_posterior():
    f = _fechas(60)
    s = SerieFalsa(f, [10.0] * 60, volumen=[1_000_000.0] * 60, splits=[(f[30], 2.0)])
    ficha = _ficha(10.0)
    ficha["mail"] = f[-1]
    meta = {"ACME": {"targets": [[f[10], "Casa", 40.0]]}}  # objetivo antes del split 2:1 -> 20 en base actual
    ctx = _ctx(s, meta=meta)
    ctx["estado_f22"] = {(f[-1], "ACME"): ctx["estado_f22"][("2024-06-03", "ACME")]}
    o = S.evaluar(ficha, S.CONFIG_RECONSTRUIDO, ctx)
    assert o["upside"] == pytest.approx(100.0)


def test_filtro_iwm_confirmacion_y_sin_mirar_el_dia():
    n = 260
    fechas = _fechas(n)
    c = [100.0] * 250 + [90.0, 110.0, 110.0, 110.0, 90.0, 90.0, 90.0, 110.0, 110.0, 110.0]
    fil = FiltroIWM(fechas, c)
    # sin confirmación: el estado de una sesión es el cierre de la anterior frente a su media
    assert fil.sin_confirmacion(fechas[251])[0] is False
    assert fil.sin_confirmacion(fechas[252])[0] is True
    # confirmación: tras 110, 110, 110 se activa; un 90 aislado no la desactiva
    assert fil.tres_cierres(fechas[254])[0] is True
    assert fil.tres_cierres(fechas[255])[0] is True
    assert fil.tres_cierres(fechas[257])[0] is False  # tres 90 seguidos
    # cambiar el cierre del propio día no cambia su estado
    c2 = list(c)
    c2[255] = 1.0
    assert FiltroIWM(fechas, c2).tres_cierres(fechas[255]) == fil.tres_cierres(fechas[255])


def test_xbrl_point_in_time(tmp_path):
    h = tmp_path / "h.csv.gz"
    p = tmp_path / "p.csv.gz"
    with gzip.open(h, "wt") as f:
        f.write("cik,taxonomia,concepto,unidad,valor,inicio,fin,fy,fp,form,filed,accn,frame\n")
        f.write("1,dei,EntityCommonStockSharesOutstanding,shares,1000000,,2024-03-31,2024,Q1,10-Q,2024-05-01,A1,\n")
        f.write("1,dei,EntityCommonStockSharesOutstanding,shares,500000,,2024-03-31,2024,Q1,10-Q,2024-05-01,A1,\n")
        f.write("1,dei,EntityCommonStockSharesOutstanding,shares,2000000,,2024-06-30,2024,Q2,10-Q,2024-08-01,A2,\n")
    with gzip.open(p, "wt") as f:
        f.write("cik,accessionNumber,form,filingDate,reportDate,acceptanceDateTime,act,fileNumber,items,size,isXBRL,isInlineXBRL,primaryDocument\n")
        f.write("1,A1,10-Q,2024-05-01,,2024-05-01T21:00:00.000Z,,,,,,,\n")
        f.write("1,A2,10-Q,2024-08-01,,2024-08-01T12:00:00.000Z,,,,,,,\n")
    x = XBRL(h, p)
    assert x.acciones(1, "2024-05-01")[0] is None            # aceptado ese día: aún no disponible
    a, _ = x.acciones(1, "2024-05-02")
    assert a["valor"] == 1_500_000 and a["n_clases"] == 2      # dos clases en la portada se suman
    assert x.acciones(1, "2024-08-01")[0]["valor"] == 1_500_000
    assert x.acciones(1, "2024-08-02")[0]["valor"] == 2_000_000
    assert x.acciones(1, "2025-09-01")[0] is None             # más de 400 días


# ---------- salidas del runner ----------
def test_modo_original_reproduce_puntuadas():
    r = json.loads((F23 / "senales" / "resumen_senales.json").read_text())
    assert r["modo_original"]["fichas"] == r["modo_original"]["fichas_identicas_a_puntuadas"] == 11941
    assert r["modo_original"]["senales_zona_original"] == 1532
    assert r["modo_original_filtro"]["sesiones_distintas"] == 0
    p = {x["paso"]: x for x in leer(F23 / "senales" / "resumen_puente.csv")}
    assert int(p["P1"]["senales"]) == 1532 and int(p["P6"]["fichas"]) == 12233


@pytest.mark.skipif(not (ORIG / "prices.pkl").exists(), reason="sin los datos congelados del original")
def test_modo_original_muestra_contra_puntuadas():
    import pickle
    P = pickle.loads((ORIG / "prices.pkl").read_bytes())
    meta = json.loads((ORIG / "meta.json").read_text())
    punt = {(o["mail_date"], o["ticker"]): o for o in json.loads((ORIG / "puntuadas.json").read_text())}
    fichas = leer(F23 / "fichas" / "fichas_v1_motor.csv.gz")[::40]
    for f in fichas:
        o = S.evaluar(f, S.CONFIG_ORIGINAL, {"pkl": P, "meta": meta})
        p = punt[(f["mail"], f["ticker"])]
        assert S.texto_original(o) == p["status"]
        if p["status"] == "ok":
            assert o["from_high"] == p["from_high"] and o["upside"] == p["upside"] and o["senal_con_analistas"] == p["zona_rebote"]


def test_point_in_time_en_las_senales():
    for r in leer(F23 / "senales" / "senales_reconstruido_v3c.csv.gz"):
        d = r["mail"]
        assert r["max_aceptacion_utc"] and r["max_aceptacion_utc"] < d + "T06:00"
        assert r["ultima_presentacion"] < d
        if r["fecha_ultimo_cierre"]:
            assert r["fecha_ultimo_cierre"] < d
        if r["xbrl_disponible_desde"]:
            assert r["xbrl_disponible_desde"] <= d and r["xbrl_aceptacion_utc"][:10] < d
        if r["fecha_ultimo_objetivo"]:
            assert r["fecha_ultimo_objetivo"] < d
        if r["fecha_cierre_iwm_usado"]:
            assert r["fecha_cierre_iwm_usado"] < r["dia_entrada"] and r["dia_entrada"] >= d


def test_identidad_no_verificada_fuera_del_principal():
    sen = leer(F23 / "senales" / "senales_reconstruido_v3c.csv.gz")
    assert len(sen) == 12233
    for r in sen:
        if r["estado"] == "pendiente":
            assert r["senal_principal"] == "False" and r["senal_con_analistas"] == "False"
    e = {(r["mail"], r["ticker"]): r for r in leer(F23 / "e0001" / "reconciliacion_E0001.csv")}
    dud = [r for r in e.values() if r["grupo_identidad"] == "identidad dudosa"]
    assert len(dud) == 10 and all(r["senal_reconstruido_principal"] in ("", "False") for r in dud)
    assert sum(1 for r in e.values() if r["grupo_identidad"] == "identidad verificada") == 546
    assert [r["ticker"] for r in e.values() if r["grupo_identidad"] == "serie truncada"] == ["OGN"]


def test_reconciliacion_v3c_y_las_122():
    r = json.loads((F23 / "reconciliacion" / "resumen_reconciliacion.json").read_text())
    assert r["fichas_v3c"] == sum(r["por_grupo_v3c"].values()) == 12233
    assert r["fichas_122"] == 122 and r["fichas_122_en_v3c"] + r["fichas_122_fuera_de_v3c"] == 122
    i = leer(F23 / "reconciliacion" / "interseccion_122_F2-13.csv")
    assert len(i) == 122 and all(x["motivo_si_no_esta_en_v3c"] for x in i if x["en_v3c"] == "False")


def test_puente_explica_cada_cambio():
    for f in leer(F23 / "senales" / "puente_por_ficha.csv.gz"):
        if f["pasos_que_cambian"]:
            assert f["explicacion"] and f["explicacion"].count("|") == f["pasos_que_cambian"].count(";")
        if f["senal_original"] != f["senal_reconstruido_principal"]:
            assert f["pasos_que_cambian_la_senal"]


def test_salidas_publicas_sin_metricas_de_precio():
    prohibidas = {"price", "precio_nominal", "close", "open", "high", "low", "market_cap_num", "dollar_volume",
                  "chase_pct", "from_high", "upside"}
    for p in sorted(F23.rglob("*.csv*")):
        with (gzip.open(p, "rt") if p.suffix == ".gz" else open(p)) as fh:
            cab = set(next(csv.reader(fh)))
        assert not (cab & prohibidas), (p, cab & prohibidas)


def test_supervivencia_cuenta_todas_las_ausentes():
    r = json.loads((F23 / "supervivencia" / "resumen_supervivencia_senales.json").read_text())
    rec = json.loads((F23 / "reconciliacion" / "resumen_reconciliacion.json").read_text())
    g = rec["por_grupo_v3c"]
    # sin precio + truncadas + dudosas, más la ficha con hueco que queda sin precio en la fecha del mail
    assert r["total"]["fichas_ausentes"] == g["sin precio"] + g["serie truncada"] + g["identidad dudosa"] + 1
    assert r["total"]["C_senales"] == r["total"]["fichas_ausentes"]


def test_manifiesto_f23():
    import hashlib
    m = leer(F23 / "MANIFEST_F23.csv")
    assert len(m) > 20
    for r in m:
        if r["rol"] == "salida":
            p = REPO / r["ruta"]
            assert hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"], r["ruta"]
