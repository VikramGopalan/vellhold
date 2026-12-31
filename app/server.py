"""server.py: Vellhold. One program for everything, only the standard library. It answers on this computer alone (127.0.0.1), and only pages of its own.
python3 server.py            opens the app in the browser
python3 server.py --quiet    without opening it
The program that is started only watches: it starts a second one that does the work (--child), and starts it again after an update of the program.
An update takes the files of the inbox, asks for the prices of today, works out every month anew and makes a backup. It runs at a press, and by itself twice a day."""
import datetime as dt, http.server, json, os, shutil, sys, threading, time, traceback, urllib.parse, webbrowser
sys.dont_write_bytecode = True; sys.setswitchinterval(.0005)  # a short turn for everyone, so that a page never waits long for another one
APP = os.path.dirname(os.path.abspath(__file__)); sys.path[0:0] = [APP] + [os.path.join(APP, x) for x in ("income", "books", "home", "window", "sample", "shared")]
import paths, store, connectors, land, book, cats, portfolio, ledger, learn, month, backup, desk, figures, renew, trouble
PORT = int(os.environ.get("VELLHOLD_PORT") or 8790); LOCK = threading.Lock(); STATUS = os.path.join(paths.STATE, "last-update.json")
VER = store.load(os.path.join(APP, "releases.json"), {}).get("version", "")
JOB = {"busy": False, "net": False, "no": 0, "steps": {}, "say": {}}  # net: it only waits for the internet, the pages may write meanwhile. no: the number of the update
class Gone(Exception): pass  # the app was begun anew while an update ran
NAMES = {"pay": "The files in the inbox", "price": "The prices of today", "all": "Every month", "save": "The backup"}


def started(): return store.load(paths.CONFIG, None) is not None
def sample(): return (store.load(paths.CONFIG, None) or {}).get("sample")


def stamp():
    f = [paths.CONFIG, paths.WORTH, paths.BROKER_DATA, os.path.join(paths.DATA, "settings", "groups.json"), os.path.join(paths.DATA, "settings", "window.json"), os.path.join(paths.DATA, "settings", "explained.json"), *(os.path.join(paths.DATA, "settings", n) for n in ("years.json", "papers.json"))]
    t = os.path.getmtime(paths.DATABASE) if os.path.exists(paths.DATABASE) else 0; return "-".join("%x" % int(store.when(p)) for p in f) + "-%x" % int(t)


def waiting():
    """what lies in the inbox: (broker lists, bank statements, unknown files)"""
    trades, bank, other = [], [], []
    for n in sorted(os.listdir(paths.INBOX)) if os.path.isdir(paths.INBOX) else []:
        p = os.path.join(paths.INBOX, n)
        if n.startswith((".", "~$")) or n.lower() in ("desktop.ini", "thumbs.db") or not os.path.isfile(p): continue
        try: k = connectors.whose(p)
        except Exception: k = ""
        (trades if k == "broker_csv" else bank if k == "bank_csv" else other).append(p)
    return trades, bank, other


