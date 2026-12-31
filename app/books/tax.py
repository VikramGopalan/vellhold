"""tax.py: what was really paid, year by year, and whether the tax office, the certificates and the bank say the same.
data/settings/tax.json keeps every paper as one record, read from a file or typed in: {"papers": [{"id", "what", "year", ...}], "of": {payment: year}}. Everything else is worked out from them.
Refunds and later payments come live from Income and Expenses, the pay of a year without a certificate from the payslips, sales from the trades.
  look(path)   what a paper says. Nothing counts before the person has seen it        take(j)   keeps one. A question comes back when two papers speak of the same thing
  all()        for the app window          compare()   the comparisons for links.py
A year is the calendar year in Germany, and the year from April to March in India, named by the year in which it begins."""
import datetime as dt, itertools, os, re, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book, land, ledger, paths, store
from connectors import tax_file as reader

FILE, LOCK = os.path.join(paths.DATA, "settings", "tax.json"), threading.RLock()
REFUND, PAID = "Tax Refund", "Taxes"
OFFICE = re.compile(r"finanzamt|finanzkasse|einkommen|est[- ]?ver|steuernummer|solidarit|income ?tax|itd|cbdt|advance tax|self.?assess|\btax\b", re.I)
OTHER = re.compile(r"grundsteuer|hundesteuer|kfz|kraftfahrz|umsatzsteuer|gewerbesteuer|property|house tax|road|vehicle|municipal|professional tax|\bgst\b", re.I)
WORD = {**reader.WORD, "back": "Refund or payment"}
MINE = {"DE": ("wage", "letter", "broker", "back"), "IN": ("salary", "itr", "gains", "back")}
# what every paper keeps: money unless it stands in WORDS. True: it has to be there
KEEP = {"wage": {"gross": 1, "tax": 1, "soli": 0, "church": 0, "by": 0, "a": 1, "z": 1, "day": 0}, "salary": {"gross": 1, "tax": 1, "by": 0, "day": 0},
        "letter": {"day": 1, "tax": 1, "soli": 0, "church": 0, "wage": 0, "wageSoli": 0, "wageChurch": 0, "bank": 0, "bankSoli": 0, "bankChurch": 0, "cap": 0, "base": 0, "int": 0, "kids": 0, "moved": 0},
        "broker": {"by": 1, "tax": 1, "soli": 0, "church": 0, "base": 0, "gain": 0, "free": 0}, "itr": {"day": 1, "tax": 1, "held": 1, "back": 0, "cap": 0, "gain": 0, "short": 0, "pan": 0}, "gains": {"gain": 0, "short": 0}, "back": {"day": 1, "v": 1}}
NAME = {"gross": "The pay of the year", "tax": "The tax", "by": "The name", "day": "The day", "held": "The taxes paid", "v": "The amount", "a": "The first month", "z": "The last month"}


class No(Exception): pass


def data(): return {"papers": [], "of": {}, **(store.load(FILE, None) or {})}
def r2(v): return round(float(v or 0), 2)
def near(a, b, n=.011): return abs((a or 0) - (b or 0)) <= n
def trio(p, k=""): return [r2(p.get(x)) for x in ((k, k + "Soli", k + "Church") if k else ("tax", "soli", "church"))]
def label(y): return "%s-%02d" % (y, (int(y) + 1) % 100) if land.code() == "IN" else str(y)
def year_of(day): return str(int(day[:4]) - (land.code() == "IN" and day[5:7] < "04"))
def money(v): return "%s %s" % ("{:,.2f}".format(v), "€" if land.code() == "DE" else "₹")
def say_day(d): return "%d %s" % (int(d[8:]), dt.date.fromisoformat(d).strftime("%B %Y"))


# ---------- reading ----------
def words(path):
    from connectors import ocr, pdfwords
    from connectors.common import pdf_text
    if not path.lower().endswith(".pdf"): return open(path, "rb").read().decode("utf-8", "replace"), False
    for f in (pdfwords.text, pdf_text):
        try: t = f(path) or ""
        except Exception: t = ""
        if len(t.split()) >= 25: return t, False
    try: return ocr.text(path) or "", True
    except Exception: return "", True


def what(t, scan):
    k, y = reader.kind(t), ""
    if not k and scan: k, y = reader.guess(t)
    return k, y


