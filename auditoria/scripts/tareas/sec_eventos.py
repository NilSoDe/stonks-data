"""Tarea sec_eventos: eventos corporativos y de cotización en EDGAR para la identidad histórica (F2.2).

CIK consultados: los emisores con formularios de compra (P) presentados entre desde y hasta en la tarea de origen
(sec_form345), más los CIK que hoy tienen en la tabla ticker-CIK de la SEC (tarea de identidad, sec_submissions) un
símbolo que alguno de esos emisores declaró en sus formularios (posible reutilización de símbolo).

Guarda en <salida>/edgar_eventos/:
- eventos.csv.gz: presentaciones desde 2015 de los tipos de EVENTOS (fusiones, ofertas, registros en bolsa, bajas,
  salidas a bolsa, cambios de control) y los 8-K con alguno de los ITEMS_8K, con su hora de aceptación.
- entidades.csv.gz y nombres_anteriores.csv.gz: datos actuales y nombres anteriores de todos los CIK consultados.
- ciks_consultados.csv.gz: CIK y motivo (emisor con compras o dueño actual de un símbolo declarado).
- registro_descargas.csv.gz: URL, estado HTTP, bytes y SHA-256 de cada JSON.
"""
import json
from datetime import date

from sec_comun import ClienteSEC, ciks_de_origen, escribir_csv_gz, fecha_sec, leer_csv_gz, sha256

EVENTOS = {
    # fusiones, adquisiciones y ofertas
    "S-4", "S-4/A", "S-4POS", "F-4", "F-4/A", "425", "DEFM14A", "DEFM14C", "PREM14A", "PREM14C", "SC TO-T", "SC TO-T/A",
    "SC TO-I", "SC TO-I/A", "SC 14D9", "SC 14D9/A", "SC 13E3", "SC 13E3/A", "S-4MEF",
    # registro y baja en bolsa
    "8-A12B", "8-A12B/A", "8-A12G", "8-A12G/A", "10-12B", "10-12B/A", "10-12G", "10-12G/A",
    "25", "25-NSE", "25/A", "25-NSE/A", "15-12B", "15-12G", "15-15D", "15F-12B", "15F-12G", "15F-15D",
    "15-12B/A", "15-12G/A", "15-15D/A",
    # salidas a bolsa
    "S-1", "S-1/A", "F-1", "F-1/A", "424B1", "424B4", "S-11", "S-11/A", "EFFECT",
    # 8-K de sucesión o cambio de jurisdicción
    "8-K12B", "8-K12G3", "8-K12G3/A", "8-K15D5",
}
ITEMS_8K = {"1.03", "2.01", "3.01", "3.03", "5.01", "5.03"}
CAMPOS = ["accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "act", "fileNumber", "items",
          "size", "primaryDocument"]
INICIO = "2015-01-01"


def simbolos_de_origen(datos, origen, desde, hasta):
    d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)
    pares = set()
    for sub in sorted((datos / origen / "form345").glob("*/SUBMISSION.csv.gz")):
        cab, filas = leer_csv_gz(sub)
        i_f, i_c, i_s = cab.index("FILING_DATE"), cab.index("ISSUERCIK"), cab.index("ISSUERTRADINGSYMBOL")
        for f in filas:
            fd = fecha_sec(f[i_f])
            if fd and d0 <= fd <= d1 and f[i_c].strip().isdigit():
                pares.add((int(f[i_c]), f[i_s].strip().upper()))
    return pares


def filas_de(bloque, cik):
    n = len(bloque.get("accessionNumber", []))
    for j in range(n):
        form = bloque["form"][j]
        if (bloque.get("filingDate", [""] * n)[j] or "") < INICIO:
            continue
        items = {x.strip() for x in str(bloque.get("items", [""] * n)[j] or "").split(",")}
        if form in EVENTOS or (form in ("8-K", "8-K/A") and items & ITEMS_8K):
            yield [cik] + [str(bloque.get(c, [""] * n)[j]) for c in CAMPOS]


def main(par, salida, datos):
    cli = ClienteSEC()
    emisores = set(ciks_de_origen(datos, par["origen"], par["desde"], par["hasta"]))
    simbolos = {s for _, s in simbolos_de_origen(datos, par["origen"], par["desde"], par["hasta"]) if s}
    actuales = json.loads((datos / par["identidad"] / "edgar" / "company_tickers.json").read_text())
    duenos = {int(v["cik_str"]) for v in actuales.values() if str(v.get("ticker", "")).upper() in simbolos}
    motivo = {c: "emisor con compras" for c in emisores}
    for c in sorted(duenos - emisores):
        motivo[c] = "dueño actual de un símbolo declarado"
    d = salida / "edgar_eventos"
    d.mkdir(parents=True)
    ent, nombres, ev, reg = [], [], [], []
    for cik in sorted(motivo):
        url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
        st, data, n = cli.get(url)
        reg.append([cik, url, st, len(data), sha256(data) if data else "", n])
        if st != 200:
            continue
        j = json.loads(data)
        ent.append([cik, j.get("name", ""), j.get("entityType", ""), j.get("sic", ""), j.get("category", ""),
                    j.get("stateOfIncorporation", ""), ";".join(j.get("tickers") or []),
                    ";".join(x or "" for x in (j.get("exchanges") or []))])
        for fn in j.get("formerNames") or []:
            nombres.append([cik, fn.get("name", ""), fn.get("from", ""), fn.get("to", "")])
        ev.extend(filas_de(j.get("filings", {}).get("recent", {}), cik))
        for extra in j.get("filings", {}).get("files", []):
            if (extra.get("filingTo") or "9999") < INICIO:
                continue
            url2 = f"https://data.sec.gov/submissions/{extra['name']}"
            st2, data2, n2 = cli.get(url2)
            reg.append([cik, url2, st2, len(data2), sha256(data2) if data2 else "", n2])
            if st2 == 200:
                ev.extend(filas_de(json.loads(data2), cik))
    escribir_csv_gz(d / "ciks_consultados.csv.gz", ["cik", "motivo"], [[c, motivo[c]] for c in sorted(motivo)])
    escribir_csv_gz(d / "entidades.csv.gz", ["cik", "name", "entityType", "sic", "category", "stateOfIncorporation",
                                            "tickers", "exchanges"], ent)
    escribir_csv_gz(d / "nombres_anteriores.csv.gz", ["cik", "name", "from", "to"], nombres)
    escribir_csv_gz(d / "eventos.csv.gz", ["cik"] + CAMPOS, ev)
    escribir_csv_gz(d / "registro_descargas.csv.gz", ["cik", "url", "estado", "bytes", "sha256", "intentos"], reg)
    principales = [r for r in reg if r[1].endswith(f"CIK{r[0]:010d}.json")]
    return {"ciks_emisores": len(emisores), "ciks_duenos_de_simbolo": len(motivo) - len(emisores),
            "ciks_ok": len(ent), "ciks_fallidos": sum(1 for r in principales if r[2] != 200),
            "paginas_extra": len(reg) - len(principales),
            "paginas_extra_fallidas": sum(1 for r in reg if r not in principales and r[2] != 200),
            "eventos": len(ev), "peticiones_http": cli.peticiones}
