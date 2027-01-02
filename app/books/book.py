"""book.py: what a person owns and owes, month by month. Everything is worked out from four plain lists, so nothing has to be corrected twice:
  accounts   what there is: cash, funds and shares, gold, homes, cars, loans
  entries    a value that was typed in for an account and a month. It counts until the next one
  loans      amount, interest, instalment and extra payments. The balance of every month follows from them
  trades     purchases and sales (data/broker). Units times the price of the day is the value
roll() writes the result as data/networth/networth.json, the form the whole app reads."""
import calendar, datetime as dt, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import land, paths, prices, store
TRADES, THINGS = os.path.join(paths.CORE, "ledger.json"), os.path.join(paths.BROKER, "instruments.json")
KINDS = {"cash": ("Cash", "asset", "Savings"), "funds": ("Equity", "asset", "Investments"), "bonds": ("Bonds", "asset", "Investments"), "gold": ("Gold", "asset", "Investments"), "home": ("Real Estate", "asset", "Home"), "car": ("Vehicle", "asset", "Car"), "loan": ("Home Mortgage", "liability", "Loan"), "metal": ("Gold", "asset", "Investments"), "crypto": ("Other", "asset", "Investments"), "other": ("Other", "asset", "Investments"), "epf": ("Bonds", "asset", "Investments"), "ppf": ("Bonds", "asset", "Investments"), "nps": ("Equity", "asset", "Investments"), "debt": ("Consumer Loan", "liability", "Loan")}
GRAMS = "XG0000GRAM01"  # gold bars and coins, one unit is one gram. No real security
FIRST = {"accounts": [], "entries": {}, "loans": {}, "allocRange": {"Equity": [55, 75], "Gold": [5, 15], "Cash and bonds": [15, 35]}, "plans": [], "forecast": {"careful": .03, "normal": .05, "good": .07, "prices": .02, "times": 25, "months": 6}}


class No(Exception):
    """in words for the person"""


