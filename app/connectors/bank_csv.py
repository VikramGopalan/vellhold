"""bank_csv.py: a statement of a bank account or a credit card as a CSV file. Any list with a day, a text and an amount fits, English or German"""
from __future__ import annotations
import csv, datetime as dt, hashlib, os, re
from collections import Counter
import paths, store
from . import narration
NAME, GIVES, HOW, FOR = "Bank and credit card", "payments", "file", "bank"
knows = lambda f: f.end == ".csv" and (any(x in f.text for v in taught_own().values() for x in v) or re.search(r"booking date|value date|buchungstag|wertstellung|belegdatum|voucher date|date of receipt|umsatz|transactions? |iban|card|narration|particulars|withdrawal|(?:txn|tran|value) (?:date|dt)", f.text))


def raw_key(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().upper()


SYN = {
    "date": ["booking date", "buchungstag", "buchungsdatum", "voucher date",
             "belegdatum", "transaction date", "txn date", "tran date", "trans date", "date of transaction", "txn dt", "tran dt", "date", "datum", "valuta"],
    "desc": ["payment details", "verwendungszweck", "reason for payment",
             "description", "beschreibung", "buchungstext", "details",
             "transaction details", "narration", "particulars", "transaction remarks", "remarks", "transaction particulars", "merchant", "haendler", "händler", "payment reference", "reference", "memo", "narrative", "text"],
    "cpty": ["beneficiary / originator", "begünstigter / auftraggeber",
             "beguenstigter / auftraggeber", "payee", "empfänger",
             "empfaenger", "auftraggeber / begünstigter", "counterparty",
             "partner name", "empfänger/auftraggeber", "auftraggeber/empfänger", "name"],
    "amount": ["amount", "betrag", "umsatz", "betrag (eur)", "amount (eur)", "transaction amount", "amount (inr)", "amount(inr)", "amount (in rs.)", "amount (rs.)",
               "value"],
    "debit": ["debit", "withdrawal amt.", "withdrawal amount", "withdrawals", "withdrawal", "debit amount", "dr", "dr amount", "paid out", "soll", "lastschrift", "belastung"],
    "credit": ["credit", "deposit amt.", "deposit amount", "deposits", "deposit", "credit amount", "cr", "cr amount", "paid in", "haben", "gutschrift"],
    "type": ["transaction type", "umsatzart", "buchungsart"],
    "currency": ["currency", "währung", "waehrung"],
}


def taught_own() -> dict:
    return store.load(os.path.join(paths.DATA, "settings", "bank_columns.json"), {})


def taught() -> dict:
    """the names of columns the person has taught the app, for a bank it does not know: {"date": ["day of payment"], "amount": [...]}. They are asked first"""
    t = taught_own()
    return {k: [str(x).strip().lower() for x in t.get(k, [])] + v for k, v in SYN.items()}


def teach(what: str, column: str) -> None:
    if what not in SYN or not column.strip():
        raise ValueError("unknown column")
    p = os.path.join(paths.DATA, "settings", "bank_columns.json"); t = store.load(p, {}); c = column.strip().lower()
    t = {k: [x for x in v if x != c] for k, v in t.items()}
    t[what] = [c] + t.get(what, [])
    store.save(p, t)


def _read_text(path: str) -> str:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _clean_line(line: str) -> str:
    # Some exports append ",,,," to every line - strip trailing commas
    return re.sub(r",+\s*$", "", line.rstrip("\r\n"))


MARK = re.compile(r"^(?:(?:dr|debit)\.? ?[/|] ?(?:cr|credit)\.?|(?:cr|credit)\.? ?[/|] ?(?:dr|debit)\.?|transaction type|type|dr ?cr|cr ?dr)$")  # a column that only says whether a sum went out or came in


def _find_col(headers: list[str], keys: list[str], last=False, exclude=()):
    hits = []; exclude = set(exclude) | {i for i, h in enumerate(headers) if MARK.match(h) and "type" not in h}
    for key in keys:                       # priority order of synonyms
        for i, h in enumerate(headers):
            if i in exclude:
                continue
            if h == key:
                hits.append(i)
        if hits:
            return hits[-1] if last else hits[0]
    for key in keys:                       # fallback: substring
        for i, h in enumerate(headers):
            if i not in exclude and key in h and len(key) > 3:
                return i
    return None


def parse_number(s: str, german: bool) -> float | None:
    s = str(s or "").strip().replace(" ", "").replace(" ", "")
    s = re.sub(r"(?i)(?:cr|dr)\.?$|^rs\.?|inr|₹", "", s.replace("EUR", "").replace("€", "").strip())
    if not s or s in ("-", "+"):
        return None
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()+-")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):   # 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:                              # 1,234.56
            s = s.replace(",", "")
    elif "," in s:
        if re.search(r",\d{3}$", s) and not german:
            s = s.replace(",", "")         # 7,250  (thousands)
        else:
            s = s.replace(",", ".")        # 12,50  (decimal)
    elif "." in s and german and re.search(r"\.\d{3}$", s):
        s = s.replace(".", "")             # 7.250 (German thousands)
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def INDIA(): return (store.load(os.path.join(paths.DATA, "settings", "land.json"), None) or {}).get("land") == "IN"
def c_card(L): t = " ".join(L).lower(); return "credit card" in t or "card statement" in t or "total amount due" in t


class Foreign(ValueError):
    """a statement in the money of another country, in words for the person"""


def money_of(rows, col):
    """a file in euros does not belong into an app that counts in rupees, and the other way round"""
    C = Counter(c[col].strip().upper() for c in rows if col is not None and col < len(c) and c[col].strip()); own, other = ("INR", "EUR") if INDIA() else ("EUR", "INR")
    if C and C[other] > .9 * sum(C.values()):
        raise Foreign("This file is in euros. Your app is set to India and counts in rupees, so it cannot be added here. For this file, begin again with an empty app under Settings and choose Germany." if INDIA() else "This file is in rupees. Your app is set to Germany and counts in euros, so it cannot be added here. For this file, begin again with an empty app under Settings and choose India.")


def day_first(S, unsure=False):
    """True when the dates of a file with slashes begin with the day. A number over 12 tells it. unsure: the day is meant when nothing speaks against it, else the order of the lines tells it"""
    P = [tuple(map(int, m.groups())) for m in (re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", str(s or "").strip()) for s in S) if m]
    if any(a > 12 for a, _, _ in P): return True
    if any(b > 12 for _, b, _ in P): return False
    if unsure or not P: return unsure
    late = dt.date.today().strftime("%Y%m%d")
    def fits(key):
        L = [key(p) for p in P]; return (max(L) <= late, L in (sorted(L), sorted(L, reverse=True)))
    y = lambda p: p[2] + (2000 if p[2] < 100 else 0)
    return fits(lambda p: "%04d%02d%02d" % (y(p), p[1], p[0])) > fits(lambda p: "%04d%02d%02d" % (y(p), p[0], p[1]))


MON = {m: n for n, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def parse_date(s: str, first=False) -> dt.date | None:
    """a day that does not exist is no day, it never stops the whole file"""
    try: return _date(s, first)
    except ValueError: return None


def _date(s, first):
    s = str(s or "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        return dt.date(y, mo, d)
    m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", s)
    if m:
        d, mo, y = map(int, m.groups())
        y += 2000 if y < 100 else 0
        return dt.date(y, mo, d)
    m = re.match(r"^(\d{1,2})[- /.]?([A-Za-z]{3})[a-z]*[- /.,]*(\d{4}|\d{2})\b", s)
    if m and m.group(2).lower() in MON: d, y = int(m.group(1)), int(m.group(3)); return dt.date(y + (2000 if y < 100 else 0), MON[m.group(2).lower()], d)
    m = re.match(r"^(\d{1,2})-(\d{1,2})-(\d{2,4})(?: |$)", s)
    if m: d, mo, y = map(int, m.groups()); return dt.date(y + (2000 if y < 100 else 0), mo, d) if 0 < mo < 13 and 0 < d < 32 else None
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})(?: \d\d?:.*)?$", s)
    if m:
        mo, d, y = map(int, m.groups())
        y += 2000 if y < 100 else 0
        if first or mo > 12:
            mo, d = d, mo
        return dt.date(y, mo, d)
    return None


def parse_statement(path: str) -> dict:
    """Return {'source','account','rows':[...], 'skipped_lines':n}"""
    text = _read_text(path)
    names = taught()
    lines = [_clean_line(l) for l in text.splitlines()]
    # delimiter: most frequent of ; , \t in the header-looking lines
    sample = "\n".join(lines[:15])
    delim = max([";", "\t", ","], key=lambda d: sample.count(d))

    header_idx, headers = None, None
    for i, line in enumerate(lines[:60]):
        cells = [c.strip().strip('"').lower() for c in next(csv.reader([line], delimiter=delim))] if line else []
        if not cells:
            continue
        has_date = _find_col(cells, names["date"]) is not None
        has_money = any(_find_col(cells, names[k]) is not None for k in ("amount", "debit", "credit"))
        has_desc = _find_col(cells, names["desc"]) is not None
        if has_date and has_money and has_desc and len(cells) >= 3:
            header_idx, headers = i, cells
            break
    if header_idx is None:
        raise ValueError("could not find a header row with date / description / amount columns")

    is_cc = "voucher date" in headers or "reason for payment" in headers or "belegdatum" in headers or INDIA() and c_card(lines[:header_idx + 1])
    source = "Credit Card" if is_cc else "Bank"
    # account name from preamble (line after "Account;..." / "Credit card;...")
    account = ""
    for i in range(min(header_idx, 10)):
        low = lines[i].lower()
        if low.startswith("account;") or low.startswith("credit card;") or low.startswith("konto;") or low.startswith("kreditkarte;"):
            if i + 1 < len(lines):
                account = lines[i + 1].split(delim)[0].strip()
            break

    if not account:
        iban = r"[A-Z]{2}\d{2} ?(?:[0-9A-Z]{4} ?){2,7}[0-9A-Z]{0,4}"
        own = _find_col(headers, ["auftragskonto", "own account", "account number", "account no", "a/c no", "iban auftragskonto", "kontonummer", "produkt", "product", "account name"])
        above = next((m.group() for l in lines[:header_idx] for m in [re.search(iban, l)] if m), "")
        cell = next((c[own].strip() for l in lines[header_idx + 1:] if l.strip() for c in [next(csv.reader([l], delimiter=delim))] if own is not None and own < len(c) and c[own].strip()), "")
        account = above or cell or next((m.group(1) for l in lines[:header_idx] for m in [re.search(r"(?:a/?c|account|card)\W*(?:no|number)?\W*?([X*\d]{4,}\d{3,4})\b", l, re.I)] if m), "")
        if re.search(r"[X*]", account) and account[-3:].isdigit() and not account[:2].isalpha(): account = re.sub(r"\D", "", account)[-4:]
    if re.fullmatch(r"[A-Z]{2}\d{2}[0-9A-Z ]{8,}|\d{6,}", account):
        account = re.sub(r"\s", "", account)[-4:]  # the last four signs are enough to know it again
    c_date = _find_col(headers, names["date"])
    c_desc = _find_col(headers, names["desc"])
    c_cpty = _find_col(headers, names["cpty"], exclude={c_desc})
    c_debit = _find_col(headers, names["debit"])
    c_credit = _find_col(headers, names["credit"])
    c_amount = _find_col(headers, names["amount"], last=True,
                         exclude={c for c in (c_debit, c_credit) if c is not None})
    c_type = _find_col(headers, names["type"])

    # German number format?  Decide from the dates in the file
    german = any(re.match(r"^\d{1,2}\.\d{1,2}\.\d{2,4}", (l.split(delim)[0] if l else ""))
                 for l in lines[header_idx + 1: header_idx + 20])

    body = [next(csv.reader([l], delimiter=delim)) for l in lines[header_idx + 1:] if l.strip()]
    body = [[x.strip() for x in c] for c in body]; first = day_first([c[c_date] for c in body if len(c) > c_date], INDIA()); money_of(body, next((i for i, h in enumerate(headers) if h in names["currency"]), None)); mark = next((i for i, h in enumerate(headers) if MARK.match(h) and i != c_date), None); marked = c_debit is None and c_credit is None and c_amount is not None and any(len(c) > c_amount and re.search(r"\d ?cr\.?$", c[c_amount], re.I) for c in body)
    rows, skipped = [], 0
    occ = Counter()
    fname = os.path.basename(path)
    for line in lines[header_idx + 1:]:
        if not line.strip():
            continue
        cells = next(csv.reader([line], delimiter=delim))
        cells = [c.strip() for c in cells]
        get = lambda idx: cells[idx] if idx is not None and idx < len(cells) else ""
        d = parse_date(get(c_date), first)
        if d is None:
            skipped += 1                    # balance / footer lines
            continue
        amt = None
        if c_debit is not None or c_credit is not None:
            deb = parse_number(get(c_debit), german)
            cre = parse_number(get(c_credit), german)
            if cre:
                amt = abs(cre)
            elif deb:
                amt = -abs(deb)
        if amt is None and c_amount is not None:
            amt = parse_number(get(c_amount), german); w = get(mark).lower().strip(" .") if mark is not None else ""; w = w if w in ("cr", "dr", "credit", "debit", "c", "d") else ("cr" if re.search(r"cr\.?$", get(c_amount), re.I) else "dr") if marked else ""
            if amt and w: amt = abs(amt) if w[0] == "c" else -abs(amt)
        if amt is None or amt == 0:
            skipped += 1
            continue
        desc = get(c_desc) or get(c_cpty)
        cpty = get(c_cpty) or narration.who(desc)
        base = f"{source}|{d.isoformat()}|{amt:.2f}|{raw_key(desc)}"
        occ[base] += 1
        iid = hashlib.sha1(f"{base}|{occ[base]}".encode()).hexdigest()[:12]
        rows.append({
            "date": d, "desc": desc, "amount": round(amt, 2),
            "cpty": cpty, "source": source + (f" · {account}" if account else ""),
            "ttype": get(c_type), "import_id": iid, "file": fname,
        })
    return {"source": source, "account": account, "rows": rows,
            "skipped_lines": skipped}
