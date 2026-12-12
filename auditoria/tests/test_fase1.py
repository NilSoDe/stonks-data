"""Tests de la Fase 1: validación de solicitudes del workflow y extracción de los zips Form 345 (sin red)."""
import gzip
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tareas"))
import solicitud as SOL  # noqa: E402
import sec_comun as SC  # noqa: E402
import sec_form345 as F345  # noqa: E402

R = "auditoria/solicitudes/S0001.json"


def _sol(**kw):
    base = {"id": "S0001", "tarea": "sec_form345", "parametros": {"trimestres": ["2021q4", "2022q1"]}}
    base.update(kw)
    return json.dumps(base)


def test_solicitud_valida(tmp_path):
    sol, grupo, modulo = SOL.comprobar_contenido(R, _sol(), tmp_path)
    assert (grupo, modulo, sol["parametros"]["trimestres"]) == ("sec", "sec_form345", ["2021q4", "2022q1"])


@pytest.mark.parametrize("ruta,texto", [
    ("auditoria/solicitudes/../x/S0001.json", _sol()),
    ("auditoria/solicitudes/S0001.json.sh", _sol()),
    ("auditoria/solicitudes/S1.json", _sol()),
    (R, "no es json"),
    (R, _sol(id="S0002")),
    (R, _sol(tarea="bash")),
    (R, _sol(tarea="sec_form345; rm -rf /")),
    (R, _sol(parametros={"trimestres": ["2021q4"], "extra": "x"})),
    (R, _sol(parametros={"trimestres": "2021q4"})),
    (R, _sol(parametros={"trimestres": ["2021q4 && curl evil"]})),
    (R, _sol(parametros={"trimestres": ["2015q1"]})),
    (R, _sol(parametros={"trimestres": []})),
    (R, _sol(parametros={"trimestres": ["2021q4", "2021q4"]})),
    (R, _sol(otra="clave")),
    (R, _sol(motivo="x" * 301)),
    (R, json.dumps({"id": "S0001", "tarea": "sec_submissions",
                    "parametros": {"origen": "S0009", "desde": "2021-07-01", "hasta": "2026-09-30"}})),
    (R, json.dumps({"id": "S0001", "tarea": "sec_submissions",
                    "parametros": {"origen": "S0001", "desde": "2026-07-01", "hasta": "2021-09-30"}})),
    (R, json.dumps({"id": "S0001", "tarea": "sec_submissions",
                    "parametros": {"origen": "S0001", "desde": "2021-7-1", "hasta": "2026-09-30"}})),
])
def test_solicitudes_rechazadas(tmp_path, ruta, texto):
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.comprobar_contenido(ruta, texto, tmp_path)


def test_rechaza_salida_existente_y_acepta_origen_valido(tmp_path):
    (tmp_path / "S0001").mkdir()
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.comprobar_contenido(R, _sol(), tmp_path)
    (tmp_path / "S0001" / "resumen.json").write_text(json.dumps({"tarea": "sec_form345"}))
    texto = json.dumps({"id": "S0002", "tarea": "xbrl_companyfacts",
                        "parametros": {"origen": "S0001", "desde": "2021-07-01", "hasta": "2026-09-30"}})
    sol, grupo, _ = SOL.comprobar_contenido("auditoria/solicitudes/S0002.json", texto, tmp_path)
    assert grupo == "sec"


def _git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def _repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "auditoria" / "solicitudes").mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
    return repo


def test_validar_exige_una_solicitud_nueva(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setattr(SOL, "REPO", repo)
    monkeypatch.setattr(SOL, "DATOS", repo / "auditoria" / "datos_fase1")
    antes = _git(repo, "rev-parse", "HEAD")
    (repo / R).write_text(_sol())
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "s1")
    ahora = _git(repo, "rev-parse", "HEAD")
    assert SOL.validar(antes, ahora) == {"id": "S0001", "tarea": "sec_form345", "grupo": "sec", "ruta": R}
    # modificar una solicitud existente se rechaza
    (repo / R).write_text(_sol(parametros={"trimestres": ["2023q1"]}))
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "mod")
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.validar(ahora, _git(repo, "rev-parse", "HEAD"))
    # dos solicitudes en el mismo push se rechazan
    base = _git(repo, "rev-parse", "HEAD")
    for i in (2, 3):
        (repo / f"auditoria/solicitudes/S000{i}.json").write_text(_sol(id=f"S000{i}"))
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "dos")
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.validar(base, _git(repo, "rev-parse", "HEAD"))
    with pytest.raises(SOL.SolicitudInvalida):
        SOL.validar("HEAD~1", "HEAD")


