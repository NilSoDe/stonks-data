"""Normalización y clasificación de las líneas de compra (código P) de los formularios de la SEC.

Una línea es una fila de la tabla de no derivados (ND) o de derivados (D) con código P. Nunca se modifica: todo lo
que se deduce de ella va en columnas nuevas.
"""
import re
from collections import defaultdict

from . import reglas_originales as R
from .datos_sec import cik, fecha, num

SIMBOLO_OK = re.compile(r"^[A-Z0-9]{1,6}([.\-/][A-Z0-9]{1,3})?$")
PALABRAS_VACIAS = {"LP", "L", "P", "LLC", "INC", "CORP", "CORPORATION", "CO", "LTD", "LIMITED", "THE", "OF", "AND",
                   "PLC", "SA", "AG", "NV", "BV", "GMBH", "LLP", "MR", "MRS", "MS", "DR", "JR", "SR", "II", "III"}


def norm_texto(s):
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", (s or "").upper()).split())


def norm_titulo(s):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).split())


def estado_simbolo(s):
    s = (s or "").strip().upper()
    if s in ("", "NONE", "N/A"):
        return "sin símbolo"  # el original descarta estas filas
    if s == "NA":
        return "ambiguo (NA)"  # el original lo acepta como ticker (F1-10)
    if re.search(r"[,;\s]", s):
        return "varios símbolos"
    return "válido" if SIMBOLO_OK.match(s) else "mal formado"


def _significativas(texto):
    return [t for t in norm_texto(texto).split() if t not in PALABRAS_VACIAS and len(t) > 1]


def titulo_es_emisor(titulo, emisor, simbolo):
    """El declarante escribió el nombre del emisor o su símbolo como título del valor."""
    t, e = _significativas(titulo), _significativas(emisor)
    if not t:
        return False
    if " ".join(t) in {p for p in partes_simbolo(simbolo)}:
        return True
    return len(e) >= 2 and t[:2] == e[:2] or (len(e) == 1 and t == e)


def familia(titulo, tabla, emisor="", simbolo=""):
    """Familia del valor según el título (primera de las seis señales de clasificación)."""
    s = norm_titulo(titulo)
    if tabla == "D":
        if re.search(r"warrant|\brights?\b", s):
            return "warrant o derecho (derivado)"
        if re.search(r"option|\bcall\b|\bput\b", s):
            return "opción (derivado)"
        return "otro derivado"
    if not s:
        return "incierta: sin título"
    if re.search(r"prefer|\bpfd\b|\bpref\b", s):
        return "preferente"
    if re.search(r"warrant|\brights?\b", s):
        return "warrant o derecho"
    if re.search(r"\bnotes?\b|debenture|\bbonds?\b", s):
        return "deuda"
    if re.search(r"restricted|\brsus?\b", s):
        return "incierta: restringida"
    if re.search(r"phantom|performance share|appreciation|\bsars?\b|option", s):
        return "incierta: compensación"
    if re.search(r"american depositary|\badss?\b|\badrs?\b|depositary (share|receipt)", s):
        return "ADS/ADR"
    if re.search(r"\bunits?\b", s):
        if re.search(r"common units?|limited partner|partnership|units representing|\blp units?|trust units?|"
                     r"units? of (beneficial|limited)|\bmlp\b", s):
            return "participación cotizada (LP/trust)"
        return "unidad"
    if re.search(r"common|ordinary|capital stock|\bshares?\b|\bstock\b|\bclass [a-z]\b|beneficial interest|\bshs\b|"
                 r"\bcom\b|\bequity\b", s):
        return "ordinaria"
    if titulo_es_emisor(titulo, emisor, simbolo):
        return "ordinaria"  # título = nombre o símbolo del emisor
    return "incierta: título no reconocido"


def letra_clase(titulo):
    m = re.search(r"\bclass\s+([a-z])\b|\bseries\s+([a-z])\b|\bcl\s+([a-z])\b", norm_titulo(titulo))
    return next((g for g in m.groups() if g), "").upper() if m else ""


def partes_simbolo(simbolo):
    return [p for p in re.split(r"[,;\s]+", (simbolo or "").upper()) if p and p not in ("NONE", "N/A", "NA")]


def letras_simbolo(simbolo, letras_emisor=frozenset()):
    """Letras de clase en el símbolo y si hay símbolo base sin clase.

    Sufijo explícito: BRK.B, GEF-B -> B. Sufijo de quinta letra (convención de Nasdaq): DGICA, FCNCA, BATRA -> A,
    solo si esa letra es una de las clases ordinarias que el emisor declara en sus formularios.
    """
    sufijos, base = set(), False
    for parte in partes_simbolo(simbolo):
        m = re.match(r"^[A-Z0-9]+[.\-/]([A-Z])$", parte)
        if m:
            sufijos.add(m.group(1))
        elif len(parte) >= 4 and parte[-1] in letras_emisor:
            sufijos.add(parte[-1])
        else:
            base = True
    return sufijos, base


ORDINARIAS = ("ordinaria", "ADS/ADR", "participación cotizada (LP/trust)")


def categoria_final(fam, letra, letras_emisor, sufijos, base):
    """Categoría para la versión principal: clase cotizada, otra clase o incierta."""
    if fam not in ORDINARIAS:
        return fam
    if len(letras_emisor) <= 1:
        return "ordinaria de la clase cotizada"
    if not letra:
        return "incierta: ordinaria sin clase en emisor con varias clases"
    if letra in sufijos:
        return "ordinaria de la clase cotizada"
    resto = letras_emisor - sufijos
    if base and resto == {letra}:
        return "ordinaria de la clase cotizada"
    if base and len(resto) > 1:
        return "incierta: varias clases sin sufijo en el símbolo (se verifica con precios en F2.2)"
    return "ordinaria de otra clase"