def config(): return {**FIRST, **(store.load(paths.CONFIG, None) or {})}
def keep(c): store.save(paths.CONFIG, c); roll()
def things(): return store.load(THINGS, {})
def trades(): return {"lots": {}, "sells": {}, "divs": {}, **(store.load(TRADES, None) or {})}
def end(m): return "%s-%02d" % (m, calendar.monthrange(int(m[:4]), int(m[5:]))[1])
def step(m, n=1): i = int(m[:4]) * 12 + int(m[5:]) - 1 + n; return "%d-%02d" % (i // 12, i % 12 + 1)


def span(a, b):
    out = []
    while a <= b: out.append(a); a = step(a)
    return out


def owed(l, typed, until):
    """what is still owed at the end of every month. A typed balance counts instead of the calculated one"""
    out, b = {}, None
    for m in span(l["start"], until):
        if b is None: b = l["amount"]
        else:
            b = b - max(0, l["payment"] - b * l["rate"] / 12); b = max(0, b - (l.get("extra") or {}).get(m[5:], 0) - (l.get("once") or {}).get(m, 0))
        if m in typed: b = typed[m]
        out[m] = round(b, 2)
    return out


def car(typed, loses, m, before=False):
    """what a car is worth at the end of a month: an even course between two typed values, and after the last one it loses the same part every year"""
    K = sorted(typed); n = lambda a, b: int(b[:4]) * 12 + int(b[5:]) - int(a[:4]) * 12 - int(a[5:]); old = [k for k in K if k <= m]; new = [k for k in K if k > m]
    if not old: return typed[K[0]] if before else None
    if not new: return round(typed[old[-1]] * (1 - loses / 100) ** (n(old[-1], m) / 12), 2)
    a, b = old[-1], new[0]; return round(typed[a] + (typed[b] - typed[a]) * n(a, m) / n(a, b), 2)


def _at(line, days, day):
    import bisect
    i = bisect.bisect_right(days, day) - 1; return line[days[i]] if i >= 0 else line[days[0]] if days else 0


def roll(today=None):
    """builds every month from the first entry until today"""
    c, today = config(), (today or dt.date.today()).isoformat(); now = today[:7]; T, H = trades(), things(); every = prices._all()
    starts = [m for e in c["entries"].values() for m in e] + [l["start"] for l in c["loans"].values()] + [r[0][:7] for k in ("lots", "sells") for L in T[k].values() for r in L]
    months = span(min(starts or [now]), now); rows = {m: {"m": m, "fx": 1, "bal": {}, "flow": {}, "inc": {}} for m in months}; held = []
    for a in c["accounts"]:
        i, typed = a["id"], c["entries"].get(a["id"], {})
        if i in c["loans"]:
            for m, v in owed(c["loans"][i], typed, now).items(): rows[m]["bal"][i] = v
        elif a.get("from") == "trades":
            for k, x in H.items():
                if x["acct"] != i: continue
                line = every.get(k, {}); buys, sells = T["lots"].get(k, []), T["sells"].get(k, []); old = {r[0]: r[2] / r[1] for r in buys + sells if r[1] and line and r[0] < min(line)}; line = dict(sorted({**old, **line}.items())) if old else line; days = list(line)  # before the first known price: what was paid
                if not days: line = {r[0]: r[2] / r[1] for r in buys if r[1]}; days = sorted(line)  # no price yet: the price that was paid
                for m in months:
                    e = min(end(m), today); u = sum(r[1] for r in buys if r[0] <= e) - sum(r[1] for r in sells if r[0] <= e); f = sum(r[2] for r in buys if r[0][:7] == m) - sum(r[2] for r in sells if r[0][:7] == m); g = sum(r[1] for r in T["divs"].get(k, []) if r[0][:7] == m); r = rows[m]
                    if u > 1e-9: r["bal"][i] = round(r["bal"].get(i, 0) + u * _at(line, days, e), 2)
                    if f: r["flow"][i] = round(r["flow"].get(i, 0) + f, 2)
                    if g: r["inc"][i] = round(r["inc"].get(i, 0) + g, 2)
                u, cost = left(buys, sells)
                if u > 1e-9: held.append({"id": k, "auto": True, "acct": i, "name": x["name"], "symbol": k, "units": round(u, 4), "cost": round(cost, 2), "value": round(u * _at(line, days, today), 2), "asOf": days[-1] if days else today})
        elif typed and a["cls"] == "Vehicle":
            for m in months: v = car(typed, a.get("loses", 12), m, a.get("before")); v is None or rows[m]["bal"].__setitem__(i, v)
            if not a.get("before"): rows[min(typed)]["flow"][i] = typed[min(typed)]  # the day it was bought is no gain
        elif typed and i in (c.get("fds") or {}):  # a fixed deposit grows by itself. What is typed in later counts more
            from connectors import fd
            x = c["fds"][i]; first = x["start"][:7]; hand = None
            for m in months:
                if m in typed and m > first: hand = typed[m]
                v = fd.worth(x, min(end(m), today)) if hand is None else hand
                if x.get("gone") and m >= x["gone"]: v = 0; m == x["gone"] and rows[m]["flow"].__setitem__(i, -(fd.worth(x, today) if hand is None else hand))
                if v is not None: rows[m]["bal"][i] = v
            if first in rows: rows[first]["flow"][i] = round(rows[first]["flow"].get(i, 0) + x["p"], 2)
        elif typed:
            v = typed[min(typed)] if a.get("before") else None  # nobody knows what it was before: then it was the same
            for m in months:
                if m in typed:
                    if v is None and a["cls"] != "Cash": rows[m]["flow"][i] = typed[m]  # the day it was bought is no gain
                    v = typed[m]
                if v is not None: rows[m]["bal"][i] = v
    for i, L in (c.get("paid") or {}).items():  # paid in every month, so only the interest counts as growth
        first = min(c["entries"].get(i) or [now])
        for m, v in L.items():
            if m in rows and m > first: rows[m]["flow"][i] = round(rows[m]["flow"].get(i, 0) + v, 2)
    for i, L in (c.get("interest") or {}).items():
        for m, v in L.items():
            if m in rows: rows[m]["inc"][i] = v
    W = {"schema": 1, "rev": 1, "settings": {"allocRange": c["allocRange"]}, "accounts": [{"id": a["id"], "name": a["name"], "kind": a["kind"], "country": a.get("country") or land.name(), "category": a.get("category") or "", "cls": a["cls"], "ccy": "EUR", "institution": a.get("by") or ""} for a in c["accounts"]], "months": list(rows.values()), "holdings": held}
    W["months"][-1]["asOf"] = today; store.save(paths.WORTH, W); return W


def fifo(buys, sells):
    """(what is still there [[day, units, paid]], what every sale had cost [[row of the sale, paid for it, units without a purchase]]).
    What was bought first is sold first, inside the same folio, as the fund houses in India and Kuvera count it. Only if that folio has none left, the oldest of all"""
    L, S = [], []
    for d, k, n, a, f, r in sorted([(r[0], 0, r[1], r[2], r[4] if len(r) > 4 else "", r) for r in buys] + [(r[0], 1, r[1], r[2], r[3] if len(r) > 3 else "", r) for r in sells], key=lambda x: x[:4]):
        if k == 0: L.append([d, n, a, f]); continue
        cost = 0.
        while n > 1e-9 and L:
            i = next((i for i, l in enumerate(L) if l[3] == f), 0); l = L[i]; q = min(1, n / l[1]) if l[1] > 0 else 1; n -= l[1] * q; cost += l[2] * q
            if q >= 1 - 1e-9: L.pop(i)
            else: l[1] *= 1 - q; l[2] *= 1 - q
        S.append([r, cost, max(0, n)])
    return [l[:3] for l in L], S


def left(buys, sells):
    """(units, what was paid for them) that are still there"""
    L = fifo(buys, sells)[0]; return sum(x[1] for x in L), sum(x[2] for x in L)


# ---------- what is typed in the app ----------
TYPES = [("Gold and silver", r"\bgold\b|\bsilver\b"), ("Bonds", r"\bbonds?\b|\bgilt\b|\bdebt\b|liquid|overnight|money market|duration|banking (?:and|&) psu|corporate b|credit risk|treasury|anleihe|renten"),
         ("Tax saver", r"\belss\b|tax ?saver"), ("Mixed", r"hybrid|balanced|multi[- ]?asset|allocation|equity savings|arbitrage|retirement|children|mischfonds|lifestrategy"),
         ("Index funds", r"\bindex\b|nifty|sensex|\betf\b|bees\b|msci|s ?& ?p ?\d|stoxx|ftse|all[- ]?world|acwi|ishares|xtrackers|amundi|vaneck|spdr|lyxor|invesco|wisdomtree|vanguard"),
         ("Small companies", r"small ?-?cap"), ("Large and mid-size companies", r"large (?:&|and) ?mid"), ("Mid-size companies", r"mid ?-?cap"), ("Large companies", r"large ?-?cap|blue ?chip|top 100"),
         ("Companies of every size", r"flexi ?-?cap|multi ?-?cap|focus(?:ed)?\b|\bvalue\b|contra\b")]
FUND = re.compile(r"\bfunds?\b|fonds|\bucits\b|\bidcw\b|\b(?:direct|regular)\b.{0,12}\b(?:plan|growth|option)\b|\bgrowth (?:direct|regular|option|plan)|\belss\b|(?:large|mid|small|flexi|multi) ?-?cap\b|\betf\b|bees\b|ishares|xtrackers|amundi|vaneck|spdr|lyxor|invesco|wisdomtree|vanguard|\bindex\b|\bnifty|\bsensex|\bmsci\b|\bdeka|\bdws\b|\bunion ?inv|\buni(?:global|rak|fav)|carmignac|flossbach")


def told():
    """what the person said about a holding, on the page What you own"""
    return store.load(os.path.join(paths.DATA, "settings", "window.json"), {}).get("inside", {})


def sort_of(k, x, said=None):
    """("Stock", "Fund" or "Gold", what kind of fund). In India the ISIN says it for sure: INF is a fund, INE a company. Else the name does"""
    n = str(x.get("name") or "").lower()
    if x.get("kind") == "Gold" or k == GRAMS: return "Gold", "Gold and silver"
    if x.get("kind") == "Stock" or re.match(r"INE|IN9", k): return "Stock", "Companies"
    said = said or {}; one = said.get("c") and not said.get("as") and not said.get("ai")
    if not re.match(r"INF|XF", k) and (one or not FUND.search(n) and not said.get("as") and not re.match(r"IE|LU", k)): return ("Fund", "Bonds") if k.startswith("IN0") else ("Stock", "Companies")
    return "Fund", next((t for t, r in TYPES if re.search(r, n)), "Other funds")


def _id(name, have):
    a = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "account"; n, k = a, 1
    while n in have: k += 1; n = "%s-%d" % (a, k)
    return n


def _sum(v, what="amount", low=0):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v < 1e9: raise No("Check the %s." % what)
    return v


def _month(m):
    if not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", str(m or "")) or m > dt.date.today().isoformat()[:7]: raise No("Choose a month that is not in the future.")
    return m


def account(j):
    """a new account, or another name"""
    c = config(); name = " ".join(str(j.get("name") or "").split())[:60]
    if not name: raise No("The account needs a name.")
    old = next((a for a in c["accounts"] if a["id"] == j.get("id")), None)
    if j.get("id") and not old: raise No("This account does not exist any more.")
    if old: old["name"] = name; return keep(c)
    k = j.get("kind")
    if k == "grams":
        if land.code() != "DE": raise No("The gold price in grams is only there for Germany.")
        if any(a.get("grams") for a in c["accounts"]): raise No("Your gold in grams is here already. Press Buy or sell there.")
        g, v = _sum(j.get("grams"), "grams", .001), _sum(j.get("amount"), "amount", .01)
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(j.get("day") or "")) or j["day"] > dt.date.today().isoformat(): raise No("Choose the day you bought it.")
        i = _id(name, {a["id"] for a in c["accounts"]}); c["accounts"].append({"id": i, "name": name, "cls": "Gold", "kind": "asset", "category": "Investments", "country": land.name(), "from": "trades", "grams": True}); H = things()
        H[GRAMS] = {"name": name, "acct": i, "kind": "Gold", "group": ""}; os.makedirs(paths.BROKER, exist_ok=True); store.save(THINGS, H); store.save(paths.CONFIG, c); return trade({"isin": GRAMS, "day": j["day"], "units": g, "amount": v})
    if k not in KINDS: raise No("Choose what it is.")
    cls, kind, cat = KINDS[k]; i = _id(name, {a["id"] for a in c["accounts"]}); a = {"id": i, "name": name, "cls": cls, "kind": kind, "category": cat, "country": str(j.get("country") or land.name())[:40]}
    if kind == "liability":
        l = {"start": _month(j.get("month")), "amount": _sum(j.get("amount"), "amount", .01), "rate": _sum(j.get("rate"), "interest") / 100, "payment": _sum(j.get("payment"), "instalment", .01)}
        if l["rate"] > .6: raise No("Check the interest.")
        if l["payment"] <= l["amount"] * l["rate"] / 12: raise No("The instalment is smaller than the interest. The loan would never end.")
        if j.get("extra"): l["extra"] = {"%02d" % int(j.get("in") or 12): _sum(j["extra"], "extra payment")}
        if j.get("until"): l["until"] = str(j["until"])[:7]
        if j.get("max"): l["max"] = _sum(j["max"], "limit")
        c["loans"][i] = l
    elif j.get("trades"): a["from"] = "trades"
    else:
        m, v = _month(j.get("month")), _sum(j.get("amount")); c["entries"][i] = {m: v}
        if j.get("since"):
            if _month(j["since"]) > m: raise No("You had it later than this value.")
            c["entries"][i][j["since"]] = v
        else: a["before"] = True
    c["accounts"].append(a); keep(c)


