"""tables.py: a table with insurances, pensions or loans, one in each row, as a CSV or an Excel file.
  sheet(raw)          the largest sheet of an Excel file as the text of a CSV file, so every reader understands it
  kind(path)          cover, pension or loan when the headings say so, or when the person has explained the same headings before. Else empty
  read(path, kind)    {"table": kind, "rows": [...]}, or {"ask": kind, "head", "rows", "guess"} when the person has to say which column is which
Nothing counts yet: the page shows every row in a form, and only what is saved there goes into the book."""
import csv, datetime as dt, io, os, re, sys, zipfile
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths, store
from connectors.common import pdate, read_csv_any
from letters import COVER, MONTHS, No, number
PLACE = os.path.join(paths.DATA, "settings", "table_columns.json")
# the words of the headings, German and English. The first field that fits takes the column
WORDS = {"cover": {"by": r"versicherer|gesellschaft|anbieter|insurer|company|provider", "every": r"zahlweise|zahlungsweise|rhythmus|turnus|how often|frequency|interval", "permonth": r"monatsbeitrag|beitrag.*monat|monatlicher beitrag|(?:cost|premium|price).*month|monthly (?:cost|premium)",
                   "year": r"jahresbeitrag|beitrag|praemie|kosten|premium|cost|price", "month": r"monatliche (?:rente|leistung)|rente|monthly (?:benefit|payout)|pays.*month", "sum": r"versicherungssumme|deckung|summe|leistung|sum insured|insured|coverage|cover amount|pays|benefit",
                   "until": r"ablauf|laufzeit|ende|gueltig bis|\bbis\b|until|\bend|expir|valid", "name": r"versicherung|art|sparte|vertrag|produkt|bezeichnung|insurance|policy|type|kind|product|name"},
         "pension": {"start": r"beginn|\bab\b|start|begin|from", "month": r"monat|rente|betrag|month|amount|pension a", "name": r"name|anbieter|arbeitgeber|vertrag|bezeichnung|produkt|provider|employer|pension|plan"},
         "loan": {"until": r"zinsbindung|fixed until|bis\b|until", "since": r"beginn|auszahlung|start|began|since", "rate": r"zins|interest|rate.*(?:%|percent|year)", "owed": r"restschuld|restsaldo|offen|owed|remaining|balance|outstanding", "payment": r"rate|annuitaet|instal|payment", "name": r"name|darlehen|kredit|bank|bezeichnung|vertrag|loan|lender"}}
