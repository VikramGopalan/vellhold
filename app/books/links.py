"""links.py: how everything hangs together. One list says which data feeds which area, and where the same money must stand in two places, both sides are compared.
  FEEDS       the connections, for the picture in Settings
  checks()    every comparison: {"k", "t", "why", "a", "b", "go", "s", "rows": [[when, one side, other side, "ok" | "differs" | "waits", words, key, 1 if the person explained it]]}
  say(j)      the person's own word on a row that does not agree. It then counts as settled, and can be taken back
  last_pay()  the last payslip, and what the bank says about it
  all()       for the app window
Better a comparison that waits than a wrong alarm: "differs" is only said when the bank file reaches far enough to know."""
import datetime as dt, itertools, os, re
import book, land, learn, ledger, paths, store
SAID = os.path.join(paths.DATA, "settings", "explained.json")
# [key, title, icon, column, where to go]. Columns: 0 what comes in, 1 where it is sorted, 2 what is built from it, 3 what it tells
PLACES = [
    ["bank", "Bank account", "receipt-text", 0, "files"], ["card", "Credit card", "credit-card", 0, "files"], ["slip", "Payslip", "banknote", 0, "files"], ["broker", "Broker", "chart-candlestick", 0, "files"], ["letter", "Letters", "file-text", 0, "files"], ["typed", "What you type in", "pencil", 0, "worth"], ["web", "Prices", "globe", 0, "invest"],
    ["money", "Income and Expenses", "wallet", 1, "money"], ["invest", "Investments", "chart-line", 1, "invest"], ["cover", "Insurance and pension", "umbrella", 1, "cover"],
    ["loans", "Property and loans", "landmark", 2, "loans"], ["worth", "Net Worth", "layers", 2, "worth"],
    ["tax", "Tax", "percent", 2, "tax"],
    ["outlook", "Outlook", "telescope", 3, "outlook"], ["goals", "Goals", "target", 3, "goals"], ["insights", "Insights", "lightbulb", 3, "insights"], ["home", "Home, To do and bell", "house", 3, "home"]]
# [from, to, what flows, what the app does with it, the comparison that watches it]
FEEDS = [
    ["bank", "money", "Every payment", "Finds the shop and the category, and asks you about the rest", "own"],
    ["card", "money", "Every payment by card", "Counts as spending on the day of the purchase, not when the card is paid. The bill at the bank must be the sum of the purchases", "bill"],
    ["slip", "money", "Pay, tax and social insurance", "Shows what is taken off your pay, and looks for the net pay at the bank", "payroll"],
    ["broker", "invest", "Purchases and sales", "Works out what you hold, what you paid and your yearly return", "invested"],
    ["web", "invest", "Prices of shares and funds", "Values what you hold", ""],
    ["letter", "loans", "What is still owed, interest, instalment", "Counts the loan on, month by month", "instalment"],
    ["letter", "cover", "Insurances and pension", "Knows what you are covered for, and until when", ""],
    ["letter", "tax", "Certificates and letters of the tax office", "Counts every year once, after refunds", "taxcert"],
    ["slip", "tax", "Tax taken off your pay", "Counts it for a year that has no certificate yet", "taxslip"],
    ["broker", "tax", "Sales", "Works out the gain of every sale", ""],
    ["typed", "worth", "Accounts, a home, a car, gold", "Adds them to what you own", ""],
    ["money", "invest", "Money that left for your broker", "Purchases of the same month should be there", "invested"],
    ["money", "loans", "Instalments and extra repayments", "Compares each instalment with the loan", "instalment"],
    ["money", "cover", "Premiums you pay", "Finds insurances you may have forgotten", ""],
    ["money", "worth", "Payments of each account", "Works out the balance of every month", ""],
    ["money", "tax", "Refunds and later payments", "Finds the year they belong to", "taxbank"],
    ["money", "outlook", "What your life costs in a year", "Says how much you need to be free", ""],
    ["money", "insights", "Costs of the home and the car", "Answers buy or rent, and what the car costs a month", ""],
    ["money", "home", "Payments without a category", "Asks you in the bell", ""],
    ["invest", "worth", "Value of shares and funds", "Counts as what you own, for every month", ""],
    ["invest", "goals", "Funds you tagged for a goal", "Fill the goal", ""],
    ["cover", "outlook", "Your pension", "Comes in from the first month of the pension", ""],
    ["loans", "worth", "What you still owe", "Is taken off what you own", ""],
    ["loans", "insights", "Balance and interest", "Compares an extra repayment with an investment", ""],
    ["worth", "outlook", "Everything you own and owe today", "Is the starting point of every forecast", ""],
    ["worth", "goals", "Accounts you tagged for a goal", "Fill the goal", ""],
    ["worth", "home", "Net worth and why it changed", "The first page", ""],
    ["loans", "home", "The next extra repayment", "Reminds you", ""],
    ["cover", "home", "The last month to cancel", "Reminds you in the bell", ""]]
