"""F2.2, punto 2: identidad histórica emisor (CIK) - símbolo, cambios de nombre y de símbolo, eventos y reutilización.

El CIK es el identificador del emisor. El símbolo de cada periodo se toma de lo que el propio emisor (o sus insiders)
declaró en cada Form 3/4/5 en su fecha (campo ISSUERTRADINGSYMBOL de los data sets de la SEC, 2017q3-2026q3; solo
campos de identidad, el periodo sellado no se evalúa). El ticker actual de la SEC solo se usa para saber qué símbolo
tiene hoy cada CIK, nunca para identificar retrospectivamente una empresa.

Entradas: S0001 (índice de todos los formularios), S0002 (entidades, nombres anteriores, presentaciones y tablas
ticker-CIK actuales), S0005 (eventos corporativos, si existe), salidas de F2.1.
Salidas en auditoria/fase2/f22/identidad/ (todas deterministas):
- simbolos_declarados_por_cik.csv.gz: cada par CIK-símbolo con primera y última fecha, formularios y nombres declarados.
- identidad_historica_cik_ticker.csv.gz: tabla histórica (CIK, símbolo, nombre legal del periodo, clase, bolsa actual,
  vigencia desde/hasta con su fuente, estado y símbolo siguiente).
- cambios_de_nombre.csv.gz, cambios_de_ticker.csv.gz, reutilizacion_simbolos.csv.gz.
- eventos_corporativos.csv.gz: bajas, fusiones, ofertas, registros en bolsa, salidas a bolsa y 8-K de sucesión.
- identidad_por_ficha.csv.gz: para cada ficha (mail y ticker) de v1, v3 o v3_inciertas, su CIK, nombre del periodo,
  dueño actual del símbolo, cambio posterior de símbolo, bajas y eventos, y símbolos candidatos para buscar precios.
- resumen_identidad.json.
"""
import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor.deduplicacion import mail_de  # noqa: E402

D1 = REPO / "auditoria" / "datos_fase1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F21 = PER.salida("f21")
OUT = PER.salida("f22", "identidad")
S_PRES, S_EV = PER.SOL["presentaciones"], PER.SOL["eventos"]
NO_SIMBOLO = {"", "NONE", "N/A", "NA/", "-", "--", "N.A.", "NOT APPLICABLE", "NULL"}
MIN_FORMS = 3          # un símbolo declarado en menos formularios, sin otra evidencia, es "declaración aislada"
SOLAPE_SIMULTANEO = 90  # días de solape entre dos símbolos confirmados de un CIK para tratarlos como simultáneos
HUECO_CAMBIO = 400      # días máximos entre el último uso de un símbolo y el primero del siguiente para un cambio
BAJAS = {"25", "25-NSE", "25/A", "25-NSE/A", "15-12B", "15-12G", "15-15D", "15F-12B", "15F-12G", "15F-15D",
         "15-12B/A", "15-12G/A", "15-15D/A"}


def tipo_evento(form, items):
    it = {x.strip() for x in (items or "").split(",")}
    if form.startswith("25"):
        return "baja de cotización (Form 25)"
    if form.startswith("15"):
        return "baja del registro (Form 15)"
    if form in ("425", "S-4", "S-4/A", "S-4POS", "S-4MEF", "F-4", "F-4/A", "DEFM14A", "DEFM14C", "PREM14A", "PREM14C"):
        return "fusión o adquisición (documentación)"
    if form.startswith("SC TO") or form.startswith("SC 14D9"):
        return "oferta pública de adquisición"
    if form.startswith("SC 13E3"):
        return "operación de exclusión (going private)"
    if form.startswith("8-A12"):
        return "registro de una clase en bolsa (8-A)"
    if form.startswith("10-12"):
        return "registro de valores (Form 10, escisión o listado)"
    if form in ("S-1", "S-1/A", "F-1", "F-1/A", "424B1", "424B4", "S-11", "S-11/A", "EFFECT"):
        return "oferta registrada (posible salida a bolsa)"
    if form.startswith("8-K12") or form == "8-K15D5":
        return "sucesión de emisor (8-K12/15D5)"
    if form.startswith("8-K"):
        nombres = {"1.03": "quiebra", "2.01": "adquisición o venta de activos completada",
                   "3.01": "aviso de exclusión de cotización", "3.03": "cambio en derechos de los tenedores",
                   "5.01": "cambio de control", "5.03": "cambio de estatutos o ejercicio"}
        # una sola categoría por evento, por prioridad; todos los items quedan en la columna items_8k
        for x in ("1.03", "2.01", "3.01", "5.01", "3.03", "5.03"):
            if x in it:
                return "8-K: " + nombres[x]
        return "8-K"
    return form


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def fecha(s):
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11] if "-" in s[:4] or not s[:4].isdigit() else s[:10], fmt).date()
        except ValueError:
            pass
    return None


