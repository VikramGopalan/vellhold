"""letters.py: reads the letter of a bank, an insurer or a pension office, a PDF or a text file, and says what it found. Nothing is kept here: the page shows the figures, and only what the person confirms counts.
  read(path, kind)   kind: loan, cover or pension. {"found": {...}, "lines": how many figures}
German and English letters. A scanned picture has no text and gives a clear answer instead."""
import datetime as dt, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from connectors import payslip
from connectors.common import pdate, pdf_text
MONTHS = {w: n for L in ("january february march april may june july august september october november december", "januar februar maerz april mai juni juli august september oktober november dezember") for n, w in enumerate(L.split(), 1)}
MONEY = r"(?:(?:€|EUR|Euro|₹|\bRs\.?|\bINR)\s*(\d[\d.,'\u00a0 ]*\d|\d)|(\d[\d.,'\u00a0]*(?: \d{3})*(?:,\d\d)?)\s*(?:€|EUR|Euro|₹|INR\b))"
GAP = r"[^€₹%]{0,130}?"


class No(Exception): pass


def number(s):
    s = re.sub(r"[\s\u00a0']", "", s).strip(".,")
    if re.search(r"[.,]\d{3}$", s) and not re.search(r"[.,]\d{1,2}$", s): s = re.sub(r"[.,]", "", s)
    elif re.search(r"[.,]\d{1,2}$", s): a, b = re.match(r"(.*)[.,](\d{1,2})$", s).groups(); s = re.sub(r"[.,]", "", a) + "." + b
    try: return float(s)
    except ValueError: return None


def money(t, *keys):
    """the first sum behind one of the words; the first word that is there counts"""
    for k in keys:
        for m in re.finditer("(?:%s)%s%s" % (k, GAP, MONEY), t, re.I):
            v = number(m.group(m.lastindex))
            if v: return v
    return None


def percent(t, *keys):
    for k in keys:
        m = re.search(r"(?:%s)[^%%]{0,90}?(\d{1,2}(?:[.,]\d{1,3})?)\s*(?:%%|percent|prozent|v\. ?h\.)" % k, t, re.I)
        if m: return float(m.group(1).replace(",", "."))
    return None


def month(t, *keys):
    """a day or a month in words behind one of the words, as 2032-06"""
    for k in keys:
        m = re.search(r"(?:%s)[^\d]{0,60}?(?:(\d{1,2}[./]\d{1,2}[./]\d{4}|\d{4}-\d\d-\d\d)|(\d{4}-\d\d)\b|(\d\d)[./](\d{4})|(?:\d{1,2}\.? )?(%s) (\d{4}))" % (k, "|".join(MONTHS)), t, re.I)
        if not m: continue
        if m.group(1): d = pdate(m.group(1)); 
        if m.group(1) and d: return d.isoformat()[:7]
        if m.group(2): return m.group(2)
        if m.group(3): return "%s-%s" % (m.group(4), m.group(3)) if "01" <= m.group(3) <= "12" else None
        if m.group(5): return "%s-%02d" % (m.group(6), MONTHS[m.group(5).lower()])
    return None


def loan(t):
    o = {"owed": money(t, "restschuld", "restsaldo", "restkapital", "remaining (?:debt|balance|loan)", "still owed", "(?:principal )?outstanding (?:balance|debt|amount|principal)", "principal outstanding", "saldo (?:am|zum)"),
         "rate": percent(t, "sollzins", "nominalzins", "zinssatz", "interest rate", "rate of interest", "fixed interest", "borrowing rate", "effektiver jahreszins"),
         "payment": money(t, "monatliche (?:rate|leistung|annuitaet)", "rate monatlich", "monthly (?:instalment|installment|payment)", "\\bemi\\b(?: amount)?", "instalment", "annuitaet", "\\brate\\b"),
         "until": month(t, "sollzinsbindung", "zinsbindung", "zinsfestschreibung", "interest (?:is )?fixed until", "fixed until", "fixed[- ]interest period (?:ends|until)"),
         "since": month(t, "auszahlung(?: am)?", "vertragsbeginn", "loan (?:began|start|started)", "paid out on", "beginning of the loan"), "extra": money(t, "sondertilgung[^.]{0,40}?bis zu", "extra (?:repayments?|payments?)[^.]{0,40}?up to")}
    o["max"] = o.pop("extra"); car = re.search(r"autokredit|autofinanz|fahrzeug|car loan|vehicle", t, re.I); home = re.search(r"immobil|baufinanz|hypothek|grundschuld|wohn|mortgage|home loan|house|apartment", t, re.I)
    o["kind"], o["name"] = ("debt", "Car loan") if car and not home else ("loan", "Home loan") if home else ("debt", "Loan"); return o


COVER = [["Pet Insurance", "tierkranken|hundehalter|pet insurance"], ["Disability Insurance", "berufsunfaehig|erwerbsunfaehig|disability|income protection"], ["Life Insurance", "risikoleben|lebensversicherung|life insurance|term life"], ["Building Insurance", "wohngebaeude|building insurance"], ["Home Insurance", "hausrat|household contents|contents insurance|home insurance|household insurance"], ["Legal Insurance", "rechtsschutz|legal"], ["Accident Insurance", "unfallversicherung|accident insurance"], ["Travel Insurance", "reiseversicherung|reisekranken|reiseruecktritt|travel insurance"], ["Car Insurance", "kfz|kraftfahrt|car insurance|motor insurance"], ["Health Insurance", "krankenversicherung|zahnzusatz|krankenzusatz|health insurance|dental insurance"], ["Liability Insurance", "haftpflicht|liability"]]


