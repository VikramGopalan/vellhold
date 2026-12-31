"""tax_file.py: files about tax, from Germany and India. Works on the plain text of a file, so a scan reads the same way after the text recognition
  kind(text)   wage (Lohnsteuerbescheinigung), salary (Form 16, Form 130), letter (Einkommensteuerbescheid), broker (Steuerbescheinigung of a bank), itr (Indian return or its receipt), gains (capital gains statement), "" for anything else
  read(text)   [record, ...]: {"what", "year", ..., "sure": the sums of the file itself prove what was read}"""
import re
from .common import num
WORD = {"wage": "Wage tax certificate", "letter": "Letter of the tax office", "broker": "Tax certificate of a bank", "itr": "Tax return", "gains": "Capital gains statement", "salary": "Salary certificate (Form 16 or 130)"}
FLAT = str.maketrans("äöüßé", "aouse")
flat = lambda t: re.sub(r"[^a-z0-9]", "", t.lower().translate(FLAT))
M = r"-?\d{1,3}(?:\.\d{3})*,\d\d|-?\d+,\d\d"   # 1.234,56
INR = r"\d[\d,]*(?:\.\d+)?"


def kind(t):
    f = flat(t[:60000])
    if re.search(r"lohnsteuerbescheinigungfur20\d\d|certificateofwagetaxdeductionfor20\d\d", f) and re.search(r"bruttoarbeitslohn|grosswage", f): return "wage"
    if "festgesetztwerden" in f and "steuerabzugvomlohn" in f and "bescheid" in f: return "letter"
    if "steuerbescheinigung" in f and "kapitalertragsteuer" in f and re.search(r"kalenderjahr20\d\d", f) and "anlagekap" in f: return "broker"
    if re.search(r"formno?(?:16|130)(?!\d)", f) and re.search(r"taxdeductedatsource|deductionoftaxatsource", f) and "salary" in f: return "salary"
    if "indianincometaxreturnacknowledgement" in f or "acknowledgementnumber" in f and "individualsandhufs" in f and "schedulecg" in f: return "itr"
    if re.search(r"capitalgains?(?:account)?(?:statement|report|summary)", f) and re.search(r"longtermcapitalgain", f) and re.search(r"(?:fy|financialyear)20\d{4}", f): return "gains"
    return ""


def guess(t):
    """a scan that cannot be read well: its title is enough to show the form for it"""
    f = flat(t[:60000]); y = re.search(r"(?:lohnsteuerbescheinigung|bescheid)fur(20\d\d)", f)
    return ("wage" if "lohnsteuerbescheinigungfur" in f else "letter" if "einkommensteuer" in f and "finanz" in f else "", y.group(1)) if y else ("", "")


