"""F2.2, punto 3: efecto de la resolución de clases sobre la versión principal (Stonks Reconstruido v3).

Reconstruye las líneas, enmiendas y vínculos de F2.1 con el mismo motor y cambia solo la categoría de las líneas cuya
clase se resolvió con identidad y precios en F2.2 (precios/clases_resueltas.csv.gz). Las que siguen inciertas no se
tocan: quedan fuera de v3 y dentro de la sensibilidad v3_inciertas, como en F2.1. No ejecuta ningún backtest.

Salidas en auditoria/fase2/f22/clases/:
- fichas_v3_clases_resueltas.csv.gz: cada ficha que pasa en v3, v3_inciertas o v3 con clases resueltas (v3c).
- reconciliacion_E0001_clases.csv: las operaciones de E0001 que en F2.1 dejaban de pasar por la clase.
- resumen_v3_clases.json.
"""
import csv
import gzip
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor import deduplicacion as D  # noqa: E402
from motor import enmiendas as E  # noqa: E402
from motor import normalizacion as N  # noqa: E402
from motor.datos_sec import FormulariosSEC, aceptaciones_edgar  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F21 = PER.salida("f21")
F22 = PER.salida("f22")
OUT = F22 / "clases"


def _c(v):
    s = "" if v is None else str(v)
    return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ',"\n') else s


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def main():
    res_cl = {r["id_linea"]: r for r in leer(F22 / "precios" / "clases_resueltas.csv.gz")}
    F = FormulariosSEC(PER.SOL["formularios"])
    lineas = N.construir_lineas(F, aceptaciones_edgar(PER.SOL["presentaciones"]))
    E.resolver(F, lineas)
    aristas = D.Vinculos(F, lineas).calcular()
    cambios = Counter()
    for l in lineas:
        r = res_cl.get(l["id_linea"])
        if not r:
            continue
        nueva = {"ordinaria de la clase cotizada": "ordinaria de la clase cotizada",
                 "ordinaria de otra clase cotizada": "ordinaria de otra clase"}.get(r["resolucion"])
        if nueva and nueva != l["categoria"]:
            cambios[(l["categoria"], nueva)] += 1
            l["categoria_F21"] = l["categoria"]
            l["categoria"] = nueva
    C = D.Constructor(F, lineas)
    fichas_c, _ = C.fichas(D.grupos(lineas, aristas, D.incluida_principal, D.ARISTAS_V3), PER.PRIMER_MAIL, PER.ULTIMO_MAIL)
    base = {}
    for r in leer(F21 / "fichas_por_version.csv.gz"):
        base[(r["mail"], r["ticker"])] = r
    filas = []
    claves = sorted({(k[0].isoformat(), k[1]) for k, f in fichas_c.items() if f["pasa"]} |
                    {k for k, r in base.items() if r["pasa_v3"] == "True" or r["pasa_v3_inciertas"] == "True"})
    for k in claves:
        r = base.get(k, {})
        f = fichas_c.get((date.fromisoformat(k[0]), k[1]))
        filas.append({"mail": k[0], "ticker": k[1], "pasa_v1": r.get("pasa_v1", "False"), "pasa_v3": r.get("pasa_v3", "False"),
                      "pasa_v3_inciertas": r.get("pasa_v3_inciertas", "False"), "pasa_v3c": bool(f and f["pasa"]),
                      "importe_v3": r.get("importe_v3", 0), "importe_v3c": f["importe"] if f else 0,
                      "insiders_v3c": f["insiders"] if f else 0, "operada_en_E0001": r.get("operada_en_E0001", "False"),
                      "causa_cambio_v3_F21": r.get("causa_cambio_v3", "")})
    OUT.mkdir(parents=True, exist_ok=True)
    campos = list(filas[0].keys())
    with open(OUT / "fichas_v3_clases_resueltas.csv.gz", "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
        t = "\n".join([",".join(campos)] + [",".join(_c(x[c]) for c in campos) for x in filas]) + "\n"
        g.write(t.encode())
    # reconciliación E0001
    rec = []
    lineas_por_ficha = {}
    for l in lineas:
        if l.get("categoria_F21") or (l["categoria"].startswith("incierta") and D.incluida_original(l)):
            k = (D.mail_de(l["fecha_presentacion"]).isoformat(), l["simbolo_declarado"].strip().upper())
            lineas_por_ficha.setdefault(k, []).append(l)
    for x in filas:
        if x["operada_en_E0001"] != "True" or x["pasa_v1"] != "True" or x["pasa_v3"] == "True":
            continue
        ls = lineas_por_ficha.get((x["mail"], x["ticker"].upper()), [])
        rr = [res_cl.get(l["id_linea"], {}) for l in ls]
        rec.append({"mail": x["mail"], "ticker": x["ticker"], "causa_F21": x["causa_cambio_v3_F21"],
                    "pasa_v3_inciertas": x["pasa_v3_inciertas"], "pasa_v3_con_clases_resueltas": x["pasa_v3c"],
                    "lineas_de_clase": len(ls),
                    "resoluciones": "; ".join(f"{k} ({v})" for k, v in sorted(Counter(r.get("resolucion", "sin evaluar") for r in rr).items())),
                    "motivos": " | ".join(sorted({r.get("motivo", "") for r in rr if r}))[:600]})
    with open(OUT / "reconciliacion_E0001_clases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rec[0].keys()) if rec else ["mail"], lineterminator="\n")
        w.writeheader()
        w.writerows(rec)
    res = {
        "cambios_de_categoria": {f"{a} -> {b}": n for (a, b), n in sorted(cambios.items())},
        "fichas_pasan_v3_F21": sum(1 for x in filas if x["pasa_v3"] == "True"),
        "fichas_pasan_v3_inciertas_F21": sum(1 for x in filas if x["pasa_v3_inciertas"] == "True"),
        "fichas_pasan_v3c": sum(1 for x in filas if x["pasa_v3c"]),
        "entran_respecto_a_v3": sum(1 for x in filas if x["pasa_v3c"] and x["pasa_v3"] != "True"),
        "salen_respecto_a_v3": sum(1 for x in filas if not x["pasa_v3c"] and x["pasa_v3"] == "True"),
        "E0001_que_dejaban_de_pasar_por_clase_y_vuelven": sum(1 for x in rec if x["pasa_v3_con_clases_resueltas"]),
        "E0001_reconciliadas": len(rec),
    }
    (OUT / "resumen_v3_clases.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