def work():
    my = JOB["no"]
    class Hold:
        """the prices are here: now nobody else writes"""
        def __enter__(self):
            LOCK.acquire()
            if JOB["no"] != my: LOCK.release(); raise Gone()
            JOB["net"] = False
        def __exit__(self, *a): LOCK.release()
    def step(k, f):
        if JOB["no"] != my: raise Gone()
        JOB["steps"][k] = {"s": "run", "say": ""}
        try: t = f() or ""; JOB["steps"][k] = {"s": "bad" if t else "ok", "say": t}
        except Gone: raise
        except Exception as e: print("Update,", k + ":", type(e).__name__, flush=True); JOB["steps"][k] = {"s": "bad", "say": str(e) if type(e).__name__ == "No" else NAMES[k] + " could not be finished. The last figures stay."}
    def files():
        if sample(): return ""  # a real file never goes into the invented household
        t, b, _ = waiting(); bad = []; why = ""
        for p in t:
            if book.broker_file(p) is None: bad.append(os.path.basename(p)); continue
            d = os.path.join(paths.BROKER, "imported"); os.makedirs(d, exist_ok=True); shutil.move(p, os.path.join(d, time.strftime("%Y%m%d-%H%M%S ") + os.path.basename(p)))
        if b: r = ledger.bring(b); bad += r["bad"]; why = r.get("say", ""); learn.sort(); learn.sync()
        return "%s stays in the inbox. %s" % (bad[0], why) if bad and why else "This file could not be read and stays in the inbox: " + bad[0] if bad else ""
    def ask():
        if sample(): import household; household.make(); return ""
        JOB["net"] = True
        try: lost = portfolio.renew(hold=Hold())
        finally:
            if JOB["no"] == my: JOB["net"] = False
        return "No price today for %s. The last one stays." % ", ".join(lost[:3]) if lost else ""
    try:
        step("pay", files); step("price", ask); step("all", lambda: (portfolio.look(), book.roll(), None)[2]); step("save", backup.save)
        os.makedirs(paths.STATE, exist_ok=True)
        with open(STATUS, "w", encoding="utf-8") as f: json.dump({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "steps": JOB["steps"]}, f)
    except Gone: pass
    finally:
        if JOB["no"] == my: JOB["busy"] = False


def update():
    with LOCK:
        if JOB["busy"] or not started(): return
        JOB.update(busy=True, net=False, no=JOB["no"] + 1, steps={k: {"s": "wait", "say": ""} for k in NAMES})
    threading.Thread(target=work, daemon=True).start()