def look(path, sure=False):
    """{"tax": [record, ...]} for a tax paper, None for anything else. sure: the person says it is one"""
    t, scan = words(path); t = reader.clean(t) if scan else t; k, y = what(t, scan)
    if not k: return {"tax": [], "scan": scan} if sure else None
    if k not in MINE[land.code()]: raise No("This is an Indian tax paper. Your app is set to Germany and counts in euros, so it cannot be added here." if land.code() == "DE" else "This is a German tax paper. Your app is set to India and counts in rupees, so it cannot be added here.")
    try: R = getattr(reader, k)(t)
    except Exception as e: print("Tax paper:", type(e).__name__, flush=True); R = []
    out = []
    for r in R or [{"what": k, "year": y or reader.guess(t)[1], "sure": False}]:
        r = {**r, "sure": bool(r.get("sure")) and (not scan or k == "letter")}
        if k == "wage": r.update(a=int((r.pop("from", "") or "0.0.")[3:5] or 0) or 1, z=int((r.pop("to", "") or "0.0.")[3:5] or 0) or 12)
        if k == "broker": r["by"] = r.pop("bank", "")
        r.pop("ay", None); out.append({q: v for q, v in r.items() if v not in (None, "")})
    return {"tax": out, "scan": scan}


# ---------- keeping ----------
def clean(r):
    k = r.get("what")
    if k not in MINE[land.code()]: raise No("This paper is not known.")
    y = str(r.get("year") or "")
    if not re.fullmatch(r"20\d\d", y): raise No("Choose the year.")
    if int(y) > dt.date.today().year: raise No("This year has not begun yet.")
    o = {"what": k, "year": y}
    for q, need in KEEP[k].items():
        v = r.get(q)
        if q in ("by", "pan"): v = " ".join(str(v or "").split())[:40] if q == "by" else str(v or "")[-4:]
        elif q == "day":
            try: v = dt.date.fromisoformat(str(v)).isoformat() if v else ""
            except ValueError: raise No("Check the day.")
            if v > dt.date.today().isoformat(): raise No("This day is still to come.")
        elif v is None: pass
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 1e9 or v != v: raise No("%s is not a number." % NAME.get(q, "One of the sums"))
        elif q in ("a", "z"): v = max(1, min(12, int(v)))
        elif v < 0 and q not in ("v", "back", "gain", "short", "moved", "int"): raise No("%s cannot be below zero." % NAME.get(q, "One of the sums"))
        if need and v in (None, ""): raise No("%s is missing." % NAME.get(q, "A sum"))
        if v not in (None, ""): o[q] = v
    if k == "wage" and o["a"] > o["z"]: raise No("The first month comes after the last one.")
    if k in ("wage", "salary") and o["tax"] >= max(1, o["gross"]): raise No("The tax is higher than the pay. Are they the wrong way round?")
    if k == "back" and not o["v"]: raise No("Type in the amount.")
    if k == "gains" and o.get("gain") is None and o.get("short") is None: raise No("Type in at least one gain.")
    if k in ("letter", "itr") and (o.get("cap") or 0) > o["tax"] + 1: raise No("The part on gains is higher than the whole tax.")
    return o


def firm(p): return re.sub(r"[^a-z0-9]", "", str(p.get("by") or "").lower())[:6]
def same(a, b):
    """the same paper once more. The name can be written in another way, and a certificate has no day of its own that counts"""
    for q in KEEP[a["what"]]:
        x, y = a.get(q), b.get(q)
        if q in ("by", "pan") or q == "day" and a["what"] not in ("back", "letter"): continue
        if q == "day" and x != y or q != "day" and not near(x, y): return False
    return a["what"] != "broker" or firm(a) == firm(b)


