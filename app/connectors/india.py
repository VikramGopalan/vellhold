"""india.py: prices for India. Mutual funds from the daily list of AMFI, shares and exchange traded funds from the daily file of the exchange NSE: each is one list with everything in it, so nobody learns what a person owns.
Only the past of a fund is asked one by one, at mfapi.in, with the public number of the fund. No login.
A list without ISIN is read by name: the public list of all funds knows the names, and the price of every purchase must agree. Only a fund that is not in that list is searched at mfapi.in, with its name and nothing else"""
import bisect, csv, datetime as dt, hashlib, io, json, os, re, subprocess, urllib.error, urllib.request, zipfile
import paths, prices, store
from .common import CURL
NAME, GIVES, HOW, FOR = "AMFI, NSE and mfapi.in", "prices", "internet", "all"
TEST = os.environ.get("VELLHOLD_PRICE_TEST", "")
FUNDS, SHARES, PAST = (TEST + "/NAVAll.txt", TEST + "/bhav_%s.zip", TEST + "/mf/%s") if TEST else ("https://portal.amfiindia.com/spages/NAVAll.txt", "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_%s_F_0000.csv.zip", "https://api.mfapi.in/mf/%s")
SEARCH = TEST + "/search?q=%s" if TEST else "https://api.mfapi.in/mf/search?q=%s"
INDEX = {"world": 120716, "us": 148381}  # index funds that stand for the Nifty 50 and the S&P 500, in rupees
_kept = {}


def _get(url, timeout=30):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Vellhold"}), timeout=timeout) as r: return r.read(60_000_000)
    except urllib.error.HTTPError: raise
    except Exception:
        if not CURL: raise
        o = subprocess.run([CURL, "-sSL", "--fail", "-m", str(timeout), "-A", "Vellhold", url], capture_output=True, timeout=timeout + 5)
        if o.returncode: raise RuntimeError("curl exit %d" % o.returncode)
        return o.stdout


def funds():
    """{isin: {"p": price, "d": day, "no": number, "name": name}}. Asked once in an hour"""
    k = _kept.get("funds")
    if k and (dt.datetime.now() - k[0]).total_seconds() < 3600: return k[1]
    L = _get(FUNDS).decode("utf-8", "replace").splitlines(); H = [x.strip().lower() for x in L[0].split(";")]; at = lambda w: next((i for i, h in enumerate(H) if h.startswith(w)), None)
    no, a, b, name, plan, opt, nav, day = (at(w) for w in ("scheme code", "isin div payout", "isin div reinvestment", "scheme name", "plan", "option", "net asset value", "date")); out = {}
    if None in (no, a, name, nav, day): raise RuntimeError("the list has changed")
    for l in L[1:]:
        r = [x.strip() for x in l.split(";")]
        if len(r) != len(H): continue
        try: p, d = float(r[nav].replace(",", "")), dt.datetime.strptime(r[day], "%d-%b-%Y").date().isoformat()
        except ValueError: continue
        x = {"p": p, "d": d, "no": r[no], "name": " - ".join(r[i] for i in (name, plan, opt) if i is not None and r[i] not in ("", "-"))}
        for i in (a, b):
            if i is not None and re.fullmatch(r"INF[A-Z0-9]{8}\d", r[i]) and p > 0: out[r[i]] = x
    _kept["funds"] = (dt.datetime.now(), out); return out


def shares(today=None):
    """{isin: {"p": closing price, "d": day}} of the last trading day"""
    d = today or dt.date.today()
    for n in range(8):
        q = d - dt.timedelta(n)
        if q.weekday() > 4: continue
        try: z = zipfile.ZipFile(io.BytesIO(_get(SHARES % q.strftime("%Y%m%d"))))
        except (urllib.error.HTTPError, zipfile.BadZipFile): continue  # a holiday, or not there yet
        with z.open(z.namelist()[0]) as f: R = list(csv.DictReader(io.TextIOWrapper(f, "utf-8", "replace")))
        out = {}
        for r in R:
            try: p = float(r.get("ClsPric") or 0)
            except ValueError: continue
            if p > 0 and r.get("ISIN") and (r["ISIN"] not in out or r.get("SctySrs", "").strip() == "EQ"): out[r["ISIN"].strip()] = {"p": p, "sym": (r.get("TckrSymb") or "").strip(), "d": (r.get("TradDt") or q.isoformat())[:10], "name": (r.get("FinInstrmNm") or r.get("TckrSymb") or "").strip()}
        if out: return out
    raise RuntimeError("no file of the exchange")


