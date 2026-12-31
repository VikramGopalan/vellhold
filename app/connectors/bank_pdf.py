"""bank_pdf.py: the statement of a bank account or a credit card as a PDF, from any bank in Germany or India.
It looks for lines with a day and a sum, puts each sum into its column (money out, money in, balance), adds the lines of text around it, and gives a table that bank_csv.py reads.
Statements print their balances, so every reading is checked: the old balance plus all payments must give the new one, or nothing is taken over.
  read(lines)   {"rows", "account", "card", "cur", "sure"}     table(R)   the CSV text     knows(lines)  is it a statement at all"""
import datetime as dt, re
from collections import Counter
from .common import No

MON = {m: n for n, L in enumerate("jan januar january|feb februar february|mar mär mrz märz march maerz|apr april|may mai|jun juni june|jul juli july|aug august|sep sept september|oct okt oktober october|nov november|dec dez dezember december".split("|"), 1) for m in L.split()}
MONEY = re.compile(r"^(?:EUR|INR|Rs\.?|€|₹)?([+\-−–(]?)(?:EUR|INR|Rs\.?|€|₹)?(\d{1,3}(?:[.,'’]\d{2,3})*[.,]\d{2}|\d+[.,]\d{2}|\.\d\d)([)+\-−–]?)(?:EUR|INR|€|₹)?(?:\(?(CR|DR|S|H|C|D)\.?\)?)?$", re.I)
SIGN = re.compile(r"^[+\-−–]$"); COIN = re.compile(r"^(?:EUR|INR|Rs\.?|€|₹|Euro)$", re.I); MARK = re.compile(r"^\(?(CR|DR|S|H|C|D)\.?\)?$", re.I); MINUS = "-−–("
ROLE = [("debit", r"soll|lastschriften?|ausgang|ausgänge|lasten|belastung(?:en)?|debits?|withdrawals?|withdrawn|dr|out|abbuchung(?:en)?|auszahlung(?:en)?|ausgaben"), ("credit", r"haben|gutschrift(?:en)?|eingang|eingänge|gunsten|credits?|deposits?|cr|in|einzahlung(?:en)?|einnahmen"),
        ("bal", r"saldo|balance|kontostand|bal"), ("amount", r"betrag|beträge|amount|amt|umsatz|umsätze")]