def place(P, o, how):
    """one paper among the others. An employer or the office can correct a paper later: the newer one takes the place of the older one, they never count together.
    Returns the words for the person, or the question as [words, ways]"""
    S = [p for p in P if p["what"] == o["what"] and p["year"] == o["year"]]; ways = lambda new, both: [["new", new], ["both", both]]
    if any(same(p, o) for p in S): return "same"
    if o["what"] == "back" or how == "both": o["who"] = max([p.get("who", 0) for p in S] + [0]) + 1 if o["what"] in ("letter", "itr") else 0; P.append(o); return "added"
    if o["what"] in ("wage", "salary"):
        twin = next((p for p in S if (p.get("a"), p.get("z")) == (o.get("a"), o.get("z")) and (not firm(p) or not firm(o) or firm(p) == firm(o))), None)
        if twin and not how:
            if twin.get("day") and o.get("day") and twin["day"] != o["day"] and firm(twin) and firm(o):
                if o["day"] < twin["day"]: return "old"
                how = "new"
            else:  # without a date: the one that fits what the tax office counted
                L = next((p for p in P if p["what"] == "letter" and p["year"] == o["year"]), None)
                if L:
                    rest = sum(p["tax"] for p in S if p is not twin); a, b = abs(rest + o["tax"] - (L.get("wage") or 0)), abs(rest + twin["tax"] - (L.get("wage") or 0)); c = abs(rest + twin["tax"] + o["tax"] - (L.get("wage") or 0))
                    if c < 4: P.append(o); return "added"
                    if min(a, b) < 3 < max(a, b):
                        if b < a: return "old"
                        how = "new"
            if not how: return ["There is a certificate for the same months already, with %s tax. This one says %s. Which is right?" % (money(twin["tax"]), money(o["tax"])), ways("Only this one is right", "Both count, they belong to two people")]
        if twin: P.remove(twin)
        P.append(o); return "new" if twin else "added"
    if o["what"] in ("letter", "itr"):
        twin = next((p for p in S if p["day"] == o["day"]), None) or max(S, key=lambda p: p["day"], default=None)
        if twin and o["what"] == "itr" and twin.get("pan") and o.get("pan"):
            mine = [p for p in S if p.get("pan") == o["pan"]]
            if not mine: how = "both"
            else: twin, how = max(mine, key=lambda p: p["day"]), "new"
            if how == "both": o["who"] = max(p.get("who", 0) for p in S) + 1; P.append(o); return "added"
        if twin and not how: return ["There is a %s for this year already, of %s. Does this one of %s belong to the same person?" % ("letter" if o["what"] == "letter" else "return", say_day(twin["day"]), say_day(o["day"])), ways("Yes, the newer one counts", "No, it belongs to another person")]
        if twin: o["who"] = twin.get("who", 0)
        if twin and twin["day"] == o["day"]: P.remove(twin); P.append(o); return "new"
        P.append(o); return "old kept" if twin and o["day"] < twin["day"] else "new" if twin else "added"
    twin = next((p for p in S if o["what"] == "gains" or firm(p) == firm(o)), None)
    if twin and not how: return ["There is one of %s for this year already. Which is right?" % (twin.get("by") or "a broker") if o["what"] == "broker" else "There is a statement for this year already. Which is right?", ways("Only this one is right", "Both count")]
    if twin: P.remove(twin)
    P.append(o); return "new" if twin else "added"


def take(j):
    o = clean(j.get("rec") or {}); old = str((j.get("rec") or {}).get("id") or "")
    with LOCK:
        T = data(); P = [p for p in T["papers"] if p["id"] != old]; was = next((p for p in T["papers"] if p["id"] == old), None)
        a = place(P, o, j.get("how") or None)
        if isinstance(a, list): return {"why": a[0], "ways": a[1]}
        t = "%s %s" % (WORD[o["what"]], label(o["year"]))
        if a in ("same", "old"): return {"said": "%s is here already" % t if a == "same" else "%s: a newer one is here already, nothing changed" % t, "new": 0}
        o["id"] = old if was else "t%d" % (T.get("n", 0) + 1); T["n"] = T.get("n", 0) + (not was); o["name"] = (was or {}).get("name") or str(j.get("file") or "")[:80]
        if was and "who" in was: o.setdefault("who", was["who"])
        T["papers"] = P; keep(T); return {"said": t + {"new": ": this one counts now", "old kept": ": kept, the newer one counts"}.get(a, " is in"), "new": 1}


def keep(T):
    os.makedirs(os.path.dirname(FILE), exist_ok=True); store.save(FILE, T)
    try: os.chmod(FILE, 0o600)
    except OSError: pass


def drop(k):
    with LOCK: T = data(); T["papers"] = [p for p in T["papers"] if p["id"] != str(k)]; keep(T)


