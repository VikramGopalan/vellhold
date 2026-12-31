"""figures.py: every figure of the app window, read from the database. Nothing is calculated twice: the book of accounts, the portfolio, the ledger and the groups give their own results.
  all(at)               everything the seven areas show
  payments(month, cat)  the single payments of one category in one month
python3 figures.py <out.json>   the same as a file, for a test
What belongs to one person (which loan is on which home, what insurances there are, which categories are savings) is a setting or data, never a name in here."""
import hashlib, base64, datetime as dt, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[1:1] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "income"), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "books"), os.path.dirname(os.path.abspath(__file__))]
import book, connectors, deep, depth, future, groups, helper, land, learn, ledger, links, notes, papers, risks, tax, touched, year, paths, portfolio, prices, protect, store
from shared import dollar
J = lambda *p, d=None: store.load(os.path.join(*p), d)
AREA = {"Cash": "cash", "Real Estate": "home", "Vehicle": "home"}  # every other class of an account is an investment
SETTING = os.path.join(paths.DATA, "settings", "window.json")
FIRST = {"saving": ["Investments"], "outside": ["Transfer", "Carryover"], "cover": ["Insurance"], "back": ["Refunds or Adjustments"], "good": [], "need": [], "by": {}, "keep": [], "kids": [], "loans": {}, "repay": {}}  # categories: what is put aside, what only moves (a category or a subcategory; a carryover is money of the month before, no income), what is an insurance. back: money that comes back makes the spending smaller, it is no income
# by: which bank, broker or insurer an account or an insurance belongs to, for its logo. keep: accounts that are never sold to live from them. repay: the extra payments tried on each loan. loans: what the bank allows
# good, need: subcategories that are worth it, and those that had to be paid. All others count as a choice
# prices against the year before stand in books/land.json, in percent (Destatis for Germany, MoSPI for India), one more every January


def setting(): return {**FIRST, **store.load(SETTING, {})}


def bond_funds(W, acc):
    """bond funds that lie in an account for shares: what they were worth at the end of every month, so they count as bonds"""
    H, T, every, out = book.things(), book.trades(), prices._all(), {}
    for k, x in H.items():
        a = acc.get(x.get("acct"))
        if not a or a["cls"] != "Equity" or book.sort_of(k, x) != ("Fund", "Bonds"): continue
        buys, sells, line = T["lots"].get(k, []), T["sells"].get(k, []), every.get(k) or {}; line = dict(sorted({**{r[0]: r[2] / r[1] for r in buys if r[1] and (not line or r[0] < min(line))}, **line}.items())); days, h = list(line), {}
        for m in W["months"] if days else []:
            e = book.end(m["m"]); u = sum(r[1] for r in buys if r[0] <= e) - sum(r[1] for r in sells if r[0] <= e)
            if u > 1e-9: h[m["m"]] = [round(u * book._at(line, days, e), 2)]
        out[k] = {"acct": x["acct"], "bonds": 1, "history": h}
    return out


def reasons(W, acc, bonds):
    """month by month: what every kind in every country is worth, and why net worth changed: [money put in, earned by investments, the exchange rate, homes and car, not recorded]."""
    kinds, why, old = [], [], None
    for m in W["months"]:
        fx = lambda k, q: q["fx"] if acc[k]["ccy"] == "INR" else 1; now = {k: (m["bal"].get(k) or 0) / fx(k, m) for k in acc}; r = {}
        for k, v in now.items():
            if acc[k]["kind"] != "liability" and abs(v) >= .005: n = acc[k]["country"] + "|" + acc[k]["cls"]; r[n] = r.get(n, 0) + v
        for i, x in bonds.items():
            if m.get("look") or m["m"] in x["history"]:
                v = min(((m.get("look") or {}).get(i) or x["history"].get(m["m"]) or [0])[0], now.get(x["acct"], 0)) * x["bonds"]; c = acc[x["acct"]]; r[c["country"] + "|" + c["cls"]] -= v; r[c["country"] + "|Bonds"] = r.get(c["country"] + "|Bonds", 0) + v
        kinds.append({k: round(v, 2) for k, v in r.items()}); total = lambda b: sum(-v if acc[k]["kind"] == "liability" else v for k, v in b.items())
        if old:
            p, was = old; flow, inc = m.get("flow") or {}, m.get("inc") or {}; got = [0, 0, 0, 0]  # earned and homes: in euros, and without the move of the exchange rate
            for k, a in acc.items():
                if a["kind"] == "liability": continue
                own, home = AREA.get(a["cls"]) is None, AREA.get(a["cls"]) == "home"; i = inc.get(k) or 0; f = flow.get(k) or 0
                if own or home: e = now[k] - was[k] - f / fx(k, m) + (i / fx(k, m) if own else 0); l = ((m["bal"].get(k) or 0) - (p["bal"].get(k) or 0) - f + (i if own else 0)) / p["fx"] if a["ccy"] == "INR" else e
                else: e = l = i / fx(k, m)
                got[2 if home else 0] += e; got[3 if home else 1] += l
            d = total(now) - total(was); known = not m.get("baseline")
            why.append([round(v, 2) for v in ((d - got[0] - got[2], got[1], got[0] - got[1] + got[2] - got[3], got[3], 0) if known else (0, 0, 0, 0, d))])
        else: why.append([0, 0, 0, 0, 0])
        old = m, now
    return kinds, why


