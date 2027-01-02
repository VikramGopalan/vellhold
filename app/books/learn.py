"""learn.py: the guided start. It reads what a person brings in, finds what it means, and gives it to the other areas: loans, savings plans, insurances, the balance of an account.
Nothing here is certain: every finding is shown first, and counts only when the person has said yes.
  sort()        gives a category to payments nobody has sorted yet, by the words of words.json. What it does not know stays open
  look()        what the bank file says: months, income, spending, regular payments, loans, plans, insurances
  sync()        after every new bank file: balances of the accounts, and extra payments of loans that are learnt from the bank
  state()       everything the pages of the guided start show        act(j)   one decision
What was decided is kept in data/settings/start.json."""
import datetime as dt, json, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "income"))
import bank, book, cats, land, ledger, letters, paths, portfolio, prices, store, tables, tax
No, OURS = book.No, cats.OURS
KEPT, SETTING, PENSION = (os.path.join(paths.DATA, "settings", x) for x in ("start.json", "window.json", "pension.json"))
LOANS = {"Home Loan": "loan", "Car Loan": "debt", "Another Loan": "debt"}
clean = lambda t: re.sub(r"\s+", " ", str(t or "")).translate(bank._UML).upper()


def words():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "words.json"), encoding="utf-8") as f: return [(s, w, re.compile(x)) for s, w, x in land.look().get("words", []) + json.load(f)["lines"] if s not in land.look()["without"]]


def guess(text, partner, cents, W):
    """the partner says more than the text, so the text is asked second"""
    sign = "in" if cents > 0 else "out"; both = clean(text) + " " + clean(partner)
    return next((s for s, w, x in W if w in ("any", sign) and x.search(both)), "")


def spent(r):
    """paid with a credit card: always spending, never moved between own accounts"""
    return r["cents"] < 0 and ledger.by_card(r)


def sort():
    """(sorted now, still open)"""
    cats.ready(); W = words(); n = 0
    with ledger.LOCK, ledger.db() as c:
        for r in c.execute("select id,text,partner,cents,sub,source from payment where status in (?,?)", ledger.WAIT).fetchall():
            s = r["sub"] or guess(r["text"], r["partner"], r["cents"], [w for w in W if w[0] != ledger.MOVE] if spent(r) else W)
            if s: c.execute("update payment set sub=?,status='OK',note='' where id=?", (s, r["id"])); n += 1
        # the same sum out of one account and into another on nearly the same day only moved
        rows = c.execute("select id,date,cents,source from payment where status in (?,?) or sub='Bank Transfer'", ledger.WAIT).fetchall(); at = defaultdict(list)
        for r in rows: at[r["cents"]].append(r)
        for r in rows:
            if r["cents"] >= 0 or spent(r): continue
            for q in at.get(-r["cents"], []):
                if q["source"] != r["source"] and abs((dt.date.fromisoformat(q["date"]) - dt.date.fromisoformat(r["date"])).days) <= 4:
                    n += c.execute("update payment set sub='Bank Transfer',status='OK',note='' where id in (?,?) and status<>'OK'", (r["id"], q["id"])).rowcount; break
        left = c.execute("select count(*) from payment where status in (?,?)", ledger.WAIT).fetchone()[0]
    return n, left


def _rows():
    with ledger.db() as c: return [dict(r) for r in c.execute("select p.id,p.date,p.text,p.partner,p.cents,p.sub,p.status,p.source,k.cat,k.kind from payment p left join category k on k.sub=p.sub where p.status<>? order by p.date,p.id", (ledger.OUT,))]


def name(r):
    """a short name; the word SEPA and the like say nothing"""
    return ledger.who({"cpty": r["partner"], "desc": re.sub(r"(?i)\b(sepa|lastschrift|dauerauftrag|ueberweisung|überweisung|kartenzahlung|direct debit|standing order|card payment|online)\b[ :/-]*", "", r["text"]).strip() or r["text"]})


def group(r): return re.sub(r"[^A-Z]+", " ", clean(name(r))).strip()[:28] or "?"


