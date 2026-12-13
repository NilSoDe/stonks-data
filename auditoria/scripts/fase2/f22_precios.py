"""F2.2, puntos 3 a 6: series de precios congeladas, splits y dividendos, identidad de cada serie, fichas sin precios,
clases inciertas y supervivencia.

Entrada privada: la descarga congelada de Yahoo (f22_precios_descarga.py), carpeta <yahoo>/crudo/*.json.gz.
Entradas públicas: salidas de F2.1 (líneas P clasificadas, fichas por versión), identidad de F2.2 y listas de F2.0.

Precio nominal y ajustado (se guardan por separado):
- Yahoo sirve el cierre, la apertura, el máximo y el mínimo AJUSTADOS POR SPLITS posteriores (no por dividendos), el
  volumen multiplicado por esos mismos splits, y un cierre ajustado por splits y dividendos.
- Nominal = precio de Yahoo x producto de las razones de los splits con fecha posterior. Volumen nominal = volumen de
  Yahoo / ese producto. Dividendo nominal = dividendo de Yahoo x ese producto en su fecha ex.
- Cada split se verifica con el precio nominal: el salto del día del split debe parecerse a la razón declarada.

Salidas privadas (no entran en el repositorio público) en <privado>/:
- series/<símbolo>.csv.gz: fecha, OHLC y volumen nominales, cierre de Yahoo ajustado por splits, cierre ajustado por
  splits y dividendos, factor de splits posterior.
- registro_dividendos.csv.gz: símbolo, fecha ex, dividendo de Yahoo y dividendo nominal.
Salidas públicas (sin precios) en auditoria/fase2/f22/precios/:
- metadatos_series.csv.gz, registro_splits.csv.gz, dividendos_por_simbolo.csv.gz, saltos_sin_split.csv.gz,
  identidad_series.csv.gz, fichas_estado_precios.csv.gz, clases_resueltas.csv.gz, fin_de_series_y_eventos.csv.gz,
  resumen_precios.json, y MANIFEST_PRECIOS_F22.csv (hash de cada fichero crudo y de cada serie privada).

Uso: python3 -I f22_precios.py <yahoo>[,<yahoo_reintento>...] <privado>
"""
import csv
import gzip
import hashlib
import json
import math
import re
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "auditoria"))
from motor import reglas_originales as R  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import periodo as PER  # noqa: E402

F21 = PER.salida("f21")
F22 = PER.salida("f22")
OUT = F22 / "precios"
FIN_DESCARGA = PER.fecha("fin_descarga_yahoo")
BANDA_ESTRICTA = (0.80, 1.25)   # precio del Form 4 / cierre nominal del día
BANDA_AMPLIA = (0.67, 1.50)     # la de la Fase 1 (F1-07)
INICIO_UTIL = PER.P["inicio_util_precios"]
NO_ORDINARIA = re.compile(r"-(W|WS|WT|U|UN|R|RT|P|P[A-Z])$")


def _c(v):
    if isinstance(v, float):
        v = repr(round(v, 6)) if math.isfinite(v) else ""
    s = "" if v is None else str(v)
    return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ',"\n') else s