def worth():
    """net worth month by month in three parts, and the accounts of today"""
    W = J(paths.WORTH); acc = {a["id"]: a for a in W["accounts"]}
    eur = lambda m, k: (m["bal"].get(k) or 0) / (m["fx"] if acc[k]["ccy"] == "INR" else 1)
    out = []
    for m in W["months"]:
        r = {"m": m["m"], "invest": 0, "cash": 0, "home": 0, "debt": 0}
        for k, a in acc.items(): r["debt" if a["kind"] == "liability" else AREA.get(a["cls"], "invest")] += eur(m, k)
        out.append([r["m"], *(round(r[k], 2) for k in ("invest", "cash", "home", "debt"))])
    n = W["months"][-1]
    now = [{"id": k, "name": a["name"], "cls": a["cls"], "country": a["country"], "debt": a["kind"] == "liability", "area": AREA.get(a["cls"], "invest"), "v": round(eur(n, k), 2), "line": [round(eur(m, k), 2) for m in W["months"][-60:]]} for k, a in acc.items() if abs(eur(n, k)) >= .5]
    cost = {}
    for h in W["holdings"]:
        a = acc.get(h.get("acct")); fx = n["fx"] if a and a["ccy"] == "INR" else 1
        if a: cost.setdefault(a["id"], []).append({"id": h.get("id"), "isin": h.get("symbol"), "units": h.get("units"), "asOf": h.get("asOf"), "name": h["name"], "v": round((h.get("value") or 0) / fx, 2), "cost": round((h.get("cost") or 0) / fx, 2)})
    B = bond_funds(W, acc); kinds, why = reasons(W, acc, B); by = setting()["by"]
    for a in now: a["by"] = by.get(a["id"])
    mix = {"Shares and funds": 0, "Gold": 0, "Cash and bonds": 0}
    for a in now:
        if a["debt"] or a["area"] == "home" or a["cls"] == "Other": continue
        mix["Gold" if a["cls"] == "Gold" else "Cash and bonds" if a["cls"] in ("Cash", "Bonds") else "Shares and funds"] += a["v"]
    for x in B.values():
        v = x["history"].get(n["m"], [0])[0]; mix["Shares and funds"] -= v; mix["Cash and bonds"] += v
    return {"months": out, "accounts": now, "inside": cost, "mix": [[k, round(v, 2)] for k, v in mix.items()], "range": W["settings"].get("allocRange"), "kinds": kinds, "why": why, "fx": n["fx"], "rates": [m["fx"] for m in W["months"]] if any(a["ccy"] == "INR" for a in acc.values()) else None, "usd": dollar.months([m["m"] for m in W["months"]]) if land.code() == "DE" else None, "asOf": n.get("asOf") or n["m"]}


MOVES = os.path.join(paths.STATE, "moves.json")


def before(W, P):
    """once: what moved since the end of last month, before the first look. The month ends know no days, so it is one line for the whole time"""
    import calendar, moves
    try:
        if len(W["months"]) < 2 or (store.load(MOVES, None) or {}).get("filled"): return
        a, b = W["months"][-2:]; y, m = int(a["m"][:4]), int(a["m"][5:7]); base = "%s-%02d" % (a["m"], calendar.monthrange(y, m)[1]); one = {}
        for x in P.values(): one.setdefault(x["a"], x)
        L = [x for x in W["accounts"] if not (one.get(x["id"]) or {}).get("own")]  # own entries are no movement
        moves.fill(MOVES, base, moves.month(L, a, b, lambda k: (one.get(k) or {}).get("k") or "money", lambda k: (one.get(k) or {}).get("by") or ""))
    except Exception as e: print("The days before:", type(e).__name__, flush=True)


