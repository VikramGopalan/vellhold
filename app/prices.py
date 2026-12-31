"""prices.py: one price per share and day, for every part of Vellhold. In euros.
Every trading day for a year, one day a week before that.
  line(isin)        {day: price}, the oldest day first
  at(isin, day)     (price, its day): the last price on or before that day, else (None, None)
  keep(lines)       stores price lines of the broker. A line that no longer fits the stored one (a split) replaces it"""
import os
import paths, store
PLACE = os.path.join(paths.DATA, "prices", "broker.json")


def _all():
    """{isin: {day: price}}, the oldest day first"""
    return store.load(PLACE, {})


def line(isin, every=None):
    return (every or _all()).get(isin, {})


def at(isin, day, every=None):
    x = line(isin, every)
    k = [d for d in x if d <= str(day)]
    return (x[max(k)], max(k)) if k else (None, None)


def fits(a, b):
    """False: the days both have are far apart, so the units of the share have changed"""
    both = [d for d in a if d in b and b[d]]
    return not both or max(abs(a[d] / b[d] - 1) for d in both) < .2


def short(isin, stored=None):
    """True: the long line of this share is still missing"""
    x = (store.load(PLACE, {}) if stored is None else stored).get(isin)
    return not x or (max(x) > "2000" and not any(d[:7] < _back(max(x)) for d in x))


def _back(day):
    return "%d%s" % (int(day[:4]) - 2, day[4:7])


def keep(lines):
    """returns the shares whose line was replaced"""
    old = store.load(PLACE, {}); new = {i: dict(x) for i, x in old.items()}; changed = []
    for i, x in lines.items():
        x = {d: v for d, v in x.items() if v}
        if not x: continue
        if fits(x, new.get(i, {})): new[i] = dict(sorted({**new.get(i, {}), **x}.items()))
        else: new[i] = dict(sorted(x.items())); changed.append(i)
    if new != old: store.save(PLACE, new)
    return changed
