"""bank.py: reads bank statements (CSV) and finds a category for each payment. It keeps nothing and holds no figures.
parse_statement: comes from connectors/bank_csv.py
Categoriser: first the rules, then the same text or partner in the past, then similar texts. OK is sure, Check is a guess, Review is unknown
Deduper: finds payments that are there already, also when they were split"""
from __future__ import annotations
import csv, datetime as dt, hashlib, math, os, re
from collections import Counter, defaultdict
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from connectors.bank_csv import Foreign, parse_date, parse_number, parse_statement, raw_key
_UML = str.maketrans({"Ä": "AE", "Ö": "OE", "Ü": "UE", "ß": "SS",
                      "ä": "AE", "ö": "OE", "ü": "UE"})


_NOISE = [
    r"FOLGENR\.?.*$", r"VERFALLD\.?.*$", r"KARTENNR\.?\s*\d+",
    r"\d{1,4}[./-]\d{1,2}[./-]\d{2,4}(T\d{2}:\d{2}(:\d{2})?)?",   # dates
    r"\d{1,2}\.\d{2}\s+\d{1,2}\.\d{2}",                             # "28.07 18.44"
    r"DER EINZUG ERFOLGT IM NAMEN.*$",
    r"AENDERUNGEN GANZ BEQUEM.*$",
    r"IBAN:\s*\S+", r"BIC:\s*\S+",
]


_STOP = {"DEU", "DE", "GMBH", "CO", "KG", "AG", "SE", "UND", "U", "THE",
         "IHR", "IHRE", "EINKAUF", "BEI", "AN", "REFERENZ", "SAGT", "DANKE",
         "EUR", "LUX", "IND", "BW", "BY", "NW", "BE", "FIL", "PP", "WWW",
         "SEPA", "DAUERAUFTRAG", "VERTRAG", "LIMITED", "MBH", "E", "V",
         "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY",
         "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
         "JANUAR", "FEBRUAR", "MAERZ", "MAI", "JUNI", "JULI", "OKTOBER",
         "DEZEMBER"}


def norm_tokens(text: str) -> list[str]:
    s = str(text or "").translate(_UML).upper()
    s = re.sub(r"(?<=[A-Z])&(?=[A-Z])", "", s)          # H&M -> HM
    for pat in _NOISE:
        s = re.sub(pat, " ", s)
    toks = re.findall(r"[A-Z0-9]+", s)
    out = []
    for t in toks:
        if any(ch.isdigit() for ch in t):
            # reference numbers / ids: keep only a letter skeleton when it is
            # meaningful (e.g. 'KG123456FK123456' -> '~KGFK')
            sk = re.sub(r"\d", "", t)
            if len(sk) >= 3 and len(t) >= 8 and sk != t:
                out.append("~" + sk)
            continue
        if len(t) < 2 or t in _STOP:
            continue
        out.append(t)
    return out


def norm_key(text: str) -> str:
    return " ".join(norm_tokens(text))


def _to_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:     # Excel serial
        return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(v))).date()
    if isinstance(v, str):
        return parse_date(v)
    return None