def escribir(ruta, filas, campos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = "\n".join([",".join(campos)] + [",".join(_c(f.get(c)) for c in campos) for f in filas]) + "\n"
    if ruta.name.endswith(".gz"):
        with open(ruta, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as g:
            g.write(texto.encode())
    else:
        ruta.write_text(texto)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def leer(p):
    with gzip.open(p, "rt", newline="") as f:
        yield from csv.DictReader(f)


def norm(s):
    return re.sub(r"[.\-/]", "-", (s or "").upper())


def parsear(sym, data):
    """Devuelve (meta, filas, splits, dividendos) o (meta|None, [], [], []) si no hay serie."""
    j = json.loads(data)
    res = (j.get("chart") or {}).get("result")
    if not res:
        err = (j.get("chart") or {}).get("error") or {}
        return {"error": err.get("description", "sin resultado")}, [], [], []
    r = res[0]
    meta = r.get("meta", {})
    off = int(meta.get("gmtoffset") or 0)
    ts = r.get("timestamp") or []
    q = (r.get("indicators", {}).get("quote") or [{}])[0]
    adj = ((r.get("indicators", {}).get("adjclose") or [{}])[0]).get("adjclose") or [None] * len(ts)
    ev = r.get("events") or {}
    splits = sorted(((datetime.fromtimestamp(int(k) + off, timezone.utc).date(), float(v["numerator"]), float(v["denominator"]))
                     for k, v in (ev.get("splits") or {}).items() if v.get("numerator") and v.get("denominator")))
    divs = sorted(((datetime.fromtimestamp(int(k) + off, timezone.utc).date(), float(v["amount"]))
                   for k, v in (ev.get("dividends") or {}).items() if v.get("amount") is not None))
    filas = {}
    for i, t in enumerate(ts):
        c = q.get("close", [None] * len(ts))[i]
        if c is None or c <= 0:
            continue
        d = datetime.fromtimestamp(int(t) + off, timezone.utc).date()
        filas[d] = (q.get("open", [None])[i] if q.get("open") else None, q.get("high", [None])[i] if q.get("high") else None,
                    q.get("low", [None])[i] if q.get("low") else None, c,
                    q.get("volume", [None])[i] if q.get("volume") else None, adj[i])
    return meta, sorted(filas.items()), splits, divs


def factor_posterior(splits):
    """Función fecha -> producto de num/den de los splits con fecha > fecha."""
    fechas = [s[0] for s in splits]
    acum = [1.0] * (len(splits) + 1)
    for i in range(len(splits) - 1, -1, -1):
        acum[i] = acum[i + 1] * splits[i][1] / splits[i][2]

    def f(d):
        return acum[bisect_right(fechas, d)]
    return f


class Serie:
    __slots__ = ("sym", "fechas", "nom", "meta")

    def __init__(self, sym, fechas, nom, meta):
        self.sym, self.fechas, self.nom, self.meta = sym, fechas, nom, meta

    def en(self, d, tolerancia=3):
        """(open, high, low, close) nominales del último día cotizado <= d, si está a <= tolerancia días."""
        i = bisect_right(self.fechas, d) - 1
        if i < 0 or (d - self.fechas[i]).days > tolerancia:
            return None
        return self.nom[i]

    @property
    def inicio(self):
        return self.fechas[0] if self.fechas else None

    @property
    def fin(self):
        return self.fechas[-1] if self.fechas else None


def coherencia(precio, ohlc):
    if not precio or not ohlc or not ohlc[3]:
        return None
    r = precio / ohlc[3]
    lo = min(x for x in (ohlc[0], ohlc[2], ohlc[3]) if x) if any(ohlc[:3]) else ohlc[3]
    hi = max(x for x in (ohlc[0], ohlc[1], ohlc[3]) if x) if any(ohlc[:3]) else ohlc[3]
    if lo * 0.97 <= precio <= hi * 1.03:
        return "en rango del día", r
    if BANDA_ESTRICTA[0] <= r <= BANDA_ESTRICTA[1]:
        return "cercano", r
    if BANDA_AMPLIA[0] <= r <= BANDA_AMPLIA[1]:
        return "banda amplia", r
    return "incoherente", r


def main(yahoo, privado):
    dirs = [Path(x) for x in str(yahoo).split(",")]
    privado = Path(privado)
    if (privado / "series").exists():
        sys.exit(f"{privado}/series ya existe: no sobrescribo")
    (privado / "series").mkdir(parents=True)
    regs = [{r["simbolo_yahoo"]: r for r in csv.DictReader(open(d / "registro.csv", newline=""))} for d in dirs]
    reg = regs[0]
    meta_f, split_f, div_priv, div_pub, saltos, man = [], [], [], [], [], []
    series = {}
    for sym in sorted(reg):
        # si el símbolo se descargó más de una vez (reintento de respuestas truncadas), se usa la respuesta con más
        # sesiones; todas quedan congeladas y en el manifiesto
        opciones = []
        for d, rg in zip(dirs, regs):
            p = d / "crudo" / f"{sym}.json.gz"
            if sym in rg and p.exists():
                man.append({"rol": f"respuesta cruda de Yahoo (privada, {d.name})", "ruta": f"{d.name}/crudo/{sym}.json.gz",
                            "sha256": sha(p)})
                opciones.append((d, rg[sym], parsear(sym, gzip.decompress(p.read_bytes()))))
        r0 = reg[sym]
        fila = {"simbolo_yahoo": sym, "estado_http": r0["estado"], "sha256_respuesta": r0["sha256"],
                "descargado_utc": r0["descargado_utc"]}
        if not opciones:
            fila["estado_serie"] = "sin respuesta guardada"
            meta_f.append(fila)
            continue
        d_el, r_el, (meta, filas, splits, divs) = max(opciones, key=lambda o: (len(o[2][1]), -dirs.index(o[0])))
        fila.update(descarga_elegida=d_el.name, sha256_respuesta=r_el["sha256"], descargado_utc=r_el["descargado_utc"])
        if not filas:
            fila.update(estado_serie="Yahoo no sirve serie", error_yahoo=meta.get("error", ""))
            meta_f.append(fila)
            continue
        F = factor_posterior(splits)
        fechas, nom, out = [], [], []
        for d, (o, h, l, c, v, a) in filas:
            f = F(d)
            no = tuple(x * f if x else None for x in (o, h, l, c))
            fechas.append(d)
            nom.append(no)
            out.append({"fecha": d, "open_nominal": no[0], "high_nominal": no[1], "low_nominal": no[2],
                        "close_nominal": no[3], "volumen_nominal": round(v / f) if v else "",
                        "close_ajustado_splits": c, "close_ajustado_splits_dividendos": a, "factor_splits_posterior": f})
        series[sym] = Serie(sym, fechas, nom, meta)
        ps = privado / "series" / f"{sym}.csv.gz"
        escribir(ps, out, list(out[0].keys()))
        man.append({"rol": "serie derivada (privada)", "ruta": f"series/{sym}.csv.gz", "sha256": sha(ps)})
        # verificación de splits con el precio nominal
        idx = {d: i for i, d in enumerate(fechas)}
        for d, n_, den in splits:
            i = bisect_right(fechas, d - timedelta(days=1)) - 1
            j = idx.get(d) if d in idx else (bisect_right(fechas, d) if bisect_right(fechas, d) < len(fechas) else None)
            esperado = den / n_
            obs = nom[j][3] / nom[i][3] if i is not None and i >= 0 and j is not None and j < len(nom) else None
            ok = obs is not None and 0.5 * esperado <= obs <= 2 * esperado
            split_f.append({"simbolo_yahoo": sym, "fecha": d, "numerador": n_, "denominador": den,
                            "razon": f"{n_:g}:{den:g}", "salto_nominal_esperado": esperado,
                            "salto_nominal_observado": obs if obs else "",
                            "verificado_con_precio": "sí" if ok else ("sin datos alrededor" if obs is None else "no")})
        for d, a in divs:
            div_priv.append({"simbolo_yahoo": sym, "fecha_ex": d, "dividendo_yahoo": a, "dividendo_nominal": a * F(d),
                             "fecha_pago": "no disponible en Yahoo"})
        div_pub.append({"simbolo_yahoo": sym, "dividendos": len(divs), "primero": divs[0][0] if divs else "",
                        "ultimo": divs[-1][0] if divs else ""})
        # saltos sin split (posible split no registrado o error de datos) en el cierre ajustado por splits
        split_d = {d for d, _, _ in splits}
        for i in range(1, len(filas)):
            c0, c1 = filas[i - 1][1][3], filas[i][1][3]
            ratio = c1 / c0
            if (ratio > 2.5 or ratio < 0.4) and filas[i][0] not in split_d and filas[i][0] >= INICIO_UTIL:
                saltos.append({"simbolo_yahoo": sym, "fecha": filas[i][0], "razon_cierre": ratio})
        # huecos y continuidad
        dias = [(fechas[i] - fechas[i - 1]).days for i in range(1, len(fechas))]
        fila.update(estado_serie="serie", nombre_yahoo=meta.get("longName") or meta.get("shortName") or "",
                    bolsa_yahoo=meta.get("fullExchangeName") or meta.get("exchangeName") or "",
                    tipo_instrumento=meta.get("instrumentType", ""), divisa=meta.get("currency", ""),
                    primera_negociacion_yahoo=datetime.fromtimestamp(meta["firstTradeDate"], timezone.utc).date()
                    if meta.get("firstTradeDate") else "",
                    primer_dia=fechas[0], ultimo_dia=fechas[-1], sesiones=len(fechas),
                    huecos_mas_de_7_dias=sum(1 for x in dias if x > 7), hueco_maximo_dias=max(dias) if dias else 0,
                    splits=len(splits), dividendos=len(divs),
                    termina_antes_del_fin_de_la_descarga=fechas[-1] < FIN_DESCARGA - timedelta(days=7))
        meta_f.append(fila)
    cm = ["simbolo_yahoo", "estado_http", "estado_serie", "error_yahoo", "nombre_yahoo", "bolsa_yahoo", "tipo_instrumento",
          "divisa", "primera_negociacion_yahoo", "primer_dia", "ultimo_dia", "sesiones", "huecos_mas_de_7_dias",
          "hueco_maximo_dias", "splits", "dividendos", "termina_antes_del_fin_de_la_descarga", "descarga_elegida",
          "sha256_respuesta", "descargado_utc"]
    escribir(OUT / "metadatos_series.csv.gz", meta_f, cm)
    escribir(OUT / "registro_splits.csv.gz", split_f, list(split_f[0].keys()))
    escribir(OUT / "dividendos_por_simbolo.csv.gz", div_pub, list(div_pub[0].keys()))
    escribir(OUT / "saltos_sin_split.csv.gz", saltos, ["simbolo_yahoo", "fecha", "razon_cierre"])
    escribir(privado / "registro_dividendos.csv.gz", div_priv, list(div_priv[0].keys()))
    print(f"series: {len(series)}", file=sys.stderr, flush=True)

    # --- identidad de cada serie: coherencia del precio de los Form 4 del CIK con el cierre nominal ---
    ident = {}
    for r in leer(F22 / "identidad" / "identidad_historica_cik_ticker.csv.gz"):
        ident.setdefault(int(r["cik"]), []).append(r)
    lineas_cik = defaultdict(list)
    lineas_por_id = {}
    with gzip.open(F21 / "lineas_P_clasificadas.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            if r["tabla"] != "ND" or not r["emisor_cik"] or not r["precio"] or not r["fecha_operacion"]:
                continue
            try:
                pr = float(r["precio"])
            except ValueError:
                continue
            if pr <= 0:
                continue
            x = {"id": r["id_linea"], "cik": int(r["emisor_cik"]), "sim": norm(r["simbolo_declarado"]),
                 "fecha": date.fromisoformat(r["fecha_operacion"]), "pres": date.fromisoformat(r["fecha_presentacion"]),
                 "precio": pr, "categoria": r["categoria"], "familia": r["familia"], "letra": r["letra_clase"],
                 "titulo": r["titulo_valor"], "v1": r["incluida_v1"] == "True"}
            lineas_cik[x["cik"]].append(x)
            lineas_por_id[x["id"]] = x
    actual_dueno = {}
    ct = json.loads((PER.datos("presentaciones") / "edgar" / "company_tickers.json").read_text())
    for v in ct.values():
        actual_dueno[norm(v["ticker"])] = int(v["cik_str"])
    id_rows = []
    cache_ident = {}

    def ident_serie(cik, sym):
        k = (cik, sym)
        if k in cache_ident:
            return cache_ident[k]
        s = series.get(sym)
        if s is None:
            cache_ident[k] = None
            return None
        c = Counter()
        for x in lineas_cik.get(cik, []):
            if x["familia"] not in ("ordinaria", "ADS/ADR", "participación cotizada (LP/trust)"):
                continue
            if x["categoria"] == "ordinaria de otra clase":
                continue
            ohlc = s.en(x["fecha"])
            co = coherencia(x["precio"], ohlc)
            if co:
                c[co[0]] += 1
        n = sum(c.values())
        buenas = c["en rango del día"] + c["cercano"]
        if n == 0:
            veredicto = "sin compras del CIK en el periodo de la serie"
        elif buenas / n >= 0.8:
            veredicto = "serie del emisor"
        elif buenas / n >= 0.5:
            veredicto = "probable serie del emisor"
        elif (c["en rango del día"] + c["cercano"] + c["banda amplia"]) / n >= 0.5:
            veredicto = "dudosa"
        else:
            veredicto = "serie de otro emisor o con precios incoherentes"
        out = {"cik": cik, "simbolo_yahoo": sym, "lineas_comparadas": n, "en_rango_del_dia": c["en rango del día"],
               "cercanas": c["cercano"], "banda_amplia": c["banda amplia"], "incoherentes": c["incoherente"],
               "veredicto": veredicto, "nombre_yahoo": s.meta.get("longName") or s.meta.get("shortName") or "",
               "dueno_actual_sec": actual_dueno.get(sym, ""), "inicio_serie": s.inicio, "fin_serie": s.fin}
        cache_ident[k] = out
        id_rows.append(out)
        return out

    def ysym(s):
        return norm(s) if s not in ("CSPX.L", "SXR8.DE", "IB01.L") else s

    # --- estado de precios de cada ficha ---
    sin_precio_f1 = {(r["mail"], r["ticker"]): r["motivo_yahoo"] for r in csv.DictReader(open(REPO / "auditoria" / "fase1" / "identidad" / "fichas_sin_precios_motivo_yahoo.csv"))}
    corta_f20 = {(r["mail"], r["ticker"]): r["clasificacion"] for r in csv.DictReader(open(REPO / "auditoria" / "fase2" / "f20" / "fichas_historia_corta_clasificadas.csv"))}
    eventos = defaultdict(list)
    for r in leer(F22 / "identidad" / "eventos_corporativos.csv.gz"):
        eventos[int(r["cik"])].append(r)
    primera_decl = {}
    for r in leer(F22 / "identidad" / "simbolos_declarados_por_cik.csv.gz"):
        c = int(r["cik"])
        primera_decl[c] = min(primera_decl.get(c, r["primera_declaracion"]), r["primera_declaracion"])
    fichas_out = []
    for r in leer(F22 / "identidad" / "identidad_por_ficha.csv.gz"):
        m = date.fromisoformat(r["mail"])
        cik = int(r["cik"]) if r["cik"] else None
        cands = [ysym(x) for x in r["candidatos_yahoo"].split(";") if x]
        decl = cands[0] if cands else norm(r["ticker"])
        # otros símbolos del CIK: fuera preferentes, warrants, unidades y derechos (no son la acción ordinaria)
        cands = [decl] + [x for x in cands[1:] if not NO_ORDINARIA.search(x)]
        res_c = []
        for s in cands:
            se = series.get(s)
            if se is None:
                res_c.append((s, "sin serie", None))
                continue
            cubre = se.en(m, tolerancia=5) is not None and se.fin >= m + timedelta(days=30)
            empieza_despues = se.inicio > m
            idt = ident_serie(cik, s) if cik else None
            res_c.append((s, "cubre" if cubre else ("empieza después del mail" if empieza_despues else
                                                   ("termina antes de 30 días tras el mail" if se.fin < m + timedelta(days=30) else "hueco en el mail")), idt))
        validos = [x for x in res_c if x[1] == "cubre" and x[2] and x[2]["veredicto"] in ("serie del emisor", "probable serie del emisor")]
        sin_compras = [x for x in res_c if x[1] == "cubre" and x[2] and x[2]["veredicto"] == "sin compras del CIK en el periodo de la serie"]
        d0 = res_c[0] if res_c else (decl, "sin serie", None)
        if validos and validos[0][0] == decl:
            estado, simbolo = "válida con el símbolo declarado", decl
        elif validos:
            estado, simbolo = "recuperada con otro símbolo del mismo CIK", validos[0][0]
        elif sin_compras:
            estado, simbolo = "cubierta sin poder verificar identidad por precio", sin_compras[0][0]
        elif d0[1] == "cubre" and d0[2] and d0[2]["veredicto"] == "serie de otro emisor o con precios incoherentes":
            otro = d0[2]["dueno_actual_sec"]
            estado = "serie de otro emisor (símbolo reutilizado)" if otro and otro != cik else "identidad dudosa: precios incoherentes"
            simbolo = ""
        elif d0[1] == "cubre" and d0[2] and d0[2]["veredicto"] == "dudosa":
            estado, simbolo = "identidad dudosa: solo coherente en banda amplia", ""
        elif any(x[1] == "empieza después del mail" for x in res_c):
            primero = min(series[x[0]].inicio for x in res_c if x[1] == "empieza después del mail")
            evs = [e for e in eventos.get(cik, []) if e["tipo"].startswith("oferta registrada")
                   and (primero - timedelta(days=180)).isoformat() <= e["fecha"] <= primero.isoformat()]
            pd_ = primera_decl.get(cik, "")
            if evs or (pd_ and pd_ >= (primero - timedelta(days=120)).isoformat()):
                estado = "serie empieza después del mail: salida a bolsa reciente (evidencia SEC)"
            else:
                estado = "serie empieza después del mail: el emisor ya existía (serie truncada o símbolo anterior no enlazado)"
            simbolo = ""
        elif any(x[1] == "termina antes de 30 días tras el mail" for x in res_c):
            estado, simbolo = "serie termina antes de 30 días tras el mail", ""
        elif any(x[1] == "hueco en el mail" for x in res_c):
            estado, simbolo = "hueco de cotización en la fecha del mail", ""
        else:
            evs = [e for e in eventos.get(cik, []) if e["fecha"] >= r["mail"]]
            if any("quiebra" in e["tipo"] for e in evs) or decl.endswith("Q"):
                sub = "quiebra"
            elif any(e["tipo"].startswith(("fusión", "oferta pública", "8-K: adquisición", "sucesión", "operación de exclusión")) or
                     "cambio de control" in e["tipo"] for e in evs):
                sub = "fusión, adquisición u oferta"
            elif any(e["tipo"].startswith("baja") for e in evs):
                sub = "baja de cotización o del registro sin causa estructurada"
            else:
                sub = "sin evento SEC localizado"
            estado, simbolo = f"sin datos en Yahoo para ningún símbolo del CIK: {sub}", ""
        k = (r["mail"], r["ticker"])
        fichas_out.append({
            "mail": r["mail"], "ticker": r["ticker"], "cik": r["cik"], "pasa_v1": r["pasa_v1"], "pasa_v3": r["pasa_v3"],
            "pasa_v3_inciertas": r["pasa_v3_inciertas"], "operada_en_E0001": r["operada_en_E0001"],
            "estado_original": r["estado_original"],
            "categoria_original_sin_precios": sin_precio_f1.get(k, ""), "categoria_F20": corta_f20.get(k, ""),
            "en_las_2098": (sin_precio_f1.get(k) == "Yahoo no devolvió precios") or
                           (corta_f20.get(k, "").startswith("serie de Yahoo truncada")),
            "estado_precios_F22": estado, "simbolo_serie_F22": simbolo,
            "fin_serie_F22": series[simbolo].fin if simbolo in series else "",
            "serie_termina_antes_del_fin": bool(simbolo in series and series[simbolo].fin < FIN_DESCARGA - timedelta(days=7)),
            "candidatos": ";".join(f"{s}:{st}:{(i or {}).get('veredicto', '')}" for s, st, i in res_c),
        })
    escribir(OUT / "fichas_estado_precios.csv.gz", fichas_out, list(fichas_out[0].keys()))
    print("fichas evaluadas", file=sys.stderr, flush=True)

    # --- clases inciertas: precio del Form 4 frente a cada clase cotizada del emisor ---
    tickers_cik = defaultdict(set)
    for c, rows in ident.items():
        for x in rows:
            tickers_cik[c].add(norm(x["simbolo"]))
    for r in leer(PER.datos("presentaciones") / "edgar" / "entidades.csv.gz"):
        for t in (r["tickers"] or "").split(";"):
            if t:
                tickers_cik[int(r["cik"])].add(norm(t))
    clases = []
    with gzip.open(F21 / "lineas_P_clasificadas.csv.gz", "rt", newline="") as f:
        for r in csv.DictReader(f):
            if not r["categoria"].startswith("incierta") and r["categoria"] not in ("ordinaria de otra clase",):
                continue
            x = lineas_por_id.get(r["id_linea"])
            cik = int(r["emisor_cik"]) if r["emisor_cik"] else None
            decl = norm(r["simbolo_declarado"])
            base = {"id_linea": r["id_linea"], "accession": r["accession"], "cik": cik, "simbolo_declarado": decl,
                    "titulo_valor": r["titulo_valor"], "letra_clase": r["letra_clase"], "categoria_F21": r["categoria"],
                    "fecha_operacion": r["fecha_operacion"], "precio": r["precio"], "incluida_v1": r["incluida_v1"]}
            if x is None or cik is None:
                clases.append(dict(base, resolucion="sigue incierta", motivo="sin precio o sin fecha en el Form 4"))
                continue
            cands = sorted(t for t in tickers_cik.get(cik, set()) | {decl} if t == decl or not NO_ORDINARIA.search(t))
            coh = {}
            for t in cands:
                s = series.get(t)
                if s is None:
                    continue
                co = coherencia(x["precio"], s.en(x["fecha"]))
                if co:
                    coh[t] = co
            buenas = sorted(t for t, co in coh.items() if co[0] in ("en rango del día", "cercano"))
            base["clases_cotizadas_con_precio"] = ";".join(f"{t}:{coh[t][0]}:{coh[t][1]:.3f}" for t in sorted(coh))
            letra = r["letra_clase"]
            cat = r["categoria"]
            if r["familia"] not in ("ordinaria", "ADS/ADR", "participación cotizada (LP/trust)") and not cat.startswith("incierta: varias") \
                    and not cat.startswith("incierta: ordinaria"):
                clases.append(dict(base, resolucion="sigue incierta", motivo=f"familia {r['familia']}: no se resuelve por precio"))
                continue
            if not coh:
                clases.append(dict(base, resolucion="sigue incierta", motivo="ninguna clase del emisor tiene precio en la fecha"))
                continue
            if len(buenas) == 1:
                t = buenas[0]
                suf = re.match(r"^[A-Z0-9]+-([A-Z])$", t)
                otras_con_precio = [u for u in coh if u != t]
                if t == decl:
                    res_, mot = "ordinaria de la clase cotizada", f"solo {t} es coherente con el precio" + (
                        f" (comparada también con {', '.join(otras_con_precio)})" if otras_con_precio else " (única clase con precio)")
                else:
                    res_, mot = "ordinaria de otra clase cotizada", f"el precio solo es coherente con {t}, no con {decl}"
                if letra and suf and suf.group(1) != letra and t != decl:
                    res_, mot = "sigue incierta", f"precio coherente con {t} pero el título dice clase {letra}"
                clases.append(dict(base, resolucion=res_, motivo=mot, clase_asignada=t if res_ != "sigue incierta" else ""))
            elif len(buenas) > 1:
                # varias clases coherentes (cotizan a precios parecidos): solo la letra puede decidir
                # letra explícita (BRK-B) o quinta letra de Nasdaq en un símbolo hermano del declarado (GLIBA frente a GLIBK)
                por_letra = [t for t in buenas if letra and (re.match(rf"^[A-Z0-9]+-{letra}$", t) or
                             (len(t) >= 5 and "-" not in t and t[-1] == letra and len(decl) == len(t) and t[:-1] == decl[:-1]))]
                if len(por_letra) == 1:
                    t = por_letra[0]
                    clases.append(dict(base, resolucion="ordinaria de la clase cotizada" if t == decl else "ordinaria de otra clase cotizada",
                                       motivo=f"varias clases coherentes ({', '.join(buenas)}); decide la letra {letra} del título",
                                       clase_asignada=t))
                else:
                    clases.append(dict(base, resolucion="sigue incierta",
                                       motivo=f"varias clases coherentes con el precio ({', '.join(buenas)}) y la letra no decide"))
            else:
                clases.append(dict(base, resolucion="sigue incierta", motivo="el precio no es coherente con ninguna clase cotizada"))
    cc = ["id_linea", "accession", "cik", "simbolo_declarado", "titulo_valor", "letra_clase", "categoria_F21",
          "fecha_operacion", "precio", "incluida_v1", "clases_cotizadas_con_precio", "resolucion", "motivo", "clase_asignada"]
    escribir(OUT / "clases_resueltas.csv.gz", clases, cc)

    # --- fin de series y eventos corporativos alrededor ---
    fin_rows = []
    for c, rows in sorted(ident.items()):
        for x in rows:
            s = series.get(norm(x["simbolo"]))
            if s is None or not s.fin or s.fin >= FIN_DESCARGA - timedelta(days=7):
                continue
            evs = [e for e in eventos.get(c, []) if (s.fin - timedelta(days=200)).isoformat() <= e["fecha"] <= (s.fin + timedelta(days=60)).isoformat()]
            tipos = sorted({e["tipo"] for e in evs})
            fin_rows.append({"cik": c, "simbolo": x["simbolo"], "ultimo_dia_yahoo": s.fin, "estado_identidad": x["estado"],
                             "simbolo_siguiente": x["simbolo_siguiente"], "eventos_sec_cercanos": "; ".join(tipos),
                             "canje_verificable": "no: la SEC no publica la relación de canje en datos estructurados; "
                                                  "no se inventa precio de salida" if any(t.startswith(("fusión", "oferta", "8-K: adquisición")) for t in tipos) else ""})
    escribir(OUT / "fin_de_series_y_eventos.csv.gz", fin_rows, ["cik", "simbolo", "ultimo_dia_yahoo", "estado_identidad",
                                                                "simbolo_siguiente", "eventos_sec_cercanos", "canje_verificable"])
    id_rows.sort(key=lambda x: (x["cik"], x["simbolo_yahoo"]))
    escribir(OUT / "identidad_series.csv.gz", id_rows, list(id_rows[0].keys()) if id_rows else ["cik"])
    man.sort(key=lambda x: x["ruta"])
    escribir(OUT / "MANIFEST_PRECIOS_F22.csv", man, ["rol", "ruta", "sha256"])

    def cuenta(filtro, campo):
        return dict(Counter(f[campo] for f in fichas_out if filtro(f)).most_common())
    res = {
        "simbolos_pedidos": len(reg), "con_serie": len(series),
        "sin_serie": sum(1 for x in meta_f if x.get("estado_serie") != "serie"),
        "splits": len(split_f), "splits_verificados": sum(1 for x in split_f if x["verificado_con_precio"] == "sí"),
        "splits_no_verificados": sum(1 for x in split_f if x["verificado_con_precio"] == "no"),
        "dividendos": len(div_priv), "saltos_sin_split": len(saltos),
        "fichas": len(fichas_out),
        "estado_fichas_v1": cuenta(lambda f: f["pasa_v1"] == "True", "estado_precios_F22"),
        "estado_fichas_v3": cuenta(lambda f: f["pasa_v3"] == "True", "estado_precios_F22"),
        "estado_de_las_2098": cuenta(lambda f: f["en_las_2098"], "estado_precios_F22"),
        "estado_E0001": cuenta(lambda f: f["operada_en_E0001"] == "True", "estado_precios_F22"),
        "lineas_clase_evaluadas": len(clases),
        "resolucion_clases": dict(Counter(x["resolucion"] for x in clases).most_common()),
    }
    (OUT / "resumen_precios.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print(json.dumps(res, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