def last():
    try:
        with open(STATUS, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def again():
    """the answer goes out first, then the program ends, and the watching one starts it anew"""
    threading.Timer(.7, lambda: os._exit(renew.AGAIN)).start()


def program(f, *a):
    """changes the program or takes back a day. Nothing else may write meanwhile"""
    if "--child" not in sys.argv: raise book.No("Start Vellhold with its start file, then it can renew itself.")
    LOCK.acquire()
    try:
        if JOB["busy"]: raise book.No("An update of your figures is running. Try again in a moment.")
        JOB["busy"] = True
    finally: LOCK.release()
    try: r = f(*a)
    except BaseException: JOB["busy"] = False; raise
    again(); return r


def report():
    if not started(): return {"busy": False, "todo": [], "rows": [], "steps": {}, "saved": ""}
    todo = []; old = last(); t, b, other = waiting(); turn = month.month(); left = [x for x in turn["items"] if not x[5]]
    if not JOB["busy"]: todo += [[k, v["say"], "", ""] for k, v in old.get("steps", {}).items() if v["s"] == "bad"]
    with ledger.db() as c: n = c.execute("select count(*) from payment where status in (?,?)", ledger.WAIT).fetchone()[0]
    if n: todo.append(["pay", "%d payment%s you to choose a category." % (n, " needs" if n == 1 else "s need"), "review", "Review"])
    if (t or b) and not JOB["busy"]: todo.append(["pay", "%d new file%s in the inbox. Press Update." % (len(t + b), " lies" if len(t + b) == 1 else "s lie"), "", ""])
    if other: todo.append(["pay", "The app does not know the file “%s” in the inbox." % os.path.basename(other[0])[:80], "inbox", "Open the inbox"])
    if left: todo.append(["month", "Your monthly round for " + dt.date(int(turn["m"][:4]), int(turn["m"][5:]), 1).strftime("%B"), "month", "Open", "%d of %d still to do: %s" % (len(left), len(turn["items"]), ", ".join(x[1] for x in left))])
    return {"month": turn, "busy": JOB["busy"], "saving": False, "saved": backup.when(), "login": False, "sign": {}, "steps": JOB["steps"] if JOB["busy"] else {}, "time": old.get("time", ""), "rows": [], "todo": todo}


def files(j):
    """an answer of the page. What belongs to the files of the moment is also noted for the map of what they changed"""
    import touched
    if j.get("do") == "files": touched.begin(); return {"ok": True}
    r = learn.act(j)
    if isinstance(r, dict) and "ask" in r and j.get("file"): trouble.table(j["file"])
    if j.get("do") == "drop": touched.forget(os.path.basename(str(j.get("file"))))
    elif j.get("do") in ("sort", "prices", "assign") or j.get("letter"): touched.finish()
    return r


def leave():
    """a new beginning does not wait for prices: the update that asks for them ends without writing"""
    if JOB["busy"] and not JOB["net"]: raise book.No("An update is running. Try again in a moment.")
    if JOB["busy"]: JOB.update(busy=False, net=False, no=JOB["no"] + 1)


def begin(j):
    import touched
    touched.forget()
    """the first start, or the change from the sample to an empty app. What was there goes into backups, nothing is deleted"""
    how = j.get("how")
    if how == "fresh":  # the very first screen again. Everything that was there goes into the backups
        with LOCK:
            leave()
            if started():
                to = os.path.join(paths.BACKUPS, "before a new start " + time.strftime("%Y-%m-%d %H.%M.%S")); os.makedirs(paths.BACKUPS, exist_ok=True); os.rename(paths.DATA, to); os.makedirs(paths.DATA, exist_ok=True)
                left = [n for n in os.listdir(paths.INBOX) if not n.startswith(".")] if os.path.isdir(paths.INBOX) else []
                for n in left: os.makedirs(os.path.join(to, "inbox"), exist_ok=True); shutil.move(os.path.join(paths.INBOX, n), os.path.join(to, "inbox", n))  # files of the time before do not come into the new start
            return
    name = " ".join(str(j.get("name") or "").split())[:40]
    if how not in ("sample", "empty"): raise book.No("This is not possible here.")
    if started() and not sample(): raise book.No("Your own figures are here already.")
    with LOCK:
        leave()
        if started(): os.makedirs(paths.BACKUPS, exist_ok=True); os.rename(paths.DATA, os.path.join(paths.BACKUPS, "sample " + time.strftime("%Y-%m-%d %H.%M.%S")))
        os.makedirs(os.path.join(paths.DATA, "settings"), exist_ok=True); os.makedirs(paths.INBOX, exist_ok=True); os.makedirs(paths.INCOME, exist_ok=True); ledger.make(paths)
        if how == "sample": import household; land.choose(j.get("land")); household.make(); return
        land.choose(j.get("land")); store.save(os.path.join(paths.DATA, "settings", "window.json"), {"name": name, "saving": ["Investments"], "outside": ["Transfer"], "cover": ["Insurance"], "back": ["Refunds or Adjustments"], "need": [], "good": []}); cats.ready()
        store.save(os.path.join(paths.DATA, "settings", "groups.json"), {"groups": [], "own": {}, "goals": []}); store.save(paths.CONFIG, {**book.FIRST, "forecast": {**book.FIRST["forecast"], **land.look()["forecast"]}}); portfolio.look(); book.roll()


class Page(http.server.BaseHTTPRequestHandler):
    server_version = "Vellhold"
    def log_message(self, *a): pass

    def send(self, code, body, kind="application/json", extra=None):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8"); self.send_response(code)
        for k, v in {"Content-Type": kind + "; charset=utf-8", "Content-Length": str(len(b)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'self' 'unsafe-inline' data: blob:; frame-ancestors 'self'", **(extra or {})}.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def here(self): own = "127.0.0.1:%d" % PORT; return self.headers.get("Host") in (own, own.replace("127.0.0.1", "localhost"))
    def same_origin(self): o = self.headers.get("Origin"); return self.here() and (o is None or o == "http://" + self.headers.get("Host"))
    @staticmethod
    def mine(h): return h.here() and h.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin")

    def do_GET(self):
        path = self.path.partition("?")[0]
        try:
            if not self.here() or not (self.mine(self) or self.headers.get("Sec-Fetch-Mode") == "navigate"): return self.send(403, {"error": "Not allowed"})
            if path == "/": return self.send(302, b"", "text/html", {"Location": "/app"})
            if path.startswith("/app"): return desk.get(self, path, self.mine) or self.send(404, {"error": "Not found"})
            if not self.mine(self): return self.send(403, {"error": "Not allowed"})
            if path == "/income/review": return self.send(200, ledger.review().encode("utf-8"), "text/html")
            if path == "/income/data": return self.send(200, {**ledger.state(), "flow": figures.flow(), "cur": land.look()["cur"]})
            if path == "/start/data": return self.send(200, learn.state())
            if path == "/home/stamp": return self.send(200, {"stamp": stamp(), "ver": VER, "updating": JOB["busy"]})
            if path == "/home/update": return self.send(200, report())
            if path == "/program/state": return self.send(200, {**renew.state(), "trouble": trouble.report()})
            if path == "/guide": return self.send(200, open(os.path.join(paths.ROOT, "Guide.html"), "rb").read(), "text/html")
            self.send(404, {"error": "Not found"})
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e: print(path, type(e).__name__, flush=True); traceback.print_exc() if os.environ.get("VELLHOLD_DEBUG") else None; self.send(500, {"error": "This page could not be made (%s)." % type(e).__name__})

    def do_POST(self):
        path = self.path.partition("?")[0]; want = {"/app/act": "act", "/income/act": "act", "/home/update": "update", "/begin": "begin", "/start/act": "start", "/start/upload": "start", "/ai/act": "ai", "/program/act": "program", "/program/file": "program"}.get(path)
        if not want or not self.mine(self) or not self.same_origin() or self.headers.get("X-Summary") != want: return self.send(403, {"error": "Not allowed"})
        try:
            if path == "/app/act": return desk.post(self, path, self.mine)
            if path == "/start/upload":
                n = int(self.headers.get("Content-Length") or 0)
                if n > 40e6: raise book.No("This file is larger than 40 MB. Choose a shorter time at your bank.")
                import touched; u = learn.upload(urllib.parse.unquote(self.headers.get("X-Name") or ""), self.rfile.read(n), self.headers.get("X-Want") or "", urllib.parse.unquote(self.headers.get("X-Word") or "")); u.get("file") and touched.add(os.path.basename(urllib.parse.unquote(self.headers.get("X-Name") or "").replace("\\", "/"))[:100]); return self.send(200, u)
            if path == "/program/file":
                n = int(self.headers.get("Content-Length") or 0)
                if n > 60e6: raise book.No("This file is too large for an update of Vellhold.")
                b = self.rfile.read(n)
                if self.headers.get("X-Do") == "put": return self.send(200, program(renew.put, b))
                _, _, _, v, news = renew.look(b); have = renew.version(paths.ROOT); return self.send(200, {"v": v, "have": have, "s": "new" if renew.num(v) > renew.num(have) else "same" if renew.num(v) == renew.num(have) else "old", "news": news})
            j = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 60000 if path == "/ai/act" else 8000)) or b"{}")
            if path == "/ai/act": import helper; return self.send(200, helper.act(j, LOCK))
            if path == "/program/act":
                do = j.get("do")
                if do == "back": return self.send(200, program(renew.back))
                if do == "day": return self.send(200, program(renew.day, str(j.get("day"))))
                if do == "seen": renew.note(seen=True)
                elif do == "clear": trouble.clear()
                elif do == "page": trouble.page(j)
                return self.send(200, {"ok": True})
            if path == "/income/act": ledger.act(j); return self.send(200, {**ledger.state(), "flow": figures.flow(), "cur": land.look()["cur"]})
            if path == "/start/act":
                for _ in range(120):  # an update takes a few seconds, the file simply waits for it
                    if not JOB["busy"] or JOB["net"]: break
                    time.sleep(.25)
                with LOCK:
                    if JOB["busy"] and not JOB["net"]: raise book.No("An update is running. Try again in a moment.")
                    return self.send(200, files(j))
            if path == "/begin":
                begin(j)
                if started(): update()
                return self.send(200, {"ok": True})
            do = j.get("do")
            if do == "folder": self.open_inbox()
            elif do == "save": backup.save(True)
            else: update()
            self.send(200, report())
        except Exception as e: print(path, type(e).__name__, flush=True); traceback.print_exc() if os.environ.get("VELLHOLD_DEBUG") else None; self.send(200, {"error": str(e) if type(e).__name__ == "No" else "This could not be saved. Load the page again."})

    def open_inbox(self):
        import subprocess
        os.makedirs(paths.INBOX, exist_ok=True)
        if sys.platform == "darwin": subprocess.Popen(["/usr/bin/open", paths.INBOX])
        elif os.name == "nt": os.startfile(paths.INBOX)
        elif shutil.which("xdg-open"): subprocess.Popen(["xdg-open", paths.INBOX])