def moved(now=None):
    """writes down why net worth is another one than before (app/moves.py), and tells who supplies which figure"""
    import moves
    C = book.config(); W = J(paths.WORTH); acc = {a["id"]: a for a in W["accounts"]}; n = W["months"][-1]; India = land.code() == "IN"; fake = (store.load(paths.CONFIG, None) or {}).get("sample"); P, S = {}, {}; day = n.get("asOf") or ""
    price = "Invented prices" if fake else "Exchange and fund houses in India" if India else "Tradegate"; mine = set((store.load(paths.CONFIG, None) or {}).get("loans") or {})
    for i, a in acc.items():
        b = n["bal"].get(i) or 0; s = -1 if a["kind"] == "liability" else 1; kind = "gold" if a["cls"] == "Gold" else "price"; held = False
        for h in (h for h in W["holdings"] if h.get("acct") == i and h.get("value") is not None):
            held = True; P[i + "|" + str(h.get("id") or h["name"])] = {"n": h["name"], "k": kind, "c": "", "s": s, "u": h.get("units"), "v": round(h["value"], 2), "by": price, "t": h.get("asOf") or day, "a": i}
        if held or not b: continue
        k = "debt" if s < 0 else "thing" if AREA.get(a["cls"]) == "home" else "gold" if kind == "gold" else "money"
        by = "Your loan plan" if i in mine else "Calculated by the app" if a["cls"] == "Vehicle" else "Your bank file or entry" if k == "money" else "Your own entry"
        P[i] = {"n": a["name"], "k": k, "c": "", "s": s, "u": None, "v": round(b, 2), "by": by, "t": day if i in mine or a["cls"] == "Vehicle" else "", "a": i}
        E = C["entries"].get(i) or {}
        if a["cls"] == "Vehicle": P[i]["rule"] = hashlib.sha256(json.dumps([E, next((x.get("loses") for x in C["accounts"] if x["id"] == i), None)], sort_keys=True).encode()).hexdigest()[:12]  # typed anew: no movement. It loses value by itself: one
        elif E and i not in mine and i not in (C.get("banks") or {}): P[i]["own"] = 1
    if not P: return None
    moves.look(P, {}, {}, MOVES, now); before(W, P)
    for x in P.values(): q = S.setdefault(x["by"], {"by": x["by"], "for": {}, "v": 0, "t": ""}); q["for"][acc[x["a"]]["name"]] = 1; q["v"] = round(q["v"] + abs(x["v"]), 2); q["t"] = max(q["t"], str(x["t"] or ""))
    return {**moves.show(MOVES), "who": sorted(({**q, "for": list(q["for"])} for q in S.values()), key=lambda q: -q["v"])}


def cats3():
    import cashpay
    return cashpay.cats()


