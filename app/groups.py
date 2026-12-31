"""groups.py: groups of holdings that the person makes, each with a goal. A group is data, no program knows its name.
A holding is in the group the person put it into. If there is none, the group with the same name at the broker takes it, else it is in no group.
  listed()                   [{id, name, broker, goal}]
  save(group)  remove(id)    a new group has no id. A removed group leaves its holdings without one
  put(isin, id)              id None: the broker decides again
  look()                     every group with its holdings, value, share and the state of its goal
A group can have a target of its own: {"kind": "share", "low": 20, "high": 30}, percent of all groups together.
Goals stand on their own, and funds are tagged to them: a group ("g:<id>") or an account of Net Worth ("a:<id>"). A fund counts for one goal only, so no euro counts twice.
  goals(free, keep)          every goal with its funds, value and state. free: yearly spending and how many years of it are enough. keep: accounts that are never sold to live from them
  goal_save(goal)  goal_remove(id)
  {"name": "...", "kind": "amount", "amount": 50000, "by": "2030-12"}          a sum, by is never needed
  {"name": "...", "kind": "debt", "accounts": ["home-loan"]}                   as much as is still owed there
  {"name": "...", "kind": "free", "spend": 30000, "times": 25}                 to live from it: retirement or earlier. Without spend and times the figures of today count"""
import os, re
import paths, store
PLACE = os.path.join(paths.DATA, "settings", "groups.json")
FORM = {"amount": ({"amount"}, {"by"}), "share": ({"low", "high"}, set()), "debt": ({"accounts"}, {"by"}), "free": (set(), {"by", "spend", "times"})}


class No(Exception):
    """in words for the person"""


def _read():
    d = store.load(PLACE, None)
    if d is None:  # the first time: the groups of the broker, without goals
        d = {"groups": [], "own": {}}
        for n in store.load(paths.BROKER_DATA, {}).get("groups", {}): d["groups"].append({"id": _id(n, d["groups"]), "name": n, "broker": n, "goal": None})
    d.setdefault("goals", [])
    return d


def _id(name, groups):
    a = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "group"; n, k = a, 1
    while any(g["id"] == n for g in groups): k += 1; n = "%s-%d" % (a, k)
    return n


def _number(v, low=0):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v < 1e12: raise No("This is not a valid number.")
    return v


def goal(g):
    """checks a goal"""
    if g is None: return None
    need, may = FORM.get(g.get("kind") if isinstance(g, dict) else None, (None, None))
    if need is None: raise No("Choose what kind of goal it is.")
    if not need <= set(g) or set(g) - need - may - {"kind"}: raise No("Something is missing in the goal.")
    if g.get("by") is not None and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(g["by"])): raise No("The date needs a month and a year.")
    if g["kind"] == "amount": _number(g["amount"], .01)
    if g["kind"] == "free":
        for k in ("spend", "times"):
            if g.get(k) is not None: _number(g[k], 1)
    if g["kind"] == "share":
        _number(g["low"]); _number(g["high"])
        if not g["low"] <= g["high"] <= 100 or not g["high"]: raise No("The share goes from the smaller to the larger percentage, up to 100.")
    if g["kind"] == "debt" and not (isinstance(g["accounts"], list) and g["accounts"] and all(isinstance(x, str) for x in g["accounts"])): raise No("Choose at least one loan.")
    return {k: v for k, v in g.items() if v is not None}


def listed(): return _read()["groups"]


def save(g):
    d = _read(); name = " ".join(str(g.get("name") or "").split())[:40]
    if not name: raise No("The group needs a name.")
    old = next((x for x in d["groups"] if x["id"] == g.get("id")), None)
    if g.get("id") and not old: raise No("This group does not exist any more.")
    if any(x["name"].lower() == name.lower() and x is not old for x in d["groups"]): raise No("There is a group with this name already.")
    if not old: old = {"id": _id(name, d["groups"]), "name": name, "broker": None, "goal": None}; d["groups"].append(old)
    old["name"] = name
    if "goal" in g:
        if g["goal"] and g["goal"].get("kind") != "share": raise No("Make this a goal and tag the group to it.")
        old["goal"] = goal(g["goal"])
    store.save(PLACE, d); return old


def remove(i):
    d = _read()
    if not any(x["id"] == i for x in d["groups"]): raise No("This group does not exist any more.")
    d["groups"] = [x for x in d["groups"] if x["id"] != i]; d["own"] = {k: v for k, v in d["own"].items() if v != i}
    for g in d["goals"]: g["funds"] = [f for f in g["funds"] if f != "g:" + i]
    store.save(PLACE, d)


def put(isin, i):
    d = _read()
    if i is not None and not any(x["id"] == i for x in d["groups"]): raise No("This group does not exist any more.")
    if i is None: d["own"].pop(isin, None)
    else: d["own"][isin] = i
    store.save(PLACE, d)