def wage(t):
    y = re.search(r"(?:f.r|for)\s+(20\d\d)", t); p = re.search(r"(\d\d\.\d\d\.)(?:20\d\d)?\s*-\s*(\d\d\.\d\d\.)", t)
    if not y: return []
    # what stands between one name and the next belongs to the first. DATEV leaves out the comma: 97.88596 is 97.885,96
    S = [("gross", r"Bruttoarbeitslohn|Gross wage"), ("tax", r"Einbehaltene Lohnsteuer von 3|Withheld wage tax from 3"), ("soli", r"Einbehaltener Solidarit\S+ von 3|Withheld solidarity surcharge from 3"), ("church", r"Einbehaltene Kirchensteuer des Arbeitnehmers von 3|Withheld church tax (?:of (?:the )?employee )?from 3"), ("church3", r"Einbehaltene Kirchensteuer des Ehegatten\S* von 3"), ("", r"Einbehaltene Kirchensteuer|withheld church"),
         ("gross2", r"10\.\s*(?:Erm..igt besteuerter Arbeitslohn|Multiannual tax reduced wage)"), ("", r"11\.\s*(?:Einbehaltene|Withheld)"),  # pay for several years or a compensation: it is not in line 3, but it is pay
         ("tax2", r"Einbehaltene Lohnsteuer von 9|Withheld wage tax from 9"), ("soli2", r"Einbehaltener Solidarit\S+\s+von 9|Withheld solidarity surcharge from 9")]
    P = sorted((m.start(), -len(k), k) for k, r in S for m in re.finditer(r, t)); P = [(a, k) for n, (a, _, k) in enumerate(P) if not n or P[n - 1][0] != a]; out = {}
    for i, (a, k) in enumerate(P):
        if not k or k in out: continue
        s = t[a:P[i + 1][0] if i + 1 < len(P) else a + 160][:420]; s = "\n".join(s.split("\n")[:7 if k == "gross" else 5 if k == "gross2" else 4])
        v = re.search(r"(?<![\d.,/*-])(\d{1,3}(?:\.\d{3})*,\d\d|\d+,\d\d|\d{1,3}(?:\.\d{3})*\d\d)[ ]*$", s, re.M)
        if v: x = v.group(1); out[k] = num(x) if "," in x else int(x.replace(".", "")) / 100
    if not out.get("gross") or "tax" not in out: return []
    out["gross"] = round(out["gross"] + out.get("gross2", 0), 2)
    by = re.search(r"(?:^|\s)((?:[A-Z][\w&.-]*\s){1,4}?(?:Limited|GmbH|Inc\.|AG|SE|Ltd\.?|KG))(?=[\s,*]|$)", t); d = re.search(r"\b(?:Datum|Date|Sendedatum|Transmission date)\W{1,4}(\d\d)\.(\d\d)\.(20\d\d)", t)
    r = {"what": "wage", "by": " ".join(by.group(1).split()) if by else "", "day": "-".join(reversed(d.groups())) if d else "", "year": y.group(1), "from": p.group(1) if p else "", "to": p.group(2) if p else "", "gross": out["gross"], "tax": round(out["tax"] + out.get("tax2", 0), 2), "soli": round(out.get("soli", 0) + out.get("soli2", 0), 2), "church": round(out.get("church", 0) + out.get("church3", 0), 2)}
    return [{**r, "sure": bool(p) and 0 <= r["tax"] < r["gross"] * .5 and r["soli"] <= r["tax"] * .056 and r["church"] <= r["tax"] * .1 + 1}]


def broker(t):
    y = re.search(r"Kalenderjahr\s+(20\d\d)", t); L = t.split("\n")
    def v(name, no=None):
        for l in L:
            m = re.search(name + r".*?(" + M + r")(?:\s*(?:EUR|€))?(?:\s*Zeilen? .*)?\s*$", l)
            if m and not (no and re.search(no, l)): return num(m.group(1))
    tax, soli, church, base = v("Kapitalertragsteuer", "Kirchensteuer|Solidarit"), v("Solidarit.tszuschlag"), v("Kirchensteuer") or 0, v("H.he der Kapitalertr.ge")
    if not y or tax is None or base is None: return []
    b = re.search(r"((?:[A-ZÄÖÜ][\w-]+ ){0,3}Bank)(?: GmbH| AG| Aktiengesellschaft| SE)", t); free = v(r"Sparer-Pauschbetrag\w*") or 0; abroad = v("angerechneten ausl.ndischen Steuer") or 0; soli = soli or 0
    return [{"what": "broker", "year": y.group(1), "bank": b.group(1) if b else "Bank", "tax": tax, "soli": soli, "church": church, "base": base, "gain": v("Gewinn aus Aktienver.u.erungen") or 0, "free": free, "abroad": abroad,
             "sure": any(abs((max(0, base - free) - 4 * abroad) / (4 + k) - tax) < 1.5 for k in ((.08, .09) if church else (0,))) and abs(tax * .055 - soli) < .02}]


def clean(t):
    """what the text recognition of a scan leaves behind: "808, 17", "43.737,00z" with a mark of the paper on it, "483,8" with the last figure hidden under one ("483,8?")"""
    t = re.sub(r"(\d), (\d\d)(?!\d)", r"\1,\2", t); t = re.sub(r"(\d),(\d{3},\d)", r"\1.\2", t); t = re.sub(r"\b(\d{1,3})[,.](\d{5})(?:[^\x00-\x7f€]\S*)?(?=\s|$)", r"\1.\2", t); t = re.sub(r"(\d,\d\d)[^\x00-\x7f€]\S*", r"\1", t); return re.sub(r"(\d,\d)[^\x00-\x7f€]\S*", r"\1?", t)