def motivo_h(acciones, precio, ad, fop):
    if fop is None:
        return "sin fecha de operación"
    if not acciones or acciones <= 0:
        return "sin acciones"
    if ad != "A":
        return "línea P con código D"
    if precio is None or precio <= 0:
        return "sin precio"
    return ""


def construir_lineas(F, aceptaciones=None):
    """Lista de líneas P (no derivados y derivados) con trazabilidad y clasificación."""
    aceptaciones = aceptaciones or {}
    # letras de clase ordinaria por emisor, vistas en cualquier línea de no derivados (P u otro código)
    letras_emisor = defaultdict(set)
    simbolos_emisor = defaultdict(set)
    for acc, ls in F.lineas_nd.items():
        s = F.sub.get(acc)
        if not s:
            continue
        c = cik(s["ISSUERCIK"])
        simbolos_emisor[c].add((s.get("ISSUERTRADINGSYMBOL") or "").strip().upper())
        for t in ls:
            if familia(t.get("SECURITY_TITLE"), "ND", s.get("ISSUERNAME", ""), s.get("ISSUERTRADINGSYMBOL", "")) in ORDINARIAS:
                le = letra_clase(t.get("SECURITY_TITLE"))
                if le:
                    letras_emisor[c].add(le)
    lineas = []
    for acc in sorted(set(F.lineas_nd) | set(F.lineas_d)):
        s = F.sub.get(acc)
        if not s:
            continue
        c = cik(s["ISSUERCIK"])
        decl = F.declarantes.get(acc, [])
        titulos = [R.titulo(o.get("RPTOWNER_RELATIONSHIP"), o.get("RPTOWNER_TITLE")) for o in decl]
        califican = [cik(o["RPTOWNERCIK"]) for o, t in zip(decl, titulos) if R.califica(t)]
        sim = (s.get("ISSUERTRADINGSYMBOL") or "").strip().upper()
        sufijos, base = set(), False
        for x in simbolos_emisor[c]:
            a, b = letras_simbolo(x, letras_emisor[c])
            sufijos |= a
            base = base or b
        p_nd = [t for t in F.lineas_nd.get(acc, []) if t.get("TRANS_CODE", "").strip() == "P"]
        fechas_pa = [fecha(t.get("TRANS_DATE")) for t in p_nd if t.get("TRANS_ACQUIRED_DISP_CD", "").strip() == "A"]
        fechas_pa = [d for d in fechas_pa if d]
        for tabla, ls, campo_sk in (("ND", p_nd, "NONDERIV_TRANS_SK"), ("D", F.lineas_d.get(acc, []), "DERIV_TRANS_SK")):
            for pos, t in enumerate(ls, 1):
                acciones, precio = num(t.get("TRANS_SHARES")), num(t.get("TRANS_PRICEPERSHARE"))
                ad = t.get("TRANS_ACQUIRED_DISP_CD", "").strip()
                fop = fecha(t.get("TRANS_DATE"))
                fam = familia(t.get("SECURITY_TITLE"), tabla, s.get("ISSUERNAME", ""), sim)
                le = letra_clase(t.get("SECURITY_TITLE"))
                nat_fn = t.get("NATURE_OF_OWNERSHIP_FN", "").strip()
                nat_txt = t.get("NATURE_OF_OWNERSHIP", "")
                lineas.append({
                    "id_linea": f"{acc}:{tabla}:{t.get(campo_sk, '').strip()}",
                    "accession": acc, "tabla": tabla, "sk": t.get(campo_sk, "").strip(), "posicion": pos,
                    "trimestre": t["_q"], "tipo_formulario": s.get("DOCUMENT_TYPE", ""),
                    "fecha_presentacion": fecha(s.get("FILING_DATE")), "aceptacion_utc": aceptaciones.get(acc, ""),
                    "fecha_original_declarada": fecha(s.get("DATE_OF_ORIG_SUB")),
                    "emisor_cik": c, "emisor_nombre": s.get("ISSUERNAME", ""), "simbolo_declarado": sim,
                    "estado_simbolo": estado_simbolo(sim),
                    "declarantes": ";".join(o.get("RPTOWNERCIK", "").strip() for o in decl),
                    "nombres_declarantes": " | ".join(o.get("RPTOWNERNAME", "") for o in decl),
                    "cargos": " | ".join(titulos), "n_declarantes": len(decl),
                    "declarantes_que_califican": ";".join(str(x) for x in califican),
                    "titulo_valor": t.get("SECURITY_TITLE", ""), "familia": fam, "letra_clase": le,
                    "categoria": categoria_final(fam, le, letras_emisor[c], sufijos, base),
                    "codigo": t.get("TRANS_CODE", "").strip(), "adquirido_dispuesto": ad,
                    "fecha_operacion": fop, "fecha_operacion_min_formulario": min(fechas_pa) if fechas_pa else None,
                    "acciones": acciones, "precio": precio,
                    "importe": (acciones or 0) * (precio or 0),
                    "saldo_tras": num(t.get("SHRS_OWND_FOLWNG_TRANS")),
                    "propiedad": t.get("DIRECT_INDIRECT_OWNERSHIP", "").strip(),
                    "naturaleza": nat_txt, "naturaleza_nota": F.notas.get(acc, {}).get(nat_fn, "") if nat_fn else "",
                    "equity_swap": t.get("EQUITY_SWAP_INVOLVED", "").strip().lower() in ("1", "true", "y"),
                    "motivo_h": motivo_h(acciones, precio, ad, fop),
                })
                if lineas[-1]["equity_swap"]:
                    lineas[-1]["categoria"] = "equity swap"
    return lineas
