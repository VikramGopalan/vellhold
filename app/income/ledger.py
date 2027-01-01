"""ledger.py: every payment of Income and Expenses, in the database of Vellhold (store.py).
A plain copy for Numbers or any other program lies beside it: "Income and expenses.csv". It is made new after every change and never read.
bring()     reads the bank statements in the inbox and files each payment (bank.py finds the category). One update does it
state()     what the page "To review" shows: payments that need an answer, and all payments
act()       what the person decides there: a category (income, expense or internal transfer), a split, a note, leave out, undo
publish()   makes the page of Income and Expenses and the plain copy new
rows()      what Net Worth and the summary read
What the bank wrote is kept in the table "payment_original" and is never changed. Amounts are whole cents.
python3 ledger.py            reads the inbox and makes the page new
python3 ledger.py --page     only makes the page new"""
from __future__ import annotations
import csv, datetime as dt, json, os, re, shutil, sqlite3, sys, threading
from collections import Counter, defaultdict
from contextlib import contextmanager
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
import bank, paths, store
LOCK = threading.RLock()
WAIT, OUT = ("Review", "Check"), "Out"  # Out: left out of every figure
MOVE = "Bank Transfer"  # money between own accounts. The page calls it Internal transfer
SCHEMA = """
create table if not exists payment(id integer primary key, date text not null, text text not null, cents integer not null, sub text not null default '', status text not null default 'OK', note text not null default '', partner text not null default '', source text not null default '', imported text not null default '', bank_id text not null default '');
create table if not exists payment_original(bank_id text primary key, date text not null, text text not null, cents integer not null, partner text not null default '', source text not null default '', file text not null default '', imported text not null default '');
create table if not exists category(id integer primary key, cat text not null, sub text not null unique, kind text not null);
create table if not exists category_rule(id integer primary key, pos real not null, text text not null, applies text not null default 'Any', action text not null default 'Categorise', sub text not null default '', note text not null default '');
create table if not exists payment_import(id integer primary key, at text not null, file text, source text, rows integer, new integer, dup integer, skip integer, review integer, checks integer);
create table if not exists payment_change(id integer primary key, at text not null, entry integer not null, what text not null, before text not null, added text not null default '[]', rule integer);
create index if not exists payment_date on payment(date);
"""
COLS = ("id", "date", "text", "cents", "sub", "status", "note", "partner", "source", "imported", "bank_id")


class No(Exception):
    """in words for the person"""


@contextmanager
def db(at=paths):
    """one piece of work: everything in it is kept, or nothing"""
    if not os.path.exists(at.DATABASE):
        if os.path.exists(os.path.join(at.INCOME, "ledger.db")):
            raise No("The payments are not in the database yet.")
        make(at)
    c = sqlite3.connect(at.DATABASE, timeout=20)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def make(at):
    """the empty tables of the payments"""
    os.makedirs(at.DATA, exist_ok=True)
    store.make(at.DATABASE)
    c = sqlite3.connect(at.DATABASE, timeout=20)
    try:
        with c:
            c.executescript(SCHEMA)
    finally:
        c.close()


def cents(v):
    return int(round(float(v) * 100))


# ---------- reading ----------
def rows(at=paths):
    """(day, text, amount, subcategory) of every payment that counts, in the order they were filed"""
    with db(at) as c:
        return [(dt.date.fromisoformat(r[0]), r[1], r[2] / 100, r[3]) for r in c.execute("select date,text,cents,sub from payment where status<>? order by id", (OUT,))]


def kinds(at=paths):
    """subcategory: Income, Expense or Not Reported"""
    with db(at) as c:
        return {r[0]: r[1] for r in c.execute("select sub,kind from category order by id")}


def journal(c):
    """the entries in the words of bank.py"""
    return [{"id": r["id"], "date": dt.date.fromisoformat(r["date"]), "desc": r["text"], "amount": r["cents"] / 100, "sub": r["sub"], "status": r["status"], "note": r["note"], "cpty": r["partner"], "source": r["source"], "import_id": r["bank_id"]} for r in c.execute("select * from payment order by id")]


def cats(c):
    return [tuple(r) for r in c.execute("select cat,sub,kind from category order by id")]


def rules(c):
    return [tuple(r) for r in c.execute("select text,applies,action,sub,note from category_rule order by pos,id")]


def settings(at=paths):
    return {"funds": {}, **store.load(os.path.join(at.INCOME, "settings.json"), {})}