months = lambda a, b: (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def rhythm(L):
    """how often it comes: 1 every month, 3, 6 or 12, or 0"""
    M = sorted({r["date"][:7] for r in L})
    if len(M) < 2: return 0
    g = [months(a, b) for a, b in zip(M, M[1:])]; k, n = Counter(g).most_common(1)[0]
    if k in (1, 3, 6, 12) and n >= len(g) * .6 and (len(M) >= 3 or k == 12): return k
    return 0


def regular(R, last):
    """payments that come again and again and have not ended"""
    G, out = defaultdict(list), []
    for r in R:
        if r["sub"] != "Bank Transfer": G[(group(r), r["cents"] > 0, r["sub"])].append(r)
    for (k, plus, sub), L in G.items():
        e = rhythm(L)
        if not e or months(L[-1]["date"], last) > e + 1: continue
        V = sorted(abs(r["cents"]) for r in L[-12:]); mid = V[len(V) // 2]
        if sum(abs(v - mid) <= mid * .15 for v in V) < len(V) * .7: continue
        if e == 1 and len(L) > 1.7 * len({r["date"][:7] for r in L}): continue  # a shop, not a contract
        out.append({"k": k, "who": name(L[-1]), "sub": sub or "", "cat": L[-1]["cat"] or "", "in": plus, "v": abs(L[-1]["cents"]) / 100, "every": e, "day": int(L[-1]["date"][8:]), "n": len(L), "since": L[0]["date"][:7]})
    return sorted(out, key=lambda x: -x["v"] / x["every"])


def loans(R):
    """an instalment is the same sum again and again. More than one from the same bank are more than one loan; what is paid besides is extra"""
    G, out, extra = defaultdict(list), [], []
    for r in R:
        if r["cents"] < 0 and r["sub"] in LOANS: G[(group(r), r["sub"])].append(r)
        elif r["cents"] < 0 and r["sub"] == "Extra Repayment": extra.append(r)
    for (k, sub), L in G.items():
        by = defaultdict(list)
        for r in L: by[-r["cents"]].append(r)
        runs = sorted([(v, x) for v, x in by.items() if len({r["date"][:7] for r in x}) >= 3], key=lambda q: q[1][0]["date"]); own = []
        for v, x in runs:
            old = next((o for o in own if o["L"][-1]["date"] < x[0]["date"]), None)  # the instalment changed: the same loan
            if old: old.update(v=v, L=old["L"] + x)
            else: own.append({"v": v, "L": x})
        if not own: continue
        used = {r["id"] for o in own for r in o["L"]}; rest = [r for r in L if r["id"] not in used]
        for i, o in enumerate(own): out.append({"key": "%s|%s|%d" % (k, sub, o["v"]), "k": k, "who": name(o["L"][-1]), "text": o["L"][-1]["text"][:80], "sub": sub, "kind": LOANS[sub], "pay": o["v"] / 100, "first": o["L"][0]["date"][:7], "last": o["L"][-1]["date"][:7], "n": len(o["L"]), "extra": [[r["date"][:7], -r["cents"] / 100] for r in rest if i == 0 and -r["cents"] > o["v"] * .5]})
    for r in extra:
        x = next((o for o in out if o["k"] == group(r)), next((o for o in out if o["kind"] == "loan"), out[0] if out else None))
        if x: x["extra"].append([r["date"][:7], -r["cents"] / 100])
    for o in out:
        o["extra"].sort(); Y = defaultdict(list)
        for m, v in o["extra"]: Y[m[5:]].append((m, v))
        k = max(Y, key=lambda q: len(Y[q]), default=None); o["yearly"] = {"in": int(k), "v": Y[k][-1][1]} if k and len({m for m, _ in Y[k]}) >= 2 else None
    return out


def sources(R):
    """the accounts the files came from, with what went in and out of them"""
    G = defaultdict(list)
    for r in R: G[r["source"]].append(r)
    c = book.config(); have = {b["source"]: i for i, b in (c.get("banks") or {}).items()}
    return [{"source": s, "name": s.replace("Bank · ", "Account ").replace("Credit Card", "Credit card"), "card": s.startswith("Credit"), "n": len(L), "first": L[0]["date"], "last": L[-1]["date"], "id": have.get(s)} for s, L in G.items() if s]


def look():
    R = _rows()
    if not R: return None
    first, last = R[0]["date"], R[-1]["date"]; now = last[:7]; whole = [m for m in book.span(first[:7], now) if (m != first[:7] or first[8:] <= "05") and (m != now or last[8:] >= "26")] or [now]; win = whole[-12:]
    W = set(win); inc, out, aside, below = Counter(), Counter(), 0, defaultdict(Counter); line = {m: [0, 0] for m in book.span(first[:7], now)}
    for r in R:
        m, v, k = r["date"][:7], r["cents"] / 100, r["kind"]
        if k == "Not Reported": continue
        if r["cat"] == "Investments": aside -= v if m in W else 0; continue
        plus = v > 0 if not k else k == "Income" and r["sub"] != "Refunds or Adjustments"; line[m][0 if plus else 1] += v if plus else -v
        if m not in W: continue
        if plus: inc[r["sub"] or "Not sorted yet"] += v
        else:
            c = "Money back" if r["sub"] == "Refunds or Adjustments" else r["cat"] or "Not sorted yet"; out[c] -= v; below[c][r["sub"] or "Not sorted yet"] -= v
    n = len(win); wait = defaultdict(list)
    for r in R:
        if r["status"] in ledger.WAIT: wait[(group(r), r["cents"] > 0)].append(r)
    open_ = sorted([{"k": k, "in": p, "who": name(L[-1]), "text": L[-1]["text"][:90], "n": len(L), "card": all(map(spent, L)), "v": round(sum(abs(r["cents"]) for r in L) / 100, 2)} for (k, p), L in wait.items()], key=lambda x: -x["v"])
    reg = regular(R, last); year = (dt.date.fromisoformat(last) - dt.timedelta(365)).isoformat(); cover = defaultdict(list)
    for r in R:
        if r["cat"] == "Insurance" and r["date"] > year: cover[r["sub"]].append(r)
    return {"n": len(R), "first": first, "last": last, "months": n, "from": win[0], "to": win[-1], "line": [[m, round(a, 2), round(b, 2)] for m, (a, b) in line.items()][-24:], "in": round(sum(inc.values()) / n, 2), "out": round(sum(out.values()) / n, 2), "aside": round(aside / n, 2),
            "income": [[k, round(v / n, 2)] for k, v in inc.most_common()], "cats": [[k, round(v / n, 2)] for k, v in out.most_common() if v > 0], "subs": {c: [[s, round(v / n, 2)] for s, v in x.most_common() if v > 0] for c, x in below.items()}, "wait": open_[:40], "open": sum(len(L) for L in wait.values()), "regular": reg,
            "loans": loans(R), "plans": [x for x in reg if x["sub"] == "Funds and Shares"], "pension": [x for x in reg if x["sub"] == "Private Pension"], "rent": next((x for x in reg if x["sub"] == "Home Rent"), None),
            "cover": sorted([{"sub": s, "who": name(L[-1]), "year": round(-sum(r["cents"] for r in L) / 100, 2), "every": rhythm(L), "last": L[-1]["date"]} for s, L in cover.items()], key=lambda x: -x["year"]), "moves": sum(r["sub"] == "Bank Transfer" for r in R), "banks": sources(R)}


# ---------- after every new bank file ----------
def balances(c):
    """the balance of an account at the end of every month, counted from the one that was typed in and the payments"""
    R = _rows(); changed = False
    for i, b in (c.get("banks") or {}).items():
        L = [r for r in R if r["source"] == b["source"]]
        if not L: continue
        day = {}; total = 0
        for r in L: total += r["cents"]; day[r["date"]] = total
        at = lambda d: next((v for x, v in reversed(list(day.items())) if x <= d), 0); zero = round(b["v"] * 100) - at(b["day"]); end = max(L[-1]["date"][:7], b["day"][:7])
        E = {m: round((zero + at(book.end(m))) / 100, 2) for m in book.span(book.step(L[0]["date"][:7], -1), end)}
        if c["entries"].get(i) != E: c["entries"][i] = E; changed = True
    return changed


def extras(c):
    """extra payments of the loans that are learnt from the bank file"""
    X = None; changed = False
    for l in c["loans"].values():
        if l.get("how") != "bank" or not l.get("key"): continue
        X = X if X is not None else loans(_rows()); f = next((x for x in X if x["key"] == l["key"]), None) or next((x for x in X if x["key"].rsplit("|", 1)[0] == l["key"].rsplit("|", 1)[0]), None)
        if not f: continue
        o = {}
        for m, v in f["extra"]:
            if m > l["start"]: o[m] = round(o.get(m, 0) + v, 2)
        if o != l.get("once", {}): l["once"] = o; changed = True
    return changed


def sync():
    c = book.config()
    if any([balances(c), extras(c)]): store.save(paths.CONFIG, c)


# ---------- the list of trades ----------
def plans():
    """savings plans (SIPs): the same security for about the same sum in each of three months one after the other. Several plans of one fund, on different days or with different sums, are added up"""
    T, H, out, now = book.trades()["lots"], book.things(), [], dt.date.today()
    def window(M, m):
        """the purchases of month m that were there in both months before as well"""
        rest = [sorted(M.get(book.step(m, -i), []), key=lambda r: r[2]) for i in (1, 2)]; got = []
        for r in sorted(M.get(m, []), key=lambda r: -r[2]):
            hit = [min((x for x in L if abs(x[2] - r[2]) <= max(x[2], r[2]) * .1), key=lambda x: (abs(x[2] - r[2]), abs(int(x[0][8:]) - int(r[0][8:]))), default=None) for L in rest]
            if None in hit: continue
            for L, x in zip(rest, hit): L.remove(x)
            got.append(r)
        return got
    for k, L in T.items():
        if len(L) < 3 or k not in H: continue
        M = defaultdict(list)
        for r in L: M[r[0][:7]].append(r)
        m, this = max(M), now.isoformat()[:7]
        if months(m, now.isoformat()) > 2: continue
        got = window(M, m)
        if m == this:                                    # this month is not over: what came last month and is still due counts as well
            left = list(got)
            for r in window(M, book.step(m, -1)):
                x = next((x for x in left if abs(x[2] - r[2]) <= max(x[2], r[2]) * .1), None)
                if x: left.remove(x)
                elif int(r[0][8:]) + 7 >= now.day: got.append(r)
        if got: big = max(got, key=lambda r: r[2]); out.append({"isin": k, "name": H[k]["name"], "amount": sum(round(r[2]) for r in got), "day": min(28, int(big[0][8:])), "each": sorted([min(28, int(r[0][8:])), round(r[2])] for r in got)})
    return out


def plans_again():
    """what the app learned before is brought up to date with the newest purchases. New ones come in, except those the person said have ended"""
    c = book.config()
    if c.get("sample"): return
    new, no = {p["isin"]: p for p in plans()}, set(kept()["no"]); L = [new.pop(p["isin"], p) for p in c["plans"]] + [p for i, p in new.items() if i not in no]
    if kept().get("done") is not True and not c["plans"]: return   # the guided start asks first
    if L != c["plans"]: c["plans"] = L; store.save(paths.CONFIG, c)


def shares():
    D, T = store.load(paths.BROKER_DATA, None) or {"holdings": {}, "overall": {}}, book.trades(); days = sorted(r[0] for k in ("lots", "sells") for L in T[k].values() for r in L)
    if not days: return None
    o = D["overall"]; every = prices._all(); H = D["holdings"]; mine = [a["id"] for a in book.config()["accounts"] if a.get("from") == "trades"]; W = (store.load(paths.WORTH, None) or {"months": []})["months"]; flow = sorted([(r[0][:7], r[2]) for L in T["lots"].values() for r in L] + [(r[0][:7], -r[2]) for L in T["sells"].values() for r in L])
    line = [[m["m"], round(sum(m["bal"].get(a) or 0 for a in mine), 2), round(sum(v for d, v in flow if d <= m["m"]), 2)] for m in W if m["m"] >= days[0][:7]]
    return {"n": len(days), "first": days[0], "last": days[-1], "held": len(H), "gone": len(set(T["lots"]) - set(H)), "value": o.get("value", 0), "invested": o.get("invested", 0), "paid": round(sum(r[2] for L in T["lots"].values() for r in L), 2), "gain": (o.get("P") or {}).get("SI", {}).get("gain"), "xirr": (o.get("P") or {}).get("SI", {}).get("xirr"),
            "unpriced": sum(k not in every for k in H), "line": line, "top": [{"name": h["name"], "v": h["value"], "cost": h["invested"]} for h in sorted(H.values(), key=lambda h: -h["value"])[:12]], "plans": plans()}


# ---------- files ----------
OWN = "This is the invented household. A real file does not belong in it. Begin with your own figures first, under Settings."


def upload(name_, body, want="", word=""):
    """keeps one file in the inbox and says what it is. word: opens a locked PDF, only its text is kept, never the password"""
    if (store.load(paths.CONFIG, None) or {}).get("sample"): raise No(OWN)
    n = re.sub(r"[^\w .()-]+", "_", os.path.basename(str(name_ or "").replace("\\", "/"))).strip(" .")[-100:] or "file.csv"; end = os.path.splitext(n)[1].lower()
    if end == ".numbers": raise No("This is a Numbers file. In Numbers choose File, Export To, CSV or Excel, then choose that file.")
    if end == ".xls":
        from connectors import xls
        try: R = xls.rows(body)
        except PermissionError: raise No("This Excel file is locked with a password. Open it, save it without the password, and choose it again.")
        except ValueError: raise No("This older Excel file cannot be read. Open it, save it as .xlsx or CSV, and choose that one.")
        if not R: raise No("There is no table in this file.")
        body = tables.text(R); n = os.path.splitext(n)[0] + ".csv"; end = ".csv"
    if end in (".ods", ".xlsb"): raise No("This is a different kind of table. Save it as an Excel file (.xlsx) or as a CSV file, then choose that one.")
    if end in (".xlsx", ".xlsm"): body = tables.sheet(body); n = os.path.splitext(n)[0] + ".csv"; end = ".csv"
    was, note = False, ""
    lent = fd_text(body, word) if end == ".pdf" and body.startswith(b"%PDF") else ""
    if lent: body = lent.encode(); n = os.path.splitext(n)[0] + ".txt"; end = ".txt"; was = True  # a list of fixed deposits, wherever it was dropped
    if end == ".pdf" and want in ("bank", "any") and body.startswith(b"%PDF"):
        got = statement(body, word, want)
        if isinstance(got, dict): return got
        if got: body, note = got; n = os.path.splitext(n)[0][-80:] + " (PDF).csv"; end = ".csv"
    if end == ".pdf" and (want not in ("bank", "broker") or want == "broker" and land.code() == "IN"):
        from connectors import pdfwords
        if pdfwords.locked(body):
            try: t = pdfwords.text(body, word) if word else ""
            except pdfwords.Locked: return {"locked": "This password does not open it. Please try again."}
            except Exception: raise No("This locked PDF cannot be read. Open it, print it as a new PDF without the password, and choose that one.")
            if not word: return {"locked": "It opens only with a password. The letter or the e-mail that came with it says which one."}
            if len(re.sub(r"\W", "", t)) < 40: raise No("There is no text in this file, it may be a scanned picture.")
            c = funds_letter(t) if want in ("any", "broker") and land.code() == "IN" else None
            body = c or t.encode(); end = ".csv" if c else ".txt"; n = os.path.splitext(n)[0] + end
            if want == "broker" and not c: raise No("This is not the statement of CAMS or KFintech. Your broker offers a list of all trades as an Excel or CSV file.")
            was = not c
    letter = was or want in ("loan", "cover", "pension", "pay", "tax")
    if want == "any": letter = end == ".pdf" or was
    if end in (".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff", ".webp"): raise No("This is a picture. The app cannot read pictures, so please type the figures in.")
    if end == ".pdf" and body.startswith(b"%PDF") and want in ("any", "broker") and land.code() == "IN":
        t = funds_letter(body)
        if t: body = t; n = os.path.splitext(n)[0] + ".csv"; end = ".csv"; letter = False
    if end == ".pdf" and body.startswith(b"%PDF") and want in ("any", "broker") and land.code() == "DE":
        t = gold_letter(body)
        if t: body = t; n = os.path.splitext(n)[0] + ".csv"; end = ".csv"; letter = False
    if end == ".pdf" and not letter: raise No("This is a PDF. Your broker offers the same list as a CSV file, often under Export or Download.")
    if end not in ((".pdf", ".txt", ".csv") if letter else (".csv", ".txt")): raise No("Please choose a PDF, an Excel or a CSV file." if letter else "Please choose a CSV or an Excel file.")
    if not body.strip(): raise No("This file is empty.")
    if end != ".pdf" and b"\0" in body[:2000] and body[:2] not in (b"\xff\xfe", b"\xfe\xff"): raise No("This is not a CSV file.")
    if end == ".pdf" and not body.startswith(b"%PDF"): raise No("This is not a PDF file.")
    os.makedirs(paths.INBOX, exist_ok=True); p, k = os.path.join(paths.INBOX, n), 1
    while os.path.exists(p): k += 1; p = os.path.join(paths.INBOX, "%s (%d)%s" % (os.path.splitext(n)[0], k, end))
    with open(p + ".part", "wb") as f: f.write(body)
    os.replace(p + ".part", p); return {"file": os.path.basename(p), "size": len(body), "letter": was, "note": note}


def statement(body, word, want):
    """a bank statement as a PDF becomes a table. Returns (table, a remark), {"locked": ..} or None if it is something else"""
    from connectors import bank_pdf, pdfwords
    if pdfwords.locked(body) and not word:
        return {"locked": "It opens only with a password. The e-mail or the web page of your bank says which one, often it is made of your name and your date of birth, or your customer number."} if want == "bank" else None
    if want == "any" and land.code() == "IN" and not pdfwords.locked(body):
        from connectors import epf
        try:
            if epf.knows(pdfwords.text(body)): return None
        except Exception: pass
    try: L = pdfwords.lines(body, word)
    except pdfwords.Locked: return {"locked": "This password does not open it. Please try again."}
    except Exception as e:
        print("Statement:", type(e).__name__, flush=True)
        if want == "any": return None
        raise No("This PDF cannot be read. Your bank offers the same list as a CSV or Excel file, that one works.")
    scan = sum(len(w[2]) for l in L for w in l[2]) < 40
    if scan and not word:                                # only pictures: the Mac can recognise the text in them
        L = picture(body)
        if want == "any" and not (L and bank_pdf.STATEMENT.search("\n".join(" ".join(w[2] for w in l[2]) for l in L))): return None
    elif want == "any" and not bank_pdf.knows(L): return None
    if scan and not L: raise No("This PDF holds only a picture of the statement, without text. " + ("The Mac recognised nothing in it. " if sys.platform == "darwin" else "Only the Mac version can recognise text in pictures. ") + "Download the statement from the web page of your bank, as a PDF, CSV or Excel file.")
    import trouble
    try: R = bank_pdf.read(L, scan)
    except bank_pdf.No as e: trouble.keep("Statement does not add up", bank_pdf.shape(L)); raise No(str(e))
    except Exception as e: print("Statement:", type(e).__name__, flush=True); R = None
    if not R:
        trouble.keep("Unknown statement", bank_pdf.shape(L)); raise No("The app found no payments in this PDF. Your bank offers the same list as a CSV or Excel file, that one works.")
    say = ["The text was recognised in a picture. The sums agree with the printed ones, but please look over the names and the days"] if scan else [] if R["sure"] else ["This PDF shows no balance to check against, so please look over the payments"]
    if R["lost"]: say.append("the first payment is left out, because the PDF does not say if it came in or went out")
    return bank_pdf.table(R).encode(), ". ".join(x[0].upper() + x[1:] for x in say)


def picture(body):
    """the lines of a PDF that holds only pictures, [] where that is not possible"""
    from connectors import ocr
    import tempfile
    if sys.platform != "darwin": return []
    f = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    try:
        f.write(body); f.close(); return ocr.words(f.name)
    finally: os.remove(f.name)


def gold_letter(body):
    """the statement of a gold savings plan, as a table. None if it is something else"""
    from connectors import degussa, pdfwords
    try: t = pdfwords.text(body)
    except Exception: return None
    if not degussa.knows(t): return None
    R = degussa.read(t)
    if not R: raise No("This is a gold savings plan, but its lines do not add up to the printed weight, so nothing was taken over. Type the grams in under Add data.")
    return degussa.table(R).encode()


def passbook(p):
    """the passbook of the provident fund. Its own sums prove every figure, so it counts at once. None if it is something else"""
    from connectors import epf, pdfwords
    try: t = open(p, encoding="utf-8", errors="replace").read() if p.endswith(".txt") else pdfwords.text(p)
    except Exception: return None
    if not epf.knows(t): return None
    hand = " Please type the balance in, under Add data, EPF."
    if land.code() != "IN": raise No("This is a passbook of the EPFO, in rupees. Your figures are in euros, so please type the balance in under Add data.")
    if epf.old(t): raise No("This is the older form of the EPFO passbook. Download it again from the member page of the EPFO, or type the balance in under Add data, EPF.")
    R = epf.read(t)
    if not R: raise No("The figures of this passbook do not add up to its closing balance, so nothing was taken over." + hand)
    B, F = epf.months(R, dt.date.today())
    if not B: raise No("There is no balance in this passbook yet." + hand)
    c = book.config(); E = c.setdefault("epf", {}); i = E.get(R["who"]); A = {a["id"]: a for a in c["accounts"]}
    if i not in A:
        i = next((a["id"] for a in c["accounts"] if a["cls"] == "Bonds" and re.search(r"\bEPF\b|provident", a["name"], re.I) and not re.search(r"\bPPF\b|public", a["name"], re.I) and a["id"] not in E.values() and a.get("from") != "trades"), None)
    if not i:
        n = "EPF" if not any(x in A for x in E.values()) else "EPF, account %d" % (1 + sum(x in A for x in E.values()))
        i = book._id(n, set(A)); c["accounts"].append({"id": i, "name": n, "cls": "Bonds", "kind": "asset", "category": "Investments", "country": land.name(), "before": True})
    E[R["who"]] = i; T = c["entries"].setdefault(i, {}); last = R["years"][-1]; e = last["end"].isoformat()[:7]
    if not any(last["interest"][:2]) and T.get(e, 0) > B.get(e, 0): B.pop(e, None)   # a newer passbook knows the interest of this year already
    top = max(B)
    if e >= dt.date.today().isoformat()[:7]:             # the passbook of this year: a lower balance typed in for a later month was only a guess
        for k in [k for k in T if k > top and T[k] < B[top]]: T.pop(k)
    T.update(B); c.setdefault("paid", {}).setdefault(i, {}).update(F); m = max(B); book.keep(c)
    return {"name": next(a["name"] for a in c["accounts"] if a["id"] == i), "v": B[m], "month": m, "years": len(R["years"]), "months": len(F)}


def fd_text(body, word=""):
    """the text of a PDF that lists fixed deposits, "" if it is something else"""
    from connectors import fd, pdfwords
    try:
        if pdfwords.locked(body) and not word: return ""
        t = pdfwords.text(body, word); return t if fd.knows(t) else ""
    except Exception: return ""


def deposits(p):
    """the list of all fixed deposits. Its totals prove it, so it counts at once. None if it is something else"""
    from connectors import fd
    try:
        with open(p, "rb") as f: b = f.read()
        t = b.decode("utf-8", "replace") if p.endswith(".txt") else fd_text(b)
    except OSError: return None
    if not t or not fd.knows(t): return None
    if land.code() != "IN": raise No("This is a list of fixed deposits in rupees. Your figures are in euros, so please type the value in under Add data.")
    R = fd.read(t)
    if not R: raise No("The app knows this as a list of fixed deposits, but its lines do not add up to the printed total, so nothing was taken over. Please type the deposits in, under Add data.")
    c = book.config(); F = c.setdefault("fds", {}); A = {a["id"]: a for a in c["accounts"]}; now = dt.date.today(); new, sum_ = 0, 0
    for i in [i for i in F if i not in A]: F.pop(i)
    hand = [a["name"] for a in c["accounts"] if a["id"] not in F and a["kind"] == "asset" and re.search(r"\bFDs?\b|fixed deposit", a["name"], re.I)]
    title = lambda x: "Fixed deposit %s, until %s" % (x["end4"], dt.date.fromisoformat(x["end"]).strftime("%b %Y"))
    for x in R["list"]:
        i = next((i for i, o in F.items() if o["no"] == x["no"]), None)
        if not i:
            i = book._id("Fixed deposit " + x["end4"], set(A)); new += 1
            A[i] = {"id": i, "name": title(x), "cls": "Bonds", "kind": "asset", "category": "Investments", "country": land.name()}; c["accounts"].append(A[i])
        elif A[i]["name"] == title(F[i]): A[i]["name"] = title(x)
        c["entries"][i] = {x["start"][:7]: x["p"]}; F[i] = {**x, "who": R["who"]}; sum_ += fd.worth(x, now.isoformat()) or 0
    gone = [o for o in F.values() if o["who"] == R["who"] and not o.get("gone") and o["no"] not in {x["no"] for x in R["list"]}]
    for o in gone: o["gone"] = min(now.isoformat()[:7], o["end"][:7])
    book.keep(c); return {"n": len(R["list"]), "new": new, "v": round(sum_, 2), "gone": len(gone), "hand": hand[:1]}


def funds_letter(body):
    """the Consolidated Account Statement of all mutual funds, as a table. None if it is something else"""
    from connectors import cas, pdfwords
    t = body
    if isinstance(body, bytes):
        try: t = pdfwords.text(body)
        except Exception: return None
    if not cas.knows(t): return None
    R, bad, late = cas.read(t)
    if not R: raise No("There are no purchases in this statement. Ask CAMS or KFintech for the detailed one, with all transactions.")
    if bad: raise No("%d lines of this statement do not add up, so nothing was taken over. Please type these funds in, or bring the list of your broker." % bad)
    if late: raise No("This statement begins too late: you had units of %s before. Ask for it again, from before your first purchase." % late[0])
    return cas.table(R).encode()


def _place(f):
    p = os.path.join(paths.INBOX, os.path.basename(str(f)))
    if not os.path.isfile(p): raise No("This file is not in the inbox any more. Choose it again.")
    return p


def aside(p):
    """a file that is left out goes from the inbox into data/income/not used"""
    d = os.path.join(paths.INCOME, "not used"); os.makedirs(d, exist_ok=True); os.replace(p, os.path.join(d, os.path.basename(p)))


def columns(p):
    """the first lines of a file nobody knows, so the person can say what is what"""
    from connectors.common import read_csv_any
    L = [r for r in read_csv_any(p)[:60] if any(x.strip() for x in r)]
    if not L: return {"head": [], "rows": []}
    wide = max(len(r) for r in L); i = next(i for i, r in enumerate(L) if len(r) >= wide - 1); H = [x.strip()[:40] for x in L[i]]; return {"head": H, "rows": [[x.strip()[:40] for x in r] for r in L[i + 1:i + 4]], "guess": {"bank": bank_guess(H), "broker": broker_guess(H)}}


def bank_guess(H):
    """what the app can tell by itself about the columns of a bank it does not know"""
    from connectors import bank_csv
    names, L, o = bank_csv.taught(), [h.lower() for h in H], {}
    for k in ("date", "desc", "cpty", "debit", "credit", "amount"):
        i = next((L.index(n) for n in names[k] if n in L and H[L.index(n)] not in o.values()), None)
        if i is not None and not (k == "amount" and {"debit", "credit"} & set(o)): o[k] = H[i]
    return o


def broker_guess(H):
    from connectors import broker_csv
    return {k: H[i] for k, i in broker_csv._cols(H).items() if i is not None and k in ("date", "isin", "qty", "amount", "name", "type")}


def read(f, want=""):
    """takes one file of the inbox into the book"""
    import connectors, shutil, time
    p = _place(f); k = tables.kind(p) if want == "any" and connectors.whose(p) != "broker_csv" else ""
    if k: return table(p, k)
    kind = connectors.whose(p)
    if kind == "broker_csv":
        n = book.broker_file(p)
        if n is None: return {"ask": "broker", **columns(p)}
        d = os.path.join(paths.BROKER, "imported"); os.makedirs(d, exist_ok=True); shutil.move(p, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p))); portfolio.look(); return {"kind": "broker", "new": n}
    if want == "broker": return {"ask": "broker", **columns(p)}
    r = ledger.bring([p]) if kind == "bank_csv" or want == "bank" else {"bad": [f]}
    if r.get("say"): aside(p); raise No(r["say"])
    if r["bad"] and want == "any": return tables.ask(p)
    if r["bad"]: return {"ask": "bank", **columns(p)}
    with ledger.db() as c: x = c.execute("select rows,new,dup from payment_import order by id desc limit 1").fetchone()
    if not x["rows"]: raise No("There is no payment in this file.")
    return {"kind": "bank", "new": x["new"], "rows": x["rows"], "same": x["dup"]}


