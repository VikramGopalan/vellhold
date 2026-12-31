"""degussa.py: Degussa gold savings plan, the statement as a PDF. Every purchase becomes gold in grams"""
import datetime as dt, re
from .common import num, pdate
NAME, GIVES, HOW, FOR = "Degussa gold savings plan", "gold", "file", "net"
knows = lambda t: "Goldsparplan" in t or "Sparziel" in t


ROW = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s+(Einzahlung|Auszahlung|Verkauf|Entnahme|Kauf)\s+\S+\s+([\d.]+,\d{2})\s*€\s+([\d.]+,\d{2})\s*€\s+[\d.,]+\s*STK\s+([\d.,]+)\s*g")


def read(t):
    """[(day, name, grams, euros paid)], below zero for a sale. None if the grams do not agree with the printed sum"""
    stand = re.search(r"Stand:\s*(\d{2}\.\d{2}\.\d{4})", t); out = [(pdate(d), k in ("Einzahlung", "Kauf"), abs(num(g)), abs(num(a))) for d, k, a, _, g in ROW.findall(t) or (english(t, pdate(stand.group(1))) if stand else [])]; total = re.search(r"Summe\s+Gewicht\s+([\d.,]+)\s*g", t)
    return None if not out or not total or abs(sum(g if up else -g for _, up, g, _ in out) - num(total.group(1))) > .01 * max(1, num(total.group(1))) else [(d, "Gold in grams", g if up else -g, a if up else -a) for d, up, g, a in out if g]


def table(R): return "date;isin;name;type;units;amount\n" + "\n".join("%s;XG0000GRAM01;%s;%s;%.4f;%.2f" % (d, n, "buy" if g > 0 else "sell", abs(g), abs(a)) for d, n, g, a in R)


EN = re.compile(r"(deposit|withdrawal|payout|sale|purchase)\s+\w+\s+€\s*([\d.,]+)\s+€\s*([\d.,]+)\s+[\d.,]+\s*(?:pcs|pieces|pc|piece)\.?\s+([\d.,]+)\s*g", re.I)
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
def english(text, stand):
    """Rows of a statement that the browser translated to English before it was saved. Its dates are torn apart
    ("4, deposit ... g October 2026 5, deposit"): the date of a row stands before it, and a lost month or year is
    the latest one that still fits, because the newest row comes first."""
    out, pos, newer = [], 0, stand
    for m in EN.finditer(text):
        gap = text[pos:m.start()]; pos = m.end(); full = re.findall(r"\d{2}\.\d{2}\.\d{4}", gap); day = pdate(full[-1]) if full else None
        if not day:
            dd = re.findall(r"(?<![\d.,])(\d{1,2}),", gap); mon = [w for w in re.findall(r"[a-z]+", gap.lower()) if w in MONTHS]; yr = re.findall(r"\b(20\d{2})\b", gap) if out else []
            if not dd: return []
            back = newer
            for _ in range(366 * 12):  # the latest day that fits what is left of the date
                if back.day == int(dd[-1]) and (not mon or back.month == MONTHS.index(mon[-1]) + 1) and (not yr or back.year == int(yr[-1])): day = back; break
                back -= dt.timedelta(days=1)
            if not day: return []
        newer = day; out.append((day.strftime("%d.%m.%Y"), {"deposit": "Einzahlung", "purchase": "Kauf", "sale": "Verkauf"}.get(m.group(1).lower(), "Auszahlung"), m.group(2), m.group(3), m.group(4)))
    return out
