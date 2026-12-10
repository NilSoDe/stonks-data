"""Vigila que no vuelvan los "?" / "�" / "Ã©" ni los datos nulos pintados, y otras regresiones del mail.

Se ejecuta sin red:  python -m pytest -q
"""
import html
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_openinsider  # noqa: E402
import net  # noqa: E402
import render_infografia  # noqa: E402
import render_mail  # noqa: E402
import sec_edgar  # noqa: E402
import signals  # noqa: E402
import signals_eu  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
URL = "https://nilsode.github.io/stonks-data/us/2026-11-13/"
# Lo que tiene que llegar intacto al lector: acentos, eñes, diéresis, ß, divisas, rayas, comillas y símbolos.
TOKENS = ["Müller-Weiß", "Société Générale", "1,5 M€", "—", "«ojo»", "£5", "3 CHF", "’ya’", "“citado”", "≥ 10 %", "→"]
MOJIBAKE = re.compile(r"�|Ã[\x80-\xbf©¡³±¼¶¤]|â€|Â[\xa0 £·]")
NULOS = re.compile(r"\b(None|nan|NaN|null|undefined|inf)\b")


def visible(h: str) -> str:
    """Texto que ve el lector: sin etiquetas (los '?' de las URL no cuentan) y con las entidades resueltas."""
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def check_html(h: str) -> str:
    assert h.isascii(), "el HTML debe ser ASCII puro (entidades numéricas)"
    h.encode("latin-1")  # sobrevive aunque alguien lo guarde en Latin-1, que es donde salían los '?'
    txt = visible(h)
    assert not MOJIBAKE.search(txt), MOJIBAKE.search(txt)
    assert "?" not in re.sub(r"\{\{\w+\}\}", "", txt), "hay un '?' en el texto visible"
    assert not NULOS.search(txt), NULOS.search(txt)
    return txt


# --------------------------------------------------------------------------- codificación al leer las fuentes

@pytest.mark.parametrize("enc", ["utf-8", "utf-8-sig", "cp1252", "latin-1"])
def test_text_decodifica_sin_inventar(enc):
    s = "Jürgen Großmann; José Peña; Société Générale; £5"
    assert net.text(s.encode(enc)) == s
    assert net.text("Precio 5 €".encode("cp1252")) == "Precio 5 €"


def _resp(body: bytes, ctype: str) -> requests.Response:
    r = requests.Response()
    r._content, r.status_code = body, 200
    r.headers["content-type"] = ctype
    return r


@pytest.mark.parametrize("body,ctype", [
    ("Müller é ñ €".encode("utf-8"), "text/html"),                 # sin charset: requests supondría ISO-8859-1
    ("Müller é ñ €".encode("utf-8"), "text/xml"),
    ("Müller é ñ €".encode("cp1252"), "text/html; charset=windows-1252"),
    ("Müller é ñ".encode("latin-1"), "text/csv"),
])
def test_respuestas_sin_charset(body, ctype):
    r = _resp(body, ctype)
    assert net.response_text(r).startswith("Müller é ñ")
    assert net.fix_encoding(r).text.startswith("Müller é ñ")


FORM4 = """<SEC-DOCUMENT>
<ACCEPTANCE-DATETIME>20261112163043
<XML>
<ownershipDocument><documentType>4</documentType>
<issuer><issuerName>Nestlé Señales S.A.</issuerName><issuerTradingSymbol>NSRGY</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerName>Peña Núñez José</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isOfficer>1</isOfficer><officerTitle>Chief Executive Officer</officerTitle></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-11-10</value></transactionDate>
<transactionCoding><transactionCode>P</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>1000</value></transactionShares>
<transactionPricePerShare><value>10.5</value></transactionPricePerShare>
<transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts>
<postTransactionAmounts><sharesOwnedFollowingTransaction><value>5000</value></sharesOwnedFollowingTransaction></postTransactionAmounts>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>
</XML>
</SEC-DOCUMENT>"""


def test_form4_de_la_sec_con_acentos():
    # La SEC sirve el .txt sin declarar codificación; antes "é" llegaba como "Ã©".
    row, _ = sec_edgar.parse_filing(net.text(FORM4.encode("utf-8")), "edgar/data/1/0000000000-26-000001.txt")
    assert row["Insider Name"] == "Peña Núñez José" and row["Company Name"] == "Nestlé Señales S.A."
    assert row["Title"] == "CEO" and row["Value"] == "+$10,500"


