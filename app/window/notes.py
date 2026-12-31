"""notes.py: what the bell of the app window says, worked out from the figures. Every note: [group, id, title, text, where to go]. An id stays the same as long as the note means the same."""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, groups, papers, paths, store
NEEDS, DONE, INFO = "needs", "done", "info"
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
say = lambda d: "%d %s %s" % (int(d[8:10]), MON[int(d[5:7]) - 1], d[:4])


def all(today=None):
    now = today or dt.date.today().isoformat(); out = []; add = lambda *n: out.append(list(n)); away = lambda d: (dt.date.fromisoformat(d[:10]) - dt.date.fromisoformat(now)).days; c = book.config()
    for g in groups.look()["groups"]:
        s = g["state"]
        if s and not s["reached"] and g["value"]: add(NEEDS, "share-%s-%s" % (g["id"], now[:7]), "%s is outside its target" % g["name"], "%.0f%% of all your funds. You wanted %g to %g%%." % (g["share"], g["goal"]["low"], g["goal"]["high"]), "goals/")
    for x in papers.due(now): add(NEEDS, "paper-%s-%s" % (x["id"], x["by"]), x["t"], x.get("todo") or x.get("s") or "It stands in your open points.", "home/papers")
    for a in c["accounts"]:
        e = c["entries"].get(a["id"]) or {}
        if a["cls"] == "Cash" and e and max(e) < book.step(now[:7], -1): add(INFO, "old-%s-%s" % (a["id"], max(e)), "The balance of %s is from %s %s" % (a["name"], MON[int(max(e)[5:]) - 1], max(e)[:4]), "Type in the newest one.", "worth/entries")
    for i, l in c["loans"].items():
        u = l.get("until")
        if u and 0 <= away(u + "-01") < 1100: add(INFO, "until-" + i, "The interest of a loan is fixed until %s %s" % (MON[int(u[5:]) - 1], u[:4]), "You can compare new offers early.", "outlook/schedule")
    for x in (store.load(os.path.join(paths.DATA, "settings", "window.json"), None) or {}).get("covers", []):
        u = x.get("cancel")
        if u and -31 < away(u + "-01") < 75: add(NEEDS, "cancel-%s-%s" % (x["name"], u), "%s can be cancelled until %s %s" % (x["name"], MON[int(u[5:]) - 1], u[:4]), "Compare the price before it goes on.", "cover/")
    T = book.trades()
    for d in sorted({r[0] for L in T["lots"].values() for r in L if away(r[0]) >= -7 and (len(r) < 4 or r[3] == "SINGLE")}, reverse=True): add(DONE, "trade-" + d, "Recalculated after your purchase", say(d) + ".", "invest/")
    with open(paths.RELEASES, encoding="utf-8") as f: r = json.load(f)["releases"][0]
    add(INFO, "v-" + r["v"], "Vellhold %s" % r["v"], r["title"] + ".", "settings/news"); return out, []