def partes(simbolo):
    out = []
    for x in re.split(r"[,;&\s]+", simbolo or ""):
        x = x.strip().strip("()").upper()
        if x and x not in NO_SIMBOLO and len(x) <= 10 and re.fullmatch(r"[A-Z][A-Z0-9.\-/^]*", x):
            out.append(x)
    return out


def norm(s):
    """Forma comparable de un símbolo (BRK.B, BRK-B y BRK/B son el mismo)."""
    return re.sub(r"[.\-/]", "-", s.upper())


def clase_de_simbolo(s):
    m = re.match(r"^[A-Z0-9]+-([A-Z]{1,2})$", norm(s))
    return m.group(1) if m else ""


def _c(v):
    s = "" if v is None else str(v)
    return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ',"\n') else s


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    texto = "\n".join([",".join(campos)] + [",".join(_c(f.get(c)) for c in campos) for f in filas]) + "\n"
    with open(OUT / nombre, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
        g.write(texto.encode())


def main():
    # 1. símbolos declarados en todos los Form 3/4/5
    st = {}
    forms_cik = Counter()
    for p in sorted((D1 / "S0001" / "form345").glob("*/indice_formularios.csv.gz")):
        for r in leer(p):
            c = r["ISSUERCIK"].strip()
            if not c.isdigit():
                continue
            c, d = int(c), fecha(r["FILING_DATE"])
            if d is None:
                continue
            forms_cik[c] += 1
            for s in partes(r["ISSUERTRADINGSYMBOL"]):
                k = (c, norm(s))
                x = st.setdefault(k, {"primera": d, "ultima": d, "n": 0, "nombres": Counter(), "formas": Counter()})
                x["primera"], x["ultima"] = min(x["primera"], d), max(x["ultima"], d)
                x["n"] += 1
                x["nombres"][r["ISSUERNAME"].strip()] += 1
                x["formas"][s] += 1
    # 2. datos actuales de la SEC
    actual_por_cik, actual_por_sim, bolsa_actual = defaultdict(set), {}, {}
    ct = json.loads((D1 / S_PRES / "edgar" / "company_tickers.json").read_text())
    for v in ct.values():
        actual_por_cik[int(v["cik_str"])].add(norm(v["ticker"]))
        actual_por_sim[norm(v["ticker"])] = int(v["cik_str"])
    cte = json.loads((D1 / S_PRES / "edgar" / "company_tickers_exchange.json").read_text())
    i_c, i_t, i_e = (cte["fields"].index(x) for x in ("cik", "ticker", "exchange"))
    for fila in cte["data"]:
        bolsa_actual[(int(fila[i_c]), norm(fila[i_t]))] = fila[i_e] or ""
        actual_por_cik[int(fila[i_c])].add(norm(fila[i_t]))
        actual_por_sim.setdefault(norm(fila[i_t]), int(fila[i_c]))
    nombre_actual = {}
    fuentes_ent = [D1 / S_PRES / "edgar" / "entidades.csv.gz"]
    s5 = D1 / S_EV / "edgar_eventos"
    if (s5 / "entidades.csv.gz").exists():
        fuentes_ent.append(s5 / "entidades.csv.gz")
    for p in fuentes_ent:
        for r in leer(p):
            c = int(r["cik"])
            nombre_actual.setdefault(c, r["name"])
            for t in (r["tickers"] or "").split(";"):
                if t:
                    actual_por_cik[c].add(norm(t))
    # 3. nombres anteriores
    nombres = []
    vistos = set()
    fuentes_nom = [D1 / S_PRES / "edgar" / "nombres_anteriores.csv.gz"]
    if (s5 / "nombres_anteriores.csv.gz").exists():
        fuentes_nom.append(s5 / "nombres_anteriores.csv.gz")
    for p in fuentes_nom:
        for r in leer(p):
            k = (int(r["cik"]), r["name"], r["from"][:10], r["to"][:10])
            if k not in vistos:
                vistos.add(k)
                nombres.append({"cik": k[0], "nombre_anterior": k[1], "desde": k[2], "hasta": k[3],
                                "nombre_actual": nombre_actual.get(k[0], "")})
    nombres.sort(key=lambda x: (x["cik"], x["desde"], x["nombre_anterior"]))
    escribir("cambios_de_nombre.csv.gz", nombres, ["cik", "nombre_anterior", "desde", "hasta", "nombre_actual"])
    nombre_en = defaultdict(list)
    for x in nombres:
        nombre_en[x["cik"]].append(x)

    # 4. eventos corporativos (S0002: bajas; S0005: el resto)
    eventos = []
    vistos = set()
    fuentes_ev = [(D1 / S_PRES / "edgar" / "presentaciones.csv.gz", S_PRES)]
    if (s5 / "eventos.csv.gz").exists():
        fuentes_ev.append((s5 / "eventos.csv.gz", S_EV))
    for p, origen in fuentes_ev:
        for r in leer(p):
            if origen == S_PRES and r["form"] not in BAJAS:
                continue
            k = (int(r["cik"]), r["accessionNumber"])
            if k in vistos:
                continue
            vistos.add(k)
            eventos.append({"cik": k[0], "accession": k[1], "formulario": r["form"], "fecha": r["filingDate"],
                            "aceptacion_utc": r["acceptanceDateTime"], "items_8k": r.get("items", ""),
                            "tipo": tipo_evento(r["form"], r.get("items", "")), "fuente": origen})
    eventos.sort(key=lambda x: (x["cik"], x["fecha"], x["accession"]))
    escribir("eventos_corporativos.csv.gz", eventos, ["cik", "fecha", "formulario", "tipo", "items_8k", "accession",
                                                      "aceptacion_utc", "fuente"])
    ev_por_cik = defaultdict(list)
    for e in eventos:
        ev_por_cik[e["cik"]].append(e)

    # 5. tabla por par CIK-símbolo y consolidación en periodos
    filas_sd = []
    por_cik = defaultdict(list)
    for (c, s), x in sorted(st.items()):
        actual = s in actual_por_cik.get(c, set())
        confirmado = x["n"] >= MIN_FORMS or actual
        filas_sd.append({"cik": c, "simbolo": s, "formas_declaradas": "; ".join(f"{k} ({v})" for k, v in x["formas"].most_common()),
                         "primera_declaracion": x["primera"], "ultima_declaracion": x["ultima"], "formularios": x["n"],
                         "formularios_del_cik": forms_cik[c], "nombre_declarado_mas_frecuente": x["nombres"].most_common(1)[0][0],
                         "es_ticker_actual_del_cik": actual, "confirmado": confirmado})
        por_cik[c].append(filas_sd[-1])
    escribir("simbolos_declarados_por_cik.csv.gz", filas_sd, list(filas_sd[0].keys()))

    hist, cambios = [], []
    for c, ss in sorted(por_cik.items()):
        conf = sorted((x for x in ss if x["confirmado"]), key=lambda x: (x["primera_declaracion"], x["simbolo"]))
        for x in conf:
            sig = [y for y in conf if y is not x and y["primera_declaracion"] > x["primera_declaracion"]]
            solapes = [y for y in conf if y is not x and
                       (min(x["ultima_declaracion"], y["ultima_declaracion"]) - max(x["primera_declaracion"], y["primera_declaracion"])).days > SOLAPE_SIMULTANEO]
            siguiente = next((y for y in sig if y not in solapes and
                              (y["primera_declaracion"] - x["ultima_declaracion"]).days <= HUECO_CAMBIO
                              and y["ultima_declaracion"] >= x["ultima_declaracion"]), None)
            if x["es_ticker_actual_del_cik"]:
                estado, hasta, f_hasta = "vigente hoy (tabla ticker-CIK de la SEC, 12/12/2026)", "", "sigue vigente"
            elif siguiente:
                estado, hasta, f_hasta = f"sustituido por {siguiente['simbolo']}", x["ultima_declaracion"], "última declaración en Form 345"
            else:
                estado, hasta, f_hasta = "sin símbolo actual en la SEC", x["ultima_declaracion"], "última declaración en Form 345"
            nom_periodo = Counter()
            for y in ss:
                if y["simbolo"] == x["simbolo"]:
                    nom_periodo[y["nombre_declarado_mas_frecuente"]] += y["formularios"]
            hist.append({"cik": c, "simbolo": x["simbolo"], "clase_por_simbolo": clase_de_simbolo(x["simbolo"]),
                         "nombre_legal_del_periodo": x["nombre_declarado_mas_frecuente"],
                         "nombre_legal_actual": nombre_actual.get(c, ""),
                         "bolsa_actual": bolsa_actual.get((c, x["simbolo"]), ""),
                         "vigencia_desde": x["primera_declaracion"], "fuente_desde": "primera declaración en Form 345 (desde 2017q3)",
                         "vigencia_hasta": hasta, "fuente_hasta": f_hasta, "formularios": x["formularios"],
                         "estado": estado, "simbolo_siguiente": siguiente["simbolo"] if siguiente else "",
                         "simultaneo_con": ";".join(y["simbolo"] for y in solapes),
                         "dueno_actual_del_simbolo": actual_por_sim.get(x["simbolo"], ""),
                         "reutilizado_hoy_por_otro_cik": actual_por_sim.get(x["simbolo"], c) != c})
            if siguiente:
                cambios.append({"cik": c, "simbolo_anterior": x["simbolo"], "simbolo_nuevo": siguiente["simbolo"],
                                "ultima_declaracion_anterior": x["ultima_declaracion"],
                                "primera_declaracion_nuevo": siguiente["primera_declaracion"],
                                "nombre_actual": nombre_actual.get(c, "")})
    escribir("identidad_historica_cik_ticker.csv.gz", hist, list(hist[0].keys()))
    escribir("cambios_de_ticker.csv.gz", cambios, list(cambios[0].keys()))

    # 6. reutilización: un símbolo confirmado en dos o más CIK
    por_sim = defaultdict(list)
    for x in hist:
        por_sim[x["simbolo"]].append(x)
    reut = []
    for s, xs in sorted(por_sim.items()):
        if len({x["cik"] for x in xs}) < 2:
            continue
        xs = sorted(xs, key=lambda x: x["vigencia_desde"])
        for i, x in enumerate(xs):
            otros = [y for y in xs if y["cik"] != x["cik"]]
            hoy = PER.fecha("fecha_identidad")
            solape = any(x["vigencia_desde"] <= (y["vigencia_hasta"] or hoy) and
                         y["vigencia_desde"] <= (x["vigencia_hasta"] or hoy) for y in otros)
            reut.append({"simbolo": s, "orden": i + 1, "cik": x["cik"], "nombre_del_periodo": x["nombre_legal_del_periodo"],
                         "vigencia_desde": x["vigencia_desde"], "vigencia_hasta": x["vigencia_hasta"],
                         "formularios": x["formularios"], "dueno_actual": actual_por_sim.get(s, ""),
                         "periodos_solapados": solape})
    escribir("reutilizacion_simbolos.csv.gz", reut, ["simbolo", "orden", "cik", "nombre_del_periodo", "vigencia_desde",
                                                     "vigencia_hasta", "formularios", "dueno_actual", "periodos_solapados"])

    # 7. identidad por ficha (v1, v3 y v3_inciertas)
    ciks_por_clave = defaultdict(Counter)
    with gzip.open(F21 / "lineas_P_clasificadas.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            if not r["emisor_cik"]:
                continue
            fp = date.fromisoformat(r["fecha_presentacion"])
            ciks_por_clave[(mail_de(fp).isoformat(), r["simbolo_declarado"].strip().upper())][int(r["emisor_cik"])] += 1
    sufijo_hist = {(x["cik"], x["simbolo"]): x for x in hist}
    filas_f = []
    with gzip.open(F21 / "fichas_por_version.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            if not any(r[f"pasa_{v}"] == "True" for v in ("v1", "v3", "v3_inciertas")):
                continue
            m = date.fromisoformat(r["mail"])
            cand = ciks_por_clave.get((r["mail"], r["ticker"].upper()))
            if not cand:  # compras contadas en su primera publicación: buscar en los 10 días anteriores
                for k in range(1, 11):
                    cand = ciks_por_clave.get(((m - timedelta(days=k)).isoformat(), r["ticker"].upper()))
                    if cand:
                        break
            ciks = sorted(cand) if cand else []
            c = cand.most_common(1)[0][0] if cand else ""
            s = norm(r["ticker"])
            h = sufijo_hist.get((c, s), {})
            evs = [e for e in ev_por_cik.get(c, []) if e["fecha"] >= r["mail"]]
            baja = next((e for e in evs if e["tipo"].startswith("baja")), None)
            # eventos que el propio emisor presenta y que pueden acabar con la cotización (también los presenta un
            # comprador: se informan, no se usan para decidir que la empresa desapareció)
            fus = next((e for e in evs if e["tipo"].startswith(("oferta pública", "operación de exclusión", "8-K: quiebra",
                                                                    "8-K: cambio de control", "8-K: aviso de exclusión"))), None)
            actuales = sorted(actual_por_cik.get(c, set())) if c != "" else []
            candidatos = [s] + [x for x in actuales if x != s]
            sig = h.get("simbolo_siguiente", "")
            if sig and sig not in candidatos:
                candidatos.append(sig)
            filas_f.append({
                "mail": r["mail"], "ticker": r["ticker"], "pasa_v1": r["pasa_v1"], "pasa_v3": r["pasa_v3"],
                "pasa_v3_inciertas": r["pasa_v3_inciertas"], "operada_en_E0001": r["operada_en_E0001"],
                "estado_original": r["estado_original"], "cik": c, "ciks_posibles": ";".join(map(str, ciks)),
                "nombre_del_periodo": h.get("nombre_legal_del_periodo", ""), "nombre_actual": nombre_actual.get(c, ""),
                "simbolo_confirmado_para_el_cik": bool(h), "estado_del_simbolo": h.get("estado", "declaración aislada o sin confirmar"),
                "simbolo_siguiente": sig, "tickers_actuales_del_cik": ";".join(actuales),
                "dueno_actual_del_simbolo": actual_por_sim.get(s, ""),
                "simbolo_reutilizado_hoy_por_otro_cik": actual_por_sim.get(s, c) not in ("", c),
                "baja_posterior": f"{baja['fecha']} {baja['formulario']}" if baja else "",
                "evento_fin_posible_posterior": f"{fus['fecha']} {fus['tipo']}" if fus else "",
                "candidatos_yahoo": ";".join(candidatos),
            })
    escribir("identidad_por_ficha.csv.gz", filas_f, list(filas_f[0].keys()))
    res = {
        "formularios_indice": sum(forms_cik.values()), "ciks_con_formularios": len(forms_cik),
        "pares_cik_simbolo": len(filas_sd), "pares_confirmados": sum(1 for x in filas_sd if x["confirmado"]),
        "pares_aislados": sum(1 for x in filas_sd if not x["confirmado"]),
        "filas_tabla_historica": len(hist), "cambios_de_ticker": len(cambios), "cambios_de_nombre": len(nombres),
        "simbolos_reutilizados": len({x["simbolo"] for x in reut}),
        "simbolos_reutilizados_con_solape": len({x["simbolo"] for x in reut if x["periodos_solapados"]}),
        "eventos": len(eventos), "eventos_por_tipo": dict(Counter(e["tipo"] for e in eventos).most_common()),
        f"eventos_{S_EV}_incluidos": (s5 / "eventos.csv.gz").exists(),
        "fichas": len(filas_f), "fichas_sin_cik": sum(1 for x in filas_f if x["cik"] == ""),
        "fichas_con_varios_cik": sum(1 for x in filas_f if ";" in x["ciks_posibles"]),
        "fichas_simbolo_no_confirmado": sum(1 for x in filas_f if not x["simbolo_confirmado_para_el_cik"]),
        "fichas_simbolo_reutilizado_hoy": sum(1 for x in filas_f if x["simbolo_reutilizado_hoy_por_otro_cik"]),
        "fichas_con_cambio_posterior_de_simbolo": sum(1 for x in filas_f if x["simbolo_siguiente"]),
        "fichas_con_baja_posterior": sum(1 for x in filas_f if x["baja_posterior"]),
        "fichas_con_evento_de_fin_posible_posterior": sum(1 for x in filas_f if x["evento_fin_posible_posterior"]),
    }
    (OUT / "resumen_identidad.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