# ---------- bank statements ----------
def due(day, sub, text, at=paths):
    """The instalments of the home loans fall due on the last day of a month, but the bank sometimes books them a few days later.
    They count in the month they belong to: (day, note). The setting month_end names the subcategories. An extra repayment stays on its own day"""
    d = dt.date.fromisoformat(day)
    if d.day > 5 or sub not in settings(at).get("month_end", []):
        return day, ""
    return (d.replace(day=1) - dt.timedelta(days=1)).isoformat(), "booked by the bank on %d %s" % (d.day, d.strftime("%B"))


def usual(t, past):
    """the last earlier entry with the same text and category, for payments that come every month"""
    k = bank.raw_key(t["desc"])
    return next((p for p in sorted(past, key=lambda p: p["date"], reverse=True) if p["sub"] == t["sub"] and p["status"] == "OK" and p["amount"] > 0 and bank.raw_key(p["desc"]) == k and p["date"] < t["date"]), None)


def by_card(t):
    """a payment from the statement of a credit card. It is always spending or a refund, never money moved between own accounts"""
    return (t["source"] or "").startswith("Credit Card")


def finder(J, K, R, card=False):
    return bank.Categoriser([t for t in J if t["status"] == "OK"], [k for k in K if not card or k[2] != "Not Reported"], R)


def no_move(c, r, subs):
    if by_card(r) and r["cents"] < 0 and c.execute("select 1 from category where kind='Not Reported' and sub in (%s)" % ",".join("?" * len(subs)), list(subs)).fetchone():
        raise No("A payment by credit card is spending. Choose what it was for.")


def bring(files=None, at=paths):
    """files the payments of all bank statements and moves the statements away. Returns what happened"""
    if files is None:
        try:
            files = sorted(os.path.join(at.INBOX, n) for n in os.listdir(at.INBOX) if n.lower().endswith(".csv") and not n.startswith("."))
        except OSError:
            files = []
    out = {"files": 0, "new": 0, "review": 0, "bad": []}
    if not files:
        return out
    with LOCK, db(at) as c:
        now, J, K, R = dt.datetime.now().replace(microsecond=0), journal(c), cats(c), rules(c)
        find, shop, seen, done = finder(J, K, R), finder(J, K, R, True), bank.Deduper(J), []
        seen.ids |= {r[0] for r in c.execute("select bank_id from payment_original")}  # also a payment that was taken out or changed is not filed twice
        for r in c.execute("select bank_id,date,cents,source,text || ' ' || partner t,file from payment_original"): seen.said(r["bank_id"], dt.date.fromisoformat(r["date"]), r["cents"], r["source"], r["t"], r["file"])
        for f in files:
            try:
                s = bank.parse_statement(f)
            except bank.Foreign as e:
                out["say"] = str(e); out["bad"].append(os.path.basename(f))
                continue
            except Exception as e:
                print("Bank statement:", type(e).__name__, flush=True)
                out["bad"].append(os.path.basename(f))
                continue
            n = Counter()
            for t in s["rows"]:
                rule = find.rule_for(t)
                if rule and rule[0] == "Skip":
                    n["skip"] += 1
                    continue
                if seen.is_dup(t) or seen.other_way(t):
                    n["dup"] += 1
                    continue
                c.execute("insert or ignore into payment_original values(?,?,?,?,?,?,?,?)", (t["import_id"], t["date"].isoformat(), t["desc"], cents(t["amount"]), t["cpty"], t["source"], t["file"], now.isoformat()))
                t["sub"], t["status"], t["note"] = (shop if by_card(t) else find).categorise(t)
                if t["status"] == "Check" and t["amount"] > 0:
                    p = usual(t, J)
                    if p and abs(p["amount"] - t["amount"]) < .005:  # the same salary as last time: nothing to split
                        t["status"], t["note"] = "OK", ""
                parts = [t]
                for p in parts:
                    day, late = due(p["date"].isoformat(), p["sub"], p["desc"], at)
                    if late and p["status"] == "OK":
                        p["note"] = late
                    c.execute("insert into payment(date,text,cents,sub,status,note,partner,source,imported,bank_id) values(?,?,?,?,?,?,?,?,?,?)", (day, p["desc"], cents(p["amount"]), p["sub"], p["status"], p["note"], p["cpty"], p["source"], now.date().isoformat(), p["import_id"]))
                    seen.ids.add(p["import_id"])
                    n["new"] += 1
                    n[p["status"]] += 1
            c.execute("insert into payment_import(at,file,source,rows,new,dup,skip,review,checks) values(?,?,?,?,?,?,?,?,?)", (now.isoformat(" "), os.path.basename(f), s["source"] + (" · " + s["account"] if s["account"] else ""), len(s["rows"]), n["new"], n["dup"], n["skip"], n["Review"], n["Check"]))
            out["files"] += 1
            out["new"] += n["new"]
            out["review"] += n["Review"] + n["Check"]
            done.append(f)
    for f in done:  # only when everything is safely kept
        d = os.path.join(at.INCOME, "imported", now.strftime("%Y-%m"))
        os.makedirs(d, exist_ok=True)
        to = os.path.join(d, os.path.basename(f))
        shutil.move(f, to if not os.path.exists(to) else os.path.join(d, now.strftime("%Y%m%d-%H%M%S ") + os.path.basename(f)))
    return out


