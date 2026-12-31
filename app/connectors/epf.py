"""epf.py: the member passbook of the provident fund in India (EPFO), a PDF for one member id and one or more years.
Every year is proven by its own printed sums: opening balance + contributions + transfers - withdrawals + interest = closing balance."""
import datetime as dt, hashlib, re
NAME, GIVES, HOW, FOR = "EPFO passbook", "epf", "file", "net"
N = r"(?:₹|Rs\.?)?\s*(-?\d[\d,]*(?:\.\d+)?)"; THREE = re.compile(r"(?<![\d,/-])" + N + r"\s+" + N + r"\s+" + N + r"\s*$")
ROW = re.compile(r"(?<!\d)(\d\d)[-/](\d\d)[-/](\d{4})\s+(CR|DR|\+|-)\s", re.I); DAY = re.compile(r"(\d\d)[-/](\d\d)[-/](\d{4})")
flat = lambda t: re.sub(r"[^a-z]", "", t.lower())


def knows(t):
    f = flat(t); return "obintupdatedupto" in f and "closingbalanceason" in f or old(t)
def old(t): f = flat(t); return "openingbalanceinterestupdatedupto" in f and "employeeshare" in f


def three(l):
    m = THREE.search(l); return [float(x.replace(",", "")) for x in m.groups()] if m else None
def day(l):
    m = DAY.search(l); return dt.date(int(m[3]), int(m[2]), int(m[1])) if m else None


def read(t):
    """{"who": a key without the number itself, "years": [{"open", "day", "rows": [[day, own, firm]], "interest", "end", "close"}]}. None if a year does not add up"""
    who = re.search(r"\b[A-Z]{5}\d{17}\b|\b[A-Z]{2}/[A-Z]{3}/\d+/\w+/\d+\b", t); Y, y = [], None
    for l in t.splitlines():
        f, n = flat(l), three(l)
        if "obintupdatedupto" in f: y = {"open": n, "day": day(l), "rows": [], "sum": {}, "interest": [0, 0, 0], "close": None}; Y.append(y); continue
        if y is None: continue
        if y["close"]: continue
        if "closingbalanceason" in f: y["close"], y["end"] = n, day(l); continue
        k = next((k for k, w in (("in", "totalcontributionsfortheyear"), ("moved", "totaltransferins"), ("out", "totalwithdrawalsfortheyear")) if w in f), None)
        if k: y["sum"][k] = n; continue
        if "intupdatedupto" in f: y["interest"] = n or y["interest"]; continue
        m = ROW.search(l)
        if m and n: s = -1 if m[4].upper() in ("DR", "-") else 1; y["rows"].append([dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat(), s * abs(n[0]), s * abs(n[1]), s * abs(n[2])])
    for y in Y:
        if not y["open"] or not y["close"] or not y["day"] or not y["end"] or "in" not in y["sum"]: return None
        S = [y["sum"].get(k) or [0, 0, 0] for k in ("in", "moved", "out")]; near = lambda a, b: abs(a - b) < 1.01
        if any(not near(y["open"][i] + S[0][i] + S[1][i] - abs(S[2][i]) + y["interest"][i], y["close"][i]) for i in (0, 1)): return None
        if any(not near(sum(r[i + 1] for r in y["rows"]), S[0][i] + S[1][i] - abs(S[2][i])) for i in (0, 1)): y["rows"] = None  # a row is missing: only the balances count
    return {"who": hashlib.sha256((who[0] if who else "one").encode()).hexdigest()[:10], "years": sorted(Y, key=lambda y: y["day"])} if Y else None


def months(R, today):
    """({month: balance at its end}, {month: paid in, less what was taken out}). The own and the employer's part; the third part belongs to the pension scheme and is no balance"""
    B, F, now = {}, {}, today.isoformat()[:7]
    for y in R["years"]:
        v = y["open"][0] + y["open"][1]; B[(y["day"] - dt.timedelta(1)).isoformat()[:7]] = v; e = y["end"].isoformat()[:7]
        for d, a, b, _ in sorted(y["rows"] or []): v += a + b; B[d[:7]] = v; F[d[:7]] = F.get(d[:7], 0) + a + b
        if e <= now or y["rows"] is None or any(y["interest"][:2]): B[min(e, now)] = y["close"][0] + y["close"][1]
    return {m: round(v, 2) for m, v in B.items() if m <= now}, {m: round(v, 2) for m, v in F.items() if m <= now}