def value(j):
    """the value of an account at the end of a month"""
    c = config(); a = next((a for a in c["accounts"] if a["id"] == j.get("id")), None)
    if not a: raise No("This account does not exist any more.")
    if a.get("from") == "trades": raise No("This value comes from your purchases and the prices.")
    if a["cls"] == "Vehicle" and j.get("loses") is not None:
        if not 0 <= _sum(j["loses"], "percent") < 100: raise No("Check the percent.")
        a["loses"] = j["loses"]
    m = _month(j.get("month")); b = (c.get("banks") or {}).get(a["id"])
    if b: import learn; b.update(day=min(end(m), dt.date.today().isoformat()), v=_sum(j.get("amount"), low=-1e9)); learn.balances(c); return keep(c)  # the other months follow from the payments
    if a["id"] in c["loans"] and m < c["loans"][a["id"]]["start"]: raise No("The loan began later.")
    c["entries"].setdefault(a["id"], {})[m] = _sum(j.get("amount")); keep(c)


def remove(i):
    c = config()
    if any(x["acct"] == i for x in things().values()): raise No("There are purchases in this account. It stays.")
    c["accounts"] = [a for a in c["accounts"] if a["id"] != i]; c["entries"].pop(i, None); c["loans"].pop(i, None); (c.get("banks") or {}).pop(i, None); (c.get("paid") or {}).pop(i, None); (c.get("fds") or {}).pop(i, None); keep(c)