def table(p, kind):
    """insurances, pensions or loans, one in each row. The file is put away as soon as it is understood"""
    import shutil, time
    r = tables.read(p, kind)
    if "table" in r: d = os.path.join(paths.DATA, "letters"); os.makedirs(d, exist_ok=True); shutil.move(p, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p)))
    return r


def letter(f, kind):
    """reads a letter and puts it away. The figures go back to the page, where the person looks at them first"""
    import shutil, time
    q = _place(f); x = deposits(q) if q.lower().endswith((".txt", ".pdf")) else None
    if x: d = os.path.join(paths.DATA, "letters"); os.makedirs(d, exist_ok=True); shutil.move(q, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(q))); return {"kind": "fd", "fd": x}
    if kind not in ("loan", "cover", "pension", "pay", "tax", "any"): raise No("This is not possible here.")
    p = _place(f)
    if p.lower().endswith(".csv"): return table(p, kind)
    if kind in ("any", "pension"):
        x = passbook(p)
        if x: d = os.path.join(paths.DATA, "letters"); os.makedirs(d, exist_ok=True); shutil.move(p, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p))); return {"kind": "epf", "epf": x}
    if kind in ("any", "tax", "pay"):
        try: x = tax.look(p, kind == "tax")
        except tax.No as e: raise No(str(e))
        if x and kind == "pay": raise No("This is a tax paper, not a payslip. Bring it on the page Add data.")
        if x: d = os.path.join(paths.DATA, "letters"); os.makedirs(d, exist_ok=True); shutil.move(p, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p))); return {"kind": "tax", **x}
    if kind == "any":
        try: kind = letters.about(p)
        except letters.No: kind = ""
        if not kind: return {"pick": True}
    d = os.path.join(paths.DATA, "letters"); os.makedirs(d, exist_ok=True); q = os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p)); shutil.move(p, q)
    try: x = letters.read(q, kind)
    except letters.No as e: raise No(str(e))
    if kind == "loan" and _rows():
        pay = x["found"].get("payment"); L = loans(_rows()); taken = {l.get("key") for l in book.config()["loans"].values()}; m = next((l for l in L if l["key"] not in taken and pay and abs(l["pay"] - pay) < 1), None)
        if m: x["found"]["key"] = m["key"]
    return {"kind": kind, **x}


