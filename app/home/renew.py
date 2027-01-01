"""renew.py: a new version of the program from one file, and the way back.
The file is tried first: it is unpacked beside the app and started there with a copy of the data. Only when every page answers, the old program moves into backups and the new one takes its place.
The folder "data" is copied, never written here. server.py starts the program again, and calls undo() if the new one does not answer.
  look(body)   what is in the file       put(body)    tries it and takes it in
  back()       the version before        day(d)       the data of one day of backups/daily"""
import glob, hashlib, io, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request, zipfile
import paths, store
TOP = ("Start Vellhold.bat", "Start Vellhold.command", "How to start.txt", "README.md", "Guide.html"); SUMS = "app/sums.txt"; NOTE = os.path.join(paths.STATE, "renew.json"); AGAIN = 75
class No(ValueError): pass


def num(v): return tuple(int(x) for x in re.findall(r"\d+", str(v)))
def version(root): return (store.load(os.path.join(root, "app", "releases.json"), None) or {}).get("version", "")
def note(**k):
    os.makedirs(paths.STATE, exist_ok=True)
    with open(NOTE, "w", encoding="utf-8") as f: json.dump({"at": time.strftime("%Y-%m-%dT%H:%M"), **k}, f)
def noted(): return store.load(NOTE, None) or {}


def look(body):
    """checks the file and gives back (zip, folder in it, names, version, what is new)"""
    try: z = zipfile.ZipFile(io.BytesIO(body)); N = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX/" not in n and not n.endswith(".DS_Store")]
    except zipfile.BadZipFile: raise No("This is not an update of Vellhold, or it was damaged on the way. Ask for the file again.")
    root = next((n[:-len(SUMS)] for n in N if n == SUMS or n.endswith("/" + SUMS)), None)
    if root is None: raise No("This file is not an update of Vellhold.")
    if sum(i.file_size for i in z.infolist()) > 200e6: raise No("This file is too large for an update of Vellhold.")
    bad = No("This update is damaged or was changed on the way. Nothing was replaced. Ask for the file again.")
    try:
        S = dict(reversed(l.split("  ", 1)) for l in z.read(root + SUMS).decode("utf-8").splitlines() if l)
        for n in S:
            if not (n.startswith(("app/", "web/")) or n in TOP) or ".." in n.split("/") or "\\" in n or ":" in n: raise bad
        if {root + n for n in S} | {root + SUMS} != set(N) or "app/server.py" not in S: raise bad
        for n, s in S.items():
            if hashlib.sha256(z.read(root + n)).hexdigest() != s: raise bad
        r = json.loads(z.read(root + "app/releases.json"))
    except No: raise
    except Exception: raise bad
    return z, root, list(S) + [SUMS], r["version"], [x for x in r["releases"] if num(x["v"]) > num(version(paths.ROOT))]


def count(db):
    """how many rows every table has: a new program must not lose one"""
    if not os.path.exists(db): return {}
    c = sqlite3.connect(db)
    try: return {t: c.execute('select count(*) from "%s"' % t).fetchone()[0] for t, in c.execute("select name from sqlite_master where type='table'").fetchall()}
    finally: c.close()


def copy(to):
    """the data as it is now, in another folder"""
    def leave(d, L): return [n for n in L if n.startswith("vellhold.db") and os.path.samefile(d, paths.DATA) or n.endswith(".tmp")]
    shutil.copytree(paths.DATA, to, ignore=leave)
    if os.path.exists(paths.DATABASE): store.snapshot(paths.DATABASE, os.path.join(to, "vellhold.db"))


