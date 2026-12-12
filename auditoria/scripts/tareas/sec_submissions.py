"""Tarea sec_submissions: JSON de EDGAR (data.sec.gov/submissions) de cada emisor con compras en la ventana.

Guarda en <salida>/edgar/:
- entidades.csv.gz: datos actuales del emisor (nombre, tickers, bolsas, SIC, tipo...).
- nombres_anteriores.csv.gz: nombres anteriores con fechas desde y hasta.
- presentaciones.csv.gz: formularios con su hora de aceptación. Formularios 3/4/5 solo si su accession está entre los
  formularios con compras de la tarea de origen; además bajas (25, 25-NSE, 15-12B/G, 15-15D y variantes F) e informes
  periódicos (10-K, 10-Q, 20-F, 40-F y enmiendas) para fechar los datos XBRL.
- registro_descargas.csv.gz: URL, estado HTTP, bytes y SHA-256 de cada JSON.
- company_tickers.json y company_tickers_exchange.json de la SEC (correspondencia actual ticker-CIK).
"""
import json
from datetime import date

from sec_comun import ClienteSEC, ciks_de_origen, escribir_csv_gz, leer_csv_gz, sha256

PROPIOS = {"3", "3/A", "4", "4/A", "5", "5/A"}
BAJAS = {"25", "25-NSE", "25/A", "25-NSE/A", "15-12B", "15-12G", "15-15D", "15F-12B", "15F-12G", "15F-15D",
         "15-12B/A", "15-12G/A", "15-15D/A"}
PERIODICOS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT", "10-QT"}
CAMPOS = ["accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "act", "fileNumber", "items",
          "size", "isXBRL", "isInlineXBRL", "primaryDocument"]


def accesiones_origen(datos, origen):
    acc = set()
    for sub in sorted((datos / origen / "form345").glob("*/SUBMISSION.csv.gz")):
        cab, filas = leer_csv_gz(sub)
        i = cab.index("ACCESSION_NUMBER")
        acc.update(f[i] for f in filas)
    return acc


def filas_de(bloque, cik, acc_p):
    n = len(bloque.get("accessionNumber", []))
    for j in range(n):
        form = bloque["form"][j]
        a = bloque["accessionNumber"][j]
        if (form in PROPIOS and a in acc_p) or form in BAJAS or form in PERIODICOS:
            yield [cik] + [str(bloque.get(c, [""] * n)[j]) for c in CAMPOS]


def main(par, salida, datos):
    cli = ClienteSEC()
    ciks = ciks_de_origen(datos, par["origen"], par["desde"], par["hasta"])
    acc_p = accesiones_origen(datos, par["origen"])
    d = salida / "edgar"
    d.mkdir(parents=True)
    ent, nombres, pres, reg = [], [], [], []
    inicio_hist = date(2017, 1, 1).isoformat()
    for cik in ciks:
        url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
        st, data, n = cli.get(url)
        reg.append([cik, url, st, len(data), sha256(data) if data else "", n])
        if st != 200:
            continue
        j = json.loads(data)
        ent.append([cik, j.get("name", ""), j.get("entityType", ""), j.get("sic", ""), j.get("sicDescription", ""),
                    j.get("category", ""), j.get("fiscalYearEnd", ""), j.get("stateOfIncorporation", ""),
                    ";".join(j.get("tickers") or []), ";".join(x or "" for x in (j.get("exchanges") or [])),
                    j.get("ownerOrg", "")])
        for fn in j.get("formerNames") or []:
            nombres.append([cik, fn.get("name", ""), fn.get("from", ""), fn.get("to", "")])
        pres.extend(filas_de(j.get("filings", {}).get("recent", {}), cik, acc_p))
        for extra in j.get("filings", {}).get("files", []):
            if (extra.get("filingTo") or "9999") < inicio_hist:
                continue
            url2 = f"https://data.sec.gov/submissions/{extra['name']}"
            st2, data2, n2 = cli.get(url2)
            reg.append([cik, url2, st2, len(data2), sha256(data2) if data2 else "", n2])
            if st2 == 200:
                pres.extend(filas_de(json.loads(data2), cik, acc_p))
    escribir_csv_gz(d / "entidades.csv.gz", ["cik", "name", "entityType", "sic", "sicDescription", "category",
                                            "fiscalYearEnd", "stateOfIncorporation", "tickers", "exchanges",
                                            "ownerOrg"], ent)
    escribir_csv_gz(d / "nombres_anteriores.csv.gz", ["cik", "name", "from", "to"], nombres)
    escribir_csv_gz(d / "presentaciones.csv.gz", ["cik"] + CAMPOS, pres)
    escribir_csv_gz(d / "registro_descargas.csv.gz", ["cik", "url", "estado", "bytes", "sha256", "intentos"], reg)
    extras = {}
    for nombre in ("company_tickers.json", "company_tickers_exchange.json"):
        st, data, n = cli.get(f"https://www.sec.gov/files/{nombre}")
        if st == 200:
            (d / nombre).write_bytes(data)
        extras[nombre] = {"estado": st, "bytes": len(data), "sha256": sha256(data) if data else ""}
    principales = [r for r in reg if r[1].endswith(f"CIK{r[0]:010d}.json")]
    return {"ciks_pedidos": len(ciks), "ciks_ok": len(ent), "ciks_fallidos": sum(1 for r in principales if r[2] != 200),
            "paginas_extra": len(reg) - len(principales), "paginas_extra_fallidas": sum(1 for r in reg if r not in principales and r[2] != 200),
            "presentaciones": len(pres), "nombres_anteriores": len(nombres), "accesiones_P_origen": len(acc_p),
            "ficheros_sec": extras, "peticiones_http": cli.peticiones}
