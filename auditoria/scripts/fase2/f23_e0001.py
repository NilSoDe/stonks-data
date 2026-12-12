"""F2.3, paso 5: reconciliación de las 557 operaciones de E0001 con la identidad de F2.2 y el motor de señales.

Para cada operación: estado de identidad (546 con serie verificada, 10 dudosas, OGN truncada), si la ficha está en
v3c, estado y motivo en Stonks Reconstruido, si sigue siendo señal con analistas (la definición de E0001) y sin
analistas (Reconstruido principal), estado del filtro IWM y los pasos del puente que la cambian.

No incluye rentabilidades: las operaciones con identidad dudosa no se clasifican como ganadoras ni perdedoras.
Uso: python3 -I f23_e0001.py. Escribe en auditoria/fase2/f23/e0001/.
"""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F22 = REPO / "auditoria" / "fase2" / "f22"
F23 = REPO / "auditoria" / "fase2" / "f23"
OUT = F23 / "e0001"
VERIFICADA = ("válida con el símbolo declarado", "recuperada con otro símbolo del mismo CIK")


def leer(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", newline="") as f:
        return list(csv.DictReader(f))


def grupo(e):
    if e in VERIFICADA:
        return "identidad verificada"
    if e.startswith("identidad dudosa") or e.startswith("serie de otro emisor") or e.startswith("cubierta sin"):
        return "identidad dudosa"
    if "truncada" in e:
        return "serie truncada"
    return e or "sin estado"


def main():
    estado = {(r["mail"], r["ticker"]): r for r in leer(F22 / "precios" / "fichas_estado_precios.csv.gz")}
    puente = {(r["mail"], r["ticker"]): r for r in leer(F23 / "senales" / "puente_por_ficha.csv.gz")}
    sen = {(r["mail"], r["ticker"]): r for r in leer(F23 / "senales" / "senales_reconstruido_v3c.csv.gz")}
    rev = {(r["mail"], r["ticker"]): r for r in leer(F23 / "eventos" / "revision_saltos_y_eventos.csv") if r["origen"] == "E0001"}
    ops = leer(REPO / "auditoria" / "runs" / "E0001_original" / "operaciones.csv")
    filas = []
    for r in ops:
        k = (r["mail"], r["ticker"])
        e = estado.get(k, {})
        g = grupo(e.get("estado_precios_F22", ""))
        p = puente.get(k, {})
        s = sen.get(k)
        if g == "identidad verificada":
            if s and s["senal_principal"] == "True":
                trat = "sigue siendo señal en Reconstruido principal"
            elif s:
                trat = "no es señal en Reconstruido: " + (s["motivo"] or s["estado"])
            else:
                trat = "la ficha no está en v3c"
        elif g == "identidad dudosa":
            trat = "fuera del resultado principal (Stonks Sensibilidad); no se clasifica como ganadora ni perdedora"
        else:
            trat = "fuera del resultado principal; supervivencia (escenarios B y C)"
        filas.append({
            "mail": r["mail"], "ticker": r["ticker"], "entrada_E0001": r["entrada"], "cik": e.get("cik", ""),
            "estado_identidad_F22": e.get("estado_precios_F22", ""), "grupo_identidad": g,
            "simbolo_serie_F22": e.get("simbolo_serie_F22", ""), "en_v3c": p.get("en_v3c", ""),
            "estado_reconstruido": (s["estado"] + (": " + s["motivo"] if s["motivo"] and s["estado"] != "ok" else "")) if s else "",
            "senal_reconstruido_con_analistas": s["senal_con_analistas"] if s else "",
            "senal_reconstruido_principal": s["senal_principal"] if s else "",
            "estado_senal_principal": s["estado_senal_principal"] if s else "",
            "estado_senal_con_analistas_y_filtro_original": s["estado_senal_original_sin_confirmacion"] if s else "",
            "pasos_que_cambian_la_senal": p.get("pasos_que_cambian_la_senal", ""), "explicacion_puente": p.get("explicacion", ""),
            "revision_saltos_y_eventos": rev.get(k, {}).get("revision", ""), "tratamiento_F23": trat})
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "reconciliacion_E0001.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    ver = [f for f in filas if f["grupo_identidad"] == "identidad verificada"]
    res = {
        "operaciones": len(filas),
        "por_grupo_identidad": dict(sorted(Counter(f["grupo_identidad"] for f in filas).items())),
        "dudosas": sorted(f"{f['ticker']} {f['mail']}" for f in filas if f["grupo_identidad"] == "identidad dudosa"),
        "truncadas": sorted(f"{f['ticker']} {f['mail']}" for f in filas if f["grupo_identidad"] == "serie truncada"),
        "verificadas_en_v3c": sum(1 for f in ver if f["en_v3c"] == "True"),
        "verificadas_senal_con_analistas": sum(1 for f in ver if f["senal_reconstruido_con_analistas"] == "True"),
        "verificadas_senal_principal": sum(1 for f in ver if f["senal_reconstruido_principal"] == "True"),
        "verificadas_por_tratamiento": dict(Counter(f["tratamiento_F23"] for f in ver).most_common()),
        "verificadas_que_dejan_de_ser_senal_con_analistas_por_paso": dict(Counter(
            (f["pasos_que_cambian_la_senal"].split(";")[0] or "ninguno") for f in ver
            if f["senal_reconstruido_con_analistas"] != "True").most_common()),
        "estado_senal_principal_verificadas": dict(Counter(f["estado_senal_principal"] for f in ver
                                                           if f["senal_reconstruido_principal"] == "True").most_common()),
        "revision_saltos_y_eventos": dict(Counter(f["revision_saltos_y_eventos"] for f in filas).most_common()),
    }
    (OUT / "resumen_E0001.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