def test_leer_tsv_sin_comillas_y_con_fallo():
    cab, filas, info = SC.leer_tsv('A\tB\n1\t"x\n2\ty\n')
    assert info["lector_usado"] == "QUOTE_NONE" and filas == [["1", '"x'], ["2", "y"]]
    assert info["campos_que_empiezan_por_comilla"] == 1
    cab, filas, info = SC.leer_tsv('A\tB\n1\t"x\ty"\n')
    assert info["filas_mal_formadas_sin_comillas"] == 1 and info["lector_usado"].startswith("csv por defecto")


def test_csv_gz_reproducible(tmp_path):
    SC.escribir_csv_gz(tmp_path / "a.csv.gz", ["x", "y"], [["1", "a,b"], ["2", 'c"d']])
    SC.escribir_csv_gz(tmp_path / "b.csv.gz", ["x", "y"], [["1", "a,b"], ["2", 'c"d']])
    assert (tmp_path / "a.csv.gz").read_bytes() == (tmp_path / "b.csv.gz").read_bytes()
    assert SC.leer_csv_gz(tmp_path / "a.csv.gz") == (["x", "y"], [["1", "a,b"], ["2", 'c"d']])


def test_fecha_sec():
    assert str(SC.fecha_sec("30-SEP-2021")) == "2021-09-30" and str(SC.fecha_sec("2021-09-30")) == "2021-09-30"
    assert SC.fecha_sec("") is None


