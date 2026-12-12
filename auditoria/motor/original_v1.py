"""Versión 1 (original): reproduce desde los formularios de la SEC las filas y las fichas del sistema original.

Reimplementa, sin importarlas, load_rows y main de backtest/build_signals.py y dedupe_rows y classify_row de
scripts/signals.py (lectura en 1ccd517). Incluye el posible error del caso E (la fila del fondo se conserva primero).
"""
from collections import defaultdict
from datetime import timedelta

from . import reglas_originales as R
from .datos_sec import cik, fecha, num


def filas_originales(F):
    """Una fila por formulario 4 o 4/A con compras P-A y por declarante, como load_rows."""
    filas = []
    for acc in F.orden:
        s = F.sub.get(acc)
        if not s or not s.get("DOCUMENT_TYPE", "").startswith("4"):
            continue
        ts = F.lineas_nd[acc]
        codigos = sorted({t.get("TRANS_CODE", "").strip() for t in ts if t.get("TRANS_CODE")})
        compras = [t for t in ts if t.get("TRANS_CODE", "").strip() == "P"
                   and t.get("TRANS_ACQUIRED_DISP_CD", "").strip() == "A"]
        if not compras:
            continue
        qty = sum(num(t.get("TRANS_SHARES")) or 0 for t in compras)
        val = sum((num(t.get("TRANS_SHARES")) or 0) * (num(t.get("TRANS_PRICEPERSHARE")) or 0) for t in compras)
        if qty <= 0:
            continue
        precio = val / qty
        tras = num(compras[-1].get("SHRS_OWND_FOLWNG_TRANS"))
        fechas_op = [d for d in (fecha(t.get("TRANS_DATE")) for t in compras) if d]
        fpres = fecha(s.get("FILING_DATE"))
        if not fechas_op or not fpres:
            continue
        notas = F.texto_notas(acc)
        f4 = {"codes": codigos, "plan_10b5_1": R.plan_10b51(s.get("AFF10B5ONE"), notas), "notes": notas}
        for o in F.declarantes.get(acc, []):
            filas.append({
                "Filing Date": fpres.isoformat(), "Trade Date": min(fechas_op).isoformat(),
                "Ticker": (s.get("ISSUERTRADINGSYMBOL") or "").strip().upper(),
                "Company Name": s.get("ISSUERNAME", ""), "Insider Name": o.get("RPTOWNERNAME", ""),
                "Title": R.titulo(o.get("RPTOWNER_RELATIONSHIP"), o.get("RPTOWNER_TITLE")),
                "Price": f"${precio:.4f}", "Qty": f"+{qty:.0f}", "Owned": f"{tras or 0:.0f}",
                "Value": f"+${val:,.0f}", "SEC Link": acc, "_f4": f4, "_owner_cik": o.get("RPTOWNERCIK", "").strip(),
                "_emisor_cik": cik(s.get("ISSUERCIK") or ""),
            })
    return [r for r in filas if r["Ticker"] and r["Ticker"] not in ("NONE", "N/A")]


def deduplicar_original(filas):
    """dedupe_rows: clave (ticker, fecha, precio, acciones, saldo); se conserva el fondo, si no el directivo."""
    grupos = {}
    for r in filas:
        k = (r.get("Ticker"), r.get("Trade Date", "")[:10], r.get("Price"), r.get("Qty"), r.get("Owned"))
        grupos.setdefault(k if all(k) else (id(r),), []).append(r)
    out, quitadas = [], 0
    for g in grupos.values():
        if len(g) > 1:
            g.sort(key=lambda r: (not R.ENTITY_RE.search(r.get("Insider Name", "")),
                                  not R.OFFICER_RE.search(r.get("Title", ""))))
            otros = []
            for r in g[1:]:
                n = r.get("Insider Name", "")
                if n and n != g[0].get("Insider Name") and n not in otros:
                    otros.append(n)
            if otros:
                g[0]["_joint"] = otros
            g[0]["_grupo_original"] = [(x["SEC Link"], x["Insider Name"]) for x in g]
            quitadas += len(g) - 1
        out.append(g[0])
    return out, quitadas


def motivo_original(fila, form4):
    """classify_row: motivo de descarte o None."""
    titulo, nombre = fila.get("Title", ""), fila.get("Insider Name", "")
    precio = R.precio_float(fila.get("Price", "")) or 0.0
    if precio <= 0:
        return "PRICE_ZERO"
    if R.SPAC_RE.search(fila.get("Company Name", "")):
        return "SPAC"
    if R.CLOSED_FUND_RE.search(fila.get("Company Name", "")):
        return "CLOSED_FUND"
    op, pres = fecha(fila["Trade Date"]), fecha(fila["Filing Date"])
    if op and pres and (pres - op).days > R.MAX_TRADE_AGE_DAYS:
        return "LATE_FILING"
    if not R.califica(titulo):
        return "NON_QUALIFYING_INSIDER"
    f4 = form4.get(fila["SEC Link"])
    if f4:
        if f4.get("plan_10b5_1"):
            return "PLAN_10B5_1"
        if R.en_lugar_de(f4.get("notes", "")):
            return "IN_LIEU"
        if "P" not in f4.get("codes", []):
            return "NO_P_CODE"
    return None


def fichas_originales(F, primero=R.PRIMER_MAIL, ultimo=R.ULTIMO_MAIL):
    """Fichas (ticker y mail) que superan el umbral de compra, como build_signals.main."""
    filas = filas_originales(F)
    ventana_filas = [r for r in filas if (primero - timedelta(days=7)).isoformat() <= r["Filing Date"] <= ultimo.isoformat()]
    ventana_filas, quitadas = deduplicar_original(ventana_filas)
    form4 = {r["SEC Link"]: r["_f4"] for r in ventana_filas}
    por_fecha = defaultdict(list)
    for i, r in enumerate(ventana_filas):
        r["_i"] = i
        por_fecha[r["Filing Date"]].append(r)
    fichas, descartes = [], []
    for d in R.dias_mail(primero, ultimo):
        ini, fin = R.ventana(d)
        win = []
        x = ini
        while x <= fin:
            win.extend(por_fecha.get(x.isoformat(), []))
            x += timedelta(days=1)
        por_tk = {}
        win.sort(key=lambda r: r["_i"])  # mismo orden que el filtro original sobre la lista completa
        for r in win:
            m = motivo_original(r, form4)
            if m:
                descartes.append((d, r, m))
                continue
            g = por_tk.setdefault(r["Ticker"], {"ticker": r["Ticker"], "company": r["Company Name"], "insiders": []})
            g["insiders"].append({"name": r["Insider Name"], "title": r["Title"], "value": R.importe_entero(r["Value"]),
                                  "price": R.precio_float(r["Price"]) or 0.0, "emisor_cik": r["_emisor_cik"],
                                  "sec_link": r["SEC Link"], "owner_cik": r["_owner_cik"],
                                  "joint": r.get("_joint", []), "grupo": r.get("_grupo_original", [])})
        for t, g in por_tk.items():
            tot = sum(i["value"] for i in g["insiders"])
            if max(i["value"] for i in g["insiders"]) < R.MIN_INSIDER_VALUE and tot < R.MIN_CLUSTER_VALUE:
                descartes.append((d, g, "INSUFFICIENT_PURCHASE_AMOUNT"))
                continue
            g["total_value"] = tot
            g["mail_date"] = d.isoformat()
            fichas.append(g)
    return {"filas": filas, "filas_ventana": ventana_filas, "duplicadas": quitadas, "fichas": fichas,
            "descartes": descartes}