def money():
    """in, out and what is put aside, month by month and by category"""
    s = setting(); out = {}; subs = {}
    with ledger.db() as c:
        kind = {r[1]: (r[0], r[2]) for r in c.execute("select cat,sub,kind from category")}
        rows = c.execute("select substr(date,1,7),sub,sum(cents) from payment where status='OK' group by 1,2 order by 1").fetchall(); last = c.execute("select max(date) from payment").fetchone()[0] or ""
        wait = c.execute("select count(*) from payment where status in (?,?)", ledger.WAIT).fetchone()[0]
        year = (dt.date.fromisoformat(last) - dt.timedelta(365)).isoformat() if last else ""
        cover = [[r[0], round(-r[1] / 100, 2), r[2]] for r in c.execute("select p.sub,sum(p.cents),max(p.date) from payment p join category k on k.sub=p.sub where p.status='OK' and p.date>? and k.cat in (%s) group by 1 order by 2" % ",".join("?" * len(s["cover"])), (year, *s["cover"]))]
        cats = [[r["cat"], r["sub"], r["kind"]] for r in c.execute("select cat,sub,kind from category order by id")]
    cover += [[x["name"], x["year"], ""] for x in s.get("covers", []) if x.get("year") and x["name"] not in {r[0] for r in cover}]; cover.sort(key=lambda r: -r[1])
    for m, sub, v in rows:
        cat, k = kind.get(sub, ("Other", "Expense")); v = v / 100; x = out.setdefault(m, {"in": {}, "out": {}, "aside": 0})
        if k == "Not Reported" or cat in s["outside"] or sub in s["outside"]: continue
        if cat in s["saving"]: x["aside"] -= v
        elif sub in s["back"]: x["out"]["Money back"] = round(x["out"].get("Money back", 0) - v, 2)
        elif k == "Income": x["in"][sub] = round(x["in"].get(sub, 0) + v, 2)
        else: x["out"][cat] = round(x["out"].get(cat, 0) - v, 2); subs.setdefault(m, {})[sub] = round(-v, 2)
    return {"months": [[m, x["in"], x["out"], round(x["aside"], 2)] for m, x in sorted(out.items())] or [[dt.date.today().isoformat()[:7], {}, {}, 0]], "last": last, "wait": wait, "cover": cover, "cats": cats, "list": [list(x) for x in cats3()], "by": s["by"], "subs": subs, "kinds": {k: w for w in ("need", "good") for k in s[w]}, "prices": land.look()["prices"]}


def flow():
    """subcategory: does it come in (in), go out (out), get put aside (aside) or only move (nothing). The same rules as in money()"""
    s = setting()
    with ledger.db() as c:
        return {r["sub"]: "" if r["kind"] == "Not Reported" or r["cat"] in s["outside"] or r["sub"] in s["outside"] else "aside" if r["cat"] in s["saving"] else "in" if r["kind"] == "Income" and r["sub"] not in s["back"] else "out" for r in c.execute("select cat,sub,kind from category")}


def payments(month, cat):
    """the payments behind one bar. month: a month or a whole year (2026). cat: a category, "in" for the income, "Money back" for refunds"""
    s = setting(); back = s["back"]
    with ledger.db() as c:
        rows = c.execute("select p.date,p.text,p.partner,p.cents,p.sub,k.cat,k.kind from payment p left join category k on k.sub=p.sub where p.status='OK' and substr(p.date,1,?)=? order by abs(p.cents) desc", (4 if len(month) == 4 else 7, month)).fetchall()
    def of(r):
        if r["kind"] == "Not Reported" or r["cat"] in s["outside"] + s["saving"] or r["sub"] in s["outside"]: return None
        return "Money back" if r["sub"] in back else "in" if r["kind"] == "Income" else r["cat"] or "Other"
    return [{"d": r["date"], "t": r["partner"] or r["text"], "v": r["cents"] / 100, "sub": r["sub"]} for r in rows if of(r) == cat]


def invest():
    """the funds and shares, with their price lines, purchases and the own reason for each"""
    D = J(paths.BROKER_DATA, d=None) or portfolio.look(); T, H, every, c = book.trades(), book.things(), prices._all(), book.config(); said = book.told(); L = groups.look()["groups"]; g = {h["isin"]: x["name"] for x in L for h in x["holdings"]}; year = int(D["asOf"][:4]) - 5; out = []
    for i, h in D["holdings"].items():
        si, x = h["P"]["SI"], H.get(i, {})
        kind = book.sort_of(i, x, said.get(i)); out.append({"kind": kind[0], "type": kind[1], "isin": i, "acct": x.get("acct"), "name": h["name"], "group": g.get(i) or "", "units": h["qty"], "px": h["px"], "v": h["value"], "cost": h["invested"], "gain": round(h["value"] - h["invested"], 2), "xirr": si["xirr"], "msci": si["xmsci"], "sp": si["xsp"], "day": h["P"]["1D"]["gain"], "year": h["P"]["YTD"]["gain"], "line": [[d, v] for d, v in every.get(i, {}).items() if d >= "%d" % year], "buys": [[r[0], round(r[1], 4), round(r[2], 2)] for r in T["lots"].get(i, [])][::-1], "why": x.get("why"), "out": x.get("out")})
    o = D["overall"]; si = o["P"]["SI"]; today = dt.date.today(); nxt = []
    for p in c["plans"]:
        d = today.replace(day=p.get("day", 1))
        if d <= today: d = (d.replace(day=28) + dt.timedelta(5)).replace(day=p.get("day", 1))
        nxt.append({"d": d.isoformat(), "t": "Savings plan, " + p["name"], "k": "Automatic"})
    return {"asOf": D["asOf"], "v": o["value"], "cost": o["invested"], "day": o["P"]["1D"]["gain"], "year": o["P"]["YTD"]["gain"], "gain": si["gain"], "xirr": si["xirr"], "msci": si["xmsci"], "sp": si["xsp"], "holdings": sorted(out, key=lambda h: -h["v"]), "accounts": [a["id"] for a in c["accounts"] if a.get("from") == "trades"], "trades": sorted([[r[0], H[i]["name"], r[1], r[2], k] for k, S in (("buy", T["lots"]), ("sell", T["sells"])) for i, L2 in S.items() if i in H for r in L2], reverse=True)[:400],
            "groups": [{**{k: x[k] for k in ("id", "name", "goal", "state", "value", "invested", "share")}, "xirr": ((D["groups"].get(x.get("broker") or "") or {}).get("P") or {}).get("SI", {}).get("xirr") if not any(h["own"] for h in x["holdings"]) else None, "isins": [h["isin"] for h in x["holdings"]]} for x in L], "plans": c["plans"], "next": nxt}


