"""Enmiendas (4/A, 5/A) resueltas línea a línea y campo a campo, sin suponer que sustituyen el formulario entero.

Cada línea pertenece a un "hueco" (slot): la línea original y las versiones que la repiten o corrigen en enmiendas
posteriores. Una versión está vigente desde la presentación de su formulario hasta la presentación de la versión
siguiente. Las líneas del original que una enmienda no repite siguen vigentes. Las líneas nuevas de una enmienda
abren un hueco propio con la fecha de la enmienda.
"""
from collections import defaultdict

from .datos_sec import cik, fecha
from .normalizacion import norm_texto, norm_titulo

CAMPOS = ("titulo_valor", "fecha_operacion", "acciones", "precio", "saldo_tras", "propiedad", "naturaleza",
          "adquirido_dispuesto", "codigo")


def _clave_exacta(l):
    return (l["tabla"], norm_titulo(l["titulo_valor"]), l["fecha_operacion"], l["acciones"], l["precio"],
            l["saldo_tras"], l["propiedad"], norm_texto(l["naturaleza"]), l["adquirido_dispuesto"])


def _emparejar(nuevas, vigentes):
    """Empareja líneas de la enmienda con las versiones vigentes del original. Devuelve {id nueva: (id vigente, tipo)}."""
    libres = list(vigentes)
    res = {}
    pasos = (
        ("repetida sin cambios", _clave_exacta),
        ("modificada", lambda l: (l["tabla"], l["fecha_operacion"], l["propiedad"], norm_texto(l["naturaleza"]),
                                  l["familia"], l["acciones"])),
        ("modificada", lambda l: (l["tabla"], l["fecha_operacion"], l["propiedad"], norm_texto(l["naturaleza"]),
                                  l["familia"], l["precio"])),
        ("modificada", lambda l: (l["tabla"], l["fecha_operacion"], l["familia"], l["propiedad"])),
        ("posible corrección por posición (incierta)", lambda l: (l["tabla"], l["familia"], l["posicion"])),
    )
    for i, (tipo, f) in enumerate(pasos):
        idx = defaultdict(list)
        for v in libres:
            idx[f(v)].append(v)
        for n in nuevas:
            if n["id_linea"] in res:
                continue
            c = idx.get(f(n), [])
            # los pasos aproximados solo emparejan si el candidato es único
            if c and (i == 0 or len(c) == 1):
                v = c.pop(0)
                res[n["id_linea"]] = (v["id_linea"], tipo)
                libres = [x for x in libres if x["id_linea"] != v["id_linea"]]
    return res


