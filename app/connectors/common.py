"""common.py: what the connectors share: numbers and dates in German and English, the text of a PDF, a CSV file, an answer from the internet"""
import csv, datetime as dt, json, os, re, shutil, subprocess, sys, urllib.request
class No(Exception):
    """in words for the person"""


AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"


def num(s):
    s = str(s if s is not None else "").strip().replace("€", "").replace("₹", "").replace("−", "-").replace(" ", "").replace("\xa0", "")
    if not s: return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif re.search(r",\d\d,\d{3}$", s): s = s.replace(",", "")  # 1,23,456
    elif "," in s: s = s.replace(",", ".")
    try: return float(s)
    except ValueError: return None


def pdate(s):
    s = (s or "").strip()
    m = re.match(r"(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ ,-]+(\d{4}|\d\d)\b", s); s = "-".join(m.groups()) if m else s
    head = re.split(r"[ T]", s)[0]
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d/%m/%y", "%d-%m-%y"):
        try: return dt.datetime.strptime(head, fmt).date()
        except ValueError: pass
    return None


CURL = "/usr/bin/curl" if os.path.exists("/usr/bin/curl") else shutil.which("curl")
def http_json(url, timeout=20, agent=AGENT):
    """GET JSON. Python's own HTTPS first; if that fails (e.g. missing certificates in a
    python.org install), macOS's curl is tried."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": agent})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e1:
        if not CURL: raise
        try:
            out = subprocess.run([CURL, "-sSL", "--fail", "-m", str(timeout), "-A", agent, url],
                                 capture_output=True, timeout=timeout + 5)
            if out.returncode != 0: raise RuntimeError((out.stderr or b"").decode("utf-8", "replace").strip() or f"curl exit {out.returncode}")
            return json.loads(out.stdout.decode("utf-8"))
        except Exception as e2:
            raise RuntimeError(f"{e1} / curl: {e2}")


def pdf_text(path):
    if sys.platform == "darwin":
        js = 'function run(a){ObjC.import("PDFKit");var d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));return d?d.string.js:""}'
        try:
            out = subprocess.run(["osascript", "-l", "JavaScript", "-e", js, path], capture_output=True, text=True, timeout=60)
            if out.returncode == 0 and out.stdout.strip(): return out.stdout
        except Exception as e:
            print("PDFKit failed:", type(e).__name__)
    try:
        from . import pdftext, pdfwords
        try: t = pdfwords.text(path)
        except Exception: t = ""
        return t if len(re.sub(r"\W", "", t)) >= 40 else pdftext.extract_text(path)
    except Exception as e:
        print("PDF reader failed:", type(e).__name__); return ""


def read_csv_any(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: continue
    L = text.splitlines()[:30]; delim = max(";\t,", key=lambda d: sum(d in x for x in L) * 100 + sum(x.count(d) for x in L) / (len(L) or 1))  # the sign that stands in the most lines
    return list(csv.reader(text.splitlines(), delimiter=delim))
