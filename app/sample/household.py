"""household.py: an invented household, so that everybody can look at the app before typing a single figure. No person, bank, fund or company in here exists, and every sum is made up.
The prices are random walks that begin at a fixed number, so the past never changes; every new day only adds to it.
make()   writes about seven years up to today. Goals, funds and rules that were changed in the sample stay as they are."""
import datetime as dt, json, os, random, sys
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, A); sys.path[1:1] = [os.path.join(A, "income"), os.path.join(A, "books")]
import paths, store, book, land, portfolio, ledger
YEARS = 7
BANK, BROKER, INSURER = "Sample Bank", "Sample Broker", "Sample Insurance"
# code: name, account, fund, kind, first price, growth a year, swing a year, how much it follows the world
THINGS = {
    "XF0000000018": ("Globe Index Fund", "funds", "Growth", "Fund", 47, .076, .13, 1), "XF0000000026": ("Continent Index Fund", "funds", "Growth", "Fund", 33, .06, .14, .85),
    "XF0000000034": ("Young Companies Fund", "funds", "Growth", "Fund", 19, .068, .18, .9), "XF0000000042": ("Four Seasons Fund", "funds", "House money", "Fund", 87, .047, .08, .95),
    "XF0000000059": ("Calm Waters Bond Fund", "bonds", "Quiet part", "Fund", 71, .023, .035, .1), "XF0000000067": ("Gold coins, half an ounce", "gold", "Quiet part", "Gold", 640, .082, .13, .05),
    "XS0000000012": ("Paper Kite Software", "shares", "Single companies", "Stock", 58, .12, .27, .8), "XS0000000020": ("Seven Mills Power", "shares", "Single companies", "Stock", 27, .058, .25, .5),
    "XS0000000038": ("Blue Fern Medical", "shares", "Single companies", "Stock", 93, .095, .22, .5), "XS0000000046": ("Barley and Bean", "shares", "Single companies", "Stock", 44, .043, .16, .35), "XS0000000053": ("Echo Lane Networks", "shares", "Single companies", "Stock", 16, -.02, .33, .8)}
WHY = {"XS0000000012": ("Schools and offices work with its programs every day and rarely change them.", "If more customers leave than come, two years in a row."), "XS0000000020": ("Its water mills are paid for and earn in every weather.", "If it borrows a lot for mills that nobody has ordered."), "XS0000000038": ("Hospitals trust its instruments, and training for others takes long.", "If a new instrument has to be called back."), "XS0000000046": ("Bread and beans are bought in good and bad years.", "If the dividend is higher than what it earns.")}
from cats import ROWS as CATS, NEED, GOOD
HOLIDAY = ["Flights", "Hotels", "Train Journeys", "Holiday Spending"]
INSIDE = {"XF0000000018": {"as": "world"}, "XF0000000026": {"as": "europe"}, "XF0000000034": {"as": "other"}, "XF0000000042": {"as": "other"}, "XS0000000012": {"c": "United States", "s": "Technology"}, "XS0000000020": {"c": "Germany", "s": "Utilities"}, "XS0000000038": {"c": "Switzerland", "s": "Health"}, "XS0000000046": {"c": "United Kingdom", "s": "Daily goods"}, "XS0000000053": {"c": "Japan", "s": "Media and communication"}}
SHOPS = {"Groceries": ["Marigold Market", "The Green Basket"], "Restaurants": ["The Copper Spoon", "Lantern Kitchen", "Three Geese Inn"], "Coffee": ["Cafe Sunday"], "Fuel": ["Milestone Fuel"], "Clothing": ["Button and Seam"], "Drugstore & Household": ["Soap and Sponge"], "Pharmacy": ["Clover Pharmacy"], "Electronics": ["Spark and Socket"], "Cinema and Concerts": ["Moonlight Cinema"], "Train and Bus": ["Example Rail"], "Stationery": ["Ink and Envelope"], "Hairdresser": ["Salon Scissors"], "Gifts": ["Ribbon and Bow"], "Books": ["The Paper Owl"], "Sports and Gym": ["Badminton Hall Example"], "Miscellaneous": ["This and That"], "Takeaway and Delivery": ["Dumpling Express Example"], "Bakery": ["Crumb and Crust"], "Days Out": ["Butterfly Garden Example"], "Parking and Tolls": ["Example Parking"]}