def loans():
    s, c, W = setting(), book.config(), J(paths.WORTH); name = {a["id"]: a["name"] for a in W["accounts"]}; out = []
    for k, x in c["loans"].items():
        line = [[q["m"], round(q["bal"].get(k) or 0, 2)] for q in W["months"] if q["bal"].get(k)]
        if line and k in name: out.append({"id": k, "name": name[k], "rate": x.get("rate"), "pay": x.get("payment"), "extra": x.get("extra") or {}, "until": x.get("until"), "line": line, "by": s["by"].get(k), "max": x.get("max"), "how": x.get("how"), "once": x.get("once") or {}, "bank": x.get("bank"), "no": x.get("no"), "repay": s["repay"].get(k)})
    return out


def cover(): return {"pension": protect.load(), "contracts": (store.load(os.path.join(paths.DATA, "settings", "window.json"), None) or {}).get("covers", [])}


def repay(j):
    """keeps the extra payments that were tried on a loan."""
    i = str(j.get("loan")); n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e8; when = lambda m: isinstance(m, str) and len(m) == 7 and m[:4].isdigit() and m[4] == "-" and "01" <= m[5:] <= "12"
    if i not in {x["id"] for x in loans()}: raise groups.No("This loan does not exist any more.")
    if not n(j.get("year")) or j.get("month") not in range(1, 13) or not isinstance(j.get("once"), list) or len(j["once"]) > 60 or any(not (isinstance(x, list) and len(x) == 2 and when(x[0]) and n(x[1])) for x in j["once"]): raise groups.No("Check the amounts and the months.")
    d = store.load(SETTING, {}); d.setdefault("repay", {})[i] = {"year": j["year"], "month": j["month"], "once": j["once"]}; store.save(SETTING, d)


def keep(j):
    """an account that is never sold to live from it, or not any more"""
    i = str(j.get("id"))
    if i not in {a["id"] for a in J(paths.WORTH)["accounts"] if a["kind"] != "liability"}: raise groups.No("This account does not exist any more.")
    d = store.load(SETTING, {}); d["keep"] = [x for x in d.get("keep", []) if x != i] + ([i] if j.get("on") else []); store.save(SETTING, d)


LOOK = os.path.join(paths.DATA, "settings", "look.json")


def look_save(j):
    """light or dark and the main colour, the same in the window of the app and in a browser"""
    if not re.fullmatch(r"auto|light|dark|(comic|space|doodle|chase|ledger|folio|office|toon|farm)(-night)?", str(j.get("look"))) or not re.fullmatch(r"[a-z]{0,12}", str(j.get("theme") or "")): raise ValueError
    os.makedirs(os.path.dirname(LOOK), exist_ok=True)
    with open(LOOK + ".tmp", "w", encoding="utf-8") as f: json.dump({"look": j["look"], "theme": j.get("theme") or "", "hide": j.get("hide") is True, "cur": j.get("cur") if j.get("cur") in ("eur", "usd") else ""}, f)
    os.replace(LOOK + ".tmp", LOOK)


