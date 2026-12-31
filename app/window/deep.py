"""deep.py: what the detailed pages need and figures.py does not know yet. Nothing in here belongs to one person, and nothing leaves the computer.
  look()      performance month by month, habits, payments that repeat, dividends, what the funds hold, own choices
  act(j)      keeps a choice: target ranges, pots, what a fund holds, a dividend, the figures of an insight"""
import datetime as dt, json, os, re, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, groups, ledger, paths, store
SETTING = os.path.join(paths.DATA, "settings", "window.json")
OWN = {"Equity", "Bonds", "Gold", "Other"}
with open(os.path.join(paths.APP, "books", "inside.json"), encoding="utf-8") as f: HOLD = json.load(f)
WORDS = [("india", r"nifty|sensex|bse 500|flexi ?cap|large ?cap|large (?:&|and) mid|bluechip|elss|\bindia\b"), ("emerging", r"emerging|schwellenl|msci em\b|\bem imi\b"), ("all", r"all[- ]?world|acwi|all country|all cap"), ("usa", r"s ?& ?p ?500|\busa\b|\bus index\b|north america|nordamerika"), ("europe", r"europe?\b.*(index|etf|fund|600)|stoxx.*600|msci europ"), ("world", r"\bworld\b|\bwelt\b")]
LAND = {"DE": "Germany", "US": "United States", "FR": "France", "NL": "Netherlands", "CH": "Switzerland", "GB": "United Kingdom", "IT": "Italy", "ES": "Spain", "AT": "Austria", "BE": "Belgium", "DK": "Denmark", "SE": "Sweden", "FI": "Finland", "NO": "Norway", "JP": "Japan", "CA": "Canada", "AU": "Australia", "KR": "South Korea", "TW": "Taiwan", "CN": "China", "BR": "Brazil", "IN": "India"}


def perf():
    """[[month, return or None, earned, put in, worth]] of everything invested, and what each account earned. The return of a month: earned, divided by what was there before plus half of what was added"""
    W = store.load(paths.WORTH); A = {a["id"]: a for a in W["accounts"] if a["kind"] != "liability" and a["cls"] in OWN}; out, by, old = [], {k: [0, 0] for k in A}, None; N = len(W["months"])
    for n, m in enumerate(W["months"]):
        b, f, i = m["bal"], m.get("flow") or {}, m.get("inc") or {}; now = sum(b.get(k) or 0 for k in A)
        if old is not None:
            earned = put = 0
            for k in A:
                e = (b.get(k) or 0) - (old.get(k) or 0) - (f.get(k) or 0) + (i.get(k) or 0); earned += e; put += f.get(k) or 0; by[k][0] += e
                if n >= N - 12: by[k][1] += e
            was = sum(old.get(k) or 0 for k in A); base = was + put / 2
            out.append([m["m"], round(earned / base, 5) if was > 50 and base > 50 else None, round(earned, 2), round(put, 2), round(now, 2)])
        old = b
    return {"months": out, "by": {k: [round(x, 2) for x in v] for k, v in by.items()}}


def _name(t):
    """the same shop on every line: words only, without numbers of branches and cards"""
    w = [x for x in re.sub(r"[^a-zäöüß&' ]", " ", str(t or "").lower()).split() if len(x) > 1 and x not in ("gmbh", "co", "kg", "ag", "se", "sagt", "danke", "and", "und", "the")]; return " ".join(w[:2])


def _step(days):
    for a, b, n, w in ((6, 8, 52, "Every week"), (26, 35, 12, "Every month"), (56, 66, 6, "Every two months"), (84, 98, 4, "Every three months"), (175, 190, 2, "Twice a year"), (350, 380, 1, "Every year")):
        if a <= days <= b: return n, w
    return None