def line(seed, first, growth, swing, world=None, tie=0, start=None, until=None):
    """{day: price} for every weekday. The same seed gives the same past"""
    r, out, p, d, ups = random.Random(seed), {}, first, start, {}
    while d <= until:
        if d.weekday() < 5:
            z = r.gauss(0, 1); shock = tie * world[d] + (1 - tie * tie) ** .5 * z if world else z; ups[d] = shock
            p *= 1 + growth / 252 + swing / 252 ** .5 * shock * .8; out[d.isoformat()] = round(p, 3)
        d += dt.timedelta(1)
    return out, ups


def thin(x, today):
    """the older the days, the wider the steps"""
    year = (today - dt.timedelta(380)).isoformat(); days = list(x); return {d: x[d] for i, d in enumerate(days) if d >= year or i + 1 == len(days) or days[i + 1][5:7] != d[5:7] or dt.date.fromisoformat(d).weekday() == 4}


def rupees():
    """the same household in India: every sum is 25 times as large, and what does not exist there is left out"""
    return land.code() == "IN"


def settled(y): return -135 if y == 3 else 310 + 45 * (y * 7 % 5)  # what came back for each year, by its number; below zero was paid


def papers(today, y0, K):
    """the tax papers of the same household. The last finished year has no letter yet"""
    L = []; done = today.year - 1 - (rupees() and today.month < 4)
    def add(what, year, **x): L.append({"id": "t%d" % (len(L) + 1), "what": what, "year": str(year), "name": "", **{k: round(v * K, 2) if isinstance(v, float) else v for k, v in x.items()}})
    for y in range(y0, done + 1):
        n = y - y0; gross = float(round(54700 * 1.027 ** n)); tax = float(round(gross * .149)); back = float(settled(n)); there = "%d-08" % (y + 1) <= today.isoformat()[:7]; gain = float(170 + 65 * n)
        if rupees():
            add("salary", y, by="Paper Boat Company", gross=gross, tax=tax)
            if there: add("itr", y, day="%d-07-15" % (y + 1), tax=tax - back, held=tax, back=max(back, 0.), cap=round(gain * .125, 2) if n > 2 else 0., gain=gain if n > 2 else 0., short=0.)
        else:
            add("wage", y, by="Paper Boat Company", a=1, z=12, day="%d-01-14" % (y + 1), gross=gross, tax=tax, soli=0., church=0.)
            if there and n < done - y0: add("letter", y, day="%d-07-20" % (y + 1), tax=tax - back, soli=0., church=0., wage=tax, wageSoli=0., bank=0., bankSoli=0., cap=0., int=0.)
            if n > 2: t = round(gain * .25, 2); add("broker", y, by=BROKER, tax=t, soli=int(t * 5.5) / 100, church=0., base=1000 + gain, gain=45. * (n == 5), free=1000.)
    store.save(os.path.join(paths.DATA, "settings", "tax.json"), {"papers": L, "of": {}, "n": len(L)})


