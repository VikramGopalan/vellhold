"""cats.py: the categories. Few areas, many details below them (cats.json). A person can add own ones.
  ready()          gives a household every category that is not there yet, and moves the old ones to their place
  add(j), drop(j)  an own category
  pictures()       {name: picture} for the pages"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "income"))
import land, ledger, paths, store
SETTING = os.path.join(paths.DATA, "settings", "window.json")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cats.json"), encoding="utf-8") as f: ALL = json.load(f)
for c in ALL["Expense"]: c[2] += [x for l in land.ALL.values() for x in l["cats"].get(c[0], []) if x[0] not in {y[0] for y in c[2]}]  # those of every country are known, ready() gives each household its own
FAR = lambda: set(land.look()["without"]) | {x[0] for n, l in land.ALL.items() if n != land.code() for L in l["cats"].values() for x in L}
ROWS = [(cat, sub, kind) for kind in ("Income", "Expense", "Not Reported") for cat, _, L in ALL[kind] for sub, _, _ in L]
OURS = {r[1] for r in ROWS}
_mark = lambda k: [s for cat, _, L in ALL["Expense"] if cat != "Investments" for s, _, m in L if m == k]
NEED, GOOD = _mark("n"), _mark("g")


def pictures(): return {n: p for kind in ("Income", "Expense", "Not Reported") for cat, p, L in ALL[kind] for n, p in [(cat, p)] + [(s, q) for s, q, _ in L]}


def ready():
    """brings the list of categories up to date. True if something is new"""
    changed = False
    with ledger.LOCK, ledger.db() as c:
        have = {r[1]: r[0] for r in c.execute("select cat,sub from category")}
        for a, b in ALL["renamed"].items():
            if a not in have: continue
            for t in ("payment", "category_rule"): c.execute("update %s set sub=? where sub=?" % t, (b, a))
            c.execute("delete from category where sub=?", (a,)); have.pop(a); changed = True
        far = FAR()
        for cat, sub, kind in ROWS:
            if sub in far and sub not in have: continue
            if sub not in have: c.execute("insert into category(cat,sub,kind) values(?,?,?)", (cat, sub, kind)); changed = True
            elif have[sub] != cat: c.execute("update category set cat=?,kind=? where sub=?", (cat, kind, sub)); changed = True
    if changed or not have:
        s = store.load(SETTING, {}); s["need"] = sorted({*s.get("need", []), *NEED} - set(ALL["renamed"])); s["good"] = sorted({*s.get("good", []), *GOOD} - set(ALL["renamed"])); store.save(SETTING, s)
    return changed


def add(j):
    n = " ".join(str(j.get("sub") or "").split())[:40]; cat = str(j.get("cat") or "")
    if len(n) < 2: raise ledger.No("The category needs a name.")
    with ledger.LOCK, ledger.db() as c:
        k = c.execute("select kind from category where cat=? limit 1", (cat,)).fetchone()
        if not k or cat in ("Loans", "Investments", "Insurance", "Transfer"): raise ledger.No("Choose the area it belongs to.")
        if c.execute("select 1 from category where lower(sub)=lower(?) or lower(cat)=lower(?)", (n, n)).fetchone(): raise ledger.No("There is a category with this name already.")
        c.execute("insert into category(cat,sub,kind) values(?,?,?)", (cat, n, k[0]))
    return n


def drop(j):
    n = str(j.get("sub") or "")
    if n in OURS: raise ledger.No("This category belongs to the app.")
    with ledger.LOCK, ledger.db() as c:
        if c.execute("select 1 from payment where sub=? limit 1", (n,)).fetchone() or c.execute("select 1 from category_rule where sub=? limit 1", (n,)).fetchone(): raise ledger.No("Payments or rules use this category. Move them to another one first.")
        c.execute("delete from category where sub=?", (n,))