CODE = re.compile(r"[A-Z]{2}[A-Z0-9]{9}[0-9]")


def trade(j, last=True):
    """one purchase or sale. A new security needs its account"""
    k = re.sub(r"\s", "", str(j.get("isin") or "")).upper(); day = str(j.get("day") or "")
    if not CODE.fullmatch(k): raise No("The ISIN has two letters and ten more characters. It stands on the statement of your broker.")
    try: ok = dt.date.fromisoformat(day) <= dt.date.today()
    except ValueError: ok = False
    if not ok: raise No("Choose a day that is not in the future.")
    u, v = _sum(j.get("units"), "units", 1e-6), _sum(j.get("amount"), "amount", .01); H, T, c = things(), trades(), config()
    if k not in H:
        name = " ".join(str(j.get("name") or "").split())[:80]; i = j.get("account") or next((a["id"] for a in c["accounts"] if a.get("from") == "trades"), None)
        if not name: raise No("Write the name of the fund or share.")
        if not i:
            i = _id("Funds and shares", {a["id"] for a in c["accounts"]}); c["accounts"].append({"id": i, "name": "Funds and shares", "cls": "Equity", "kind": "asset", "category": "Investments", "country": land.name(), "from": "trades"}); store.save(paths.CONFIG, c)
        if not any(a["id"] == i and a.get("from") == "trades" for a in c["accounts"]): raise No("Choose an account for purchases.")
        H[k] = {"name": name, "acct": i, "kind": "Fund", "group": ""}; os.makedirs(paths.BROKER, exist_ok=True); store.save(THINGS, H)
    row = [day, round(u, 6), round(v, 2)]; side = "sells" if j.get("sell") else "lots"; L = T[side].setdefault(k, [])
    if not j.get("again") and any(r[:3] == row for r in L): return False
    if side == "sells" and u > left([r for r in T["lots"].get(k, []) if r[0] <= day], [r for r in T["sells"].get(k, []) if r[0] <= day])[0] + 1e-6: raise No("You did not have so many units on that day.")
    f = str(j.get("folio") or "")[:40]; L.append((row if side == "sells" else row + ["typed"]) + ([f] if f else [])); L.sort(key=lambda r: r[0]); os.makedirs(paths.CORE, exist_ok=True); store.save(TRADES, T)
    if last: roll()
    return True