def clock():
    """twice a day, and once at the start when the last one is older than that"""
    while True:
        t = last().get("time", ""); old = (dt.datetime.now() - dt.datetime.fromisoformat(t)).total_seconds() if t else 1e9
        if started() and old > 12 * 3600: update()
        time.sleep(600)


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"  # Windows would let two programs answer at the same address


def instead():
    """ends the Vellhold of this same folder that still runs, and takes its place. None if something else is there"""
    import signal, subprocess
    if os.name == "nt": return None  # there the page of the running one is opened
    run = lambda *a: subprocess.run(a, capture_output=True, text=True, timeout=10).stdout
    try:
        for i in run("lsof", "-nP", "-t", "-iTCP:%d" % PORT, "-sTCP:LISTEN").split():
            cwd = [l[1:] for l in run("lsof", "-a", "-p", i, "-d", "cwd", "-Fn").splitlines() if l.startswith("n")]
            if "app/server.py" in run("ps", "-o", "command=", "-p", i) and cwd and os.path.realpath(cwd[0]) == os.path.realpath(os.path.dirname(APP)): os.kill(int(i), signal.SIGTERM)
        for _ in range(20):
            time.sleep(.25)
            try: return Server(("127.0.0.1", PORT), Page)
            except OSError: pass
    except (OSError, ValueError, subprocess.SubprocessError): pass


