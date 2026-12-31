"""moves.py: why net worth moved. Every time the figures are shown they are compared with the last time, and what changed is written down with its cause and with who supplied it.
  look(parts, fx, by, file)   parts: {key: {"n": name, "k": kind, "c": currency of the sum, "s": 1 or -1 for a debt, "u": units or None, "v": sum, "by": who says so, "t": from when,
                              "live": 1 if it names a price at any moment. A change from one such supplier to another is no gain}}
                              fx: {currency: how many of it are one euro}, by: {currency: [who, from when]}
                              "own": 1 when the sum was typed in, "rule": what the app calculates it from (price, growth). Only what grows by itself is written down: a sum that was
                              typed, and a sum whose rule was changed, is taken over in silence, and the older lines move with it as if it had always been so
  fill(file, base, total, daily)   once: the time between the last end of a month and the first look, from the figures of that month end, so that 30 days are there from the start
  show(file)                  {"log": the changes, "from": since when they are recorded}
Causes: fx (exchange rate), price, gold, source (another supplier gives the price: nothing was earned or lost), trade (units bought or sold), money (a balance), debt, thing (home, car), new (an account that was added or taken away)
The file lies in data/state, only on this computer. Changes of one hour are one line, and after a week one line a day, so it stays small."""
import datetime as dt, os, threading
import store
LOCK = threading.Lock(); CENT = .005
BIG = lambda total: max(500, abs(total) * .001)


def compare(old, new):
    """[[cause, key, name, euros, was, is, who, from when, currency]], the largest first"""
    out = []; fx0, fx1 = old["fx"], new["fx"]; rate = {}
    for k in {**old["p"], **new["p"]}:
        a, b = old["p"].get(k), new["p"].get(k); x = b or a; c, s = x["c"], x["s"]; f0, f1 = fx0.get(c) or fx1.get(c) or 1, fx1.get(c) or fx0.get(c) or 1
        v0, v1 = (a or {}).get("v") or 0, (b or {}).get("v") or 0; u0, u1 = (a or {}).get("u"), (b or {}).get("u"); add = lambda why, e, was, is_: out.append([why, k, x["n"], round(e, 2), was, is_, x["by"], x["t"], c])
        if f0 != f1: rate[c] = rate.get(c, 0) + s * (v1 / f1 - v1 / f0)
        if u0 and u1:
            p0, p1 = v0 / u0, v1 / u1
            if abs(u1 - u0) > 1e-6 * u0: add("trade", s * (u1 - u0) * p1 / f0, round(u0, 4), round(u1, 4))
            if abs((p1 - p0) * u0) > CENT: add("source" if a["by"] != b["by"] and a.get("live") and b.get("live") else "gold" if x["k"] == "gold" else "price", s * (p1 - p0) * u0 / f0, round(p0, 4), round(p1, 4))
        elif abs(v1 - v0) > CENT: add("trade" if u0 or u1 else "new" if not a or not b else x["k"] if x["k"] in ("gold", "debt", "thing") else "money", s * (v1 - v0) / f0, round(v0, 2), round(v1, 2))
    for c, e in rate.items():
        w = new["by"].get(c) or ["", ""]; out.append(["fx", c, c, round(e, 2), fx0.get(c), fx1.get(c), w[0], w[1], c])
    return sorted((x for x in out if abs(x[3]) >= .01), key=lambda x: -abs(x[3]))


def join(a, b):
    """two changes that follow each other as one"""
    P = {}
    for x in a["p"] + b["p"]:
        q = P.setdefault((x[0], x[1]), [*x[:3], 0, x[4], *x[5:]]); q[3] = round(q[3] + x[3], 2); q[5:] = x[5:]
    return {"a": a["a"], "z": b["z"], "v0": a["v0"], "v1": b["v1"], "p": sorted((x for x in P.values() if abs(x[3]) >= .01), key=lambda x: -abs(x[3]))}


def quiet(a, b):
    """an own entry: no growth and no loss, only a better figure"""
    x = b or a
    return bool(x.get("own")) or bool(a and b and a.get("rule") and b.get("rule") and a["rule"] != b["rule"])


