"""F2.2, punto 1: cuantificación del hallazgo F2-11 (formularios cuyas compras P están solo en derivados).

Entradas: S0004 (formularios solo con P en derivados, ventana 2021q3-2026q3), S0001 (para cruzar), salidas de F2.1.
Salidas en auditoria/fase2/f22/derivados/:
- lineas_P_solo_derivados.csv.gz: cada línea P de esos formularios con emisor, símbolo, declarantes, cargo, título,
  subyacente, familia del título (con las reglas de no derivados, para detectar acciones mal colocadas), importe.
- resumen_derivados.json: formularios, líneas, CIK, emisores, tipos de instrumento y el impacto potencial.
- impacto_potencial_fichas.csv: pares mail y ticker que cambiarían si las líneas con título de acción ordinaria o ADS
  se tratasen como compras de acciones (cota superior: supone que todas son de la clase cotizada).

Regla de partida (demostrada en código): el original (`load_rows`, 1ccd517) solo lee NONDERIV_TRANS, y las versiones
reconstruidas v2-v4 solo incluyen no derivados; las líneas de derivados no pueden entrar en ninguna versión. Este script
mide si alguna de esas líneas es en realidad una compra de acciones mal declarada y qué fichas podría mover.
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
from motor import normalizacion as N  # noqa: E402
from motor import reglas_originales as R  # noqa: E402
from motor.deduplicacion import mail_de  # noqa: E402

S4 = REPO / "auditoria" / "datos_fase1" / "S0004" / "form345_derivados"
F21 = REPO / "auditoria" / "fase2" / "f21"
OUT = REPO / "auditoria" / "fase2" / "f22" / "derivados"
ACCIONES = {"ordinaria", "ADS/ADR", "participación cotizada (LP/trust)"}


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def fecha(s):
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11], fmt).date()
        except ValueError:
            pass
    return None


def num(s):
    try:
        return float((s or "").replace(",", ""))
    except ValueError:
        return None


def escribir(nombre, filas, campos, gz=False):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / nombre
    if gz:
        with open(p, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
            t = "\n".join([",".join(campos)] + [",".join(_c(f.get(c)) for c in campos) for f in filas]) + "\n"
            g.write(t.encode())
    else:
        with open(p, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(campos)
            for x in filas:
                w.writerow([x.get(c, "") for c in campos])


def _c(v):
    s = "" if v is None else str(v)
    return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ',"\n') else s


def cierre_nominal(series_dir, sym, d, cache={}):
    """Cierre nominal del último día cotizado <= d (máximo 3 días antes) en la serie privada congelada."""
    if sym not in cache:
        p = series_dir / f"{sym}.csv.gz"
        cache[sym] = {}
        if p.exists():
            for r in leer(p):
                cache[sym][r["fecha"]] = float(r["close_nominal"])
    for k in range(4):
        v = cache[sym].get((d - timedelta(days=k)).isoformat())
        if v:
            return v
    return None


def main(series_dir=None):
    sub, owners, lineas = {}, defaultdict(list), []
    for q in sorted(p.name for p in S4.iterdir() if p.is_dir()):
        d = S4 / q
        for r in leer(d / "SUBMISSION.csv.gz"):
            sub[r["ACCESSION_NUMBER"]] = r
        for r in leer(d / "REPORTINGOWNER.csv.gz"):
            owners[r["ACCESSION_NUMBER"]].append(r)
        for r in leer(d / "DERIV_TRANS.csv.gz"):
            if r["TRANS_CODE"].strip() == "P":
                lineas.append((q, r))
    # comprobación cruzada: ninguna de estas accesiones está en S0001
    s1 = set()
    for p in sorted((REPO / "auditoria" / "datos_fase1" / "S0001" / "form345").glob("*/SUBMISSION.csv.gz")):
        s1.update(r["ACCESSION_NUMBER"] for r in leer(p))
    en_s1 = sorted(a for a in sub if a in s1)
    filas = []
    for q, r in lineas:
        s = sub[r["ACCESSION_NUMBER"]]
        own = owners[r["ACCESSION_NUMBER"]]
        cargos = [R.titulo(o.get("RPTOWNER_RELATIONSHIP", ""), o.get("RPTOWNER_TITLE", "")) for o in own]
        acc_, pr = num(r["TRANS_SHARES"]), num(r["TRANS_PRICEPERSHARE"])
        fam = N.familia(r["SECURITY_TITLE"], "ND", s.get("ISSUERNAME", ""), s.get("ISSUERTRADINGSYMBOL", ""))
        fp = fecha(s["FILING_DATE"])
        filas.append({
            "accession": r["ACCESSION_NUMBER"], "trimestre": q, "tipo_formulario": s["DOCUMENT_TYPE"],
            "fecha_presentacion": fp, "emisor_cik": int(s["ISSUERCIK"]) if s["ISSUERCIK"].strip().isdigit() else "",
            "emisor_nombre": s.get("ISSUERNAME", ""), "simbolo_declarado": s.get("ISSUERTRADINGSYMBOL", "").strip(),
            "declarantes": ";".join(o["RPTOWNERCIK"] for o in own), "cargos": " | ".join(cargos),
            "califica_cargo_original": any(R.califica(c) for c in cargos),
            "titulo_valor": r["SECURITY_TITLE"].strip(), "subyacente": r["UNDLYNG_SEC_TITLE"].strip(),
            "familia_derivado": N.familia(r["SECURITY_TITLE"], "D"),
            "familia_como_no_derivado": fam, "letra_clase": N.letra_clase(r["SECURITY_TITLE"]),
            "fecha_operacion": fecha(r["TRANS_DATE"]), "acciones": acc_, "precio": pr,
            "importe_usd": round(acc_ * pr, 2) if acc_ is not None and pr is not None else "",
            "precio_ejercicio": r["CONV_EXERCISE_PRICE"], "propiedad": r["DIRECT_INDIRECT_OWNERSHIP"],
            "mail": mail_de(fp) if fp else "",
        })
    filas.sort(key=lambda x: (str(x["fecha_presentacion"]), x["accession"], x["titulo_valor"]))
    campos = list(filas[0].keys())
    escribir("lineas_P_solo_derivados.csv.gz", filas, campos, gz=True)

    # impacto potencial: líneas con título de acción, importe conocido, cargo que califica, mail en el periodo
    fichas = {}
    with gzip.open(F21 / "fichas_por_version.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            fichas[(r["mail"], r["ticker"])] = r
    pot = defaultdict(lambda: {"importe": 0.0, "max_individual": 0.0, "lineas": 0, "titulos": set()})
    for x in filas:
        if x["familia_como_no_derivado"] not in ACCIONES or not x["califica_cargo_original"] or not x["importe_usd"]:
            continue
        if not x["mail"] or not (R.PRIMER_MAIL <= x["mail"] <= R.ULTIMO_MAIL):
            continue
        if x["fecha_operacion"] and (x["fecha_presentacion"] - x["fecha_operacion"]).days > R.MAX_TRADE_AGE_DAYS:
            continue
        if series_dir is not None:
            sym = re.sub(r"[.\-/]", "-", x["simbolo_declarado"].upper())
            c = cierre_nominal(series_dir, sym, x["fecha_operacion"]) if x["fecha_operacion"] and x["precio"] else None
            x["coherente_con_clase_cotizada"] = bool(c and 0.8 <= x["precio"] / c <= 1.25)
            if not x["coherente_con_clase_cotizada"]:
                continue
        k = (x["mail"].isoformat(), x["simbolo_declarado"].upper())
        p = pot[k]
        p["importe"] += x["importe_usd"]
        p["max_individual"] = max(p["max_individual"], x["importe_usd"])
        p["lineas"] += 1
        p["titulos"].add(x["titulo_valor"])
    imp = []
    for (m, t), p in sorted(pot.items()):
        fi = fichas.get((m, t))
        out = {"mail": m, "ticker": t, "lineas": p["lineas"], "importe_derivados_usd": round(p["importe"], 2),
               "titulos": "; ".join(sorted(p["titulos"]))}
        for v in ("v1", "v3"):
            ya = bool(fi and fi.get(f"pasa_{v}") == "True")
            base = float(fi[f"importe_{v}"]) if fi and fi.get(f"importe_{v}") not in (None, "") else 0.0
            nueva = (not ya) and (p["max_individual"] >= R.MIN_INSIDER_VALUE or base + p["importe"] >= R.MIN_CLUSTER_VALUE)
            out[f"ya_pasa_{v}"] = ya
            out[f"pasaria_nueva_{v}_cota_superior"] = nueva
        imp.append(out)
    sufijo = "" if series_dir is None else "_precio_coherente"
    escribir(f"impacto_potencial_fichas{sufijo}.csv", imp, ["mail", "ticker", "lineas", "importe_derivados_usd", "titulos",
                                                    "ya_pasa_v1", "pasaria_nueva_v1_cota_superior", "ya_pasa_v3",
                                                    "pasaria_nueva_v3_cota_superior"])
    ventana = [x for x in filas if x["mail"] and R.PRIMER_MAIL <= x["mail"] <= R.ULTIMO_MAIL]
    res = {
        "formularios": len(sub), "formularios_tambien_en_S0001": len(en_s1),
        "tipos_formulario": dict(Counter(s["DOCUMENT_TYPE"] for s in sub.values())),
        "lineas_P": len(filas), "lineas_P_en_mails_del_periodo": len(ventana),
        "ciks_emisor": len({x["emisor_cik"] for x in filas}),
        "simbolos": len({x["simbolo_declarado"].upper() for x in filas if x["simbolo_declarado"]}),
        "declarantes": len({d for x in filas for d in x["declarantes"].split(";") if d}),
        "familia_derivado": dict(Counter(x["familia_derivado"] for x in filas).most_common()),
        "familia_como_no_derivado": dict(Counter(x["familia_como_no_derivado"] for x in filas).most_common()),
        "lineas_titulo_de_accion": sum(1 for x in filas if x["familia_como_no_derivado"] in ACCIONES),
        "lineas_titulo_de_accion_cargo_califica": sum(1 for x in filas if x["familia_como_no_derivado"] in ACCIONES
                                                      and x["califica_cargo_original"]),
        "importe_lineas_titulo_de_accion_usd": round(sum(x["importe_usd"] or 0 for x in filas
                                                         if x["familia_como_no_derivado"] in ACCIONES), 2),
        "pares_mail_ticker_potenciales": len(imp),
        "fichas_nuevas_v1_cota_superior": sum(1 for x in imp if x["pasaria_nueva_v1_cota_superior"]),
        "fichas_nuevas_v3_cota_superior": sum(1 for x in imp if x["pasaria_nueva_v3_cota_superior"]),
        "fichas_que_ya_pasan_v3_y_tendrian_mas_importe": sum(1 for x in imp if x["ya_pasa_v3"]),
        "efecto_en_versiones": "ninguno por regla: v1 (original) y v2-v4 solo leen no derivados; el impacto potencial "
                               "es una sensibilidad de cota superior",
    }
    if series_dir is not None:
        previo = json.loads((OUT / "resumen_derivados.json").read_text())
        previo["refinado_con_precio"] = {
            "criterio": "precio del Form 4 entre 0,80 y 1,25 veces el cierre nominal del símbolo declarado en la fecha",
            "lineas_titulo_de_accion_cargo_califica_con_precio_coherente": sum(1 for x in filas if x.get("coherente_con_clase_cotizada")),
            "pares_mail_ticker": len(imp),
            "fichas_nuevas_v1": sum(1 for x in imp if x["pasaria_nueva_v1_cota_superior"]),
            "fichas_nuevas_v3": sum(1 for x in imp if x["pasaria_nueva_v3_cota_superior"]),
            "fichas_v3_con_mas_importe": sum(1 for x in imp if x["ya_pasa_v3"])}
        (OUT / "resumen_derivados.json").write_text(json.dumps(previo, indent=1, ensure_ascii=False, default=str))
        print(json.dumps(previo["refinado_con_precio"], indent=1, ensure_ascii=False))
        return
    (OUT / "resumen_derivados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
