"""connectors: each bank, broker or source is one file in this folder. The programs only see what it gives, never how the source writes it.
Every connector says: NAME, GIVES (payments, trades, prices ...), HOW (file, login, internet) and FOR (the program that takes it).
A connector for files also has knows(f): is this file mine? To add a bank or broker, put one file here and its name into FILES or LIVE."""
import importlib, os
FILES = ("broker_csv", "bank_csv")  # the first one that knows a file takes it
LIVE = ("tradegate", "india")
get = lambda name: importlib.import_module("connectors." + name)


class File:
    """a file in the inbox. end: its ending, text: its beginning in small letters, head: the first line, pdf: the text of a PDF"""

    def __init__(self, path):
        self.path, self.end, self._t, self._p = path, os.path.splitext(path.lower())[1], None, None
        self.csv = self.end in (".csv", ".txt")

    @property
    def text(self):
        if self._t is None: self._t = first(self.path)
        return self._t

    @property
    def head(self):
        return self.text.split("\n", 1)[0]

    @property
    def pdf(self):
        if self._p is None:
            from .common import pdf_text
            self._p = pdf_text(self.path) or ""
        return self._p


def first(p):
    """the first lines of a text file, in small letters"""
    with open(p, "rb") as f:
        b = f.read(20000)
    for code in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        if code == "utf-16" and b[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            continue
        try:
            return b.decode(code, "ignore" if code == "utf-8-sig" and len(b) == 20000 else "strict").lower()
        except UnicodeDecodeError:
            continue
    return ""


def whose(path):
    """the name of the connector that knows this file, or "" """
    f = File(path)
    return next((n for n in FILES if get(n).knows(f)), "")


def all():
    """for the settings: what can be connected"""
    return [{"id": n, "name": m.NAME, "gives": m.GIVES, "how": m.HOW, "for": m.FOR} for n in FILES + LIVE for m in [get(n)]]
