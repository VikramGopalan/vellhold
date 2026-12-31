"""year.py: the plan of one year in Outlook. What was meant to be put in month by month, area by area, and what really was.
Only what one decides oneself is measured: money put in and money spent. What the markets did and what shares were worth is shown beside it, never as reached or missed.
The year before the first plan is shown as well ("base"): what was put in, without targets.
  all(out)      every year with a plan, for the page web/window/year.js. out: the figures of the window (figures.all)
  save(j)       {"y": "2027", "k": "gold", "t": [12 amounts]}  typed targets      {"y", "k", "m": 1 to 12, "note": "..."}  own words for a month      {"y", "k", "t": None}  back to the suggestion
Targets come from the plans that are in the app already (source "plan"). Where there is none, the last twelve months say what is usual (source "usual").
An area can follow money that nobody knows before ("follows" in data/settings/window.json, {"kids": {"months": [3, 6, 9, 12], "what": "bonus"}}). What came is then the target, so a small bonus or none is never a month missed.
On 1 January the suggestions of the new year become its targets and no longer move. A finished year is kept as it was from April on, when the last papers are in. Everything lies in data/settings/years.json.
build() gets plain facts and touches no file, so it can be tested with invented ones."""
import calendar, datetime as dt, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths, store
FILE = os.path.join(paths.DATA, "settings", "years.json")
IN = ("de", "save", "fund", "home", "loans", "gold", "kids"); AREAS = IN + ("spend",)  # what is put in, and what is spent
OWN_LOAN = re.compile("debt|loan|mortgage", re.I); WORKS = re.compile("renovation", re.I); SHARES = re.compile(r"stock unit|\brsu\b|employer share", re.I)


def ms(y): return ["%s-%02d" % (y, m) for m in range(1, 13)]


