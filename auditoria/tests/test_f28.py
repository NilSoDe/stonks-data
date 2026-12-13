"""Tests de F2.8 (sin red y sin leer datos del periodo sellado): periodo, congelación, regla de veredicto, tipo libre de
riesgo, empalme de la reserva y solicitudes preparadas."""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

A = Path(__file__).resolve().parents[1]
SCRIPTS = A / "scripts"
F2 = SCRIPTS / "fase2"
sys.path.insert(0, str(A))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(F2))


def _py(codigo, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("AUDITORIA_")}
    e.update(env)
    return subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(F2)!r}); " + codigo],
                          capture_output=True, text=True, env=e)


def test_periodo_por_defecto_es_desarrollo():
    r = _py("import periodo as P; print(P.NOMBRE, P.CAL_INI, P.CAL_FIN, P.SOL['presentaciones'], P.salida('f21'))")
    assert r.returncode == 0, r.stderr
    nombre, ini, fin, pres, sal = r.stdout.split()
    assert (nombre, ini, fin, pres) == ("desarrollo", "2021-10-01", "2026-09-30", "S0002")
    assert sal.endswith("auditoria/fase2/f21")


def test_periodo_sellado_sin_solapamiento_con_desarrollo():
    import periodo as P
    d, s = P.PERIODOS["desarrollo"], P.PERIODOS["sellado"]
    assert s["ultimo_mail"] < d["primer_mail"]
    assert s["cal_fin"] < d["cal_ini"]
    assert s["sec_hasta"].isoformat() <= d["cal_ini"]
    assert not s["compara_con_original"]
    assert str(s["raiz_salidas"]).endswith("fase2/f28/sellado")
    assert s["solicitudes"]["derivados"] is None


def test_sellado_exige_preregistro_congelado():
    import periodo as P
    if P.HASHES_PREREGISTRO.exists():
        # con el preregistro subido, el código de este commit debe coincidir
        r = _py("import periodo as P; print(P.NOMBRE)", AUDITORIA_PERIODO="sellado")
        assert r.returncode == 0, r.stderr
    else:
        r = _py("import periodo", AUDITORIA_PERIODO="sellado")
        assert r.returncode != 0 and "PREREGISTRO_F28_HASHES" in r.stderr


def test_sellado_detecta_codigo_cambiado(tmp_path, monkeypatch):
    import periodo as P
    f = tmp_path / "x.py"
    f.write_text("a = 1\n")
    h = tmp_path / "h.csv"
    import hashlib
    with open(h, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["ruta", "sha256", "bytes"])
        w.writerow([os.path.relpath(f, P.REPO), hashlib.sha256(b"a = 1\n").hexdigest(), 6])
    monkeypatch.setattr(P, "HASHES_PREREGISTRO", h)
    P.comprobar_congelado()
    f.write_text("a = 2\n")
    with pytest.raises(SystemExit, match="código distinto"):
        P.comprobar_congelado()


def test_ensayo_exige_carpeta_fuera():
    r = _py("import periodo", AUDITORIA_PERIODO="ensayo")
    assert r.returncode != 0 and "AUDITORIA_RAIZ_ENSAYO" in r.stderr
    r = _py("import periodo as P; print(P.NOMBRE, P.P['compara_con_original'], P.salida('f23'))",
            AUDITORIA_PERIODO="ensayo", AUDITORIA_RAIZ_ENSAYO="/tmp/ens")
    assert r.returncode == 0 and r.stdout.split() == ["ensayo", "False", "/tmp/ens/f23"]


@pytest.fixture(scope="module")
def F8():
    import f28_prueba
    return f28_prueba


def _cal(ok=True):
    return {"datos_suficientes": ok, "incumplidos": [] if ok else ["C1 con 50 operaciones (mínimo 100)"]}


def test_veredicto_regla_del_preregistro(F8):
    v = F8.veredicto
    assert v(500, (100, 900), _cal(), 300)[0] == "Ventaja respaldada"
    assert v(500, (100, 900), _cal(), -10)[0] == "Inconcluso"
    assert v(500, (-100, 900), _cal(), 300)[0] == "Sin ventaja demostrada"
    assert v(-500, (-900, 100), _cal(), -300)[0] == "Sin ventaja demostrada"
    assert v(-500, (-900, -100), _cal(), -300)[0] == "Resultado desfavorable"
    assert v(500, (100, 900), _cal(False), 300)[0] == "Inconcluso"
    assert v(-500, (-900, -100), _cal(False), -300)[0] == "Inconcluso"
    assert v(0.0, (-1, 1), _cal(), 0)[0] == "Sin ventaja demostrada"