def me():
    """the first name (a setting) and the photo, both only if they were given"""
    try:
        with open(LOOK, encoding="utf-8") as f: look = json.load(f)
    except (OSError, ValueError): look = None
    try:
        with open(paths.PHOTO, "rb") as f: photo = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    except OSError: photo = ""
    return {"name": setting().get("name") or "", "photo": photo, "look": look}


def sizes(j):
    """what the forecasts count with: growth in three cases, prices, years of spending, months of emergency money"""
    c = book.config(); f = dict(c["forecast"])
    for k, a, b, q in (("careful", -5, 15, 100), ("normal", -5, 15, 100), ("good", -5, 20, 100), ("prices", 0, 15, 100), ("times", 5, 60, 1), ("months", 0, 36, 1)):
        v = j.get(k)
        if v is None: continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not a <= v <= b: raise groups.No("Check the numbers.")
        f[k] = v / q
    if not f["careful"] <= f["normal"] <= f["good"]: raise groups.No("The careful case is the lowest, the good one the highest.")
    c["forecast"] = f; store.save(paths.CONFIG, c)


def started(): return store.load(paths.CONFIG, None) is not None


def taxes():
    try: return tax.all()
    except Exception as e: print("Tax:", type(e).__name__, e, flush=True); return {"years": [], "bare": [], "moves": [], "sales": [], "papers": [], "now": str(dt.date.today().year), "names": tax.WORD, "kinds": tax.MINE[land.code()]}


def quiet(f, *a):
    """a page of its own must not stop the others"""
    try: return f(*a)
    except Exception as e: print("Page:", f.__module__, type(e).__name__, e, flush=True); return None


def places(W):
    """which part of the household every account belongs to, found by class and country, and the names of the parts"""
    acc = {a["id"]: a for a in W["accounts"]}; s = setting(); base = [a["country"] for a in W["accounts"] if a["ccy"] == "EUR"]; here = max(set(base), key=base.count) if base else ""
    def place(k):
        a = acc[k]; c, near = a["cls"], a["country"] == here
        if a["kind"] == "liability": return "loan" if "Mortgage" in c else "debt"
        if any(k.startswith(p) for p in s["kids"]): return "kids"
        return "gold" if c == "Gold" else "home" if c == "Real Estate" and near else "home2" if c == "Real Estate" else "car" if c == "Vehicle" else "cash" if near and c in ("Cash", "Bonds") else "own" if near else "far"
    at = {k: place(k) for k in acc}
    far = next((acc[k]["country"] for k, p in at.items() if p == "far"), ""); h2 = next((acc[k]["country"] for k, p in at.items() if p == "home2"), "")
    names = {"income": "Income", "home": "Our home", "own": "Shares in " + here if far else "Shares and funds", "far": "Shares in " + far if far else "Abroad", "gold": "Gold", "store": "Emergency fund", "home2": "Home in " + h2 if h2 else "Second home", "kids": "For the children", "life": "Daily life", "car": "Car"}
    return at, names


def way():
    """how every asset and every loan has done, app/ways.py"""
    import ways
    W = J(paths.WORTH); at, names = places(W); return ways.make(W, at, {**names, "cash": "Cash", "loan": "Home loans", "debt": "Other debts"}, {k: l.get("rate") for k, l in (book.config().get("loans") or {}).items()})


