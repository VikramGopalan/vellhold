"""payslip_datev.py: a German payslip made with DATEV ("Abrechnung der Brutto/Netto-Bezüge"), the German form and the English one. Everything is found by its place on the form, because DATEV prints no comma between euros and cents in the tables.
DATEV prints the year so far only for the pension base, so for health insurance and the employer's extra pension only the month is given (protect.py adds the months up)"""
import re
from . import pdfwords
NAME, GIVES, HOW, FOR = "Payslip (DATEV)", "pension and health insurance", "file", "pay"
MONTHS = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"]
ENGLISH = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
HEAD = re.compile(r"(?:Abrechnung der Brutto/Netto-Bez\S+ für|Pay advice for)\s+([A-Za-zä]+)\s+(20\d\d)", re.I)
knows = lambda f: f.end == ".pdf" and bool(HEAD.search(f.words))
PENSION, NOT = re.compile(r"\bBAV\b|betriebl\.?\s*AV|comp\.\s?pens|Direktvers|Pensionsk", re.I), re.compile(r"\bAN\b|Umwandl|conver", re.I)  # paid by the employer, not taken from the salary
FIRM, ALL = re.compile(r"^(AG-Ant|AG-Zuschuss|empl\.?\s?prem)", re.I), re.compile(r"^(Gesamt|tot(al)?\b)", re.I)
CARE, HEALTH = re.compile(r"Pfleg|nurs|\bPV\b", re.I), re.compile(r"Kranken|health|\bKV\b", re.I)
SHARES, BONUS, BACK, NET = re.compile(r"\bRSUs?\b|Restricted|\bESPP\b|Aktien|shares", re.I), re.compile(r"Bonus|Commission|Provision|Pr[äa]mie|Tantieme|incentive|Zielerreich|Erfolgsb", re.I), re.compile(r"Withheld Tax|einbeh\S* (Lohn)?steuer", re.I), re.compile(r"Auszahlungsbetrag|Net pay\b", re.I)
AGAIN = re.compile(HEAD.pattern + r"\s*\(\d+\.\s?[A-Z]\)", re.I)  # "July 2021 (1.C)": the page of an earlier month, printed again with its corrections
LATER = re.compile(r"Nachberechnung|recalculation|correction", re.I)


def straight(L):
    """the forms LNGN and LOGN are the same in two sizes. This gives every page the places of LNGN"""
    a = next((x for y, l in L for x, e, t in l if t in ("Brutto-Bezüge", "Payments") and x < 100), 48); b = next((l[-1][1] for y, l in L if l[-1][2] in ("Betrag", "Amount")), 564); k = 516 / max(1, b - a)
    return [(y, [(48 + (x - a) * k, 48 + (e - a) * k, t) for x, e, t in l]) for y, l in L]


def cents(t):
    """12.34567 and 12.345,67 are the same amount"""
    v = int(re.sub(r"\D", "", t) or 0) / 100
    return -v if t.endswith("-") or t.startswith("-") else v


def cell(L, a, b):
    """the amount that ends in the column between a and b"""
    return next((cents(t) for x, e, t in L if a < e <= b and re.fullmatch(r"-?[\d.,]+-?", t) and re.search(r"\d", t)), None)