def teach(j):
    """the person says which column is which"""
    from connectors import bank_csv, broker_csv
    c = {k: str(v) for k, v in (j.get("columns") or {}).items() if v}
    if j.get("kind") in tables.WORDS: p = _place(j.get("file")); tables.teach(p, j["kind"], c, j.get("bare")); return table(p, j["kind"])
    if j.get("kind") == "broker":
        if not {"date", "qty", "amount"} <= set(c) or not ({"isin", "name"} if land.code() == "IN" else {"isin"}) & set(c): raise No("Choose the columns for day, units, amount, and the name of the fund or share." if land.code() == "IN" else "Choose the columns for day, ISIN, units and amount.")
        for k, v in c.items(): broker_csv.teach(k, v)
    else:
        if not {"date", "desc"} <= set(c) or not ({"amount", "debit", "credit"} & set(c)): raise No("Choose the columns for day, text and amount. If money out and money in stand in two columns, choose those two.")
        for k, v in c.items(): bank_csv.teach(k, v)
    return read(j.get("file"), j.get("kind") or "bank")


# ---------- decisions ----------
def kept():
    s = {"step": 0, "no": [], "seen": [], "done": False, "v": 2, **({"v": 1, **k} if (k := store.load(KEPT, None)) else {})}
    if s["v"] < 2: s["step"] += bool(s["step"]); s["v"] = 2  # since 0.5 the guided start begins with the AI
    return s


