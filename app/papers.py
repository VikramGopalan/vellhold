"""papers.py: what stands in letters and contracts and was easy to miss: something to do, or something good to know.
data/settings/papers.json: {"asOf", "items": [{"id", "kind": "do" or "know", "area", "i": icon, "t": title, "s": what the paper says, "todo": the next step, "by": "2027-01-31" or none, "from": which paper, "go": page of the app}], "done": {id: day}}
The page "Open points" and the bell read the same list, so a point that is ticked off is gone everywhere. No text about a person stands in here."""
import datetime as dt, os
import paths, store
FILE = os.path.join(paths.DATA, "settings", "papers.json")


def load():
    d = store.load(FILE, None) or {}; done = d.get("done") or {}
    items = [{**x, "done": done.get(x["id"])} for x in d.get("items") or [] if x.get("id") and x.get("t")]
    return {"asOf": d.get("asOf"), "items": sorted(items, key=lambda x: (bool(x["done"]), x.get("by") or "9999"))} if items else None


def tick(k, on):
    import groups
    d = store.load(FILE, None) or {}
    if not any(x.get("id") == k for x in d.get("items") or []): raise groups.No("This point does not exist.")
    done = d.setdefault("done", {})
    if on: done[k] = dt.date.today().isoformat()
    else: done.pop(k, None)
    store.save(FILE, d)


def due(today, days=14):
    """the open steps whose day is near or over"""
    end = (dt.date.fromisoformat(today) + dt.timedelta(days=days)).isoformat()
    return [x for x in (load() or {}).get("items", []) if x.get("kind") == "do" and not x["done"] and x.get("by") and x["by"] <= end]


def save(j):
    """a point the person writes down, or changes. No day: it stays in the list without a reminder. "road": it will come, but nobody knows when"""
    import groups, re
    d = store.load(FILE, None) or {}; L = d.setdefault("items", []); w = lambda k, n: " ".join(str(j.get(k) or "").split())[:n]
    t, by = w("t", 80), w("by", 10)
    if not t: raise groups.No("Write in a few words what it is about.")
    if by:
        try: by = dt.date.fromisoformat(by).isoformat()
        except ValueError: raise groups.No("Check the day.")
    x = next((x for x in L if x.get("id") == j.get("id")), None)
    if j.get("id") and not x: raise groups.No("This point does not exist.")
    if not x: n = 1 + max([int(m.group(1)) for m in (re.fullmatch(r"p(\d+)", str(q.get("id"))) for q in L) if m] or [0]); x = {"id": "p%d" % n}; L.append(x)
    know = j.get("kind") == "know"; x.update(kind="know" if know else "do", area=w("area", 30) or "Other", i="lightbulb" if know else "file-text", t=t, s=w("s", 400), todo=w("todo", 200), by="" if know else by, **{"from": w("from", 80)}); x.pop("road", None)
    if j.get("road") and not know: x["road"] = {"t": t, "s": w("s", 90)}; x["by"] = ""
    d["asOf"] = dt.date.today().isoformat(); store.save(FILE, d)


def remove(k):
    d = store.load(FILE, None) or {}; d["items"] = [x for x in d.get("items") or [] if x.get("id") != k]; (d.get("done") or {}).pop(k, None); store.save(FILE, d)
