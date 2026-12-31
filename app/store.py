"""store.py: the one database of Vellhold, data/vellhold.db (SQLite, only on this Mac).
Every kind of data has one table: payments, trades, transfers, prices, exchange rates, accounts, balances, holdings, settings (also the loans and the plan for them).
No table belongs to a dashboard, and no name in here belongs to one person, one bank or one broker. The column "book" says whose list a row is part of.
The programs ask by the place of a list, as if it were a file of its own:
  load(path)          the list or document. Missing: the default, or FileNotFoundError
  save(path, doc)     all of it or nothing
  exists(path)  when(path)  text(path)
BOOKS says which places are in the database and which part of each goes into which table. What fits no table (texts, calculated results) stays together in "document".
Every save is read back in memory and compared before it is kept. A place that is not in BOOKS stays a normal file: bank statements, PDFs, pictures, reviews, and public downloads that can be fetched again.
python3 store.py --export <folder>   writes everything as single files"""
from __future__ import annotations
import copy as _copy, csv, json, os, shutil, sqlite3, sys, time
from contextlib import contextmanager

NAME = "vellhold.db"
VERSION = 1
TABLES = {  # besides book, part, pos and extra. Columns have no type, so 5 stays 5 and 5.0 stays 5.0
    "trade": "day side instrument name units price amount currency account ref source",
    "transfer": "ref sent received amount_out currency_out amount_in currency_in rate via note verified",
    "price": "instrument day value currency",
    "rate": "base quote day value",
    "account": "ref name kind country category class currency freedom liquidity institution closed",
    "month": "month rate expenses expenses_abroad note",
    "balance": "account month amount",
    "holding": "ref account name symbol type units cost value day since note automatic",
    "setting": "name value",
}
KEEP = ("payment", "payment_original", "category", "category_rule", "payment_import", "payment_change")  # made by income/ledger.py


class Part:
    """one part of a document that lies in a table.
    path: the way to it. "*" goes through all names of a dict, "*x" through a list whose items are known by their field x; wild gives the columns for them
    shape: rows (a list of dicts), lists (a list of lists), map (name: value)
    cols: rows {field: column}, lists [column, ...], map (column of the name, column of the value)
    fixed: columns with the same value in every row; form: how a number is written in a CSV file; yes: fields that are true or false"""

    def __init__(self, table, path, shape, cols, wild=(), fixed=None, form=None, yes=(), part=""):
        self.table, self.path, self.shape, self.wild, self.fixed, self.form, self.yes = table, tuple(path), shape, tuple(wild), fixed or {}, form or {}, set(yes)
        self.cols = cols
        self.part = part or ".".join(x for x in path if not x.startswith("*"))
        self.names = TABLES[table].split()

    def places(self, doc):
        """(names of the wild steps, the thing that holds the part, its key)"""
        def go(o, path, wild):
            step, rest = path[0], path[1:]
            if step.startswith("*"):
                items = [(k, o, k) for k in o] if step == "*" and isinstance(o, dict) else [(x.get(step[1:]), o, i) for i, x in enumerate(o)] if isinstance(o, list) else []
            else:
                items = [(None, o, step)] if isinstance(o, dict) and step in o else []
            for k, holder, key in items:
                w = wild + ((k,) if step.startswith("*") else ())
                if rest:
                    yield from go(holder[key], rest, w)
                else:
                    yield w, holder, key
        yield from go(doc, self.path, ())

    def out(self, doc):
        """takes the part out of doc and gives the rows"""
        rows, pos = [], 0
        for w, holder, key in list(self.places(doc)):
            o = holder[key]
            if not isinstance(o, dict if self.shape == "map" else list):
                continue
            if self.shape == "rows" and not all(isinstance(x, dict) for x in o) or self.shape == "lists" and not all(isinstance(x, list) and len(x) <= len(self.cols) and all(simple(v) and v is not None for v in x) for x in o) or self.shape == "map" and not all(simple(v) for v in o.values()):
                continue
            for x in o.items() if self.shape == "map" else o:
                r, extra = {**self.fixed, **dict(zip(self.wild, w))}, {}
                if self.shape == "map":
                    r[self.cols[0]], r[self.cols[1]] = x
                elif self.shape == "lists":
                    r.update(zip(self.cols, x))
                else:
                    for k, v in x.items():
                        c = self.cols.get(k)
                        if c and k in self.yes and isinstance(v, bool):
                            r[c] = int(v)
                        elif c and k in self.form and number(v, self.form[k]) is not None:
                            r[c] = number(v, self.form[k])
                        elif c and k not in self.yes and k not in self.form and v is not None and simple(v):
                            r[c] = v
                        else:
                            extra[k] = v
                rows.append((self.part, pos, json.dumps(extra, ensure_ascii=False) if extra else None, *(r.get(n) for n in self.names)))
                pos += 1
            holder[key] = 0  # its place stays marked
        return rows

    def back(self, doc, rows):
        """puts the rows into doc again"""
        by = {}
        for r in rows:
            v = dict(zip(self.names, r[1:]))
            by.setdefault(tuple(v[c] for c in self.wild), []).append((json.loads(r[0]) if r[0] else {}, v))
        for w, holder, key in list(self.places(doc)):
            if holder[key] != 0 or isinstance(holder[key], bool):
                continue
            mine = by.get(w, [])
            if self.shape == "map":
                holder[key] = {v[self.cols[0]]: v[self.cols[1]] for _, v in mine}
            elif self.shape == "lists":
                holder[key] = [[v[c] for c in self.cols if v[c] is not None] for _, v in mine]
            else:
                holder[key] = [{**{k: (bool(v[c]) if k in self.yes else self.form[k] % v[c] if k in self.form else v[c]) for k, c in self.cols.items() if v[c] is not None}, **extra} for extra, v in mine]


