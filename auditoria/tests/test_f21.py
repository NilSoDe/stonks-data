"""Tests de F2.1: reglas originales, clasificación, enmiendas, vínculos, versiones y fichas (datos sintéticos)
y comprobación de las salidas reales con su manifiesto."""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "auditoria"))

from motor import deduplicacion as D  # noqa: E402
from motor import enmiendas as E  # noqa: E402
from motor import normalizacion as N  # noqa: E402
from motor import reglas_originales as R  # noqa: E402
from motor.original_v1 import deduplicar_original, filas_originales  # noqa: E402

F21 = REPO / "auditoria" / "fase2" / "f21"


class FakeF:
    """Imita FormulariosSEC con formularios construidos a mano."""

    def __init__(self):
        self.sub, self.declarantes, self.notas = {}, defaultdict(list), defaultdict(dict)
        self.lineas_nd, self.lineas_d, self.indice = defaultdict(list), defaultdict(list), {}
        self.declarantes_indice, self.orden = defaultdict(set), []

    def form(self, acc, tipo="4", fecha="01-MAR-2022", orig="", emisor="0000000100", nombre="Acme Corp",
             simbolo="ACME", owners=(("0000000001", "Smith John", "Director", ""),), notas=None):
        self.sub[acc] = {"ACCESSION_NUMBER": acc, "DOCUMENT_TYPE": tipo, "FILING_DATE": fecha, "DATE_OF_ORIG_SUB": orig,
                         "ISSUERCIK": emisor, "ISSUERNAME": nombre, "ISSUERTRADINGSYMBOL": simbolo, "_q": "2022q1"}
        self.indice[acc] = dict(self.sub[acc])
        for c, n, rel, t in owners:
            self.declarantes[acc].append({"RPTOWNERCIK": c, "RPTOWNERNAME": n, "RPTOWNER_RELATIONSHIP": rel,
                                          "RPTOWNER_TITLE": t, "RPTOWNER_STREET1": "1 Main St", "RPTOWNER_ZIPCODE": "10001"})
            self.declarantes_indice[acc].add(int(c))
        for i, txt in enumerate(notas or []):
            self.notas[acc][f"F{i + 1}"] = txt
        self.orden.append(acc)

    def linea(self, acc, sk, acciones, precio, saldo, fecha="25-FEB-2022", titulo="Common Stock", prop="D", nat="",
              codigo="P", ad="A"):
        self.lineas_nd[acc].append({"ACCESSION_NUMBER": acc, "NONDERIV_TRANS_SK": str(sk), "SECURITY_TITLE": titulo,
                                    "TRANS_DATE": fecha, "TRANS_CODE": codigo, "TRANS_SHARES": str(acciones),
                                    "TRANS_PRICEPERSHARE": "" if precio is None else str(precio),
                                    "TRANS_ACQUIRED_DISP_CD": ad, "SHRS_OWND_FOLWNG_TRANS": "" if saldo is None else str(saldo),
                                    "DIRECT_INDIRECT_OWNERSHIP": prop, "NATURE_OF_OWNERSHIP": nat,
                                    "NATURE_OF_OWNERSHIP_FN": "", "EQUITY_SWAP_INVOLVED": "0", "_q": "2022q1"})

    def texto_notas(self, acc):
        return " ".join(self.notas.get(acc, {}).values())


def preparar(F):
    L = N.construir_lineas(F)
    E.resolver(F, L)
    A = D.Vinculos(F, L).calcular()
    return L, A, {l["id_linea"]: l for l in L}


# --- reglas originales -------------------------------------------------------------------------------------------

def test_titulo_y_calificacion_como_el_original():
    assert R.titulo("Director, TenPercentOwner", "") == "Dir, 10%"
    assert R.titulo("Officer", "Chief Executive Officer") == "CEO"
    assert R.califica("Dir, 10%") and R.califica("CEO") and not R.califica("10%") and not R.califica("See Remarks")


def test_ventana_del_lunes_cubre_viernes_a_domingo():
    assert R.ventana(date(2022, 3, 7)) == (date(2022, 3, 4), date(2022, 3, 6))
    assert R.ventana(date(2022, 3, 8)) == (date(2022, 3, 7), date(2022, 3, 7))
    assert D.mail_de(date(2022, 3, 4)) == date(2022, 3, 7) and D.mail_de(date(2022, 3, 7)) == date(2022, 3, 8)


def test_importe_redondeado_como_parse_money():
    assert R.importe_entero(f"+${99999.6:,.0f}") == 100000


def test_dedupe_original_conserva_el_fondo_y_pierde_al_consejero():
    F = FakeF()
    F.form("a1", owners=(("1", "Acme Capital Partners LP", "TenPercentOwner", ""), ("2", "Smith John", "Director", "")))
    F.linea("a1", 1, 10000, 20, 50000, prop="I")
    filas, quitadas = deduplicar_original(filas_originales(F))
    assert quitadas == 1 and filas[0]["Insider Name"] == "Acme Capital Partners LP" and filas[0]["_joint"] == ["Smith John"]


# --- clasificación -----------------------------------------------------------------------------------------------