def test_tipo_libre_empalma_pre_estr_y_estr(F8, tmp_path):
    e, p = tmp_path / "e.csv", tmp_path / "p.csv"
    e.write_text("fecha_referencia,estr_pct_anual\n2019-09-27,-0.9\n2019-10-01,-0.549\n2019-10-02,-0.55\n")
    p.write_text("fecha_referencia,estr_pct_anual,estado_obs,serie\n2017-09-29,-0.36,A,x\n2019-09-30,-0.46,A,x\n2019-10-01,-0.47,A,x\n")
    t = F8.TipoLibre(e, p)
    assert t.fechas == ["2017-09-29", "2019-09-30", "2019-10-01", "2019-10-02"]
    assert t.tipo("2019-09-30") == -0.46 and t.tipo("2019-10-01") == -0.549  # el €STR manda desde su inicio
    assert t.tipo("2018-06-15") == -0.36
    assert abs(t.devengo("2017-09-29", "2017-10-02") - ((1 - 0.36 / 36000) ** 3 - 1)) < 1e-15


def test_serie_empalmada_sigue_el_rendimiento_de_bil(F8):
    bil = SimpleNamespace(fechas=["2019-02-15", "2019-02-19", "2019-02-20", "2019-02-21"],
                          open_n=np.array([91.0, 91.5, 91.6, 91.7]), close_n=np.array([91.4, 91.5, 91.6, 91.7]),
                          close_tr=np.array([90.0, 90.1, 90.2, 90.3]))
    ib01 = SimpleNamespace(fechas=["2019-02-20", "2019-02-21"], open_n=np.array([100.0, 100.01]), close_n=np.array([100.0, 100.02]))
    s = F8.SerieEmpalmada(ib01, bil, "2019-02-20")
    assert s.fechas == ["2019-02-15", "2019-02-19", "2019-02-20", "2019-02-21"]
    assert s.close_n[2] == 100.0 and s.close_n[3] == 100.02
    assert abs(s.close_n[0] / s.close_n[2] - 90.0 / 90.2) < 1e-12
    assert abs(s.close_n[1] / s.close_n[0] - 90.1 / 90.0) < 1e-12
    assert abs(s.open_n[0] - 91.0 * 90.0 / 91.4 * 100.0 / 90.2) < 1e-9
    assert s.splits == []


def test_solicitudes_preparadas_validas_y_fuera_del_disparador():
    import solicitud as SOL
    import externos as EX
    prep = A / "fase2" / "f28" / "solicitudes_preparadas"
    ids = sorted(p.stem for p in prep.glob("*.json"))
    assert ids == ["S0007", "S0008", "S0009", "X0003"]
    for i in ("S0007", "S0008"):
        sol = json.loads((prep / f"{i}.json").read_text())
        assert sol["parametros"] == {"origen": "S0001", "desde": "2017-09-01", "hasta": "2021-09-30"}
    s9 = json.loads((prep / "S0009.json").read_text())
    assert s9["parametros"] == {"origen": "S0001", "identidad": "S0007", "desde": "2017-09-01", "hasta": "2021-09-30"}
    for i, carpeta in (("S0007", "solicitudes"), ("S0008", "solicitudes"), ("S0009", "solicitudes"), ("X0003", "solicitudes_externas")):
        enviada = A / carpeta / f"{i}.json"
        if enviada.exists():  # tras la autorización: la solicitud enviada es exactamente la preparada
            assert enviada.read_bytes() == (prep / f"{i}.json").read_bytes(), i
        elif i == "X0003":
            assert EX.comprobar_contenido("auditoria/solicitudes_externas/X0003.json", (prep / "X0003.json").read_text())["tarea"] == "ecb_pre_estr"
        elif i != "S0009":
            SOL.comprobar_contenido(f"auditoria/solicitudes/{i}.json", (prep / f"{i}.json").read_text())
    assert "ecb_pre_estr" in EX.TAREAS and EX.URL_PRE_ESTR.startswith("https://data-api.ecb.europa.eu/")


def test_cadena_no_usa_valores_por_defecto_del_periodo_de_desarrollo():
    """Incidencia I-01 de F2.8: ninguna llamada de la cadena F2.1-F2.3 puede depender de los valores por defecto de
    desarrollo (ventana de mails de reglas_originales, aceptaciones de S0002)."""
    import ast
    nombres = ["f21_dedup", "f22_identidad", "f22_precios", "f22_v3_clases", "f22_supervivencia", "f23_fichas",
               "f23_senales", "f23_eventos", "f23_supervivencia"]
    malas = []
    for n in nombres:
        arbol = ast.parse((F2 / f"{n}.py").read_text())
        for nodo in ast.walk(arbol):
            if not isinstance(nodo, ast.Call):
                continue
            f = nodo.func
            nom = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            n_args = len(nodo.args) + len(nodo.keywords)
            if nom == "aceptaciones_edgar" and n_args == 0:
                malas.append((n, nom, nodo.lineno))
            if nom in ("fichas", "fichas_originales", "dias_mail") and n_args < 3 and nom != "dias_mail":
                malas.append((n, nom, nodo.lineno))
            if nom == "dias_mail" and n_args < 2:
                malas.append((n, nom, nodo.lineno))
    assert not malas, malas
