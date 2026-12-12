"""Reproduce la estrategia afinada con el motor ORIGINAL (backtest/afinar.py, commit 1ccd517) sin modificarlo.

Dos modos, cada uno en su propia carpeta de trabajo y de resultados (ninguno lee ni escribe las del otro):

  congelado       E0001. Todos los datos salen de la copia congelada (manifiesto verificado antes y después).
  descarga_nueva  E0002. Precios de una descarga nueva de Yahoo (descargar_precios.py). candidatas.json y meta.json
                  salen de la copia congelada porque en la Fase 0 no se vuelven a descargar (SEC y metadatos de
                  Yahoo se rehacen en fases posteriores). Las fichas se vuelven a puntuar con los precios nuevos.

Uso:
  python -I reproducir_original.py congelado <dir_congelado> <dir_trabajo_nuevo> <dir_resultados_nuevo> <ID>
  python -I reproducir_original.py descarga_nueva <dir_congelado> <dir_descarga> <dir_trabajo_nuevo> <dir_resultados_nuevo> <ID>

El código evaluado se extrae del tar congelado (git archive de 1ccd517), no del árbol de trabajo. Se comprueba que
afinar.py, simulate.py y scripts/ extraídos son idénticos byte a byte a los de 1ccd517 en Git.
Solo se añade instrumentación por fuera (run_registrado) y se exige que su curva sea idéntica a la de afinar.run().
"""
import csv
import hashlib
import importlib
import json
import platform
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
import manifest as MF  # noqa: E402
import registrar_experimento as RX  # noqa: E402

COMMIT_ORIGINAL = "1ccd51761677775972232b52cdca8c5c820cf431"
CONFIG = {"strat": "zona_rebote", "w": 0.02, "hold": 21, "regime": "iwm200", "stop": None, "idle": "spy_regime"}
DATOS_CONGELADOS = ["candidatas.json", "meta.json", "faltan.txt", "resultado.json", "puntuadas.json",
                    "afinado.json", "afinado_elegidas.json", "prices.pkl"]
CODIGO_CLAVE = ["backtest/afinar.py", "backtest/simulate.py", "scripts/signals.py", "scripts/render_mail.py"]


def sha(p):
    return MF.sha256(p)


def git_blob_sha256(ruta):
    """SHA-256 del fichero tal como está en el commit original de Git."""
    data = subprocess.run(["git", "show", f"{COMMIT_ORIGINAL}:{ruta}"], cwd=REPO, capture_output=True, check=True).stdout
    return hashlib.sha256(data).hexdigest()


def verificar_congelado(dir_cong):
    probs = MF.verificar(dir_cong, Path(dir_cong) / "MANIFEST_CONGELADO.csv")
    if probs:
        sys.exit("La copia congelada no cuadra con su manifiesto: " + "; ".join(probs))
    return {f["ruta"]: f["sha256"] for f in MF.leer(Path(dir_cong) / "MANIFEST_CONGELADO.csv")}


def extraer_codigo(dir_cong, src):
    with tarfile.open(Path(dir_cong) / "codigo" / "stonks-data_1ccd517.tar.gz") as t:
        miembros = [m for m in t.getmembers() if not (m.name == "backtest/out" or m.name.startswith("backtest/out/"))]
        t.extractall(src, members=miembros, filter="data")
    (src / "backtest" / "out").mkdir()  # vacía: los datos se copian después, verificados uno a uno
    comp = {}
    for ruta in CODIGO_CLAVE:
        a, b = sha(src / ruta), git_blob_sha256(ruta)
        if a != b:
            sys.exit(f"{ruta} extraído no coincide con Git {COMMIT_ORIGINAL}")
        comp[ruta] = a
    return comp