HEAD = re.compile(r"\b(datum|buchung|buchungstag|bu-?tag|valuta|wert|wertstellung|vorgang|verwendungszweck|beschreibung|buchungstext|erläuterung|umsätzen|text|belegdatum|buchungsdatum|verbuchungsdatum|date|dt|booking|value|voucher|details?|description|narration|particulars|remarks|transactions?|merchant|reason)\b", re.I)
OLD = re.compile(r"\b(alter\s+(?:konto)?(?:stand|saldo)|alter\s+kontostand|anfangssaldo|anfangsstand|anfangsbestand|saldovortrag|letzter\s+(?:saldo|kontostand)|saldo\s+(?:der\s+)?letzte[rn]?\s+abrechnung|startsaldo|opening\s+bal\w*|old\s+balance|previous\s+(?:statement\s+)?balance|balance\s+b/?f|b/f|brought\s+forward|last\s+balance)\b", re.I)
NEW = re.compile(r"\b(neuer\s+(?:konto)?(?:stand|saldo)|neuer\s+kontostand|endsaldo|endstand|endbestand|schlusssaldo|abschlusssaldo|closing\s+bal\w*|new\s+balance|current\s+balance|ending\s+balance)\b", re.I)
MID = re.compile(r"\b(kontostand|saldo|balance)\s+(?:am|per|zum|vom|on|as\s+(?:of|on|at|per))\b", re.I)
SKIP = re.compile(r"\b(übertrag|zwischensumme|zwischensaldo|carried\s+forward|c/f|page\s+total|total|summe|gesamtumsatz\w*|statement\s+summary|gesamt)\b", re.I)
STATEMENT = re.compile(r"kontoauszug|konto-auszug|kontoumsätze|umsatzübersicht|umsatzanzeige|umsatzliste|kreditkartenabrechnung|kreditkarten-?umsätze|umsatzaufstellung|account\s+statement|statement\s+of\s+(?:your\s+)?(?:\w+\s+)?account|statement\s+for\s+(?:a/c|account)|bank\s+statement|card\s+statement|transaction\s+statement|detailed\s+statement|statement\s+of\s+transactions", re.I)
CARD = re.compile(r"kreditkartenabrechnung|kreditkarten-?umsätze|credit\s+card\s+statement|card\s+statement|total\s+amount\s+due|total\s+payment\s+due|kreditkartennummer|credit\s+card\s+(?:number|no)|ihre\s+(?:\w+\s+)?(?:visa|mastercard|kreditkarte)", re.I)
OTHER = re.compile(r"entgeltabrechnung|gehaltsabrechnung|lohnsteuer|steuerbescheid|payslip|salary\s+slip|consolidated\s+account\s+statement|\bfolio\b|darlehenskonto|loan\s+account\s+(?:statement|number)|depotauszug|wertpapierabrechnung", re.I)
LABEL = re.compile(r"^(?:verwendungszweck|kundenreferenz|payment\s+(?:reference|details)|reason\s+for\s+payment|customer\s+reference)\b[ /\w.\-:]*$", re.I)
KIND = re.compile(r"^((?:sepa[- ]?)?(?:basis-?|echtzeit-?|dauer-?)?(?:lastschrift(?:einzug)?|überweisung(?:sgutschrift|sauftrag)?|gutschrift|dauerauftrag|kartenzahlung|kartenumsatz|kartenverfügung|gehalt(?:/rente)?|lohn|entgelt|abschluss|bezüge|auszahlung|bargeldauszahlung|zinsen|onlinebanking|direct\s+debit|credit\s+transfer|transfer|standing\s+order|card\s+payment|visa\s+debitkartenumsatz|(?:kauf|buchung)\s+\w+)(?:\s+(?:online|girocard|visa|debit|sepa|elv))*)\b\s*(?:(?:von|an|from|to)\b)?\s*[:|]?\s*", re.I)
FULL = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-]((?:19|20)\d\d|\d\d)\b|\b(\d{1,2})[. -]{1,2}([A-Za-zäÄ]{3,9})\.?[ ,.-]{1,2}((?:19|20)\d\d)\b|\b([A-Za-z]{3,9}) (\d{1,2}),? ((?:19|20)\d\d)\b")
NOBODY = "The payments of this PDF do not add up to the balance that is printed in it, so nothing was taken over. Your bank offers the same list as a CSV or Excel file, that one works."

BLURRED = "This PDF holds only a picture. The payments that were recognised in it do not add up to the sums that are printed, so nothing was taken over. Your bank offers the same list as a CSV or Excel file, or as a PDF with text. A few payments can also be typed in: Add data, Add by hand."


def _day(y, m, d):
    try: y = int(y); return dt.date(y + 2000 if y < 100 else y, int(m), int(d))
    except (ValueError, TypeError): return None


def _date(T):
    """a day at the beginning of these words: (a, b, year or None, kind, how many words). kind: num (day and month could be the other way round) or sure"""
    for n in (1, 2, 3):
        if len(T) < n: break
        s = " ".join(T[:n]).strip(" ,|")
        m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", s)
        if m: return int(m[3]), int(m[2]), int(m[1]), "sure", n
        m = re.fullmatch(r"(\d{1,2})\.\s?(\d{1,2})\.?\s?((?:19|20)\d\d|\d\d)?", s)
        if m and (m[3] or s.endswith(".") or re.fullmatch(r"\d\d\.\d\d", s)) and 0 < int(m[1]) < 32 and 0 < int(m[2]) < 13: return int(m[1]), int(m[2]), int(m[3]) if m[3] else None, "sure", n
        m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-]((?:19|20)\d\d|\d\d))?", s)
        if m and 0 < int(m[1]) < 32 and 0 < int(m[2]) < 32: return int(m[1]), int(m[2]), int(m[3]) if m[3] else None, "num", n
        m = re.fullmatch(r"(\d{1,2})[. /-]{0,2}([A-Za-zäÄ]{3,9})\.?(?:[ ,./'-]{0,2}((?:19|20)\d\d|\d\d))?", s)
        if m and m[2].lower() in MON and 0 < int(m[1]) < 32:
            if not m[3] and n < 3 and len(T) > n and re.fullmatch(r"(?:19|20)\d\d,?", T[n]): continue
            return int(m[1]), MON[m[2].lower()], int(m[3]) if m[3] else None, "sure", n
        m = re.fullmatch(r"([A-Za-zäÄ]{3,9})\.? (\d{1,2})(?:,? ((?:19|20)\d\d))?", s)
        if m and m[1].lower() in MON and 0 < int(m[2]) < 32:
            if not m[3] and len(T) > n and re.fullmatch(r"(?:19|20)\d\d", T[n]): continue
            return int(m[2]), MON[m[1].lower()], int(m[3]) if m[3] else None, "sure", n
    return None


