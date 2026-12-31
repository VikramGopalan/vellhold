"""broker_csv.py: the list of trades of a broker as a CSV file. Any list with a day, units, an amount or a price, and an ISIN or a name fits, English or German.
In India many lists have no ISIN: Kuvera, Upstox, Angel One, Dhan, Fyers. There the fund or share is found by its name (connectors/india.py, named)"""
import datetime as dt, os, re
import paths, store
from .common import num, pdate
NAME, GIVES, HOW, FOR = "Broker, list of trades", "trades", "file", "net"
_line = lambda h: "isin" in h and re.search(r"shares|quantity|anzahl|st\u00fcck|stueck|units|nominal|qty", h) and re.search(r"date|datum|buchungstag|time|tag", h)


def knows(f):
    """the table may begin a few lines below the top"""
    if not f.csv: return False
    from .common import read_csv_any
    try: rows = read_csv_any(f.path)[:60]
    except Exception: return False
    return _head(rows) is not None


FIELDS = {
    "date": ["date", "tradedate", "transactiondate", "txndate", "executiondateandtime", "orderdate", "orderexecutiontime", "tradedateandtime", "datetime", "purchasedate", "navdate", "datum", "buchungstag", "ausführungsdatum", "executiondate", "time"],
    "isin": ["isin", "isinno", "isincode"],
    "name": ["description", "stockname", "schemename", "nameofthefund", "nameofthescheme", "fundname", "scheme", "fund", "companyname", "company", "scripname", "symbol", "tradingsymbol", "symbolname", "scrip/contract", "scrip", "script", "instrument", "instrumentname", "name", "beschreibung", "wertpapier", "titel", "securityname", "security", "stock"],
    "sym": ["symbol", "tradingsymbol", "symbolname", "scrip/contract", "scrip"],
    "qty": ["shares", "qty", "tradedqty", "tradedquantity", "filledquantity", "allottedunits", "quantity", "anzahl", "stück", "stueck", "units", "noofunits", "nominal"],
    "amount": ["amount", "amountinr", "amountrs", "amount₹", "tradevalue", "netamount", "totalvalue", "turnover", "transactionamount", "investedamount", "betrag", "gesamtbetrag", "total", "value"],
    "type": ["type", "tradetype", "buy/sell", "buysell", "side", "action", "ordertype2", "typ", "transaktionstyp", "art", "transactiontype", "txntype", "transaction", "order"],
    "status": ["status", "orderstatus"],
    "price": ["price", "tradeprice", "tradedprice", "avgprice", "averageprice", "averagetradedprice", "nav", "navinr", "navrs", "nav₹", "allottednav", "purchasenav", "priceinr", "pricers", "kurs", "ausführungskurs", "preis", "executionprice"],
    "fee": ["fee", "gebühr", "gebuehr", "fees"],
    "ref": ["reference", "referenz", "id", "transactionid"],
    "folio": ["folionumber", "foliono", "folio"],
    "now": ["currentnav", "currentprice", "latestnav"],
    "segment": ["segment", "instrumenttype"], "expiry": ["expiry", "expirydate"],
    "inq": ["buyqty", "buyquantity"], "inv": ["buyvalue", "buyamount"], "outq": ["sellqty", "sellquantity"], "outv": ["sellvalue", "sellamount"],  # a purchase and a sale in columns of their own
    "inp": ["buyprice"], "outp": ["sellprice"],
}


OWN = os.path.join(paths.DATA, "settings", "broker_columns.json")  # columns the person has explained


def teach(what, column):
    if what not in FIELDS: raise ValueError("unknown column")
    t = store.load(OWN, {}); store.save(OWN, {**t, what: [_plain(column)]})


_plain = lambda x: re.sub(r"[\s_.()&-]", "", str(x).lower())


def _col(header, names):
    h = [_plain(x) for x in header]
    for n in map(_plain, names):
        if n in h: return h.index(n)
    return None


def _cols(header):
    own = store.load(OWN, {}); return {k: _col(header, own.get(k, []) + v) for k, v in FIELDS.items()}


def _head(rows):
    """(number of the line with the headings, the columns), or None. Without an ISIN there must be a name and what was paid"""
    for i, r in enumerate(rows[:60]):
        if sum(bool(x.strip()) for x in r) < 3: continue
        c = _cols(r); has = lambda *K: any(c[k] is not None for k in K)
        if has("date") and has("qty", "inq") and (has("isin") or has("name") and has("amount", "price", "inv", "inp")): return i, c
        if has("date") and has("isin", "name") and has("qty", "amount") and (has("isin", "folio") or re.search(r"\bnav\b|scheme|\bfund", " ".join(r).lower())): return i, c  # units or amount are missing: the price of the day tells them
    return None


