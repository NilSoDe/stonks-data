"""Tests de la Fase 0: manifiestos, registro de experimentos y negativa a sobrescribir."""
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import manifest as MF  # noqa: E402
import registrar_experimento as RX  # noqa: E402


def _datos(tmp_path):
    d = tmp_path / "datos"
    (d / "sub").mkdir(parents=True)
    (d / "a.txt").write_text("hola")
    (d / "sub" / "b.bin").write_bytes(b"\x00\x01\x02")
    return d


def test_manifiesto_verifica_ok(tmp_path):
    d = _datos(tmp_path)
    filas = MF.crear(d, tmp_path / "m.csv")
    assert [f["ruta"] for f in filas] == ["a.txt", "sub/b.bin"]
    assert MF.verificar(d, tmp_path / "m.csv") == []


def test_manifiesto_detecta_cambio_mismo_tamano(tmp_path):
    d = _datos(tmp_path)
    MF.crear(d, tmp_path / "m.csv")
    (d / "a.txt").write_text("hole")
    assert MF.verificar(d, tmp_path / "m.csv") == ["hash distinto a.txt"]


def test_manifiesto_detecta_fichero_ausente_y_tamano(tmp_path):
    d = _datos(tmp_path)
    MF.crear(d, tmp_path / "m.csv")
    (d / "sub" / "b.bin").unlink()
    (d / "a.txt").write_text("hola!")
    assert MF.verificar(d, tmp_path / "m.csv") == ["tamaño distinto a.txt", "falta sub/b.bin"]


def test_manifiesto_no_sobrescribe(tmp_path):
    d = _datos(tmp_path)
    MF.crear(d, tmp_path / "m.csv")
    with pytest.raises(FileExistsError):
        MF.crear(d, tmp_path / "m.csv")


def test_sha256_valor_conocido(tmp_path):
    p = tmp_path / "x"
    p.write_bytes(b"abc")
    assert MF.sha256(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_hash_manifiesto_no_depende_del_orden():
    a = [{"ruta": "x", "sha256": "1"}, {"ruta": "y", "sha256": "2"}]
    assert RX.hash_manifiesto(a) == RX.hash_manifiesto(list(reversed(a)))
    assert RX.hash_manifiesto(a) != RX.hash_manifiesto([{"ruta": "x", "sha256": "1"}])


def _fila(i, ruta):
    return {"id": i, "utc": "2026-12-12T00:00:00+00:00", "ruta_resultados": ruta, "estado": "ok", "metricas": {"x": 1}}


def test_registro_solo_anade(tmp_path):
    log = tmp_path / "log.csv"
    RX.registrar(_fila("E0001", "runs/a"), log)
    antes = log.read_bytes()
    RX.registrar(_fila("E0002", "runs/b"), log)
    assert log.read_bytes().startswith(antes)
    assert [f["id"] for f in RX.leer(log)] == ["E0001", "E0002"]


def test_registro_rechaza_id_repetido_formato_y_ruta(tmp_path):
    log = tmp_path / "log.csv"
    RX.registrar(_fila("E0001", "runs/a"), log)
    antes = log.read_bytes()
    with pytest.raises(ValueError):
        RX.registrar(_fila("E0001", "runs/c"), log)
    with pytest.raises(ValueError):
        RX.registrar(_fila("X1", "runs/d"), log)
    with pytest.raises(ValueError):
        RX.registrar(_fila("E0003", "runs/a"), log)
    with pytest.raises(ValueError):
        RX.registrar({**_fila("E0004", "runs/e"), "campo_raro": 1}, log)
    assert log.read_bytes() == antes


def test_reproduccion_rechaza_carpetas_existentes(tmp_path):
    trabajo, salida = tmp_path / "trabajo", tmp_path / "salida"
    trabajo.mkdir()
    (trabajo / "testigo.txt").write_text("no tocar")
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "reproducir_original.py"), "congelado",
                        str(tmp_path / "no_existe"), str(trabajo), str(salida), "E9999"], capture_output=True, text=True)
    assert r.returncode != 0 and "ya existe" in r.stderr
    assert (trabajo / "testigo.txt").read_text() == "no tocar" and not salida.exists()


def test_descarga_rechaza_carpeta_existente(tmp_path):
    out = tmp_path / "descarga"
    out.mkdir()
    (out / "prices.pkl").write_bytes(b"original")
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "descargar_precios.py"), str(tmp_path / "c.json"), str(out)],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "ya existe" in r.stderr
    assert (out / "prices.pkl").read_bytes() == b"original"


def test_recuperacion_verifica_y_detecta_corrupcion(tmp_path):
    origen = _datos(tmp_path)
    man = tmp_path / "m.csv"
    MF.crear(origen, man)
    ok = subprocess.run([sys.executable, "-I", str(SCRIPTS / "recuperar_congelado.py"), str(origen), str(tmp_path / "r1"), str(man)],
                        capture_output=True, text=True)
    assert ok.returncode == 0 and '"todo_ok": true' in ok.stdout
    assert (tmp_path / "r1" / "sub" / "b.bin").read_bytes() == b"\x00\x01\x02"
    (origen / "a.txt").write_text("HOLA")
    mal = subprocess.run([sys.executable, "-I", str(SCRIPTS / "recuperar_congelado.py"), str(origen), str(tmp_path / "r2"), str(man)],
                         capture_output=True, text=True)
    assert mal.returncode == 1 and '"todo_ok": false' in mal.stdout
    otra = subprocess.run([sys.executable, "-I", str(SCRIPTS / "recuperar_congelado.py"), str(origen), str(tmp_path / "r1"), str(man)],
                          capture_output=True, text=True)
    assert otra.returncode != 0 and "ya existe" in otra.stderr