PAY = os.path.join(paths.DATA, "settings", "pay.json")
def slips(): return store.load(PAY, None) or {}


def pay(j):
    """one payslip, read or typed in. One a month and employer"""
    S = slips(); k = str(j.get("of") or "")
    if j.get("drop"): S.pop(str(j["drop"]), None); store.save(PAY, S); return
    if not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", k): raise No("Which month is it for?")
    v = {q: j[q] for q in ("gross", "net", "tax", "social", "paid") if j.get(q)}
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 < x < 1e7 for x in v.values()): raise No("Check the amounts.")
    if not v.get("gross") or not v.get("net"): raise No("The pay before and after tax is needed.")
    if v["net"] > v["gross"]: raise No("The pay after tax is higher than the pay before tax. Are they the wrong way round?")
    by = " ".join(str(j.get("by") or "").split())[:40]; S[k + "|" + by.lower()] = {"of": k, "by": by, "cur": "INR" if j.get("cur") == "INR" else "EUR", **v}; store.save(PAY, S)


def loan(j):
    """a loan from what is owed today. The way there is counted back, month by month"""
    n = lambda k, d=0: j.get(k) if isinstance(j.get(k), (int, float)) and not isinstance(j.get(k), bool) else d
    owed, rate, pay = n("owed"), n("rate", None), n("payment")
    if owed <= 0: raise No("What do you still owe? It stands in the last letter of the bank.")
    if rate is None or not 0 <= rate <= 30: raise No("Check the interest, in percent a year.")
    if pay <= owed * rate / 1200: raise No("The instalment is smaller than the interest. The loan would never end.")
    R = _rows(); f = next((x for x in loans(R) if x["key"] == j.get("key")), None) if R else None; now = dt.date.today().isoformat()[:7]; start = str(j.get("since") or (book.step(f["first"], -1) if f else book.step(now, -1)))
    if not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", start) or start >= now: raise No("Choose a month in the past for the beginning.")
    how = j.get("how") if j.get("how") in ("year", "hand", "bank") else "hand"; once = {}; every = {}
    if how == "year":
        if n("extra") <= 0: raise No("How much do you pay extra every year?")
        every = {"%02d" % int(j.get("in") or 12): n("extra")}
    if f:
        for m, v in f["extra"]:
            if m > start and not (how == "year" and m[5:] in every): once[m] = round(once.get(m, 0) + v, 2)
    b, m = owed, now
    while m > start: b = (b + every.get(m[5:], 0) + once.get(m, 0) + pay) / (1 + rate / 1200); m = book.step(m, -1)
    book.account({"name": j.get("name"), "kind": j.get("kind") if j.get("kind") in ("loan", "debt") else "loan", "month": start, "amount": round(b, 2), "rate": rate, "payment": pay, "until": j.get("until") or None, "extra": n("extra") if how == "year" else None, "in": j.get("in"), "max": n("max") or None})
    c = book.config(); i = c["accounts"][-1]["id"]; l = c["loans"][i]; l.update(how=how, once=once, subs=[f["sub"]] + (["Extra Repayment"] if f["extra"] else []) if f else [], **({"key": f["key"]} if f else {}), **kept_words({"bank": j.get("by"), "no": j.get("no")}, "bank", "no")); c["entries"].setdefault(i, {})[now] = owed; store.save(paths.CONFIG, c); extras(c); book.keep(c); return i