def page(lines, now):
    """one page into now: {"m", "y", "more"}"""
    m, more = now["m"], now["more"]; zone, right, late, col = "", 0, now.get("late", {}), {}
    for y, L in lines:
        s = " ".join(t for _, _, t in L)
        for x, e, t in L:
            if t in ("Brutto-Bezüge", "Payments") and x < 100: zone = "pay"
            elif t.startswith(("Steuer/Sozial", "Tax/Social")): zone = "tax"
            elif t.startswith(("Verdienstbescheinigung", "Statement")): zone = "sum"
            elif t.startswith(("Netto-Bezüge/", "Non-taxable/non")): right = x
        if re.match(r"(Bank|SV-AG)\b", s) or "SV-AG-Anteil" in s or "Emp.soc.sec" in s: zone = "end" if zone == "sum" else zone
        if zone == "pay":
            name = " ".join(t for x, e, t in L if 74 < x < 262)
            if now.get("again") and L[0][2] == "N" and cell(L, 500, 575): now.setdefault("news", []).append((name, cell(L, 500, 575)))
            if LATER.search(name): late["pay"] = True
            else: gross(now, name, next((t for x, e, t in L if 428 < x < 450 and re.fullmatch(r"[A-Z]", t)), ""), cell(L, 500, 575), late.get("pay"))
            if LATER.search(name): pass
            elif PENSION.search(name) and not NOT.search(name):
                v = cell(L, 500, 575)
                if v: d = more if late.get("pay") else m; d["extra"] = d.get("extra", 0) + v
        elif zone == "tax":
            if len(re.findall(r"KV-Brutto|RV-Brutto|KV-Beitrag|\((?:HI|PI|UI|CI)\)", s)) >= 3:  # the end of each heading is the end of its column
                E = sorted({round(e) for x, e, t in L if re.search(r"-Brutto$|-Beitrag$|^Contribution$|\((HI|PI|UI|CI)\)$", t)})[:8]
                if len(E) == 8: col = dict(zip(("KVB", "RVB", "AVB", "PVB", "KV", "RV", "AV", "PV"), E))
            elif col and L[0][2] in ("L", "S", "E", "M", "N", "V") and L[0][0] < 60:
                for k, e in col.items():
                    v = cell(L, e - 30, e + 8)
                    if v: now["sv"][k] = now["sv"].get(k, 0) + v
        elif zone == "sum":
            mid = [w for w in L if 170 < w[0] < right - 5]; name = " ".join(t for x, e, t in mid if not re.fullmatch(r"[\d.,-]+", t)); v = cell(mid, 215, right)
            if v is not None:
                if re.match(r"SV-Brutto|Contr\. ?inc", name): now["y"]["base"] = v
            R = [w for w in L if w[0] >= right - 3]; name = " ".join(t for x, e, t in R if 325 < x < 500 and not re.fullmatch(r"\d\d/\d{4}:", t))
            if LATER.search(name): late["net"] = True
            v = cell(R, 500, 575); now["back"] = now.get("back", 0) + (v if v and BACK.search(name) else 0); k = "care" if CARE.search(name) else "health" if HEALTH.search(name) else ""
            if k and v is not None and (FIRM.match(name) or ALL.match(name)):
                k += "Firm" if FIRM.match(name) else "All"; v = v if k.endswith("Firm") else -v; d = more if late.get("net") else m; d[k] = d.get(k, 0) + v
        elif zone == "end":
            if now.get("next") and cell(L, 500, 575) is not None: now["net"] = cell(L, 500, 575)
            now["next"] = bool(NET.search(s))
            for x, e, t in L:
                if t.startswith(("SV-AG-Anteil", "Emp.soc.sec")): now["ag"] = 0
            if now.get("ag") == 0:
                v = cell(L, 300, 372)
                if v: now["ag"] = v
    now["late"] = late


def gross(now, name, letter, v, late):
    """what the pay is made of, before tax: fixed (paid every month), bonus, shares, other (one-off)"""
    if not v or letter == "F" or not name: return
    k = "shares" if SHARES.search(name) else "bonus" if BONUS.search(name) else "other" if late or letter != "L" else "fixed"
    now.setdefault("pay", {}); now["pay"][k] = round(now["pay"].get(k, 0) + v, 2)