def _zip():
    tablas = {
        "SUBMISSION.tsv": "ACCESSION_NUMBER\tFILING_DATE\tPERIOD_OF_REPORT\tDATE_OF_ORIG_SUB\tDOCUMENT_TYPE\tISSUERCIK\tISSUERNAME\tISSUERTRADINGSYMBOL\n"
                          "A1\t01-OCT-2021\t30-SEP-2021\t\t4\t0000123\tAcme\tACME\n"
                          "A2\t01-OCT-2021\t30-SEP-2021\t\t4\t0000456\tBeta\tBETA\n"
                          "A3\t05-OCT-2021\t30-SEP-2021\t01-OCT-2021\t4/A\t0000123\tAcme\tACME\n",
        "REPORTINGOWNER.tsv": "ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNERNAME\tRPTOWNER_RELATIONSHIP\n"
                              "A1\t9\tAna\tDirector\nA1\t10\tFondo\tTenPercentOwner\nA2\t11\tBea\tOfficer\nA3\t9\tAna\tDirector\n",
        "NONDERIV_TRANS.tsv": "ACCESSION_NUMBER\tNONDERIV_TRANS_SK\tSECURITY_TITLE\tTRANS_CODE\tTRANS_ACQUIRED_DISP_CD\tTRANS_SHARES\tDIRECT_INDIRECT_OWNERSHIP\n"
                              "A1\t1\tCommon\tP\tA\t100\tD\nA1\t2\tClass B\tP\tA\t50\tI\nA1\t3\tCommon\tS\tD\t10\tD\n"
                              "A2\t4\tCommon\tS\tD\t5\tD\nA3\t5\tCommon\tP\tA\t100\tD\n",
        "FOOTNOTES.tsv": "ACCESSION_NUMBER\tFOOTNOTE_ID\tFOOTNOTE_TXT\nA1\tF1\tPlan 10b5-1\nA2\tF1\tventa\n",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, t in tablas.items():
            z.writestr(f"2021q4_form345/{n}", t)
    return buf.getvalue()


def test_form345_conserva_todas_las_lineas_de_formularios_con_compra(tmp_path, monkeypatch):
    data = _zip()

    class Falso:
        peticiones = 0

        def get(self, url):
            self.peticiones += 1
            return (200, data, 1) if "structureddata" in url else (404, b"", 1)

    monkeypatch.setattr(F345, "ClienteSEC", Falso)
    res = F345.main({"trimestres": ["2021q4"]}, tmp_path, tmp_path)
    d = tmp_path / "form345" / "2021q4"
    cab, filas = SC.leer_csv_gz(d / "NONDERIV_TRANS.csv.gz")
    assert [f[1] for f in filas] == ["1", "2", "3", "5"]  # la venta S del formulario A1 se conserva; A2 no tiene P
    assert {f[6] for f in filas} == {"D", "I"} and {f[2] for f in filas} == {"Common", "Class B"}
    cab, filas = SC.leer_csv_gz(d / "REPORTINGOWNER.csv.gz")
    assert len(filas) == 3  # los dos declarantes de A1 por separado, más A3
    cab, filas = SC.leer_csv_gz(d / "indice_formularios.csv.gz")
    assert [(f[0], f[-2], f[-1]) for f in filas] == [("A1", "3", "2"), ("A2", "1", "0"), ("A3", "1", "1")]
    z = json.loads((d / "zip.json").read_text())
    assert z["formularios_con_P"] == 2 and z["tipos_con_P"] == {"4": 1, "4/A": 1}
    assert res["faltan"] == [] and len(z["sha256"]) == 64


def test_cliente_rechaza_otros_hosts(monkeypatch):
    monkeypatch.setenv("SEC_CONTACT", "x")
    with pytest.raises(ValueError):
        SC.ClienteSEC().get("https://evil.example.com/a")
    with pytest.raises(ValueError):
        SC.ClienteSEC().get("http://www.sec.gov/a")


def test_cliente_exige_contacto(monkeypatch):
    monkeypatch.delenv("SEC_CONTACT", raising=False)
    with pytest.raises(SystemExit):
        SC.ClienteSEC()


def _origen(tmp_path):
    d = tmp_path / "S0001" / "form345" / "2021q4"
    d.mkdir(parents=True)
    SC.escribir_csv_gz(d / "SUBMISSION.csv.gz", ["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK"],
                       [["0000000009-21-000001", "01-OCT-2021", "0000123"], ["0000000009-21-000002", "01-OCT-2020", "456"]])
    (tmp_path / "S0001" / "resumen.json").write_text(json.dumps({"tarea": "sec_form345"}))
    return tmp_path


def test_submissions_y_xbrl_sin_red(tmp_path, monkeypatch):
    import sec_submissions as SUB
    import xbrl_companyfacts as XB
    datos = _origen(tmp_path)
    assert SC.ciks_de_origen(datos, "S0001", "2021-07-01", "2026-09-30") == [123]
    recent = {"accessionNumber": ["0000000009-21-000001", "X-2", "X-3"], "form": ["4", "4", "25-NSE"],
              "filingDate": ["2021-10-01"] * 3, "reportDate": [""] * 3,
              "acceptanceDateTime": ["2021-10-01T18:05:00.000Z"] * 3}
    sub = {"name": "Acme", "tickers": ["ACME"], "exchanges": ["Nasdaq"], "formerNames": [{"name": "Old", "from": "2000", "to": "2019"}],
           "filings": {"recent": recent, "files": [{"name": "CIK0000000123-submissions-001.json", "filingTo": "2016-01-01"}]}}
    facts = {"facts": {"dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        {"val": 1000, "end": "2021-10-15", "fy": 2021, "fp": "Q3", "form": "10-Q", "filed": "2021-11-05", "accn": "A"}]}}}}}

    class Falso:
        peticiones = 0

        def get(self, url):
            self.peticiones += 1
            if "submissions/CIK0000000123.json" in url:
                return 200, json.dumps(sub).encode(), 1
            if "companyfacts/CIK0000000123.json" in url:
                return 200, json.dumps(facts).encode(), 1
            if url.endswith("company_tickers.json") or url.endswith("company_tickers_exchange.json"):
                return 200, b"{}", 1
            return 404, b"", 1

    monkeypatch.setattr(SUB, "ClienteSEC", Falso)
    monkeypatch.setattr(XB, "ClienteSEC", Falso)
    par = {"origen": "S0001", "desde": "2021-07-01", "hasta": "2026-09-30"}
    r = SUB.main(par, tmp_path / "S0002", datos)
    cab, pres = SC.leer_csv_gz(tmp_path / "S0002" / "edgar" / "presentaciones.csv.gz")
    assert [p[1] for p in pres] == ["0000000009-21-000001", "X-3"]  # el Form 4 ajeno se descarta, la baja se guarda
    assert r["ciks_ok"] == 1 and r["ciks_fallidos"] == 0 and r["paginas_extra"] == 0
    r2 = XB.main(par, tmp_path / "S0003", datos)
    cab, h = SC.leer_csv_gz(tmp_path / "S0003" / "xbrl" / "hechos.csv.gz")
    assert r2["hechos"] == 1 and h[0][cab.index("fin")] == "2021-10-15" and h[0][cab.index("filed")] == "2021-11-05"