def letter(t):
    """one record for every year. The first page of a year has the sums, the pages after it say what the tax was for"""
    t = clean(t); out, L = [], t.split("\n"); at = [i for i, l in enumerate(L) if "festgesetztwerden" in flat(l)]; AMT = r"-?\d{1,3}(?:\.?\d{3})*,\d[\d?](?!\d)"; known = {}
    for n, i in enumerate(at):
        a = max(at[n - 1] + 25 if n else 0, i - 40); z = max(i + 5, (at[n + 1] - 28) if n + 1 < len(at) else len(L)); est = lambda l: re.findall(r"\b[Ee][Ss][Tt] ?(20\d\d)\b", l) if "Rt." in l or re.fullmatch(r"\s*[Ee][Ss][Tt] ?20\d\d\s*", l) else []
        own = next((est(l)[0] for l in L[i:z] if est(l)), "")  # the foot of every page names its year: pages of another year do not belong here
        if own: z = next((k for k in range(i, z) if est(L[k]) and est(L[k])[0] != own), z)
        B = L[i:z]; text = "\n".join(L[a:z]); hole = lambda x: x.endswith("?"); val = lambda x: num(x.replace("?", "0"))
        def cash(name, S=B, k=30): return next((x for l in S[:k] if name in flat(l) for x in [re.findall(AMT, l)] if x), [])
        def fill(x, *more):
            """an amount whose last figure is hidden: the sums of the letter, or the same amount in another place, know it"""
            if not hole(x): return val(x)
            near = lambda v: v is not None and -.001 < abs(v) - abs(val(x)) < .095 and (v < 0) == x.startswith("-")
            same = {num(q) for q in re.findall(AMT, text) if not hole(q) and near(num(q))} | {v for v in known.values() if near(v)}; same = {round(v, 2) for v in more if near(v)} or same
            return same.pop() if len(same) == 1 else None
        y = [own] if own else re.findall(r"Bescheid\D{0,12}(20\d\d)", text); d = re.findall(r"vom\s*(\d\d)[.,](\d\d)[.,]\s?(20\d\d)", "\n".join(l for l in L[a:z] if "ndere" not in l)) or re.findall(r"\b(\d\d)\.(\d\d)\.(20\d\d)\b", "\n".join(L[a:i]))
        head = [flat(l) for l in L[max(a, i - 6):i + 1]]; three = any("zinsen" in l for l in head); S = cash("festgesetztwerden"); church = any("kirchensteuer" in l for l in head) and len(S) == 3 + three; rows = cash
        if church:  # the last column is church tax. It is read for itself, the rest of the letter then looks like any other
            Q = [rows(w, k=k) for w, k in (("festgesetztwerden", 30), ("steuerabzugvomlohn", 30), ("kapitalertragsteuer", 6), ("verbleibendesteuer", 30))]; full = lambda X: len(X) >= 3; C3 = [val(X[-1]) if full(X) and not hole(X[-1]) else 0.0 for X in Q]; proved = full(Q[0]) and full(Q[1]) and abs(C3[0] - C3[1] - C3[2] - C3[3]) < .02
            def cash(name, S=B, k=30): X = rows(name, S, k); return X[:-1] if len(X) >= 3 else X
        else: C3 = [0.0] * 4; proved = not any("kirchensteuer" in l for l in head)
        S, W, K, V = cash("festgesetztwerden"), cash("steuerabzugvomlohn"), cash("kapitalertragsteuer", k=6), cash("verbleibendesteuer")
        if not y or not S or not W: continue
        y = max(set(y), key=y.count); first = lambda X: X[0] if X else "0,00"; last = lambda X: X[-1] if len(X) > 1 else "0,00"
        def column(q):
            """tax, wage tax, capital tax and what is left: when one of them is hidden, the three others give it"""
            X = [q(S), q(W), q(K), q(V)]; h = [k for k in range(4) if hole(X[k])]; v = [None if hole(x) else val(x) for x in X]
            if len(h) == 1:
                k = h[0]; v[k] = {0: lambda: v[1] + v[2] + v[3], 1: lambda: v[0] - v[2] - v[3], 2: lambda: v[0] - v[1] - v[3], 3: lambda: v[0] - v[1] - v[2]}[k](); v[k] = fill(X[k], v[k])
            return [round(x, 2) if x is not None else None for x in v]
        less, paid, had = cash("mithinsindzuwenig", k=45), cash("ausgezahlt", k=45), cash("bereitsgetilgt", k=45)
        if V and hole(V[-1]) and len(less) == len(V) and paid and not hole(less[-1] + paid[-1]): v = fill(V[-1], round(val(less[-1]) - val(paid[-1]) + val(last(had)), 2)); V[-1] = V[-1] if v is None else ("%.2f" % v).replace(".", ",")  # what was left, seen from the account
        A, Z = column(first), column(last); safe = len(V) > 0 and len(S) > 1 and None not in A + Z; A, Z = ([val(q(X)) if v is None else v for v, X in zip(C, (S, W, K, V))] for C, q in ((A, first), (Z, last))); f = lambda x: x or 0
        inter = f(fill(S[1])) if len(S) == 3 else f(fill(V[1])) if three and len(V) == 3 else 0
        cap = next(([int(x.replace(".", "")) for x in m.groups()] for l in B for m in [re.search(r"versteuern nach.*?(?<![\d.])(\d{1,3}(?:\.\d{3})*)\s+(\d{1,3}(?:\.\d{3})*)\s*$", l)] if m and "tarif" not in l and int(m.group(2).replace(".", "")) <= int(m.group(1).replace(".", "")) * .25 + 1), None)
        kids = next((int(m.group(1).replace(".", "")) for l in B for m in [re.search(r"(?:dazu Kinder|Kindergeld.*geboren).*?(?<![\d.])(\d{1,2}\.\d{3}|\d{3})\s*$", l)] if m), 0); gross = next((int(m.group(1).replace(".", "")) for l in B for m in [re.search(r"Bruttoarbeitslohn.*?(\d{2,3}\.\d{3})\s*$", l)] if m), 0)
        pay = cash("nochzuzahlen", k=45); open_ = val(less[0]) - val(pay[0]) if less and pay and not hole(less[0]) and not hole(pay[0]) else None
        got = [fill(x, *([open_] if open_ is not None and len(less) > 1 else [])) for x in cash("anrechnungvonguthaben", k=45)]; gave = [(q.group(1), fill(q.group(2))) for l in B[:45] for q in [re.search(r"(?:Einkommensteuer|Solid\S*Zu\S*)\s*(?:E[Ss]t)?\s*(20\w\w)\D*?(" + AMT + r")\s*$", l)] if q]; whole = None not in got + [v for _, v in gave]
        ok = safe and abs(A[0] - A[1] - A[2] - A[3]) < .02 and abs(Z[0] - Z[1] - Z[2] - Z[3]) < .02
        rest = [int(x.replace(".", "")) for l in B for x in re.findall(r"^\s*verbleiben (\d{1,3}(?:\.\d{3})*)\s*$", l)]; adds = cap and any(abs(r + cap[1] + kids - A[0]) < 1.5 for r in rest if A[0] is not None)  # income tax, capital tax and child benefit make the tax set
        day = "-".join(reversed(max(set(d), key=d.count))) if d else ""; moved = round(sum(f(v) for v in got) - sum(f(v) for _, v in gave), 2)
        if got and got[0]: known[y] = got[0]
        out.append({"what": "letter", "year": y, "day": day, "tax": f(A[0]), "soli": f(Z[0]), "church": C3[0], "wageChurch": C3[1], "bankChurch": C3[2], "int": inter, "wage": f(A[1]), "wageSoli": f(Z[1]), "bank": f(A[2]), "bankSoli": f(Z[2]), "cap": cap[1] if cap else 0, "base": cap[0] if cap else 0, "kids": kids, "gross": gross,
                    "moved": moved, "sure": bool(ok and proved and day and whole and (adds or not cap and "32d" not in text))})
    return out