def make(today=None):
    K = 25 if rupees() else 1; big = lambda L: {k: [[r[0], r[1], round(r[2] * K, 2), *r[3:]] for r in x] for k, x in L.items()}
    today = today or dt.date.today(); y0 = today.year - YEARS + 1; first = "%d-01" % y0; now = today.isoformat()[:7]; begin = dt.date(y0 - 1, 12, 1); months = book.span(first, now); S = lambda *p: os.path.join(paths.DATA, "settings", *p)
    for p in (os.path.join(paths.DATA, "settings"), paths.CORE, paths.INCOME, paths.NETWORTH, os.path.join(paths.DATA, "prices")): os.makedirs(p, exist_ok=True)
    if not os.path.exists(paths.DATABASE): ledger.make(paths)
    # ---------- prices ----------
    if K > 1: THINGS["XF0000000059"] = ("Government Bond Fund", *THINGS["XF0000000059"][1:])
    base = dt.date(2019, 12, 2); base = min(base, begin); W, up = line(4, 100, .085, .14, start=base, until=today); U, _ = line(5, 100, .1, .15, up, .92, base, today)
    P = {k: line(20 + n, t[4], t[5], t[6], up, t[7], base, today)[0] for n, (k, t) in enumerate(THINGS.items())}; store.save(os.path.join(paths.DATA, "prices", "broker.json"), {k: {d: round(v * K, 3) for d, v in thin(x, today).items()} for k, x in P.items()})
    store.save(portfolio.INDEX, {"world": {"daily": [[d, v] for d, v in W.items() if d >= "%d-12-01" % (y0 - 1)]}, "us": {"daily": [[d, v] for d, v in U.items() if d >= "%d-12-01" % (y0 - 1)]}})
    # ---------- purchases ----------
    lots, sells, divs, paid = {}, {}, {}, {}
    def day(m, n):
        d = dt.date(int(m[:4]), int(m[5:]), n)
        while d.weekday() > 4: d += dt.timedelta(1)
        return d.isoformat()
    def buy(k, d, euros, how="PLAN"):
        if d > today.isoformat() or d not in P[k]: return
        lots.setdefault(k, []).append([d, round(euros / P[k][d], 4), float(euros), how]); paid[d[:7]] = paid.get(d[:7], 0) + euros; pays.append((d, "Purchase %s" % THINGS[k][0], -euros, "Funds and Shares", BROKER))
    pays = []; plan = {"XF0000000018": [120, 140, 165, 190, 230, 255, 275], "XF0000000026": [40, 40, 45, 55, 65, 70, 70], "XF0000000034": [0, 30, 30, 35, 35, 45, 45], "XF0000000042": [0, 0, 0, 90, 130, 160, 185], "XF0000000059": [35, 35, 45, 45, 55, 55, 65]}
    shares = [("XS0000000046", 3, 370), ("XS0000000012", 9, 480), ("XS0000000053", 15, 290), ("XS0000000038", 21, 560), ("XS0000000020", 30, 410), ("XS0000000046", 37, 440), ("XS0000000012", 46, 530), ("XS0000000020", 55, 390), ("XS0000000038", 64, 610), ("XS0000000012", 73, 470)]
    for n, m in enumerate(months):
        for k, e in plan.items():
            if e[min(n // 12, 6)]: buy(k, day(m, 5), e[min(n // 12, 6)])
        for k, i, e in shares:
            if i == n: buy(k, day(m, 14), e, "SINGLE")
        if m[5:] == "10" and n > 8: d = day(m, 21); buy("XF0000000067", d, round(P["XF0000000067"].get(d, 700)), "SINGLE")
        if n == 51: d = day(m, 16); u = round(lots["XS0000000053"][0][1] / 2, 4); sells["XS0000000053"] = [[d, u, round(u * P["XS0000000053"][d], 2)]]; pays.append((d, "Sale Echo Lane Networks", sells["XS0000000053"][0][2], "Funds and Shares", BROKER))
        if m[5:] == "05":
            for k in ("XS0000000046", "XS0000000020"):
                u = sum(r[1] for r in lots.get(k, []) if r[0][:7] < m); d = day(m, 20)
                if u and d <= today.isoformat(): v = round(u * P[k][d] * .025, 2); divs.setdefault(k, []).append([d, v]); pays.append((d, "Dividend " + THINGS[k][0], v, "Interest", BROKER))
    store.save(book.THINGS, {k: {"name": "Government Bond Fund" if K > 1 and t[0].startswith("Calm ") else t[0], "acct": t[1], "group": t[2], "kind": t[3], **({"why": WHY[k][0], "out": WHY[k][1]} if k in WHY else {})} for k, t in THINGS.items()}); store.save(book.TRADES, {"lots": big(lots), "sells": big(sells), "divs": {k: [[r[0], round(r[1] * K, 2)] for r in x] for k, x in divs.items()}})
    # ---------- daily life ----------
    bought, car = months[25], months[33]; cost, price, credit = 14300, 274000 if K == 1 else 158000, 203000 if K == 1 else 92000
    for n, m in enumerate(months):
        r = random.Random("life" + m); y = n // 12; up2 = 1.03 ** y; o = lambda a, s=.12: round(a * up2 * (1 + r.uniform(-s, s)), 2); add = lambda d, t, v, s, w="": pays.append(("%s-%02d" % (m, min(d, int(book.end(m)[8:]))), t, round(v, 2), s, w or t))
        add(25, "Salary", round(3190 * 1.027 ** y, 2), "Salary", "Paper Boat Company")
        if m[5:] == "11": add(25, "Bonus of the year", round(2150 * 1.03 ** y * r.uniform(.8, 1.3), 2), "Bonus", "Paper Boat Company")
        if m < bought: add(1, "Rent", -735, "Home Rent", "Landlord Example")
        if m == bought: add(17, "Notary, tax and agent", -cost, "Home Purchase Costs", "Notary Example"); add(22, "Wooden stove", -4650, "Furniture", "Stove Maker Example")
        if m > bought: add(4, "Home loan, instalment", -872, "Home Loan", BANK)
        if m > bought and m[5:] == "09": add(12, "Home loan, extra payment", -1700, "Home Loan", BANK)
        if m > car: add(19, "Van loan, instalment", -187, "Car Loan", BANK)
        add(7, "Electricity", -o(67, .02), "Electricity", "Example Power"); add(10, "Water", -o(29, .02), "Water", "Example Waterworks"); add(13, "Internet at home", -28.6, "Internet", "Example Telecom"); add(16, "Mobile phone", -14.7, "Phone", "Example Telecom"); add(3, "Film subscription", -8.4, "Subscriptions", "Reel Example"); add(21, "Audio book subscription", -6.7, "Subscriptions", "Story Example"); add(12, "Donation", -17, "Donations", "Hedgehog Rescue Example")
        for s, k, v in (("Groceries", 8, 39), ("Restaurants", 2, 36), ("Coffee", 5, 6), ("Drugstore & Household", 2, 19), ("Fuel", 2, 51), ("Clothing", 1, 54), ("Pharmacy", 1, 12), ("Train and Bus", 3, 16), ("Bakery", 4, 5), ("Takeaway and Delivery", 1, 21), ("Hairdresser", 1, 27), ("Sports and Gym", 2, 13), ("Parking and Tolls", 1, 6)):
            for _ in range(max(1, k + r.randint(-1, 1))): w = r.choice(SHOPS[s]); add(r.randint(1, 28), w, -o(v, .45), s, w)
        if r.random() < .4: add(23, "Moonlight Cinema", -o(24), "Cinema and Concerts")
        for s, k, v in (("Stationery", .3, 11), ("Gifts", .35, 33), ("Books", .4, 17), ("Miscellaneous", .4, 18), ("Days Out", .25, 39)):
            if r.random() < k: w = r.choice(SHOPS[s]); add(r.randint(1, 28), w, -o(v, .4), s, w)
        if r.random() < .14: add(14, "Spark and Socket", -o(165, .5), "Electronics")
        if r.random() < .2: add(21, "Repair at home", -o(104, .6), "House Maintenance", "Ladder and Bucket Example")
        if r.random() < .12: add(9, "Pottery course", -o(83, .4), "Courses", "Clay Studio Example")
        for mm, s, v in (("02", "Car Insurance", 397), ("03", "Liability Insurance", 53), ("06", "Life Insurance", 143), ("08", "Disability Insurance", 436), ("11", "Home Insurance", 231)):
            if m[5:] == mm and (s != "Home Insurance" or m > bought): add(5, s, -round(v * 1.02 ** y, 2), s, INSURER)
        if m[5:] == "06": add(11, "Night train to the lakes", -o(285), "Train Journeys", "Example Rail"); add(20, "House at the lake", -o(870), "Hotels", "Heron Lake Example")
        if m[5:] == "08" and y:
            v = settled(y - 1); t = "%d" % (int(m[:4]) - 1) if K == 1 else "AY %s-%02d" % (m[:4], (int(m[:4]) + 1) % 100); add(11, ("Tax refund " if v > 0 else "Income tax ") + t, v, "Tax Refund" if v > 0 else "Taxes", "Tax Office Example")
        if m[5:] == "04": add(24, "Van service", -o(275), "Car Service", "Garage Example")
        if m[5:] == "02": add(6, "Flights to the island", -o(345), "Flights", "Example Air"); add(8, "Guest house on the island", -o(465), "Hotels", "Pelican House Example")
        if m[5:] in ("06", "12"): add(29, "Interest on savings", 74 + 11 * y, "Interest", BANK)
    away = {"Liability Insurance", "Disability Insurance"} if K > 1 else (); pays = sorted(p for p in pays if p[0] <= today.isoformat() and p[3] not in away)
    # ---------- the accounts, month by month ----------
    cur, sav, giro, store_ = 1900., 88000., {}, {}
    for n, m in enumerate(months):
        cur += sum(p[2] for p in pays if p[0][:7] == m)
        if m == bought: sav -= 71000 + cost + 4650; cur += cost + 4650
        x = round(cur - 1750 - 600 * random.Random(m).random(), -1)
        if x: sav += x; cur -= x; pays.append((min(book.end(m), today.isoformat()), "To the savings account" if x > 0 else "From the savings account", -x, "Bank Transfer", BANK))
        giro[m], store_[m] = round(cur, 2), round(sav, 2)
    car0, home0 = 17200, price; homes = {m: round(home0 * 1.018 ** ((n - 25) / 12), -2) for n, m in enumerate(months) if n >= 25}; cars = {m: round(car0 * .86 ** ((n - 33) / 12), -1) for n, m in enumerate(months) if n >= 33}
    acc = lambda i, n, k, by="", **x: {"id": i, "name": n, "cls": book.KINDS[k][0], "kind": book.KINDS[k][1], "category": book.KINDS[k][2], "country": land.name(), "by": by, **x}
    loans = {"home-loan": {"start": bought, "amount": credit, "rate": .0265, "payment": 872., "extra": {"09": 1700.}, "until": "%d-02" % (y0 + 13), "max": 9700, "subs": ["Home Loan", "Home Purchase Costs"]}, "car-loan": {"start": car, "amount": 10400, "rate": .0425, "payment": 187., "subs": ["Car Loan"]}}
    if K > 1:  # the interest of a home loan in India moves with the market, so it has no end
        for m in (giro, store_, homes, cars): m.update({k: round(v * K, 2) for k, v in m.items()})
        for i, rate in (("home-loan", .0845), ("car-loan", .0925)): l = loans[i]; l.update(amount=l["amount"] * K, payment=l["payment"] * K, rate=rate); l.pop("until", None); l.pop("max", None); l.update(extra={k: v * K for k, v in l["extra"].items()}) if "extra" in l else None
    pays = [(d, t, round(v * K, 2), s, w) for d, t, v, s, w in pays]; old = store.load(paths.CONFIG, None) or {}
    c = {**book.FIRST, "sample": today.isoformat(), "accounts": [acc("current", "Current account", "cash", BANK), acc("savings", "Savings account", "cash", BANK), acc("funds", "Funds", "funds", BROKER, **{"from": "trades"}), acc("shares", "Single companies", "funds", BROKER, **{"from": "trades"}), acc("bonds", "Bonds", "bonds", BROKER, **{"from": "trades"}), acc("gold", "Gold coins", "gold", "", **{"from": "trades"}), acc("home", "Cottage", "home"), acc("car", "Camper van", "car"), acc("home-loan", "Home loan", "loan", BANK), acc("car-loan", "Van loan", "debt", BANK)],
         "entries": {"current": giro, "savings": store_, "home": homes, "car": cars}, "loans": loans, "interest": {"savings": {p[0][:7]: p[2] for p in pays if p[1] == "Interest on savings"}}, "plans": [{"isin": k, "name": THINGS[k][0], "amount": e[6] * K, "day": 5} for k, e in plan.items()], "forecast": old.get("forecast") or {**book.FIRST["forecast"], **land.look()["forecast"]}}
    store.save(paths.CONFIG, c)
    # ---------- the payments ----------
    with ledger.db() as q:
        if not q.execute("select 1 from category").fetchone():
            q.executemany("insert into category(cat,sub,kind) values(?,?,?)", CATS); q.executemany("insert into category_rule(pos,text,applies,action,sub) values(?,?,?,?,?)", [(n + 1., t, "Counterparty", "Categorise", s) for n, (t, s) in enumerate([("Marigold Market", "Groceries"), ("Reel Example", "Subscriptions"), ("Milestone Fuel", "Fuel"), ("Example Power", "Electricity"), ("Clover Pharmacy", "Pharmacy")])])
        have = {r[0] for r in q.execute("select bank_id from payment")}
        for n, (d, t, v, s, w) in enumerate(sorted(pays)):
            i = "sample-%s-%s-%s" % (d, t, int(round(v * 100)))
            if i in have: continue
            late = d >= (today - dt.timedelta(20)).isoformat() and s in ("Electronics", "Clothing"); q.execute("insert into payment(date,text,cents,sub,status,note,partner,source,imported,bank_id) values(?,?,?,?,?,?,?,?,?,?)", (d, t, int(round(v * 100)), "" if late else s, "Review" if late else "OK", "", w, "Bank · " + BANK, d, i)); have.add(i)
        if not q.execute("select 1 from payment_import").fetchone(): q.execute("insert into payment_import(at,file,source,rows,new,dup,skip,review,checks) values(?,?,?,?,?,?,?,?,?)", (today.isoformat() + " 08:00:00", "sample.csv", "Bank · " + BANK, len(pays), len(pays), 0, 0, 0, 0))
    papers(today, y0, K); portfolio.look(today); book.roll(today); settings(today, S)


def settings(today, S):
    K = 25 if rupees() else 1
    """what a person would have chosen. Written once, then it belongs to whoever tries it out"""
    y = today.year; f = S("window.json")
    if not os.path.exists(f):
        store.save(f, {"name": "Alex", **({} if rupees() else {"work": {"class": 1, "child": False, "born": y - 33, "insured": 96, "care": 0}}), "saving": ["Investments"], "outside": ["Transfer"], "cover": ["Insurance"], "back": ["Refunds or Adjustments"], "good": GOOD, "need": NEED, "keep": ["gold"], "by": {**{k: INSURER for k in ("Car Insurance", "Liability Insurance", "Life Insurance", "Disability Insurance", "Home Insurance")}, "current": BANK, "savings": BANK, "home-loan": BANK, "car-loan": BANK, "funds": BROKER, "shares": BROKER, "bonds": BROKER}, "inside": INSIDE, "pots": [{"id": "p1", "name": "Travel", "month": 135 * K, "subs": HOLIDAY}]})
    if not os.path.exists(S("papers.json")):
        day = lambda n: (today + dt.timedelta(n)).isoformat(); P = lambda n, k, area, i, t, s, todo="", by="", **x: {"id": "p%d" % n, "kind": k, "area": area, "i": i, "t": t, "s": s, "todo": todo, "by": by, **x}
        store.save(S("papers.json"), {"asOf": today.isoformat(), "done": {"p4": day(-12)}, "items": [
            P(1, "do", "Home", "file-text", "Send in the reading of the water meter", "The waterworks ask for it once a year.", "Read the meter and type the figure in on their page", day(11)), P(2, "do", "Home", "zap", "Look for cheaper electricity", "The price is only fixed until spring.", "Compare three offers", day(41)),
            P(3, "do", "Home", "house", "Paint the garden fence", "It can wait for a dry week.", "", "", road={"t": "Paint the garden fence", "s": "Paint and brushes, some day in summer"}), P(4, "do", "Car", "car", "Register the camper van at the new address", "It was done at the town hall.", ""), P(5, "know", "Work", "lightbulb", "Two free days for moving house", "The Paper Boat Company gives them once.")]})
    if store.load(S("groups.json"), None) is None:
        G = [("growth", "Growth", {"kind": "share", "low": 45, "high": 65}), ("house-money", "House money", {"kind": "share", "low": 15, "high": 28}), ("single-companies", "Single companies", {"kind": "share", "low": 5, "high": 18}), ("quiet-part", "Quiet part", {"kind": "share", "low": 15, "high": 35})]
        store.save(S("groups.json"), {"groups": [{"id": i, "name": n, "broker": n, "goal": g} for i, n, g in G], "own": {}, "goals": [{"id": "cottage-paid", "name": "The cottage is paid", "kind": "debt", "accounts": ["home-loan", "car-loan"], "funds": ["g:house-money"]}, {"id": "work-if-i-like", "name": "Work only if I like", "kind": "free", "funds": ["g:growth", "g:single-companies"]}, {"id": "around-the-sea", "name": "By van around the Baltic Sea" if K == 1 else "By van along the coast", "kind": "amount", "amount": 52000 * K, "by": "%d-05" % (y + 3), "funds": ["a:savings"]}]})
    if K > 1 and not os.path.exists(S("pension.json")):
        store.save(S("pension.json"), {"asOf": today.isoformat(), "state": {"by": land.look()["pension"], "eps": True, "basic": 37000, "start": "%d-08" % (y + 27), "points": 7, "value": round(land.look()["ceiling"] / 70, 4), "perYear": 1, "base": []}, "protect": [{"name": "Life insurance", "by": INSURER, "sum": 7500000, "until": "%d-08" % (y + 24), "note": "Paid once to the family", "short": "Paid once"}]})
    if not os.path.exists(S("pension.json")):
        pts = lambda n: round(.79 + .025 * n, 3); B = [[y - 7 + n, round(36400 * 1.034 ** n)] for n in range(7)]; late, soon = "%d-05" % (y + 34), "%d-05" % (y + 30)
        store.save(S("pension.json"), {"asOf": today.isoformat(), "state": {"by": "State pension", "start": late, "early": soon, "less": 14.4, "points": round(sum(pts(n) for n in range(7)), 1), "value": 40.8, "perYear": .97, "rate": 18.6, "base": B},
            "work": {"by": "Paper Boat Company", "paid": [[b[0], round(b[1] * .015)] for b in B[2:]], "old": {"asOf": "%d-02" % y, "start": late, "early": soon, "growth": 3.5, "prices": 2, "sure": 131, "likely": 267, "sureCash": 33700, "likelyCash": 68900, "stop": 41}},
            "protect": [{"name": "Life insurance", "by": INSURER, "sum": 115000, "until": "%d-08" % (y + 24), "note": "Paid once to the family", "short": "Paid once"}, {"name": "If you cannot work", "by": INSURER, "month": 1150, "until": "%d-09" % (y + 31), "note": "Every month, own contract", "short": "Own contract"}, {"name": "If you cannot work", "by": "State pension", "month": 795, "until": late, "note": "Every month, by law", "short": "By law, if it lasts"}],
            "health": {"name": "Example Health", "by": "Example Health", "asOf": today.isoformat()[:7], "parts": [["Health insurance", 822, 411], ["Care insurance", 202, 115]], "years": [[y - 4 + n, 12 if n < 4 else today.month, round((454 + 18 * n) * (12 if n < 4 else today.month)), round((436 + 15 * n) * (12 if n < 4 else today.month)), 4837 + 170 * n] for n in range(5)]}})


if __name__ == "__main__": make()