def habits():
    """the last twelve months of what was spent: weekdays, shops, single large payments, and what comes again and again"""
    import figures
    flow = figures.flow(); D = dt.date.fromisoformat
    with ledger.db() as c: rows = [r for r in c.execute("select p.date d,p.text t,p.partner w,p.cents v,p.sub s,k.cat c from payment p left join category k on k.sub=p.sub where p.status='OK' order by p.date").fetchall() if flow.get(r["s"]) == "out"]
    if not rows: return None
    end = D(rows[-1]["d"]); start = (end - dt.timedelta(364)).isoformat(); far = (end - dt.timedelta(800)).isoformat(); G = {}
    for r in rows:
        k = _name(r["w"] or r["t"])
        if k and r["d"] >= far: G.setdefault((k, r["s"]), []).append(r)
    rep, part = [], set()
    for (k, s), L in G.items():
        one = {}
        for r in L: one[r["d"]] = one.get(r["d"], 0) - r["v"]
        days = sorted(d for d in one if one[d] > 0)
        if len(days) < 2: continue
        gap = [(D(b) - D(a)).days for a, b in zip(days, days[1:])]; q = _step(st.median(gap)); mid = st.median(one[d] for d in days)
        if not q or q[0] == 52 or len(days) < (3 if q[0] > 1 else 2): continue
        if sum(abs(one[d] - mid) <= .25 * mid for d in days) < .7 * len(days) or sum(abs(g - 365 / q[0]) <= max(6, 40 / q[0]) for g in gap) < .6 * len(gap): continue
        last = D(days[-1]); on = (end - last).days <= 365 / q[0] * 1.35 + 3; was = next((one[d] for d in days if abs(one[d] - one[days[-1]]) > .01 * one[days[-1]] and d < days[-1]), None) if on else None
        rep.append({"t": L[-1]["w"] or L[-1]["t"], "s": s, "c": L[-1]["c"], "every": q[1], "n": q[0], "v": round(one[days[-1]] / 100, 2), "last": days[-1], "next": (last + dt.timedelta(round(365 / q[0]))).isoformat() if on else None, "on": on, "was": round(was / 100, 2) if was else None, "first": days[0]})
        part |= {id(r) for r in L}
    R = [r for r in rows if r["d"] >= start]; free = [r for r in R if id(r) not in part and r["c"] not in ("Home", "Insurance", "Loans", "Taxes and Fees")]; week = [0] * 7
    for r in free: week[D(r["d"]).weekday()] -= r["v"]
    count = [0] * 7
    for i in range((end - max(D(start), D(rows[0]["d"]))).days + 1): count[(end - dt.timedelta(i)).weekday()] += 1
    shops = {}
    for r in free:
        k = _name(r["w"] or r["t"])
        if k: x = shops.setdefault(k, {"t": r["w"] or r["t"], "s": r["s"], "v": 0, "n": 0}); x["v"] -= r["v"]; x["n"] += 1
    fix = {}
    for r in rows:
        x = fix.setdefault(r["d"][:7], [0, 0]); x[0 if id(r) in part or r["c"] in ("Insurance", "Loans") else 1] -= r["v"]
    return {"from": max(start, rows[0]["d"]), "to": end.isoformat(), "week": [round(v / 100 / max(1, n), 2) for v, n in zip(week, count)], "shops": sorted(({**x, "v": round(x["v"] / 100, 2)} for x in shops.values() if x["v"] > 0), key=lambda x: -x["v"])[:15], "repeat": sorted(rep, key=lambda r: (not r["on"], -r["v"] * r["n"])),
            "big": [{"d": r["d"], "t": r["w"] or r["t"], "s": r["s"], "v": round(-r["v"] / 100, 2)} for r in sorted(free, key=lambda r: r["v"])[:10] if r["v"] < 0], "fixed": [[m, round(a / 100, 2), round(b / 100, 2)] for m, (a, b) in sorted(fix.items())]}


def inside(own):
    """isin: the index it follows, or a country and a branch of one company. None if nobody has said it yet"""
    H, C = book.things(), {a["id"]: a["cls"] for a in book.config()["accounts"]}; out = {}
    for k, x in H.items():
        if C.get(x.get("acct")) != "Equity": continue
        o = own.get(k); n = str(x.get("name") or "").lower(); w = next((a for a, b in WORDS if re.search(b, n)), None)
        kind, sort = book.sort_of(k, x, o); fund = kind == "Fund"
        if fund and w == "india" and re.search(r"next ?-?50|mid ?-?cap|small ?-?cap|midcap|bank|\bit\b|pharma", n): w = "other"   # not the companies of the Nifty 50
        if fund and (sort in ("Mixed", "Bonds", "Gold and silver") or not w and sort in ("Small companies", "Mid-size companies")): w = "other"
        if fund and o and o.get("c") and not o.get("as") and (o.get("guess") or o.get("ai")): o = None
        out[k] = o or ({"as": w, "guess": True} if w and (fund or "msci" in n) else {"c": LAND[k[:2]], "s": "", "guess": True} if not fund and k[:2] in LAND else None)
    return out


