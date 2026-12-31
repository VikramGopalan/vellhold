"""future.py: the years to come. Every rule is a setting of the person ("forecast" in the book), nothing is fixed in here:
the yearly growth of the careful, normal and good case, how fast prices rise, how many years of spending are enough, and how many months of spending stay as emergency money.
What is put aside is what was really put aside in the last twelve months. A loan is paid from its fund when its fixed interest ends and the fund is large enough. When a loan is gone, its instalment is saved."""
import datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, groups, paths, store
YEARS = 30


def look(money, keep=()):
    c, W, G = book.config(), store.load(paths.WORTH), groups._read(); f = c["forecast"]; now = W["months"][-1]; acc = {a["id"]: a for a in W["accounts"]}; bal = now["bal"]; m0 = now["m"]
    done = [m for m in money["months"] if m[0] < m0][-12:]
    if not acc or not done: return {}
    pay = {s for l in c["loans"].values() for s in l.get("subs", [])}; loans = {i: bal.get(i, 0) for i in c["loans"] if bal.get(i, 0) > 1}
    spend = sum(sum(m[2].values()) - sum(v for s, v in (money["subs"].get(m[0]) or {}).items() if s in pay) for m in done) / len(done) * 12; saved = sum(m[3] for m in done) / len(done)
    tags = {t for g in G["goals"] if g["kind"] == "debt" for t in g["funds"]}; broker = {g["id"]: g for g in groups.look()["groups"] if g["id"]}; fund = sum(broker[t[2:]]["value"] for t in tags if t[2:] in broker and t[0] == "g") + sum(bal.get(t[2:], 0) for t in tags if t[0] == "a")
    mine = {h["isin"] for t in tags if t[2:] in broker for h in broker[t[2:]]["holdings"]}; fundin = min(saved, sum(p["amount"] for p in c["plans"] if p["isin"] in mine))
    of = lambda *k: sum(v for i, v in bal.items() if acc[i]["cls"] in k and acc[i]["kind"] == "asset" and i not in keep); cash = {i: v for i, v in bal.items() if acc[i]["cls"] == "Cash" and acc[i]["kind"] == "asset"}; main = max(cash, key=cash.get) if cash else ""; safe = round(spend / 12 * f["months"], -2)
    own = of("Equity", "Bonds", "Gold") - fund; fixed = sum(v for i, v in bal.items() if acc[i]["kind"] == "asset" and acc[i]["cls"] in ("Real Estate", "Vehicle") or i in keep); store0 = sum(v for i, v in cash.items() if i not in keep)

    def run(g):
        L, F, O, C = dict(loans), fund, own, store0; r = (1 + g) ** (1 / 12); p = (1 + f["prices"]) ** (1 / 12); m = m0; rows, cover, free, live, freed = [], None, None, None, 0
        for n in range(1, YEARS * 12 + 1):
            m = book.step(m); F, O = F * r, O * r; O += saved - fundin + freed; F, O = (F + fundin, O) if L else (F, O + fundin)
            for i in list(L):
                l = c["loans"][i]; x = L[i] - max(0, l["payment"] - L[i] * l["rate"] / 12) - (l.get("extra") or {}).get(m[5:], 0)
                if x <= 1: del L[i]; freed += l["payment"]; continue
                L[i] = x
            debt = sum(L.values())
            if L and cover is None and F >= debt: cover = m
            for i in sorted(L, key=lambda i: -c["loans"][i]["rate"]):
                if fund and F >= L[i] and m >= str(c["loans"][i].get("until") or "0"): F -= L[i]; freed += c["loans"][i]["payment"]; del L[i]
            debt = sum(L.values())
            if loans and not L and free is None: free = m
            if live is None and spend > 0 and O + max(0, C - safe) + F - debt >= spend * f["times"] * p ** n and F + O >= debt: live = m
            if m.endswith("-12"): rows.append([int(m[:4]), round(F + O + C + fixed * p ** n - debt, 2), round(debt, 2), round(F, 2)])
        return {"rows": rows, "cover": cover, "free": free, "live": live}
    R = {k: run(f[k]) for k in ("careful", "normal", "good")}; b = R["normal"]
    out = {"rows": b["rows"], "cover": b["cover"] if fund else None, "free": b["free"], "enough": b["live"], "spend": round(spend, 2), "times": f["times"], "live": {"at": b["live"], "cash": safe, "main": main, "kept": list(keep)}, "monthly": round(saved, 2), "rules": f}
    out["cases"] = {k: [[r[0], r[1]] for r in x["rows"]] for k, x in R.items()}; out["lives"] = {k: x["live"] for k, x in R.items()}; out["own"] = round(own + fund, 2); out["safe"] = round(max(0, store0 - safe), 2)
    if fund and loans: out["fund"] = {"now": round(fund, 2), "quarter": round(fundin, 2), "plan": round(fundin, 2), "cases": [[n, f[k], R[k]["cover"]] for n, k in (("Careful", "careful"), ("Normal", "normal"), ("Good", "good"))]}
    return out