def goal_save(g):
    d = _read(); name = " ".join(str(g.get("name") or "").split())[:40]; funds = g.get("funds") or []
    if not name: raise No("The goal needs a name.")
    old = next((x for x in d["goals"] if x["id"] == g.get("id")), None)
    if g.get("id") and not old: raise No("This goal does not exist any more.")
    if any(x["name"].lower() == name.lower() and x is not old for x in d["goals"]): raise No("There is a goal with this name already.")
    if g.get("kind") == "share": raise No("Choose what kind of goal it is.")
    new = goal({k: v for k, v in g.items() if k not in ("id", "name", "funds")}); there = {"g:" + x["id"] for x in d["groups"]} | {"a:" + a["id"] for a in store.load(paths.WORTH, {}).get("accounts", []) if a.get("kind") != "liability"}
    if not isinstance(funds, list) or not set(funds) <= there: raise No("One of the funds does not exist any more. Load the page again.")
    i = old["id"] if old else _id(name, d["goals"])
    for x in d["goals"]: x["funds"] = [f for f in x["funds"] if f not in funds]  # a fund counts for one goal
    new = {"id": i, "name": name, **new, "funds": list(dict.fromkeys(funds))}
    if old: d["goals"][d["goals"].index(old)] = new
    else: d["goals"].append(new)
    store.save(PLACE, d); return new


def goal_remove(i):
    d = _read()
    if not any(x["id"] == i for x in d["goals"]): raise No("This goal does not exist any more.")
    d["goals"] = [x for x in d["goals"] if x["id"] != i]; store.save(PLACE, d)


def goals(free=None, keep=()):
    d, (spend, times), out = _read(), free or (0, 25), []; G = {x["id"]: x for x in look()["groups"]}; W = store.load(paths.WORTH, {}); m = (W.get("months") or [{}])[-1]
    acc = {a["id"]: (a["name"], (m.get("bal", {}).get(a["id"]) or 0) / ((m.get("fx") or 1) if a.get("ccy") == "INR" else 1)) for a in W.get("accounts", [])}
    for g in d["goals"]:
        F = []
        for f in g["funds"]:
            k, i = f.split(":", 1); x = (G[i]["name"], G[i]["value"]) if k == "g" and i in G else acc.get(i) if k == "a" else None
            if x: F.append({"id": f, "name": x[0], "value": round(x[1], 2), "kept": g["kind"] == "free" and k == "a" and i in keep})  # kept: it belongs to the person, but is never sold to live from it
        v = sum(f["value"] for f in F if not f["kept"]); need = g["amount"] if g["kind"] == "amount" else _owed(g["accounts"]) if g["kind"] == "debt" else (g.get("spend") or spend) * (g.get("times") or times)
        out.append({**g, "funds": F, "value": round(v, 2), "need": round(need, 2), "left": round(max(need - v, 0), 2), "part": round(min(v / need, 1) * 100, 2) if need else (100 if g["kind"] == "debt" else 0), "reached": v >= need and (need > 0 or g["kind"] == "debt")})
    return out


def _owed(accounts):
    """what is still owed on these loans today, in euros"""
    w = store.load(paths.WORTH, {}); m = (w.get("months") or [{}])[-1]; cur = {a["id"]: a.get("ccy") for a in w.get("accounts", [])}
    return sum(abs(m.get("bal", {}).get(a) or 0) / (m.get("fx") or 1 if cur.get(a) == "INR" else 1) for a in accounts)


def look():
    d, G = _read(), store.load(paths.BROKER_DATA, {"holdings": {}}); name = {x["broker"]: x["id"] for x in d["groups"] if x["broker"]}; own = d["own"]
    rows = {x["id"]: {**x, "holdings": []} for x in d["groups"]}; rest = {"id": None, "name": "", "goal": None, "holdings": []}
    for i, h in G["holdings"].items():
        if h["value"] > 0: rows.get(own.get(i) or name.get(h["group"]), rest)["holdings"].append({"isin": i, "name": h["name"], "value": h["value"], "invested": h["invested"], "own": i in own})
    out = [*rows.values()] + ([rest] if rest["holdings"] else []); total = sum(h["value"] for r in out for h in r["holdings"])
    for r in out:
        r["holdings"].sort(key=lambda h: -h["value"]); r["value"] = round(sum(h["value"] for h in r["holdings"]), 2); r["invested"] = round(sum(h["invested"] for h in r["holdings"]), 2)
        r["share"] = round(r["value"] / total * 100, 2) if total else 0; g = r["goal"]
        r["state"] = {"reached": g["low"] <= r["share"] <= g["high"], "off": round(min(r["share"] - g["low"], 0) or max(r["share"] - g["high"], 0), 2)} if g else None
    return {"asOf": G.get("asOf"), "value": round(total, 2), "groups": out}
