"""Deduplicación: vínculos entre líneas, casos A a H, compras económicas y fichas por versión.

Tipos de vínculo (aristas entre líneas):
  C          versión siguiente del mismo hueco (enmienda que repite o corrige la línea)
  C_amb      posible corrección emparejada solo por posición (incierta)
  D          línea idéntica en el mismo formulario, incluido el saldo tras la operación
  D_sin_saldo  idéntica en el mismo formulario pero sin saldo para comprobarlo (incierta)
  D_mismos   idéntica, incluido el saldo, en otro formulario de los mismos declarantes
  B_evidente misma clave económica y mismo saldo en declarantes distintos, con propiedad indirecta en una de ellas
  B_fuerte   misma clave económica en declarantes distintos con evidencia de vínculo (declarantes que se solapan,
             nombre de un declarante en las notas o la naturaleza del otro, o misma dirección de entidades con
             propiedad indirecta)
  B_amb      misma clave económica en declarantes distintos sin evidencia (vínculo incierto)

Versiones:
  v2 sin duplicidades evidentes: C, D, D_mismos, B_evidente; inclusión de líneas del original
  v3 conservadora: v2 + B_fuerte; solo acciones ordinarias de la clase cotizada y sin información insuficiente
  v4 estricta: v3 + B_amb, D_sin_saldo, C_amb
"""
from collections import defaultdict
from datetime import timedelta

from . import reglas_originales as R
from .normalizacion import PALABRAS_VACIAS, norm_texto, norm_titulo

ARISTAS_V2 = frozenset({"C", "D", "D_mismos", "B_evidente"})
ARISTAS_V3 = ARISTAS_V2 | {"B_fuerte"}
ARISTAS_V4 = ARISTAS_V3 | {"B_amb", "D_sin_saldo", "C_amb"}


def incluida_original(l):
    """Inclusión del sistema original: no derivados, código P con A, Form 4 o 4/A."""
    return (l["tabla"] == "ND" and l["codigo"] == "P" and l["adquirido_dispuesto"] == "A"
            and l["tipo_formulario"] in ("4", "4/A"))


def incluida_principal(l):
    return incluida_original(l) and l["categoria"] == "ordinaria de la clase cotizada" and not l["motivo_h"]


def incluida_con_inciertas(l):
    return (incluida_original(l) and not l["motivo_h"]
            and (l["categoria"] == "ordinaria de la clase cotizada" or l["categoria"].startswith("incierta")))


def _variantes_nombre(nombre):
    toks = [t for t in norm_texto(nombre).split() if t not in PALABRAS_VACIAS]
    if len(toks) < 2:
        return set()
    v = {" ".join(toks)}
    if len(toks) in (2, 3) and not R.es_entidad(nombre):  # personas: la SEC escribe "Apellido Nombre Inicial"
        v.add(" ".join(toks[1:] + toks[:1]))
        v.add(" ".join([toks[1], toks[0]]))
    return {x for x in v if len(x) >= 6}