def simple(v):
    return v is None or isinstance(v, (str, int, float)) and not isinstance(v, bool)


def number(v, form):
    try:
        x = float(v)
        return x if form % x == v else None
    except (TypeError, ValueError):
        return None


# ---------- which list lies where ----------
def _same(*names):
    return {n: n for n in names}


EUR = {"currency": "EUR"}
CSV = {}
FUND = []
BOOKS = {
    "networth/networth.json": [Part("balance", ["months", "*m", "bal"], "map", ("account", "amount"), wild=["month"], part="balance"), Part("balance", ["months", "*m", "flow"], "map", ("account", "amount"), wild=["month"], part="added"),
                               Part("balance", ["months", "*m", "inc"], "map", ("account", "amount"), wild=["month"], part="income"), Part("month", ["months"], "rows", {"m": "month", "fx": "rate", "note": "note"}),
                               Part("account", ["accounts"], "rows", {"id": "ref", "name": "name", "kind": "kind", "country": "country", "category": "category", "cls": "class", "ccy": "currency", "institution": "institution"}),
                               Part("holding", ["holdings"], "rows", {"id": "ref", "auto": "automatic", "acct": "account", "name": "name", "symbol": "symbol", "units": "units", "cost": "cost", "value": "value", "asOf": "day"}, yes=["auto"])],
    "networth/config.json": "settings", "networth/usd.json": [], "income/settings.json": "settings", "settings/groups.json": [], "settings/bank_columns.json": [],
    "prices/broker.json": [Part("price", ["*"], "map", ("day", "value"), wild=["instrument"], fixed=EUR)],
    "broker/instruments.json": [], "broker/DATA.json": [],
    "broker/core/ledger.json": [Part("trade", ["lots", "*"], "lists", ["day", "units", "amount", "source"], wild=["instrument"], fixed={"side": "buy", **EUR}), Part("trade", ["sells", "*"], "lists", ["day", "units", "amount"], wild=["instrument"], fixed={"side": "sell", **EUR}), Part("trade", ["divs", "*"], "lists", ["day", "amount"], wild=["instrument"], fixed={"side": "dividend", **EUR})],
    "broker/core/bench.json": [Part("price", ["*", "daily"], "lists", ["day", "value"], wild=["instrument"], fixed=EUR)],
}
WRAP = set()  # documents that are a part themselves


def book(name):
    """the parts of a place, or None"""
    return BOOKS.get(name)


def _columns(name):
    return CSV.get(name, FUND)


def split(name, doc):
    """(what stays in the document, [(table, rows)])"""
    parts, doc = book(name), _copy.deepcopy(doc)
    if parts == "settings":
        return {"values": list(doc)}, [("setting", [("", i, None, k, json.dumps(v, ensure_ascii=False)) for i, (k, v) in enumerate(doc.items())])]
    if name.endswith(".csv"):
        doc = {"rows": doc}
    elif name in WRAP:
        doc = {"values": doc}
    rows = [(p.table, p.out(doc)) for p in parts]
    return doc, rows


def join(name, doc, get):
    """the document again. get(table, part): its rows as (extra, columns ...)"""
    parts = book(name)
    if parts == "settings":
        return {r[1]: json.loads(r[2]) for r in get("setting", "")}
    for p in reversed(parts):
        p.back(doc, get(p.table, p.part))
    if name.endswith(".csv"):
        n = _columns(name)
        return [{**{k: r[k] for k in n if k in r}, **{k: v for k, v in r.items() if k not in n}} for r in doc["rows"]]
    return doc["values"] if name in WRAP else doc


# ---------- the file ----------
def where(path):
    """(database, name) of a place that is kept in the database, else (None, None)"""
    p = os.path.abspath(path)
    mark = os.sep + "data" + os.sep
    i = p.rfind(mark)
    if i < 0:
        return None, None
    name = p[i + len(mark):].replace(os.sep, "/")
    d = os.path.join(p[:i], "data", NAME)
    return (d, name) if book(name) is not None and os.path.exists(d) else (None, None)