def history(no, ask=True):
    """[(day, price)] of a fund, every day, by its public number. Asked once while the app runs"""
    k = _kept.setdefault("past", {})
    if no not in k and ask:
        J = json.loads(_get(PAST % no)); k[no] = (sorted((dt.datetime.strptime(r["date"], "%d-%m-%Y").date(), float(r["nav"])) for r in J["data"] if float(r["nav"]) > 0), J.get("meta") or {})
    return k.get(no, ([], {}))


def past(no):
    """{day: price}: every day of the last year, one day a week before that"""
    L = history(str(no))[0]; year = dt.date.today() - dt.timedelta(380)
    return {d.isoformat(): p for i, (d, p) in enumerate(L) if d >= year or i + 1 == len(L) or L[i + 1][0].isocalendar()[:2] != d.isocalendar()[:2]}


# ---------- a list without ISIN ----------
NAMES = os.path.join(paths.DATA, "settings", "fund_names.json")  # what was found once is not asked again
PLAN = r"\b(growth|direct|regular|plan|fund|option|idcw|payout|reinvestment|dividend|income distribution cum capital withdrawal|scheme|the|of|and|an|open|ended|series)\b"
SPLIT = lambda t: re.sub(r"\b(nifty|next|midcap|smallcap|largemidcap|sensex)(\d+)\b", r"\1 \2", re.sub(r"\([^)]*(?:erstwhile|formerly)[^)]*\)", " ", re.sub(r"[^a-z0-9()]+", " ", str(t).lower())))


def core(name):
    """the words that tell one fund from another"""
    t = re.sub(r"\b(mid|small|large|multi|flexi) cap\b", r"\1cap", SPLIT(name)); return frozenset(re.sub(PLAN, " ", re.sub(r"[()]", " ", t)).split())


def kind(name):
    """(direct, pays out). A list that does not say direct means the regular plan"""
    t = name.lower(); return "direct" in t, bool(re.search(r"idcw|dividend|payout|income distribution", t))


def fits(L, T):
    """the share of the purchases whose price agrees with the price of the fund on that day, within half a percent"""
    if not L: return 0.
    D = [d for d, _ in L]; ok = n = 0
    for d, p in T[:60]:
        if p <= 0: continue
        i = bisect.bisect_right(D, d) - 1; n += 1; ok += i >= 0 and (d - D[i]).days <= 4 and abs(L[i][1] / p - 1) < .005
    return ok / n if n else 0.


def fund(name, T, now):
    """(ISIN, price of today) of a fund by its name. Every fund that could be meant is checked with the prices of the purchases. ("", None) if none agrees"""
    F = funds(); w, k = core(name), kind(name); by = {}
    for i, x in F.items(): by.setdefault(x["no"], (i, x))
    C = []
    for no, (i, x) in by.items():
        if kind(x["name"]) != k: continue
        q = core(x["name"]); both = len(w & q)
        if both and both / len(w | q) >= .5: C.append((-both / len(w | q), x["d"] < (dt.date.today() - dt.timedelta(30)).isoformat(), no))
    C = [c[2] for c in sorted(C)[:6]]; best, dead = (0., ""), False
    def score(no):
        nonlocal best, dead
        try: s = fits(history(no)[0], T)
        except Exception as e: print("The past of a fund:", type(e).__name__, flush=True); dead = True; return 0.
        if s > best[0]: best = (s, no)
        return s
    if T and not any(score(no) > .9 for no in C) and best[0] < .5:  # a fund that has another name today, or none any more
        q = " ".join(re.sub(r"[()]", " ", re.sub(PLAN, " ", SPLIT(name))).split()[:4])
        try: R = [r for r in json.loads(_get(SEARCH % urllib.request.quote(q))) if kind(r["schemeName"]) == k]
        except Exception as e: print("Search of a fund:", type(e).__name__, flush=True); R = []
        any(score(str(r["schemeCode"])) > .9 for r in R[:12] if str(r["schemeCode"]) not in C)
    no = best[1] if best[0] >= .5 else ""
    if not no and (dead or not T) and C and core(by[C[0]][1]["name"]) == w and (len(C) < 2 or core(by[C[1]][1]["name"]) != w): no = C[0]  # nothing to check with, but the name is the same and stands there once
    if not no: return "", None
    if no in by: return by[no][0], (by[no][1]["d"], by[no][1]["p"])
    L, m = history(no); i = str(m.get("isin_growth") or ""); return i if re.fullmatch(r"INF[A-Z0-9]{8}\d", i) else "XF%010d" % int(no), (L[-1][0].isoformat(), L[-1][1]) if L else None


