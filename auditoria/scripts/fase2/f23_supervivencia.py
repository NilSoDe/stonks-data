"""F2.3, paso 6: escenarios de supervivencia B y C a nivel de señal (F2.0, sección 4.9; condición adicional 1).

Fichas ausentes de Stonks Reconstruido v3c (sin evaluar por falta de datos): sin precio (con su causa: fusión u oferta,
quiebra, baja sin causa, sin evento), serie truncada e identidad dudosa. Las salidas a bolsa no cuentan: la regla de 22
sesiones del original las descarta igual con precios.

- Escenario B (sensibilidad conservadora): cada ficha ausente es señal con la probabilidad observada en las fichas
  evaluadas del mismo año y del mismo cuartil de importe comprado por los insiders (el único tamaño conocido sin
  precios; los cuartiles se fijan con todas las fichas de v3c, no con resultados).
- Escenario C (sensibilidad extrema): todas las fichas ausentes son señal.
En ambos se aplica el filtro IWM de 3 cierres en su día de entrada, que no necesita precios del valor.

Aquí solo se cuenta cuántas señales faltarían. La rentabilidad que se les asigna (percentil 25 en B; -25 %, -50 % y
-100 % en C) y el punto de equilibrio frente al comparador necesitan el motor de cartera: se calculan en F2.6. Las
señales observadas con eventos corporativos durante la tenencia se listan para la sensibilidad de salidas forzadas
de F2.4. Todo es Stonks Sensibilidad. Uso: python3 -I f23_supervivencia.py. Escribe en auditoria/fase2/f23/supervivencia/.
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

F23 = PER.salida("f23")
OUT = F23 / "supervivencia"


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def categoria(r):
    if r["estado"] != "pendiente":
        return None
    if r["motivo"] == "INVALID_ISSUER_IDENTITY":
        return "identidad dudosa"
    if r["motivo"] == "TRUNCATED_PRICE_SERIES":
        return "serie truncada"
    e = r["estado_identidad_F22"]
    if "fusión" in e:
        return "sin precio: fusión, adquisición u oferta"
    if "quiebra" in e:
        return "sin precio: quiebra"
    if "baja" in e:
        return "sin precio: baja sin causa estructurada"
    return "sin precio: sin evento SEC"


def cuartiles(v):
    v = sorted(v)
    return [v[int(len(v) * q)] for q in (0.25, 0.5, 0.75)]


def cubo(x, cortes):
    return sum(x >= c for c in cortes)  # 0..3


def main():
    sen = leer(F23 / "senales" / "senales_reconstruido_v3c.csv.gz")
    cortes = cuartiles([float(r["total_value"]) for r in sen])
    obs = defaultdict(lambda: [0, 0, 0])  # (año, cuartil) -> [evaluadas, señales principal, señales con analistas]
    for r in sen:
        if r["estado"] in ("ok", "descartada"):
            k = (r["mail"][:4], cubo(float(r["total_value"]), cortes))
            obs[k][0] += 1
            obs[k][1] += r["senal_principal"] == "True"
            obs[k][2] += r["senal_con_analistas"] == "True"
    filas, agg = [], defaultdict(lambda: Counter())
    for r in sen:
        c = categoria(r)
        if c is None:
            continue
        y, q = r["mail"][:4], cubo(float(r["total_value"]), cortes)
        n, sp, sa = obs[(y, q)]
        p_sp, p_sa = (sp / n, sa / n) if n else (0.0, 0.0)
        on = r["filtro_iwm_tres_cierres"] == "True"
        filas.append({"mail": r["mail"], "ticker": r["ticker"], "cik": r["cik"], "categoria": c, "año": y, "cuartil_importe": q + 1,
                      "total_value": r["total_value"], "prob_senal_principal_B": f"{p_sp:.6f}", "prob_senal_con_analistas_B": f"{p_sa:.6f}",
                      "filtro_iwm_tres_cierres": r["filtro_iwm_tres_cierres"], "dia_entrada": r["dia_entrada"]})
        for key in ((y, c), (y, "TOTAL"), ("TOTAL", c), ("TOTAL", "TOTAL")):
            a = agg[key]
            a["fichas"] += 1
            a["B_principal"] += p_sp
            a["B_con_analistas"] += p_sa
            a["B_principal_filtro_on"] += p_sp * on
            a["B_con_analistas_filtro_on"] += p_sa * on
            a["C"] += 1
            a["C_filtro_on"] += on
    OUT.mkdir(parents=True, exist_ok=True)
    _escribir_gz(OUT / "fichas_ausentes_escenarios.csv.gz", filas)
    observadas = defaultdict(Counter)
    for r in sen:
        for y in (r["mail"][:4], "TOTAL"):
            o = observadas[y]
            o["fichas"] += 1
            o["evaluadas"] += r["estado"] in ("ok", "descartada")
            o["senales_principal"] += r["senal_principal"] == "True"
            o["senales_principal_filtro_on"] += r["senal_principal"] == "True" and r["filtro_iwm_tres_cierres"] == "True"
            o["senales_con_analistas"] += r["senal_con_analistas"] == "True"
    tabla = []
    for (y, c), a in sorted(agg.items(), key=lambda kv: (kv[0][0] == "TOTAL", kv[0][0], kv[0][1] == "TOTAL", kv[0][1])):
        o = observadas[y]
        tabla.append({"año": y, "categoria": c, "fichas_ausentes": a["fichas"],
                      "B_senales_principal": round(a["B_principal"], 1), "B_senales_principal_filtro_on": round(a["B_principal_filtro_on"], 1),
                      "B_senales_con_analistas": round(a["B_con_analistas"], 1),
                      "C_senales": a["C"], "C_senales_filtro_on": a["C_filtro_on"],
                      "observadas_senales_principal": o["senales_principal"] if c == "TOTAL" else "",
                      "observadas_senales_principal_filtro_on": o["senales_principal_filtro_on"] if c == "TOTAL" else "",
                      "B_sobre_observadas_filtro_on": (f"{a['B_principal_filtro_on'] / o['senales_principal_filtro_on']:.3f}"
                                                       if c == "TOTAL" and o["senales_principal_filtro_on"] else ""),
                      "C_sobre_observadas_filtro_on": (f"{a['C_filtro_on'] / o['senales_principal_filtro_on']:.3f}"
                                                       if c == "TOTAL" and o["senales_principal_filtro_on"] else "")})
    with open(OUT / "escenarios_B_C_por_anio.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(tabla[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(tabla)
    probs = [{"año": y, "cuartil_importe": q + 1, "fichas_evaluadas": n, "senales_principal": sp, "senales_con_analistas": sa,
              "prob_principal": f"{sp / n:.4f}" if n else "", "prob_con_analistas": f"{sa / n:.4f}" if n else ""}
             for (y, q), (n, sp, sa) in sorted(obs.items())]
    with open(OUT / "probabilidad_observada_por_anio_y_cuartil.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(probs[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(probs)
    ev = [r for r in leer(F23 / "eventos" / "revision_saltos_y_eventos.csv") if r["origen"].startswith("Reconstruido")]
    res = {"cortes_cuartiles_importe_usd": cortes,
           "total": next(t for t in tabla if t["año"] == "TOTAL" and t["categoria"] == "TOTAL"),
           "por_categoria": {t["categoria"]: {k: t[k] for k in ("fichas_ausentes", "B_senales_principal_filtro_on", "C_senales_filtro_on")}
                             for t in tabla if t["año"] == "TOTAL" and t["categoria"] != "TOTAL"},
           "por_anio": {t["año"]: {k: t[k] for k in ("fichas_ausentes", "B_senales_principal_filtro_on", "C_senales_filtro_on",
                                                    "observadas_senales_principal_filtro_on", "B_sobre_observadas_filtro_on",
                                                    "C_sobre_observadas_filtro_on")}
                        for t in tabla if t["categoria"] == "TOTAL" and t["año"] != "TOTAL"},
           "senales_observadas_con_evento_corporativo_en_tenencia": sum(1 for r in ev if r["eventos_en_tenencia"]),
           "pendiente_para_F2.6": "rentabilidad asignada a las ausentes (B: percentil 25 observado; C: -25 %, -50 %, -100 %) y punto de equilibrio frente al comparador"}
    (OUT / "resumen_supervivencia_senales.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


def _escribir_gz(p, filas):
    import io
    with open(p, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
        t = io.TextIOWrapper(g, encoding="utf-8", newline="")
        w = csv.DictWriter(t, fieldnames=list(filas[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
        t.flush()
        t.detach()


if __name__ == "__main__":
    main()