def _num(s):
    s = re.sub(r"[’']", "", s); return float(re.sub(r"[.,]", "", s[:-3]) + "." + s[-2:]) if len(s) > 2 else 0.0


def _tail(W):
    """the sums at the end of a line, from the left to the right: [(x, end, value, sign)], and how many words are left before them. sign: below 0 out, above 0 in, 0 unknown"""
    out, i, mark = [], len(W) - 1, None
    if i > 0 and re.fullmatch(r"\d{1,5}", W[i][2]) and MONEY.match(W[i - 1][2]): i -= 1  # the number of a branch behind the balance
    while i >= 0:
        x, e, t = W[i]
        if MARK.match(t) and mark is None and i and (MONEY.match(W[i - 1][2]) or COIN.match(W[i - 1][2])): mark = MARK.match(t)[1]; i -= 1; continue
        if COIN.match(t): i -= 1; continue
        if SIGN.match(t) and i and MONEY.match(W[i - 1][2]) and W[i][0] - W[i - 1][1] < 6 and not (out and out[-1][0] - e < W[i][0] - W[i - 1][1]): mark = t; i -= 1; continue
        m = MONEY.match(t)
        if not m: break
        s = m[1] or m[3] or ""; k = (m[4] or mark or "").upper(); mark = None; g = 0
        if not s and i and SIGN.match(W[i - 1][2]) and x - W[i - 1][1] < 14: s = W[i - 1][2]; x = W[i - 1][0]; i -= 1
        elif not s and i > 1 and COIN.match(W[i - 1][2]) and SIGN.match(W[i - 2][2]): s = W[i - 2][2]; i -= 2
        if k in ("CR", "H", "C"): g = 2
        elif k in ("DR", "S", "D"): g = -2                 # the letters are clear in every column
        elif k == "+": g = 1
        elif k and k in MINUS: g = -1
        elif s: g = -1 if s in MINUS else 1
        out.append((x, e, _num(m[2]), g)); i -= 1
    return out[::-1], i + 1


def _columns(L):
    """the headings of the columns with money: [(role, x, end)], and the numbers of the lines they stand in"""
    best, at = [], set()
    for i, (n, y, W) in enumerate(L):
        if _tail(W)[0]: continue
        N = [w for j in (i - 1, i, i + 1) if 0 <= j < len(L) and L[j][0] == n and abs(L[j][1] - y) < 14 and not _tail(L[j][2])[0] for w in L[j][2]]
        def roles(Q): return [(r, x, e) for x, e, t in Q for q in [re.sub(r"[^a-zäöüß]", " ", t.lower()).split()] for r, p in ROLE if any(re.fullmatch(p, z) for z in q)]
        C = roles(W); t = " ".join(w[2] for w in W)
        if not C or len(W) > 22 or not HEAD.search(" ".join(w[2] for w in N)): continue
        C = [c for c in C if c[0] != "amount" or not any(o[0] in ("debit", "credit") and o[1] - 60 < c[1] < o[2] + 60 for o in roles(N))]
        two = {c[0] for c in C} >= {"debit", "credit"}
        if not two and any(o[0] in ("debit", "credit") for o in C) and not any(o[0] in ("amount", "bal") for o in C): continue
        if len(C) > 5 or re.search(r"\bvom\b|\bper\b|\bfrom\b", t, re.I): continue
        if not best or (len({c[0] for c in C}), two) > (len({c[0] for c in best}), {c[0] for c in best} >= {"debit", "credit"}): best = C
        at.add(i)
    return best, at


def _role(m, C):
    return min(C, key=lambda c: min(abs(m[1] - c[2]), abs(m[0] - c[1]), abs((m[0] + m[1] - c[1] - c[2]) / 2)))[0] if C else ""