def test_familias_de_valor():
    assert N.familia("Series A Preferred Stock", "ND") == "preferente"
    assert N.familia("American Depositary Shares", "ND") == "ADS/ADR"
    assert N.familia("Common Units representing limited partner interests", "ND") == "participación cotizada (LP/trust)"
    assert N.familia("Units", "ND") == "unidad"
    assert N.familia("Warrants", "D") == "warrant o derecho (derivado)"
    assert N.familia("UMH Properties, Inc.", "ND", "UMH PROPERTIES, INC.", "UMH") == "ordinaria"
    assert N.familia("Giorgio R. Saumat", "ND", "Ameri Holdings", "AMRH") == "incierta: título no reconocido"


def test_clase_cotizada_con_varias_clases():
    assert N.categoria_final("ordinaria", "B", {"A", "B"}, {"B"}, True) == "ordinaria de la clase cotizada"
    assert N.categoria_final("ordinaria", "A", {"A", "B"}, {"B"}, True) == "ordinaria de la clase cotizada"
    assert N.categoria_final("ordinaria", "A", {"A", "B"}, set(), True).startswith("incierta")
    assert N.categoria_final("ordinaria", "", {"A", "B"}, set(), True).startswith("incierta")
    assert N.categoria_final("ordinaria", "", set(), set(), True) == "ordinaria de la clase cotizada"
    assert N.letras_simbolo("DGICA", {"A", "B"}) == ({"A"}, False)


def test_informacion_insuficiente():
    assert N.motivo_h(100, None, "A", date(2022, 1, 1)) == "sin precio"
    assert N.motivo_h(0, 5, "A", date(2022, 1, 1)) == "sin acciones"
    assert N.motivo_h(100, 5, "D", date(2022, 1, 1)) == "línea P con código D"


# --- enmiendas ---------------------------------------------------------------------------------------------------

def _con_enmienda():
    F = FakeF()
    F.form("o1", fecha="01-MAR-2022")
    F.linea("o1", 1, 1000, 10.0, 5000, fecha="25-FEB-2022")
    F.linea("o1", 2, 500, 11.0, 5500, fecha="26-FEB-2022")
    F.linea("o1", 3, 200, 12.0, 5700, fecha="27-FEB-2022")
    F.form("e1", tipo="4/A", fecha="10-MAR-2022", orig="01-MAR-2022")
    F.linea("e1", 1, 1000, 10.0, 5000, fecha="25-FEB-2022")    # repetida sin cambios
    F.linea("e1", 2, 500, 11.5, 5500, fecha="26-FEB-2022")     # precio corregido
    F.linea("e1", 3, 300, 9.0, 6000, fecha="28-FEB-2022")      # misma posición que la 3 del original, otros datos
    F.linea("e1", 4, 400, 8.0, 6400, fecha="28-FEB-2022")      # nueva
    return F


def test_enmienda_linea_a_linea_sin_sustituir_todo():
    L, A, P = preparar(_con_enmienda())
    assert P["e1:ND:1"]["estado_enmienda"] == "repetida sin cambios" and P["e1:ND:1"]["hueco"] == "o1:ND:1"
    assert P["e1:ND:2"]["estado_enmienda"] == "modificada" and P["e1:ND:2"]["campos_modificados"] == "precio"
    assert P["o1:ND:2"]["sustituida_por"] == "e1:ND:2" and P["o1:ND:2"]["vigente_hasta"] == date(2022, 3, 10)
    assert P["e1:ND:4"]["estado_enmienda"] == "nueva en la enmienda"
    # emparejada solo por posición: vínculo incierto, el original no se sustituye y sigue vigente
    assert P["e1:ND:3"]["estado_enmienda"] == "posible corrección por posición (incierta)"
    assert P["e1:ND:3"]["posible_version_de"] == "o1:ND:3"
    assert P["o1:ND:3"]["vigente_hasta"] is None and P["o1:ND:3"]["enmiendas_que_no_la_repiten"] == "e1"
    g3 = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V3)
    g4 = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V4)
    assert g3["e1:ND:3"] != g3["o1:ND:3"] and g4["e1:ND:3"] == g4["o1:ND:3"]


def test_enmienda_sin_original():
    F = FakeF()
    F.form("e9", tipo="4/A", fecha="10-MAR-2022", orig="01-JAN-2022")
    F.linea("e9", 1, 100, 10, 100)
    L, A, P = preparar(F)
    assert P["e9:ND:1"]["estado_enmienda"] == "enmienda sin original localizado"


def test_la_enmienda_no_cuenta_como_compra_nueva():
    F = _con_enmienda()
    L, A, P = preparar(F)
    g = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V3)
    fichas, conteo = D.Constructor(F, L).fichas(g)
    mails = sorted({v[0] for v in conteo.values()})
    # las líneas repetidas o corregidas se cuentan en el mail del original; solo la nueva va al de la enmienda
    assert conteo[g["o1:ND:1"]][0] == date(2022, 3, 2) and conteo[g["o1:ND:2"]][0] == date(2022, 3, 2)
    assert conteo[g["e1:ND:4"]][0] == date(2022, 3, 11)
    assert g["o1:ND:2"] == g["e1:ND:2"] and conteo[g["o1:ND:2"]][2] == 500 * 11.0  # valor conocido en esa fecha
    assert mails == [date(2022, 3, 2), date(2022, 3, 11)]