# ---------- the page "To review" ----------
def who(t):
    """a short name for a payment"""
    raw = re.sub(r"\s+", " ", t["cpty"] or t["desc"]).strip()
    raw = re.sub(r"^\d{5,}[\W_]*(?=.*[^\W\d_]{3})", "", raw)  # a long number in front says nothing
    s = re.split(r"//|\d{3,}", raw)[0].strip(" .,;:/-+") or raw
    s = s[:60]
    return s.title() if s.isupper() and len(s) > 4 else s


def key(t):
    """(where, text) by which the same shop or partner is known again, or None"""
    raw = re.sub(r"\s+", " ", t["cpty"]).strip()
    if len(raw) > 3:
        return "Counterparty", raw
    s = re.split(r"//|\d{3,}", re.sub(r"^\W*\d{5,}[\W_]*(?=.*[^\W\d_]{3})", "", re.sub(r"\s+", " ", t["desc"])))[0].strip(" .,;:/-+")
    return ("Description", s) if len(s) > 3 else None


FIRM = re.compile(r"\b(PRIVATE|PVT|LIMITED|LTD|LLP|GMBH|AG|SE|INC|KG|MR|MRS|MS|SHRI|SMT)\b")


def gang(text, partner):
    """payments with the same answer belong together: the name without numbers, spaces and the form of the firm. "" if there is no name"""
    s = re.sub(r"[\W\d_]+", " ", bank.raw_key(who({"desc": text, "cpty": partner})))
    s = (FIRM.sub(" ", s) if len(FIRM.sub(" ", s).strip()) > 2 else s).replace(" ", "")
    return s if len(s) > 2 else ""


def ideas(t, find, often):
    """up to four likely subcategories, the best first. The internal transfer comes on top of them in the page"""
    out = [t["sub"]] if t["sub"] else []
    g = find._history_guess(t)
    if g:
        out.append(g[0])
    q = set(bank.norm_tokens(t["desc"])) | set(bank.norm_tokens(t["cpty"]))
    score = Counter()
    for i in {i for x in q for i in find.inv.get(x, ())}:
        toks, sub, _ = find.docs[i]
        if find._ok_sign(sub, t["amount"]):
            score[sub] = max(score[sub], sum(find.idf.get(x, 0) for x in q & toks))
    out += [s for s, v in score.most_common(4) if v > 3]
    out += ["Salary", "Bonus", "Refunds or Adjustments"] if t["amount"] > 0 else often
    seen = []
    for s in out:
        if s in find.type_of and s not in seen and s != MOVE:
            seen.append(s)
    return seen[:4]


