"""dollars for one euro at the end of every month (European Central Bank, through frankfurter.dev). usd.json has the finished months up to the release, the database the later ones. Only dates are sent"""
import datetime as dt, json, os, urllib.request
import paths, store
SEED, KEPT, _seed = os.path.join(os.path.dirname(os.path.abspath(__file__)), "usd.json"), os.path.join(paths.DATA, "networth", "usd.json"), {}


def known():
    if not _seed:
        with open(SEED, encoding="utf-8") as f:
            _seed.update(json.load(f))
    return {**_seed, **(store.load(KEPT, None) or {})}


def refresh():
    """asks for the months that are not finished yet"""
    today = dt.date.today(); first = max(json.load(open(SEED, encoding="utf-8")).values())[0]; kept = store.load(KEPT, None) or {}
    done = [v[0] for m, v in kept.items() if v[2]]; start = max([first, *done])
    with urllib.request.urlopen(urllib.request.Request("https://api.frankfurter.dev/v1/%s..%s?base=EUR&symbols=USD" % (start, today), headers={"User-Agent": "Vellhold"}), timeout=20) as r:
        got = json.load(r)["rates"]
    new = dict(kept)
    for day in sorted(got):
        rate = float(got[day]["USD"])
        if day > start and rate > 0: new[day[:7]] = [day, rate, day[:7] < today.isoformat()[:7]]
    if new != kept: store.save(KEPT, new)


def months(L):
    """the rate of each month in L. A month without one takes the rate before it"""
    k, out, last = known(), [], None
    for m in L:
        last = k[m][1] if m in k else last; out.append(last)
    first = next((x for x in out if x), None)
    return [x or first for x in out] if first else None