def watch():
    """starts the program, and starts it again after an update. If the new one does not answer, the one of before comes back"""
    import signal, subprocess
    kid = [None]; end = lambda *a: (kid[0] and kid[0].poll() is None and kid[0].terminate(), os._exit(0))
    for s in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, s): signal.signal(getattr(signal, s), end)
    arg = [a for a in sys.argv[1:] if a != "--child"]
    try:
        while True:
            kid[0] = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(paths.APP, "server.py"), "--child", *arg]); j = renew.noted()
            if "--again" in arg and j.get("to") and not j.get("ok"):
                if renew.answers(PORT, j["to"], kid[0]): renew.note(**{k: x for k, x in j.items() if k != "at"}, ok=True)
                else:
                    if kid[0].poll() is None: kid[0].terminate()
                    kid[0].wait()
                    print("The new version did not start. The one of before comes back.", flush=True)
                    if renew.undo(): continue
            c = kid[0].wait()
            if c != renew.AGAIN: return c if c > 0 else 0
            arg = ["--quiet", "--again"]
    except KeyboardInterrupt:
        try: kid[0].wait(5)
        except Exception: pass
        return 0


def main():
    if "--child" not in sys.argv: return watch()
    sys.stdout = trouble.Ear(sys.stdout)
    for p in (paths.INBOX, paths.DATA): os.makedirs(p, exist_ok=True)
    try: s = Server(("127.0.0.1", PORT), Page)
    except OSError:  # it runs already, perhaps with the program of before a new release
        s = instead()
    if not s:
        print("Vellhold is open already, perhaps from another folder. If you want the one of this folder, close the other small window first, then start again.", flush=True); webbrowser.open("http://127.0.0.1:%d/app" % PORT); time.sleep(8); return
    if started() and cats.ready():  # after a new release: what waited may be known now
        try: learn.act({"do": "sort"})
        except Exception as e: print("Sorting:", type(e).__name__)
    if started():
        book.cash_again()
        try: learn.plans_again()
        except Exception as e: print("Savings plans:", type(e).__name__)
    if not os.environ.get("VELLHOLD_TRIAL"): threading.Thread(target=clock, daemon=True).start()
    print("Vellhold runs on http://127.0.0.1:%d/app. Close this window to end it." % PORT, flush=True)
    if "--quiet" not in sys.argv: threading.Timer(.6, lambda: webbrowser.open("http://127.0.0.1:%d/app" % PORT)).start()
    try: s.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == "__main__": sys.exit(main())