def run_registrado(AF, strat, w, hold, regime, stop, idle, a, b):
    """Copia literal del bucle de afinar.run() con registro de operaciones y del estado diario. No cambia nada."""
    import numpy as np
    pick = AF.SETS[strat]
    by_day = {}
    for s in AF.SIG:
        if a <= s["i0"] <= b and pick(s["o"]):
            by_day.setdefault(s["i0"], []).append(s)
    up = AF.REG[regime] if regime else AF.REG["spy200"]
    cash, pos, curve, ops, dias = AF.CAP, [], [], [], []
    for i in range(a, b + 1):
        aparcado = ""
        if i > a:
            if idle == "spy" or (idle == "spy_regime" and up[i - 1]):
                cash *= AF.spy_c[i] / AF.spy_c[i - 1]
                aparcado = "SPY"
            elif idle in ("bil", "spy_regime"):
                cash *= AF.bil_c[i] / AF.bil_c[i - 1]
                aparcado = "BIL"
        keep = []
        for p in pos:
            k = i - p["s"]["i0"]
            rel = p["s"]["path"][min(k, len(p["s"]["path"]) - 1)]
            if np.isnan(rel):
                rel = p["last"]
            p["last"] = rel
            if k >= hold or (stop is not None and rel / 1.0 <= 1 + stop):
                bruto = p["sh"] * rel * p["s"]["entry"] * (1 - AF.FEE)
                cash += bruto
                p["op"].update(salida=str(AF.CAL[i].date()), sesiones=k, rel_salida=rel, valor_salida=bruto,
                               pnl=bruto - p["op"]["importe"], ret=bruto / p["op"]["importe"] - 1, abierta=False)
                ops.append(p["op"])
            else:
                keep.append(p)
        pos = keep
        val = cash + sum(p["sh"] * p["last"] * p["s"]["entry"] for p in pos)
        compras_ok = not (regime and not up[max(i - 1, 0)])
        if compras_ok:
            for s in by_day.get(i, []):
                if any(p["s"]["sym"] == s["sym"] for p in pos):
                    continue
                amt = min(val * w, cash)
                if amt < val * w * 0.5:
                    continue
                cash -= amt
                o = s["o"]
                op = {"ticker": o["ticker"], "empresa": o.get("company"), "mail": o["mail_date"],
                      "entrada": str(AF.CAL[i].date()), "precio_entrada_ajustado": s["entry"], "importe": amt,
                      "estrellas": o.get("stars"), "from_high": o.get("from_high"), "upside": o.get("upside"),
                      "importe_nd": o.get("importe_nd"), "cap_calculada": o.get("market_cap_num"),
                      "float_pct_actual": o.get("float_pct")}
                pos.append({"s": s, "sh": amt * (1 - AF.FEE) / s["entry"], "op": op,
                            "last": s["path"][0] if not np.isnan(s["path"][0]) else 1.0})
        val = cash + sum(p["sh"] * p["last"] * p["s"]["entry"] for p in pos)
        curve.append(val)
        dias.append({"fecha": str(AF.CAL[i].date()), "patrimonio_usd": val, "efectivo_usd": cash,
                     "posiciones_usd": val - cash, "n_posiciones": len(pos), "filtro_iwm_verde": bool(up[i]),
                     "compras_permitidas": bool(compras_ok), "efectivo_aparcado_en": aparcado})
    for p in pos:
        v = p["sh"] * p["last"] * p["s"]["entry"]
        p["op"].update(salida="", sesiones=b - p["s"]["i0"], rel_salida=p["last"], valor_salida=v,
                       pnl=v - p["op"]["importe"], ret=v / p["op"]["importe"] - 1, abierta=True)
        ops.append(p["op"])
    return curve, ops, dias


def escribir_csv(path, filas):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(filas[0]))
        w.writeheader()
        w.writerows(filas)


def metricas(AF, curve):
    import numpy as np
    import pandas as pd
    c = pd.Series(curve, index=AF.CAL[:len(curve)])
    st = AF.stats(c)
    yrs = (c.index[-1] - c.index[0]).days / 365.25
    dd = c / c.cummax() - 1
    valle = dd.idxmin()
    pico = c[:valle].idxmax()
    r = c.pct_change().dropna()
    return {
        "final_declarado_por_stats": st["final"], "cagr_declarado_por_stats": st["cagr"],
        "final_real_usd": float(c.iloc[-1]), "patrimonio_primer_dia_usd": float(c.iloc[0]),
        "cagr_real_desde_10000": float((c.iloc[-1] / AF.CAP) ** (1 / yrs) - 1),
        "max_dd": st["dd"], "dd_pico": str(pico.date()), "dd_valle": str(valle.date()), "calmar_stats": st["calmar"],
        "vol_anual": float(r.std() * np.sqrt(252)), "sharpe_rf0_diario": float(r.mean() / r.std() * np.sqrt(252)),
        "sesiones": len(c), "primer_dia": str(c.index[0].date()), "ultimo_dia": str(c.index[-1].date()), "anios": yrs,
    }


