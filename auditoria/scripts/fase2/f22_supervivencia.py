"""F2.2, punto 6: recuperación de las 2.098 fichas sin precios utilizables y sesgo de supervivencia.

Lee las salidas públicas de F2.2 (identidad y precios); no lee precios. Ninguna ficha se elimina: cada una conserva su
categoría. Salidas en auditoria/fase2/f22/supervivencia/:
- recuperacion_2098.csv.gz: cada una de las 2.098 fichas con su categoría de la Fase 1/F2.0 y su estado en F2.2.
- resumen_recuperacion_2098.csv: recuento por categoría anterior y grupo de estado nuevo.
- supervivencia_por_anio.csv: fichas de v1 y v3 por año de mail y grupo de estado.
- empresas_desaparecidas.csv.gz: emisores de las fichas con baja, fusión, quiebra o serie terminada, y su estado.
- resumen_supervivencia.json.
"""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F22 = PER.salida("f22")
OUT = F22 / "supervivencia"

GRUPOS = [
    ("con precio y identidad verificada", ("válida con el símbolo declarado", "recuperada con otro símbolo del mismo CIK")),
    ("con precio sin identidad verificable", ("cubierta sin poder verificar identidad por precio",)),
    ("identidad dudosa o serie de otro emisor", ("identidad dudosa", "serie de otro emisor")),
    ("salida a bolsa reciente (sin historia previa)", ("serie empieza después del mail: salida a bolsa reciente",)),
    ("serie truncada o símbolo anterior no enlazado", ("serie empieza después del mail: el emisor ya existía",)),
    ("sin precio: empresa desaparecida o sin datos", ("sin datos en Yahoo", "serie termina antes", "hueco de cotización")),
]


def grupo(estado):
    for g, pref in GRUPOS:
        if estado.startswith(pref):
            return g
    return "otro"


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def escribir(nombre, filas, campos):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / nombre
    if nombre.endswith(".gz"):
        raw = open(p, "wb")
        fh = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0)
        import io
        t = io.TextIOWrapper(fh, encoding="utf-8", newline="")
    else:
        t = open(p, "w", newline="", encoding="utf-8")
    w = csv.DictWriter(t, fieldnames=campos, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(filas)
    t.close()
    if nombre.endswith(".gz"):
        raw.close()


def main():
    fichas = leer(F22 / "precios" / "fichas_estado_precios.csv.gz")
    ident = {(r["mail"], r["ticker"]): r for r in leer(F22 / "identidad" / "identidad_por_ficha.csv.gz")}
    for f in fichas:
        f["grupo_F22"] = grupo(f["estado_precios_F22"])
        i = ident[(f["mail"], f["ticker"])]
        f["baja_posterior"], f["evento_fin_posible_posterior"] = i["baja_posterior"], i["evento_fin_posible_posterior"]
        f["nombre_del_periodo"] = i["nombre_del_periodo"]
        f["anterior"] = f["categoria_original_sin_precios"] or f["categoria_F20"] or "con precios en el original"
    r2098 = [f for f in fichas if f["en_las_2098"] == "True"]
    campos = ["mail", "ticker", "cik", "nombre_del_periodo", "pasa_v1", "pasa_v3", "operada_en_E0001", "anterior",
              "categoria_F20", "estado_precios_F22", "grupo_F22", "simbolo_serie_F22", "baja_posterior",
              "evento_fin_posible_posterior", "candidatos"]
    escribir("recuperacion_2098.csv.gz", r2098, campos)
    res = Counter((f["categoria_F20"] or f["categoria_original_sin_precios"], f["grupo_F22"]) for f in r2098)
    escribir("resumen_recuperacion_2098.csv", [{"categoria_anterior": a, "grupo_F22": g, "fichas": n}
                                               for (a, g), n in sorted(res.items())],
             ["categoria_anterior", "grupo_F22", "fichas"])
    por_anio = defaultdict(Counter)
    for f in fichas:
        for v in ("v1", "v3"):
            if f[f"pasa_{v}"] == "True":
                por_anio[(v, f["mail"][:4])][f["grupo_F22"]] += 1
    filas = []
    for (v, a), c in sorted(por_anio.items()):
        tot = sum(c.values())
        fila = {"version": v, "anio_mail": a, "fichas": tot}
        for g, _ in GRUPOS:
            fila[g] = c[g]
        fila["pct_sin_precio_verificado"] = round(100 * (tot - c[GRUPOS[0][0]]) / tot, 1)
        filas.append(fila)
    escribir("supervivencia_por_anio.csv", filas, ["version", "anio_mail", "fichas"] + [g for g, _ in GRUPOS] +
             ["pct_sin_precio_verificado"])
    # empresas desaparecidas: CIK con baja, fusión, quiebra o sin datos
    por_cik = defaultdict(list)
    for f in fichas:
        if f["pasa_v1"] == "True" or f["pasa_v3"] == "True":
            por_cik[f["cik"]].append(f)
    emp = []
    for c, fs in sorted(por_cik.items(), key=lambda x: int(x[0]) if x[0] else 0):
        desap = [f for f in fs if f["baja_posterior"] or f["evento_fin_posible_posterior"] or f["grupo_F22"].startswith("sin precio")
                 or f.get("serie_termina_antes_del_fin") == "True"]
        if not desap:
            continue
        gs = Counter(f["grupo_F22"] for f in fs)
        if gs[GRUPOS[0][0]] == len(fs):
            estado = "con precio verificado en todas sus fichas (aunque después desapareciera)"
        elif gs[GRUPOS[0][0]] > 0:
            estado = "con precio verificado en parte de sus fichas"
        elif gs["identidad dudosa o serie de otro emisor"]:
            estado = "identidad o serie dudosa"
        else:
            estado = "sigue sin datos"
        emp.append({"cik": c, "nombre_del_periodo": fs[0]["nombre_del_periodo"], "tickers": ";".join(sorted({f["ticker"] for f in fs})),
                    "fichas": len(fs), "baja_posterior": next((f["baja_posterior"] for f in fs if f["baja_posterior"]), ""),
                    "evento_fin_posible_posterior": next((f["evento_fin_posible_posterior"] for f in fs if f["evento_fin_posible_posterior"]), ""),
                    "grupos_de_sus_fichas": "; ".join(f"{k} ({v})" for k, v in sorted(gs.items())), "estado": estado})
    escribir("empresas_desaparecidas.csv.gz", emp, ["cik", "nombre_del_periodo", "tickers", "fichas", "baja_posterior",
                                                    "evento_fin_posible_posterior", "grupos_de_sus_fichas", "estado"])
    out = {
        "fichas": len(fichas),
        "grupos_v1": dict(Counter(f["grupo_F22"] for f in fichas if f["pasa_v1"] == "True").most_common()),
        "grupos_v3": dict(Counter(f["grupo_F22"] for f in fichas if f["pasa_v3"] == "True").most_common()),
        "las_2098": len(r2098),
        "grupos_2098": dict(Counter(f["grupo_F22"] for f in r2098).most_common()),
        "originales_con_precio_que_ahora_no_verifican": dict(Counter(
            f["grupo_F22"] for f in fichas if f["pasa_v1"] == "True" and f["anterior"] == "con precios en el original"
            and f["grupo_F22"] != GRUPOS[0][0]).most_common()),
        "empresas_desaparecidas_o_con_baja": len(emp),
        "estado_empresas": dict(Counter(e["estado"] for e in emp).most_common()),
        "E0001": dict(Counter(f["grupo_F22"] for f in fichas if f["operada_en_E0001"] == "True").most_common()),
    }
    (OUT / "resumen_supervivencia.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