class Vinculos:
    def __init__(self, F, lineas):
        self.F = F
        self.lineas = lineas
        self.por_id = {l["id_linea"]: l for l in lineas}
        self.aristas = []  # (id1, id2, tipo)
        self.texto_form = {}
        self.nombres_form = {}
        self.dir_form = {}
        self._preparar()

    def _preparar(self):
        nat = defaultdict(list)
        for l in self.lineas:
            nat[l["accession"]].append(l["naturaleza"])
        for acc, ns in nat.items():
            notas = " ".join(self.F.notas.get(acc, {}).values())
            self.texto_form[acc] = " " + norm_texto(notas + " " + " ".join(ns)) + " "
            decl = self.F.declarantes.get(acc, [])
            self.nombres_form[acc] = set().union(*[_variantes_nombre(o.get("RPTOWNERNAME", "")) for o in decl]) if decl else set()
            self.dir_form[acc] = {(norm_texto(o.get("RPTOWNER_STREET1")), norm_texto(o.get("RPTOWNER_ZIPCODE"))[:5])
                                  for o in decl if R.es_entidad(o.get("RPTOWNERNAME")) and o.get("RPTOWNER_STREET1")}

    def _decl(self, l):
        return frozenset(x for x in l["declarantes"].split(";") if x)

    def calcular(self):
        A = self.aristas
        # C y C_amb
        for l in self.lineas:
            if l["sustituida_por"]:
                A.append((l["id_linea"], l["sustituida_por"], "C"))
            if l["posible_version_de"]:
                A.append((l["id_linea"], l["posible_version_de"], "C_amb"))
        # D dentro del formulario
        por_form = defaultdict(lambda: defaultdict(list))
        for l in self.lineas:
            k = (l["tabla"], norm_titulo(l["titulo_valor"]), l["fecha_operacion"], l["acciones"], l["precio"],
                 l["adquirido_dispuesto"], l["saldo_tras"], l["propiedad"], norm_texto(l["naturaleza"]))
            por_form[l["accession"]][k].append(l)
        for acc, g in por_form.items():
            for k, ls in g.items():
                for o in ls[1:]:
                    A.append((ls[0]["id_linea"], o["id_linea"], "D" if k[6] is not None else "D_sin_saldo"))
        # entre formularios: misma clave económica
        clave = defaultdict(list)
        for l in self.lineas:
            if l["acciones"] and l["precio"] is not None and l["fecha_operacion"]:
                k = (l["emisor_cik"], l["tabla"], l["fecha_operacion"], l["acciones"], round(l["precio"], 4),
                     self._clase(l))
                clave[k].append(l)
        for k, ls in clave.items():
            if len({l["accession"] for l in ls}) < 2:
                continue
            for i in range(len(ls)):
                for j in range(i + 1, len(ls)):
                    a, b = ls[i], ls[j]
                    if a["accession"] == b["accession"]:
                        continue
                    if a["hueco"] == b["hueco"]:
                        continue  # ya unidas por C
                    t = self._tipo_entre(a, b)
                    if t:
                        A.append((a["id_linea"], b["id_linea"], t))
        return A

    def _clase(self, l):
        if l["categoria"] in ("ordinaria de la clase cotizada",):
            return "ordinaria"
        return (l["familia"], l["letra_clase"])

    def _tipo_entre(self, a, b):
        da, db = self._decl(a), self._decl(b)
        mismo_saldo = a["saldo_tras"] is not None and a["saldo_tras"] == b["saldo_tras"]
        if da == db:
            if mismo_saldo and a["propiedad"] == b["propiedad"] and norm_texto(a["naturaleza"]) == norm_texto(b["naturaleza"]):
                return "D_mismos"
            return "B_amb"
        if mismo_saldo and "I" in (a["propiedad"], b["propiedad"]):
            return "B_evidente"
        if da & db:
            return "B_fuerte"
        ta, tb = self.texto_form[a["accession"]], self.texto_form[b["accession"]]
        if any(f" {n} " in tb for n in self.nombres_form[a["accession"]]) or \
                any(f" {n} " in ta for n in self.nombres_form[b["accession"]]):
            return "B_fuerte"
        if "I" in (a["propiedad"], b["propiedad"]) and self.dir_form[a["accession"]] & self.dir_form[b["accession"]]:
            return "B_fuerte"
        return "B_amb"


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        p = self.p
        p.setdefault(x, x)
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if rb < ra:
                ra, rb = rb, ra
            self.p[rb] = ra


def grupos(lineas, aristas, incluir, tipos):
    """Compra económica (id = menor id de línea del grupo) para cada línea incluida."""
    inc = {l["id_linea"] for l in lineas if incluir(l)}
    uf = UF()
    for i in sorted(inc):
        uf.find(i)
    for a, b, t in aristas:
        if t in tipos and a in inc and b in inc:
            uf.union(a, b)
    return {i: uf.find(i) for i in sorted(inc)}


def mail_de(fecha_pres):
    """Mail cuya ventana contiene esa fecha de presentación (el siguiente día laborable)."""
    d = fecha_pres + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


