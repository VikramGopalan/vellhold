"""payslip.py: a payslip from Germany or India as a PDF. Gives the month, the employer, the pay before and after deductions, tax, and social insurance.
There is no fixed form, every payroll program prints its own. So it looks for the words that have to stand on every payslip, and then the sums must prove themselves: before, less what was taken off, is after.
  Germany   DATEV, SAP, ADP, P&I Loga, Sage, Lexware, Agenda, Addison, Personio and others: Gesamtbrutto, Lohnsteuer, Netto ...
  India     greytHR, Keka, Zoho Payroll, RazorpayX, ADP, Darwinbox, Tally, Paybooks, SAP and others: Gross Earnings, Total Deductions, Net Pay ...
Better nothing than something wrong: when the sums do not fit, the answer is None. Then the page asks the AI of the person, or shows the form."""
import re
from .common import num
NAME, GIVES, HOW, FOR = "Payslips (PDF)", "pay, tax and social insurance", "file", "pay"
MONTHS = [("januar", "jan", "january"), ("februar", "feb", "february"), ("maerz", "mrz", "mar", "march"), ("april", "apr"), ("mai", "may"), ("juni", "jun", "june"), ("juli", "jul", "july"), ("august", "aug"), ("september", "sept", "sep"), ("oktober", "okt", "october", "oct"), ("november", "nov"), ("dezember", "dez", "december", "dec")]
WORD = {w: n for n, L in enumerate(MONTHS, 1) for w in L}; NAMED = r"\b(%s)\b\.?[ ,'/-]*(20\d\d|\d\d(?!\d))" % "|".join(sorted(WORD, key=len, reverse=True))
ABOUT = r"brutto[ /-]*netto|verdienstabrechnung|verdienstnachweis|entgeltabrechnung|entgeltnachweis|gehaltsabrechnung|lohnabrechnung|bezuegeabrechnung|bezuegemitteilung|abrechnungsmonat|gesamt-? ?brutto|auszahlungsbetrag|netto-?verdienst|gesetzl\w*\.? netto|pay ?slip|salary slip|wage slip|gross (?:pay|earnings|salary|wages)|total earnings|net (?:pay|salary|wages)|total deductions|provident fund|professional tax|\buan\b|\blop\b"
INDIA = r"₹|\binr\b|\brs\.? ?\d|provident fund|\buan\b|\btds\b|professional tax|\besic?\b"