def loan_change(j):
    """how extra payments are kept: every year, typed in, or learnt from the bank file. add, drop: one that was paid"""
    c = book.config(); l = c["loans"].get(str(j.get("id")))
    if not l: raise No("This loan does not exist any more.")
    if j.get("how") in ("year", "hand", "bank"):
        l["how"] = j["how"]
        if j["how"] == "year":
            if not isinstance(j.get("extra"), (int, float)) or not 0 < j["extra"] < 1e8: raise No("How much do you pay extra every year?")
            l["extra"] = {"%02d" % int(j.get("in") or 12): j["extra"]}
        else: l["extra"] = {}
        if j["how"] == "bank":
            f = next((x for x in loans(_rows()) if x["key"] == l.get("key")), None) or (loans(_rows()) or [None])[0]
            if f: l["key"] = l.get("key") or f["key"]
    if j.get("add"):
        m, v = book._month(j["add"][0]), book._sum(j["add"][1], "amount", .01)
        if m <= l["start"]: raise No("The loan began later.")
        l.setdefault("once", {})[m] = round(l.get("once", {}).get(m, 0) + v, 2); c["entries"].get(j["id"], {}).pop(m, None)
        for k in [k for k in c["entries"].get(j["id"], {}) if k > m]: c["entries"][j["id"]][k] = max(0, round(c["entries"][j["id"]][k] - v, 2))
    if j.get("drop"): l.get("once", {}).pop(str(j["drop"]), None)
    extras(c); book.keep(c)


