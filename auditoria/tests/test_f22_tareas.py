"""Tests de las tareas de la SEC añadidas en F2.2 (sin red): formularios solo con derivados y eventos corporativos."""
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tareas"))
import solicitud as SOL  # noqa: E402
import sec_comun as SC  # noqa: E402
import sec_form345_derivados as F345D  # noqa: E402
import sec_eventos as EV  # noqa: E402


def _zip():
    tablas = {
        "SUBMISSION.tsv": "ACCESSION_NUMBER\tFILING_DATE\tDOCUMENT_TYPE\tISSUERCIK\tISSUERTRADINGSYMBOL\n"
                          "A1\t01-OCT-2021\t4\t123\tACME\nA2\t01-OCT-2021\t4\t456\tBETA\nA3\t02-OCT-2021\t4/A\t789\tGAMA\n",
        "REPORTINGOWNER.tsv": "ACCESSION_NUMBER\tRPTOWNERCIK\nA1\t9\nA2\t10\nA3\t11\n",
        "NONDERIV_TRANS.tsv": "ACCESSION_NUMBER\tNONDERIV_TRANS_SK\tTRANS_CODE\nA1\t1\tP\nA2\t2\tS\n",
        "DERIV_TRANS.tsv": "ACCESSION_NUMBER\tDERIV_TRANS_SK\tTRANS_CODE\nA1\t1\tP\nA2\t2\tP\nA2\t3\tP\nA3\t4\tM\n",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, t in tablas.items():
            z.writestr(f"2021q4_form345/{n}", t)
    return buf.getvalue()


def test_derivados_guarda_solo_los_que_faltan_en_S0001(tmp_path, monkeypatch):
    data = _zip()

    class Falso:
        peticiones = 0

        def get(self, url):
            self.peticiones += 1
            return (200, data, 1) if "structureddata" in url else (404, b"", 1)

    monkeypatch.setattr(F345D, "ClienteSEC", Falso)
    res = F345D.main({"trimestres": ["2021q4"]}, tmp_path, tmp_path)
    d = tmp_path / "form345_derivados" / "2021q4"
    _, filas = SC.leer_csv_gz(d / "DERIV_TRANS.csv.gz")
    assert [f[0] for f in filas] == ["A2", "A2"]  # A1 ya está en S0001 (tiene P en no derivados); A3 no tiene P
    _, filas = SC.leer_csv_gz(d / "SUBMISSION.csv.gz")
    assert [f[0] for f in filas] == ["A2"]
    _, acc = SC.leer_csv_gz(d / "accesiones_P_derivados.csv.gz")
    assert acc == [["A1", "1", "1"], ["A2", "2", "0"]]
    assert res["formularios_solo_P_derivados"] == 1


def test_eventos_filtra_tipos_e_items(tmp_path, monkeypatch):
    d = tmp_path / "S0001" / "form345" / "2021q4"
    d.mkdir(parents=True)
    SC.escribir_csv_gz(d / "SUBMISSION.csv.gz", ["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK", "ISSUERTRADINGSYMBOL"],
                       [["X", "01-OCT-2021", "123", "acme"]])
    (tmp_path / "S0001" / "resumen.json").write_text(json.dumps({"tarea": "sec_form345"}))
    e = tmp_path / "S0002" / "edgar"
    e.mkdir(parents=True)
    (e / "company_tickers.json").write_text(json.dumps({"0": {"cik_str": 999, "ticker": "ACME", "title": "Otra"}}))
    recent = {"accessionNumber": ["a", "b", "c", "d", "e"], "form": ["8-K", "8-K", "S-4", "10-Q", "25-NSE"],
              "filingDate": ["2022-01-01", "2022-01-02", "2022-01-03", "2022-01-04", "2014-01-01"],
              "items": ["2.01,9.01", "7.01", "", "", ""]}
    sub = {"name": "Acme", "tickers": ["ACME"], "exchanges": ["Nasdaq"], "filings": {"recent": recent, "files": []}}

    class Falso:
        peticiones = 0

        def get(self, url):
            self.peticiones += 1
            return (200, json.dumps(sub).encode(), 1) if "submissions/CIK" in url else (404, b"", 1)

    monkeypatch.setattr(EV, "ClienteSEC", Falso)
    par = {"origen": "S0001", "identidad": "S0002", "desde": "2021-09-01", "hasta": "2026-09-30"}
    r = EV.main(par, tmp_path / "S0005", tmp_path)
    _, ev = SC.leer_csv_gz(tmp_path / "S0005" / "edgar_eventos" / "eventos.csv.gz")
    assert sorted({(x[0], x[1]) for x in ev}) == [("123", "a"), ("123", "c"), ("999", "a"), ("999", "c")]
    _, ck = SC.leer_csv_gz(tmp_path / "S0005" / "edgar_eventos" / "ciks_consultados.csv.gz")
    assert ck == [["123", "emisor con compras"], ["999", "dueño actual de un símbolo declarado"]]
    assert r["ciks_duenos_de_simbolo"] == 1


def test_solicitudes_nuevas_validan_origen_e_identidad(tmp_path):
    (tmp_path / "S0001").mkdir()
    (tmp_path / "S0001" / "resumen.json").write_text(json.dumps({"tarea": "sec_form345"}))
    (tmp_path / "S0002").mkdir()
    (tmp_path / "S0002" / "resumen.json").write_text(json.dumps({"tarea": "sec_submissions"}))
    ok = {"id": "S0005", "tarea": "sec_eventos",
          "parametros": {"origen": "S0001", "identidad": "S0002", "desde": "2021-09-01", "hasta": "2026-09-30"}}
    assert SOL.comprobar_contenido("auditoria/solicitudes/S0005.json", json.dumps(ok), tmp_path)[2] == "sec_eventos"
    mal = dict(ok, parametros=dict(ok["parametros"], identidad="S0001"))
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.comprobar_contenido("auditoria/solicitudes/S0005.json", json.dumps(mal), tmp_path)
    d = {"id": "S0004", "tarea": "sec_form345_derivados", "parametros": {"trimestres": ["2021q3", "2026q3"]}}
    assert SOL.comprobar_contenido("auditoria/solicitudes/S0004.json", json.dumps(d), tmp_path)[1] == "sec"


def test_externos_lista_cerrada_y_hosts(tmp_path):
    import externos as EX
    ok = {"id": "X0001", "tarea": "ecb_eurusd", "parametros": {}}
    assert EX.comprobar_contenido("auditoria/solicitudes_externas/X0001.json", json.dumps(ok), tmp_path)["tarea"] == "ecb_eurusd"
    e = {"id": "X0002", "tarea": "ecb_estr", "parametros": {}}
    assert EX.comprobar_contenido("auditoria/solicitudes_externas/X0002.json", json.dumps(e), tmp_path)["tarea"] == "ecb_estr"
    assert EX.URL_ESTR.startswith("https://data-api.ecb.europa.eu/")
    for mal in (dict(ok, tarea="yahoo"), dict(ok, parametros={"url": "https://x"}), dict(ok, id="X0002")):
        with pytest.raises(EX.SolicitudInvalida):
            EX.comprobar_contenido("auditoria/solicitudes_externas/X0001.json", json.dumps(mal), tmp_path)
    with pytest.raises(EX.SolicitudInvalida):
        EX.comprobar_contenido("auditoria/solicitudes/X0001.json", json.dumps(ok), tmp_path)
    with pytest.raises(ValueError):
        EX.get("https://www.sec.gov/x")
    (tmp_path / "X0001").mkdir()
    with pytest.raises(EX.SolicitudInvalida):
        EX.comprobar_contenido("auditoria/solicitudes_externas/X0001.json", json.dumps(ok), tmp_path)