# --- vínculos y versiones ----------------------------------------------------------------------------------------

def test_repetidas_y_compras_distintas_del_mismo_insider():
    F = FakeF()
    F.form("f1")
    F.linea("f1", 1, 100, 10, 1100)
    F.linea("f1", 2, 100, 10, 1100)   # idéntica, mismo saldo: duplicado (D)
    F.linea("f1", 3, 100, 10, 1200)   # mismo precio y acciones pero saldo distinto: otra ejecución (F)
    F.linea("f1", 4, 50, 10, None)
    F.linea("f1", 5, 50, 10, None)    # idénticas sin saldo: incierto
    L, A, P = preparar(F)
    tipos = {(a, b): t for a, b, t in A}
    assert tipos[("f1:ND:1", "f1:ND:2")] == "D" and tipos[("f1:ND:4", "f1:ND:5")] == "D_sin_saldo"
    g2 = D.grupos(L, A, D.incluida_original, D.ARISTAS_V2)
    assert g2["f1:ND:1"] == g2["f1:ND:2"] != g2["f1:ND:3"] and g2["f1:ND:4"] != g2["f1:ND:5"]
    g4 = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V4)
    assert g4["f1:ND:4"] == g4["f1:ND:5"]


def _dos_formularios(owners_b, prop_b="I", saldo_b=50000, notas_b=None, prop_a="D"):
    F = FakeF()
    F.form("a1", owners=(("1", "Acme Capital Partners LP", "TenPercentOwner", ""),))
    F.linea("a1", 1, 10000, 20, 50000, prop=prop_a)
    F.form("b1", owners=owners_b, notas=notas_b)
    F.linea("b1", 1, 10000, 20, saldo_b, prop=prop_b)
    return preparar(F)


def test_cadena_evidente_requiere_indirecta():
    L, A, P = _dos_formularios((("2", "Smith John", "Director", ""),), prop_b="I")
    assert A[-1][2] == "B_evidente"
    L, A, P = _dos_formularios((("2", "Smith John", "Director", ""),), prop_b="D")
    assert A[-1][2] == "B_amb"  # ambas directas y declarantes distintos: no es evidente


def test_cadena_con_evidencia_por_nombre_o_solapamiento():
    L, A, P = _dos_formularios((("2", "Smith John", "Director", ""),), prop_b="I", saldo_b=90000,
                               notas_b=["Shares held by Acme Capital Partners, L.P."])
    assert A[-1][2] == "B_fuerte"
    L, A, P = _dos_formularios((("1", "Acme Capital Partners LP", "TenPercentOwner", ""), ("2", "Smith John", "Director", "")),
                               prop_b="I", saldo_b=90000)
    assert A[-1][2] == "B_fuerte"
    L, A, P = _dos_formularios((("2", "Smith John", "Director", ""),), prop_b="I", saldo_b=90000)
    assert A[-1][2] == "B_amb"


def test_vinculo_incierto_solo_se_agrupa_en_la_estricta():
    L, A, P = _dos_formularios((("2", "Smith John", "Director", ""),), prop_b="I", saldo_b=90000)
    g3 = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V3)
    g4 = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V4)
    assert g3["a1:ND:1"] != g3["b1:ND:1"] and g4["a1:ND:1"] == g4["b1:ND:1"]


def test_compra_conjunta_cuenta_una_vez_y_califica_por_cualquier_declarante():
    F = FakeF()
    F.form("j1", owners=(("1", "Acme Capital Partners LP", "TenPercentOwner", ""), ("2", "Smith John", "Director", "")))
    F.linea("j1", 1, 10000, 20, 50000, prop="I")
    L, A, P = preparar(F)
    g = D.grupos(L, A, D.incluida_principal, D.ARISTAS_V3)
    fichas, _ = D.Constructor(F, L).fichas(g)
    (f,) = fichas.values()
    assert f["importe"] == 200000 and f["pasa"] and f["insiders"] == 1


# --- salidas reales ----------------------------------------------------------------------------------------------

def test_reproduccion_exacta_del_original():
    r = json.loads((F21 / "resumen_f21.json").read_text())["reproduccion_original"]
    assert r["fichas_original"] == r["fichas_reproducidas"] == r["fichas_identicas"] == 11941
    assert r["compras_original"] == r["compras_reproducidas"] == 16380


def test_cambios_de_estado_todos_explicados():
    cambios = json.loads((F21 / "resumen_f21.json").read_text())["cambios_de_estado_frente_a_v1"]
    for v in ("v2", "v3", "v4"):
        assert not any("sin clasificar" in k for k in cambios[v]), v


def test_manifiesto_f21():
    with open(F21 / "MANIFEST_F21.csv") as fh:
        filas = list(csv.DictReader(fh))
    assert filas
    for f in filas:
        p = REPO / f["ruta"]
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        assert h == f["sha256"], f["ruta"]