def dividend(j, last=True):
    """money a fund or a share paid out. False if it was here already"""
    k, day = str(j.get("isin") or ""), str(j.get("day") or "")
    if k not in things(): raise No("Choose the fund or share.")
    try: ok = dt.date.fromisoformat(day) <= dt.date.today()
    except ValueError: ok = False
    if not ok: raise No("Choose a day that is not in the future.")
    v = round(_sum(j.get("amount"), "amount", .01), 2); T = trades(); L = T["divs"].setdefault(k, [])
    if [day, v] in [r[:2] for r in L]:
        if last: raise No("This dividend is here already.")
        return False
    L.append([day, v]); L.sort(key=lambda r: r[0]); os.makedirs(paths.CORE, exist_ok=True); store.save(TRADES, T)
    if last: roll()
    return True


def cash(rows, T=None):
    """keeps what came to the broker and what left it. The same file twice changes nothing"""
    from collections import Counter
    from connectors import broker_csv
    X = {(d.isoformat(), i): v for d, i, v in broker_csv.taxes(rows)}; T = trades()
    if X or "taxed" not in T: T["taxed"] = [[*k, v] for k, v in sorted({**{(r[0], r[1]): r[2] for r in T.get("taxed") or []}, **X}.items())]; os.makedirs(paths.CORE, exist_ok=True); store.save(TRADES, T)
    L = [[d.isoformat(), a, t] for d, a, t in broker_csv.cash(rows)]
    if not L: return
    T = trades(); have = [list(r) for r in T.get("cash") or []]; old = Counter((r[0], r[1]) for r in have)
    for r in L:
        if old[r[0], r[1]] > 0: old[r[0], r[1]] -= 1
        else: have.append(r)
    days = broker_csv.span(rows); T["cash"] = sorted(have); T["told"] = sorted({tuple(x) for x in T.get("told") or []} | {days}); os.makedirs(paths.CORE, exist_ok=True); store.save(TRADES, T)


