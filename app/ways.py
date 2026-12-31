"""how every asset and every loan of Net Worth has done: value, money put in, gain, return a year, month by month. One rule for all of them, from the month ends and the payments Net Worth keeps. Nothing is stored and no page has to know an account by name.

gain   = value today - value at the start - everything put in since + everything paid out (dividends, interest)
cash   gains only its interest. A loan has no gain: borrowed, paid back, still owed and what the interest costs
currency: every month end and every payment at the rate of its own month, so what the exchange rate did is part of the gain, also of a loan and of cash
return = the yearly rate at which all payments grow to the value of today. Payments of a month stand in its middle"""


def rate(F):
    """F: [(years from the start, amount)], paid in is negative. None where there is no clear answer or less than three months"""
    if not F or F[-1][0] - F[0][0] < .24 or not any(a < 0 for _, a in F) or not any(a > 0 for _, a in F): return None
    f = lambda r: sum(a / (1 + r) ** t for t, a in F); lo, hi = -.99, 20.
    if f(lo) * f(hi) > 0: return None
    for _ in range(90):
        x = (lo + hi) / 2
        if f(lo) * f(x) <= 0: hi = x
        else: lo = x
    return round((lo + hi) * 50, 2)


def line(v, f, inc, cash, new=()):
    """one account or many added up, a figure for every month: (put in or taken out, earned) month by month.
    new: the months in which records were taken over. A jump there without a payment is no gain, it only was not written down before"""
    n = len(v); put, won = [0.] * n, [0.] * n; on = next((i for i, x in enumerate(v) if abs(x) >= .5), None)
    for i in range(n):
        if on is None or i < on: continue
        d = v[i] - (v[i - 1] if i else 0)
        if cash: put[i] = f[i]; won[i] = d - f[i]
        elif i == on: put[i] = f[i] if f[i] > 0 else v[i]; won[i] = v[i] - put[i]  # there already when the records begin: counts as put in
        elif i in new and not f[i] and abs(d) > .25 * abs(v[i - 1]): put[i] = d
        else: won[i] = d - f[i] + inc[i]; put[i] = f[i] - inc[i]
    return put, won


def look(ms, v, put, won):
    """the figures of one line"""
    n = len(v); on = next((i for i in range(n) if abs(v[i]) >= .5), None)
    if on is None: return None
    F = {}
    for i in range(on, n):
        if abs(put[i]) >= .005: F[(i + .5) / 12] = -put[i]
    F = sorted(F.items()); y = next((i for i in range(n) if ms[i][:4] == ms[-1][:4]), n - 1)
    pc = []
    for i in range(on, n):
        base = (v[i - 1] if i else 0) + max(0, put[i]) / 2
        pc.append([ms[i], round(won[i] / base * 100, 2) if i > on and base > 1 and v[i - 1] >= .5 else None])
    return {"from": ms[on], "v": round(v[-1], 2), "in": round(sum(x for x in put if x > 0), 2), "out": round(-sum(x for x in put if x < 0), 2), "put": round(sum(put), 2), "gain": round(sum(won), 2), "year": round(sum(won[y:]), 2),
            "rate": rate(F + ([(n / 12, v[-1])] if v[-1] >= .5 else [])), "pc": pc}


def make(W, place, names, loans=None, rate=None):
    """rate: units of the wanted currency for one euro, month by month. W: Net Worth (accounts, months). place: {account: part}. names: {part: name}. loans: {account: yearly rate as a share of one}"""
    Q = W["months"]; ms = [q["m"] for q in Q]; n = len(ms); A, L, parts = [], [], {}
    new = {i for i, q in enumerate(Q) if q.get("baseline")}
    k1 = {q["m"]: (rate[i] if rate else 1) for i, q in enumerate(Q)}; fx = lambda a, q: (q["fx"] if a["ccy"] == "INR" else 1) / k1[q["m"]]
    for a in W["accounts"]:
        k = a["id"]; v = [(q["bal"].get(k) or 0) / fx(a, q) for q in Q]
        if not any(abs(x) >= .5 for x in v): continue
        if a["kind"] == "liability":
            r = (loans or {}).get(k); b = [q["bal"].get(k) or 0 for q in Q]; d = [(b[i] - (b[i - 1] if i else 0)) / fx(a, Q[i]) for i in range(n)]; first = next(i for i in range(n) if v[i] >= .5); got = v[first] + sum(max(0, x) for x in d[first + 1:]); back = -sum(min(0, x) for x in d[first + 1:])
            cost = [v[i - 1] * r / 12 if r is not None and i else 0 for i in range(n)]; y = next(i for i in range(n) if ms[i][:4] == ms[-1][:4])
            L.append({"id": k, "n": a["name"], "p": place.get(k), "from": ms[first], "v": round(v[-1], 2), "got": round(got, 2), "back": round(back, 2), "rate": None if r is None else round(r * 100, 3), "cost": round(sum(cost), 2) if r is not None else None, "year": round(sum(cost[y:]), 2) if r is not None else None,
                      "paid": round(-sum(d[max(y, first + 1):]), 2)}); continue
        f = [((q.get("flow") or {}).get(k) or 0) / fx(a, q) for q in Q]; inc = [((q.get("inc") or {}).get(k) or 0) / fx(a, q) for q in Q]
        cash = a["cls"] == "Cash"; on = next(i for i in range(n) if abs(v[i]) >= .5)
        if cash: b = [q["bal"].get(k) or 0 for q in Q]; f = [v[i] if i == on else (b[i] - (b[i - 1] if i else 0)) / fx(a, Q[i]) - inc[i] for i in range(n)]  # all that is no interest was moved in or out
        put, won = line(v, f, inc, cash, new); x = look(ms, v, put, won); x.update(id=k, n=a["name"], p=place.get(k), c=a["ccy"]); A.append(x)
        g = parts.setdefault(place.get(k), [[0.] * n, [0.] * n, [0.] * n])
        for i in range(n): g[0][i] += v[i]; g[1][i] += put[i]; g[2][i] += won[i]
    P = [{**look(ms, *g), "k": k, "c": next(iter(C)) if len(C := {a["c"] for a in A if a["p"] == k}) == 1 else "", "n": names.get(k, k)} for k, g in parts.items()]; every = [[sum(g[j][i] for g in parts.values()) for i in range(n)] for j in range(3)]
    return {"all": look(ms, *every) if parts else None, "parts": sorted(P, key=lambda x: -x["v"]), "own": sorted(A, key=lambda x: -x["v"]), "owe": sorted(L, key=lambda x: (-x["v"], x["from"])), "asOf": ms[-1]}
