"""F2.1: capa de líneas clasificadas, enmiendas, vínculos, cuatro versiones de deduplicación e impacto.

Solo lee: auditoria/datos_fase1 (S0001, S0002) y backtest/out (candidatas.json, puntuadas.json; solo para comparar)
y auditoria/runs/E0001_original/operaciones.csv. Escribe en auditoria/fase2/f21/. No ejecuta ningún backtest.
Uso: python3 -I auditoria/scripts/fase2/f21_dedup.py
"""
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))

from motor import VERSION  # noqa: E402
from motor import deduplicacion as D  # noqa: E402
from motor import enmiendas as E  # noqa: E402
from motor import normalizacion as N  # noqa: E402
from motor import reglas_originales as R  # noqa: E402
from motor.datos_sec import FormulariosSEC, aceptaciones_edgar  # noqa: E402
from motor.original_v1 import fichas_originales  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

OUT = PER.salida("f21")
ORIG = REPO / "backtest" / "out"
INI_VENTANA = PER.P["ini_ventana"]   # primer día de presentación que leía el original (primer mail - 7 días)
FIN_VENTANA = PER.ULTIMO_MAIL
COMPARA = PER.P["compara_con_original"]   # solo en desarrollo hay original (candidatas, puntuadas, E0001) con que comparar


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(round(v, 6)) if v != int(v) or abs(v) >= 1e15 else str(int(v))
    if isinstance(v, (set, frozenset, list, tuple)):
        return ";".join(sorted(str(x) for x in v))
    return str(v)


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / nombre
    if nombre.endswith(".gz"):
        with open(p, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            t = io.TextIOWrapper(gz, encoding="utf-8", newline="")
            w = csv.writer(t)
            w.writerow(campos)
            for f in filas:
                w.writerow([fmt(f.get(c)) for c in campos])
            t.flush()
            t.detach()
    else:
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(campos)
            for f in filas:
                w.writerow([fmt(f.get(c)) for c in campos])


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


CONFIGS = [  # (nombre, inclusión, aristas, descripción)
    ("L0", D.incluida_original, frozenset(), "líneas del original sin deduplicar (cada línea, una compra)"),
    ("L1", D.incluida_original, frozenset({"C"}), "+ enmiendas resueltas línea a línea (caso C)"),
    ("L2", D.incluida_original, frozenset({"C", "D", "D_mismos"}), "+ repetidas en el mismo formulario o en otro de los mismos declarantes (caso D)"),
    ("v2", D.incluida_original, D.ARISTAS_V2, "+ cadenas evidentes: mismo saldo y propiedad indirecta (caso B evidente) = versión 2"),
    ("L4", D.incluida_original, D.ARISTAS_V3, "+ cadenas con evidencia de vínculo (caso B fuerte)"),
    ("L5", lambda l: D.incluida_original(l) and l["categoria"] == "ordinaria de la clase cotizada", D.ARISTAS_V3,
     "+ solo acciones ordinarias de la clase cotizada (caso G)"),
    ("v3", D.incluida_principal, D.ARISTAS_V3, "+ fuera las líneas sin información suficiente (caso H) = versión 3"),
    ("v4", D.incluida_principal, D.ARISTAS_V4, "+ vínculos inciertos agrupados (B, D y C inciertos) = versión 4"),
    ("v3_inciertas", D.incluida_con_inciertas, D.ARISTAS_V3, "sensibilidad: versión 3 con las clases inciertas"),
]


def casos(l, tipos_de):
    c = []
    if l["motivo_h"]:
        c.append("H")
    if l["categoria"] != "ordinaria de la clase cotizada":
        c.append("G incierto" if l["categoria"].startswith("incierta") else "G")
    if l["estado_enmienda"] in ("original sustituido por enmienda", "modificada", "repetida sin cambios"):
        c.append("C")
    elif l["estado_enmienda"] in ("posible corrección por posición (incierta)", "enmienda con varios originales posibles",
                                  "enmienda sin original localizado"):
        c.append("C incierto")
    t = tipos_de.get(l["id_linea"], set())
    if t & {"D", "D_mismos"}:
        c.append("D")
    elif "D_sin_saldo" in t:
        c.append("D incierto")
    if t & {"B_evidente", "B_fuerte"}:
        c.append("B")
    elif "B_amb" in t:
        c.append("B incierto")
    if l["n_declarantes"] > 1:
        c.append("E")
    if l.get("_f"):
        c.append("F")
    if not c:
        c.append("A")
    return c


PRIORIDAD = ["H", "G", "G incierto", "C", "C incierto", "D", "D incierto", "B", "B incierto", "E", "F", "A"]


def log(*a):
    import time
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def main():
    log("inicio")
    F = FormulariosSEC()
    v1 = fichas_originales(F, PER.PRIMER_MAIL, PER.ULTIMO_MAIL)
    lineas = N.construir_lineas(F, aceptaciones_edgar(PER.SOL["presentaciones"]))
    res_enm = E.resolver(F, lineas)
    V = D.Vinculos(F, lineas)
    aristas = V.calcular()
    tipos_de = defaultdict(set)
    for a, b, t in aristas:
        tipos_de[a].add(t)
        tipos_de[b].add(t)
    # caso F: mismo conjunto de declarantes, emisor y fecha, con otras líneas P-A distintas no unidas por C ni D
    por_dia = defaultdict(list)
    for l in lineas:
        if D.incluida_original(l):
            por_dia[(l["emisor_cik"], l["declarantes"], l["fecha_operacion"])].append(l)
    for ls in por_dia.values():
        if len({(l["acciones"], l["precio"], l["saldo_tras"]) for l in ls}) > 1 and len({l["hueco"] for l in ls}) > 1:
            for l in ls:
                l["_f"] = True
    for l in lineas:
        cs = casos(l, tipos_de)
        l["casos"] = ";".join(cs)
        l["caso_principal"] = min(cs, key=PRIORIDAD.index)
        l["incluida_v1"] = D.incluida_original(l)

    log("líneas, enmiendas y vínculos listos")
    C = D.Constructor(F, lineas)
    por_id = {l["id_linea"]: l for l in lineas}
    resumen, grupos_de, fichas_de = [], {}, {}
    for nombre, inc, tipos, desc in CONFIGS:
        g = D.grupos(lineas, aristas, inc, tipos)
        grupos_de[nombre] = g
        fichas, conteo = C.fichas(g, PER.PRIMER_MAIL, PER.ULTIMO_MAIL)
        log("versión", nombre)
        fichas_de[nombre] = fichas
        miembros = defaultdict(list)
        for i, x in g.items():
            miembros[x].append(por_id[i])
        def valor(ls):
            u = max(ls, key=lambda l: (l["fecha_presentacion"], l["version"], l["id_linea"]))
            return (u["acciones"] or 0) * (u["precio"] or 0)
        ven = {x: ls for x, ls in miembros.items()
               if INI_VENTANA <= min(l["fecha_presentacion"] for l in ls) <= FIN_VENTANA}
        ins_ven = {o for ls in ven.values() for l in ls for o in l["declarantes_que_califican"].split(";") if o}
        pasan = [f for f in fichas.values() if f["pasa"]]
        resumen.append({
            "version": nombre, "descripcion": desc, "lineas_incluidas": len(g),
            "compras_economicas_universo": len(miembros), "importe_universo_usd": sum(valor(ls) for ls in miembros.values()),
            "compras_economicas_ventana": len(ven), "importe_ventana_usd": sum(valor(ls) for ls in ven.values()),
            "importe_ventana_sin_inverosimiles_usd": sum(v for v in (valor(ls) for ls in ven.values()) if v < 1e9),
            "compras_ventana_importe_inverosimil": sum(1 for ls in ven.values() if valor(ls) >= 1e9),
            "insiders_que_califican_ventana": len(ins_ven),
            "fichas_con_compras": len(fichas), "fichas_que_pasan_umbral": len(pasan),
            "importe_en_fichas_que_pasan_usd": sum(f["importe"] for f in pasan),
            "insiders_en_fichas_que_pasan": sum(f["insiders"] for f in pasan),
            "insiders_componentes_en_fichas_que_pasan": sum(f["insiders_componentes"] for f in pasan),
            "compras_economicas_en_fichas_que_pasan": sum(len(f["compras"]) for f in pasan),
            "mediana_importe_ficha_usd": sorted(f["importe"] for f in pasan)[len(pasan) // 2] if pasan else 0,
            "importe_en_fichas_que_pasan_sin_inverosimiles_usd": sum(f["importe"] for f in pasan if f["importe"] < 1e9),
            "fichas_con_importe_inverosimil": sum(1 for f in pasan if f["importe"] >= 1e9),
        })
        for i, x in g.items():
            por_id[i][f"compra_{nombre}"] = x

    # versión 1 (original reproducido)
    f1 = {(date.fromisoformat(f["mail_date"]), f["ticker"]): f for f in v1["fichas"]}
    resumen.insert(0, {
        "version": "v1", "descripcion": "original reproducido desde la SEC (filas por formulario y declarante, dedupe_rows original)",
        "lineas_incluidas": sum(1 for l in lineas if l["incluida_v1"]), "compras_economicas_universo": len(v1["filas"]),
        "importe_universo_usd": sum(R.importe_entero(r["Value"]) for r in v1["filas"]),
        "compras_economicas_ventana": len(v1["filas_ventana"]),
        "importe_ventana_usd": sum(R.importe_entero(r["Value"]) for r in v1["filas_ventana"]),
        "importe_ventana_sin_inverosimiles_usd": sum(v for v in (R.importe_entero(r["Value"]) for r in v1["filas_ventana"]) if v < 1e9),
        "compras_ventana_importe_inverosimil": sum(1 for r in v1["filas_ventana"] if R.importe_entero(r["Value"]) >= 1e9),
        "insiders_que_califican_ventana": len({r["_owner_cik"] for r in v1["filas_ventana"] if R.califica(r["Title"])}),
        "fichas_con_compras": len(f1) + sum(1 for d in v1["descartes"] if d[2] == "INSUFFICIENT_PURCHASE_AMOUNT"),
        "fichas_que_pasan_umbral": len(f1), "importe_en_fichas_que_pasan_usd": sum(f["total_value"] for f in f1.values()),
        "insiders_en_fichas_que_pasan": sum(len(f["insiders"]) for f in f1.values()),
        "insiders_componentes_en_fichas_que_pasan": "",
        "compras_economicas_en_fichas_que_pasan": sum(len(f["insiders"]) for f in f1.values()),
        "mediana_importe_ficha_usd": sorted(f["total_value"] for f in f1.values())[len(f1) // 2],
        "importe_en_fichas_que_pasan_sin_inverosimiles_usd": sum(f["total_value"] for f in f1.values() if f["total_value"] < 1e9),
        "fichas_con_importe_inverosimil": sum(1 for f in f1.values() if f["total_value"] >= 1e9),
    })
    campos_res = list(resumen[1].keys())
    escribir("resumen_versiones.csv", resumen, campos_res)
    pasos = [r for r in resumen if r["version"] in ("L0", "L1", "L2", "v2", "L4", "L5", "v3", "v4")]
    imp = []
    for a, b in zip(pasos, pasos[1:]):
        imp.append({"paso": f"{a['version']} -> {b['version']}", "descripcion": b["descripcion"],
                    **{f"delta_{k}": b[k] - a[k] for k in ("lineas_incluidas", "compras_economicas_ventana",
                                                          "importe_ventana_sin_inverosimiles_usd",
                                                          "insiders_que_califican_ventana", "fichas_que_pasan_umbral",
                                                          "importe_en_fichas_que_pasan_sin_inverosimiles_usd",
                                                          "insiders_en_fichas_que_pasan",
                                                          "compras_economicas_en_fichas_que_pasan")}})
    escribir("impacto_por_paso.csv", imp, list(imp[0].keys()))

    # fichas por versión frente al original
    estado_orig = {}
    e0001 = set()
    if COMPARA:
        for p in json.loads((ORIG / "puntuadas.json").read_text()):
            estado_orig[(date.fromisoformat(p["mail_date"]), p["ticker"])] = p["status"].split(":")[0].strip()
        with open(REPO / "auditoria" / "runs" / "E0001_original" / "operaciones.csv") as fh:
            for r in csv.DictReader(fh):
                e0001.add((date.fromisoformat(r["mail"]), r["ticker"]))
    claves = set(f1)
    nombres = [c[0] for c in CONFIGS]
    for n in nombres:
        claves |= {k for k, f in fichas_de[n].items() if f["pasa"]}
    perdidas_e_claves = set()
    filas_f, cambios = [], {}
    for k in sorted(claves):
        fila = {"mail": k[0], "ticker": k[1], "estado_original": estado_orig.get(k, "no estaba en el original"),
                "operada_en_E0001": k in e0001,
                "pasa_v1": k in f1, "importe_v1": f1[k]["total_value"] if k in f1 else "",
                "insiders_v1": len(f1[k]["insiders"]) if k in f1 else ""}
        for n in nombres:
            f = fichas_de[n].get(k)
            fila[f"pasa_{n}"] = bool(f and f["pasa"])
            fila[f"importe_{n}"] = f["importe"] if f else 0
            fila[f"insiders_{n}"] = (f["insiders_componentes"] if n == "v4" else f["insiders"]) if f else 0
        orden = ["L0", "L1", "L2", "v2", "L4", "L5", "v3", "v4"]
        if fila["pasa_v1"]:
            fila["primer_paso_en_que_deja_de_pasar"] = next((n for n in orden if not fila[f"pasa_{n}"]), "")
        else:
            fila["primer_paso_en_que_deja_de_pasar"] = ""
        filas_f.append(fila)
    titulo_de = {(r["SEC Link"], r["Insider Name"]): r["Title"] for r in v1["filas"]}
    perdidas_e = []
    for d0, r, m in v1["descartes"]:
        if m != "NON_QUALIFYING_INSIDER" or not isinstance(r, dict) or "_grupo_original" not in r:
            continue
        if any(R.califica(titulo_de.get(x, "")) for x in r["_grupo_original"]):
            perdidas_e.append({"mail": d0, "ticker": r["Ticker"], "accession": r["SEC Link"], "fila_conservada": r["Insider Name"],
                               "cargo_conservado": r["Title"], "importe": R.importe_entero(r["Value"]),
                               "declarantes_que_calificaban": [x[1] for x in r["_grupo_original"] if R.califica(titulo_de.get(x, ""))]})
    # generalización: filas de directivos o consejeros que dedupe_rows quitó y cuya compra no sobrevivió en su mail
    fila_de = {(x["SEC Link"], x["Insider Name"]): x for x in v1["filas"]}
    desplazadas = set()
    for r in v1["filas_ventana"]:
        if "_grupo_original" not in r:
            continue
        mail_k = D.mail_de(date.fromisoformat(r["Filing Date"]))
        for clave_q in r["_grupo_original"][1:]:
            q = fila_de.get(clave_q)
            if not q or not R.califica(q["Title"]):
                continue
            mail_q = D.mail_de(date.fromisoformat(q["Filing Date"]))
            if q["Insider Name"] == r["Insider Name"]:
                if mail_q != mail_k:  # mismo declarante: el original contó la compra en la fecha del otro formulario
                    desplazadas.add((mail_q, q["Ticker"]))
                continue
            if R.califica(r["Title"]):
                if mail_q != mail_k:  # la fila conservada califica pero está en otro mail
                    desplazadas.add((mail_q, q["Ticker"]))
                continue
            if True:  # la fila conservada no califica: la compra del insider se pierde
                perdidas_e.append({"mail": mail_q, "ticker": q["Ticker"], "accession": q["SEC Link"],
                                   "fila_conservada": f'{r["Insider Name"]} ({r["SEC Link"]}, mail {mail_k})',
                                   "cargo_conservado": r["Title"], "importe": R.importe_entero(q["Value"]),
                                   "declarantes_que_calificaban": [q["Insider Name"]]})
    perdidas_e_claves = {(e["mail"], e["ticker"]) for e in perdidas_e}
    lineas_de_compra = {n: defaultdict(list) for n in nombres}
    for n in nombres:
        for i, x in grupos_de[n].items():
            lineas_de_compra[n][x].append(por_id[i])
    pasos_causa = {"L1": "caso C: la enmienda no es una compra nueva", "L2": "caso D: repetida", "v2": "caso B evidente",
                   "L4": "caso B con evidencia", "L5": "caso G: otra clase o clase incierta", "v3": "caso H",
                   "v4": "vínculos inciertos (B, D o C)"}
    for fila in filas_f:
        fila["contiene_compra_perdida_por_caso_E"] = (fila["mail"], fila["ticker"]) in perdidas_e_claves
        for n in ("v2", "v3", "v4"):
            a, b = fila["pasa_v1"], fila[f"pasa_{n}"]
            causa = ""
            if a and not b:
                causa = pasos_causa.get(fila["primer_paso_en_que_deja_de_pasar"], "sin clasificar")
            elif b and not a:
                f = fichas_de[n][(fila["mail"], fila["ticker"])]
                ls = [l for g in f["compras"] for l in lineas_de_compra[n][g]]
                if (fila["mail"], fila["ticker"]) in desplazadas or any(
                        l["estado_enmienda"] == "original sustituido por enmienda" for l in ls):
                    causa = "caso C o D: la compra se cuenta en su primera publicación (el original la contó en la del otro formulario)"
                elif fila["contiene_compra_perdida_por_caso_E"]:
                    causa = "caso E: el original quitó la fila del insider al deduplicar"
                else:
                    causa = "sin clasificar"
            fila[f"causa_cambio_{n}"] = causa
    escribir("fichas_por_version.csv.gz", filas_f, list(filas_f[0].keys()))
    # impacto sobre los clusters (fichas con varios insiders que califican)
    filas_cl = []
    def tramo(n_ins):
        return "1" if n_ins <= 1 else "2" if n_ins == 2 else "3 o más"
    base_cl = {k: len({i["name"] for i in g["insiders"]}) for k, g in f1.items()}
    solo_cluster_v1 = sum(1 for g in f1.values() if max(i["value"] for i in g["insiders"]) < R.MIN_INSIDER_VALUE)
    for n in ["v1"] + nombres:
        if n == "v1":
            ins = base_cl
            solo = solo_cluster_v1
        else:
            pas = {k: f for k, f in fichas_de[n].items() if f["pasa"]}
            ins = {k: (f["insiders_componentes"] if n == "v4" else f["insiders"]) for k, f in pas.items()}
            solo = sum(1 for f in pas.values() if round(f["max_individual"]) < R.MIN_INSIDER_VALUE)
        c = Counter(tramo(x) for x in ins.values())
        fila = {"version": n, "fichas_que_pasan": len(ins), "con_1_insider": c["1"], "con_2_insiders": c["2"],
                "con_3_o_mas_insiders": c["3 o más"], "clusters_2_o_mas": c["2"] + c["3 o más"],
                "pasan_solo_por_regla_de_cluster_250k": solo}
        if n != "v1":
            comunes = [k for k in ins if k in base_cl]
            fila["cluster_en_v1_y_un_insider_aqui"] = sum(1 for k in comunes if base_cl[k] >= 2 and ins[k] < 2)
            fila["un_insider_en_v1_y_cluster_aqui"] = sum(1 for k in comunes if base_cl[k] < 2 and ins[k] >= 2)
            fila["clusters_v1_que_dejan_de_pasar"] = sum(1 for k, x in base_cl.items() if x >= 2 and k not in ins)
            fila["clusters_nuevos_que_no_pasaban_en_v1"] = sum(1 for k, x in ins.items() if x >= 2 and k not in base_cl)
        filas_cl.append(fila)
    escribir("impacto_clusters.csv", filas_cl, list(filas_cl[-1].keys()))
    for n in ("v2", "v3", "v4", "v3_inciertas"):
        c = Counter()
        for f in filas_f:
            a, b = f["pasa_v1"], f[f"pasa_{n}"]
            if not a and not b:
                continue
            est = "pasan en ambas" if a and b else "dejan de pasar" if a else "nuevas que pasan"
            c[est] += 1
            if a != b and n in ("v2", "v3", "v4"):
                c[f"{est} | causa: {f[f'causa_cambio_{n}']}"] += 1
            c[f"{est} | {f['estado_original'] if a else 'nueva'}"] += 1
            if a and f["operada_en_E0001"]:
                c[f"operadas E0001: {est}"] += 1
            if a and b and abs(f[f"importe_{n}"] - f["importe_v1"]) > 0.5:
                c["pasan en ambas con importe distinto"] += 1
            if a and b and f[f"insiders_{n}"] != f["insiders_v1"]:
                c["pasan en ambas con distinto número de insiders"] += 1
        cambios[n] = dict(sorted(c.items()))

    # compras originales (16.380) frente a cada versión
    lineas_acc = defaultdict(list)
    for l in lineas:
        if l["incluida_v1"]:
            lineas_acc[l["accession"]].append(l)
    filas_c = []
    for (mail, tk), f in sorted(f1.items()):
        for i in f["insiders"]:
            ls = lineas_acc[i["sec_link"]]
            fila = {"mail": mail, "ticker": tk, "accession": i["sec_link"], "insider": i["name"], "importe_original": i["value"],
                    "n_lineas": len(ls), "casos": ";".join(sorted({c for l in ls for c in l["casos"].split(";")})),
                    "estado_enmienda": ";".join(sorted({l["estado_enmienda"] for l in ls}))}
            for n in ("v2", "v3", "v4"):
                gs = {l.get(f"compra_{n}") for l in ls if l.get(f"compra_{n}")}
                fv = fichas_de[n].get((mail, tk))
                aqui = gs & set(fv["compras"]) if fv else set()
                fila[f"compras_{n}"] = len(gs)
                fila[f"compras_contadas_en_esta_ficha_{n}"] = len(aqui)
                fila[f"lineas_excluidas_{n}"] = sum(1 for l in ls if not l.get(f"compra_{n}"))
                fila[f"ficha_pasa_{n}"] = bool(fv and fv["pasa"])
            filas_c.append(fila)
    escribir("compras_originales_por_version.csv.gz", filas_c, list(filas_c[0].keys()))

    log("escribiendo capa de líneas")
    # capa de líneas y vínculos
    campos_l = ["id_linea", "accession", "tabla", "sk", "posicion", "trimestre", "tipo_formulario", "fecha_presentacion",
                "aceptacion_utc", "fecha_original_declarada", "emisor_cik", "emisor_nombre", "simbolo_declarado",
                "estado_simbolo", "declarantes", "nombres_declarantes", "cargos", "n_declarantes",
                "declarantes_que_califican", "titulo_valor", "familia", "letra_clase", "categoria", "codigo",
                "adquirido_dispuesto", "fecha_operacion", "acciones", "precio", "importe", "saldo_tras", "propiedad",
                "naturaleza", "naturaleza_nota", "equity_swap", "motivo_h", "hueco", "version", "estado_enmienda",
                "campos_modificados", "sustituida_por", "vigente_desde", "vigente_hasta", "enmienda_de",
                "enmiendas_que_no_la_repiten", "posible_version_de", "casos", "caso_principal", "incluida_v1",
                "compra_v2", "compra_v3", "compra_v4", "compra_v3_inciertas"]
    escribir("lineas_P_clasificadas.csv.gz", sorted(lineas, key=lambda l: l["id_linea"]), campos_l)
    escribir("vinculos.csv.gz", [{"linea_1": a, "linea_2": b, "tipo": t} for a, b, t in sorted(aristas)],
             ["linea_1", "linea_2", "tipo"])
    escribir("enmiendas_resueltas.csv", sorted(res_enm, key=lambda r: r["accession_enmienda"]), list(res_enm[0].keys()))
    for n in ("v2", "v3", "v4", "v3_inciertas"):
        miembros = defaultdict(list)
        for i, x in grupos_de[n].items():
            miembros[x].append(por_id[i])
        tipos_grupo = defaultdict(set)
        permitidos = {c[0]: c[2] for c in CONFIGS}[n]
        gd = grupos_de[n]
        for a, b, t in aristas:
            if t in permitidos and a in gd and b in gd and gd[a] == gd[b]:
                tipos_grupo[gd[a]].add(t)
        filas_g = []
        for x in sorted(miembros):
            ls = miembros[x]
            u = max(ls, key=lambda l: (l["fecha_presentacion"], l["version"], l["id_linea"]))
            filas_g.append({"compra_economica": x, "n_lineas": len(ls), "lineas": [l["id_linea"] for l in ls],
                            "accessions": {l["accession"] for l in ls}, "emisor_cik": u["emisor_cik"],
                            "simbolo": u["simbolo_declarado"], "fecha_operacion": u["fecha_operacion"],
                            "acciones": u["acciones"], "precio": u["precio"],
                            "importe_usd": (u["acciones"] or 0) * (u["precio"] or 0),
                            "primera_presentacion": min(l["fecha_presentacion"] for l in ls),
                            "linea_vigente_final": u["id_linea"], "motivos_agrupacion": tipos_grupo.get(x, set()),
                            "declarantes": {o for l in ls for o in l["declarantes"].split(";") if o},
                            "declarantes_que_califican": {o for l in ls for o in l["declarantes_que_califican"].split(";") if o}})
        escribir(f"compras_economicas_{n}.csv.gz", filas_g, list(filas_g[0].keys()))
    en_ventana = {id(x) for x in v1["filas_ventana"]}
    escribir("compras_v1_original.csv.gz",
             [{"accession": r["SEC Link"], "declarante": r["Insider Name"], "declarante_cik": r["_owner_cik"],
               "cargo": r["Title"], "ticker": r["Ticker"], "fecha_presentacion": r["Filing Date"],
               "fecha_operacion": r["Trade Date"], "precio": r["Price"], "acciones": r["Qty"], "saldo": r["Owned"],
               "importe": r["Value"], "en_ventana_y_tras_dedupe_original": id(r) in en_ventana}
              for r in v1["filas"]],
             ["accession", "declarante", "declarante_cik", "cargo", "ticker", "fecha_presentacion", "fecha_operacion",
              "precio", "acciones", "saldo", "importe", "en_ventana_y_tras_dedupe_original"])

    # comprobación con las compras originales y caso E del original
    cand = json.loads((ORIG / "candidatas.json").read_text()) if COMPARA else []
    A_ = {(g["mail_date"], g["ticker"]): sorted((i["sec_link"], i["name"], i["value"]) for i in g["insiders"]) for g in cand}
    B_ = {(f["mail_date"], f["ticker"]): sorted((i["sec_link"], i["name"], i["value"]) for i in f["insiders"]) for f in v1["fichas"]}
    escribir("caso_E_compras_perdidas_por_el_original.csv", perdidas_e,
             ["mail", "ticker", "accession", "fila_conservada", "cargo_conservado", "importe", "declarantes_que_calificaban"])

    resumen_json = {
        "version_motor": VERSION, "origen_formularios": "S0001", "lineas_P": len(lineas),
        **({} if COMPARA else {"periodo": PER.NOMBRE}),
        "lineas_por_tabla": dict(Counter(l["tabla"] for l in lineas)),
        "lineas_por_tipo_formulario": dict(sorted(Counter(l["tipo_formulario"] for l in lineas).items())),
        "categorias_no_derivados": dict(Counter(l["categoria"] for l in lineas if l["tabla"] == "ND").most_common()),
        "categorias_incluidas_original": dict(Counter(l["categoria"] for l in lineas if l["incluida_v1"]).most_common()),
        "propiedad_incluidas_original": dict(Counter(l["propiedad"] or "(sin dato)" for l in lineas if l["incluida_v1"])),
        "motivo_h": dict(Counter(l["motivo_h"] or "(ninguno)" for l in lineas).most_common()),
        "caso_principal": dict(Counter(l["caso_principal"] for l in lineas).most_common()),
        "caso_principal_incluidas_original": dict(Counter(l["caso_principal"] for l in lineas if l["incluida_v1"]).most_common()),
        "casos_presentes_incluidas_original": dict(Counter(c for l in lineas if l["incluida_v1"] for c in l["casos"].split(";")).most_common()),
        "enmiendas_por_estado": dict(Counter(r["estado"] for r in res_enm).most_common()),
        "lineas_por_estado_enmienda": dict(Counter(l["estado_enmienda"] for l in lineas).most_common()),
        "campos_modificados_en_enmiendas": dict(Counter(c for l in lineas for c in l["campos_modificados"].split(";") if c).most_common()),
        "vinculos_por_tipo": dict(Counter(t for _, _, t in aristas).most_common()),
        "reproduccion_original": {"fichas_original": len(A_), "fichas_reproducidas": len(B_),
                                  "fichas_identicas": sum(1 for k in A_ if B_.get(k) == A_[k]),
                                  "compras_original": sum(len(v) for v in A_.values()),
                                  "compras_reproducidas": sum(len(v) for v in B_.values()),
                                  "filas_quitadas_por_dedupe_original": v1["duplicadas"]},
        "caso_E_filas_perdidas_por_el_original": len(perdidas_e),
        "cambios_de_estado_frente_a_v1": cambios,
    }
    (OUT / "resumen_f21.json").write_text(json.dumps(resumen_json, indent=1, ensure_ascii=False, default=str))
    # manifiesto: entradas y salidas
    man = []
    for p in sorted(PER.datos("formularios").rglob("*")) + sorted(PER.datos("presentaciones").rglob("*")):
        if p.is_file():
            man.append({"rol": "entrada", "ruta": p.relative_to(REPO).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})
    for p in ((ORIG / "candidatas.json", ORIG / "puntuadas.json", REPO / "auditoria/runs/E0001_original/operaciones.csv")
              if COMPARA else ()):
        man.append({"rol": "entrada (solo comparación)", "ruta": p.relative_to(REPO).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})
    for p in sorted(list((REPO / "auditoria" / "motor").glob("*.py")) + [Path(__file__), Path(PER.__file__)]):
        man.append({"rol": "código", "ruta": p.relative_to(REPO).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})
    for p in sorted(OUT.iterdir()):
        if p.name != "MANIFEST_F21.csv" and p.is_file():
            man.append({"rol": "salida", "ruta": p.relative_to(REPO).as_posix() if p.is_relative_to(REPO) else p.as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})
    escribir("MANIFEST_F21.csv", man, ["rol", "ruta", "bytes", "sha256"])
    print(json.dumps({k: resumen_json[k] for k in ("lineas_P", "reproduccion_original", "caso_E_filas_perdidas_por_el_original")},
                     ensure_ascii=False, default=str))
    for r in resumen:
        print(r["version"], r["lineas_incluidas"], r["compras_economicas_ventana"], round(r["importe_ventana_usd"] / 1e6, 1),
              r["fichas_que_pasan_umbral"], round(r["importe_en_fichas_que_pasan_usd"] / 1e6, 1), r["insiders_en_fichas_que_pasan"])
    print(json.dumps(cambios, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