def cash_again():
    """once: the lists that were brought before the app kept the payments"""
    from connectors.common import read_csv_any
    d = os.path.join(paths.BROKER, "imported")
    if {"told", "taxed"} <= {*trades()} or not os.path.isdir(d): return
    for n in sorted(os.listdir(d)):
        try: cash(read_csv_any(os.path.join(d, n)))
        except Exception as e: print("Payments to the broker:", type(e).__name__, flush=True)
    T = trades()
    if "told" not in T and (T["lots"] or T["sells"]): T["told"] = []; store.save(TRADES, T)


WITHHELD = [b * s * 1.04 for b in (.1, .125, .15, .2, .3) for s in (1, 1.1, 1.15)]  # tax kept from people who live outside India, with surcharge and cess


def grams_home(name):
    """the place of gold that is counted in grams"""
    c, H = config(), things(); i = next((a["id"] for a in c["accounts"] if a.get("grams")), None)
    if not i: i = _id(name, {a["id"] for a in c["accounts"]}); c["accounts"].append({"id": i, "name": name, "cls": "Gold", "kind": "asset", "category": "Investments", "country": land.name(), "from": "trades", "grams": True}); store.save(paths.CONFIG, c)
    H[GRAMS] = {"name": name, "acct": i, "kind": "Gold", "group": ""}; os.makedirs(paths.BROKER, exist_ok=True); store.save(THINGS, H)


def broker_file(path):
    """a list of trades from the broker, as a CSV file. Returns how many are new, or None if it is no such list"""
    from connectors import broker_csv
    from connectors.common import read_csv_any
    rows = read_csv_any(path); R = broker_csv.read(rows, land.code())
    if R is None: return None
    from collections import Counter
    cash(rows); n = 0; T = trades(); have = {s: {k: Counter(tuple(r[:3]) for r in L) for k, L in T[s].items()} for s in ("lots", "sells")}
    kept = {}
    for d, i, name, u, a, f, gross in sorted(R, key=lambda r: (r[0], r[3] < 0)):  # two equal lines can be two purchases on one day: as many count as the longer list has
        if not a: continue
        if i == GRAMS and i not in things(): grams_home(name)
        q = have["sells" if u < 0 else "lots"].setdefault(i, Counter()); was = (d.isoformat(), round(abs(u), 6), round(gross or 0, 2))
        if gross and q[was] > 0: q[was] -= 1; continue  # here already, with the tax that was kept
        if gross and gross - a > .05:  # who lives abroad gets less for a sale: the fund house kept the tax. The gain counts before it
            T = trades(); g = gross - fifo(T["lots"].get(i, []), [*T["sells"].get(i, []), [d.isoformat(), abs(u), gross, f]])[1][-1][1]
            if g > 0 and any(abs(gross - a - r * g) < max(.0015 * g, 1) for r in WITHHELD): kept[d.isoformat(), i] = round(kept.get((d.isoformat(), i), 0) + gross - a, 2); a = gross
        row = (d.isoformat(), round(abs(u), 6), round(abs(a), 2))
        if q[row] > 0: q[row] -= 1; continue
        n += bool(trade({"isin": i, "name": name or i, "day": row[0], "units": abs(u), "amount": abs(a), "sell": u < 0, "folio": f, "again": True}, last=False))
    if kept: T = trades(); T["taxed"] = [[*k, v] for k, v in sorted({**{(r[0], r[1]): r[2] for r in T.get("taxed") or []}, **kept}.items())]; store.save(TRADES, T)
    have = things(); n += sum(dividend({"isin": i, "day": d.isoformat(), "amount": a}, last=False) for d, i, a in broker_csv.divs(rows) if i in have); roll(); return n
