"""Reconstruye las señales del mail Stonks (EE. UU.) entre BT_FIRST y BT_LAST (por defecto oct 2021 - sep 2026, 5 años) con los Form 4 de la SEC.

Usa las mismas funciones del repo (scripts/signals.py y scripts/render_mail.py) para filtrar y puntuar.
Datos de mercado en el día del mail (punto en el tiempo) con precios de Yahoo Finance.
"""
import csv
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import os
REPO = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(REPO))
import signals as S  # noqa: E402
from render_mail import level, score_us  # noqa: E402

BT = Path(os.environ.get("BT_DIR", Path(__file__).resolve().parent))
FIRST = date.fromisoformat(os.environ.get("BT_FIRST", "2021-10-01"))
LAST = date.fromisoformat(os.environ.get("BT_LAST", "2026-09-30"))
csv.field_size_limit(10**9)


def read_tsv(z, name):
    fn = next(n for n in z.namelist() if n.upper().endswith(name))
    with z.open(fn) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, "utf-8", errors="replace"), delimiter="\t"))


def pdate(s):
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:11], fmt).date()
        except ValueError:
            pass
    return None


def fnum(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def title_of(rel, ttl):
    parts = []
    rel = (rel or "")
    if ttl:
        t = ttl.strip()
        t = re.sub(r"Chief Executive Officer|Principal Executive Officer", "CEO", t, flags=re.I)
        t = re.sub(r"Chief Financial Officer|Principal Financial Officer", "CFO", t, flags=re.I)
        parts.append(t)
    if "Director" in rel:
        parts.append("Dir")
    if "TenPercentOwner" in rel:
        parts.append("10%")
    if "Officer" in rel and not ttl:
        parts.append("Officer")
    return ", ".join(parts)


def load_rows():
    """Filas tipo OpenInsider: una por Form 4 y declarante, solo compras P de acciones ordinarias."""
    rows = []
    for zp in sorted((BT / "sec").glob("*.zip")):
        try:
            z = zipfile.ZipFile(zp)
        except zipfile.BadZipFile:
            print(zp.name, "no es un zip válido (la SEC no lo dio)", flush=True)
            continue
        sub = {r["ACCESSION_NUMBER"]: r for r in read_tsv(z, "SUBMISSION.TSV")}
        owners = defaultdict(list)
        for r in read_tsv(z, "REPORTINGOWNER.TSV"):
            owners[r["ACCESSION_NUMBER"]].append(r)
        notes = defaultdict(list)
        for r in read_tsv(z, "FOOTNOTES.TSV"):
            notes[r["ACCESSION_NUMBER"]].append(r.get("FOOTNOTE_TXT", ""))
        trans = defaultdict(list)
        for r in read_tsv(z, "NONDERIV_TRANS.TSV"):
            trans[r["ACCESSION_NUMBER"]].append(r)
        n0 = len(rows)
        for acc, ts in trans.items():
            s = sub.get(acc)
            if not s or not s.get("DOCUMENT_TYPE", "").startswith("4"):
                continue
            codes = sorted({t.get("TRANS_CODE", "").strip() for t in ts if t.get("TRANS_CODE")})
            buys = [t for t in ts if t.get("TRANS_CODE", "").strip() == "P"
                    and t.get("TRANS_ACQUIRED_DISP_CD", "").strip() == "A"]
            if not buys:
                continue
            qty = sum(fnum(t.get("TRANS_SHARES")) or 0 for t in buys)
            val = sum((fnum(t.get("TRANS_SHARES")) or 0) * (fnum(t.get("TRANS_PRICEPERSHARE")) or 0) for t in buys)
            if qty <= 0:
                continue
            price = val / qty
            owned_after = fnum(buys[-1].get("SHRS_OWND_FOLWNG_TRANS"))
            before = (owned_after - qty) if owned_after is not None else None
            if before is None:
                dlt = ""
            elif before <= 0.5:
                dlt = "New"
            else:
                dlt = f"+{min(999, 100 * qty / before):.0f}%"
            tdates = [d for d in (pdate(t.get("TRANS_DATE")) for t in buys) if d]
            fdate = pdate(s.get("FILING_DATE"))
            if not tdates or not fdate:
                continue
            aff = (s.get("AFF10B5ONE") or "").strip().lower()
            f4 = {"codes": codes, "plan_10b5_1": aff in ("1", "true"), "notes": " ".join(notes.get(acc, []))}
            cleaned = re.sub(r"non[- ](rule[- ])?10b5-?1", "", f4["notes"], flags=re.I)
            if re.search(r"10b5-?1", cleaned, re.I):
                f4["plan_10b5_1"] = True
            for o in owners.get(acc, []):
                rows.append({
                    "Filing Date": fdate.isoformat(), "Trade Date": min(tdates).isoformat(),
                    "Ticker": (s.get("ISSUERTRADINGSYMBOL") or "").strip().upper(),
                    "Company Name": s.get("ISSUERNAME", ""), "Insider Name": o.get("RPTOWNERNAME", ""),
                    "Title": title_of(o.get("RPTOWNER_RELATIONSHIP"), o.get("RPTOWNER_TITLE")),
                    "Trade Type": "P - Purchase", "Price": f"${price:.4f}", "Qty": f"+{qty:.0f}",
                    "Owned": f"{owned_after or 0:.0f}", "ΔOwn": dlt, "Value": f"+${val:,.0f}",
                    "SEC Link": acc, "_f4": f4,
                })
        print(zp.name, len(rows) - n0, flush=True)
    return [r for r in rows if r["Ticker"] and r["Ticker"] not in ("NONE", "N/A")]


def mail_dates():
    d = FIRST
    while d <= LAST:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def main():
    rows = load_rows()
    by_tk = defaultdict(list)
    for r in rows:
        by_tk[r["Ticker"]].append(r)
    win_rows = [r for r in rows if (FIRST - timedelta(days=7)).isoformat() <= r["Filing Date"] <= LAST.isoformat()]
    win_rows, ndup = S.dedupe_rows(win_rows)
    print("compras en el periodo", len(win_rows), "duplicadas", ndup)
    form4 = {r["SEC Link"]: r["_f4"] for r in win_rows}
    groups_out = []
    for d in mail_dates():
        s, e = S.window_for(d)
        win = [r for r in win_rows if s.isoformat() <= r["Filing Date"] <= e.isoformat()]
        if not win:
            continue
        by = {}
        for r in win:
            reason, info = S.classify_row(r, form4)
            if reason:
                continue
            g = by.setdefault(r["Ticker"], {"ticker": r["Ticker"], "company": r["Company Name"], "insiders": []})
            g["insiders"].append(info)
        for t, g in by.items():
            tot = sum(i["value"] for i in g["insiders"])
            if max(i["value"] for i in g["insiders"]) < S.MIN_INSIDER_VALUE and tot < S.MIN_CLUSTER_VALUE:
                continue
            g["total_value"] = tot
            g["mail_date"] = d.isoformat()
            g["window_end"] = e.isoformat()
            # Historial (solo lo publicado hasta el final de la ventana): cluster de 30 días y patrón.
            hist = [{"Insider Name": h["Insider Name"], "Trade Date": h["Trade Date"]} for h in by_tk[t]
                    if h["Filing Date"] <= e.isoformat() and h["Trade Date"] >= (e - timedelta(days=4 * 365)).isoformat()]
            recent = {h["Insider Name"] for h in hist if h["Trade Date"] >= (e - timedelta(days=30)).isoformat()}
            g["cluster_30d"] = len(recent) or len({i["name"] for i in g["insiders"]})
            pats = [S.insider_pattern(i, hist) for i in g["insiders"]]
            for i, p in zip(g["insiders"], pats):
                i["pattern"] = p
            g["pattern"] = ("Rutinario" if pats and all(p == "Rutinario" for p in pats)
                            else next((p for p in ("Primera compra en 3 años", "Oportunista") if p in pats), "Sin historial"))
            groups_out.append(g)
    (BT / "out").mkdir(exist_ok=True)
    (BT / "out" / "candidatas.json").write_text(json.dumps(groups_out, ensure_ascii=False, indent=0))
    print("candidatas", len(groups_out), "tickers", len({g["ticker"] for g in groups_out}))


if __name__ == "__main__":
    main()
