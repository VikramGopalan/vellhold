"""jobloss.py: what the state pays after a job is lost (Arbeitslosengeld), and for how long.
The law counts the pay of the last twelve months up to the yearly limit, takes off a flat 20 % and the wage tax, and pays 60 % of the rest, 67 % with a child (SGB III, 147 to 155).
RULES holds the tax figures of a year. A year that is not in it counts with the newest one before"""
RULES = {2026: {"limit": 101400, "free": 12348, "z": (17799, 69878, 277825), "p": (914.51, 1400, 173.10, 2397, 1034.87, 11135.63, 19470.38), "soli": 20350, "health": 69750, "rates": (.093, .0845, .018)}}
MONTHS = ((58, 48, 24), (55, 36, 18), (50, 30, 15), (0, 24, 12), (0, 20, 10), (0, 16, 8), (0, 12, 6))  # age, months insured in the last five years, months paid


def tariff(x, r):
    x = int(max(0, x)); a, b, c = r["z"]; p = r["p"]
    if x <= r["free"]: return 0
    if x <= a: y = (x - r["free"]) / 1e4; return int((p[0] * y + p[1]) * y)
    if x <= b: z = (x - a) / 1e4; return int((p[2] * z + p[3]) * z + p[4])
    return int(.42 * x - p[5]) if x <= c else int(.45 * x - p[6])


def taxes(pay, group, r):
    """wage tax and solidarity surcharge of a year, tax class 1, 3 or 4"""
    pen, sick, care = r["rates"]; x = pay - 1230 - 36 - pay * pen - min(pay, r["health"]) * (sick + care); two = 2 if group == 3 else 1; t = two * tariff(x / two, r); free = r["soli"] * two
    return t + (min(t * .055, (t - free) * .119) if t > free else 0)


def benefit(pay, group, child, year):
    """{"month", "rate", "limit", "counts", "rules"} for this pay of the last twelve months. None when the tax class is not known"""
    if not pay or group not in (1, 3, 4): return None
    y = max((k for k in RULES if k <= year), default=min(RULES)); r = RULES[y]; pay_ = min(pay, r["limit"]); rate = .67 if child else .6
    return {"month": round((pay_ * .8 - taxes(pay_, group, r)) / 365 * rate * 30, 2), "rate": round(rate * 100), "limit": r["limit"], "counts": round(pay_, 2), "rules": y}


def months(age, insured):
    return next((m for a, n, m in MONTHS if age >= a and insured >= n), 0)


def later(age, insured=60):
    """[[from this age, months]] that are still to come"""
    return [[a, m] for a, n, m in sorted(MONTHS) if a > age]