BILL = re.compile(r"KREDITKARTE|CREDIT ?CARD|CARD (BILL|PAYMENT|REPAYMENT|SETTLEMENT)|CC ?(BILL|PAYMENT)|BILLPAY|\bCRED\b", re.I)  # the bank pays the credit card
WAGES, MOVED, BROKER = ("Salary", "Bonus"), "Bank Transfer", "Funds and Shares"


def later(d, n): return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()
def close(a, b, part=0, least=.021): return abs(a - b) <= max(least, abs(b) * part)


def off(a, b): return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def taken(L, v, d, back, on):
    """takes the entry [day, amount, ...] out of the list that fits best, so that nothing proves two things"""
    x = min((r for r in L if close(r[1], v) and -back <= off(r[0], d) <= on), key=lambda r: abs(off(r[0], d)), default=None)
    if x: L.remove(x)
    return x


def turn(d): return book.step(d[:7]) if int(d[8:10]) > 24 else d[:7]  # money sent in the last days of a month is for the next one


def month_of(P):
    """in which month an instalment counts: a booking some days late still belongs to the month before. (month of a day, the usual day of a month)"""
    D = [int(r["date"][8:10]) for r in P]; far = lambda a, b: min(abs(a - b), 30 - abs(a - b)); u = min(sorted(set(D), reverse=True), key=lambda x: sum(far(x, y) for y in D))
    def due(m): last = dt.date.fromisoformat(book.step(m) + "-01") - dt.timedelta(1); return "%s-%02d" % (m, min(u, last.day))
    def of(d): return min((book.step(d[:7], -1), d[:7], book.step(d[:7])), key=lambda m: (abs(off(d, due(m))), m != d[:7]))
    return of, due


def say(j):
    """{"key", "words"} settles a row, {"key", "off": true} takes it back"""
    d, k = store.load(SAID, None) or {}, str(j.get("key") or "")[:200]
    if k.count("|") != 3: raise book.No("This row does not exist any more.")
    if j.get("off"): d.pop(k, None)
    else: d[k] = " ".join(str(j.get("words") or "").split())[:200]
    store.save(SAID, d)


def settle(out):
    said = store.load(SAID, None) or {}
    for c in out:
        for r in c["rows"]:
            k = "%s|%s|%s|%s" % (c["k"], r[0], r[1], r[2]); r.append(k)
            if r[3] == "differs" and k in said: r[3] = "ok"; r[4] = "You: " + (said[k] or "this is right"); r.append(1)
        S = [r[3] for r in c["rows"]]; c["s"] = "differs" if "differs" in S else "ok" if "ok" in S else "waits"
    return out


def _rows(): return [r for r in learn._rows() if r["status"] not in ledger.WAIT or r["cents"] > 0]
def _end(R, card=False): return max((r["date"] for r in R if card or not r["source"].startswith("Credit Card")), default="")


