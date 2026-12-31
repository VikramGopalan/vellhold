"""risks.py: what the state and the health insurance pay in Germany when the job is lost, when somebody is ill for a long time, and when somebody needs care.
The pay comes from the wage tax certificates, else the payslips, else the letter of the pension. Tax class, child, year of birth and own care insurance are typed in ("work" in data/settings/window.json).
  look(out)    for the page Insurance. None in other countries        save(j)    keeps what was typed in"""
import datetime as dt, os
import jobloss, paths, store
SETTING = os.path.join(paths.DATA, "settings", "window.json")
LIMITS = {2025: (96600, 66150), 2026: (101400, 69750), 2027: (106200, 76500)}  # a year: up to this pay the state pension counts, up to this one the health insurance. One line more every autumn
CARE = {2026: ((2, 347, 805), (3, 599, 1319), (4, 800, 1855), (5, 990, 2096))}  # grade, a month when the family cares at home, a month in a nursing home (SGB XI, 37 and 43)
newest = lambda T, y: max((k for k in T if k <= y), default=min(T))


def pay(out):
    """(gross pay of a year, where it stands)"""
    import learn, protect
    now = dt.date.today(); by = {}
    for p in (out.get("tax") or {}).get("papers", []):
        if p.get("what") == "wage": by.setdefault(int(p["year"]), []).append(p)
    if by:
        y = max(by); L = by[y]; n = sum(p.get("z", 12) - p.get("a", 1) + 1 for p in L); g = sum(p.get("gross") or 0 for p in L)
        if y >= now.year - 2 and g and n: return round(g / min(12, n) * 12, 2), "Wage tax certificate %d" % y
    S = sorted((x for x in learn.slips().values() if x.get("cur") != "INR"), key=lambda x: x["of"])[-12:]
    if S and S[-1]["of"] >= "%d" % (now.year - 1): return round(sum(x["gross"] for x in S) / len({x["of"] for x in S}) * 12, 2), "Your payslips"
    B = ((store.load(protect.FILE, None) or {}).get("state") or {}).get("base") or []
    return (B[-1][1], "Letter of the pension, %d" % B[-1][0]) if B and B[-1][0] >= now.year - 2 else (0, "")


def look(out):
    import land
    if land.code() != "DE": return None
    w = (store.load(SETTING, None) or {}).get("work") or {}; found, src = pay(out); gross = w.get("gross") or found; y = dt.date.today().year; r = {"set": w, "found": found, "from": "Typed in" if w.get("gross") else src, "gross": gross}
    top, hel = LIMITS[newest(LIMITS, y)]; c = newest(CARE, y); r["care"] = {"year": c, "rows": CARE[c], "own": w.get("care") or 0}
    g, child = w.get("class"), bool(w.get("child"))
    if not gross or g not in (1, 3, 4): return r
    b = jobloss.benefit(gross, g, child, y); age = y - (w.get("born") or y - 40)
    if b: n = jobloss.months(age, w.get("insured") or 60); r["job"] = {**b, "months": n, "later": [x for x in jobloss.later(age) if x[1] > n], "top": gross > b["limit"]}
    R = jobloss.RULES[newest(jobloss.RULES, y)]; care = .018 if child else .024; net = gross - jobloss.taxes(gross, g, R) - min(gross, top) * .106 - min(gross, hel) * (.0875 + care)
    day = min(min(gross, hel) / 360 * .7, net / 360 * .9); r["sick"] = {"month": round(day * 30 * (1 - .106 - care), 2), "limit": hel, "top": gross > hel, "full": 6, "until": 78, "year": y}
    return r


def save(j):
    import groups
    d = store.load(SETTING, None) or {}; w = {}; y = dt.date.today().year; num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    for k, lo, hi, n in (("class", 1, 6, "tax class"), ("born", y - 90, y - 14, "year of birth"), ("gross", 1, 1e7, "pay of a year"), ("insured", 0, 60, "months"), ("care", 0, 1e5, "amount for care")):
        v = j.get(k)
        if v in (None, ""): continue
        if not num(v) or not lo <= v <= hi: raise groups.No("Check the %s." % n)
        w[k] = int(v) if k in ("class", "born", "insured") else round(v, 2)
    w["child"] = bool(j.get("child")); d["work"] = w; store.save(SETTING, d)
