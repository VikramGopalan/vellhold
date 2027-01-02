"""fd.py: the list of all fixed deposits, a PDF from the net banking of a bank in India (Fixed Deposit Summary).
Number, principal, amount at maturity, rate, first and last day of each deposit. The printed totals prove the list."""
import datetime as dt, hashlib, re
NAME, GIVES, HOW, FOR = "Fixed deposits", "fd", "file", "net"
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
M = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"; SUM = re.compile(r"(?<![\d.,])\d[\d,]*\.\d{2}(?![\d.])")
DAY = re.compile(r"(?<!\d)(\d{1,2})[ -]%s(?:[ ,-]+(\d{4}))?(?![a-z])|(?<!\d)(\d{1,2})[/-](\d{1,2})[/-](\d{4})" % M, re.I)
ROW = re.compile(r"^\s*\d{1,3}\s+(\d{8,20})\s"); num = lambda s: float(s.replace(",", ""))


def knows(t):
    f = re.sub(r"[^a-z]", "", t.lower()); return "fixeddepositsummary" in f or "depositsummary" in f and "maturity" in f and "principal" in f


def read(t):
    """[{"no": a key without the number, "end4": last four digits, "p", "m", "rate", "start", "end"}] and a key of the holder. None if it does not add up"""
    L, R, total = t.splitlines(), [], None
    for i, l in enumerate(L):
        if total is None and R and re.search(r"\btotal\b", l, re.I): total = [num(x) for x in SUM.findall(l)][:2]
        m = ROW.match(l)
        if not m or total is not None: continue
        more = []
        for x in L[i + 1:i + 6]:
            if ROW.match(x) or re.search(r"\btotal\b", x, re.I): break
            more.append(x)
        rest = l[m.end():]; N = [num(x) for x in SUM.findall(rest)]; days = []; Y = re.findall(r"(?<![\d/-])(20\d\d)(?![\d/-])", " ".join(more))
        for d in DAY.finditer(rest):
            try:
                if d[4]: days.append(dt.date(int(d[6]), int(d[5]), int(d[4])))
                else: days.append(dt.date(int(d[3] or Y.pop(0)), MON[d[2].lower()], int(d[1])))
            except (ValueError, IndexError): return None
        if len(N) < 3 or len(days) != 2 or days[0] == days[1]: return None
        a, b = sorted(days); p, v, r = N[:3]; y = (b - a).days / 365.25
        if not p or not 0 < r < 25 or not p * .999 <= v <= p * (1 + r / 400) ** (4 * y) * 1.02 + 1: return None
        R.append({"no": hashlib.sha256(m[1].encode()).hexdigest()[:10], "end4": m[1][-4:], "p": p, "m": v, "rate": r, "start": a.isoformat(), "end": b.isoformat()})
    if not R or not total or len(total) < 2 or abs(sum(x["p"] for x in R) - total[0]) > .02 or abs(sum(x["m"] for x in R) - total[1]) > .02: return None
    who = re.search(r"name\s*:\s*(.+)", t, re.I)
    return {"who": hashlib.sha256(re.sub(r"\W", "", who[1]).upper().encode()).hexdigest()[:10] if who else "one", "list": R}


def worth(x, day):
    """what a deposit is worth on a day: it grows evenly from the principal to the amount at maturity"""
    a, b, d = (dt.date.fromisoformat(s) for s in (x["start"], x["end"], day))
    if d < a: return None
    return round(x["p"] * (x["m"] / x["p"]) ** min(1, (d - a).days / max(1, (b - a).days)), 2)