def itr(t):
    n = lambda s: float(s.replace(",", "")) if s else None; g = lambda r: (re.findall(r, t, re.M | re.I) or [None])[0]
    ay = g(r"in assessment year (20\d\d-\d\d) \(1d") or g(r"^\s*(20\d\d-\d\d)\s*$") or g(r"\b(20[2-9]\d-\d\d)\b"); d = g(r"Date of filing\s*:\s*(\d\d?-[A-Za-z]{3}-20\d\d)"); pan = g(r"\bPAN\W+([A-Z]{5}\d{4}[A-Z])\b") or g(r"\b([A-Z]{5}\d{4}[A-Z])\b")
    form = g(r"^14 Aggregate liability.*?(" + INR + r")\s*$") is not None
    if form: tax, paid, back = n(g(r"^14 Aggregate liability.*?\s(" + INR + r")\s*$")), n(g(r"^e Total Taxes Paid.*?\s(" + INR + r")\s*$")), n(g(r"^17 Refund.*?\s(" + INR + r")\s*$"))
    else: tax, paid = n(g(r"Total tax, interest and Fee payable \d+ (" + INR + ")")), n(g(r"Taxes Paid \d+ (" + INR + ")")); q = g(r"\(\+\) ?Tax Payable ?/ ?\(-\) ?Refundable \(\d+-\d+\) \d+ (\(-\)|\(\+\))? ?(" + INR + ")"); back = n(q[1]) if q and q[0] == "(-)" else 0.0
    if not ay or tax is None or paid is None: return []
    long, short = (n(g(r"^\w+ Total Long.?term \(b.*?\s(" + INR + r")\s*$")), n(g(r"^v Total Short term.*?\s(" + INR + r")\s*$"))) if form else (None, None); back = back or 0.0
    import datetime as dt
    try: day = dt.datetime.strptime(d, "%d-%b-%Y").date().isoformat()
    except (TypeError, ValueError): day = ""
    return [{"what": "itr", "ay": ay, "year": str(int(ay[:4]) - 1), "day": day, "tax": tax, "held": paid, "back": back, "gain": long, "short": short, "pan": (pan or "")[-4:], "sure": bool(day) and abs(paid - tax - back) <= 10}]