SURE = {"cover": r"versicher|insur|policy|police|praemie|premium", "pension": r"rente|pension|altersvorsorge|retirement", "loan": r"darlehen|kredit|restschuld|zinsbindung|\bloan|mortgage|still owed"}
NEED = {"cover": [("name", "Which column says what kind of insurance it is?")], "pension": [("name", "Which column has the name?"), ("month", "Which column says what you get a month?")], "loan": [("name", "Which column has the name?"), ("owed", "Which column says what is still owed?")]}
plain = lambda s: re.sub(r"\s+", " ", str(s or "").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue").replace("ß", "ss").replace("\ufeff", "")).strip().lower()


# ---------- Excel ----------
def _xml(z, n):
    x = z.read(n)
    if b"<!DOCTYPE" in x[:4000] or b"<!ENTITY" in x: raise No("This Excel file cannot be read. Save it as a CSV file and choose that one.")
    return ET.fromstring(x)


def sheet(raw):
    """the largest sheet as a CSV text. Days are written as 2026-12-28, numbers with a point"""
    N = lambda e: e.tag.rsplit("}", 1)[-1]; words = lambda e: "".join(t.text or "" for t in e.iter() if N(t) == "t")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            L = z.namelist()
            if sum(i.file_size for i in z.infolist()) > 200e6: raise No("This Excel file is too large. Save only the sheet with the table.")
            text = [words(e) for e in _xml(z, "xl/sharedStrings.xml") if N(e) == "si"] if "xl/sharedStrings.xml" in L else []; days = set()
            if "xl/styles.xml" in L:
                S = _xml(z, "xl/styles.xml"); F = {e.get("numFmtId"): re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", e.get("formatCode") or "") for e in S.iter() if N(e) == "numFmt"}; X = next((e for e in S if N(e) == "cellXfs"), [])
                days = {str(i) for i, e in enumerate(X) for f in [e.get("numFmtId") or "0"] if 14 <= int(f) <= 17 or f == "22" or re.search(r"[yYdDjJtT]", F.get(f, "")) and not re.search(r"[0#]", F.get(f, ""))}
            old = "xl/workbook.xml" in L and any(e.get("date1904") in ("1", "true") for e in _xml(z, "xl/workbook.xml").iter() if N(e) == "workbookPr"); zero = dt.date(1904, 1, 1) if old else dt.date(1899, 12, 30); best = []
            for n in L:
                if not re.fullmatch(r"xl/worksheets/[^/]+\.xml", n): continue
                R = []
                for row in (e for e in _xml(z, n).iter() if N(e) == "row"):
                    o = {}
                    for i, c in enumerate(e for e in row if N(e) == "c"):
                        k = 0
                        for ch in re.match(r"[A-Z]*", c.get("r") or "").group(): k = k * 26 + ord(ch) - 64
                        v = next((e.text or "" for e in c if N(e) == "v"), ""); t = c.get("t")
                        if t == "s": v = text[int(v)] if v else ""
                        elif t == "inlineStr": v = words(c)
                        elif t in (None, "n") and v:
                            f = float(v)
                            if c.get("s") in days and 0 < f < 2.9e6: v = (zero + dt.timedelta(days=int(f))).isoformat()
                            else: v = ("%.8f" % f).rstrip("0").rstrip("."); v += "0" if re.search(r"\.\d{3}$", v) else ""
                        elif t == "e": v = ""
                        if (k or i + 1) <= 200: o[(k or i + 1) - 1] = " ".join(v.split())
                    if any(o.values()): R.append([o.get(i, "") for i in range(max(o) + 1)])
                if len(R) > len(best): best = R
    except (zipfile.BadZipFile, KeyError, ValueError, ET.ParseError, IndexError, OverflowError): raise No("This Excel file cannot be read. Save it as a CSV file and choose that one.")
    if not best: raise No("There is no table in this file.")
    w = max(map(len, best)); out = io.StringIO(); csv.writer(out, delimiter=";", lineterminator="\n").writerows(r + [""] * (w - len(r)) for r in best); return out.getvalue().encode()


def text(R):
    w = max(map(len, R)); out = io.StringIO(); csv.writer(out, delimiter=";", lineterminator="\n").writerows(r + [""] * (w - len(r)) for r in R); return out.getvalue().encode()


# ---------- the headings ----------
def grid(p):
    L = [[x.strip() for x in r] for r in read_csv_any(p) if any(x.strip() for x in r)]
    if not L: raise No("There is no table in this file.")
    wide = max(sum(bool(x) for x in r) for r in L[:60]); i = next(i for i, r in enumerate(L) if sum(bool(x) for x in r) >= max(1, wide - 1)); n = max(map(len, L))
    return [(x or "Column %d" % (k + 1))[:60] for k, x in enumerate(L[i] + [""] * (n - len(L[i])))], [r + [""] * (n - len(r)) for r in L[i + 1:]]


sign = lambda H: "|".join(map(plain, H))
def guess(H, k):
    o, used = {}, set()
    for f, w in WORDS[k].items():
        i = next((i for i, h in enumerate(H) if i not in used and re.search(w, plain(h))), None)
        if i is not None: o[f] = i; used.add(i)
    return o


def kind(p):
    try: H, _ = grid(p)
    except No: return ""
    known = store.load(PLACE, {}).get(sign(H))
    if known: return known["kind"]
    t = sign(H)
    if re.search(r"isin|iban|buchungstag|booking date|verwendungszweck", t): return ""
    n = sorted(((len(guess(H, k)) if re.search(w, t) else 0, k) for k, w in SURE.items()), reverse=True); return n[0][1] if n[0][0] >= 2 else ""


def teach(p, k, C, bare=False):
    """C: field to heading. bare: there is no row with headings, the first row is data already"""
    H, _ = grid(p); L = [plain(h) for h in H]; at = {f: L.index(plain(h)) for f, h in C.items() if f in WORDS[k] and plain(h) in L}
    for f, why in NEED[k]:
        if f not in at: raise No(why)
    if len(set(at.values())) < len(at): raise No("One column is chosen twice.")
    s = store.load(PLACE, {}); s[sign(H)] = {"kind": k, "at": at, "bare": bool(bare)}; store.save(PLACE, s)


def ask(p, k=""):
    H, R = grid(p); return {"ask": k, "head": H, "rows": [[x[:40] for x in r] for r in R[:3]], "guess": {**{q: {f: H[i] for f, i in guess(H, q).items()} for q in WORDS}, "bank": __import__("learn").bank_guess(H)}}


# ---------- the rows ----------
def _month(s):
    s = plain(s); d = pdate(s)
    if d: return d.isoformat()[:7]
    m = re.fullmatch(r"((?:19|20)\d\d)-(\d\d)", s) or re.fullmatch(r"(\d{1,2})[./]((?:19|20)\d\d)", s)
    if m: a, b = m.groups(); y, n = (a, int(b)) if len(a) == 4 else (b, int(a)); return "%s-%02d" % (y, n) if 1 <= n <= 12 else None
    m = re.fullmatch(r"(?:\d{1,2}\.? )?([a-z]+) ((?:19|20)\d\d)", s)
    if m and m.group(1) in MONTHS: return "%s-%02d" % (m.group(2), MONTHS[m.group(1)])
    return s + "-12" if re.fullmatch(r"20\d\d", s) else None


def read(p, k):
    H, R = grid(p); known = store.load(PLACE, {}).get(sign(H)); known = known if known and known["kind"] == k else None; at = known["at"] if known else guess(H, k)
    if any(f not in at for f, _ in NEED[k]) or not known and k == "cover" and not {"year", "permonth", "sum", "month"} & set(at): return ask(p, k)
    if known and known.get("bare"): R = [H] + R
    out, seen = [], {}
    for r in R:
        g = lambda f: r[at[f]] if f in at else ""; money = lambda f: abs(number(re.sub(r"[^\d.,']", "", g(f))) or 0) or None; name = g("name")
        if not name or re.match(r"(?:summe|gesamt|total|sum)\b", plain(name)): continue
        if k == "cover":
            t = plain(name); n = next((c for c, w in COVER if c.lower() == t or re.search(w, t)), name[:40]); by = g("by")[:40]; seen[n] = seen.get(n, 0) + 1
            if seen[n] > 1: n = "%s, %s" % (n, by or seen[n]); n = n[:40]
            e = plain(g("every")); year = money("year"); year = year and round(year * (4 if re.search("viertel|quart", e) else 2 if re.search("halb|half|twice", e) else 12 if re.search("monat|month", e) else 1), 2)
            x = {"name": n, "by": by, "year": year or (round(money("permonth") * 12, 2) if money("permonth") else None), "month": money("month"), "sum": money("sum"), "until": _month(g("until"))}
        elif k == "pension": x = {"state": False, "name": name[:40], "month": money("month"), "start": _month(g("start"))}
        else:
            rate = re.sub(r"[^\d.,]", "", g("rate")).replace(",", "."); rate = float(rate) if re.fullmatch(r"\d+(?:\.\d+)?", rate) else None
            x = {"name": name[:60], "owed": money("owed"), "rate": round(rate * 100, 4) if rate and rate < .2 and "%" not in g("rate") else rate, "payment": money("payment"), "until": _month(g("until")), "since": _month(g("since")), "kind": "loan" if re.search(r"immobil|haus|wohn|baufin|hypothek|home|house|mortgage|apartment", plain(name)) else "debt"}
        out.append({a: b for a, b in x.items() if b is not None})
    if not out: raise No("There is no row with a name in this table.")
    return {"table": k, "rows": out[:60]}
