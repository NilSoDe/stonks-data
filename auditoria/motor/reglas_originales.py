"""Reglas del sistema original, reescritas a partir de la lectura del código en 1ccd517.

Fuentes leídas (no importadas): scripts/signals.py (constantes, expresiones, classify_row, dedupe_rows, window_for),
scripts/fetch_openinsider.py (parse_money) y backtest/build_signals.py (load_rows, title_of, agrupación por mail).
"""
import re
from datetime import date, timedelta

MIN_INSIDER_VALUE = 100_000
MIN_CLUSTER_VALUE = 250_000
MAX_TRADE_AGE_DAYS = 30
PRIMER_MAIL = date(2021, 10, 1)
ULTIMO_MAIL = date(2026, 9, 30)

OFFICER_RE = re.compile(
    r"VicePres|Vice Pres|\b(CEO|CFO|COO|CTO|CAO|CIO|CCO|CMO|Pres|President|VP|EVP|SVP|Chief|COB|Chairman|"
    r"Officer|GC|Treas|Secy|Controller|Exec)\b", re.I)
DIRECTOR_RE = re.compile(r"\bDir\b|Director", re.I)
ENTITY_RE = re.compile(
    r"\b(LLC|L\.?P\.?|Ltd|Limited|Inc|Corp|Fund|Funds|Partners|Capital|Advisors|Advisers|"
    r"Management|Holdings|Trust|Group|Ventures|Investments|Bros|AG|SA|plc|GmbH)\b", re.I)
SPAC_RE = re.compile(r"Acquisition|\bSPAC\b", re.I)
CLOSED_FUND_RE = re.compile(r"\bFund\b|Income Trust|Municipal", re.I)
LIEU_RE = re.compile(r"in lieu of|retainer|director fees|board fees", re.I)
NO_10B51_RE = re.compile(r"non[- ](rule[- ])?10b5-?1", re.I)
SI_10B51_RE = re.compile(r"10b5-?1", re.I)


def titulo(relacion, cargo):
    """Texto de cargo como lo construía build_signals.title_of."""
    partes = []
    relacion = relacion or ""
    if cargo:
        t = cargo.strip()
        t = re.sub(r"Chief Executive Officer|Principal Executive Officer", "CEO", t, flags=re.I)
        t = re.sub(r"Chief Financial Officer|Principal Financial Officer", "CFO", t, flags=re.I)
        partes.append(t)
    if "Director" in relacion:
        partes.append("Dir")
    if "TenPercentOwner" in relacion:
        partes.append("10%")
    if "Officer" in relacion and not cargo:
        partes.append("Officer")
    return ", ".join(partes)


def califica(titulo_txt):
    """Directivo o consejero según classify_row (el titular del 10 % solo no califica)."""
    return bool(OFFICER_RE.search(titulo_txt or "")) or bool(DIRECTOR_RE.search(titulo_txt or ""))


def es_entidad(nombre):
    return bool(ENTITY_RE.search(nombre or ""))


def plan_10b51(aff, notas):
    if (aff or "").strip().lower() in ("1", "true"):
        return True
    return bool(SI_10B51_RE.search(NO_10B51_RE.sub("", notas or "")))


def en_lugar_de(notas):
    return bool(LIEU_RE.search(notas or ""))


def ventana(mail):
    """Primer y último día de presentación que cubre el mail (window_for)."""
    fin = mail - timedelta(days=1)
    ini = fin
    while ini.weekday() >= 5:
        ini -= timedelta(days=1)
    return ini, fin


def dias_mail(primero=PRIMER_MAIL, ultimo=ULTIMO_MAIL):
    d = primero
    while d <= ultimo:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def importe_entero(valor_str):
    """parse_money: se queda con los dígitos."""
    dig = re.sub(r"[^\d]", "", valor_str or "")
    return int(dig) if dig else 0


def precio_float(texto):
    m = re.search(r"[\d.]+", str(texto or "").replace(",", ""))
    return float(m.group(0)) if m else None