def ask(port, page):
    q = urllib.request.Request("http://127.0.0.1:%d%s" % (port, page), headers={"Sec-Fetch-Site": "same-origin"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=60) as r: return r.read()


def answers(port, v, child, wait=45):
    """does this version answer at this address"""
    end = time.time() + wait
    while time.time() < end and child.poll() is None:
        try:
            if json.loads(ask(port, "/home/stamp")).get("ver") == v: return True
        except (OSError, ValueError): pass
        time.sleep(.3)
    return False


def trial(root, v):
    """starts the new program beside the old one, with a copy of the data, and opens its pages. Nothing goes out to the internet"""
    copy(os.path.join(root, "data")); db = os.path.join(root, "data", "vellhold.db"); was = count(db)
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(root, "app", "server.py"), "--child", "--quiet"], cwd=root, env={**{k: x for k, x in os.environ.items() if k != "VELLHOLD_ROOT"}, "VELLHOLD_PORT": str(port), "VELLHOLD_TRIAL": "1"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not answers(port, v, p): raise No("The new version did not start on this computer. Nothing was replaced, you keep version %s." % version(paths.ROOT))
        for page in ("/app", "/app/data", "/start/data", "/income/data", "/home/update"):
            try: ask(port, page)
            except OSError: raise No("The new version cannot read your data (%s). Nothing was replaced, you keep version %s." % (page, version(paths.ROOT)))
    finally:
        p.terminate()
        try: p.wait(10)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
    now = count(db)
    if any(now.get(t, 0) < n for t, n in was.items()): raise No("The new version would lose some of your data. Nothing was replaced, you keep version %s." % version(paths.ROOT))


def free(name):
    p, k = os.path.join(paths.BACKUPS, name), 1
    while os.path.exists(p): k += 1; p = os.path.join(paths.BACKUPS, "%s (%d)" % (name, k))
    return p


def move(a, b):
    for i in range(6):  # on Windows a virus scanner may hold a file for a moment
        try: return os.rename(a, b)
        except PermissionError:
            if i == 5: raise
            time.sleep(.5)


def lay(a, b):
    """writes the files of a over those of b, one by one, and takes away what a does not have. For a folder that Windows does not let go, because a window or another program has it open"""
    want = set()
    for d, _, F in os.walk(a):
        for n in F:
            p = os.path.join(d, n); q = os.path.normpath(os.path.join(b, os.path.relpath(p, a))); want.add(os.path.normcase(q)); os.makedirs(os.path.dirname(q), exist_ok=True)
            for i in range(12):
                try: shutil.copyfile(p, q); break
                except PermissionError:
                    if i == 11: raise
                    time.sleep(.5)
    for d, _, F in os.walk(b, topdown=False):
        for n in F:
            if os.path.normcase(os.path.normpath(os.path.join(d, n))) not in want:
                try: os.remove(os.path.join(d, n))
                except OSError: pass  # a file too many does no harm
        try: d != b and os.rmdir(d)
        except OSError: pass


def swap(new, keep):
    """the program of this folder goes to keep, the one of the folder new takes its place. All or nothing"""
    os.makedirs(keep); done, over = [], []
    try:
        for n in ("app", "web", *TOP):
            a, b = os.path.join(paths.ROOT, n), os.path.join(keep, n)
            if os.path.exists(a) and os.path.exists(os.path.join(new, n)):
                try: move(a, b); done.append(n)
                except PermissionError:
                    if not os.path.isdir(a): raise
                    shutil.copytree(a, b, ignore=shutil.ignore_patterns("__pycache__")); over.append(n)
        for n in ("app", "web", *TOP):
            a, b = os.path.join(new, n), os.path.join(paths.ROOT, n)
            if n in over: lay(a, b)
            elif os.path.isdir(a): shutil.copytree(a, b)
            elif os.path.exists(a): shutil.copy2(a, b)
        c = os.path.join(paths.ROOT, "Start Vellhold.command"); os.path.exists(c) and os.chmod(c, 0o755)
    except Exception as e:
        print("Renew:", type(e).__name__, flush=True)
        for n in over:
            try: lay(os.path.join(keep, n), os.path.join(paths.ROOT, n))
            except OSError as x: print("Renew, back:", type(x).__name__, flush=True)
        for n in done:
            a = os.path.join(paths.ROOT, n)
            if os.path.isdir(a): shutil.rmtree(a, ignore_errors=True)
            elif os.path.exists(a): os.remove(a)
            move(os.path.join(keep, n), a)
        raise No("The program files could not be replaced. Your version %s is back in place. Close other programs that use this folder and try again." % version(paths.ROOT))


def put(body):
    z, root, N, v, news = look(body); have = version(paths.ROOT)
    if num(v) == num(have): raise No("You have version %s already." % v)
    if num(v) < num(have): raise No("This file is version %s, older than yours (%s). Nothing was replaced." % (v, have))
    with tempfile.TemporaryDirectory(prefix="vellhold-", ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory(prefix="vellhold-") as t:
        for n in N:
            p = os.path.join(t, *n.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f: f.write(z.read(root + n))
        trial(t, v); keep = free("program before " + v)
        copy(os.path.join(paths.BACKUPS, os.path.basename(keep).replace("program", "data", 1)))
        swap(t, keep)
    note(to=v, was=have, keep=os.path.basename(keep)); return {"to": v, "again": True}


def before():
    """the newest kept program that is older than this one and knows this way of updating"""
    L = [(num(version(p)), p) for p in glob.glob(os.path.join(glob.escape(paths.BACKUPS), "program *")) if os.path.exists(os.path.join(p, "app", "home", "renew.py")) and num(version(p)) < num(version(paths.ROOT))]
    return max(L)[1] if L else ""


def back():
    p = before()
    if not p: raise No("There is no older version here.")
    v, have = version(p), version(paths.ROOT); keep = free("program " + have); swap(p, keep); note(to=v, was=have, keep=os.path.basename(keep), back=True); return {"to": v, "again": True}


def undo():
    """server.py calls this when the new program does not answer"""
    j = noted(); p = os.path.join(paths.BACKUPS, str(j.get("keep")))
    if not j.get("keep") or not os.path.isdir(os.path.join(p, "app")): return False
    swap(p, free("program %s that did not start" % j.get("to"))); note(failed=j.get("to")); return True


def days():
    import backup
    return backup.have()


def day(d):
    """takes back the data of one day. What is there now goes into backups first"""
    p = os.path.join(paths.DAILY, str(d) + ".zip")
    if d not in days(): raise No("There is no copy of this day.")
    t = paths.DATA + " new"; shutil.rmtree(t, ignore_errors=True)
    with zipfile.ZipFile(p) as z:
        if z.testzip(): raise No("This copy is damaged. Choose another day.")
        N = [i for i in z.infolist() if not i.is_dir()]
        if any(not i.filename.replace("\\", "/").startswith("data/") or ".." in i.filename for i in N): raise No("This copy is damaged. Choose another day.")
        for i in N:
            q = os.path.join(t, *i.filename.replace("\\", "/").split("/")[1:]); os.makedirs(os.path.dirname(q), exist_ok=True)
            with open(q, "wb") as f: f.write(z.read(i))
    keep = free("data before the copy of %s came back" % d); move(paths.DATA, keep)
    try: move(t, paths.DATA)
    except OSError: move(keep, paths.DATA); raise No("The data could not be replaced. Nothing was changed.")
    note(day=d, keep=os.path.basename(keep)); return {"again": True}


def state():
    j = noted(); p = before(); return {"v": version(paths.ROOT), "back": version(p) if p else "", "last": j, "days": days(), "page": (store.load(os.path.join(paths.APP, "maker.json"), None) or {}).get("page", "")}
