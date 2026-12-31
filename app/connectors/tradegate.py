"""tradegate.py: prices of shares and funds from the exchange Tradegate, by ISIN, in euros. No login"""
from .common import http_json
NAME, GIVES, HOW, FOR = "Tradegate", "prices", "internet", "all"
HOSTS = ("www.tradegatebsx.com", "www.tradegate.de")


def number(v):
    if v is None or isinstance(v, bool): return None
    if isinstance(v, (int, float)): return float(v) if v > 0 else None
    v = str(v).strip().replace(" ", "").replace("\u00a0", "")
    if not v or v in ("./.", "-"): return None
    if "," in v: v = v.replace(".", "").replace(",", ".")
    try: x = float(v)
    except ValueError: return None
    return x if x > 0 else None


def quote(isin, timeout=6, ask=http_json):
    """{last, bid, ask, close, mid}. A field that the exchange does not have is None. Raises if nobody answers"""
    err = None
    for host in HOSTS:
        try: js = ask("https://%s/refresh.php?isin=%s" % (host, isin), timeout)
        except Exception as e: err = e; continue
        q = {k: number(js.get(k)) for k in ("last", "bid", "ask", "close")}
        return {**q, "mid": round((q["bid"] + q["ask"]) / 2, 4) if q["bid"] and q["ask"] else None}
    raise err


def now(isin, ref=None, timeout=15):
    """(price, close): the last trade, else the middle of bid and ask. ref: the last known price, a price far away from it is a wrong answer"""
    q = quote(isin, timeout)
    p = q["last"] or q["mid"] or q["close"]
    if not p: raise RuntimeError("no price in Tradegate answer")
    if ref and not (0.5 < p / ref < 2.0): raise RuntimeError("price %s does not fit the last known %s" % (p, ref))
    return p, q["close"]


def middle(isin, timeout=6):
    """(ISIN, price, close): the middle of bid and ask, else the last trade. (ISIN, None, None) if there is no answer"""
    try: q = quote(isin, timeout)
    except Exception: return isin, None, None
    p = q["mid"] or q["last"]
    return (isin, p, q["close"]) if p else (isin, None, None)