def _places(cand, C):
    """the headings do not always stand right above their sums. If the sums end at exactly as many places as there are headings, the first place belongs to the first heading, and so on"""
    E = sorted(m[1] for c in cand for m in c[3]); G = []
    for e in E:
        if G and e - G[-1][-1] < 18: G[-1].append(e)
        else: G.append([e])
    G = [g for g in G if len(g) > max(1, .02 * len(cand))] if len(cand) > 20 else G
    if len(C) < 2 or len(G) != len(C): return None
    H = sorted(C, key=lambda c: c[1]); return lambda m: min(zip(G, H), key=lambda q: min(abs(m[1] - q[0][0]), abs(m[1] - q[0][-1])))[1][0]


def _summary(L):
    """credit cards of India: old balance - payments - credits + purchases + ... = to pay, in one line. (all that came in, all that went out) or None"""
    for _, _, W in L:
        V = []
        for x, e, t in W:
            m = MONEY.match(t)
            if m: V.append(-_num(m[2]) if (m[4] or "").upper() == "CR" else _num(m[2]))
            elif V and t.strip("().").upper() == "CR": V[-1] = -abs(V[-1])
        for n in range(len(V), 4, -1):
            for k in range(len(V) - n + 1):
                v = V[k:k + n]
                if (v[1] or v[2] or any(v[3:-1])) and min(v[1:-1]) >= 0 and abs(v[0] - v[1] - v[2] + sum(v[3:-1]) - v[-1]) < .011: return round(v[1] + v[2], 2), round(sum(v[3:-1]), 2)
    return None


def _balance(L, i, m):
    """the sum that belongs to a word like Old balance: behind it, or in the two lines below it"""
    n, y, W = L[i]; T, k = _tail(W)
    if T: return T[-1]
    k = next((j for j, w in enumerate(W) if re.match(m[1].split()[0], w[2], re.I)), 0); x, e = W[k][0], W[min(k + len(m[1].split()) - 1, len(W) - 1)][1]
    for j in (i + 1, i + 2):
        if j < len(L) and L[j][0] == n and y - L[j][1] < 34:
            T, _ = _tail(L[j][2]); T = [t for t in T if t[1] > x - 15]
            if T: return min(T, key=lambda t: min(abs(t[0] - x), abs(t[1] - e))) if len(T) > 1 else T[0]
    return None


def _signed(t): return -t[2] if t[3] < 0 else t[2]