def make(file):
    """the empty tables. Does nothing to what is there"""
    new = not os.path.exists(file)
    c = sqlite3.connect(file, timeout=20)
    try:
        with c:
            c.execute("create table if not exists document(name text primary key, body text not null, whole integer not null default 0, at real not null)")
            for t, cols in TABLES.items():
                c.execute("create table if not exists %s(id integer primary key, book text not null, part text not null, pos integer not null, extra text, %s)" % (t, ", ".join('"%s"' % x for x in cols.split())))
                c.execute("create index if not exists %s_book on %s(book, part, pos)" % (t, t))
            c.execute("pragma user_version=%d" % VERSION)
    finally:
        c.close()
    if new:
        os.chmod(file, 0o600)


@contextmanager
def _open(file, write=False):
    c = sqlite3.connect(file, timeout=30, isolation_level=None)
    try:
        c.execute("begin immediate" if write else "begin")
        yield c
        c.execute("commit")
    except BaseException:
        if c.in_transaction:
            c.execute("rollback")
        raise
    finally:
        c.close()


def _norm(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True)


def _get(c, name):
    r = c.execute("select body, whole from document where name=?", (name,)).fetchone()
    if not r:
        return None
    doc = json.loads(r[0])
    if r[1]:
        return doc
    return join(name, doc, lambda t, part: c.execute("select extra, %s from %s where book=? and part=? order by pos" % (", ".join('"%s"' % x for x in TABLES[t].split()), t), (name, part)).fetchall())


def _put(c, name, doc):
    rest, rows = split(name, doc)
    by = {(t, r[0][0]): [x[2:] for x in r] for t, r in rows if r}
    good = _norm(join(name, json.loads(json.dumps(rest)), lambda t, part: by.get((t, part), []))) == _norm(doc)
    for t in TABLES:
        c.execute("delete from %s where book=?" % t, (name,))
    if good:
        for t, r in rows:
            n = 4 + len(TABLES[t].split())
            c.executemany("insert into %s(book, part, pos, extra, %s) values(%s)" % (t, ", ".join('"%s"' % x for x in TABLES[t].split()), ",".join("?" * n)), [(name, *x) for x in r])
    else:  # a form nobody knows yet: kept in one piece, nothing is lost
        print("Database: %s has a new form and is kept in one piece." % name, flush=True)
    c.execute("insert or replace into document(name, body, whole, at) values(?,?,?,?)", (name, json.dumps(rest if good else doc, ensure_ascii=False), int(not good), time.time()))
    return good


NONE = object()


def load(path, default=NONE):
    d, name = where(path)
    if d:
        with _open(d) as c:
            o = _get(c, name)
        if o is not None:
            return o
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return [dict(r) for r in csv.DictReader(f)] if path.endswith(".csv") else json.load(f)
    if default is NONE:
        raise FileNotFoundError(path)
    return default


def save(path, doc):
    d, name = where(path)
    if d:
        with _open(d, True) as c:
            _put(c, name, doc)
        return
    write(path, doc)


def write(path, doc):
    """a normal file"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
        if path.endswith(".csv"):
            n = CSV.get("/".join(os.path.abspath(path).split(os.sep)[-2:]), FUND if not doc or "Folio Number" in doc[0] else list(doc[0]))
            w = csv.DictWriter(f, fieldnames=n)
            w.writeheader()
            w.writerows(doc)
        else:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def when(path):
    """the time of the last save, 0 when it is missing"""
    d, name = where(path)
    if d:
        with _open(d) as c:
            r = c.execute("select at from document where name=?", (name,)).fetchone()
        if r:
            return r[0]
    return os.path.getmtime(path) if os.path.exists(path) else 0


def exists(path):
    return when(path) > 0


def text(path):
    return json.dumps(load(path), ensure_ascii=False, separators=(",", ":"))


def plain(path):
    """a list as the text of a CSV file, for a download"""
    import io
    f = io.StringIO()
    _, name = where(path)
    w = csv.DictWriter(f, fieldnames=_columns(name or "/".join(path.split(os.sep)[-2:])))
    w.writeheader()
    w.writerows(load(path))
    return f.getvalue()


def copy(root, to, only):
    """a second database with nothing but the places that begin with only, for work in a copy"""
    a, b = (os.path.join(x, "data", NAME) for x in (root, to))
    if not os.path.exists(a):
        return
    os.makedirs(os.path.dirname(b), exist_ok=True)
    make(b)
    with _open(a) as x, _open(b, True) as y:
        for n, in x.execute("select name from document").fetchall():
            if n.startswith(only):
                _put(y, n, _get(x, n))


def snapshot(a, b):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    x, y = sqlite3.connect(a, timeout=30), sqlite3.connect(b)
    try:
        x.backup(y)
        if y.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise ValueError("The copy of the database is not complete.")
    finally:
        x.close()
        y.close()
    os.chmod(b, 0o600)


# ---------- everything as single files ----------
def export(root, to):
    """everything as single files again"""
    with _open(os.path.join(root, "data", NAME)) as c:
        for n, in c.execute("select name from document order by name").fetchall():
            write(os.path.join(to, *n.split("/")), _get(c, n))


if __name__ == "__main__":
    if "--export" in sys.argv:
        export(os.environ.get("VELLHOLD_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))), sys.argv[sys.argv.index("--export") + 1])
        print("Written.")