def belongs(j):
    """the person says for which year a refund or a payment was"""
    y = str(j.get("year") or "")
    if y != "no" and not re.fullmatch(r"20\d\d", y): raise No("Choose the year.")
    with LOCK: T = data(); T["of"][str(j.get("key"))[:40]] = y; keep(T)


# ---------- what follows from the papers ----------
def guess_year(text, day):
    """the year a payment is for: written in its text, or else the one before"""
    if land.code() == "IN":
        m = re.search(r"\bAY\D{0,4}(20\d\d|\d\d(?=\s*-?\s*\d\d))", text, re.I) or re.search(r"\b(20\d\d)\s*-\s*\d\d(?!\d)", text)
        if m: return str(int(m.group(1)[-2:]) + 1999)
        return str(int(year_of(day)) - (0 if re.search(r"advance", text, re.I) else 1))
    m = re.search(r"VERANL\.? ?(?:20)?(\d\d)\b", text, re.I) or re.search(r"zuschlag\s*(?:20)(\d\d)\b", text, re.I) or re.search(r"(?:einkommensteuer|income tax|\bESt|tax refund|erstattung)\D{0,40}20(\d\d)\b", text, re.I)
    return "20" + m.group(1) if m else str(int(day[:4]) - (0 if re.search(r"vorausz|\bVZ\b", text, re.I) else 1))


def moves(T=None):
    """[[day, amount, year, "bank" | "typed", key]]: plus came from the tax office, minus went to it"""
    T = T or data(); typed = [p for p in T["papers"] if p["what"] == "back"]; out = []
    with ledger.db() as c: R = [[r[0], r[1] / 100, r[2] + " " + (r[3] or ""), "p%s" % r[4]] for r in c.execute("select date,cents,text,partner,id from payment where sub in (?,?) order by date,id", (REFUND, PAID))]
    for d, v, t, k in R:
        if not (v > 0 or OFFICE.search(t)) or OTHER.search(t): continue
        x = next((p for p in typed if near(p["v"], v) and abs((dt.date.fromisoformat(p["day"]) - dt.date.fromisoformat(d)).days) <= 45), None)
        if x: typed.remove(x)
        y = T["of"].get(k) or (x["year"] if x else guess_year(t, d))
        if y != "no": out.append([d, v, y, "bank", k])
    return sorted(out + [[p["day"], p["v"], p["year"], "typed", p["id"]] for p in typed])


def reach():
    """the first and the last day of the bank files"""
    with ledger.db() as c: return tuple(x or "" for x in c.execute("select min(date),max(date) from payment where source not like 'Credit Card%'").fetchone())


def parted(L, v):
    """which certificates the tax office has counted: (those, the others). Not every one has to be in a return"""
    if not L or not v: return [], L
    if len(L) <= 8:
        for n in range(len(L), 0, -1):
            for S in itertools.combinations(L, n):
                if abs(sum(sum(trio(p)) for p in S) - v) <= 1.01 * n + 1: return list(S), [p for p in L if p not in S]
    return L, []


def slips():
    import learn
    out = {}
    for s in learn.slips().values():
        if s.get("cur", "EUR") == land.look()["cur"]: out.setdefault(year_of(s["of"] + "-01"), []).append(s)
    return out


def sales():
    """[[day, code, name, gain, tax kept]] of every sale. The units bought first are sold first, in both countries"""
    T, H = book.trades(), book.things(); tax = {(r[0], r[1]): r[2] for r in T.get("taxed") or []}; out = []
    for k, S in T["sells"].items():
        x = H.get(k) or {}
        if x.get("kind") in ("Gold", "Metal"): continue
        for r, cost, n in book.fifo(T["lots"].get(k, []), S)[1]: out.append([r[0], k, x.get("name") or k, None if n > 1e-6 else r2(r[2] - cost), tax.get((r[0], k))])
    return sorted(out, reverse=True)