def look():
    s = store.load(SETTING, {}); H, T = book.things(), book.trades()
    return {"perf": perf(), "habits": habits(), "divs": sorted([[r[0], k, r[1]] for k, L in T["divs"].items() if k in H for r in L], reverse=True), "names": {k: x["name"] for k, x in H.items()}, "inside": inside(s.get("inside", {})), "hold": HOLD, "pots": s.get("pots", []), "ins": s.get("insights", {}), "typed": {k: v for k, v in book.config()["entries"].items()}}


_n = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def act(j):
    do = j["do"].split(".", 1)[1]; No = groups.No; s = store.load(SETTING, {})
    if do == "range":
        r = {}
        for k in ("Equity", "Gold", "Cash and bonds"):
            v = j.get(k)
            if not isinstance(v, list) or len(v) != 2 or not all(_n(x, 0, 100) for x in v) or v[0] > v[1]: raise No("Every range needs two numbers from 0 to 100, the smaller one first.")
            r[k] = v
        if sum(v[0] for v in r.values()) > 100 or sum(v[1] for v in r.values()) < 100: raise No("These ranges cannot add up to 100%.")
        c = book.config(); c["allocRange"] = r; return book.keep(c)
    if do == "pot":
        n = " ".join(str(j.get("name") or "").split())[:40]; L = j.get("subs"); P = s.get("pots", []); i = j.get("id")
        with ledger.db() as c: have = {r[0] for r in c.execute("select sub from category where kind='Expense'")}
        if not n: raise No("The fund needs a name.")
        if not _n(j.get("month"), 1, 1e6): raise No("How much is it a month?")
        if not isinstance(L, list) or not L or not set(L) <= have: raise No("Choose what the fund pays for.")
        if any(p["name"].lower() == n.lower() and p["id"] != i for p in P): raise No("There is a fund with this name already.")
        if any(set(L) & set(p["subs"]) for p in P if p["id"] != i): raise No("A category can belong to one fund only.")
        x = {"id": i or "p%d" % (max([int(p["id"][1:]) for p in P] or [0]) + 1), "name": n, "month": j["month"], "subs": L}; s["pots"] = [x if p["id"] == i else p for p in P] if any(p["id"] == i for p in P) else P + [x]
    elif do == "unpot": s["pots"] = [p for p in s.get("pots", []) if p["id"] != j.get("id")]
    elif do == "inside":
        k = j.get("isin")
        if k not in book.things(): raise No("This holding does not exist any more.")
        if j.get("as"):
            if j["as"] != "other" and j["as"] not in HOLD or j["as"] in ("about", "day"): raise No("Choose what it holds.")
            x = {"as": j["as"]}
        else:
            x = {"c": str(j.get("c") or "").strip()[:40], "s": str(j.get("s") or "").strip()[:40]}
            if not x["c"] or not x["s"]: raise No("Choose a country and a branch.")
        s.setdefault("inside", {})[k] = x
    elif do == "fee":
        k, v = j.get("isin"), j.get("v")
        if k not in book.things(): raise No("This holding does not exist any more.")
        if v is None: s.setdefault("fees", {}).pop(k, None)
        elif not _n(v, 0, 5): raise No("The yearly cost is a percent from 0 to 5.")
        else: s.setdefault("fees", {})[k] = v
    elif do == "dividend": return book.dividend(j)
    elif do == "undividend":
        T = book.trades(); L = T["divs"].get(j.get("isin"), []); r = next((r for r in L if r[0] == j.get("day") and abs(r[1] - (j.get("amount") or 0)) < .005), None)
        if r: L.remove(r); store.save(book.TRADES, T); book.roll()
        return
    elif do == "insight":
        k, v = j.get("k"), j.get("v")
        if k not in ("home", "car", "extra", "road", "free", "bad", "path", "due", "earn") or not isinstance(v, dict) or len(v) > 40 or not all(re.fullmatch(r"[a-zA-Z]{1,12}", a) and (_n(b, -1e8, 1e8)) for a, b in v.items()): raise No("Check the numbers.")
        s.setdefault("insights", {})[k] = v
    else: raise No("This is not possible here.")
    store.save(SETTING, s)