def account(j):
    """the account a bank file came from. The balance of every month follows from the one of today"""
    s = next((x for x in sources(_rows()) if x["source"] == j.get("source")), None)
    if not s: raise No("There is no file of this account.")
    v = j.get("amount")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 1e9: raise No("Check the balance.")
    c = book.config(); n = " ".join(str(j.get("name") or s["name"]).split())[:60]; i = s["id"]
    if not i: i = book._id(n, {a["id"] for a in c["accounts"]}); c["accounts"].append({"id": i, "name": n, "cls": "Cash", "kind": "asset", "category": "Savings", "country": land.name(), "from": "bank"})
    c.setdefault("banks", {})[i] = {"source": s["source"], "day": s["last"], "v": v}; balances(c); book.keep(c)


def kept_words(j, *K):
    """what is only kept to look it up: a number of a contract, a note, a month"""
    o = {k: " ".join(str(j.get(k) or "").split())[:120] for k in K}
    for k in ("since", "until", "cancel"):
        if o.get(k) and not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", o[k][:7]): raise No("Check the months.")
        if o.get(k): o[k] = o[k][:7]
    return {k: v for k, v in o.items() if v}


def insure(j):
    """an insurance: what it pays (into the pension file, where the page looks), what it costs if no payment shows it, and who it is"""
    n = " ".join(str(j.get("own") or j.get("name") or "").split())[:40]; by = " ".join(str(j.get("by") or "").split())[:40]; was = str(j.get("was") or "")
    if not n: raise No("Which insurance is it?")
    v = {k: j.get(k) for k in ("sum", "month", "year", "first") if j.get(k)}
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 < x < 1e9 for x in v.values()): raise No("Check the amounts.")
    more = kept_words(j, "no", "every", "since", "until", "cancel", "can", "note"); s = store.load(SETTING, {})
    if not was and any(x["name"] == n for x in s.get("covers", [])) and j.get("new"):
        if not by or any(x["name"] == n and x.get("by", "").lower() == by.lower() and x.get("no", "") == more.get("no", "") for x in s["covers"]): raise No("This insurance is here already. Press it to change it, or type in another company.")
        n = ("%s, %s" % (n, by))[:40]
    if was and was != n: uninsure(was); s = store.load(SETTING, {})
    before = {} if was or j.get("new") else next((x for x in s.get("covers", []) if x["name"] == n), {})  # a new letter keeps what was typed in before
    L = [x for x in s.get("covers", []) if x["name"] != n]
    L.append({**before, "name": n, "by": by, **{k: v[k] for k in ("year", "first") if k in v}, **more}); s["covers"] = L
    if by: s.setdefault("by", {})[n] = by
    store.save(SETTING, s); p = store.load(PENSION, None) or {"asOf": dt.date.today().isoformat()}; P = [x for x in p.get("protect", []) if x["name"] != n]
    if "sum" in v or "month" in v: P.append({"name": n, "by": by or n, **({"month": v["month"], "note": "Every month", "short": "Every month"} if "month" in v else {"sum": v["sum"], "note": "Paid once", "short": "Paid once"}), **({"until": str(j["until"])[:7]} if j.get("until") else {"end": ""})})
    p["protect"] = P; store.save(PENSION, p)


def uninsure(n):
    s = store.load(SETTING, {}); s["covers"] = [x for x in s.get("covers", []) if x["name"] != n]; store.save(SETTING, s); p = store.load(PENSION, None)
    if p: p["protect"] = [x for x in p.get("protect", []) if x["name"] != n]; store.save(PENSION, p)