def year(y, T, M, S, sold):
    P = [p for p in T["papers"] if p["year"] == y]; of = lambda k: [p for p in P if p["what"] == k]; m = [a for a in M if a[2] == y]; back, later = r2(sum(a[1] for a in m if a[1] > 0)), r2(-sum(a[1] for a in m if a[1] < 0))
    C = of("wage") + of("salary"); B = of("broker"); L = {}; sl = S.get(y) or []
    for p in sorted(of("letter") + of("itr"), key=lambda p: p["day"]): L[p.get("who", 0)] = p
    L = list(L.values()); held = r2(sum(sum(trio(p)) for p in C)); cut = r2(sum(sum(trio(p)) for p in B)) if B else r2(sum(s[4] or 0 for s in sold if year_of(s[0]) == y)); gross = r2(sum(p["gross"] for p in C)) or None
    o = {"y": y, "t": label(y), "gross": gross, "back": back, "later": later, "soli": 0, "church": 0, "int": 0, "moved": 0, "kids": 0, "letter": "", "office": bool(L), "slips": [[p.get("by") or "", p.get("a") or 0, p.get("z") or 0, r2(sum(trio(p)))] for p in sorted(C, key=lambda p: p.get("a") or 0)], "months": 0, "extra": 0}
    if L and L[0]["what"] == "letter":
        full = [sum(p.get(k) or 0 for p in L) for k in ("tax", "soli", "church")]; cap = sum(p.get("cap") or 0 for p in L); capS = int(round(cap * 5.5, 4)) / 100 if full[1] else 0; capC = r2(cap * full[2] / full[0]) if full[0] else 0
        _, out = parted(C, sum(sum(trio(p, "wage")) for p in L)); _, left = parted(B, sum(sum(trio(p, "bank")) for p in L)); more, gmore = r2(sum(sum(trio(p)) for p in out)), r2(sum(sum(trio(p)) for p in left)) if B else 0 if cap else cut
        A = [p for p in P if p["what"] == "letter"]
        o.update(how="letter", letter=max(p["day"] for p in L), soli=r2(full[1] - capS), church=r2(full[2] - capC), gains=r2(cap + capS + capC + gmore), pay=r2(sum(full) - cap - capS - capC + more), held=held or r2(sum(sum(trio(p, "wage")) for p in L)), extra=more,
                 due=r2(sum(sum(trio(p, "wage")) + sum(trio(p, "bank")) - sum(trio(p)) for p in L) + sum((p.get("moved") or 0) - (p.get("int") or 0) for p in A)), int=r2(sum(p.get("int") or 0 for p in A)), moved=r2(sum(p.get("moved") or 0 for p in A)), kids=r2(sum(p.get("kids") or 0 for p in L)), base=r2(sum(p.get("base") or 0 for p in L)) or None)
        cut = min(cut or r2(sum(sum(trio(p, "bank")) for p in L)), o["gains"])
    elif L:
        cap = sum(p.get("cap") or 0 for p in L); paid = r2(sum(p["held"] for p in L)); _, out = parted(C, sum(p["held"] for p in L)) if len(C) > len(L) else ([], []); more = r2(sum(p["tax"] for p in out))
        o.update(how="letter", letter=max(p["day"] for p in L), gains=r2(cap), pay=r2(sum(p["tax"] for p in L) - cap + more), held=min(held, paid + more) or paid, extra=more, due=r2(sum(p.get("back") or 0 for p in L))); cut = 0
    elif C: o.update(how="bank" if m else "open", held=held, pay=r2(held - back + later), gains=cut, soli=r2(sum(p.get("soli") or 0 for p in C)) if not m else 0)
    elif any(s.get("tax") for s in sl): held = r2(sum(s.get("tax") or 0 for s in sl)); o.update(how="slips", held=held, pay=r2(held - back + later), gains=cut, gross=r2(sum(s["gross"] for s in sl)), months=len({s["of"] for s in sl}))
    else: o.update(how="only", held=0, pay=later if not back else 0, gains=cut)
    G = of("gains") + [p for p in L if p["what"] == "itr" and (p.get("gain") is not None or p.get("short") is not None)]
    if G: q = of("gains") or G; o["long"], o["short"] = r2(sum(p.get("gain") or 0 for p in q)), r2(sum(p.get("short") or 0 for p in q))
    o["cut"], o["on"] = cut, ("Shares sold, interest and dividends" if any((p.get("gain") or 0) > 0 for p in B) else "Interest, dividends and gains") if o["gains"] else ""
    if B and not o.get("base"): o["base"] = r2(sum(max(0, (p.get("base") or 0) - (p.get("free") or 0)) for p in B)) or None
    if B: o["free"] = r2(sum(p.get("free") or 0 for p in B))
    return o