def rebase(log, v):
    """the older lines as if the new figure had always been there"""
    for e in log: e["v0"], e["v1"] = round(e["v0"] + v, 2), round(e["v1"] + v, 2)


def note(own, at, L):
    """[[name, was, is, currency]]: own changes stand in a list of their own (page Add data)"""
    for n, a, b, c in L:
        if own and own[-1]["n"] == n and own[-1]["at"][:10] == at[:10]: own[-1].update(at=at, b=b)
        else: own.append({"at": at, "n": n, "a": a, "b": b, "c": c})
    return own[-60:]


def clean(log, notes):
    """once: takes out own entries that were written down before (a home does not grow by more than 1.5% at once)"""
    out, v = [], 0
    for e in reversed(log):
        rebase([e], v); own = [x for x in e["p"] if x[0] == "thing" and x[4] and x[5] and abs(x[5] - x[4]) > .015 * abs(x[4]) or x[0] in ("money", "new") and x[6] == "Your own entry"]
        if own: c = sum(x[3] for x in own); v += c; e["v0"] = round(e["v0"] + c, 2); e["p"] = [x for x in e["p"] if x not in own]
        notes[:0] = note([], e["z"], [[x[2], x[4], x[5], x[8]] for x in own])
        if e["p"]: out.append(e)
    return out[::-1]


def tidy(log, now):
    """after a week one line a day, after two years nothing"""
    out, week, far = [], (now - dt.timedelta(days=7)).date().isoformat(), (now - dt.timedelta(days=730)).date().isoformat()
    for e in log:
        if e["z"][:10] < far: continue
        if out and e["z"][:10] < week and out[-1]["z"][:10] == e["z"][:10] and not e.get("sum") and not out[-1].get("sum"): out[-1] = join(out[-1], e); out[-1]["p"] = out[-1]["p"][:12]
        else: out.append(e)
    return out


def total(p, fx): return round(sum(x["s"] * (x["v"] or 0) / (fx.get(x["c"]) or 1) for x in p.values()), 2)


def look(parts, fx, by, file, now=None):
    now = now or dt.datetime.now(); at = now.isoformat(timespec="minutes"); fx = {**fx, "EUR": 1, "": 1}  # an empty currency is the one the whole app counts in
    with LOCK:
        try: S = store.load(file, None) or {}
        except (OSError, ValueError): S = {}
        new = {"at": at, "fx": fx, "by": by, "p": parts, "sum": total(parts, fx)}; old = S.get("last"); log = S.get("log") or []
        notes = S.get("own") or []
        if log and not S.get("clean"): log = clean(log, notes)
        if old:
            q = {k for k in {**old["p"], **parts} if quiet(old["p"].get(k), parts.get(k))}; was = total(old["p"], {**fx, **old["fx"]})
            old = {**old, "p": {**{k: x for k, x in old["p"].items() if k not in q}, **{k: parts[k] for k in q if k in parts}}}; v = round(total(old["p"], {**fx, **old["fx"]}) - was, 2)
            before = S["last"]["p"]; notes = note(notes, at, [[(parts.get(k) or before.get(k))["n"], (before.get(k) or {}).get("v"), (parts.get(k) or {}).get("v"), (parts.get(k) or before.get(k))["c"]] for k in sorted(q) if abs(((parts.get(k) or {}).get("v") or 0) - ((before.get(k) or {}).get("v") or 0)) >= .5])
            if v: old["sum"] = round(old["sum"] + v, 2); rebase(log, v)
            p = compare(old, new)
            if sum(abs(x[3]) for x in p) < 1:
                if [(k, x["by"], x["t"]) for k, x in old["p"].items()] == [(k, x["by"], x["t"]) for k, x in parts.items()] and not v and S.get("clean"): return S
                S["last"] = {**old, "p": {k: {**x, "by": parts[k]["by"], "t": parts[k]["t"], **{n: parts[k][n] for n in ("own", "rule") if n in parts[k]}} if k in parts else x for k, x in old["p"].items()}}; S["log"], S["own"], S["clean"] = log, notes, 1  # less than a euro waits until it is more, only the times are new
                store.write(file, S); os.chmod(file, 0o600); return S
            e = {"a": old["at"], "z": at, "v0": old["sum"], "v1": new["sum"], "p": p}; big = lambda x: abs(x["v1"] - x["v0"]) >= BIG(x["v1"]) or any(q[0] == "source" for q in x["p"]); l = log[-1] if log else None
            if l and l["z"][:10] == at[:10] and (now - dt.datetime.fromisoformat(l.get("on") or l["z"])).total_seconds() < 3600 and not big(l) and not big(e): log[-1] = {**join(l, e), "on": l.get("on") or l["z"]}
            else: log.append(e)
        S = {"clean": 1, "own": notes if old else [], "from": S.get("from") or at, "last": new, "log": tidy(log, now)}; os.makedirs(os.path.dirname(file), exist_ok=True); store.write(file, S); os.chmod(file, 0o600); return S