# --------------------------------------------------------------------------- mails

@pytest.mark.parametrize("kind,url", [("us", ""), ("us", URL), ("eu", ""), ("eu", URL.replace("/us/", "/eu/"))])
def test_mail_sin_interrogantes(kind, url):
    out = render_mail.render(kind, FIX / f"signals_{kind}.json", report_url=url)
    txt = check_html(out["html"])
    for tok in TOKENS:
        assert tok in txt, f"se ha perdido «{tok}»"
    assert ("Señales" in txt or "Señal" in txt) and "Zürich" in txt
    if kind == "us":
        assert "Íñigo José Peña" in txt or "Peña" in txt
        assert "declarada también por" in txt and "Großmann" in txt
    else:
        assert "Íñigo Peñalver-Núñez" in txt and "Compañía Española de Señales" in txt and "Münchener" in txt
    assert out["meta"]["html_bytes"] == len(out["html"].encode()) <= render_mail.BUDGET
    assert ("VER INFORME COMPLETO" in out["html"]) == bool(url)
    assert out["meta"]["report_url"] == url


def test_penny_stock_resaltada():
    out = render_mail.render("us", FIX / "signals_us.json")["html"]
    assert out.count("PENNY STOCK") == 1 and out.count("background:#FBE3EE;border:1px solid #F0B7D1") == 1