def state(at=paths):
    with LOCK, db(at) as c:
        J, K, R = journal(c), cats(c), rules(c)
        find, shop = finder(J, K, R), finder(J, K, R, True)
        shops = defaultdict(set)  # what is paid in many different places is a better guess than an instalment
        for t in [t for t in J if t["amount"] < 0 and t["status"] == "OK" and find.type_of.get(t["sub"]) == "Expense"][-600:]:
            shops[t["sub"]].add(who(t))
        often, wait = sorted(shops, key=lambda x: -len(shops[x]))[:3], []
        turned = {}  # payment: how many payments come back when its newest decision is taken back
        for h in c.execute("select before from payment_change order by id"):
            B = [b["id"] for b in json.loads(h[0])]
            turned.update(dict.fromkeys(B, len(B)))
        did = c.execute("select max(id) from payment_change").fetchone()[0]
        line = lambda t: [t["id"], t["date"].isoformat(), who(t), t["desc"], cents(t["amount"]), t["sub"], t["status"], "" if t["status"] in WAIT else t["note"], t["cpty"], turned.get(t["id"], 0), int(by_card(t) and t["amount"] < 0)]
        for t in J:
            if t["status"] not in WAIT:
                continue
            x, parts = {"row": line(t), "ideas": ideas(t, shop if by_card(t) else find, often)}, None
            p = usual(t, J) if t["amount"] > 0 and t["sub"] else None
            if p and cents(t["amount"]) > cents(p["amount"]):  # more than the usual salary: the rest is most likely the bonus
                parts = [[t["sub"], cents(p["amount"])], ["Bonus", cents(t["amount"]) - cents(p["amount"])]]
            rule = find.rule_for(t)
            x["g"] = gang(t["desc"], t["cpty"])
            x["parts"], x["always"] = parts, bool(key(t)) and not (rule and rule[0] == "Review")
            wait.append(x)
        a = c.execute("select at from payment_import order by id desc limit 1").fetchone()
        s = c.execute("select sum(new),sum(review)+sum(checks) from payment_import where at=?", (a[0],)).fetchone() if a else (0, 0)
        return {"cats": [[k, sub, kind] for k, sub, kind in K], "move": MOVE, "did": did, "wait": sorted(wait, key=lambda x: x["row"][1]), "all": [line(t) for t in sorted(J, key=lambda t: (t["date"], t["id"]), reverse=True)], "last": {"new": s[0] or 0, "asked": s[1] or 0, "at": (a[0] if a else "")[:10]}}


def one(c, i):
    r = c.execute("select * from payment where id=?", (int(i),)).fetchone()
    if not r:
        raise No("This payment is not there any more. Load the page again.")
    return dict(r)


def put(c, r):
    c.execute("insert or replace into payment(%s) values(%s)" % (",".join(COLS), ",".join("?" * len(COLS))), [r[k] for k in COLS])


def act(j, at=paths):
    """one decision. Everything can be undone"""
    with LOCK, db(at) as c:
        do = j.get("do")
        if do == "many":
            return many(c, j, at)
        if do == "undo" and j.get("change"):
            return undo(c, 0, int(j["change"]))
        r = one(c, j.get("id") or 0)
        have = {s for _, s, _ in cats(c)}
        if do == "undo":
            undo(c, r["id"])
            return
        before, added, rule, own = [dict(r)], [], None, "" if r["status"] in WAIT else r["note"]
        if do == "set":
            if j.get("sub") not in have:
                raise No("This category does not exist.")
            no_move(c, r, [j["sub"]])
            day, late = due(r["date"], j["sub"], r["text"], at)
            r.update(sub=j["sub"], status="OK", note=own or late, date=day)
            put(c, r)
            if j.get("always"):
                rule = always(c, [r], before)
        elif do == "always":
            if r["status"] != "OK":
                raise No("Choose a category first.")
            rule = always(c, [r], before)
        elif do == "split":
            parts = [(str(s), int(v)) for s, v in j.get("parts") or []]
            if not 2 <= len(parts) <= 8 or any(v <= 0 or s not in have for s, v in parts):
                raise No("Each part needs a category and an amount.")
            if sum(v for _, v in parts) != abs(r["cents"]):
                raise No("The parts do not add up to the payment.")
            no_move(c, r, [s for s, _ in parts])
            sign, whole, first = 1 if r["cents"] > 0 else -1, abs(r["cents"]) / 100, r["bank_id"] or "e%d" % r["id"]
            note = lambda i: (own + " · " if own else "") + "part %d of %d, together %s" % (i, len(parts), format(whole, ",.2f"))
            used = {x[0] for x in c.execute("select bank_id from payment")}
            r.update(sub=parts[0][0], cents=sign * parts[0][1], status="OK", note=note(1))
            put(c, r)
            k = 2
            for i, (s, v) in enumerate(parts[1:], 2):
                while "%s-%d" % (first, k) in used:
                    k += 1
                used.add("%s-%d" % (first, k))
                added.append(c.execute("insert into payment(date,text,cents,sub,status,note,partner,source,imported,bank_id) values(?,?,?,?,?,?,?,?,?,?)", (r["date"], r["text"], sign * v, s, "OK", note(i), r["partner"], r["source"], r["imported"], "%s-%d" % (first, k))).lastrowid)
        elif do == "note":
            if r["status"] in WAIT:
                raise No("Choose a category first, then write the note.")
            r["note"] = str(j.get("note") or "").strip()[:300]
            put(c, r)
        elif do == "out":
            r.update(status=OUT, note=own)
            put(c, r)
        else:
            raise No("This is not possible here.")
        c.execute("insert into payment_change(at,entry,what,before,added,rule) values(?,?,?,?,?,?)", (dt.datetime.now().isoformat(timespec="seconds"), r["id"], do, json.dumps(before, ensure_ascii=False), json.dumps(added), json.dumps(rule) if rule else None))