def slips(path):
    """one entry for each month in the file: {"year", "month", "from": employer, "m": {name: this month}, "y": {"base": the year so far}, "more": corrections of earlier months, "since": first month of this year here, "limit"}"""
    P, out = {}, {}
    for n, y, L in pdfwords.lines(path): P.setdefault(n, []).append((y, L))
    for n in sorted(P):
        P[n] = straight(P[n])
        words = "\n".join(" ".join(t for _, _, t in L) for _, L in P[n]); when = HEAD.search(words); w = when and when.group(1).lower()
        if not when or w not in MONTHS + ENGLISH: continue
        k = (int(when.group(2)), (MONTHS if w in MONTHS else ENGLISH).index(w) + 1); by = re.search(r"([^\n*]+)\*[^\n*]+\*\s*\d{5}\b", words)
        now = out.setdefault(k, {"m": {}, "y": {}, "more": {}, "sv": {}, "from": "", "in": "", "rate": 0})
        for i, (y, L) in enumerate(P[n]):
            s = " ".join(t for _, _, t in L)
            if by and "*" in s and not now["from"]: now["from"] = " ".join(t for x, e, t in L if x > 60 and x < 300).split("*")[0].strip()
            if re.search(r"Eintritt|Start date", s) and i + 1 < len(P[n]): now["in"] = next((t for x, e, t in P[n][i + 1][1] if 325 < x < 370 and re.fullmatch(r"\d{6}", t)), now["in"])
            if re.search(r"Krankenkasse|Health insurance", s, re.I) and i + 1 < len(P[n]):
                v = next((t for x, e, t in P[n][i + 1][1] if 300 < x < 330 and re.match(r"\d{4}", t)), ""); now["rate"] = int(v[:4]) / 100 if v else now["rate"]
        if AGAIN.search(words): now["again"] = 1
        page(P[n], now)
    top = max(out, default=None)
    for k, now in out.items():  # only the newest month of a file is paid out. What was corrected in an earlier one is part of it
        if now.get("again") and k != top:
            for name, v in now.get("news", []): gross(out[top], name, "S", v, False)
    return [r for k, now in sorted(out.items()) for r in [finish(k, now)] if r for _ in [r.update(pay=None) if now.get("again") and k != top else 0]]


def finish(k, now):
    v, m, more = now["sv"], now["m"], now["more"]
    if "base" not in now["y"] or not now["from"]: return None
    def split(d):
        """own and employer's share. In the voluntary insurance the slip shows all and the employer's part"""
        r = {"extra": d.get("extra", 0)}
        for a in ("health", "care"): f = d.get(a + "Firm", 0); r[a], r[a + "Firm"] = max(0, d.get(a + "All", 0) - f) if d is m else d.get(a + "All", 0) - f, f
        return r
    limit = 0
    if v.get("KV") and "healthAll" not in m:  # compulsory insurance: health is shared half and half, the employer's care follows from the total of the employer
        m = {**split(m), "health": v["KV"], "healthFirm": v["KV"], "care": v.get("PV", 0)}; f = now.get("ag", 0) - v["KV"] - v.get("RV", 0) - v.get("AV", 0); m["careFirm"] = f if .3 * m["care"] < f <= 1.3 * m["care"] else m["care"]; limit = v.get("KVB", 0)
    else:
        if "healthAll" in m and 14 <= now["rate"] <= 20: limit = m["healthAll"] / now["rate"] * 100
        m = split(m)
    r = lambda d: {a: round(b, 2) for a, b in d.items()}; Y, M = k; i = now["in"]
    return {"year": Y, "month": M, "from": now["from"][:60] + " (DATEV)", "m": r({"base": v.get("RVB", 0), **m}), "y": r(now["y"]), "more": {a: b for a, b in r(split(more)).items() if b}, "since": int(i[2:4]) if i[4:] == str(Y)[2:] and 1 <= int(i[2:4]) <= M else 1, "limit": round(limit / 12.5) * 12.5, "pay": {"net": round(now["net"], 2), "back": round(now.get("back") or 0, 2), **(now.get("pay") or {})} if now.get("net") else None}


def slip(path):
    L = slips(path); return L[-1] if L else None