def resolver(F, lineas):
    """Añade a cada línea los campos de enmienda y devuelve un resumen por formulario enmendado."""
    por_id = {l["id_linea"]: l for l in lineas}
    por_acc = defaultdict(list)
    for l in lineas:
        por_acc[l["accession"]].append(l)
        l.update({"hueco": l["id_linea"], "version": 1, "estado_enmienda": "sin enmienda", "campos_modificados": "",
                  "sustituida_por": "", "vigente_desde": l["fecha_presentacion"], "vigente_hasta": None,
                  "enmienda_de": "", "enmiendas_que_no_la_repiten": "", "posible_version_de": ""})
    # originales posibles: mismo emisor, declarante común y fecha de presentación = fecha original declarada
    idx = defaultdict(list)
    for a, r in F.indice.items():
        if r["DOCUMENT_TYPE"] in ("4", "5"):
            idx[(cik(r["ISSUERCIK"]), fecha(r["FILING_DATE"]))].append(a)
    enmiendas = [a for a, s in F.sub.items() if s.get("DOCUMENT_TYPE", "").endswith("/A")]
    enmiendas.sort(key=lambda a: (fecha(F.sub[a]["FILING_DATE"]), a))
    vigentes_de = {}   # accession original -> {hueco: id de la versión vigente}
    resumen = []
    for a in enmiendas:
        s = F.sub[a]
        cands = sorted(o for o in idx.get((cik(s["ISSUERCIK"]), fecha(s.get("DATE_OF_ORIG_SUB"))), [])
                       if F.declarantes_indice[o] & F.declarantes_indice[a] and o != a)
        nuevas = por_acc.get(a, [])
        estado, original, emp = "", "", {}
        if not cands:
            estado = "enmienda sin original localizado"
        else:
            con_p = [o for o in cands if o in por_acc]
            mejores = []
            for o in con_p:
                vig = vigentes_de.setdefault(o, {l["hueco"]: l["id_linea"] for l in por_acc[o]})
                e = _emparejar(nuevas, [por_id[i] for i in vig.values()])
                if e:
                    mejores.append((o, e))
            if len(mejores) == 1:
                original, emp = mejores[0]
                estado = "original único" if len(cands) == 1 else "original elegido entre varios por sus líneas"
            elif len(mejores) > 1:
                estado = "enmienda con varios originales posibles"
            elif con_p:
                original = con_p[0] if len(con_p) == 1 else ""
                estado = ("original sin líneas comparables" if len(con_p) == 1
                          else "enmienda con varios originales posibles")
            else:
                original = cands[0] if len(cands) == 1 else ""
                estado = "el original no tenía compras P" if len(cands) == 1 else "enmienda con varios originales posibles"
        fa = fecha(s["FILING_DATE"])
        repetidas = modificadas = 0
        for n in nuevas:
            n["enmienda_de"] = original
            if n["id_linea"] in emp and "incierta" in emp[n["id_linea"]][1]:
                # emparejamiento solo por posición: no se sustituye nada; queda como vínculo incierto
                n["estado_enmienda"] = emp[n["id_linea"]][1]
                n["posible_version_de"] = emp[n["id_linea"]][0]
            elif n["id_linea"] in emp:
                vid, tipo = emp[n["id_linea"]]
                v = por_id[vid]
                n["hueco"], n["version"] = v["hueco"], v["version"] + 1
                n["estado_enmienda"] = tipo
                n["campos_modificados"] = ";".join(c for c in CAMPOS if v[c] != n[c])
                v["sustituida_por"], v["vigente_hasta"] = n["id_linea"], fa
                if v["estado_enmienda"] == "sin enmienda":
                    v["estado_enmienda"] = "original sustituido por enmienda"
                vigentes_de[original][v["hueco"]] = n["id_linea"]
                repetidas += tipo == "repetida sin cambios"
                modificadas += tipo == "modificada"
            else:
                n["estado_enmienda"] = {"enmienda sin original localizado": "enmienda sin original localizado",
                                        "enmienda con varios originales posibles": "enmienda con varios originales posibles",
                                        "el original no tenía compras P": "nueva (el original no tenía compras P)",
                                        }.get(estado, "nueva en la enmienda")
                if original and estado in ("original único", "original elegido entre varios por sus líneas",
                                           "original sin líneas comparables"):
                    vigentes_de.setdefault(original, {})[n["hueco"]] = n["id_linea"]
        if original and original in vigentes_de and emp:
            usados = {por_id[v]["hueco"] for v, t in emp.values() if "incierta" not in t}
            for h, vid in vigentes_de[original].items():
                v = por_id[vid]
                if h not in usados and v["accession"] != a:
                    v["enmiendas_que_no_la_repiten"] = ";".join(x for x in (v["enmiendas_que_no_la_repiten"], a) if x)
        resumen.append({"accession_enmienda": a, "tipo": s.get("DOCUMENT_TYPE", ""), "emisor_cik": cik(s["ISSUERCIK"]),
                        "fecha_presentacion": fa, "fecha_original_declarada": fecha(s.get("DATE_OF_ORIG_SUB")),
                        "originales_posibles": ";".join(cands), "original_usado": original, "estado": estado,
                        "lineas_P_enmienda": len(nuevas), "repetidas_sin_cambios": repetidas,
                        "modificadas": modificadas, "nuevas": len(nuevas) - repetidas - modificadas})
    return resumen