def many(c, j, at=paths):
    """one decision for several payments: a category, or left out. One undo takes all of it back"""
    ids, sub = list(dict.fromkeys(int(i) for i in j.get("ids") or []))[:20000], j.get("sub")
    L = [dict(r) for r in map(lambda i: c.execute("select * from payment where id=?", (i,)).fetchone(), ids) if r]
    if not L:
        raise No("Select at least one payment.")
    if not j.get("out"):
        kind = c.execute("select kind from category where sub=?", (sub,)).fetchone()
        if not kind:
            raise No("This category does not exist.")
        if kind[0] == "Not Reported":
            L = [r for r in L if not (by_card(r) and r["cents"] < 0)]
            if not L:
                raise No("A payment by credit card is spending. Choose what it was for.")
    before = [dict(r) for r in L]
    for r in L:
        own = "" if r["status"] in WAIT else r["note"]
        if j.get("out"):
            r.update(status=OUT, note=own)
        else:
            day, late = due(r["date"], sub, r["text"], at)
            r.update(sub=sub, status="OK", note=own or late, date=day)
        put(c, r)
    rule = always(c, L, before) if j.get("always") and not j.get("out") else None
    c.execute("insert into payment_change(at,entry,what,before,added,rule) values(?,?,?,?,?,?)", (dt.datetime.now().isoformat(timespec="seconds"), L[0]["id"], "many", json.dumps(before, ensure_ascii=False), "[]", json.dumps(rule) if rule else None))


def always(c, L, before):
    """rules from this decision, one for every name in it. Other waiting payments of the same names follow it at once. Returns the numbers of the rules"""
    made, names = {}, {(gang(r["text"], r["partner"]), r["cents"] > 0) for r in L}
    for r in L:
        k = key({"desc": r["text"], "cpty": r["partner"]})
        if k and (k, r["sub"]) not in made:
            made[k, r["sub"]] = c.execute("insert into category_rule(pos,text,applies,action,sub,note) values(?,?,?,?,?,?)", (place(c, k[1]), k[1], k[0], "Categorise", r["sub"], "")).lastrowid
    subs = {(gang(r["text"], r["partner"]), r["cents"] > 0): r["sub"] for r in L}
    move = {r[0] for r in c.execute("select sub from category where kind='Not Reported'")}
    had = {b["id"] for b in before}
    for x in [dict(x) for x in c.execute("select * from payment where status in (?,?)", WAIT)]:
        g = (gang(x["text"], x["partner"]), x["cents"] > 0)
        if g[0] and g in names and x["id"] not in had and not (subs[g] in move and by_card(x)):
            before.append(dict(x))
            day, late = due(x["date"], subs[g], x["text"])
            x.update(sub=subs[g], status="OK", note=late, date=day)
            put(c, x)
    return list(made.values())


def place(c, text):
    """the newest rule is asked first, but a longer name that contains this one stays before it"""
    t, P = bank.raw_key(text), [(r["pos"], bank.raw_key(r["text"]), r["action"]) for r in c.execute("select pos,text,action from category_rule order by pos,id")]
    skip, rest = [p for p, _, a in P if a == "Skip"], [p for p, _, a in P if a != "Skip"]
    top = min(rest) if rest else 1
    first = top - .001 if not skip or not rest or top > max(skip) else max(skip) + .001
    longer = [p for p, x, a in P if a == "Categorise" and t in x and t != x]
    if not longer or any(x == t for _, x, _ in P):
        return first
    after = [p for p in rest if p > max(longer)]
    return max(first, (max(longer) + min(after)) / 2 if after else max(longer) + 1)


# ---------- the rules the person can see and change ----------
WHERE, ACTIONS = ("Any", "Description", "Counterparty"), ("Categorise", "Review", "Skip")


def hits(c, r):
    """the payments a rule fits, the newest first"""
    own = bank.Categoriser([], [], [(r["text"], r["applies"], r["action"], r["sub"], r["note"])])
    return [x for x in map(dict, c.execute("select * from payment order by date desc, id desc")) if own.rule_for({"desc": x["text"], "cpty": x["partner"]})]


