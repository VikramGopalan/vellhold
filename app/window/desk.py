"""desk.py: the app window, served by the program on this Mac at /app. It only listens to pages of its own.
  /app          the page: web/window, without figures
  /app/data     all figures (figures.py)      /app/pay?m=2026-12&c=Housing   the single payments
  /app/act      changes: goals and their funds, groups, reading rules, names of columns. Everything else is changed where it was before"""
import json, os, re, sys, threading, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
import paths
WEB = os.path.join(paths.WEB, "window"); ONE = threading.Lock()


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f: return f.read()


def page():
    font = "".join(re.findall(r"@font-face\s*\{font-family:Metropolis[^}]*\}", read(paths.SHARED, "fonts.css"))); mark = {}
    for k in ("dark", "light"):
        s = re.sub(r"<\?xml.*?\?>|<metadata>.*?</metadata>", "", read(paths.SHARED, "icon", "vellhold-%s.svg" % k), flags=re.S)
        for i in "bg w v t g c".split(): s = s.replace('id="%s"' % i, 'id="mk%s"' % i).replace("url(#%s)" % i, "url(#mk%s)" % i)
        mark[k] = s.replace("0 0 1024 1024", "98 98 828 828", 1).replace("<svg ", '<svg aria-hidden="true" ', 1)
    t = read(WEB, "page.html")
    for a, b in (("/*SWAP*/", read(paths.SHARED, "cards", "one.js").split("// swap:start")[1].split("// swap:end")[0]), ("/*FONT*/", font), ("/*CSS*/", read(WEB, "page.css") + "\n" + read(WEB, "year.css") + "\n" + read(WEB, "looks.css") + "\n" + read(WEB, "start.css")), ("/*ICONS*/", "const ICONS = %s, MARK = %s;" % (read(WEB, "icons.json").strip(), json.dumps(mark).replace("</", "<\\/"))), ("/*LOGOS*/", "const LOGO = %s, BY = %s;" % (logos(), "{}")), ("/*LOOKS*/", "\n".join(read(WEB, f + ".js") for f in ("kits", "toon", "saga", "kits_story", "icons", "land"))), ("/*JS*/", read(WEB, "page.js").replace("/*MORE*/", read(WEB, "year.js") + "\n" + read(WEB, "tales.js") + "\n" + read(WEB, "growth.js") + "\n" + read(WEB, "ways.js") + "\n" + read(WEB, "cashpay.js") + "\n" + read(WEB, "kits_books.js") + "\n" + read(WEB, "moved.js") + "\n" + read(WEB, "more.js") + "\n" + read(WEB, "depth.js") + "\n" + read(WEB, "invest.js") + "\n" + read(WEB, "renew.js"), 1))): t = t.replace(a, b, 1)
    return t


def logos():
    """the company logos, the own ones first"""
    sys.path.insert(1, os.path.join(paths.APP, "shared")); import ownlogos, store
    try: return json.dumps(ownlogos.add({}, {i: [h.get("name")] for i, h in (store.load(paths.BROKER_DATA, None) or {"holdings": {}})["holdings"].items()})).replace("</", "<\\/")
    except Exception as e: print("Logos:", type(e).__name__, flush=True); return "{}"


def act(j):
    import connectors, groups, ledger
    do = j.get("do")
    if do == "group": groups.save({k: j[k] for k in ("id", "name", "goal") if k in j})
    elif do == "cash": import cashpay; return cashpay.pay(j)
    elif do == "link.say": import links; links.say(j)
    elif do == "year": import year; year.save(j)
    elif do == "paper": import papers; papers.tick(str(j.get("id")), bool(j.get("on")))
    elif do == "paper.save": import papers; papers.save(j)
    elif do == "paper.remove": import papers; papers.remove(str(j.get("id")))
    elif do == "work": import risks; risks.save(j)
    elif do == "group.remove": groups.remove(j.get("id"))
    elif do == "goal": groups.goal_save({k: v for k, v in j.items() if k != "do"})
    elif do == "goal.remove": groups.goal_remove(j.get("id"))
    elif do == "group.put": groups.put(str(j.get("isin")), j.get("id"))
    elif do == "month": sys.path.append(os.path.join(paths.APP, "home")); import month; month.tick(str(j.get("k")), bool(j.get("on")))
    elif do in ("repay", "keep", "sizes"): import figures; getattr(figures, do)(j)
    elif do in ("account", "value", "trade"): import book, portfolio; getattr(book, do)(j); portfolio.look()
    elif str(do).startswith("deep."):
        import deep; deep.act(j)
        if "dividend" in do: import portfolio; portfolio.look()
    elif do == "account.remove": import book; book.remove(j.get("id"))
    elif do == "look": import figures; figures.look_save(j)
    elif do == "rule": ledger.rule_save(j)
    elif do == "rule.remove": ledger.rule_delete(j.get("id"))
    elif do == "rule.try": return {"try": ledger.rule_try(j)}
    else: raise groups.No("This is not possible here.")
    return {"ok": True}


def get(h, path, mine):
    """True if it answered"""
    if path not in ("/app", "/app/data", "/app/pay"): return False
    if path != "/app" and not mine(h): h.send(403, {"error": "Not allowed"}); return True
    import figures
    try:
        if path == "/app": h.send(200, page().encode("utf-8"), "text/html")
        elif path == "/app/data":
            with ONE: j = figures.all()                   # one after the other: several at once hold each other up for minutes
            h.send(200, j)
        else:
            q = urllib.parse.parse_qs(h.path.partition("?")[2]); h.send(200, figures.payments(q.get("m", [""])[0], q.get("c", [""])[0]))
    except (BrokenPipeError, ConnectionResetError): pass
    except Exception as e:
        print("Window:", type(e).__name__, e if isinstance(e, KeyError) else "", flush=True); h.send(500, {"error": "Some figures could not be read (%s)." % type(e).__name__})
    return True


def post(h, path, mine):
    if path != "/app/act": return False
    if not mine(h) or h.headers.get("X-Summary") != "act" or not h.same_origin(): h.send(403, {"error": "Not allowed"}); return True
    try: h.send(200, act(json.loads(h.rfile.read(min(int(h.headers.get("Content-Length") or 0), 8000)) or b"{}")))
    except Exception as e:
        print("Window:", type(e).__name__, flush=True); h.send(200, {"error": str(e) if type(e).__name__ == "No" else "This could not be saved. Load the page again."})
    return True