def _pay(m, L, R, end):
    """one month of payslips against the bank: [when, slip, bank, state, words]"""
    v = round(sum(s.get("paid") or s["net"] for s in L), 2); net = round(sum(s["net"] for s in L), 2); a, z = m + "-15", book.step(m) + "-10"  # paid from the middle of the month to the 10th of the next
    B = [r["cents"] / 100 for r in R if r["cents"] > 0 and a <= r["date"] <= z]; W = [r["cents"] / 100 for r in R if r["cents"] > 0 and a <= r["date"] <= z and r["sub"] in WAGES]
    for x in (v, net):
        if any(close(b, x) for b in B): return [m, x, x, "ok", ""]
        if W and close(sum(W), x): return [m, x, round(sum(W), 2), "ok", "In %d payments" % len(W)]
    if end < z: return [m, v, None, "waits", "The bank file ends before the pay arrives"]
    if W: return [m, v, round(sum(W), 2), "differs", "The payslip and the bank do not agree"]
    return [m, v, None, "waits", "No salary found at the bank. It may go to another account"]


def cards(A):
    """the bill of every credit card against its purchases. A card file seldom says where a bill ends, so the closing day is found: the one by which most bills add up to the cent"""
    B = [r for r in A if not r["source"].startswith("Credit Card") and r["cents"] < 0]; S = {}; rows = []; paid = {}
    for r in A:
        if r["source"].startswith("Credit Card"): S.setdefault(r["source"], []).append(r)
    text = lambda r: r["text"] + " " + r["partner"]; bills = {r["id"]: r for r in B if BILL.search(text(r)) and r["sub"] in ("", MOVED)}
    for s, L in S.items():  # what the card received is a bill that was paid, also when the words at the bank say nothing
        for r in L:
            if r["cents"] <= 0: continue
            x = min((b for b in B if b["cents"] == -r["cents"] and b["sub"] in ("", MOVED) and abs(off(b["date"], r["date"])) <= 6 and b["id"] not in paid), key=lambda b: abs(off(b["date"], r["date"])), default=None)
            if x: bills[x["id"]] = x; paid[x["id"]] = s; r["got"] = 1
    for s, L in S.items():
        D = sorted((r["date"], -r["cents"]) for r in L if not r.get("got") and not (r["cents"] > 0 and r["sub"] == MOVED)); N = sorted((b for b in bills.values() if paid.get(b["id"], s if len(S) == 1 else "") == s), key=lambda b: b["date"])
        if not D or not N: continue
        def span(b, c):  # the month before the bill that ends on the closing day c: (last day before it, its last day)
            def at(m): return min("%s-%02d" % (m, c), later(book.step(m) + "-01", -1))
            m = b["date"][:7]; m = m if at(m) < b["date"] else book.step(m, -1); return at(book.step(m, -1)), at(m)
        def left(b, c): a, z = span(b, c); return -b["cents"] - sum(v for d, v in D if a < d <= z)
        whole = lambda b, c: D[0][0] <= later(span(b, c)[0], 6) and D[-1][0] >= later(span(b, c)[1], -6)
        c = max(range(1, 32), key=lambda c: (sum(not left(b, c) for b in N if whole(b, c)), c)); G = [b for b in N if whole(b, c)]; hit = sum(not left(b, c) for b in G); sure = hit >= 3 and 2 * hit >= len(G); last = over = 0  # over: bought before the closing day, but moved to the next bill
        for b in N:
            a, z = span(b, c); v = -b["cents"] / 100; n = sum(a < d <= z for d, _ in D); got = round(sum(x for d, x in D if a < d <= z) / 100, 2); gap = left(b, c); count = "%d purchases" % n
            if z < D[0][0] or a < D[0][0] and gap: continue  # older than the file of the card
            if not gap: rows.append([b["date"], v, got, "ok", count]); last = 0; continue
            if D[-1][0] < z and not (n and sure and D[-1][0] >= later(z, -6)): rows.append([b["date"], v, None, "waits", "The file of the credit card ends before this bill"]); continue
            if not n: rows.append([b["date"], v, None, "differs" if sure else "waits", "The file of the credit card for this bill is missing. Its purchases do not count yet"]); continue
            near = [x if d <= z else -x for d, x in D if -4 <= off(d, z) <= 2][:14]; sums = {0}
            for x in near: sums |= {x + y for y in sums}
            edge = [x if d > e else -x for e, k in ((z, 1), (a, -1)) for d, x in D if abs(off(d, e)) <= 5 for x in (x * k,)][:14]  # bought just before the closing day, but on the next bill, and the other way round
            fits = over - gap in sums; over = over - gap if fits else 0
            if fits or any(sum(q) == gap for k in (1, 2, 3) for q in itertools.combinations(edge, k)) or last and last + gap == 0: rows.append([b["date"], v, v, "ok", count + ". Some around the closing day are on the bill before or after"]); last = 0; continue
            last = gap; rows.append([b["date"], v, got, "differs" if sure else "waits", count + (". Some are missing or have another amount" if sure else ". The app does not know yet on which day your bill closes")])
    if not S: rows = [[b["date"], -b["cents"] / 100, None, "waits", "Add the file of this credit card, so that its purchases count"] for b in bills.values()]
    return rows


