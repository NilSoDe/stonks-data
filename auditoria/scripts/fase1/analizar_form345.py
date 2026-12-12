"""Cobertura, enmiendas, duplicidades e identidad (por CIK) de los Form 3/4/5 reconstruidos en la solicitud S0001.

Uso: python3 -I analizar_form345.py S0001
Escribe en auditoria/fase1/form345/. No agrega líneas: los recuentos describen, los ficheros conservan el detalle.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import DATOS, FASE1, cik, es_ordinaria, escribir_csv, escribir_json, fecha_sec, filas_gz, num, simbolo, tabla  # noqa: E402


def main(origen):
    out = FASE1 / "form345"
    res = {"origen": origen}
    # 1. Cobertura por trimestre (de zip.json)
    cob = []
    for d in sorted((DATOS / origen / "form345").iterdir()):
        z = json.loads((d / "zip.json").read_text())
        t = z["tablas"]
        cob.append({"trimestre": d.name, "url": next(i["url"] for i in z["intentos"] if i["zip_valido"]),
                    "bytes_zip": z["bytes"], "sha256_zip": z["sha256"], "formularios_zip": z["formularios_zip"],
                    "formularios_con_P": z["formularios_con_P"],
                    **{f"lineas_{k.lower()}_zip": v["filas_zip"] for k, v in t.items()},
                    **{f"lineas_{k.lower()}_guardadas": v["filas_guardadas"] for k, v in t.items()},
                    "filas_mal_formadas": sum(v["filas_mal_formadas_sin_comillas"] for v in t.values()),
                    "campos_que_empiezan_por_comilla": sum(v["campos_que_empiezan_por_comilla"] for v in t.values()),
                    "campos_comilla_nonderiv_trans": t["NONDERIV_TRANS"]["campos_que_empiezan_por_comilla"],
                    "campos_comilla_submission": t["SUBMISSION"]["campos_que_empiezan_por_comilla"],
                    "caracteres_sustituidos": sum(v["caracteres_sustituidos"] for v in t.values()),
                    "tiene_AFF10B5ONE": "AFF10B5ONE" in t["SUBMISSION"]["columnas"]})
    escribir_csv(out / "cobertura_trimestres.csv", cob)
    res["trimestres"] = len(cob)
    res["formularios_zip"] = sum(c["formularios_zip"] for c in cob)
    res["formularios_con_P"] = sum(c["formularios_con_P"] for c in cob)
    res["filas_mal_formadas"] = sum(c["filas_mal_formadas"] for c in cob)
    res["campos_que_empiezan_por_comilla_total"] = sum(c["campos_que_empiezan_por_comilla"] for c in cob)
    res["campos_comilla_nonderiv_trans"] = sum(c["campos_comilla_nonderiv_trans"] for c in cob)
    res["campos_comilla_submission"] = sum(c["campos_comilla_submission"] for c in cob)
    res["primer_trimestre_con_AFF10B5ONE"] = next((c["trimestre"] for c in cob if c["tiene_AFF10B5ONE"]), None)

    # 2. Formularios con compra: tipos, declarantes, líneas
    sub = {r["ACCESSION_NUMBER"]: r for r in tabla(origen, "SUBMISSION")}
    own = defaultdict(list)
    for r in tabla(origen, "REPORTINGOWNER"):
        own[r["ACCESSION_NUMBER"]].append(r)
    lin = list(tabla(origen, "NONDERIV_TRANS"))
    res["formularios_P_guardados"] = len(sub)
    res["tipos_formulario_P"] = dict(Counter(s["DOCUMENT_TYPE"] for s in sub.values()))
    res["declarantes_por_formulario_P"] = dict(sorted(Counter(len(own[a]) for a in sub).items()))
    res["formularios_P_conjuntos"] = sum(1 for a in sub if len(own[a]) > 1)
    res["lineas_nonderiv_trans_guardadas"] = len(lin)
    p = [r for r in lin if r["TRANS_CODE"].strip() == "P"]
    res["lineas_P"] = len(p)
    res["lineas_P_por_AD"] = dict(Counter(r["TRANS_ACQUIRED_DISP_CD"].strip() or "(vacío)" for r in p))
    res["lineas_P_por_directa_indirecta"] = dict(Counter(r["DIRECT_INDIRECT_OWNERSHIP"].strip() or "(vacío)" for r in p))
    res["lineas_P_por_clase"] = dict(Counter(es_ordinaria(r["SECURITY_TITLE"]) for r in p))
    res["lineas_P_sin_precio_o_cero"] = sum(1 for r in p if not num(r["TRANS_PRICEPERSHARE"]))
    res["lineas_P_sin_acciones_o_cero"] = sum(1 for r in p if not num(r["TRANS_SHARES"]))
    res["lineas_P_con_equity_swap"] = sum(1 for r in p if r["EQUITY_SWAP_INVOLVED"].strip() in ("1", "true", "Y"))
    por_acc = defaultdict(list)
    for r in p:
        por_acc[r["ACCESSION_NUMBER"]].append(r)
    res["formularios_P_mezcla_directa_indirecta"] = sum(1 for v in por_acc.values()
                                                        if len({r["DIRECT_INDIRECT_OWNERSHIP"].strip() for r in v}) > 1)
    res["formularios_P_varias_clases"] = sum(1 for v in por_acc.values()
                                             if len({r["SECURITY_TITLE"].strip().lower() for r in v}) > 1)
    res["formularios_P_con_lineas_no_P"] = len({r["ACCESSION_NUMBER"] for r in lin if r["TRANS_CODE"].strip() != "P"})
    aff = Counter(s.get("AFF10B5ONE", "").strip() or "(sin dato)" for s in sub.values())
    res["AFF10B5ONE_en_formularios_P"] = dict(aff)
    # líneas exactamente repetidas dentro del mismo formulario (todas las columnas salvo la clave interna)
    claves = Counter((r["ACCESSION_NUMBER"],) + tuple(v for k, v in r.items() if k not in ("NONDERIV_TRANS_SK", "_q"))
                     for r in lin)
    res["lineas_repetidas_en_el_mismo_formulario"] = sum(n - 1 for n in claves.values() if n > 1)

    # 3. Enmiendas: original buscado en el índice de TODOS los formularios (mismo emisor, declarante común y
    #    FILING_DATE del original = DATE_OF_ORIG_SUB de la enmienda)
    idx = defaultdict(list)
    for d in sorted((DATOS / origen / "form345").iterdir()):
        for r in filas_gz(d / "indice_formularios.csv.gz"):
            if r["DOCUMENT_TYPE"] in ("4", "5"):
                idx[(cik(r["ISSUERCIK"]), r["FILING_DATE"])].append(r["ACCESSION_NUMBER"])
    dec = defaultdict(set)
    for d in sorted((DATOS / origen / "form345").iterdir()):
        for r in filas_gz(d / "indice_declarantes.csv.gz"):
            dec[r["ACCESSION_NUMBER"]].add(r["RPTOWNERCIK"])
    enm = []
    for a, s in sub.items():
        if not s["DOCUMENT_TYPE"].endswith("/A"):
            continue
        cands = [o for o in idx.get((cik(s["ISSUERCIK"]), s["DATE_OF_ORIG_SUB"]), []) if dec[o] & dec[a]]
        enm.append({"accession_enmienda": a, "tipo": s["DOCUMENT_TYPE"], "emisor_cik": cik(s["ISSUERCIK"]),
                    "fecha_presentacion": s["FILING_DATE"], "fecha_original_declarada": s["DATE_OF_ORIG_SUB"],
                    "originales_encontrados": ";".join(cands), "n_originales": len(cands),
                    "original_tambien_con_P": any(o in sub for o in cands)})
    escribir_csv(out / "enmiendas_formularios_P.csv", enm)
    res["enmiendas_P"] = len(enm)
    res["enmiendas_P_sin_fecha_original"] = sum(1 for e in enm if not e["fecha_original_declarada"].strip())
    res["enmiendas_P_original_encontrado"] = sum(1 for e in enm if e["n_originales"] == 1)
    res["enmiendas_P_varios_originales_posibles"] = sum(1 for e in enm if e["n_originales"] > 1)
    res["enmiendas_P_original_no_encontrado"] = sum(1 for e in enm if e["n_originales"] == 0)
    res["enmiendas_P_cuyo_original_tambien_tiene_P"] = sum(1 for e in enm if e["original_tambien_con_P"])

    # 4. Duplicidades entre formularios: misma compra (emisor, fecha, acciones, precio, clase) en varios formularios
    g = defaultdict(list)
    for r in p:
        s = sub.get(r["ACCESSION_NUMBER"])
        if not s:
            continue
        k = (cik(s["ISSUERCIK"]), r["TRANS_DATE"].strip(), r["TRANS_SHARES"].strip(), r["TRANS_PRICEPERSHARE"].strip(),
             r["SECURITY_TITLE"].strip().lower())
        g[k].append(r["ACCESSION_NUMBER"])
    dup = []
    for k, accs in g.items():
        u = sorted(set(accs))
        if len(u) < 2:
            continue
        owners = [frozenset(dec[a]) for a in u]
        tipos = [sub[a]["DOCUMENT_TYPE"] for a in u]
        clase = ("enmienda" if any(t.endswith("/A") for t in tipos)
                 else "mismos declarantes" if len(set(owners)) == 1
                 else "declarantes que se solapan" if any(owners[i] & owners[j] for i in range(len(u)) for j in range(i + 1, len(u)))
                 else "declarantes distintos")
        dup.append({"emisor_cik": k[0], "fecha_operacion": k[1], "acciones": k[2], "precio": k[3], "clase_valor": k[4],
                    "n_formularios": len(u), "accessions": ";".join(u), "tipos": ";".join(tipos), "tipo_duplicidad": clase})
    escribir_csv(out / "duplicidades_entre_formularios.csv", dup)
    res["grupos_compra_repetida_entre_formularios"] = len(dup)
    res["grupos_por_tipo_duplicidad"] = dict(Counter(d["tipo_duplicidad"] for d in dup))

    # 5. Identidad por CIK según los propios formularios (todos los tipos, todos los trimestres)
    ide = defaultdict(lambda: {"desde": None, "hasta": None, "n": 0, "nombres": set()})
    for d in sorted((DATOS / origen / "form345").iterdir()):
        for r in filas_gz(d / "indice_formularios.csv.gz"):
            c = cik(r["ISSUERCIK"])
            fd = fecha_sec(r["FILING_DATE"])
            if c is None or fd is None:
                continue
            e = ide[(c, simbolo(r["ISSUERTRADINGSYMBOL"]))]
            e["desde"] = min(e["desde"] or fd, fd)
            e["hasta"] = max(e["hasta"] or fd, fd)
            e["n"] += 1
            if len(e["nombres"]) < 5:
                e["nombres"].add(r["ISSUERNAME"].strip())
    filas_id = [{"emisor_cik": c, "simbolo_declarado": s, "primera_presentacion": e["desde"], "ultima_presentacion": e["hasta"],
                 "n_formularios": e["n"], "nombres": " | ".join(sorted(e["nombres"]))} for (c, s), e in sorted(ide.items())]
    escribir_csv(out / "identidad_cik_simbolo_form345.csv", filas_id)
    por_cik = Counter(f["emisor_cik"] for f in filas_id)
    por_sim = defaultdict(set)
    for f in filas_id:
        if f["simbolo_declarado"] not in ("", "NONE", "N/A", "NA"):
            por_sim[f["simbolo_declarado"]].add(f["emisor_cik"])
    res["emisores_cik"] = len(por_cik)
    res["pares_cik_simbolo"] = len(filas_id)
    res["cik_con_varios_simbolos"] = sum(1 for n in por_cik.values() if n > 1)
    res["simbolos_con_varios_cik"] = sum(1 for v in por_sim.values() if len(v) > 1)
    res["formularios_simbolo_vacio_o_none"] = sum(f["n_formularios"] for f in filas_id
                                                  if f["simbolo_declarado"] in ("", "NONE", "N/A", "NA"))
    escribir_json(out / "resumen_form345.json", res)
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
