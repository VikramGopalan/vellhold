"""backup.py: one copy of all data a day, as a zip in backups/daily. The copy of the database is checked before it counts. The newest fourteen stay, and the first one of each of the last twelve months.
The way back: quit Vellhold, and put the folder "data" of the zip in the place of the folder "data"."""
import datetime as dt, os, re, sys, tempfile, time, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths, store
NAME = re.compile(r"(\d{4}-\d\d-\d\d)\.zip")


def have(): return sorted((m.group(1) for m in map(NAME.fullmatch, os.listdir(paths.DAILY) if os.path.isdir(paths.DAILY) else []) if m), reverse=True)


def when():
    d = have(); return time.strftime("%Y-%m-%dT%H:%M", time.localtime(os.path.getmtime(os.path.join(paths.DAILY, d[0] + ".zip")))) if d else ""


def save(again=False):
    day = dt.date.today().isoformat()
    if day in have() and not again: return
    old = os.umask(0o077); tmp = os.path.join(paths.DAILY, "making.tmp")
    try:
        os.makedirs(paths.DAILY, exist_ok=True)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as t:
            for d, _, names in os.walk(paths.DATA):
                for n in names:
                    p = os.path.join(d, n); r = os.path.relpath(p, paths.ROOT)
                    if p == paths.DATABASE: q = os.path.join(t, "db"); store.snapshot(p, q); z.write(q, r)
                    elif not n.endswith((".tmp", "-journal", "-wal", "-shm")): z.write(p, r)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip(): raise ValueError("The copy is damaged.")
        os.replace(tmp, os.path.join(paths.DAILY, day + ".zip"))
    finally:
        os.umask(old)
        if os.path.exists(tmp): os.remove(tmp)
    d = have(); first = {x[:7]: x for x in d}; keep = set(d[:14]) | {first[m] for m in sorted(first, reverse=True)[:12]}
    for x in d:
        if x not in keep: os.remove(os.path.join(paths.DAILY, x + ".zip"))