def on(isin, day):
    """the price of a fund on one day. None for shares, or if nobody can be asked"""
    try:
        no = str(int(isin[2:])) if isin.startswith("XF") else (funds().get(isin) or {}).get("no") if isin.startswith("INF") else None; L = history(no)[0] if no else []
    except Exception as e: print("The past of a fund:", type(e).__name__, flush=True); return None
    i = bisect.bisect_right([d for d, _ in L], day) - 1; return L[i][1] if i >= 0 and (day - L[i][0]).days <= 7 else None


_co = lambda t: frozenset(w for w in re.sub(r"[^a-z0-9]+", " ", str(t).lower()).split() if w not in ("ltd", "limited", "the", "co", "company", "corporation", "corp", "and", "eq"))


def _exchange():
    S = _kept.get("shares")
    if not S or (dt.datetime.now() - S[0]).total_seconds() > 3600: S = _kept["shares"] = (dt.datetime.now(), shares())
    return S[1]


def company(isin):
    """the name of a company. "" if nobody can be asked"""
    try: return " ".join(w if len(w) < 4 else w.capitalize() for w in _exchange().get(isin, {}).get("name", "").split())
    except Exception as e: print("Prices, shares:", type(e).__name__, flush=True); return ""


def share(name, sym):
    """the ISIN of a share by its short name at the exchange, or by the name of the company"""
    S = _exchange()
    for t in (sym, name):
        t = re.sub(r"^(NSE|BSE)[: ]|[- ](EQ|BE|BZ|SM|ST)$", "", str(t or "").strip().upper()); q = [i for i, x in S.items() if t and x["sym"].upper() == t]
        if q: return q[0]
    w = _co(name); q = [i for i, x in S.items() if w and _co(x["name"]) == w]; return q[0] if len(q) == 1 else ""


def named(G):
    """{(name, short name): ISIN}. G: {(name, short name): ([(day, price)], price of today in the file or None, (last day, its price))}.
    What nobody knows keeps a number of its own (XN...) and the price of the file, so one old fund never stops the whole list"""
    from concurrent.futures import ThreadPoolExecutor
    from .common import No
    old = store.load(NAMES, None) or {}; out = {k: old[k[0]] for k in G if k[0] in old}; todo = [k for k in G if k not in out]; price = {}
    def one(k):
        T, now, last = G[k]; i, p = "", None; fundy = bool(re.search(r"\b(fund|growth|direct|regular|idcw|dividend|plan)\b", k[0].lower()))
        for f in (("fund", "share") if fundy else ("share", "fund")):
            if f == "share": i = share(*k)
            else: i, p = fund(k[0], T, now)
            if i: break
        return k, i, p
    if todo:
        try: funds()
        except Exception as e:
            print("Prices, funds:", type(e).__name__, flush=True); raise No("This list has no ISIN. To find the funds by their names, the app needs the internet for a moment. Try again when you are online.")
        try: share("", "")
        except Exception as e: print("Prices, shares:", type(e).__name__, flush=True); _kept["shares"] = (dt.datetime.now(), {})
        with ThreadPoolExecutor(4) as X:
            for k, i, p in X.map(one, todo):
                if i: old[k[0]] = out[k] = i; price[i] = {p[0]: p[1]} if p else {}
                else:
                    out[k] = i = "XN%010d" % (int(hashlib.sha1(k[0].lower().encode()).hexdigest(), 16) % 10**10); T, now, last = G[k]; price[i] = {(dt.date.today().isoformat() if now else last[0].isoformat()): now or last[1]} if now or last[1] else {}
        os.makedirs(os.path.dirname(NAMES), exist_ok=True); store.save(NAMES, old); prices.keep({i: {**prices._all().get(i, {}), **x} for i, x in price.items() if x})
    return out