def month(accounts, a, b, kind, by):
    """what moved between two months of Net Worth, account by account: [[cause, account, name, euros, who, currency]]. kind(account) says price, gold, thing, debt or money"""
    out, rate = [], {}
    for x in accounts:
        k, c = x["id"], x["ccy"]; f0, f1 = ((q.get("fx") or 1) if c == "INR" else 1 for q in (a, b)); s = -1 if x["kind"] == "liability" else 1; v0, v1 = (q["bal"].get(k) or 0 for q in (a, b)); w = kind(k); f = 0 if w in ("debt", "money") else (b.get("flow") or {}).get(k) or 0
        if f: out.append(["trade", k, x["name"], s * f / f0, by(k), c])
        if v1 - v0 - f: out.append([w, k, x["name"], s * (v1 - v0 - f) / f0, by(k), c])
        if f0 != f1: rate[c] = rate.get(c, 0) + s * (v1 / f1 - v1 / f0)
    return out + [["fx", c, c, e, by(c), c] for c, e in rate.items()]


def fill(file, base, total, daily=()):
    """total: what month() found since the day base. daily: [[day, cause, key, name, euros, was, is, who, currency]], as far as every day is known. What is left over has no day of its own: one line for the whole time, marked sum"""
    with LOCK:
        S = store.load(file, None) or {}
        if S.get("filled") or not S.get("last"): return
        log, P = S.get("log") or [], S["last"]["p"]; end = log[0]["a"] if log else S["last"]["at"]; top = log[0]["v0"] if log else S["last"]["sum"]; of = lambda k: (P.get(k) or {}).get("a", k)
        if S["from"][:10] <= base: S["filled"] = 1; store.write(file, S); return
        days, left = {}, {(x[0], x[1]): [*x] for x in total}
        for d, *x in daily:
            if base < d < end[:10] and abs(x[3]) >= .01: days.setdefault(d, []).append([x[0], x[1], x[2], round(x[3], 2), x[4], x[5], x[6], d, x[7]])
        for x in [x for e in log for x in e["p"]] + [x for L in days.values() for x in L]:
            w = "price" if x[0] == "source" else x[0]; q = left.setdefault((w, of(x[1])), [w, of(x[1]), x[2], 0, x[6], x[8]]); q[3] -= x[3]
        rest = sorted(([x[0], x[1], x[2], round(x[3], 2), None, None, x[4], "", x[5]] for x in left.values() if abs(x[3]) >= .5), key=lambda x: -abs(x[3])); new = []
        if rest: v = round(top - sum(x[3] for x in rest), 2); new.append({"a": base, "z": end, "v0": v, "v1": top, "p": rest, "sum": 1}); top = v
        for d in sorted(days, reverse=True): v = round(top - sum(x[3] for x in days[d]), 2); new.append({"a": d, "z": d, "v0": v, "v1": top, "p": sorted(days[d], key=lambda x: -abs(x[3])), "day": 1}); top = v
        S.update(log=new[::-1] + log, filled=1, **({"from": base} if new else {})); store.write(file, S); os.chmod(file, 0o600)


def show(file):
    try: S = store.load(file, None) or {}
    except (OSError, ValueError): S = {}
    return {"from": S.get("from"), "log": S.get("log") or [], "own": (S.get("own") or [])[::-1]}