def read(L, scan=False):
    """L: the lines of pdfwords.lines(), or of ocr.words() with scan. None if there are no payments in it"""
    L = [(n, y, [w for w in W if w[2] not in ("|",)]) for n, y, W in L];
    for _, _, W in L:  # signs of the printing house in the margin, at the height of a payment
        while len(W) > 1 and W[0][0] < 45 and W[1][0] - W[0][1] > 20 and re.fullmatch(r"[\W_]+|\d{6,}", W[0][2]): W.pop(0)
    L = [l for l in L if l[2]]; T = [" ".join(w[2] for w in l[2]) for l in L]; whole = "\n".join(T)
    C, heads = _columns(L); due = _summary(L); card = bool(CARD.search(whole)) and (bool(due) or not re.search(r"\b(kontoauszug|savings\s+account|statement\s+of\s+account)\b", whole, re.I)); left = min((c[1] for c in C), default=0); old, new, mids, rows, head = None, None, [], [], None; use = {}
    german = len(re.findall(r"\d,\d\d\b(?![.,]\d)", whole)) > len(re.findall(r"\d\.\d\d\b(?![.,]\d)", whole))
    # 1. every line: a payment, a balance or text
    cand = []
    for i, (n, y, W) in enumerate(L):
        if i in heads: continue
        t = T[i]; o, c = OLD.search(t), NEW.search(t)
        if o or c or MID.search(t):
            b = _balance(L, i, o or c or MID.search(t))
            if b:
                if o: old = old or b
                elif c: new = b
                else: mids.append(b)
                use[i] = "bal"; continue
        M, k = _tail(W); w = [q[2] for q in W[:k]]
        h = re.match(r"^(?:buchungsdatum|buchungstag|datum|date)\s*:?\s+(.*)", t, re.I); d = _date(h[1].split()) if h else None
        if d and not M: head = d; use[i] = "head"; continue
        if not M or SKIP.match(t): continue
        if left: M = [m for m in M if m[1] > left - 45]
        if not M: continue
        at = next((j for j in range(min(len(w), 3)) if (j == 0 or re.fullmatch(r"\d{1,5}\.?|[*•]", w[0]) and j == 1) and _date(w[j:])), None); d = _date(w[at:]) if at is not None else None
        if d and not german and d[3] == "sure" and d[2] is None and re.fullmatch(r"\d\d\.\d\d", w[at]): d = None
        if d: q = at + d[4]
        else:  # the day stands behind the text
            q = next((j for j in range(len(w) - 1, max(0, len(w) - 5), -1) if (z := _date(w[j:])) and j + z[4] == len(w)), None)
            if q is None: continue
            d = head or _date(w[q:]); W2 = W[:q]; cand.append((i, d, W2, M, W[q][0], 0)); continue
        z = _date(w[q:]); q0 = q
        if z: q += z[4]                                   # booked on, valued on
        while q < len(w) and re.fullmatch(r"\d\d?:\d\d(?::\d\d)?(?:[AP]M)?|\|", w[q], re.I): q += 1
        e = len(w)
        for j in range(len(w) - 1, q - 1, -1):            # India: the day of the value stands before the sums
            zz = _date(w[j:])
            if zz and j + zz[4] == len(w) and zz[2] and (j == q or W[j][0] - W[j - 1][1] > 8): e = j
            elif zz is None and j < len(w) - 3: break
        cand.append((i, d, W[q:e], M, W[at][0], 1))
    # 2. only the lines whose day stands in the column of the days
    F = Counter(c[5] for c in cand); X = [c[4] for c in cand if c[5]]
    if not cand: return None
    if F[1]: x0 = Counter(round(x / 6) for x in X).most_common(1)[0][0] * 6; cand = [c for c in cand if c[5] and abs(c[4] - x0) < 22 or not c[5] and F[0] > F[1]]
    if not C:  # no headings: the places where sums stand again and again
        R = Counter(round(m[1] / 8) for c in cand for m in c[3]); ok = {r for r, z in R.items() if z > 1 or len(cand) < 4}; cand = [c for c in cand if any({round(m[1] / 8) + s for s in (-1, 0, 1)} & ok for m in c[3])]
    if not cand: return None
    # 3. which year, and which number is the month
    days = []
    for m in FULL.finditer("\n".join(T[:cand[0][0]] + [T[i] for i in use if use[i] == "bal"])):
        z = [m[1], m[2], m[3]] if m[1] else [m[4], MON.get(m[5].lower()), m[6]] if m[4] else [m[8], MON.get(m[7].lower()), m[9]]
        days += [q for q in [_day(z[2], z[1], z[0]) or _day(z[2], z[0], z[1])] if q and dt.date(1990, 1, 1) < q <= dt.date.today() + dt.timedelta(40)]
    span = next(((a, b) for t in T[:cand[0][0]] for z in [[_day(m[3], m[2], m[1]) for m in FULL.finditer(t) if m[1]] + [_day(m[6], MON.get(m[5].lower()), m[4]) for m in FULL.finditer(t) if m[4]]] if len(z) > 1 and z[0] and z[1] for a, b in [(min(z[:2]), max(z[:2]))] if 0 < (b - a).days < 800), None)
    end = span[1] if span else max(days, default=dt.date.today()); beg = span[0] if span else None
    under = {}
    for c in cand:  # some print the year below the day
        for j in (c[0] + 1, c[0] + 2):
            if j < len(L) and L[j][0] == L[c[0]][0] and (w := L[j][2][0]) and re.fullmatch(r"(?:19|20)\d\d", w[2]) and abs(w[0] - c[4]) < 25: under[c[0]] = int(w[2]); break
    def when(d, y, swap):
        a, b = (d[1], d[0]) if swap and d[3] == "num" else (d[0], d[1])
        if y: return _day(y, b, a)
        L2 = [q for k in (end.year + 1, end.year, end.year - 1, end.year - 2) if (q := _day(k, b, a)) and q <= end + dt.timedelta(6)]; return L2[0] if L2 else None
    def fit(swap):
        D = [when(c[1], c[1][2] or under.get(c[0]), swap) for c in cand]; G = [d for d in D if d]
        return (len(G), sum(1 for d in G if (not beg or d >= beg - dt.timedelta(6)) and d <= end + dt.timedelta(6)), sum(a <= b for a, b in zip(G, G[1:])) if G and G[0] <= G[-1] else sum(a >= b for a, b in zip(G, G[1:])), not swap)
    swap = fit(True) > fit(False)
    # 4. the sums
    own = _places(cand, C)
    for i, d, W, M, _, _ in cand:
        day = when(d, d[2] or under.get(i), swap)
        if not day: continue
        r = {"i": i, "date": day, "W": W, "amt": None, "sign": 0, "bal": None}; t = " ".join(w[2] for w in W)
        P = [(_role(m, C), m) for m in M] if C else [("amount", m) for m in M[:1]] + [("bal", m) for m in M[1:]][-1:]
        if own: P = [(own(m), m) for m in M]
        elif len(P) > 1 and P[-1][0] == P[-2][0] == "bal": P = [("bal" if m is M[-1] else "amount", m) for m in M[-2:]]  # only the last one is the balance, and it says if the money came in
        if C and len(M) > 1 and len({p[0] for p in P}) < 2 and P[0][0] == "amount": P = [("amount", M[0] if any(c[0] == "bal" for c in C) else M[-1])]
        for role, m in P:
            if role == "bal": r["bal"] = _signed(m)
            elif m[2] and r["amt"] is None or m[2] and role != "amount" and not r["amt"]: r["amt"] = m[2]; r["sign"] = m[3] // 2 if abs(m[3]) == 2 else {"debit": -1, "credit": 1}.get(role) or m[3]; r["role"] = role
        if OLD.search(t) or r["amt"] is None:
            b = M[-1]
            if OLD.search(t) and not old: old = b
            if r["amt"] is None or OLD.search(t): use[i] = "bal"; continue
        rows.append(r); use[i] = "row"
    if not rows: return None
    # 5. out or in, where no sign and no column says it
    S = [r["sign"] for r in rows if r.get("role") == "amount"]
    if card and S:
        neg = S.count(-1); pay = neg and neg < .5 * len(S)
        for r in rows:
            if r.get("role") == "amount": r["sign"] = (1 if r["sign"] < 0 else -1 if not r["sign"] or S.count(1) > .5 * len(S) else 1) if pay or not neg else r["sign"] or 1
    a, b = (_signed(old) if old else None), (_signed(new) if new else None)
    if mids and a is None: a = _signed(mids[0]); mids = mids[1:]
    if mids and b is None: b = _signed(mids[-1])
    sure = False; down = False; minus = any(r['sign'] < 0 and r.get('role') == 'amount' for r in rows)
    if sum(r["bal"] is not None for r in rows) > max(1, .15 * len(rows)):
        def chain(Q, a):
            last, wait, good, bad, S2 = a, [], 0, 0, {}
            for r in Q:
                wait.append(r)
                if r["bal"] is None: continue
                if last is not None:
                    d = round(r["bal"] - last, 2); s = sum(w["amt"] * (w["sign"] or 1) for w in wait)
                    if abs(s - d) < .011: good += 1; S2.update({w["i"]: w["sign"] or 1 for w in wait})
                    elif len(wait) == 1 and abs(wait[0]["amt"] - abs(d)) < .011: good += 1; S2[r["i"]] = 1 if d > 0 else -1
                    else: bad += 1
                last, wait = r["bal"], []
            return good, bad, S2
        up, dn = chain(rows, a), chain(rows[::-1], a); down = dn[0] > up[0]; g, x, S2 = dn if down else up
        if not g and x: raise No(NOBODY)
        if x and not (x == 1 and a is not None and chain(rows[::-1] if down else rows, None)[1] == 0): raise No(NOBODY)
        for r in rows: r["sign"] = S2.get(r["i"], r["sign"])
        sure = g > 0
    lost = [r for r in rows if not r["sign"]] if sure and not minus else []
    if lost and len(lost) < 3: rows = [r for r in rows if r not in lost]  # the first line of a list with a balance: nothing says if it came in or went out
    else: lost = []
    for r in rows: r["sign"] = r["sign"] or 1
    if not sure and a is not None and b is not None:
        s = sum(r["amt"] * r["sign"] for r in rows)
        if card and abs(round(a - s - b, 2)) < .011 or abs(round(a + s - b, 2)) < .011 or card and abs(round(-a + s + b, 2)) < .011: sure = True
        elif not card: raise No(NOBODY)
    if card and not sure and (z := due):
        s = [round(sum(r["amt"] for r in rows if r["sign"] == q), 2) for q in (1, -1)]; sure = abs(s[0] - z[0]) < .011 and abs(s[1] - z[1]) < .011
    if scan and not sure: raise No(BLURRED)
    # 6. the text around every payment
    dx = Counter(round(r["W"][0][0] / 4) for r in rows if r["W"]).most_common(1); dx = dx[0][0] * 4 if dx else 0; edge = left - 8 if left else min((m[0] for c in cand for m in c[3]), default=999); at = {r["i"]: r for r in rows}
    ref = min((w[0] for i in heads for w in L[i][2] if re.match(r"(?:chq|cheque|ref|instr)", w[2], re.I) and w[0] > dx + 40), default=9999)  # the number of a cheque or a reference goes to the end of the text
    for r in rows:
        t, z = (" ".join(w[2] for w in r["W"] if (w[0] < ref - 6) == q).strip(" -") for q in (True, False)); r["text"] = [t] if t else []; r["pre"] = []; r["ref"] = [z] if z else []
    marks = sorted(set(at) | heads | {i for i in use}); cuts = []
    def plain(i):
        if re.search(r"\bcard\s*no\b|\d{4,6}[*xX]{4,}\d{2,4}|\bend\s+of\s+statement\b", T[i], re.I): return ""   # the number of the card and the name of its owner, above the payments
        W = L[i][2]; Q = [w for w in W if w[0] >= dx - 9 and w[0] < max(edge, dx + 60)]; lead = [w for w in W if w[0] < dx - 9 and w[0] > 30]
        if not Q or any(re.search(r"[A-Za-zäöü]{2}", w[2]) and not _date([w[2]]) and w[2].lower()[:3] not in MON for w in lead) or (SKIP.search(T[i]) if _tail(W)[0] else SKIP.match(T[i])): return ""
        return " ".join(w[2] for w in Q)
    for s, z in zip([-1] + marks, marks + [len(L)]):
        G = []
        for i in range(s + 1, z):
            if s >= 0 and L[i][0] != L[s][0] and not (z < len(L) and L[z][0] == L[i][0] and s in heads): continue
            t = plain(i)
            if t and s in at and z == len(L) and (G[-1:] and L[G[-1][0]][1] or L[s][1]) - L[i][1] > 24: break
            if t: G.append((i, t))
            elif (G or re.search(r"end\s+of\s+statement", T[i], re.I)) and s in at: break                    # behind the payments stands something else
        A, B = at.get(s), at.get(z)
        if s in heads and not B: continue
        if not G or not A and not B: continue
        if B and L[z][0] != L[G[0][0]][0]: B = None
        if not A and s not in heads and s not in use: continue
        Y = [L[s][1] if A else None] + [L[i][1] for i, _ in G] + [L[z][1] if B else None]; gap = [p - q if p is not None and q is not None else -1 for p, q in zip(Y, Y[1:])]
        cut = len(G)
        if B:
            big = max(gap); k = gap.index(big); rest = [q for j, q in enumerate(gap) if j != k and q >= 0]
            if A and k < len(G) and (not rest or big > 1.12 * max(rest)): cut = k
            elif not A: cut = k if rest and big > 1.12 * max(rest) and k < len(G) else (0 if gap[-1] <= 1.3 * min(q for q in gap if q >= 0) else len(G))
        cuts.append([A, B, G, cut, bool(A and B) and max(gap) <= 1.12 * min(gap)])
    both = [c for c in cuts if c[0] and c[1]]; last = any(c[0] and not c[1] and c[3] for c in cuts); first = any(c[1] and not c[0] and c[3] < len(c[2]) for c in cuts)
    if first and len(both) > 2 and sum(c[3] == 0 or c[4] and not last for c in both) > .6 * len(both):  # this bank prints the day and the sums beside the last line of the text
        for c in both: c[3] = 0
    for A, B, G, cut, _ in cuts:
        if A: A["text"] += [t for _, t in G[:cut]]
        if B: B["pre"] = [t for _, t in G[cut:]]
    # 7. words for the app
    eur, inr = len(re.findall(r"\bEUR\b|€|\bEuro\b|\bDE\d\d(?: ?\d{4}){4}", whole)), len(re.findall(r"\bINR\b|₹|\bRs\b\.?|\bIFSC\b|\bUPI\b|\bNEFT\b", whole)); out = []
    for r in rows[::-1] if down else rows:
        P = [re.sub(r"\s+", " ", p).strip() for p in r["pre"] + r["text"] + r["ref"]]; P = [re.sub(r"\bPN:\d+\b|^(?:IBAN|BIC)\b:?.*$|^(?:Zusammenfassung|Summary)$", "", p).strip() for p in P]; P = [p for p in P if p and not re.fullmatch(r"(?:19|20)\d\d", p)]; kind = who = ""
        if P and (m := KIND.match(P[0])): kind = m[1]; P[0] = P[0][m.end():].strip()
        lab = next((j for j, p in enumerate(P) if LABEL.match(p)), None); P = [p for p in P if p]
        if kind and P and not LABEL.match(P[0]): who = P[0]; P = P[1:]
        P = [re.sub(r"^(?:Wertstellung|Valuta|Value date)\s+\S+$|^\d{1,2}\.\d{1,2}\.\d{4}\s+", "", p) for p in P if not LABEL.match(p)]; t = " ".join(p for p in P if p)
        out.append({"date": r["date"], "amt": round(r["amt"] * r["sign"], 2), "text": (t or who or kind)[:300], "who": who[:80], "kind": kind})
    top = "\n".join(T[:cand[0][0]]); m = re.search(r"\b[A-Z]{2}\d\d(?: ?[0-9]{4}){3,6}(?: ?\d{1,3})?\b", top) or re.search(r"(?:a/?c|account|konto(?:nummer)?|card|karte\w*)[^\n\d*Xx]{0,30}([\dXx*][\dXx* -]{3,22}\d{3,4})\b", top, re.I)
    acc = re.sub(r"[^\d]", "", m[0] if not m.lastindex else m[1])[-4:] if m else ""
    return {"rows": out, "account": acc, "card": card, "cur": "EUR" if eur > inr else "INR" if inr > eur else "", "sure": sure, "lost": len(lost), "said": bool(STATEMENT.search(whole)), "from": min(r["date"] for r in out), "to": max(r["date"] for r in out)}


