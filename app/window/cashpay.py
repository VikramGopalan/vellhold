"""cashpay.py: one payment typed in by hand: cash, or an account the app does not know."""
import datetime as dt, re
import groups, ledger
from connectors.common import num
No = groups.No; TODAY = lambda: dt.date.today().isoformat()


def amount(j, k, name, empty=False, zero=False, top=1e8):
    s = re.sub(r"[\s€$₹%]", "", str(j.get(k) if j.get(k) is not None else ""))
    if not s:
        if empty: return None
        raise No(name + " is missing.")
    if re.fullmatch(r"\d{1,3}(,\d{2,3})*,\d{3}|\d{1,3}(\.\d{3})+", s): s = re.sub("[.,]", "", s)  # 7,250 and 7.250 are thousands: cents have two digits
    v = num(s) if re.fullmatch(r"[\d.,]+", s) else None
    if v is None: raise No(name + " is not a number.")
    if v < 0 or v == 0 and not zero or v > top: raise No(name + " cannot be right.")
    return v


def day(j, k, name, future=False):
    try: d = dt.date.fromisoformat(str(j.get(k) or ""))
    except ValueError: raise No(name + " is missing.")
    if d.year < 2000 or not future and d > dt.date.today(): raise No(name + " lies in the future." if d.year >= 2000 else name + " cannot be right.")
    return d.isoformat()


def words(j, k, name="", most=80):
    s = re.sub(r"\s+", " ", str(j.get(k) or "")).strip()[:most]
    if not s and name: raise No(name + " is missing.")
    return s


def cats():
    with ledger.db() as c: return [[r[0], r[1], r[2]] for r in c.execute("select sub,cat,kind from category order by cat,sub")]


def pay(j):
    d, v, out, sub = day(j, "day", "The day"), amount(j, "amount", "The amount"), j.get("way") != "in", words(j, "sub", "The category"); kinds = {s: k for s, _, k in cats()}
    if sub not in kinds: raise No("This category does not exist.")
    if (kinds[sub] == "Income") == out and kinds[sub] in ("Income", "Expense"): raise No("“%s” is a category for money that %s." % (sub, "comes in" if out else "goes out"))
    text = words(j, "text", "The text"); n = int(round(v * 100)) * (-1 if out else 1); a, z = ((dt.date.fromisoformat(d) + dt.timedelta(x)).isoformat() for x in (-4, 4))
    with ledger.db() as c: near = c.execute("select date,text from payment where cents=? and date between ? and ? and status<>'Out' limit 1", (n, a, z)).fetchone()
    if j.get("try"): return {}
    if near and not j.get("sure"): return {"ask": "A payment of the same amount stands in the list on %s already: %s. Add this one too?" % (near[0], near[1][:60])}
    with ledger.LOCK, ledger.db() as c:
        k = b = "hand-%s-%d" % (d, n); i = 2
        while c.execute("select 1 from payment where bank_id=?", (k,)).fetchone(): k, i = "%s-%d" % (b, i), i + 1
        c.execute("insert into payment(date,text,cents,sub,status,note,partner,source,imported,bank_id) values(?,?,?,?,'OK',?,'','Entered by hand',?,?)", (d, text, n, sub, words(j, "note", most=300), TODAY(), k))
    return {"say": "%s is in your payments." % text}