def salary(t):
    """the certificate of an Indian employer. Its form differs from program to program, so the person always looks at the figures"""
    n = lambda *R: next((float(m[-1].replace(",", "")) for r in R for m in [re.findall(r + r"[^\n\d]*(?:\(?\d{1,2}(?:-\d{1,2})?\)?(?![\d,.])[^\n\d,]{0,12})?(?:₹|Rs\.?)?\s*(\d[\d,]*\.\d\d|\d{1,3}(?:,\d{2,3})+)", t, re.I)] if m), None)
    y = re.search(r"tax year\D{0,20}(20\d\d)\s*-\s*(?:20)?\d\d", t, re.I); a = re.search(r"assessment year\D{0,20}(20\d\d)\s*-\s*(?:20)?\d\d", t, re.I); y = int(y.group(1)) if y else int(a.group(1)) - 1 if a else 0
    by = re.search(r"((?:[A-Z][\w&.'-]* ){1,6}(?:(?:PRIVATE |Private |PVT\.? |Pvt\.? )?(?:LIMITED|Limited|LTD\.?|Ltd\.?)|LLP|BANK|Bank))(?!\w)", t)
    r = {"what": "salary", "year": str(y) if y else "", "by": " ".join(by.group(1).split())[:40] if by else "", "gross": n(r"total amount of salary received from current employer", r"gross salary", r"amount paid/?credited"), "tax": n(r"total amount of tax deducted", r"amount of tax deducted", r"tax deducted at source u/s \S+", r"net tax payable")}
    return [{**r, "sure": False}] if y or r["gross"] else []


def gains(t):
    fy = re.search(r"(?:\bFY|Financial Year)\W{0,6}(20\d\d)\s*-\s*(?:20)?(\d\d)\b", t, re.I); L = re.search(r"Long[- ]Term Capital Gains?\W{0,4}(?:₹|Rs\.?|INR)?\s*(-?" + INR + ")", t, re.I); K = re.search(r"Short[- ]Term Capital Gains?\W{0,4}(?:₹|Rs\.?|INR)?\s*(-?" + INR + ")", t, re.I); pan = re.search(r"PAN\s+\**([0-9]{3}[A-Z])", t)
    if not fy or not L: return []
    MON = "JanFebMarAprMayJunJulAugSepOctNovDec"; D = []
    for a in re.finditer(r"([A-Z][a-z]{2}), \d\d (20\d\d)", t.split("TRANSACTIONS")[-1]): D.append("%s-%02d" % (a.group(2), MON.index(a.group(1)) // 3 + 1))
    sold = sorted({m for m in D[1::2]}) if len(D) % 2 == 0 else []; n = lambda m: float(m.group(1).replace(",", "")) if m else None; S = re.findall(r"^Total ₹?\s*(-?" + INR + r") ₹?\s*(-?" + INR + r")\s*$", t, re.M)
    return [{"what": "gains", "ay": "%d-%02d" % (int(fy.group(1)) + 1, int(fy.group(2)) + 1), "year": fy.group(1), "gain": n(L), "short": n(K), "sold": sold, "pan": pan.group(1) if pan else "", "sure": bool(S) and abs(float(S[-1][1].replace(",", "")) - n(L)) < .01}]


def read(t):
    k = kind(t); return {"wage": wage, "letter": letter, "broker": broker, "itr": itr, "gains": gains, "salary": salary}[k](t) if k else []
