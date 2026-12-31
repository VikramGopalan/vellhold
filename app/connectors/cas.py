"""cas.py: the detailed Consolidated Account Statement of CAMS or KFintech: every mutual fund of a person in India, from all places where it was bought.
A line counts only if amount, units and price fit together and the balance of units goes on from the line before. So the result is right, or it says what is missing."""
import datetime as dt, re
N = r"(\(?-?[\d,]+\.\d{1,4}\)?)"
LINE = re.compile(r"^\s*(\d{2}-[A-Za-z]{3}-\d{4})\s+(.+?)\s+%s\s+%s\s+%s\s+%s\s*$" % (N, N, N, N))
knows = lambda t: bool(re.search(r"consolidated\s+account\s+statement", t, re.I)) and bool(re.search(r"\bINF[A-Z0-9]{8}\d\b", t))


def _n(s): v = float(re.sub(r"[(),-]", "", s)); return -v if s.startswith(("(", "-")) else v


def read(t):
    """([(day, isin, name, units, amount paid)], number of lines that do not fit, opening units of funds whose beginning is missing)"""
    out, bad, late = [], 0, []; isin = name = ""; have = None
    for l in t.splitlines():
        m = re.search(r"\b(INF[A-Z0-9]{8}\d)\b", l)
        if m and not LINE.match(l): isin = m.group(1); name = re.sub(r"\s+", " ", re.split(r"\s*-?\s*\(?ISIN", l[:m.start()], flags=re.I)[0]).strip(" -:("); name = re.sub(r"^[A-Z0-9]{2,12}-(?=\S)", "", name)[:80]; name = re.sub(r"\((?:Non-?Demat|Demat|Advisor|formerly|erstwhile).*", "", name, flags=re.I).strip(" -"); have = None; continue
        q = re.search(r"opening unit balance\D*([\d,]+\.\d+)", l, re.I)
        if q:
            have = _n(q.group(1))
            if have > .001 and isin: late.append(name)
            continue
        m = LINE.match(l)
        if not m or not isin: continue
        a, u, p, b = (_n(x) for x in m.groups()[2:])
        if not u: continue
        a = abs(a) * (1 if u > 0 else -1); fits = abs(abs(a) - abs(u) * p) <= max(2, abs(a) * .012) and (have is None or abs(have + u - b) < .01); have = b
        if not fits: bad += 1; continue
        out.append((dt.datetime.strptime(m.group(1).title(), "%d-%b-%Y").date(), isin, name, u, a))
    return out, bad, late


def table(R):
    """the same as a table every part of the app can read"""
    return "date;isin;name;type;units;amount\n" + "\n".join("%s;%s;%s;%s;%.4f;%.2f" % (d, i, n.replace(";", ","), "buy" if u > 0 else "sell", abs(u), abs(a)) for d, i, n, u, a in R)
