"""depth.py: the deeper look into investments. Worked out from the trades and the prices alone. Nothing leaves the computer.
  look()   each: for every holding its deepest fall, its swings, where its gain comes from and which purchases are left
           risk: who makes the whole portfolio swing          pick: single companies against the same money in an index
           sales: what was sold and what it would be worth now  flows: bought and sold month by month      fees: the yearly cost of a fund, typed in"""
import datetime as dt, os, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, portfolio, prices, store, tax
import deep
D = dt.date.fromisoformat


def merged(line, trades):
    """the known prices, and before the first of them the prices that were paid"""
    a = min(line) if line else "9999"; return dict(sorted({**{r[0]: r[2] / r[1] for r in trades if r[1] and r[0] < a}, **line}.items()))


def fall(line, since):
    """the deepest fall from a high since a day: percent, day of the high, day of the low, day it was made up for or None. And how far below the high it is now"""
    top = low = None; best = [0, "", "", None]; now = 0
    for d, p in line.items():
        if d < since: continue
        if top is None or p >= top[1]:
            if best[1] and best[3] is None and top and best[1] == top[0]: best[3] = d
            top = (d, p)
        now = p / top[1] - 1
        if now < best[0]: best = [now, top[0], d, None]
    return [round(best[0] * 100, 1), *best[1:]], round(now * 100, 1)


def weeks(line, since):
    """{week: last price in it}"""
    out = {}
    for d, p in line.items():
        if d >= since: out[D(d).isocalendar()[:2]] = p
    return out


def moves(W, common):
    K = [w for w in common if w in W]; return {b: W[b] / W[a] - 1 for a, b in zip(K, K[1:]) if W[a]}


def risk(P, H, I):
    """the swing of the whole, and who makes it, with the weights of today. Only from real prices, and only if there is half a year of them"""
    since = (dt.date.today() - dt.timedelta(1100)).isoformat(); L = {}
    for k, h in H.items():
        w = weeks(P.get(k) or {}, since)
        if len(w) >= 27: L[k] = w
    all_ = sum(h["value"] for h in H.values()); got = sum(H[k]["value"] for k in L)
    if not L or not all_ or got < .8 * all_: return {"ok": False, "weeks": max([len(weeks(P.get(k) or {}, since)) for k in H] or [0])}
    common = sorted(set.intersection(*(set(w) for w in L.values())))
    if len(common) < 27: return {"ok": False, "weeks": len(common)}
    R = {k: moves(w, common) for k, w in L.items()}; T = common[1:]; q = {k: H[k]["value"] / got for k in L}; whole = [sum(q[k] * R[k][t] for k in L) for t in T]; mean = st.fmean(whole); var = st.fmean((x - mean) ** 2 for x in whole)
    if not var: return {"ok": False, "weeks": len(common)}
    rows = []
    for k in L:
        m = st.fmean(R[k].values()); cov = st.fmean((R[k][t] - m) * (x - mean) for t, x in zip(T, whole)); rows.append([k, round(q[k] * 100, 1), round(q[k] * cov / var * 100, 1), round(st.pstdev(R[k].values()) * 52 ** .5 * 100, 1)])
    out = {"ok": True, "weeks": len(T), "swing": round(var ** .5 * 52 ** .5 * 100, 1), "apart": round(sum(r[1] * r[3] for r in rows) / 100, 1), "rows": sorted(rows, key=lambda r: -r[2]), "left": round((1 - got / all_) * 100)}
    w = weeks((I.get("world") or {}), since); c = [t for t in common if t in w]
    if len(c) >= .8 * len(common): out["index"] = round(st.pstdev(moves(w, c).values()) * 52 ** .5 * 100, 1)
    return out


def open_lots(buys, sells):
    """[[day, units, paid]] of what is still there, the oldest was sold first"""
    return [[d, round(n, 4), round(a, 2)] for d, n, a in book.fifo(buys, sells)[0]]