class Categoriser:
    def __init__(self, history: list[dict], cats: list[tuple], rules: list[tuple]):
        self.type_of = {s: t for _, s, t in cats}
        self.rules = [r for r in rules if r[0]]
        self.hist = [h for h in history if h["sub"] and h["sub"] in self.type_of]
        self.exact = defaultdict(list)            # norm key -> [(sub, amount)]
        self.cpty = defaultdict(list)
        df = Counter()
        self.docs = []
        for h in self.hist:
            k = norm_key(h["desc"])
            if k:
                self.exact[k].append((h["sub"], h["amount"]))
            if h.get("cpty"):
                ck = norm_key(h["cpty"])
                if ck:
                    self.cpty[ck].append((h["sub"], h["amount"]))
            toks = set(norm_tokens(h["desc"])) | set(norm_tokens(h.get("cpty", "")))
            self.docs.append((toks, h["sub"], h["amount"]))
            df.update(toks)
        n = max(len(self.docs), 1)
        self.idf = {t: math.log((n + 1) / (c + 0.5)) for t, c in df.items()}
        self.inv = defaultdict(list)
        for i, (toks, _, _) in enumerate(self.docs):
            for t in toks:
                self.inv[t].append(i)

    # sign compatibility: +amount -> Income / Not Reported, -amount -> Expense / Not Reported
    def _ok_sign(self, sub, amt):
        t = self.type_of.get(sub, "")
        if t == "Not Reported" or not t:
            return True
        return (t == "Income") == (amt > 0)

    def _vote(self, pairs, amt):
        pairs = [(s, a) for s, a in pairs if self._ok_sign(s, amt)]
        if not pairs:
            return None
        same_amt = Counter(s for s, a in pairs if abs(a - amt) < 0.005)
        cnt = Counter(s for s, _ in pairs)
        top, n = cnt.most_common(1)[0]
        share = n / len(pairs)
        if same_amt:
            s_amt, _ = same_amt.most_common(1)[0]
            return s_amt, max(share, 0.9 if len(same_amt) == 1 else 0.7), cnt
        return top, share, cnt

    def _fuzzy(self, toks, amt):
        w = lambda t: self.idf.get(t, math.log(len(self.docs) + 1))
        q = set(toks)
        if not q:
            return None
        qn = math.sqrt(sum(w(t) ** 2 for t in q))
        cand = set()
        for t in q:
            cand.update(self.inv.get(t, []))
        scored = []
        for i in cand:
            dtoks, sub, a = self.docs[i]
            if not self._ok_sign(sub, amt):
                continue
            inter = q & dtoks
            num = sum(w(t) ** 2 for t in inter)
            dn = math.sqrt(sum(w(t) ** 2 for t in dtoks)) or 1
            scored.append((num / (qn * dn), sub))
        if not scored:
            return None
        scored.sort(reverse=True)
        best = scored[0][0]
        near = [(s, sub) for s, sub in scored if s >= best - 0.05][:15]
        votes = Counter()
        for s, sub in near:
            votes[sub] += s
        top, v = votes.most_common(1)[0]
        return top, best, v / sum(votes.values())

    @staticmethod
    def _describe(cnt: Counter, total=None):
        total = total or sum(cnt.values())
        return ", ".join(f"{s} {c / total:.0%}" for s, c in cnt.most_common(3))

    def rule_for(self, txn):
        hay_d = raw_key(txn["desc"])
        hay_c = raw_key(txn.get("cpty", ""))
        for r in self.rules:
            text, where, action, sub, note = (list(r) + [""] * 5)[:5]
            t = raw_key(text)
            where = (where or "Any").lower()
            hit = (t in hay_d if where in ("any", "description") else False) or \
                  (t in hay_c if where in ("any", "counterparty") else False)
            if hit:
                return (action or "Categorise").strip().title(), sub, note
        return None

    def categorise(self, txn):
        """Returns (subcategory, status, note).  status in OK / Check / Review"""
        amt = txn["amount"]
        rule = self.rule_for(txn)
        forced_review, rule_note = False, ""
        if rule:
            action, sub, note = rule
            if action == "Categorise" and sub in self.type_of:
                return sub, "OK", f"Rule: {note}" if note else "Rule"
            if action == "Review":
                forced_review, rule_note = True, note
                if sub in self.type_of:
                    guess = self._history_guess(txn)
                    hint = f" | history: {guess[2]}" if guess and guess[2] else ""
                    return sub, "Check", (note or "Rule: please verify") + hint

        guess = self._history_guess(txn)
        if guess:
            sub, conf, why = guess
            status = "OK" if conf >= 0.8 else ("Check" if conf >= 0.45 else "Review")
            if forced_review and status == "OK":
                status = "Check"
            if status == "Review":
                return "", "Review", f"Suggestion: {sub} ({why})"
            note = why if status == "Check" else ""
            if rule_note:
                note = f"{rule_note} | {note}".strip(" |")
            return sub, status, note
        return "", "Review", (rule_note or "New merchant - no history")

    def _history_guess(self, txn):
        amt = txn["amount"]
        k = norm_key(txn["desc"])
        if k and k in self.exact:
            v = self._vote(self.exact[k], amt)
            if v:
                sub, share, cnt = v
                return sub, share, "same text: " + self._describe(cnt)
        ck = norm_key(txn.get("cpty", ""))
        if ck and ck in self.cpty:
            v = self._vote(self.cpty[ck], amt)
            if v:
                sub, share, cnt = v
                return sub, share, "same counterparty: " + self._describe(cnt)
        f1 = self._fuzzy(norm_tokens(txn["desc"]), amt)
        f2 = self._fuzzy(norm_tokens(txn["desc"]) + norm_tokens(txn.get("cpty", "")), amt) if txn.get("cpty") else None
        f = max([x for x in (f1, f2) if x], key=lambda x: x[1] * x[2], default=None)
        if f and f[1] < 0.3:
            f = None
        if f:
            sub, sim, share = f
            conf = sim * share
            # a strong fuzzy hit is still only "Check" unless near-identical
            conf = min(conf, 0.79) if sim < 0.9 else conf
            return sub, conf, f"similar to past '{sub}' ({sim:.0%} match)"
        return None