def all(today=None):
    today = today or dt.date.today().isoformat(); T = data(); M = moves(T); S = slips(); sold = sales(); now = year_of(today)
    Y = {p["year"] for p in T["papers"]} | {m[2] for m in M} | {y for y, L in S.items() if any(s.get("tax") for s in L)} | {year_of(s[0]) for s in sold if s[4]}
    out = [year(y, T, M, S, sold) for y in sorted(Y) if y <= now]
    return {"years": [r for r in out if r["how"] != "only" or r["pay"] or r["gains"]], "bare": [r["t"] for r in out if r["how"] == "only" and r["back"]], "moves": M, "sales": sold[:400], "now": now, "names": WORD, "kinds": MINE[land.code()],
            "papers": sorted(T["papers"], key=lambda p: (p["year"], p.get("day") or ""), reverse=True)}


# ---------- the comparisons ----------
def compare(end=""):
    """for links.py: (tax office and bank, tax office and certificates, payslips and certificates)"""
    T = data(); M = moves(T); first, last = reach(); S = slips(); bank, cert, slip = [], [], []; rup = land.code() == "IN"
    for y in sorted({p["year"] for p in T["papers"]}):
        P = [p for p in T["papers"] if p["year"] == y]; L = {}; C = [p for p in P if p["what"] in ("wage", "salary")]; B = [p for p in P if p["what"] == "broker"]; m = [a for a in M if a[2] == y]
        for p in sorted((p for p in P if p["what"] in ("letter", "itr")), key=lambda p: p["day"]): L[p.get("who", 0)] = p
        L = list(L.values()); A = [p for p in P if p["what"] == "letter"]
        if L:
            day = max(p["day"] for p in L); fit = first and first <= day and (dt.date.fromisoformat(day) + dt.timedelta(60)).isoformat() <= last
            if rup: due, got = r2(sum(p.get("back") or 0 for p in L)), r2(sum(a[1] for a in m if a[1] > 0)); ok = due - 1 <= got <= due * 1.12 + 1; why = "With interest for the time it took" if ok and got > due + 1 else ""
            else: due, got = r2(sum(sum(trio(p, "wage")) + sum(trio(p, "bank")) - sum(trio(p)) for p in L) + sum((p.get("moved") or 0) - (p.get("int") or 0) for p in A)), r2(sum(a[1] for a in m)); ok = near(due, got, .021); why = ""
            if abs(due) >= .5 or m: bank.append([y, due, got if m else None, "ok" if ok else "differs" if fit or m else "waits", label(y) + ("" if ok or m else ". Nothing found in Income and Expenses" if fit else ". The bank file does not reach there") + (". " + why if why else "")])
        if L and not rup:
            for X, k, n in ((C, "wage", "Tax kept from your pay"), (B, "bank", "Tax kept by your bank")):
                b = r2(sum(sum(trio(p, k)) for p in L))
                if X and b: U, out = parted(X, b); a = r2(sum(sum(trio(p)) for p in U)); cert.append([y, a, b, "ok" if abs(a - b) <= 1.01 * len(U) + 1 else "differs", n + (". The office counts whole euros" if .005 <= abs(a - b) <= 1.01 * len(U) + 1 else "") + (". %d more not in the letter" % len(out) if out else "")])
        if C:
            months = ["%s-%02d" % (y, n) for n in range(1, 13)] if not rup else ["%s-%02d" % (y, n) for n in range(4, 13)] + ["%d-%02d" % (int(y) + 1, n) for n in range(1, 4)]
            if not rup: months = months[min(p["a"] for p in C) - 1:max(p["z"] for p in C)]
            X = [s for s in S.get(y) or [] if s["of"] in months]
            if len({s["of"] for s in X}) == len(months) and any(s.get("tax") for s in X): a, b = r2(sum(s.get("tax") or 0 for s in X)), r2(sum(sum(trio(p)) for p in C)); slip.append([y, a, b, "ok" if abs(a - b) <= 1.01 else "differs", label(y)])
    return bank, cert, slip


def act(j):
    do = j.get("do")
    if do == "tax.take": return take(j)
    if do == "tax.drop": drop(j.get("id")); return {}
    if do == "tax.year": belongs(j); return {}
    raise No("This is not possible here.")
