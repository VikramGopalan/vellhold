"""protect.py: insurances and pension of data/settings/pension.json, with the sums of today. The app window reads them here.
A sum that falls every year is written as "falls": {"from": first sum, "since": "2024-11", "by": less each year}"""
import datetime as dt, json, os
import paths, store
FILE = os.path.join(paths.DATA, "settings", "pension.json")


def today(f, d):
    n = d.year - int(f["since"][:4]) - (d.month < int(f["since"][5:7]))  # how often it has fallen so far
    return max(0, f["from"] - f["by"] * max(0, n))


def total(p, s, k):
    """the year so far over all employers of that year. A slip for an earlier month does not change it"""
    y = p.setdefault("slips", {}).setdefault(str(s["year"]), {}); return round(sum(x["y"][k] for x in y.values()), 2)


def put(L, y, v, last=False):
    """one row for each year; what was known already is only replaced by more, or by the slip of December if it is close"""
    old = next((r for r in L if r[0] == y), None)
    if old is None: L.append([y, v]); L.sort(key=lambda r: r[0])
    elif v > old[1] or last and v > old[1] * .9: old[1] = v


def payslip(s, p=None):
    """takes one payslip (connectors/payslip_adp.py) into the pension and the health insurance. True: something is new"""
    own = p is None; p = store.load(FILE, None) if own else p
    if not p or not p.get("state"): return False
    before = json.dumps(p, sort_keys=True); Y, M, st = s["year"], s["month"], p["state"]; y = p.setdefault("slips", {}).setdefault(str(Y), {}); had = y.get(s["from"])
    if not had or had["month"] < M: y[s["from"]] = {"month": M, "y": s["y"]}
    # the state pension: points grow month by month like in the last year, until the next letter gives the exact ones
    base, c = total(p, s, "base"), p.setdefault("counted", {"year": (st.get("base") or [[Y]])[-1][0], "months": int(str((p.get("health") or {}).get("asOf") or "0000-12")[5:7])}); gone = (Y - c["year"]) * 12 + M - c["months"]
    if gone > 0: st["points"] = round(st["points"] + (st.get("perYear") or 0) * gone / 12, 4); c.update(year=Y, months=M)
    put(st.setdefault("base", []), Y, base, M == 12)
    if p.get("work") and s["y"]["extra"]: put(p["work"].setdefault("paid", []), Y, total(p, s, "extra"), M == 12)
    h = p.get("health")
    if h:
        mine, firm = total(p, s, "health") + total(p, s, "care"), total(p, s, "healthFirm") + total(p, s, "careFirm"); r = next((x for x in h["years"] if x[0] == Y), None)
        if (r is None or M > r[1] or mine > r[2] and M >= r[1]) and s["m"]["healthFirm"]:
            row = [Y, max(M, r[1] if r else 0), round(mine, 2), round(firm, 2), s.get("limit") or (r or h["years"][-1])[4]]
            if r is None: h["years"].append(row); h["years"].sort(key=lambda x: x[0])
            else: r[:] = row
        now = "%d-%02d" % (Y, M)
        if now > str(h.get("asOf") or ""):
            h["asOf"] = now
            for i, k in enumerate(("health", "care")):
                if i < len(h.get("parts", [])): h["parts"][i][1:3] = [round(s["m"][k] + s["m"][k + "Firm"], 2), s["m"][k + "Firm"]]
    if json.dumps(p, sort_keys=True) == before: return False
    p["asOf"] = max(str(p.get("asOf") or ""), dt.date.today().isoformat())
    if own: store.save(FILE, p)
    return True


def load(d=None):
    p = store.load(FILE, None)
    for g in (p or {}).get("protect", []):
        if g.get("falls"): g["sum"] = today(g["falls"], d or dt.date.today())
    return p
