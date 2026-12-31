"""month.py: the monthly round. What only the owner can add once a month, and what of it has arrived. A thing that did not happen can be ticked by hand (data/settings/window.json, month)"""
import calendar, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, ledger, paths, store
SETTING = os.path.join(paths.DATA, "settings", "window.json")


def month(today=None):
    """{"m": "2026-12", "items": [[key, title, how, icon, where to go, done, by hand]]}. A round begins on the last day of its month"""
    today = today or dt.date.today(); last = dt.date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    if today != last: last = today.replace(day=1) - dt.timedelta(days=1)
    M = last.isoformat()[:7]; hand = set(((store.load(SETTING, {}) or {}).get("month") or {}).get(M) or []); out = []; c = book.config()
    def add(k, t, s, i, go, done): out.append([k, t, s, i, go, bool(done) or k in hand, k in hand and not done])
    with ledger.db() as q: src = q.execute("select source, max(at) from payment_import group by source").fetchall(); newest = q.execute("select max(date) from payment").fetchone()[0] or ""
    for name, at in src: add("bank:" + name, "Payments, " + name.partition(" · ")[2] if " · " in name else "Payments", "Download them from your bank as a CSV file, then press Add data", "receipt-text", "inbox", str(at)[:10] > last.isoformat() or newest >= (last - dt.timedelta(days=2)).isoformat())
    for a in c["accounts"]:
        if a["cls"] == "Cash" and a["id"] not in (c.get("banks") or {}): add("cash:" + a["id"], a["name"], "Type in the balance at the end of the month", "wallet", "worth/entries", M in c["entries"].get(a["id"], {}))
    return {"m": M, "items": out}


def tick(k, on, today=None):
    now = month(today)
    if k not in {x[0] for x in now["items"]}: return
    d = store.load(SETTING, {}) or {}; have = [x for x in (d.get("month") or {}).get(now["m"], []) if x != k]; d["month"] = {now["m"]: have + ([k] if on else [])}; store.save(SETTING, d)