SELL = r"sell|verkauf|redeem|redempt|switch ?out|stp ?out|withdraw|\bswp\b"
BUY = r"buy|kauf|savings|spar|reinvest|purchase|\bsip\b|systematic inv|invest|switch ?in|stp ?in"
FUTURE = r"\d(ce|pe)$|\bfut$|\d{2}[a-z]{3}fut"  # options and futures are bets that end, not something a person holds


def read(rows, land="DE"):
    """[(day, ISIN, name, units, amount, folio, units times price of a sale in India)], units below zero for a sale, amount below zero for a purchase. None if the columns are missing"""
    x = _head(rows)
    if not x or x[1]["isin"] is None and land != "IN" and x[1]["folio"] is None and "inr" not in "".join(map(_plain, rows[x[0]])): return None
    i, c = x; header, L = rows[i], []; first = _first([r[c["date"]] for r in rows[i + 1:] if len(r) > c["date"]])
    if c["isin"] is None and land != "IN":
        from .common import No
        raise No("This is a list of funds in India. Your app is set to Germany and counts in euros, so it cannot be added here. For this file, begin again with an empty app under Settings and choose India.")
    for r in rows[i + 1:]:
        if len(r) < len(header) // 2: continue
        get = lambda k: (r[c[k]].strip() if c[k] is not None and c[k] < len(r) else "")
        isin = get("isin").upper(); name = " ".join(get("name").split())
        if not re.match(r"^[A-Z]{2}[A-Z0-9]{9}\d$", isin):
            if land != "IN" or not name: continue
            isin = ""
        typ = re.sub(r"[-_]", " ", get("type").lower()); status = get("status").lower()
        if any(s in status for s in ("cancel", "storn", "reject", "abgelehnt", "pending", "offen", "fail")): continue
        if re.search(r"revers|reject|fail", typ): continue
        if get("expiry").strip("- 0") or re.search(r"^(nfo|bfo|fo|f&o|mcx|cds|com|cur|fno)|deriv|future|option|commod|curren", get("segment").lower()) or not isin and re.search(FUTURE, name.lower()): continue
        d = pdate(first(get("date")))
        if d is None: continue
        if c["inq"] is not None and c["qty"] is None:  # Dhan: a purchase and a sale stand side by side
            for q, a, m in ((num(get("inq")), num(get("inv")), 1), (num(get("outq")), num(get("outv")), -1)):
                if q: L.append([d, isin, name, m * abs(q), -m * abs(a or 0.0), get("folio"), get("sym"), 0, None])
            continue
        is_sell = typ in ("s", "sell") or bool(re.search(SELL, typ)); is_buy = not is_sell and (typ == "b" or bool(re.search(BUY, typ)))
        if not (is_buy or is_sell) and typ: continue
        q = num(get("qty")); a = num(get("amount")); p = num(get("price")) or num(get("outp" if is_sell else "inp")); is_sell = is_sell or not typ and (q or 0) < 0; q, a = abs(q or 0), abs(a or 0)
        if not a: a = q * (p or 0)
        if not q and p: q = a / p
        if not q and not a: continue
        L.append([d, isin, name, -q if is_sell else q, (a if is_sell else -a), get("folio"), get("sym"), p or (a / q if a and q else None), num(get("now")), is_sell, p])
    if any(not x[1] for x in L):
        from . import india
        G = {}
        for x in L:
            if not x[1]: G.setdefault((x[2], x[6]), []).append(x)
        found = india.named({k: ([(x[0], x[7]) for x in T if x[7]], next((x[8] for x in T if x[8]), None), max((x[0], x[7] or 0) for x in T)) for k, T in G.items()})
        for k, T in G.items():
            for x in T: x[1] = found[k]
    if land == "IN" and any(_short(x[2]) for x in L):
        from . import india
        for x in L:
            if _short(x[2]): x[2] = india.company(x[1]) or x[2]
    open_ = [x for x in L if x[1] and len(x) > 9 and not (x[3] and x[4])]
    if open_:
        from .common import No
        from . import india
        for x in open_:
            p = india.on(x[1], x[0]) if land == "IN" else None
            if not p: continue
            if not x[3]: x[3] = round(abs(x[4]) / p, 4) * (-1 if x[9] else 1)
            else: x[4] = round(abs(x[3]) * p, 2) * (1 if x[9] else -1)
        bad = [x for x in open_ if not (x[3] and x[4])]
        if bad and (land == "IN" or any(not x[3] for x in bad)): raise No("%s of %d lines do not say %s, and the price of that day is not known. The first is “%s” on %s. Bring a list with units and amounts, or type it in." % (len(bad), len(L), "how many units it were" if not bad[0][3] else "what was paid", (bad[0][2] or bad[0][1])[:60], bad[0][0].strftime("%d.%m.%Y")))
    return [(*x[:6], round(abs(x[3]) * x[10], 2) if len(x) > 10 and x[9] and x[10] and land == "IN" else None) for x in L if x[1]]