def rule_list(at=paths):
    """every rule in the order they are asked, and how many payments it fits"""
    with db(at) as c:
        pay = [(bank.raw_key(a), bank.raw_key(b)) for a, b in c.execute("select text, partner from payment")]
        def fits(r):
            t, w = bank.raw_key(r["text"]), (r["applies"] or "Any").lower()
            return sum(1 for a, b in pay if w in ("any", "description") and t in a or w in ("any", "counterparty") and t in b)
        return [{**dict(r), "fits": fits(r)} for r in c.execute("select id,text,applies,action,sub,note from category_rule order by pos,id").fetchall()]


def rule_check(c, j):
    r = {"text": " ".join(str(j.get("text") or "").split()), "applies": j.get("applies") or "Any", "action": j.get("action") or "Categorise", "sub": str(j.get("sub") or ""), "note": str(j.get("note") or "").strip()[:300]}
    if len(r["text"]) < 3:
        raise No("Write at least three letters of the text on the statement.")
    if r["applies"] not in WHERE or r["action"] not in ACTIONS:
        raise No("This is not possible here.")
    if r["action"] == "Categorise" and not r["sub"]:
        raise No("Choose a category.")
    if r["sub"] and not c.execute("select 1 from category where sub=?", (r["sub"],)).fetchone():
        raise No("This category does not exist.")
    return r


def rule_try(j, at=paths):
    """what a rule would do, before it is kept: the payments it fits and how many of them are filed somewhere else today"""
    with db(at) as c:
        r = rule_check(c, j); x = hits(c, r)
        return {"fits": len(x), "other": sum(1 for p in x if r["action"] == "Categorise" and p["sub"] != r["sub"]), "last": [{"date": p["date"], "text": p["text"], "amount": p["cents"] / 100, "sub": p["sub"]} for p in x[:5]]}


def rule_save(j, at=paths):
    """a new rule, or a changed one (with id). It counts for payments that come from now on: what is filed stays where it is"""
    with LOCK, db(at) as c:
        r = rule_check(c, j)
        if j.get("id"):
            if not c.execute("update category_rule set text=?,applies=?,action=?,sub=?,note=? where id=?", (r["text"], r["applies"], r["action"], r["sub"], r["note"], j["id"])).rowcount:
                raise No("This rule does not exist any more.")
            return j["id"]
        first = c.execute("select min(pos) from category_rule").fetchone()[0]  # the newest rule is asked first
        return c.execute("insert into category_rule(pos,text,applies,action,sub,note) values(?,?,?,?,?,?)", ((1 if first is None else first) - .001, r["text"], r["applies"], r["action"], r["sub"], r["note"])).lastrowid


def rule_delete(i, at=paths):
    with LOCK, db(at) as c:
        if not c.execute("delete from category_rule where id=?", (i,)).rowcount:
            raise No("This rule does not exist any more.")


def undo(c, i, change=None):
    """takes back the newest decision this payment was part of, with everything that decision did"""
    later = set()
    for h in c.execute("select * from payment_change order by id desc").fetchall():
        B = json.loads(h["before"])
        if h["id"] == change if change else i in {b["id"] for b in B}:
            break
        later |= {b["id"] for b in B}
    else:
        raise No("There is nothing to undo.")
    there = {r[0] for r in c.execute("select id from payment")}
    for x in json.loads(h["added"]):
        c.execute("delete from payment where id=?", (x,))
        c.execute("delete from payment_change where entry=? and what<>'many'", (x,))
    for b in B:
        if b["id"] in there and b["id"] not in later:
            put(c, b)
    for r in json.loads(str(h["rule"])) if str(h["rule"]).startswith("[") else [h["rule"]]:
        c.execute("delete from category_rule where id=?", (r,))
    c.execute("delete from payment_change where id=?", (h["id"],))


# ---------- the finished page and the plain copy ----------
def swap(p, text):
    with open(p + ".tmp", "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(p + ".tmp", p)


def review(at=paths):
    """the page "To review". It asks for the payments itself, so it holds no figures"""
    R = lambda *p: open(os.path.join(at.WEB, *p), encoding="utf-8").read()
    sys.path.insert(1, os.path.join(at.APP, "shared"))
    return R("income", "review.html").replace("/*CSS*/", R("shared", "fonts.css") + R("shared", "theme.css")).replace("/*ONE*/", R("shared", "cards", "one.js") + "\n" + R("shared", "cards", "soft-white.js"))