def last_pay(R=None):
    S = [s for s in learn.slips().values() if s.get("cur", "EUR") == land.look()["cur"]]
    if not S: return None
    R = _rows() if R is None else R; m = max(s["of"] for s in S); L = [s for s in S if s["of"] == m]; t = lambda k: round(sum(s.get(k) or 0 for s in L), 2); r = _pay(m, L, R, _end(R))
    return {"m": m, "gross": t("gross"), "net": t("net"), "tax": t("tax"), "social": t("social"), "slip": r[1], "bank": r[2], "s": r[3]}


def checks(R=None, today=None):
    today = today or dt.date.today(); now = today.isoformat(); since = (today - dt.timedelta(366)).isoformat(); R = _rows() if R is None else R; end = _end(R); out = []; c = book.config()
    def add(k, t, why, a, b, go, rows):
        if not rows: return
        rows.sort(key=lambda r: r[0], reverse=True); s = "differs" if any(r[3] == "differs" for r in rows) else "ok" if any(r[3] == "ok" for r in rows) else "waits"; out.append({"k": k, "t": t, "why": why, "a": a, "b": b, "go": go, "s": s, "rows": rows})
    def part(f):
        try: f()
        except Exception as e: print("Links,", f.__name__ + ":", type(e).__name__, flush=True)

    def payroll():
        by = {}
        for s in learn.slips().values():
            if s.get("cur", "EUR") == land.look()["cur"] and s["of"] >= since[:7]: by.setdefault(s["of"], []).append(s)
        add("payroll", "Payslip and bank", "The net pay of the payslip should arrive at the bank to the cent", "Payslip", "Bank", "money", [_pay(m, L, R, end) for m, L in by.items()])

    def instalment():
        rows = []; names = {a["id"]: a["name"] for a in c["accounts"]}; used = set()
        for k, l in c["loans"].items():
            key, due = str(l.get("key") or "").rsplit("|", 2), float(l.get("payment") or 0)
            if len(key) != 3 or not due: continue
            P = [r for r in R if r["cents"] < 0 and r["sub"] == key[1] and learn.group(r) == key[0]]
            if not P: continue
            src = P[-1]["source"]; stop = max(r["date"] for r in R if r["source"] == src); of, day = month_of(P); m = max(since[:7], of(P[0]["date"]))
            while m <= max(now[:7], of(P[-1]["date"])):
                L = [r for r in P if of(r["date"]) == m and r["id"] not in used]; x = next((r for r in L if close(-r["cents"] / 100, due)), None) or (min(L, key=lambda r: abs(-r["cents"] / 100 - due)) if L else None)
                if x: used.add(x["id"]); v = -x["cents"] / 100; rows.append([m, due, v, "ok" if close(v, due) else "differs", names.get(k, "") + ("" if close(v, due) else ". The instalment is not the one of the loan")])
                elif m < now[:7] or stop < later(day(m), 8):
                    w = stop < later(day(m), 8); rows.append([m, due, None, "waits" if w else "differs", names.get(k, "") + (". Not in a bank file yet" if w else ". No instalment found at the bank")])
                m = book.step(m)
        add("instalment", "Loans and bank", "The instalment of each loan should leave the bank every month", "Loan", "Bank", "loans", rows)

    def invested():
        if book.trades().get("cash"): return  # the broker's list says what arrived: arrive() compares every single payment
        T = book.trades()["lots"]; buys, sent, plain = {}, {}, {}
        for L in T.values():
            for r in L:
                if r[0] >= since[:7] + "-01": buys[r[0][:7]] = buys.get(r[0][:7], 0) + r[2]
        for r in R:
            if r["sub"] == BROKER and r["cents"] < 0 and r["date"] >= since[:7] + "-01":
                for D, m in ((sent, turn(r["date"])), (plain, r["date"][:7])): D[m] = D.get(m, 0) - r["cents"] / 100
        rows = []
        for m in sorted(set(sent) & set(buys)): b = round(buys[m], 2); a = round(plain[m] if m in plain and close(b, plain[m], .015, 1) else sent[m], 2); ok = close(b, a, .015, 1); rows.append([m, a, b, "ok" if ok else "waits", "" if ok else "Some of it may still lie at your broker" if a > b else "Bought with money that was at your broker already"])
        add("invested", "Bank and broker", "What leaves the bank for your broker should be invested in the same month", "Left the bank", "Purchases", "invest/trades", rows)

    def arrive():
        """did the money arrive: every payment to the broker against the broker's own list"""
        T = book.trades(); told = T.get("told") or []; rows = []; mine = set(); left = []
        if not T.get("cash") or not told: return
        since = max(min(a for a, _ in told), min((r["date"] for r in R), default="")); C = T["cash"]  # as far back as both sides reach
        name = lambda r: learn.group(r); shown = lambda r: " ".join((r["partner"] or name(r)).split())[:40]; D = [r for r in C if r[1] > 0]; O = [[r[0], -r[1]] for r in C if r[1] < 0]; seen = lambda d: any(a <= d and later(d, 5) <= z for a, z in told)
        bank = [r for r in R if not r["source"].startswith("Credit Card") and r["date"] >= later(since, -5)]
        for r in [r for r in bank if r["sub"] == BROKER and r["cents"] < 0]:
            v = -r["cents"] / 100; x = taken(D, v, r["date"], 3, 5)
            if x: n = off(x[0], r["date"]); mine.add(name(r)); rows.append([r["date"], v, x[1], "ok", shown(r) + (". Arrived %s later" % ("one day" if n == 1 else "%d days" % n) if n > 0 else "")])
            else: left.append((r, v))
        for r, v in left:
            if r["date"] < since: continue
            k, s = name(r) in mine, seen(r["date"]); rows.append([r["date"], v, None, "differs" if k and s else "waits", shown(r) + (". Did not arrive at the broker" if k and s else ". The list of the broker ends before" if k else ". This broker's list is not here, or does not name payments")])
        for x in list(O):  # out and in again within days: it never was with the bank
            y = taken(D, x[1], x[0], 0, 4)
            if y: O.remove(x)
        out_ = [[r["date"], -r["cents"] / 100, r["sub"]] for r in bank if r["cents"] < 0 and r["sub"] != BROKER]; in_ = [[r["date"], r["cents"] / 100] for r in bank if r["cents"] > 0]
        for x in D:
            if x[0] < since: continue
            y = taken(out_, x[1], x[0], 5, 3); rows.append([y[0] if y else x[0], y and y[1], x[1], "ok" if y else "waits", "At the bank filed as " + (y[2] or "not sorted yet") if y else "Arrived at the broker. It may have come from an account that is not in the app"])
        for x in O:
            if x[0] < since: continue
            y = taken(in_, x[1], x[0], 3, 6); rows.append([x[0], y and -y[1], -x[1], "ok" if y else "waits", "Came back from the broker" + ("" if y else ". Not found at the bank yet")])
        add("arrive", "From your bank to your broker", "Did the money that left your bank arrive at the broker? Choose a year, then a quarter", "Left your bank", "Arrived", "invest/trades", rows)

    def own():
        if len({r["source"] for r in R}) < 2: return
        IN = [r for r in R if r["sub"] == MOVED and r["cents"] > 0]; rows = []
        for r in R:
            if r["sub"] != MOVED or r["cents"] >= 0 or r["date"] < since: continue
            x = min((q for q in IN if q["cents"] == -r["cents"] and q["source"] != r["source"] and later(r["date"], -5) <= q["date"] <= later(r["date"], 5)), key=lambda q: abs(dt.date.fromisoformat(q["date"]) - dt.date.fromisoformat(r["date"])), default=None)
            if x: IN.remove(x)
            rows.append([r["date"], -r["cents"] / 100, x and x["cents"] / 100, "ok" if x else "waits", "" if x else "The other account is not in the app, or its file ends too early"])
        add("own", "Between your own accounts", "Money that only moved leaves one account and arrives on another, so it is neither income nor spending", "Left", "Arrived", "money/pay", rows)

    def bill():
        rows = [r for r in cards(learn._rows()) if r[0] >= since]
        add("bill", "Credit card bill and your purchases", "The bill that leaves your bank must be the sum of the purchases in your list. The bill itself does not count as spending, so nothing counts twice", "Bill", "Purchases", "money/pay", rows)

    def mine():
        """money that comes back from an own account is no income"""
        I = [r for r in R if r["cents"] > 0 and not r["source"].startswith("Credit Card") and r["date"] >= since]; rows = []; used = set(); T = book.trades()
        out_ = [r for r in T.get("cash") or [] if r[1] <= -10 and r[0] >= since and not any(0 <= off(q[0], r[0]) <= 4 and close(q[1], -r[1]) for q in T["cash"])]
        for r in out_:
            x = min((p for p in I if p["id"] not in used and close(p["cents"] / 100, -r[1]) and -3 <= off(p["date"], r[0]) <= 6), key=lambda p: abs(off(p["date"], r[0])), default=None)
            if x: b = x["kind"] == "Income"; used.add(x["id"]); rows.append([x["date"], -r[1], -r[1] if b else 0, "differs" if b else "ok", "From your broker, filed as " + (x["sub"] or "not sorted yet")])
        me = {" ".join(r["partner"].upper().split()) for r in R if r["sub"] == MOVED and r["cents"] > 0 and r["partner"]}  # your own name, as the bank writes it when you move money
        for p in I:
            if p["id"] not in used and p["kind"] == "Income" and p["sub"] in WAGES + ("Other Income",) and " ".join(p["partner"].upper().split()) in me: rows.append([p["date"], p["cents"] / 100, p["cents"] / 100, "differs", "Sent by yourself, filed as " + p["sub"]])
        add("mine", "Your own money is no income", "Money that comes back from your own accounts was yours before, so it must not count as income", "Came back", "Counted as income", "money/pay", rows)

    def taxes():
        import tax
        bank, cert, slip = tax.compare(); there = land.code() == "IN"
        add("taxbank", "Tax return and bank" if there else "Tax office and bank", "The refund of your return should arrive at your bank" if there else "What the letter of the tax office says should come to your account or leave it", "Return" if there else "Letter", "Bank", "tax", bank)
        add("taxcert", "Certificates and tax office", "The tax office should count all the tax that was kept from you", "Certificate", "Tax office", "tax/income", cert)
        add("taxslip", "Payslips and certificate", "The tax on your payslips should add up to the certificate of the year", "Payslips", "Certificate", "tax/income", slip)
    for f in (payroll, instalment, arrive, invested, own, bill, mine, taxes): part(f)
    return settle(out)


def ends(R):
    """the last day of the files of each kind"""
    told = book.trades().get("told") or []; return {k: v for k, v in (("bank", _end(R)), ("card", max((r["date"] for r in R if r["source"].startswith("Credit Card")), default="")), ("broker", max((z for _, z in told), default=""))) if v}


def all():
    try:
        R = _rows(); C = checks(R); have = {c["k"] for c in C}
        return {"places": PLACES, "feeds": [[*f[:4], "arrive"] if f[4] == "invested" and "arrive" in have else f for f in FEEDS], "checks": C, "ends": ends(R), "pay": last_pay(R)}
    except Exception as e: print("Links:", type(e).__name__, flush=True); return {"places": PLACES, "feeds": FEEDS, "checks": [], "pay": None}