class Deduper:
    def __init__(self, journal):
        self.by_amt = defaultdict(list)
        self.ids = set()
        for i, t in enumerate(journal):
            self.by_amt[round(t["amount"], 2)].append(i)
            if t.get("import_id"):
                self.ids.add(t["import_id"])
        self.j = journal
        self.used = set()
        self.was, self.taken = defaultdict(list), set()  # what the files said: (day, source, text, came from a PDF)

    def said(self, i, day, cents, source, text, file):
        self.was[cents].append((i, day, str(source or ""), str(text or ""), "(PDF)" in str(file or "")))

    def other_way(self, t):
        """the same payment, once out of a CSV file and once out of a PDF. The two write the text differently, so the sum and the day count"""
        pdf = "(PDF)" in t["file"]; S = t["source"].split(" · "); W = set(re.findall(r"[^\W\d_]{4,}", (t["desc"] + " " + t.get("cpty", "")).lower())); best = None
        for i, day, source, text, p in self.was.get(round(t["amount"] * 100), []):
            if not (p or pdf) or i in self.taken: continue
            s = source.split(" · "); dd = abs((day - t["date"]).days)
            if s[0] != S[0] or dd > 3: continue
            alike = bool(W & set(re.findall(r"[^\W\d_]{4,}", text.lower()))); two = len(s) > 1 and len(S) > 1 and s[1] != S[1]
            if p and pdf and (dd or two or len(S) < 2 or s != S): continue  # two PDFs of one account that overlap: each day is complete in both
            if (dd or two) and not alike: continue
            if best is None or (not alike, dd) < best[0]: best = ((not alike, dd), i)
        if best: self.taken.add(best[1])
        return bool(best)

    def is_dup(self, t) -> bool:
        if t["import_id"] in self.ids:
            self.taken.add(t["import_id"])
            return True
        rk, nk = raw_key(t["desc"]), norm_key(t["desc"])
        # text that carries its own period/date (e.g. "Leistungen zum 30.06.2026")
        # is unique per month, so it may be booked a few weeks after you logged it
        dated = bool(re.search(r"\d{1,2}\.\d{1,2}\.\d{2,4}|\d{2}-\d{2}-\d{4}", t["desc"]))
        best = None
        for i in self.by_amt.get(round(t["amount"], 2), []):
            if i in self.used:
                continue
            j = self.j[i]
            if {str(x.get("source") or "").split(" · ")[0] for x in (t, j)} == {"Credit Card", "Bank"}:
                continue   # the same shop and amount, once by credit card and once from the current account, are two purchases
            dd = abs((j["date"] - t["date"]).days)
            if raw_key(j["desc"]) == rk and dd <= (45 if dated else 3):
                best = (0, dd, i)
            elif nk and norm_key(j["desc"]) == nk and dd <= 4:
                cand = (1, dd, i)
                best = min(best, cand) if best else cand
            if best and best[0] == 0:
                break
        if best:
            self.used.add(best[2])
            return True
        # a row you split in the tracker (for example salary and bonus)
        from itertools import combinations
        near = [i for i, j in enumerate(self.j)
                if i not in self.used and raw_key(j["desc"]) == rk
                and abs((j["date"] - t["date"]).days) <= 3]
        if 2 <= len(near) <= 8:
            for k in (2, 3):
                for combo in combinations(near, k):
                    if abs(sum(self.j[i]["amount"] for i in combo) - t["amount"]) < 0.01:
                        self.used.update(combo)
                        return True
        return False


def enrich(txns, cats):
    cmap = {s: (c, t) for c, s, t in cats}
    for t in txns:
        c, ty = cmap.get(t["sub"], ("", ""))
        t["cat"], t["ctype"] = c, ty
    return txns