def main():
    modo = sys.argv[1]
    if modo == "congelado":
        dir_cong, trabajo, salida, rid = map(str, sys.argv[2:6])
        dir_desc = None
    elif modo == "descarga_nueva":
        dir_cong, dir_desc, trabajo, salida, rid = map(str, sys.argv[2:7])
    else:
        sys.exit("modo desconocido")
    trabajo, salida = Path(trabajo), Path(salida)
    for d in (trabajo, salida):
        if d.exists():
            sys.exit(f"{d} ya existe: cada ejecución usa carpetas nuevas")
    if any(p["id"] == rid for p in RX.leer()):
        sys.exit(f"{rid} ya está en el registro")
    t0 = datetime.now(timezone.utc)
    commit_aud, sucio = RX.estado_git(REPO)
    cong = verificar_congelado(dir_cong)
    trabajo.mkdir(parents=True)
    salida.mkdir(parents=True)
    src = trabajo / "src"
    cod = extraer_codigo(dir_cong, src)
    out = src / "backtest" / "out"
    if modo == "congelado":
        for n in DATOS_CONGELADOS:
            shutil.copyfile(Path(dir_cong) / "datos" / n, out / n)
            if sha(out / n) != cong[f"datos/{n}"]:
                sys.exit(f"{n} restaurado no coincide con el manifiesto")
    else:
        for n in ("candidatas.json", "meta.json"):
            shutil.copyfile(Path(dir_cong) / "datos" / n, out / n)
            if sha(out / n) != cong[f"datos/{n}"]:
                sys.exit(f"{n} restaurado no coincide con el manifiesto")
        shutil.copyfile(Path(dir_desc) / "prices.pkl", out / "prices.pkl")
    sys.path.insert(0, str(src / "backtest"))
    SIM = importlib.import_module("simulate")
    assert Path(SIM.__file__).resolve().parent == (src / "backtest").resolve()
    cands, prices, meta = SIM.load()
    sc = SIM.score_all(cands, prices, meta)
    texto_sc = json.dumps(sc, ensure_ascii=False, default=str)
    sha_sc = hashlib.sha256(texto_sc.encode()).hexdigest()
    comprob = {"codigo_identico_a_git": cod, "rama_auditoria_commit": commit_aud, "arbol_sucio": sucio}
    if modo == "congelado":
        comprob["repuntuacion_identica_a_puntuadas_congelado"] = sha_sc == cong["datos/puntuadas.json"]
        if sha_sc != cong["datos/puntuadas.json"]:
            comprob["repuntuacion_igual_semanticamente"] = json.loads(texto_sc) == json.loads((out / "puntuadas.json").read_text())
    else:
        (out / "puntuadas.json").write_text(texto_sc)
        comprob["puntuadas_nuevas_sha256"] = sha_sc
    del prices
    entradas = MF.crear(out, salida / "manifiesto_entradas.csv")
    AF = importlib.import_module("afinar")
    assert Path(AF.__file__).resolve().parent == (src / "backtest").resolve()
    import numpy as np
    a, b = 0, AF.N - 1
    c_orig, expo, ntr = AF.run(CONFIG["strat"], CONFIG["w"], CONFIG["hold"], CONFIG["regime"], CONFIG["stop"],
                               CONFIG["idle"], a, b)
    curve, ops, dias = run_registrado(AF, CONFIG["strat"], CONFIG["w"], CONFIG["hold"], CONFIG["regime"],
                                      CONFIG["stop"], CONFIG["idle"], a, b)
    comprob["instrumentacion_curva_identica"] = bool(np.array_equal(np.array(curve), c_orig.to_numpy()))
    if not comprob["instrumentacion_curva_identica"]:
        sys.exit("La instrumentación no reproduce la curva de afinar.run(): se detiene")
    m = metricas(AF, curve)
    m.update(exposicion_media_senales=expo, n_compras=ntr, n_cerradas=sum(not o["abierta"] for o in ops),
             n_abiertas_al_final=sum(o["abierta"] for o in ops), n_senales_precalculadas=len(AF.SIG),
             n_senales_zona_en_periodo=sum(1 for s in AF.SIG if AF.SETS[CONFIG["strat"]](s["o"])),
             pnl_cerradas_usd=sum(o["pnl"] for o in ops if not o["abierta"]),
             pnl_abiertas_usd=sum(o["pnl"] for o in ops if o["abierta"]))
    m["spy_compra_y_mantiene"] = AF.spy_stats(a, b)
    m["spy_con_filtro_iwm200_y_bil"] = AF.spy_stats(a, b, regime="iwm200")
    if modo == "congelado":
        decl = json.loads((out / "afinado_elegidas.json").read_text())["zona2_iwm_spy"]
        fila = [r for r in json.loads((out / "afinado.json").read_text())["grid"]
                if all(r[k] == v for k, v in CONFIG.items())][0]
        comprob["igual_a_afinado_elegidas"] = {k: m[k2] == decl[k] for k, k2 in
                                               (("final", "final_declarado_por_stats"), ("cagr", "cagr_declarado_por_stats"),
                                                ("dd", "max_dd"), ("calmar", "calmar_stats"))}
        comprob["igual_a_afinado_elegidas"]["n"] = ntr == decl["n"]
        comprob["igual_a_afinado_elegidas"]["expo_senal"] = expo == decl["expo_senal"]
        comprob["igual_a_fila_afinado_json"] = {"all_final": m["final_declarado_por_stats"] == fila["all_final"],
                                                "all_dd": m["max_dd"] == fila["all_dd"], "all_n": ntr == fila["all_n"]}
        comprob["valores_declarados"] = {"final": decl["final"], "cagr": decl["cagr"], "dd": decl["dd"], "n": decl["n"]}
    escribir_csv(salida / "curva_diaria.csv", dias)
    escribir_csv(salida / "operaciones.csv", sorted(ops, key=lambda o: (o["entrada"], o["ticker"])))
    entorno = {"python": platform.python_version(), "sistema": platform.platform(),
               **{p: importlib.import_module(p).__version__ for p in ("pandas", "numpy")}}
    t1 = datetime.now(timezone.utc)
    res = {"id": rid, "modo": modo, "inicio_utc": t0.isoformat(timespec="seconds"), "fin_utc": t1.isoformat(timespec="seconds"),
           "config": CONFIG, "metricas": m, "comprobaciones": comprob, "entorno": entorno,
           "codigo_evaluado_commit": COMMIT_ORIGINAL}
    (salida / "metricas.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    script_sha = sha(Path(__file__))
    RX.registrar({
        "id": rid, "utc": t0.isoformat(timespec="seconds"), "commit_auditoria": commit_aud, "arbol_sucio": sucio,
        "commit_codigo_evaluado": COMMIT_ORIGINAL, "script": f"auditoria/scripts/{Path(__file__).name} {modo}",
        "script_sha256": script_sha, "hash_datos": RX.hash_manifiesto(entradas),
        "manifiesto_datos": str(salida.relative_to(REPO) / "manifiesto_entradas.csv"),
        "parametros": CONFIG, "universo": "candidatas.json (Form 4 compras EE. UU., SEC Form 345) filtradas por signals.py; estrategia zona_rebote",
        "periodo": f"{m['primer_dia']} a {m['ultimo_dia']}", "benchmark": "SPY compra y mantiene; SPY/BIL con filtro IWM>SMA200",
        "costes": "FEE=0,10 % por lado (motor original); sin comisión fija; USD",
        "metricas": {k: m[k] for k in ("final_declarado_por_stats", "final_real_usd", "cagr_real_desde_10000", "max_dd",
                                       "n_compras", "exposicion_media_senales")},
        "ruta_resultados": str(salida.relative_to(REPO)), "estado": "ok",
        "notas": "precios congelados" if modo == "congelado" else "precios de descarga nueva; candidatas y meta congeladas"})
    print(json.dumps({"id": rid, "final_stats": m["final_declarado_por_stats"], "final_real": m["final_real_usd"],
                      "dd": m["max_dd"], "n": ntr, "comprobaciones": comprob}, default=str, indent=1))


if __name__ == "__main__":
    main()