def plain(t): return re.sub(r"[ \t\u00a0\u202f]+", " ", (t or "").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue").replace("ß", "ss").replace("\u2212", "-").replace("\u2013", "-"))
def knows(t): return len(set(x.lower() for x in re.findall(ABOUT, plain(t), re.I))) >= 2
def currency(t): return "INR" if re.search(INDIA, t, re.I) and not re.search(r"€|\beur\b|lohnsteuer", t, re.I) else "EUR"


def month(t):
    """the month the payslip is for, never a birthday or the first day at work"""
    L = [x for x in t.split("\n") if not re.search(r"birth|geburt|\bgeb\b|joining|\bdoj\b|\bdob\b|eintritt|austritt|join date|hire", x, re.I)]; full = lambda y: y if len(y) == 4 else "20" + y
    for near in (r"abrechnungsmonat|abrechnung|abrechnungszeitraum|zeitraum|periode|bezuege|verdienst|entgelt|gehalt|lohn|monat\b|pay ?slip|salary|wage|pay period|pay month|month|period", None):
        for i, x in enumerate(L):
            m = re.search(near, x, re.I) if near else None
            if near and not m: continue
            s = x[m.end():] + (" " + L[i + 1] if i + 1 < len(L) else "") if m else x
            a = re.search(NAMED, s[:90] if near else s, re.I)
            if a and (near or len(a.group(1)) > 3 and len(a.group(2)) == 4): return "%s-%02d" % (full(a.group(2)), WORD[a.group(1).lower()])
            if not near: continue
            a = re.search(r"(?<!\d)(?:\d\d[./-])?(0[1-9]|1[0-2])[./-](20\d\d)\b", s[:60])
            if a: return "%s-%s" % (a.group(2), a.group(1))
            a = re.search(r"\b(20\d\d)[./-](0[1-9]|1[0-2])\b", s[:60])
            if a: return "%s-%s" % a.groups()
    return None


# ---------- sums behind words ----------
def rows(L, words, stops, amount):
    """for every place where a word stands: the sums that belong to it, up to the next heading of the same line. If the line holds only headings, the sums stand under them"""
    out = []; every = re.compile("|".join(stops), re.I)
    for i, x in enumerate(L):
        for m in re.finditer(words, x, re.I):
            n = every.search(x, m.end()); v = amount(x[m.end():n.start() if n else None])
            if v: out.append(v); continue
            if amount(x): continue
            at = [k.start() for k in every.finditer(x)]; p = sum(k < m.start() for k in at)
            for y in L[i + 1:i + 3]:
                v = amount(y)
                if not v: continue
                if len(at) <= 1: out.append(v[:2])
                elif len(v) == len(at): out.append([v[p]])
                break  # as many sums as headings, or it is not clear which is which
    return out


flat = lambda R: list(dict.fromkeys(v for r in R for v in r if v))
def one(fits):
    """this month and the year so far both add up, then the smaller one is the month. Two answers for the same pay: none"""
    if not fits: return None
    g = min(f[0] for f in fits); F = {f for f in fits if f[0] == g}; return F.pop() if len(F) == 1 else None


# ---------- Germany ----------
DE = r"(?<![\d.,])-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d\d(?![\d%])(?! ?%)"
def euros(s): return [abs(num(x)) for x in re.findall(DE, s)]
G1 = {"gross": r"gesamt-? ?brutto|brutto-? ?gesamt|summe brutto\w*|bruttoentgelt|brutto-? ?verdienst|bruttobezuege|bruttolohn|bruttogehalt|gross pay|total gross",
      "net": r"netto-? ?verdienst|gesetzl\w*\.? ?netto|netto-? ?entgelt|nettobezuege|nettolohn|nettogehalt|netto-? ?gesamt|net pay",
      "paid": r"auszahlungs-? ?betrag|ueberweisungs-? ?betrag|zahlbetrag|auszahlung|ueberweisung|paid out|\bazb\b",
      "tax": r"steuerrechtliche abzuege|summe (?:der )?steuern?|steuern gesamt|steuerabzuege|steuern summe", "social": r"sv-? ?rechtliche abzuege|summe (?:der )?(?:sozialversicherung|sv)\b[\w-]*|sozialversicherung gesamt|sv-? ?abzuege|sv-? ?beitraege gesamt"}
TAX = [r"lohnsteuer\b", r"solidaritaetszuschlag|\bsoli?z?\b", r"kirchensteuer\b"]
CARE = [r"krankenversicherung\b|\bkv-beitrag\b", r"pflegeversicherung\b|\bpv-beitrag\b", r"rentenversicherung\b|\brv-beitrag\b", r"arbeitslosenversicherung\b|\bav-beitrag\b"]


def germany(L):
    W = [*G1.values(), *TAX, *CARE]; R = {k: rows(L, w, W, euros) for k, w in G1.items()}; G, N, T, S = (flat(R[k]) for k in ("gross", "net", "tax", "social"))
    for K, to in ((TAX, T), (CARE, S)):  # line by line: each kind once, always the same column
        P = [r[0] for w in K for r in [rows(L, w, W, euros)] if r]
        for c in (0, 1, -1):
            if P: to.append(round(sum(r[c] if -len(r) <= c < len(r) else r[0] for r in P), 2))
    hit = one({(g, n, x, y) for g in G for n in N for x in T for y in S if .4 * g <= n < g and x < .5 * g and y < .3 * g and abs(g - x - y - n) < .06})
    if hit: o = dict(zip(("gross", "net", "tax", "social"), hit))
    else:
        pair = {(g, n) for g in [r[0] for r in R["gross"]] for n in [r[0] for r in R["net"]] if .4 * g < n < g}
        if len(pair) != 1: return None
        o = dict(zip(("gross", "net"), pair.pop()))
    paid = {r[0] for r in R["paid"] if r[0] and r[0] <= o["gross"] * 1.5}
    if len(paid) == 1: o["paid"] = paid.pop()
    return o


# ---------- India ----------
def rupees(s):
    s = re.sub(r"\([^)]*\)", " ", s); return [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.,/-])(?:₹ ?|rs\.? ?|inr ?)?-?(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\w,/%-]|\.\d| ?%)", s, re.I)]
I1 = {"gross": r"gross earnings?|total earnings?|gross pay\b|gross salary|gross wages(?: payable)?|total gross|gross amount|earnings total|gross total",
      "off": r"total deductions?|gross deductions?|deductions total|total taxes (?:&|and) deductions|total tax(?:es)? deductions?", "part": r"total contributions?",
      "net": r"(?:total |employee )?net (?:pay(?:able)?|salary(?: payable)?|wages(?: paid)?|amount(?: payable)?|transfer|take[ -]?home)|take[ -]?home(?: pay| salary)?|amount credited"}
OWNER = r"(?<!employer )(?<!employer's )(?<!employer)"
I2 = {"tax": [OWNER + r"(?:income[ -]?tax|\btds\b|tax deducted at source)", r"prof(?:essional|ession|\.)? ?tax|\bp\.? ?tax\b"], "social": [OWNER + r"(?:provident fund|\be?pf\b)(?! ?(?:no|number|a/c|acc|uan))", r"\bv\.?p\.?f\b|voluntary p\w+", OWNER + r"\besic?\b(?! ?(?:no|number|ip))|employees?'? state insurance", r"\bnps\b|national pension", r"\blwf\b|labour welfare"]}