def flows(T, H):
    """{month: [regular purchases, single purchases, sold]}. Regular: the same fund for about the same sum a month before or after"""
    out = {}
    for k, L in T["lots"].items():
        if k not in H: continue
        for r in L:
            reg = len(r) > 3 and r[3] == "PLAN" or any(q is not r and 25 <= abs((D(q[0]) - D(r[0])).days) <= 36 and abs(q[2] - r[2]) <= .03 * r[2] for q in L); out.setdefault(r[0][:7], [0, 0, 0])[0 if reg else 1] += r[2]
    for k, L in T["sells"].items():
        if k in H:
            for r in L: out.setdefault(r[0][:7], [0, 0, 0])[2] += r[2]
    return [[m, *(round(x, 2) for x in v)] for m, v in sorted(out.items())]


def look():
    H, T, P, I = book.things(), book.trades(), prices._all(), portfolio.bench(); s = store.load(deep.SETTING, {}); held = (store.load(portfolio.paths.BROKER_DATA, None) or {"holdings": {}})["holdings"]; today = dt.date.today().isoformat()
    S = tax.sales(); got = {}; idx = I.get("world") or {}; what = deep.inside(s.get("inside", {})); each, pick = {}, []
    for r in S: got[r[1]] = got.get(r[1], 0) + (r[3] or 0)
    for k, h in held.items():
        buys, sells, divs = T["lots"].get(k, []), T["sells"].get(k, []), T["divs"].get(k, []); line = merged(P.get(k) or {}, buys + sells); L = open_lots(buys, sells)
        if not line or not buys: continue
        first = min(r[0] for r in buys); f, now = fall(line, first); x = {"fall": f, "below": now, "n": sum(d >= first for d in line), "since": first, "parts": [h["value"] - h["invested"], got.get(k, 0), sum(r[1] for r in divs)], "lots": L}
        x["parts"] = [round(v, 2) for v in x["parts"]]
        if idx and min(idx) <= f[1] and f[1]: g = portfolio._between(idx); x["idx"] = round((g(f[2]) / g(f[1]) - 1) * 100, 1)
        each[k] = x
    said = book.told()
    for k, x in H.items():
        w = what.get(k) or {}
        if book.sort_of(k, x, said.get(k))[0] != "Stock" or not T["lots"].get(k): continue
        F = sorted([(r[0], r[2]) for r in T["lots"][k]] + [(r[0], -r[2]) for r in T["sells"].get(k, [])] + [(r[0], -r[1]) for r in T["divs"].get(k, [])]); v = held[k]["value"] if k in held else 0; q = portfolio.like(F, idx, today)
        pick.append({"isin": k, "name": x["name"], "put": round(sum(a for _, a in F if a > 0), 2), "gain": round(v - sum(a for _, a in F), 2), "like": None if q is None else round(q - sum(a for _, a in F), 2), "held": k in held})
    sale = []
    for d, k, n, g, kept in S:
        for r in T["sells"].get(k, []):
            if r[0] != d or not r[1] or any(z["d"] == d and z["isin"] == k and z["u"] == round(r[1], 4) and z["v"] == round(r[2], 2) for z in sale): continue
            line = P.get(k) or {}; day = max(line) if line else ""; p = line[day] if day > d else None
            sale.append({"d": d, "isin": k, "name": n, "u": round(r[1], 4), "v": round(r[2], 2), "px": r[2] / r[1], "now": p, "day": day if p else "", "gain": g, "tax": kept})
            break
    years = {}
    for r in S: y = years.setdefault(r[0][:4], [0, 0]); y[0 if (r[3] or 0) >= 0 else 1] += r[3] or 0
    return {"each": each, "risk": risk(P, held, I), "pick": sorted(pick, key=lambda x: -(x["gain"] - (x["like"] or 0))), "sales": sorted(sale, key=lambda x: x["d"], reverse=True), "won": [[y, round(a, 2), round(b, 2)] for y, (a, b) in sorted(years.items())], "flows": flows(T, H), "fees": s.get("fees", {}), "stock": [k for k in held if book.sort_of(k, H.get(k, {}), said.get(k))[0] == "Stock"]}