_short = lambda n: bool(re.fullmatch(r"\d+|(NSE|BSE):.+|[A-Z0-9&]+-(EQ|BE|BZ|SM|ST)", n))  # a sign of the exchange, no name


def _first(D):
    """8/27/26 begins with the month in the lists of Angel One. A number over 12 in the second place tells it"""
    P = [m.groups() for m in (re.match(r"(\d{1,2})/(\d{1,2})/\d{2,4}\b", str(x).strip()) for x in D) if m]
    turn = any(int(b) > 12 for _, b in P) and not any(int(a) > 12 for a, _ in P)
    return (lambda x: re.sub(r"^(\d{1,2})/(\d{1,2})/", r"\2/\1/", x)) if turn else lambda x: x


def divs(rows):
    """[(day, ISIN, euros)] of what funds and shares paid out"""
    own = store.load(OWN, {}); i = next((i for i, r in enumerate(rows[:60]) if _line(" ".join(r).lower())), None)
    if i is None: return []
    header = rows[i]; c = {k: _col(header, own.get(k, []) + v) for k, v in FIELDS.items()}; out = []
    if c["type"] is None or c["amount"] is None or c["isin"] is None or c["date"] is None: return []
    for r in rows[i + 1:]:
        get = lambda k: (r[c[k]].strip() if c[k] is not None and c[k] < len(r) else "")
        t = get("type").lower()
        if not re.search(r"dividend|distribution|ausschütt|aussch\u00fctt|ertrag|coupon|kupon", t) or "reinvest" in t or re.search(r"cancel|storn|reject|pending", get("status").lower()): continue
        d, a, k = pdate(get("date")), num(get("amount")), get("isin").upper()
        if d and a and a > 0 and re.match(r"^[A-Z]{2}[A-Z0-9]{9}\d$", k): out.append((d, k, round(a, 2)))
    return out


IN, OUT_ = r"deposit|einzahlung|pay-?in\b|inbound|funds added|money added", r"withdraw|auszahlung|pay-?out|outbound|funds withdrawn"


def _table(rows):
    own = store.load(OWN, {}); i = next((i for i, r in enumerate(rows[:60]) if _line(" ".join(r).lower())), None)
    return (None, []) if i is None else ({k: _col(rows[i], own.get(k, []) + v) for k, v in FIELDS.items()}, rows[i + 1:])


def cash(rows):
    """[(day, amount, text)] of the money that came to the broker, or left it (below zero). A row with an ISIN is never such a payment"""
    c, L = _table(rows); out = []
    if not c or c["type"] is None or c["amount"] is None or c["date"] is None: return []
    for r in L:
        get = lambda k: (r[c[k]].strip() if c[k] is not None and c[k] < len(r) else "")
        t = get("type").lower(); came = re.search(IN, t); left = re.search(OUT_, t)
        if not (came or left) or get("isin") or re.search(r"cancel|storn|reject|abgelehnt|pending|offen|fail", get("status").lower()): continue
        d, a = pdate(get("date")), num(get("amount"))
        if d and a: out.append((d, round(-abs(a) if left else abs(a), 2), get("name")[:60]))
    return out


def span(rows):
    """the first and the last day the list speaks of"""
    c, L = _table(rows); D = [d.isoformat() for r in L if c and c["date"] is not None and c["date"] < len(r) for d in [pdate(r[c["date"]].strip())] if d]; return (min(D), max(D)) if D else ("", "")


TAXES = ["tax", "taxes", "taxwithheld", "withholdingtax", "steuer", "steuern", "einbehaltenesteuer"]


def taxes(rows):
    """[(day, ISIN, tax)] of the sales, if the list has a column for the tax"""
    c, L = _table(rows); i = next((i for i, r in enumerate(rows[:60]) if _line(" ".join(r).lower())), None); out = {}
    k = _col(rows[i], TAXES) if c else None
    if k is None or c["isin"] is None or c["date"] is None or c["type"] is None: return []
    for r in L:
        get = lambda q: (r[q].strip() if q is not None and q < len(r) else "")
        if not re.search(r"sell|sale|verkauf|redempt|\bs\b", get(c["type"]).lower()) or re.search(r"cancel|storn|reject|pending|fail", get(c["status"]).lower()): continue
        d, v = pdate(get(c["date"])), num(get(k))
        if d and v: q = (d, get(c["isin"]).upper()); out[q] = round(out.get(q, 0) + v, 2)
    return [(d, i, v) for (d, i), v in sorted(out.items())]