def knows(L):
    """for a file nobody named: only a clear statement counts, everything else is a letter"""
    t = "\n".join(" ".join(w[2] for w in l[2]) for l in L)
    if not STATEMENT.search(t) and not (OLD.search(t) and NEW.search(t)) or OTHER.search(t[:3000]): return False
    try: R = read(L)
    except No: return bool(STATEMENT.search(t))
    return bool(R and (R["sure"] or STATEMENT.search(t) and len(R["rows"]) > 2))


def table(R):
    """the rows as a CSV file that bank_csv.py reads"""
    c = lambda s: '"' + " ".join(str(s).replace(";", ",").replace('"', "'").split()) + '"'
    out = ["Statement from a PDF"] + (["Account;", R["account"] + ";"] if R["account"] else []) + [("Voucher date" if R["card"] else "Booking date") + ";Payment details;Payee;Transaction type;Amount;Currency"]
    return "\n".join(out + [";".join([r["date"].isoformat(), c(r["text"]), c(r["who"]), c(r["kind"]), "%.2f" % r["amt"], R["cur"]]) for r in R["rows"]]) + "\n"


def shape(L):
    """how a statement looks that was not understood, for a report: every digit as 0, every letter as a. Only the headings of the columns and the words for a balance stay"""
    def hide(t): return t if any(re.fullmatch(p, t.lower().strip(".:")) for _, p in ROLE) or HEAD.fullmatch(t.strip(".:")) or COIN.match(t) else re.sub(r"[^\W\d_]", "a", re.sub(r"\d", "0", t))[:24]
    _, heads = _columns(L); M = [i for i, l in enumerate(L) if _tail(l[2])[0]][:9]; K = sorted({j for i in list(heads)[:3] + M for j in (i, i + 1) if j < len(L)})[:18]
    return "\n".join(" ".join("%d:%s" % (x, hide(t)) for x, e, t in L[i][2][:14]) for i in K)[:1800]
