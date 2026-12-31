"""trouble.py: what went wrong, for the person who makes this app. Never a figure, a name or a text of the person: only the kind of the error and the place in the program.
It lies in data/state/trouble.json and leaves the computer only when the person sends it."""
import json, os, platform, re, sys, threading, time
import paths, store
FILE = os.path.join(paths.STATE, "trouble.json"); LOCK = threading.Lock(); OWN = ("No",); SEEN = [None]


def keep(kind, place, more=""):
    with LOCK:
        L = store.load(FILE, None) or []; now = time.strftime("%Y-%m-%d %H:%M"); x = next((x for x in L if (x["k"], x["p"], x.get("m", "")) == (kind, place, more)), None)
        if x: L.remove(x); x["n"] += 1; x["t"] = now
        else: x = {"k": kind, "p": place, "m": more, "n": 1, "t": now}
        try:
            os.makedirs(paths.STATE, exist_ok=True)
            with open(FILE, "w", encoding="utf-8") as f: json.dump((L + [x])[-60:], f)
        except OSError: pass


def error(e):
    """the kind of an error and the lines of this program it went through"""
    if e is None or e is SEEN[0] or type(e).__name__ in OWN: return
    SEEN[0] = e; t, P = e.__traceback__, []
    while t:
        f = t.tb_frame.f_code
        if os.path.abspath(f.co_filename).startswith(paths.APP): P.append("%s:%d %s" % (os.path.relpath(f.co_filename, paths.APP).replace("\\", "/"), t.tb_lineno, f.co_name))
        t = t.tb_next
    keep(type(e).__name__, " > ".join(P[-5:]))


class Ear:
    """listens to what the program prints: every error it swallows is printed while it is being handled"""
    def __init__(self, out): self.out = out
    def write(self, s):
        try: error(sys.exc_info()[1])
        except Exception: pass
        return self.out.write(s) if self.out else len(s)
    def flush(self): self.out and self.out.flush()
    def __getattr__(self, n): return getattr(self.out, n)


def page(j):
    """an error of the page. Digits are masked, and only errors of the language itself count"""
    k = str(j.get("k") or "")
    if k in ("TypeError", "ReferenceError", "RangeError", "SyntaxError"): keep(k, re.sub(r"[^\w.:/ >-]", "", str(j.get("p") or ""))[:80], re.sub(r"\d", "0", re.sub(r"[\"'“].*?[\"'”]", "…", str(j.get("m") or "")))[:120])


def table(file):
    """a table the app did not know: its headings and the form of three rows, digits as 0 and letters as a"""
    try: import helper; keep("Unknown table", helper.table({"file": file})[2])
    except Exception: pass


def report():
    import land
    L = store.load(FILE, None) or []; v = (store.load(paths.RELEASES, None) or {}).get("version", "")
    head = "Vellhold %s, %s %s, Python %s, %s" % (v, {"Darwin": "macOS", "": "?"}.get(platform.system(), platform.system()), platform.mac_ver()[0] or platform.release(), platform.python_version(), {"DE": "Germany", "IN": "India"}.get(land.code(), ""))
    return {"head": head, "n": len(L), "text": "\n".join([head, ""] + ["%s  %s%s\n  %s" % (x["t"], x["k"], " (%d times)" % x["n"] if x["n"] > 1 else "", "\n  ".join(filter(None, [x["p"].replace("\n", "\n  "), x.get("m")]))) for x in reversed(L)] + ([] if L else ["No error was noted."]))}


def clear():
    if os.path.exists(FILE): os.remove(FILE)
