"""portfolio.py: value, gain and yearly return of every fund and share, from the trades and the prices alone. No bank, broker or person has a name in here.
Yearly return: the interest that a savings account would have needed for the same result, with every payment on its own day (XIRR).
Index: the same euros on the same days, put into an index fund instead."""
import bisect, contextlib, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, groups, land, paths, prices, store
INDEX = os.path.join(paths.CORE, "bench.json")
SOURCES = {"world": "IE00B4L5Y983", "us": "IE00B5BMR087"}  # funds that follow the index; their price stands for it


def xirr(F):
    """F: [(day, euros)], money paid below zero. None if there is no answer"""
    if len(F) < 2 or min(v for _, v in F) >= 0 or max(v for _, v in F) <= 0: return None
    t0 = min(d for d, _ in F); T = [((d - t0).days / 365, v) for d, v in F]
    if max(t for t, _ in T) < .02: return None
    f = lambda r: sum(v / (1 + r) ** t for t, v in T); lo, hi = -.99, 10.
    if f(lo) * f(hi) > 0: return None
    for _ in range(80):
        m = (lo + hi) / 2
        if f(lo) * f(m) <= 0: hi = m
        else: lo = m
    return round((lo + hi) / 2 * 100, 2)


def _price(line):
    days = list(line); return lambda d: line[days[max(0, bisect.bisect_right(days, d) - 1)]] if days else None


def like(flows, line, today):
    """what the same payments would be worth in the index. flows: [(day, euros paid in)]"""
    if not line or not flows or min(d for d, _ in flows) < min(line): return None
    p = _between(line); u = sum(v / p(d) for d, v in flows); return u * p(today)


def _between(line):
    """the price of a day. Where the known prices lie more than ten days apart, a straight line between them"""
    days, D = list(line), dt.date.fromisoformat
    def f(d):
        i = max(0, bisect.bisect_right(days, d) - 1); a = days[i]
        if i + 1 == len(days) or a >= d: return line[a]
        b = days[i + 1]; n = (D(b) - D(a)).days
        return line[a] if n <= 10 else line[a] + (line[b] - line[a]) * (D(d) - D(a)).days / n
    return f


def bench():
    """{"world": {day: price}, "us": ...}. In Germany the months before the installation come with the app"""
    I = {k: {r[0]: r[1] for r in x.get("daily", [])} for k, x in (store.load(INDEX, {}) or {}).items()}
    if land.code() == "DE" and not (store.load(paths.CONFIG, None) or {}).get("sample"):
        past = store.load(os.path.join(paths.APP, "books", "index_past.json"), {}) or {}
        for k in SOURCES:
            new = I.get(k) or {}; I[k] = dict(sorted({**{d: v for d, v in past.get(k, []) if not new or d < min(new)}, **new}.items()))
    return {k: x for k, x in I.items() if x}


def result(flows, value, index, today):
    D = dt.date.fromisoformat; a = [(D(d), -v) for d, v in flows]; out = {"xirr": xirr(a + [(D(today), value)])}
    for k, n in (("world", "xmsci"), ("us", "xsp")):
        v = like(flows, index.get(k), today); out[n] = xirr(a + [(D(today), v)]) if v else None
    return out


def look(today=None):
    """the whole portfolio of today. Kept as data/broker/DATA.json, groups.py and the app read it"""
    H, T, every = book.things(), book.trades(), prices._all(); today = (today or dt.date.today()).isoformat(); I = bench()
    jan = "%s-12-31" % (int(today[:4]) - 1); out, whole, G = {}, [], {}; day = year = 0; last = ""
    for k, x in H.items():
        buys, sells = T["lots"].get(k, []), T["sells"].get(k, []); line = every.get(k) or {r[0]: r[2] / r[1] for r in sorted(buys) if r[1]}
        if not line: continue
        u, cost = book.left(buys, sells); p, days = _price(line), list(line); px = line[days[-1]]; last = max(last, days[-1])
        flows = sorted([(r[0], r[2]) for r in buys] + [(r[0], -r[2]) for r in sells] + [(r[0], -r[1]) for r in T["divs"].get(k, [])]); v = u * px; whole += flows
        if u < 1e-9: continue
        u0 = sum(r[1] for r in buys if r[0] <= jan) - sum(r[1] for r in sells if r[0] <= jan); d1 = u * (px - line[days[-2]]) if len(days) > 1 and buys[-1][0] < days[-1] else 0; y = v - max(0, u0) * p(jan) - sum(a for d, a in flows if d > jan); day += d1; year += y
        out[k] = {"name": x["name"], "cls": x.get("kind") or "Fund", "group": x.get("group") or "", "qty": round(u, 4), "px": px, "value": round(v, 2), "invested": round(cost, 2), "P": {"1D": {"gain": round(d1, 2)}, "YTD": {"gain": round(y, 2)}, "SI": result(flows, v, I, today)}}
        if x.get("group"): g = G.setdefault(x["group"], [[], 0]); g[0] += flows; g[1] += v
    v, c = sum(h["value"] for h in out.values()), sum(h["invested"] for h in out.values()); si = result(sorted(whole), v, I, today)
    D = {"asOf": last or today, "holdings": out, "groups": {n: {"P": {"SI": result(sorted(f), w, I, today)}} for n, (f, w) in G.items()}, "overall": {"value": round(v, 2), "invested": round(c, 2), "P": {"1D": {"gain": round(day, 2)}, "YTD": {"gain": round(year, 2)}, "SI": {**si, "gain": round(v - sum(a for _, a in whole), 2)}}}}
    store.save(paths.BROKER_DATA, D); first_fund(D["holdings"]); return D