def story(w, m, l):
    """the island of the worlds month by month: what every field is worth, what was put into it, and what flows through it. The places are found by class and country, so no account has to be named here"""
    W = J(paths.WORTH); acc = {a["id"]: a for a in W["accounts"]}; s = setting(); fx = lambda k, q: q["fx"] if acc[k]["ccy"] == "INR" else 1; at, names = places(W)
    qs = W["months"]; rows = [{"m": q["m"], **dict.fromkeys(("own", "far", "gold", "kids", "cash", "home", "home2", "car", "loan", "debt", "ownPut", "farPut", "goldPut", "ownNew", "farNew", "goldNew"), 0)} for q in qs]
    for k, p in at.items():
        v = [(q["bal"].get(k) or 0) / fx(k, q) for q in qs]; f = [((q.get("flow") or {}).get(k) or 0) / fx(k, q) for q in qs]
        for r, x in zip(rows, v): r[p] += x
        if p not in ("own", "far", "gold"): continue
        # what was paid in, counted back from the cost known today. Where that no longer fits the value, the past is not known and counts without a gain
        now = sum(h["cost"] or h["v"] for h in w["inside"][k]) if k in w["inside"] else None
        still = now is None and v[0] > 0 and not any(f)  # there from the start and never bought or sold since: every change is the price, nothing was paid in
        for i in range(len(qs) - 1, -1, -1):
            if now is not None and (now < 0 or now > v[i] * 1.25 + 1): now = None
            rows[i][p + "Put"] += v[0] if still else v[i] if now is None else now; rows[i][p + "New"] += min(v[i], max(0, sum(f[max(0, i - 11):i + 1])))
            if now is not None: now -= f[i]
    M = {x[0]: x for x in m["months"]}
    for i, r in enumerate(rows):
        year = [M[q["m"]] for q in rows[max(0, i - 11):i + 1] if q["m"] in M]
        r["inc"] = sum(sum(x[1].values()) for x in year); r["life"] = max(0, sum(v for x in year for c, v in x[2].items() if not re.search("debt|loan|mortgage", c, re.I)))
    return {"rows": [{k: v if k == "m" else round(v, 2) for k, v in r.items()} for r in rows], "pay": 12 * sum(x["pay"] or 0 for x in l), "names": names}


def all():
    if not started(): return {"first": True, "me": me(), "today": dt.date.today().isoformat(), "land": land.public()}
    c = book.config(); w = worth(); m = money(); a = future.look(m, setting()["keep"]); l = loans(); s = setting(); i = invest()
    out = {"today": dt.date.today().isoformat(), "worth": w, "moved": quiet(moved), "money": m, "loans": l, "cover": cover(), "ahead": a}; out["asOf"] = w["asOf"]; out["invest"] = i and {**i, "path": (quiet(learn.shares) or {}).get("line") or []}; out["story"] = quiet(story, w, m, l); out["ways"] = quiet(way)
    out["deep"] = deep.look(); out["depth"] = quiet(depth.look); out["ai"] = helper.public(); out["pay"] = sorted(learn.slips().items(), key=lambda x: x[1]["of"]); out["goals"] = groups.goals((a.get("spend") or 0, a.get("times") or c["forecast"]["times"]), s["keep"]); out["keep"] = s["keep"]; out["land"] = land.public()
    out["book"] = [{**{k: x.get(k) for k in ("id", "name", "cls", "kind", "from", "grams", "loses")}, "last": max(c["entries"].get(x["id"], {}).items(), default=None)} for x in c["accounts"]]; out["sample"] = bool(c.get("sample")); out["start"] = None if c.get("sample") or learn.kept()["done"] else learn.kept()["step"]; out["forecast"] = c["forecast"]
    out["settings"] = {"connectors": connectors.all(), "rules": ledger.rule_list(), "todo": [], "month_end": ledger.settings().get("month_end", []), "version": json.load(open(paths.RELEASES, encoding="utf-8"))["version"]}
    out["links"], out["touched"] = links.all(), touched.last(); out["tax"] = taxes(); out["papers"] = papers.load(); out["risks"] = quiet(risks.look, out); out["year"] = quiet(year.all, out); out["year"] = out["year"] if out["year"] and any(y["areas"] for y in out["year"]["years"].values()) else None; out["paid"] = year.paid_down(J(paths.WORTH))
    out["notes"], out["names"] = notes.all(); near = (dt.date.today() - dt.timedelta(70)).isoformat(); out["notes"] = list(out["notes"]) + [["info", "link-%s-%s-%s" % (c["k"], r[0], r[1]), c["t"], (r[4] or "The two sides do not agree") + ".", "settings/links"] for c in out["links"]["checks"] for r in c["rows"] if r[3] == "differs" and r[0] >= near[:len(r[0])]]; out["me"] = me(); out["answers"] = store.load(os.path.join(paths.DATA, "settings", "answers.json"), [])
    out["tell"] = store.load(os.path.join(paths.APP, "maker.json"), {}).get("mail", "")  # where a word to the maker goes
    with open(paths.RELEASES, encoding="utf-8") as f: out["news"] = [{k: r.get(k) for k in ("v", "date", "title", "groups")} for r in json.load(f)["releases"][:1]]
    return out


if __name__ == "__main__":
    with open(sys.argv[1], "w", encoding="utf-8") as f: json.dump(all(), f, ensure_ascii=False)
