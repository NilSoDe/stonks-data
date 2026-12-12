"""Tarea xbrl_companyfacts: hechos XBRL de acciones y float (data.sec.gov/api/xbrl/companyfacts) por emisor.

Guarda en <salida>/xbrl/:
- hechos.csv.gz: una fila por hecho, sin deduplicar: cik, taxonomía, concepto, unidad, valor, inicio, fin (fecha de
  referencia), fy, fp, form, filed (fecha de presentación), accn y frame.
- registro_descargas.csv.gz: URL, estado HTTP (404 = el emisor no tiene XBRL), bytes y SHA-256.
"""
import json

from sec_comun import ClienteSEC, ciks_de_origen, escribir_csv_gz, sha256

CONCEPTOS = {("dei", "EntityCommonStockSharesOutstanding"), ("dei", "EntityPublicFloat"),
             ("us-gaap", "CommonStockSharesOutstanding")}


def main(par, salida, datos):
    cli = ClienteSEC()
    ciks = ciks_de_origen(datos, par["origen"], par["desde"], par["hasta"])
    d = salida / "xbrl"
    d.mkdir(parents=True)
    hechos, reg = [], []
    for cik in ciks:
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
        st, data, n = cli.get(url)
        reg.append([cik, url, st, len(data), sha256(data) if data else "", n])
        if st != 200:
            continue
        facts = json.loads(data).get("facts", {})
        for tax, concepto in sorted(CONCEPTOS):
            for unidad, lista in (facts.get(tax, {}).get(concepto, {}).get("units", {}) or {}).items():
                for h in lista:
                    hechos.append([cik, tax, concepto, unidad, h.get("val", ""), h.get("start", ""), h.get("end", ""),
                                   h.get("fy", ""), h.get("fp", ""), h.get("form", ""), h.get("filed", ""),
                                   h.get("accn", ""), h.get("frame", "")])
        del data
    escribir_csv_gz(d / "hechos.csv.gz", ["cik", "taxonomia", "concepto", "unidad", "valor", "inicio", "fin", "fy",
                                         "fp", "form", "filed", "accn", "frame"], hechos)
    escribir_csv_gz(d / "registro_descargas.csv.gz", ["cik", "url", "estado", "bytes", "sha256", "intentos"], reg)
    return {"ciks_pedidos": len(ciks), "ciks_con_xbrl": sum(1 for r in reg if r[2] == 200),
            "ciks_sin_xbrl_404": sum(1 for r in reg if r[2] == 404),
            "ciks_error": sum(1 for r in reg if r[2] not in (200, 404)), "hechos": len(hechos),
            "peticiones_http": cli.peticiones}