def first_fund(H):
    """everything lies in one fund until the person makes others, so that a goal can use it. Who removes it does not get it again"""
    d = groups._read()
    if H and not d["groups"] and not d.get("first"): g = groups.save({"name": "My investments"}); d = {**groups._read(), "first": g["id"]}
    if d.get("first") and [g["id"] for g in d["groups"]] == [d["first"]] and set(H) - set(d["own"]): store.save(groups.PLACE, {**d, "own": {**{i: d["first"] for i in H}, **d["own"]}})


def sold(H, T, every, today):
    """what was sold completely in the last three years, at most twelve. Its price is asked once a week, for the page After a sale"""
    old = (today - dt.timedelta(1095)).isoformat(); week = (today - dt.timedelta(7)).isoformat(); L = []
    for k in H:
        S = T["sells"].get(k) or []; d = max((r[0] for r in S), default="")
        if k != book.GRAMS and d >= old and book.left(T["lots"].get(k, []), S)[0] < 1e-9 and max(every.get(k) or [""]) <= week: L.append((d, k))
    return [k for _, k in sorted(L, reverse=True)[:12]]


GRAM = "DE000A0S9GB0"  # a share of it stands for one gram of gold, so its price is the price of a gram


def renew(today=None, hold=None):
    """asks for the price of today of everything that is held, and of the two index funds. Only the ISIN is sent. Returns the names without an answer"""
    from connectors import tradegate
    H, T, every = book.things(), book.trades(), prices._all(); d = (today or dt.date.today()).isoformat(); new, lost = {}, []
    if land.code() == "IN": return renew_india(H, T, every, hold)
    for k, x in H.items():
        if book.left(T["lots"].get(k, []), T["sells"].get(k, []))[0] < 1e-9: continue
        line = every.get(k) or {}
        try: new[k] = {d: tradegate.now(GRAM if k == book.GRAMS else k, line[max(line)] if line else None)[0]}
        except Exception as e: print("Price:", type(e).__name__, flush=True); lost.append(x["name"])
    for k in sold(H, T, every, today or dt.date.today()):
        line = every.get(k) or {}
        try: new[k] = {d: tradegate.now(k, line[max(line)] if line else None)[0]}
        except Exception as e: print("Price of a sold one:", type(e).__name__, flush=True)
    got = {}
    for n, k in SOURCES.items():
        try: got[n] = tradegate.now(k)[0]
        except Exception: pass
    with hold or contextlib.nullcontext():  # asking takes long, writing does not
        every = prices._all(); prices.keep({k: {**every.get(k, {}), **v} for k, v in new.items()}); I = store.load(INDEX, {}) or {}
        for n, p in got.items(): L = I.setdefault(n, {}).setdefault("daily", []); L[:] = [r for r in L if r[0] != d] + [[d, p]]
        os.makedirs(paths.CORE, exist_ok=True); store.save(INDEX, I)
    return lost


def renew_india(H, T, every, hold=None):
    """funds and shares come out of two public lists that hold everything, so nobody learns what a person has. The past of a fund is asked once, by its public number"""
    from connectors import india
    got, lost, err = {}, [], {}
    mine = [k for k in H if book.left(T["lots"].get(k, []), T["sells"].get(k, []))[0] >= 1e-9]
    for n, f in (("shares", india.shares), ("funds", india.funds)):
        if n == "shares" and not mine: got[n] = {}; continue
        try: got[n] = f()
        except Exception as e: print("Prices,", n + ":", type(e).__name__, flush=True); got[n] = {}
    new = {}
    for k in mine:
        x = got["funds"].get(k) if k.startswith("INF") and k not in got["shares"] else got["shares"].get(k)
        if not x and k.startswith("XF"):  # a fund without ISIN goes by its public number
            try: L = india.history(str(int(k[2:])))[0]; x = {"d": L[-1][0].isoformat(), "p": L[-1][1]}
            except Exception as e: print("The past of a fund:", type(e).__name__, flush=True)
        if not x: lost.append(H[k]["name"]); continue
        new[k] = {x["d"]: x["p"]}
        if k in got["funds"] and len(every.get(k) or {}) < 60:
            try: new[k] = {**india.past(got["funds"][k]["no"]), **new[k]}
            except Exception as e: print("The past of a fund:", type(e).__name__, flush=True)
    for k in sold(H, T, every, dt.date.today()):  # they stand in the same lists
        x = got["shares"].get(k) or got["funds"].get(k)
        if x: new[k] = {x["d"]: x["p"]}
    I = store.load(INDEX, {}) or {}
    for n, no in india.INDEX.items():
        L = I.setdefault(n, {}).setdefault("daily", [])
        if L and L[-1][0] >= (dt.date.today() - dt.timedelta(1)).isoformat(): continue
        try: L[:] = [[a, b] for a, b in india.past(no).items()]
        except Exception as e: print("Index:", type(e).__name__, flush=True)
    with hold or contextlib.nullcontext():
        every = prices._all(); prices.keep({k: {**every.get(k, {}), **v} for k, v in new.items()}); os.makedirs(paths.CORE, exist_ok=True); store.save(INDEX, {n: x for n, x in I.items() if x.get("daily")})
    return lost