class Constructor:
    """Fichas (ticker y mail) por versión con las reglas de universo del original y la deduplicación elegida."""

    def __init__(self, F, lineas):
        self.F = F
        self.lineas = lineas
        self.por_id = {l["id_linea"]: l for l in lineas}
        self.form = {}
        for acc in {l["accession"] for l in lineas}:
            s = F.sub[acc]
            notas = F.texto_notas(acc)
            self.form[acc] = {
                "plan": R.plan_10b51(s.get("AFF10B5ONE"), notas), "lieu": R.en_lugar_de(notas),
                "spac": bool(R.SPAC_RE.search(s.get("ISSUERNAME", ""))),
                "fondo": bool(R.CLOSED_FUND_RE.search(s.get("ISSUERNAME", ""))),
            }

    def apto(self, l):
        """Reglas de formulario del original (classify_row) aplicadas a la versión de una línea."""
        f = self.form[l["accession"]]
        if f["plan"] or f["lieu"] or f["spac"] or f["fondo"]:
            return False
        fop = l["fecha_operacion_min_formulario"]
        if fop and (l["fecha_presentacion"] - fop).days > R.MAX_TRADE_AGE_DAYS:
            return False
        if not l["declarantes_que_califican"]:
            return False
        if l["estado_simbolo"] == "sin símbolo":
            return False
        return True

    def fichas(self, grupo_de, primero=R.PRIMER_MAIL, ultimo=R.ULTIMO_MAIL, por_componentes=False):
        miembros = defaultdict(list)
        for i, g in grupo_de.items():
            miembros[g].append(self.por_id[i])
        fichas = {}
        conteo = {}  # compra económica -> (mail, ticker, importe)
        for g, ls in miembros.items():
            aptas = sorted((l for l in ls if self.apto(l)), key=lambda l: (l["fecha_presentacion"], l["id_linea"]))
            if not aptas:
                continue
            t0 = aptas[0]["fecha_presentacion"]
            mail = mail_de(t0)
            if not (primero <= mail <= ultimo):
                continue
            ini, fin = R.ventana(mail)
            conocidas = [l for l in ls if l["fecha_presentacion"] <= fin]
            ult = max(conocidas, key=lambda l: (l["fecha_presentacion"], l["version"], l["id_linea"]))
            valor = (ult["acciones"] or 0) * (ult["precio"] or 0)
            if valor <= 0:
                continue  # sin importe: no suma nada y el original descarta las compras a 0
            tk = aptas[0]["simbolo_declarado"]
            fi = fichas.setdefault((mail, tk), {"mail": mail, "ticker": tk, "total": 0.0, "indiv": defaultdict(float),
                                                "insiders": set(), "compras": [], "componentes": set(),
                                                "indiv_por_compra": [], "detalle": []})
            fi["total"] += valor
            fi["detalle"].append({"compra": g, "valor": valor, "precio": ult["precio"] or 0.0, "emisor_cik": ult["emisor_cik"],
                                  "ultima_presentacion": max(l["fecha_presentacion"] for l in conocidas),
                                  "max_aceptacion_utc": max((l["aceptacion_utc"] or "") for l in conocidas)})
            fi["indiv_por_compra"].append(valor)
            fi["compras"].append(g)
            conteo[g] = (mail, tk, valor)
            forms = {l["accession"] for l in conocidas if self.apto(l)}
            for acc in sorted(forms):
                l0 = next(l for l in conocidas if l["accession"] == acc)
                for o in (x for x in l0["declarantes_que_califican"].split(";") if x):
                    fi["indiv"][(acc, o)] += valor
                    fi["insiders"].add(o)
            fi["componentes"].add(frozenset(x for l in conocidas for x in l["declarantes"].split(";") if x))
        out = {}
        for k, fi in fichas.items():
            # el original compara importes redondeados al dólar (f"{val:,.0f}" y parse_money)
            pasa = (round(max(fi["indiv"].values(), default=0)) >= R.MIN_INSIDER_VALUE
                    or sum(round(v) for v in fi["indiv_por_compra"]) >= R.MIN_CLUSTER_VALUE)
            # insiders estrictos: componentes de declarantes unidos por compras compartidas
            uf = UF()
            for comp in fi["componentes"]:
                comp = sorted(comp)
                for x in comp:
                    uf.find(x)
                for x in comp[1:]:
                    uf.union(comp[0], x)
            n_comp = len({uf.find(o) for o in fi["insiders"]})
            out[k] = {"mail": fi["mail"], "ticker": fi["ticker"], "importe": fi["total"], "pasa": pasa,
                      "insiders": len(fi["insiders"]), "insiders_componentes": n_comp,
                      "max_individual": max(fi["indiv"].values(), default=0), "compras": fi["compras"],
                      "detalle": fi["detalle"]}
        return out, conteo