def pension(j):
    """two sums stand in the letter of every state pension: what is earned already, and what comes if nothing changes. Others are added as a sum a month"""
    ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e7; when = lambda m: bool(re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(m or ""))); p = store.load(PENSION, None) or {"protect": []}; now = dt.date.today()
    if j.get("eps"):  # the pension of the provident fund in India: basic pay times years, divided by 70
        y, w, s = j.get("years"), j.get("basic"), j.get("start")
        if not ok(y) or y > 50: raise No("How many years have you paid in so far?")
        if not ok(w) or not w: raise No("What is your basic pay a month?")
        if not when(s) or s <= now.isoformat()[:7]: raise No("When does it begin? A month in the future, usually the month you turn 58.")
        p["state"] = {"by": land.look()["pension"], "eps": True, "basic": w, "start": s, "points": y, "value": round(min(w, land.look()["ceiling"]) / 70, 4), "perYear": 1, "base": []}
    elif j.get("name"):
        if not ok(j.get("month")) or not j["month"]: raise No("How much is it a month?")
        n = " ".join(str(j["name"]).split())[:40]; p["more"] = [x for x in p.get("more", []) if x["name"] != n] + [{"name": n, "month": j["month"], **({"start": j["start"]} if when(j.get("start")) else {}), **({"pay": j["pay"]} if ok(j.get("pay")) and j["pay"] else {}), **kept_words(j, "by", "no", "note")}]
    elif j.get("drop"): p["more"] = [x for x in p.get("more", []) if x["name"] != j["drop"]]
    else:
        a, b, s = j.get("earned"), j.get("later"), j.get("start")
        if not ok(a) or not ok(b) or not b: raise No("Type in both sums of the letter.")
        if a > b: raise No("What you have earned already is not more than what comes later.")
        if not when(s) or s <= now.isoformat()[:7]: raise No("When does it begin? A month in the future.")
        p["state"] = {"by": "State pension", "letter": True, "start": s, "points": a, "value": 1, "perYear": round((b - a) / max(1 / 12, months(now.isoformat(), s) / 12), 4), "base": []}
    p["asOf"] = now.isoformat(); store.save(PENSION, p)


def assign(j):
    """one answer for all open payments of the same shop, and a rule for the next ones"""
    k, plus, s = str(j.get("k")), bool(j.get("in")), str(j.get("sub")); old = j.get("old"); n = 0
    with ledger.LOCK, ledger.db() as c:
        kind = c.execute("select kind from category where sub=?", (s,)).fetchone()
        if not kind: raise No("This category does not exist.")
        L = [r for r in c.execute("select * from payment where status<>?", (ledger.OUT,)).fetchall() if (r["cents"] > 0) == plus and group(r) == k and (r["status"] in ledger.WAIT if old is None else r["sub"] == old)]
        if kind[0] == "Not Reported":
            if L and all(map(spent, L)): raise No("A payment by credit card is spending. Choose what it was for.")
            L = [r for r in L if not spent(r)]
        for r in L: n += c.execute("update payment set sub=?,status='OK',note='' where id=?", (s, r["id"])).rowcount
    q = ledger.key({"cpty": L[-1]["partner"], "desc": L[-1]["text"]}) if L else None
    if q:
        try: ledger.rule_save({"text": q[1][:80], "applies": q[0], "action": "Categorise", "sub": s, "note": ""})
        except ledger.No: pass
    sync(); return n


def act(j):
    do = j.get("do"); s = kept()
    if j.get("file") and do != "drop" and (store.load(paths.CONFIG, None) or {}).get("sample"): raise No(OWN)
    if do == "read": return read(j.get("file"), j.get("want") or "")
    if do == "drop":
        aside(_place(j.get("file"))); return {"ok": True}
    if do == "teach": return teach(j)
    if do == "pay": pay(j); return state()
    if str(do).startswith("tax."):
        try: return tax.act(j)
        except tax.No as e: raise No(str(e))
    if do == "letter": return letter(j.get("file"), j.get("kind"))
    if do == "category": cats.add(j); return state()
    if do == "category.drop": cats.drop(j); return state()
    if do == "reopen": s.update(step=0, done=False); store.save(KEPT, s); return state()
    if do == "sort": n, left = sort(); sync(); book.roll(); return {"sorted": n, "open": left}
    if do == "prices": lost = [] if (store.load(paths.CONFIG, None) or {}).get("sample") else portfolio.renew(); portfolio.look(); plans_again(); book.roll(); return {"lost": lost}
    if do == "assign": return {"n": assign(j), **state()}
    if do == "step": s["step"] = max(0, min(20, int(j.get("n") or 0))); s["done"] = bool(j.get("done")) or s["done"]; store.save(KEPT, s); return state()
    if do == "tick":
        k = str(j.get("k"))[:120]; s["no"] = [x for x in s["no"] if x != k] + ([] if j.get("on") else [k]); store.save(KEPT, s); return state()
    if do == "plans":
        c = book.config(); have = {p["isin"]: p for p in c["plans"]}; have.update({p["isin"]: p for p in plans()}); c["plans"] = [p for i, p in have.items() if i not in s["no"]]; store.save(paths.CONFIG, c); return state()
    if do == "loan": loan(j)
    elif do == "loan.change": loan_change(j)
    elif do == "bank": account(j)
    elif do == "insure": insure(j)
    elif do == "insure.drop": uninsure(str(j.get("name")))
    elif do == "pension": pension(j)
    elif do in ("account", "value"): getattr(book, do)(j)
    elif do == "account.remove": book.remove(j.get("id"))
    else: raise No("This is not possible here.")
    return state()


def state():
    c = book.config(); p = store.load(PENSION, None) or {}; s = store.load(SETTING, {}); keys = {l.get("key") for l in c["loans"].values()}
    with ledger.db() as q: cats = [[r[0], r[1], r[2]] for r in q.execute("select cat,sub,kind from category order by kind='Expense', cat, sub")]
    inbox = [n for n in sorted(os.listdir(paths.INBOX)) if not n.startswith(".") and not n.endswith(".part")] if os.path.isdir(paths.INBOX) else []
    return {**kept(), "money": look(), "shares": shares(), "taken": sorted(k for k in keys if k), "loans": [{"id": a["id"], "name": a["name"], "kind": "loan" if a["cls"] == "Home Mortgage" else "debt", **{k: c["loans"][a["id"]].get(k) for k in ("rate", "payment", "until", "how", "extra", "once", "key", "start", "bank", "no")}} for a in c["accounts"] if a["id"] in c["loans"]],
            "things": [{"id": a["id"], "name": a["name"], "cls": a["cls"], "from": a.get("from"), "v": max(c["entries"].get(a["id"], {"": 0}).items())[1]} for a in c["accounts"] if a["id"] not in c["loans"]], "covers": s.get("covers", []), "protect": p.get("protect", []), "pension": p.get("state"), "more": p.get("more", []), "cats": cats, "inbox": inbox, "own": [x[1] for x in cats if x[1] not in OURS], "sample": bool(c.get("sample"))}