def india(L):
    L = [re.sub(r"\([^)]*\)", " ", x) for x in L]
    W = [*I1.values(), *(w for K in I2.values() for w in K), r"employer"]; R = {k: rows(L, w, W, rupees) for k, w in I1.items()}; G, N, O, P = (flat(R[k]) for k in ("gross", "net", "off", "part"))
    hit = one({(g, n, round(g - n, 2)) for g in G for n in N for d in [*O, *(a + b for a in O for b in P)] if .2 * g <= n < g and abs(g - d - n) <= 1})
    if not hit: return None
    o = {"gross": hit[0], "net": hit[1]}
    for k, K in I2.items():
        v = round(sum(r[0][0] for w in K for r in [rows(L, w, W, rupees)] if r), 2)
        if 0 < v <= hit[2] + 1: o[k] = v
    if o.get("tax", 0) + o.get("social", 0) > hit[2] + 1: o.pop("tax", None); o.pop("social", None)
    return o


def employer(t, L):
    m = re.search(r"(?:arbeitgeber|firma|employer(?: name)?|company(?: name)?)\s*:\s*([^\n]{2,40})", t, re.I)
    if m: return " ".join(m.group(1).split())[:40]
    m = next((m for x in L[:12] for m in [re.search(r"((?:[A-Z][\w&.'-]* ){1,5}(?:g?GmbH(?: & Co\.? KG)?|AG|SE|KG|e\.V\.|(?:Private |Pvt\.? )?(?:Limited|Ltd\.?)|LLP))(?!\w)", x)] if m), None)
    return " ".join(m.group(1).split())[:40] if m else ""


DATEV = re.compile(r"Abrechnung der Brutto/Netto-Bez\S+ fuer|Pay advice for\s+[A-Za-z]+\s+20\d\d", re.I)
def commas(t):
    """DATEV leaves out the comma between euros and cents: 1.23456 is 1.234,56, and 64000 is 640,00"""
    return re.sub(r"(?<![\w.,/:-])(-?\d{1,3}(?:\.\d{3})*)(\d\d)(?![\w.,/:-])", lambda m: m.group(1) + "," + m.group(2), t)


HEAD = re.compile(r"(?:Abrechnung der Brutto/Netto-Bez\S+ fuer|Pay advice for)\s+[A-Za-z]+\s+20\d\d(\s*\(\d+\.\s?[A-Z]\))?", re.I)
def fixes(t):
    """the month a correction is for, when the whole payslip only corrects an earlier one. It is no pay of its own: the difference comes with a later payslip"""
    m = "erdienstabrechnung" in t and re.search(r"rueckrechnung\s+" + NAMED, t, re.I) or None
    if not m: H = list(HEAD.finditer(t)); m = re.search(NAMED, H[0].group(0), re.I) if H and all(h.group(1) for h in H) else None
    return "%s-%02d" % (m.group(2) if len(m.group(2)) == 4 else "20" + m.group(2), WORD[m.group(1).lower()]) if m else None


def paid_pages(t):
    """DATEV prints earlier months again with their corrections, marked (1.C). Only the other pages are the pay of the month"""
    H = list(HEAD.finditer(t))
    if not any(h.group(1) for h in H) or all(h.group(1) for h in H): return t
    return t[:H[0].start()] + "\n".join(t[h.start():H[i + 1].start() if i + 1 < len(H) else None] for i, h in enumerate(H) if not h.group(1))


def read(text):
    t = plain(text)
    if fixes(t): return {"fix": fixes(t)}
    t = paid_pages(t); L = [x.strip() for x in t.split("\n") if x.strip()]; when, cur = month(t), currency(t)
    o = when and (india if cur == "INR" else germany)(L)
    if when and not o and DATEV.search(t): o = germany(commas("\n".join(L)).split("\n"))
    if not o: return None
    by = employer(t, L); return {"of": when, "cur": cur, **o, **({"by": by} if by else {})}


def slip(path):
    """the reader of the computer first, then the own one"""
    from . import pdftext, pdfwords
    from .common import pdf_text
    if not path.lower().endswith(".pdf"): return read(open(path, "rb").read().decode("utf-8", "replace"))
    for f in (pdf_text, pdfwords.text, pdftext.extract_text):
        try: r = read(f(path) or "")
        except Exception: r = None
        if r: return r
    return placed(path)


def placed(path):
    """DATEV by the places on the form (payslip_datev.py), for the slips whose words say too little. Only if the parts of the pay add up to the printed sum"""
    from . import payslip_datev, pdfwords
    try: s = payslip_datev.slip(path); t = commas(plain(pdfwords.text(path)))
    except Exception: return None
    y = (s or {}).get("pay") or {}; net = y.get("net"); g = round(sum(v for k, v in y.items() if k not in ("net", "back")), 2); lines = [euros(l) for l in t.split("\n")]
    cash = g - y.get("shares", 0)  # shares from the employer count as pay but are taken off again, so the net can be small
    if g <= 0 or not net or not 0 < net < g or net > max(cash, 0) + .01 and net > .8 * g or not any(abs(v - g) < .02 for L in lines for v in L): return None
    return {"of": "%d-%02d" % (s["year"], s["month"]), "cur": "EUR", "gross": g, "net": net, "paid": net, **({"by": s["from"].replace(" (DATEV)", "")[:40]} if s.get("from") else {})}