def back(m, n):
    i = int(m[:4]) * 12 + int(m[5:]) - 1 - n; return "%d-%02d" % (i // 12, i % 12 + 1)


def usual(L):
    """what most months had: the middle one, so a single large payment does not count"""
    L = sorted(L); return L[len(L) // 2] if L else 0


def suggest(F, y):
    """{area: [twelve amounts, "plan" or "usual"]}"""
    out = {}; now = F["today"][:7]; full = [m for m in (back(now, n) for n in range(1, 13)) if m >= F["from"]]; M = ms(y)
    for k in IN:
        if k in F.get("follows", {}): continue
        p = (F["plan"].get(k) or {}).get(y)
        if p and any(p): out[k] = [[round(v, 2) for v in p], "plan"]; continue
        if k in ("fund", "loans"): continue  # without a plan there is nothing to pay in
        v = usual([F["done"].get(k, {}).get(m, 0) for m in full])
        if v < 1:  # a plan that began in the last months: what it had since then
            new = []; L = [now] * (F["done"].get(k, {}).get(now, 0) >= 1) + full
            for m in L:
                if F["done"].get(k, {}).get(m, 0) < 1: break
                new.append(F["done"].get(k, {})[m])
            v = usual(new) if len(new) > 1 else 0
        if v >= 1: out[k] = [[round(v / 5) * 5 if v >= 20 else round(v)] * 12, "usual"]
    S = F["done"]["spend"]; known = sorted(m for m in S if m <= F["bank"])[-24:]
    if len(known) >= 6:  # as much as in the last twelve months. A month that is dear every year (holiday, insurance) may be dear again, one that was dear once not
        year = known[-12:]; mean = sum(S[m] for m in year) / len(year); by = {}
        for m in known: by.setdefault(m[5:], []).append(S[m])
        raw = [(mean + min(by[q[5:]])) / 2 if q[5:] in by else mean for q in M]; f = mean * 12 / (sum(raw) or 1)
        out["spend"] = [[round(v * f / 10) * 10 for v in raw], "usual"]
    return out


def known(F, k, m):
    """is it certain what happened in this month? Payments count when the bank file is there, everything else when the month is over"""
    return m <= F["bank"] if k in ("loans", "spend") else m < F["today"][:7] and m not in F["open"].get(k, ())


def quarters(t, a, run):
    """money that is planned for a few months only (after each vesting) is put to work bit by bit until the next of them. It counts for the month it was planned for.
    (what was done by planned month, what may still follow because the time is not over)"""
    D = [i for i, v in enumerate(t) if v]
    if not D or len(D) > 4: return a, [0] * 12
    got = [0] * 12
    for i, v in enumerate(a): got[max([d for d in D if d <= i], default=D[0])] += v or 0
    out = [None if a[i] is None else round(got[i], 2) for i in range(12)]; end = {d: (D[n + 1] if n + 1 < len(D) else 12) for n, d in enumerate(D)}
    return out, [round(max(0, t[i] - (out[i] or 0)), 2) if i in end and run <= end[i] and out[i] is not None else 0 for i in range(12)]


def build(F, saved, today):
    """(what the page needs, what has to be kept)"""
    run = today[:7]; Y = int(run[:4]); keep = {y: dict(v) for y, v in saved.items()}; new = False
    names = sorted({y for y, v in keep.items() if v.get("t")} | {str(Y)} | ({str(Y + 1)} if run[5:] >= "11" else set()))
    if run[5:] >= "11" and not any(v.get("t") and y <= str(Y) for y, v in keep.items()): names = [y for y in names if y != str(Y)]  # the first year with a plan is the next one, not the one that is nearly over
    base = str(int(names[0]) - 1); plan = names[0]; names = [base] + names  # the year before the first plan: what was done, without a target, so nothing in it is judged
    old = [y for y in (F.get("past") or {}).get("years", ()) if y < base]; full = {**F, **{k: {**F[k], **v} for k, v in (F.get("past") or {}).items() if k in ("done", "why")}}; now = F; names = old + names  # the years before that: every one with the areas it had
    out = {}
    for y in names:
        x = {} if y in old else keep.setdefault(y, {}); s = {} if y <= base else x.get("set") or {}; F = full if y in old else now
        if x.get("closed"): out[y] = {**x["closed"], "closed": True}; continue
        if y <= base: t = {}
        elif y > str(Y): t = suggest(F, y)
        else:
            if not x.get("t"): x["t"] = suggest(F, y); new = True
            t = x["t"]
        A = []
        for k in AREAS:
            free = None if s.get(k) or y in old else F.get("follows", {}).get(k); sug = None if free else t.get(k); own = s.get(k); a = [round(F["done"].get(k, {}).get(m, 0), 2) if m <= run and (known(F, k, m) or m == run) else None for m in ms(y)]
            if free: sug = [[max(0, v or 0) for v in a], "free"]
            if not sug and not own and not any(a): continue
            tt = own or (sug or [[0] * 12])[0]; more = {}
            if k == "fund" and y > base: a, rest = quarters(tt, a, int(run[5:]) if y == str(Y) else 0 if y > str(Y) else 13); more = {"open": rest}
            A.append({"k": k, "t": tt, "from": "own" if own else (sug or [0, "usual"])[1], "first": (sug or [None])[0], "a": a, "was": [round(F["done"].get(k, {}).get(back(m, 12), 0), 2) if known(F, k, back(m, 12)) else None for m in ms(y)],
                      "why": {str(i + 1): F["why"][k][m] for i, m in enumerate(ms(y)) if F["why"].get(k, {}).get(m)}, "note": (x.get("note") or {}).get(k) or {}, **more, **({"due": free["months"], "what": free["what"]} if free else {})})
        o = {"areas": A, "run": int(run[5:]) if y == str(Y) else 0 if y > str(Y) else 13, "out": {k: [round(F["out"][k][m], 2) if m <= run and m in F["out"][k] else None for m in ms(y)] for k in ("market", "gold", "shares") if k in F["out"]} | {"part": {m: v for m, v in (F["out"].get("part") or {}).items() if m[:4] == y}}, **({"base": True} if y <= base else {})}
        if y not in old and int(y) < Y and (run >= "%d-04" % (int(y) + 1)): x["closed"] = o; new = True; o = {**o, "closed": True}
        out[y] = o
    for y in [y for y, v in keep.items() if not v]: del keep[y]
    return {"years": out, "now": max(str(Y), plan)}, keep if new else None


def principal(l, y):
    """what a loan becomes smaller month by month with its instalment and its extra payments, from today's balance on"""
    line = l["line"]; m, owe = line[-1]; out = {}
    while m < "%s-12" % y and owe > 0:
        m = back(m, -1); p = max(0, min(owe, (l.get("pay") or 0) - owe * (l.get("rate") or 0) / 12)); p = min(owe, p + float((l.get("extra") or {}).get(m[5:]) or 0) + float((l.get("once") or {}).get(m) or 0)); owe -= p; out[m] = p
    return [out.get(q, 0) for q in ms(y)]


def loan_fund():
    """the funds and shares that are tagged to a goal of paying back loans"""
    import groups
    G = groups._read(); tags = {t for g in G["goals"] if g["kind"] == "debt" for t in g["funds"]}
    return {h["isin"] for g in groups.look()["groups"] if g["id"] and "g:" + g["id"] in tags for h in g["holdings"]}


def facts(out):
    """the plain facts, from what the window has read already. Everything comes from the trades, the values that were typed in, the loans and the payments"""
    import book
    c, T, H = book.config(), book.trades(), book.things(); W = store.load(paths.WORTH); acc = {a["id"]: a for a in W["accounts"]}; today = dt.date.today().isoformat(); mine = loan_fund(); done = {k: {} for k in AREAS}; put = lambda k, m, v: done[k].__setitem__(m, round(done[k].get(m, 0) + v, 2))
    spot = lambda k: "gold" if (acc.get((H.get(k) or {}).get("acct")) or {}).get("cls") == "Gold" or (H.get(k) or {}).get("kind") == "Gold" else "fund" if k in mine else "de"; buys = {"de": {}, "fund": {}, "gold": {}}
    for side, s in (("lots", 1), ("sells", -1)):
        for k, L in T[side].items():
            for r in L:
                put(spot(k), r[0][:7], s * r[2])
                if s > 0: n = buys[spot(k)].setdefault(r[0][:7], {}); q = (H.get(k) or {}).get("name") or k; n[q] = round(n.get(q, 0) + r[2], 2)
    M = out["money"]; own = {s for l in c["loans"].values() for s in l.get("subs", [])}; trades = any(T["lots"].values())
    if not trades:  # no list of purchases: what the bank says was put aside
        for m, _, _, v in M["months"]:
            if v: put("de", m, v)
    done["loans"] = paid_down(W); why = {k: {} for k in AREAS}
    # a home: what it cost in the month it was bought, without what was borrowed for it
    old = None
    for m in W["months"]:
        cost = sum((m.get("flow") or {}).get(k) or 0 for k, a in acc.items() if a["cls"] == "Real Estate")
        if cost >= 1 and old:
            lent = min(cost, sum(m["bal"].get(k) or 0 for k, a in acc.items() if a["kind"] == "liability" and m["bal"].get(k) and not old["bal"].get(k))); put("home", m["m"], cost - lent); why["home"][m["m"]] = ["from", [[n, round(v, 2)] for n, v in (("The home cost", cost), ("Borrowed", lent)) if v >= 1]]
        old = m
    # the savings account counts only for somebody who has nothing else, because money moves on from there to all other areas
    if not trades and not done["de"]:
        banks = set(c.get("banks") or {}); S = [k for k, a in acc.items() if a["cls"] == "Cash" and k not in banks]; old = None
        for m in W["months"]:
            if old and S: put("save", m["m"], sum((m["bal"].get(k) or 0) - (old["bal"].get(k) or 0) - ((m.get("inc") or {}).get(k) or 0) for k in S if k in old["bal"]))
            old = m
    big = {}; cat = {q[1]: q[0] for q in M["cats"]}
    for m, inc, o, _ in M["months"]:
        big[m] = dict(o)
        for n, v in (M["subs"].get(m) or {}).items():
            if n in own and cat.get(n) in big[m]: big[m][cat[n]] = round(big[m][cat[n]] - v, 2)
        done["spend"][m] = round(sum(big[m].values()), 2)
    l = M["last"] or "0000-00-00"; bank = l[:7] if l[:4] > "0000" and int(l[8:]) >= calendar.monthrange(int(l[:4]), int(l[5:7]))[1] - 3 else back(l[:7], 1) if l[:4] > "0000" else ""
    # the plans: savings plans every month, the loans
    plan = {"de": {}, "fund": {}, "gold": {}, "loans": {}}; sip = {}
    for p in c["plans"]: sip[spot(p["isin"])] = sip.get(spot(p["isin"]), 0) + (p.get("amount") or 0)
    for y in (int(today[:4]), int(today[:4]) + 1):
        for k, v in sip.items(): plan[k][str(y)] = [round(v, 2)] * 12
        L = [principal(x, y) for x in out["loans"] if x.get("pay") and x["line"][-1][1] > 1]
        if L: plan["loans"][str(y)] = [sum(v) for v in zip(*L)]
    # why a month was different: what was bought, or the kinds of spending that were unusual
    for k, B in buys.items():
        for m, n in B.items(): why[k][m] = ["buy", [[a, v] for a, v in sorted(n.items(), key=lambda x: -x[1])[:3]]]
    names = sorted(big)
    for i, m in enumerate(names):
        was = names[max(0, i - 12):i]
        if len(was) < 3: continue
        d = sorted(((n, round(big[m].get(n, 0) - sum(big[q].get(n, 0) for q in was) / len(was), 2)) for n in set(big[m]) | {n for q in was for n in big[q]}), key=lambda x: -abs(x[1]))
        why["spend"][m] = ["cat", [list(x) for x in d[:3] if abs(x[1]) >= 30]]
    # what the markets did with everything that has purchases and prices. Money put in is not part of it
    market, gold, old = {}, {}, None; auto = {a["id"] for a in c["accounts"] if a.get("from") == "trades"}
    for m in W["months"]:
        if old:
            for k in auto & set(acc): q = gold if acc[k]["cls"] == "Gold" else market; q[m["m"]] = q.get(m["m"], 0) + (m["bal"].get(k) or 0) - (old["bal"].get(k) or 0) - ((m.get("flow") or {}).get(k) or 0) + ((m.get("inc") or {}).get(k) or 0)
        old = m
    if not any(gold.values()): gold = {}
    first = min([m for k in ("de", "fund", "gold", "loans") for m in done[k]] + [m[0] for m in M["months"] if m[1] or m[2]] or [today[:7]]); whole = first[:4] if first[5:] == "01" else str(int(first[:4]) + 1)
    return {"today": today, "bank": bank, "from": first, "done": done, "plan": plan, "why": why, "open": {}, "follows": {}, "past": {"years": [str(y) for y in range(int(whole), int(today[:4]))]}, "out": {"market": market, "gold": gold}}


def paid_down(W):
    """{month: how much less is owed than a month before}. Interest is not in it. A new loan is no repayment, and neither is an old loan that a new one replaces"""
    ids = [a["id"] for a in W["accounts"] if a["kind"] == "liability"]; out, was = {}, None
    for m in W["months"]:
        now = {i: m["bal"].get(i) or 0 for i in ids}
        if was is not None:
            new = any(now[i] and not was[i] for i in ids); v = sum(was[i] - now[i] for i in ids if was[i] and not (new and not now[i]))
            if abs(v) >= .01: out[m["m"]] = round(v, 2)
        was = now
    return out


def all(out):
    saved = store.load(FILE, None) or {}; page, keep = build(facts(out), saved, dt.date.today().isoformat())
    if keep is not None: store.save(FILE, keep)
    return page


def save(j):
    import groups
    d = store.load(FILE, None) or {}; y, k = str(j.get("y")), j.get("k"); t = dt.date.today().isoformat(); num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e8
    if not re.fullmatch(r"20\d\d", y) or k not in AREAS: raise groups.No("This area does not exist.")
    x = d.setdefault(y, {}); plans = [q for q, v in d.items() if v.get("t")]
    if "note" not in j and y == t[:4] and t[5:7] >= "11" and not plans: raise groups.No("This year had no plan. The next one has.")
    if x.get("closed") or y < t[:4]: raise groups.No("This year is finished. It stays as it was.")
    if "note" in j:
        if j.get("m") not in range(1, 13): raise groups.No("This month does not exist.")
        n = x.setdefault("note", {}).setdefault(k, {}); w = str(j["note"] or "").strip()[:200]; n[str(j["m"])] = w
        if not w: del n[str(j["m"])]
    else:
        v = j.get("t")
        if v is None and y == t[:4]: raise groups.No("The year has begun, so its first targets stay. Type the amount you want.")
        if v is None: (x.get("set") or {}).pop(k, None)
        else:
            if not isinstance(v, list) or len(v) != 12 or any(not num(q) for q in v): raise groups.No("Check the amounts. Every month needs a number.")
            if y == t[:4]:  # what is over keeps its target, otherwise every month could be made to fit afterwards
                was = (x.get("set") or {}).get(k) or ((x.get("t") or {}).get(k) or [[0] * 12])[0]; v = was[:int(t[5:7]) - 1] + v[int(t[5:7]) - 1:]
            x.setdefault("set", {})[k] = [round(q, 2) for q in v]
    store.save(FILE, d)