def test_mapa_en_el_correo(tmp_path):
    """La foto del mapa solo sale si hay infografía de ese día, su foto y el informe web publicado."""
    src = tmp_path / "signals.json"
    src.write_text((FIX / "signals_us.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert "mapa.jpg" not in render_mail.render("us", src, report_url=URL)["html"]
    d = json.loads(src.read_text(encoding="utf-8"))
    mail = date.fromisoformat(d["mail_date"])
    lab = f"{render_mail.DIAS[mail.weekday()]} {mail.day} de {render_mail.MESES[mail.month - 1]}"
    (tmp_path / "infografia.html").write_text(f'<script>{{"date_label":{json.dumps(lab)}}}</script>', encoding="utf-8")
    (tmp_path / "infografia.jpg").write_bytes(b"\xff\xd8\xff")
    out = render_mail.render("us", src, report_url=URL)["html"]
    assert f'<img src="{URL}mapa.jpg"' in out and "TOP IMPORTE" in out
    assert "mapa.jpg" not in render_mail.render("us", src, report_url="")["html"]  # sin informe web, sin imagen
    assert '<img src="mapa.jpg"' in render_mail.render("us", src, web=True)["html"]
    assert "<img" not in render_mail.render("eu", FIX / "signals_eu.json", report_url=URL)["html"]


@pytest.mark.parametrize("kind", ["us", "eu"])
def test_version_web_completa(kind):
    d = json.loads((FIX / f"signals_{kind}.json").read_text(encoding="utf-8"))
    h = render_mail.render(kind, FIX / f"signals_{kind}.json", web=True)["html"]
    txt = check_html(h)
    assert "{{" not in h and 'content="noindex,nofollow,noarchive"' in h and '<meta charset="utf-8">' in h
    assert len(re.findall(r'<a id="c-', h)) == len(d["opportunities"]) and '<a id="descartadas">' in h
    for tok in TOKENS:
        assert tok in txt


def test_presupuesto_y_enlaces_cuando_no_cabe(tmp_path):
    """Con muchas oportunidades el cuerpo no pasa del presupuesto y lo que no cabe enlaza a su ficha completa."""
    d = json.loads((FIX / "signals_us.json").read_text(encoding="utf-8"))
    base = [o for o in d["opportunities"] if o.get("extra")]
    d["opportunities"] = [dict(base[i % len(base)], ticker=f"T{i:02d}") for i in range(45)]
    src = tmp_path / "signals.json"
    src.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    out = render_mail.render("us", src, report_url=URL)
    m = out["meta"]
    assert m["html_bytes"] <= render_mail.BUDGET and m["html_bytes"] + 4000 <= m["max_bytes"] < 102_400
    assert 0 < m["n_cards"] < 45
    for i in range(m["n_cards"], 45):  # cada fila de "Otras oportunidades" lleva a su tarjeta completa
        assert f'{URL}mail.html#c-T{i:02d}"' in out["html"]
    check_html(out["html"])


def test_infografia_ascii():
    h = render_infografia.render(FIX / "signals_us.json")
    assert h is not None
    h = render_infografia.ascii_safe(h)
    assert h.isascii() and "�" not in h


# --------------------------------------------------------------------------- lógica de datos

def _row(ticker, name, title, qty, owned, price="$8.08", day="2026-11-06"):
    return {"Ticker": ticker, "Insider Name": name, "Title": title, "Trade Date": day, "Price": price, "Qty": qty,
            "Owned": owned, "Value": "+$100,000", "Trade Type": "P - Purchase"}


def test_compras_duplicadas():
    rows = [_row("ETRA", "Gordon Carl L", "Dir, 10%", "+92,116", "2,194,579"),
            _row("ETRA", "Orbimed Advisors LLC", "Dir, 10%", "+92,116", "2,194,579"),      # declaración conjunta
            _row("CTEV", "Ares Management LLC", "10%", "+115,579", "2,049,518"),
            _row("CTEV", "Ares Management LLC", "10%", "+115,579", "2,049,518"),          # mismo Form 4 dos veces
            _row("OBIO", "Fain Eric S", "Dir", "+20,000", "119,630", "$5.00"),
            _row("OBIO", "Pacitti David", "Dir", "+20,000", "74,750", "$5.00")]           # dos personas distintas
    out, removed = signals.dedupe_rows(rows)
    assert removed == 2 and [r["Insider Name"] for r in out] == ["Orbimed Advisors LLC", "Ares Management LLC",
                                                               "Fain Eric S", "Pacitti David"]
    assert out[0]["_joint"] == ["Gordon Carl L"] and "_joint" not in out[1]


def test_europa_un_pais_caido_no_rompe_ni_duplica(tmp_path, monkeypatch):
    """Si un país falla, los demás siguen y sus compras no se cuentan dos veces (pasaba con el bucle de reintentos)."""
    trade = {"country": "CH", "isin": "CH0000000001", "company": "Prueba AG", "insider": "Directivo sin nombre",
             "role_raw": "ejecutivo", "price": 10.0, "currency": "CHF", "value": 80_000.0,
             "trade_date": date(2026, 11, 12), "pub_date": None, "place": "", "conditions": "", "nid": "n1",
             "source": "SIX"}

    def boom(*a, **k):
        raise RuntimeError("fuente caída")

    monkeypatch.setattr(signals_eu, "DATA", tmp_path)
    monkeypatch.setattr(signals_eu.time, "sleep", lambda s: None)
    monkeypatch.setattr(signals_eu, "fx_rates", lambda: (dict(signals_eu.FX_FALLBACK), False))
    monkeypatch.setattr(signals_eu, "fetch_de", boom)
    monkeypatch.setattr(signals_eu, "fetch_ch", lambda *a, **k: ([dict(trade)], {"ok": True, "notifications": 1}, {"n1"}))
    monkeypatch.setattr(signals_eu, "fetch_fr", boom)
    for name in ("fetch_es", "fetch_it", "fetch_gb"):
        monkeypatch.setattr(signals_eu, name, lambda *a, **k: ([], {"ok": True, "documents": 3, "announcements": 3,
                                                                   "errors": 0, "unparsed": 0}))
    monkeypatch.setattr(signals_eu, "market_data", lambda by, fx: ({}, []))
    monkeypatch.setattr(signals_eu, "add_extra", lambda ops, kind: None)
    assert signals_eu.build(date(2026, 11, 13), historical=True) == 0
    d = json.loads((tmp_path / "historico" / "signals-2026-11-13.json").read_text(encoding="utf-8"))
    assert d["status"]["DE"]["ok"] is False and d["status"]["FR"]["ok"] is False and d["status"]["CH"]["ok"] is True
    assert sum("fuente oficial ha fallado" in a for a in d["alerts"]) == 2
    assert len(d["discarded"]) == 1 and d["discarded"][0]["value"] == round(80_000 / signals_eu.FX_FALLBACK["CHF"])


def test_reintentos_con_espera(monkeypatch):
    calls, sleeps = [], []

    def fake(method, url, **kw):
        calls.append(url)
        r = _resp(b"ok tinytable" if len(calls) >= 3 else b"mantenimiento", "text/html")
        r.status_code = 503 if len(calls) == 1 else 200
        return r

    monkeypatch.setattr(net.requests, "request", fake)
    monkeypatch.setattr(net.time, "sleep", lambda s: sleeps.append(s))
    assert "tinytable" in net.get_text("http://openinsider.com/x", expect="tinytable", retries=4)
    assert len(calls) == 3 and len(sleeps) == 2 and sleeps[1] > sleeps[0]   # 503, página sin tabla y, al fin, bien


# --------------------------------------------------------------------------- lectores europeos y publicación

RNS_NUMERADO = """Computacenter plc announces 1. Person discharging managerial responsibilities 1(a) Name Christian Jehle 2. Reason for notification 2(a) Position/Status Chief Financial Officer and PDMR of the Company 2(b) Initial Notification/ Amendment Initial Notification 3. Details of the issuer 3(a) Name Computacenter plc 3(b) LEI 549300XSXUZ1I19DB105 4. Details of the transaction(s): Section to be repeated for (i) each type of instrument 4(a) Description of the financial instrument Ordinary shares of 7 5 / 9 pence in Computacenter plc ISIN: GB00BV9FP302 4(b) Nature of Transaction Purchase of Ordinary Shares 4(c) Price(s) and Volume(s) Price(s) (in GBP) Volume(s) £50.38 467 4(d) Aggregated Information Aggregated Volume and Price £50.38 467 4(e) Date of the transaction 2026-10-26 4(f) Place of the transaction XLON Enquiries: Name: Simon Pereira"""
RNS_SIN_ISIN = """gives further details: 1 Details of the person discharging managerial responsibilities / person closely associated a) Name 1) Christopher Mills 2) North Atlantic Smaller Companies Investment Trust Plc 2 Reason for the notification a) Position/status 1) Director 2) PCA b) Initial notification /Amendment Initial Notification 3 Details of the issuer, emission allowance market participant, auction platform, auctioneer or auction monitor a) Name Oryx International Growth Fund Limited b) LEI 213800W5W6THP34TW941 4 Details of the transaction(s): section to be repeated a) Description of the financial instrument, type of instrument Identification code Ordinary Shares SEDOL : B3BTVQ9 b) Nature of the transaction Purchase c) Price(s) and volume(s) Price(s) Volume(s) 1355p 1,300 d) Aggregated information - Aggregated volume - Price per share 1,300 £13.55 e) Date of the transaction 23 October 2026 f) Place of the transaction London Stock Exchange (XLON) This information is provided by RNS"""


def test_rns_con_apartados_numerados_y_sin_isin():
    (a,) = signals_eu.parse_uk(RNS_NUMERADO)   # "4(c) Price(s)..." y sin el encabezado "Details of the person"
    assert (a["name"], a["isin"], a["date"]) == ("Christian Jehle", "GB00BV9FP302", date(2026, 10, 26))
    assert a["position"].startswith("Chief Financial Officer") and a["nature"] == "Purchase of Ordinary Shares"
    value, price, cur = signals_eu.parse_uk_value(a["pv"], a["agg"])
    assert round(value) == 23527 and price == 50.38 and cur == "GBP"
    (b,) = signals_eu.parse_uk(RNS_SIN_ISIN)   # solo SEDOL: el ISIN se busca luego por el ticker de Londres
    assert b["isin"] == "" and b["date"] == date(2026, 10, 23)
    assert signals_eu.parse_uk_value(b["pv"], b["agg"]) == (17615.0, 13.55, "GBP")


def test_informe_web_solo_guarda_3_dias(tmp_path):
    import publish_site
    site = tmp_path / "site"
    for d in ("2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"):
        (site / "us" / d).mkdir(parents=True)
    (site / "eu" / "2026-11-24").mkdir(parents=True)
    (site / "eu" / "2026-09-15").mkdir(parents=True)              # fecha antigua publicada hoy (prueba): se conserva
    (site / "publicados.json").write_text("{}")
    publish_site.prune(site, date(2026, 12, 10), "eu/2026-09-15")
    assert sorted(p.name for p in (site / "us").iterdir()) == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert [p.name for p in (site / "eu").iterdir()] == ["2026-09-15"]
    assert not (site / "publicados.json").exists()


def test_retencion_historico_3_dias(tmp_path):
    import retencion
    h = tmp_path / "historico"
    h.mkdir()
    for n in ("signals-2026-12-07.json", "mail-2026-12-07_meta.json", "infografia-2026-11-13.html",
              "signals-2026-12-08.md", "mail-2026-12-09.html", "signals-2026-12-10.json", "notas.txt"):
        (h / n).write_text("x")
    borrados = retencion.limpiar([h, tmp_path / "no-existe"], date(2026, 12, 10))
    assert len(borrados) == 3
    assert sorted(p.name for p in h.iterdir()) == [
        "mail-2026-12-09.html", "notas.txt", "signals-2026-12-08.md", "signals-2026-12-10.json"]


@pytest.mark.parametrize("pv,agg,expected", [
    ("Price(s) Volume(s) 10.25 EUR 100,000 10.16 EUR 100,000", "- Aggregated volume - Price Price Volume 10.21 EUR 200,000",
     (2_041_000.0, 10.205, "EUR")),                                              # divisa detrás del precio
    ("Price(s) Volume(s) CNY7.46 40,000", "- Aggregated volume 40,000 - Price CNY7.46 - Total CNY 298,400.00",
     (298_400.0, 7.46, "CNY")),                                                  # divisa que no es libra, euro ni dólar
    ("Price (s) Volume (s) £2.9645 5,000", "- Aggregate volume 5,000 shares in aggregate - Total Price £14,822.50",
     (14_822.5, 2.9645, "GBP")),
])
def test_rns_precios(pv, agg, expected):
    value, price, cur = signals_eu.parse_uk_value(pv, agg)
    assert (round(value, 2), round(price, 4), cur) == expected


def test_rns_aggregate_sin_d_y_salidas_a_bolsa():
    t = ("1. Details of the person discharging managerial responsibilities / person closely associated a) Name Nick Latner "
         "2. Reason for the notification a) Position/status PDMR, Independent Director of the Company b) Initial notification / "
         "Amendment Initial notification 3. Details of the issuer a) Name Literacy Capital plc b) LEI 2549006P3DFN5HLFGR54 "
         "4. Details of the transaction(s): section to be repeated a) Description of the financial instrument Ordinary Shares "
         "Identification code ISIN: GB00BMF1L080 b) Nature of the transaction Purchase of shares c) Price(s) and volume(s) "
         "Price (s) Volume (s) £2.9645 5,000 d) Aggregate information - Aggregate volume 5,000 shares in aggregate - Total "
         "Price £14,822.50 e) Date of the transaction 03 November 2026 f) Place of the transaction London Stock Exchange")
    (r,) = signals_eu.parse_uk(t)
    assert r["name"] == "Nick Latner" and r["isin"] == "GB00BMF1L080" and r["date"] == date(2026, 11, 3)
    assert signals_eu.UK_NOT_BUY.search("Acquisition of Shares in connection with the IPO")


def test_cnmv_entrega_sin_isin_no_es_compra():
    t = ("a) Cargo - posición | Job title DIRECTOR GENERAL b) Notificación inicial 4.h) IPO Bonus Acción Compra 30/10/2026 "
         "XOFF 6931,00 0,00 EUR Total Agregado")
    (f,) = signals_eu.parse_cnmv_pdf(t)
    assert f["rows"] and f["rows"][0]["price"] == 0 and f["rows"][0]["isin"] == ""   # leída, y fetch_es la descarta
    t2 = "x ES0113900J37 Acción Compra 30/10/2026 XMAD 100.000,00 10,25 EUR y"
    (g,) = signals_eu.parse_cnmv_pdf(t2)
    assert g["rows"][0]["isin"] == "ES0113900J37" and g["rows"][0]["volume"] == 100000 and g["rows"][0]["price"] == 10.25


def test_europa_misma_compra_por_dos_fuentes(tmp_path, monkeypatch):
    """Santander el 05/11: la CNMV da una fila por precio y el RNS de Londres el total. Debe contar una vez."""
    def tr(cc, value, name, src):
        return {"country": cc, "isin": "ES0113900J37", "company": "Banco Santander", "insider": name, "role_raw": "",
                "price": 10.2, "currency": "EUR", "value": value, "trade_date": date(2026, 11, 3), "pub_date": date(2026, 11, 4),
                "place": "XMAD", "conditions": "", "source": src, "entity": True}

    monkeypatch.setattr(signals_eu, "DATA", tmp_path)
    monkeypatch.setattr(signals_eu.time, "sleep", lambda s: None)
    monkeypatch.setattr(signals_eu, "fx_rates", lambda: (dict(signals_eu.FX_FALLBACK), False))
    ok = {"ok": True, "documents": 3, "announcements": 3, "errors": 0, "unparsed": 0, "persons": 3, "notifications": 3}
    monkeypatch.setattr(signals_eu, "fetch_de", lambda *a, **k: ([], {}, ok))
    monkeypatch.setattr(signals_eu, "fetch_ch", lambda *a, **k: ([], ok, set()))
    monkeypatch.setattr(signals_eu, "fetch_fr", lambda *a, **k: ([], ok))
    monkeypatch.setattr(signals_eu, "fetch_it", lambda *a, **k: ([], ok))
    monkeypatch.setattr(signals_eu, "fetch_es", lambda *a, **k: ([tr("ES", 1_025_000.0, "BAFIMAR, S.L.", "CNMV"),
                                                               tr("ES", 1_016_000.0, "BAFIMAR, S.L.", "CNMV")], ok))
    monkeypatch.setattr(signals_eu, "fetch_gb", lambda *a, **k: ([tr("GB", 2_041_000.0, "THIS NOTIFICATION RELATES TO", "RNS")], ok))
    monkeypatch.setattr(signals_eu, "market_data", lambda by, fx: ({}, []))
    monkeypatch.setattr(signals_eu, "add_extra", lambda ops, kind: None)
    signals_eu.build(date(2026, 11, 5), historical=True)
    d = json.loads((tmp_path / "historico" / "signals-2026-11-05.json").read_text(encoding="utf-8"))
    assert d["status"]["duplicadas"] == 1
    assert len(d["discarded"]) == 1 and d["discarded"][0]["value"] == 2_041_000 and "BAFIMAR" in d["discarded"][0]["insider"]


def test_formato_de_numeros():
    assert render_mail.sentence(["Compra grande: 792.150 €", "Short interest alto (13.4% del float)", "sube un 1.25 %"]) == \
        "Compra grande: 792.150 €. Short interest alto (13,4% del float). Sube un 1,25 %."
    assert render_mail.es(1234567.891) == "1.234.567,89" and render_mail.money(2_041_000, "€") == "2,04 M€"
    assert render_mail.money(59_276, "€") == "59.276 €" and render_mail.price_txt(0.523, "$") == "0,523 $"
    h = render_mail.render("eu", FIX / "signals_eu.json")["html"]
    assert "</b>&nbsp;<span" in h and "</b><span" not in h      # país separado de la empresa en las tablas


def test_enlace_form4_siempre_https():
    # OpenInsider enlaza los Form 4 con http://: en el mail deben salir con https://.
    page = ('<table class="tinytable"><thead><tr><th>X</th><th>Filing Date</th><th>Ticker</th></tr></thead><tbody>'
            '<tr><td></td><td><a href="http://www.sec.gov/Archives/edgar/data/1/2/form4.xml">2026-09-14</a></td>'
            '<td>PMTS</td></tr></tbody></table>')
    rows = fetch_openinsider.parse_table(page)
    assert rows and rows[0]["SEC Link"] == "https://www.sec.gov/Archives/edgar/data/1/2/form4.xml"


@pytest.mark.parametrize("cargo, esperado", [
    ("Non-Executive Chairman", "presidente no ejecutivo"),      # salía "Non-presidente ejecutivo"
    ("Exec Chair", "presidente ejecutivo"), ("Chairman and CEO", "presidente del consejo y CEO"),
    ("CFO, Treasurer", "CFO y tesorero"), ("SVP, GC & Corp Sec", "SVP, director jurídico y secretario"),
    ("Director Emeritus, 10%", "consejero emérito y accionista del 10%"), ("Managing Director", "director general"),
    ("Pres, CEO, Dir", "presidente, CEO y consejero"),
])
def test_cargos_en_castellano(cargo, esperado):
    assert render_mail.us_role(cargo) == esperado


@pytest.mark.parametrize("url", ["", "https://nilsode.github.io/stonks-data/us/2026-11-13/"])
def test_correo_sin_enlaces_a_la_sec(url):
    # Un enlace a sec.gov en el cuerpo hace que el entorno de envío rechace la llamada a Gmail (filtro de
    # privacidad) y el correo de EE. UU. no sale: pasó del 14 al 16/11/2026. En el correo, "Form 4" enlaza
    # a la tarjeta de la versión web, que es la que lleva el documento original.
    out = render_mail.render("us", FIX / "signals_us.json", report_url=url)
    assert "sec.gov" not in out["html"] and "sec.gov" not in out["meta"]["plain_text"]
    assert ("mail.html#c-" in out["html"] and ">Form 4</a>" in out["html"]) if url else ">Form 4</a>" not in out["html"]
    web = render_mail.render("us", FIX / "signals_us.json", web=True)["html"]
    assert re.search(r'href="https://www\.sec\.gov/[^"]+"[^>]*>Form 4</a>', web)


def test_infografia_sin_enlaces_a_la_sec(tmp_path):
    # La infografía va adjunta al correo: un sec.gov dentro haría que Gmail rechace el envío.
    import render_infografia
    src = tmp_path / "signals.json"; src.write_text((FIX / "signals_us.json").read_text())
    import sys as _s
    old = _s.argv; _s.argv = ["x", str(src)]
    try:
        render_infografia.prerender = lambda h, **k: h  # sin Chrome en los tests
        render_infografia.main()
    finally:
        _s.argv = old
    out = (tmp_path / "infografia.html").read_text()
    assert "sec.gov" not in out and "mail.html#c-" in out
    meta = render_mail.render("us", src)["meta"]
    assert meta.get("infografia_nombre", "").startswith("stonks_infografia_") and meta["infografia_bytes"] > 0


def test_rns_reinversion_de_dividendos_no_es_compra():
    # Kingfisher 18/11/2026: "Acquisition of shares through the reinvestment of dividends" salía como compra.
    for n in ("Acquisition of shares through the reinvestment of dividends received", "Dividend reinvestment",
              "Shares acquired via reinvested dividends"):
        assert signals_eu.UK_NOT_BUY.search(n), n
    assert not signals_eu.UK_NOT_BUY.search("Purchase of shares")


def test_breve_errores_largos_no_ensanchan_el_mail():
    from signals import breve
    largo = ("ConnectionError: HTTPConnectionPool(host='openinsider.com', port=80): Max retries exceeded with url: "
             "/screener?s=&o=&pl=&ph=&ll=&lh=&fd=-1&fdr=11/23/2026%20-%2011/23/2026&td=0&tdr=&fdlyl=&fdlyh=")
    assert breve(largo) == "ConnectionError"
    assert breve("HTTPError: 503") == "HTTPError: 503"
    assert breve(None) == ""
    assert max(len(w) for w in breve(largo).split()) <= 60


def test_avisos_largos_recortados_en_mail_web_e_infografia(tmp_path):
    """Aunque un aviso llegue con un error largo (datos antiguos u otra fuente), ni el mail, ni la versión web,
    ni la infografía llevan tiras sin espacios de más de 40 caracteres."""
    largo = "TradingView ha fallado: HTTPSConnectionPool(host='scanner.tradingview.com',port=443)/america/scan?x=1"
    d = json.loads((FIX / "signals_us.json").read_text(encoding="utf-8"))
    d["alerts"] = [largo]
    d["notes"] = ["Ver https://www.investegate.co.uk/announcement/rns/abc--def/director-dealing/1234567 hoy"]
    src = tmp_path / "signals.json"
    src.write_text(json.dumps(d), encoding="utf-8")
    texts = [render_mail.render("us", src, report_url=URL)["html"], render_mail.render("us", src, web=True)["html"]]
    import render_infografia
    texts.append(json.dumps(render_infografia.build(json.loads(src.read_text(encoding="utf-8")))["meta"], ensure_ascii=False))
    for h in texts:
        visible = html.unescape(re.sub(r"<[^>]+>", " ", h))
        assert "TradingView ha fallado" in visible
        assert not re.search(r"(?<!\S)(?!https?://)[^\s<>\"]{41,}", visible.replace("\\", " "))
    assert "investegate.co.uk/announcement" in texts[0]  # el enlace del anuncio se mantiene
    assert signals_eu.net.breve("ConnectionError: " + "x" * 90) == "ConnectionError"


def test_form4_en_divisa_local_sale_nd(tmp_path):
    """ADR extranjero con el Form 4 en pesos (LOMA, 07/12): ni importe en $ ni comparación con el precio del insider."""
    d = json.loads((FIX / "signals_us.json").read_text(encoding="utf-8"))
    o = d["opportunities"][0]
    o.update(importe_nd=True, total_value=31_440_000, chase_pct=None, avg_buy_price=None)
    src = tmp_path / "signals.json"
    src.write_text(json.dumps(d), encoding="utf-8")
    out = render_mail.render("us", src)
    assert "31,44 M$" not in out["html"] + out["meta"]["plain_text"]
    assert "n/d" in out["html"]
    info = render_infografia.build(d)
    if info:
        cards = info["cards"] + info.get("others", [])
        assert all(c["amount_label"] == "n/d" for c in cards if c["ticker"] == o["ticker"])


@pytest.mark.parametrize("eu,gen,ok", [
    (False, "2026-12-10T02:59:00+00:00", False),   # antes de las 22:00 de Nueva York del día 9
    (False, "2026-12-10T03:01:00+00:00", True),
    (True, "2026-12-09T22:30:00+00:00", False),    # antes de la medianoche de Madrid
    (True, "2026-12-09T23:05:00+00:00", True),
])
def test_datos_completos(eu, gen, ok):
    d = {"generated_utc": gen, "window": {"from": "2026-12-09", "to": "2026-12-09"}}
    assert render_mail.datos_completos(d, eu) is ok
    assert render_mail.datos_completos({}, eu) is True


def test_salud_fuentes_avisa_tras_3_dias(tmp_path):
    import salud_fuentes
    sig, salud = tmp_path / "signals.json", tmp_path / "salud.json"
    for n, dia in enumerate(("2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10")):
        st = {"DE": {"ok": True, "persons": 10}, "GB": {"ok": n == 0, "announcements": 5},
              "IT": {"ok": True, "documents": 0}, "duplicadas": 0}
        sig.write_text(json.dumps({"mail_date": dia, "status": st, "notes": []}), encoding="utf-8")
        avisos = salud_fuentes.actualizar("eu", sig, salud)
        assert len(avisos) == (1 if n == 3 else 0)
    assert "Investegate" in avisos[0] and "3 días" in avisos[0]
    assert json.loads(sig.read_text(encoding="utf-8"))["notes"] == avisos
    assert set(json.loads(salud.read_text(encoding="utf-8"))["eu"]) == {"DE", "GB", "IT"}


def test_track_record(tmp_path, monkeypatch):
    import track_record
    monkeypatch.setattr(track_record, "MIN_NOTA", 3)
    d = json.loads((FIX / "signals_us.json").read_text(encoding="utf-8"))
    syms = [o["extra"]["tv_symbol"] for o in d["opportunities"] if (o.get("extra") or {}).get("tv_symbol")]
    assert syms
    sig, csv_path = tmp_path / "signals.json", tmp_path / "track.csv"
    sig.write_text(json.dumps(d), encoding="utf-8")
    mail = date.fromisoformat(d["mail_date"])
    precio = {"v": 10.0}
    fake = lambda simbolos: {s: precio["v"] for s in simbolos}  # noqa: E731
    assert track_record.actualizar("us", sig, csv_path, mail, fake) is None
    assert len(track_record.leer(csv_path)) == len(syms)
    track_record.actualizar("us", sig, csv_path, mail, fake)          # otra ejecución del mismo día: no duplica
    assert len(track_record.leer(csv_path)) == len(syms)
    precio["v"] = 11.0
    d["mail_date"] = (mail + timedelta(days=28)).isoformat()
    d["opportunities"] = []
    sig.write_text(json.dumps(d), encoding="utf-8")
    nota = track_record.actualizar("us", sig, csv_path, mail + timedelta(days=28), fake)
    filas = track_record.leer(csv_path)
    assert all(f["r_1s"] == "10.0" and f["r_4s"] == "10.0" and f["r_12s"] == "" for f in filas)
    assert "+10,0 %" in nota and json.loads(sig.read_text(encoding="utf-8"))["notes"][-1] == nota
