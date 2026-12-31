"""touched.py: which areas the last files have changed, and what in them. The figures before the files are compared with the figures after them.
Only what comes from files is compared (payments, units, balances, loans, insurances, pension), never a value that moves with prices.
  begin()     new files come
  add(name)   one file is there
  finish()    what the files said has been taken in: the result goes to data/settings/touched.json. Again after every answer that belongs to the files
  last()      {"at", "files": [names], "areas": [[area, [[what, before, now, unit], ...]], ...], "proved": comparisons the files have decided, "pay": the payslip, if it is new}"""
import os, threading, time
import book, land, links, learn, ledger, paths, store
FILE = os.path.join(paths.DATA, "settings", "touched.json")
ORDER = ("money", "worth", "invest", "loans", "cover", "tax", "outlook")
LOCK, B = threading.RLock(), {}
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def facts():
    """{(area, key): [what, value, unit]} and the number of the last payment"""
    import figures
    F = {}
    def add(a, k, what, v, unit="eur"):
        if isinstance(v, (int, float)): F[a, k] = [what, round(float(v), 3), unit]
    def part(f):
        try: f()
        except Exception as e: print("What a file changed,", f.__name__ + ":", type(e).__name__, flush=True)

    def worth():
        c = book.config(); live = {a["id"] for a in c["accounts"] if a.get("from") == "trades"}
        for a in figures.worth()["accounts"]:
            if a["id"] not in live and a["id"] not in c["loans"]: add("worth", a["id"], a["name"], a["v"])

    def invest():
        T, H = book.trades(), book.things()
        for k, L in T["lots"].items(): add("invest", k, H.get(k, {}).get("name") or k, book.left(L, T["sells"].get(k, []))[0], "units")

    def loans():
        for l in figures.loans(): add("loans", l["id"], l["name"] + ", still owed", l["line"][-1][1])

    def cover():
        x = figures.cover(); p = x["pension"] or {}; s = p.get("state") or {}
        for i in x["contracts"]: add("cover", "c" + i["name"], i["name"] + ", what it costs a year", i.get("year"))
        for i in p.get("protect") or []: add("cover", "p" + i["name"], i["name"] + ", what it pays " + ("a month" if i.get("month") else "once"), i.get("month") or i.get("sum"))
        if s.get("eps"): add("cover", "state", land.look()["pension"] + ", years", s.get("points"), "points")
        elif s: add("cover", "state", land.look()["pension"] + (", earned so far" if s.get("letter") else ", points"), s.get("points"), "eur" if s.get("letter") else "points")
        for i in p.get("more") or []: add("cover", "m" + i["name"], i["name"] + ", a month", i.get("month"))
        for k, i in learn.slips().items(): add("money", "s" + k, "Payslip %s %s, net pay" % (MON[int(i["of"][5:7]) - 1], i["of"][:4]), i["net"])

    def outlook():
        import future
        add("outlook", "spend", "Your spending in a year", future.look(figures.money(), figures.setting()["keep"]).get("spend"))

    def taxes():
        import tax
        for r in tax.all()["years"]: add("tax", r["y"], "Tax of %s" % r["t"], r["pay"] + r["gains"])
    for f in (worth, invest, loans, cover, taxes, outlook): part(f)
    with ledger.db() as c: return F, c.execute("select coalesce(max(id),0) from payment").fetchone()[0]


def payments(top):
    """the new payments, by month and category"""
    with ledger.db() as c: R = c.execute("select substr(date,1,7), sub, status, count(*), sum(cents) from payment where id>? and status<>? group by 1,2,(status in (?,?))", (top, ledger.OUT, *ledger.WAIT)).fetchall()
    D = {}
    for m, sub, st, n, v in R: x = D.setdefault((m, "Without a category" if not sub or st in ledger.WAIT else "Only moved" if sub == links.MOVED else sub), [0, 0]); x[0] += n; x[1] += v
    if len(D) > 60:  # many months at once: only the categories
        E = {}
        for (m, sub), (n, v) in D.items(): x = E.setdefault(sub, [0, 0]); x[0] += n; x[1] += v
        return [[sub, n, round(v / 100, 2), "payments"] for sub, (n, v) in sorted(E.items(), key=lambda q: -abs(q[1][1]))]
    return [["%s, %s %s" % (sub, MON[int(m[5:7]) - 1], m[:4]), n, round(v / 100, 2), "payments"] for (m, sub), (n, v) in sorted(D.items(), key=lambda q: (-int(q[0][0].replace("-", "")), -abs(q[1][1])))]


def differ(before, now):
    (A, top), (Z, _) = before, now; out = {}; L = payments(top)
    if L: out["money"] = L
    for k, (what, v, unit) in Z.items():
        old = A.get(k)
        if old is None or abs(old[1] - v) > .009: out.setdefault(k[0], []).append([what, old and old[1], v, unit])
    return [[a, out[a]] for a in ORDER if a in out]


def proofs(): return {(c["k"], r[0], str(r[1])): [c["t"], *r] for c in links.checks() for r in c["rows"]}, links.last_pay()


def proved(A, Z): return [v for k, v in Z.items() if v[4] != "waits" and v[2] is not None and v[3] is not None and (A.get(k) or [0] * 5)[4] != v[4]][:40]


def safely(f):
    """this is only a report: it never stops a file"""
    def g(*a):
        try:
            with LOCK: return f(*a)
        except Exception as e: print("What a file changed:", type(e).__name__, flush=True)
    return g


@safely
def begin(): B.clear(); B.update(files=[], before=facts(), links=proofs(), at=time.time())


@safely
def add(name):
    if B and name not in B["files"]: B["files"].append(name)


@safely
def forget(name=None):
    if name is None: B.clear()
    elif B: B["files"] = [n for n in B["files"] if os.path.splitext(n)[0] != os.path.splitext(name)[0]]


@safely
def finish():
    if not B or not B["files"] or time.time() - B["at"] > 1800: return
    now, was = proofs(), B["links"]; B["at"] = time.time()
    store.save(FILE, {"at": time.strftime("%Y-%m-%dT%H:%M"), "files": B["files"], "areas": differ(B["before"], facts()), "proved": proved(was[0], now[0]), "pay": now[1] if now[1] != was[1] else None})


def last():
    try: return store.load(FILE, None)
    except (OSError, ValueError, KeyError): return None