def cover(t):
    n = min(((m.start(), name) for name, x in COVER for m in [re.search(x, t, re.I)] if m), default=(0, ""))[1]; T = "jahresbeitrag|jaehrlicher beitrag|beitrag (?:pro jahr|jaehrlich)|(?<!half-)(?<!half )yearly (?:premium|cost|payment)|annual premium|premium (?:a|per) year"
    year = money(t, T); h = None if year else money(t, "halbjahresbeitrag|halbjaehrlicher beitrag|half[- ]yearly premium|premium (?:every six months|half[- ]yearly)"); m = None if year or h else money(t, "monatsbeitrag|monatlicher beitrag|beitrag monatlich|monthly premium|premium (?:a|per) month"); q = None if year or m or h else money(t, "vierteljahresbeitrag|quarterly premium")
    by = re.search(r"(?:versicherer|insurer|insurance company)\s*:?\s+([^\n]{2,40})", t, re.I) or re.search(r"^ ?((?!your|ihre)(?:[A-Z][\w&.-]* ){1,4}(?:Insurance|Assurance|Versicherung)(?: (?:Company|Co\.?|Corporation|Limited|Ltd\.?|AG)){0,3}) ?$", t, re.M)
    return {"name": n, "by": (by.group(1).strip() if by else "")[:40], "year": year or (round(m * 12, 2) if m else round(q * 4, 2) if q else round(h * 2, 2) if h else None), "month": money(t, "monatliche (?:rente|leistung)|bu-rente|monthly (?:benefit|pension|payout)|pays (?:you )?every month"),
            "sum": money(t, "versicherungssumme|deckungssumme|todesfallsumme|sum (?:insured|assured)|cover(?:age)? (?:amount|up to)|pays (?:you )?once|insured amount"), "until": month(t, "ablauf|leistungsdauer bis|vertragsende|versicherungsende|(?:cover|policy|insurance|contract) (?:ends|runs until)|valid until|(?:end|expiry|maturity) date|date of (?:expiry|maturity)")}


def pension(t):
    a = money(t, "bislang erreichte rentenanwartschaft", "nach heutigem stand", "earned (?:so far|already|until today)", "reached so far"); b = money(t, "durchschnitt der letzten fuenf kalenderjahre", "ohne beruecksichtigung von rentenanpassungen", "if you (?:go on|continue)", "at the beginning of (?:your|the) pension", "expected (?:monthly )?pension")
    s = month(t, "regelaltersrente[^.]{0,80}?(?:am|ab|beginnt)", "regelaltersgrenze erreichen sie am", "(?:pension|retirement) (?:begins|starts)(?: on| in)?", "normal retirement (?:age|date)"); state = bool(re.search(r"rentenversicherung bund|deutsche rentenversicherung|gesetzliche|regelaltersgrenze|state pension", t, re.I)) or bool(a and b)
    if state: return {"state": True, "earned": a, "later": b, "start": s}
    by = re.search(r"(?:arbeitgeber|employer|anbieter|provider)\s*:?\s+([^\n]{2,40})", t, re.I)
    return {"state": False, "name": (by.group(1).strip() if by else "Pension of my employer")[:40], "month": money(t, "monatliche (?:rente|altersrente|betriebsrente)", "betriebsrente", "monthly pension", "every month", "a month") or b, "start": s}


ABOUT = {"loan": r"restschuld|restsaldo|sollzins|darlehen|annuitaet|zinsbindung|baufinanz|still owed|remaining (?:debt|loan)|home loan|car loan|mortgage|instal?lment|fixed interest",
         "cover": r"versicherungsschein|versicherungssumme|deckungssumme|todesfallsumme|versicherer|versicherungsnehmer|bu-rente|berufsunfaehig|haftpflicht|hausrat|sum (?:insured|assured)|insurer|insured|insurance|policy|premium",
         "pension": r"rentenversicherung|rentenanwartschaft|regelalters|rentenanpassung|renteninformation|betriebsrente|altersvorsorge|state pension|retirement|pension (?:begins|starts|statement|letter|scheme|fund)|(?:monthly|employer|company) pension"}


def about(path):
    """pay, loan, cover or pension, by the words in the letter. Empty when it is not clear, then the person is asked"""
    t = text(path)
    if payslip.knows(t): return "pay"
    n = sorted(((len(set(x.lower() for x in re.findall(w, t, re.I))), k) for k, w in ABOUT.items()), reverse=True)
    return n[0][1] if n[0][0] > n[1][0] else ""


def text(path):
    raw = pdf_text(path) if path.lower().endswith(".pdf") else open(path, "rb").read().decode("utf-8", "replace"); t = raw.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue").replace("ß", "ss").replace("\u00ad", ""); t = re.sub(r"[ \t]+", " ", t)
    if len(re.sub(r"\W", "", t)) < 40: raise No("There is no text in this file, it may be a scanned picture. Type the figures in below, it is quick.")
    return t


def read(path, kind):
    if kind == "pay":
        text(path); f = payslip.slip(path)
        if f and f.get("fix"): raise No("This payslip only corrects %s/%s. It is no pay of its own: the difference stands on a later payslip, so there is nothing to add here." % (f["fix"][5:], f["fix"][:4]))
        if not f: raise No("The app cannot read this payslip. Type the figures in below, it is quick.")
        return {"found": f, "n": len(f) - ("by" in f) - 1}
    t = text(path)
    f = {k: v for k, v in {"loan": loan, "cover": cover, "pension": pension}[kind](t).items() if v not in (None, "")}; n = sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in f.values())
    if not n or kind == "cover" and not f.get("name"): raise No("The app found no figures it understands in this letter. Type them in below, it is quick.")
    return {"found": f, "n": n + sum(k in f for k in ("start", "until", "since"))}
