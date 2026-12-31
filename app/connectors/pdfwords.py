"""pdfwords.py: the words of a PDF with their places, also when the file is protected against changes (AES, no password needed to open it). Python alone, the same on every computer.
  words(path)   [(page, x, y, text)], y counts from the bottom of the page
  lines(path)   the same as text lines: [(page, y, [(x, text)])] from top to bottom"""
import hashlib, re, struct, zlib


# ---------- AES, only as much as a PDF needs ----------
def _tables():
    S, T = [0] * 256, [0] * 256; p = q = 1
    while True:
        p = p ^ (p << 1 & 255) ^ (27 if p & 128 else 0)
        q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 255
        if q & 128: q ^= 9
        S[p] = (q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)) & 255 ^ 99
        if p == 1: break
    S[0] = 99
    for i, v in enumerate(S): T[v] = i
    return S, T


S, T = _tables()
def _m(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = a << 1 ^ (283 if a & 128 else 0); b >>= 1
    return r


_r = lambda v, n: (v >> n | v << 32 - n) & 0xffffffff
E0 = [_m(s, 2) << 24 | s << 16 | s << 8 | _m(s, 3) for s in S]; E1, E2, E3 = ([_r(v, n) for v in E0] for n in (8, 16, 24))
D0 = [_m(s, 14) << 24 | _m(s, 9) << 16 | _m(s, 13) << 8 | _m(s, 11) for s in T]; D1, D2, D3 = ([_r(v, n) for v in D0] for n in (8, 16, 24))


def _keys(k):
    n = len(k) // 4; w = list(struct.unpack(">%dI" % n, k)); c = 1
    for i in range(n, 4 * (n + 7)):
        t = w[-1]
        if i % n == 0: t = (t << 8 | t >> 24) & 0xffffffff
        if i % n == 0 or n > 6 and i % n == 4: t = S[t >> 24] << 24 | S[t >> 16 & 255] << 16 | S[t >> 8 & 255] << 8 | S[t & 255]
        if i % n == 0: t ^= c << 24; c = _m(c, 2)
        w.append(w[i - n] ^ t)
    return w


def encrypt(key, iv, data):
    """CBC, without padding"""
    w = _keys(key); R = len(w) // 4 - 1; a, b, c, d = struct.unpack(">4I", iv); out = []
    for i in range(0, len(data), 16):
        p = struct.unpack_from(">4I", data, i); a ^= p[0] ^ w[0]; b ^= p[1] ^ w[1]; c ^= p[2] ^ w[2]; d ^= p[3] ^ w[3]; k = 4
        for _ in range(R - 1):
            a, b, c, d = (E0[a >> 24] ^ E1[b >> 16 & 255] ^ E2[c >> 8 & 255] ^ E3[d & 255] ^ w[k], E0[b >> 24] ^ E1[c >> 16 & 255] ^ E2[d >> 8 & 255] ^ E3[a & 255] ^ w[k + 1],
                          E0[c >> 24] ^ E1[d >> 16 & 255] ^ E2[a >> 8 & 255] ^ E3[b & 255] ^ w[k + 2], E0[d >> 24] ^ E1[a >> 16 & 255] ^ E2[b >> 8 & 255] ^ E3[c & 255] ^ w[k + 3]); k += 4
        f = lambda x, y, z, u, n: (S[x >> 24] << 24 | S[y >> 16 & 255] << 16 | S[z >> 8 & 255] << 8 | S[u & 255]) ^ w[k + n]
        a, b, c, d = f(a, b, c, d, 0), f(b, c, d, a, 1), f(c, d, a, b, 2), f(d, a, b, c, 3); out.append(struct.pack(">4I", a, b, c, d))
    return b"".join(out)


def decrypt(key, iv, data):
    """CBC, without padding"""
    w = _keys(key); R = len(w) // 4 - 1; v = [w[4 * i:4 * i + 4] for i in range(R + 1)]
    for i in range(1, R): v[i] = [D0[S[x >> 24]] ^ D1[S[x >> 16 & 255]] ^ D2[S[x >> 8 & 255]] ^ D3[S[x & 255]] for x in v[i]]
    last = struct.unpack(">4I", iv); out = []
    for i in range(0, len(data) - 15, 16):
        p = struct.unpack_from(">4I", data, i); a, b, c, d = (x ^ y for x, y in zip(p, v[R]))
        for r in range(R - 1, 0, -1):
            k = v[r]; a, b, c, d = (D0[a >> 24] ^ D1[d >> 16 & 255] ^ D2[c >> 8 & 255] ^ D3[b & 255] ^ k[0], D0[b >> 24] ^ D1[a >> 16 & 255] ^ D2[d >> 8 & 255] ^ D3[c & 255] ^ k[1],
                                    D0[c >> 24] ^ D1[b >> 16 & 255] ^ D2[a >> 8 & 255] ^ D3[d & 255] ^ k[2], D0[d >> 24] ^ D1[c >> 16 & 255] ^ D2[b >> 8 & 255] ^ D3[a & 255] ^ k[3])
        f = lambda x, y, z, u, n: (T[x >> 24] << 24 | T[y >> 16 & 255] << 16 | T[z >> 8 & 255] << 8 | T[u & 255]) ^ v[0][n] ^ last[n]
        out.append(struct.pack(">4I", f(a, d, c, b, 0), f(b, a, d, c, 1), f(c, b, a, d, 2), f(d, c, b, a, 3))); last = p
    return b"".join(out)


def _rc4(key, data):
    s = list(range(256)); j = 0; out = bytearray()
    for i in range(256): j = (j + s[i] + key[i % len(key)]) % 256; s[i], s[j] = s[j], s[i]
    i = j = 0
    for x in data: i = (i + 1) % 256; j = (j + s[i]) % 256; s[i], s[j] = s[j], s[i]; out.append(x ^ s[(s[i] + s[j]) % 256])
    return bytes(out)


def _hash(pw, salt, rev):
    k = hashlib.sha256(pw + salt).digest(); i = 0
    while rev > 5:
        e = encrypt(k[:16], k[16:32], (pw + k) * 64); k = (hashlib.sha256, hashlib.sha384, hashlib.sha512)[sum(e[:16]) % 3](e).digest(); i += 1
        if i >= 64 and e[-1] <= i - 32: break
    return k[:32]


# ---------- the objects of the file ----------
class Locked(ValueError): pass
class Name(str): pass
class Ref(int): pass
class Word(str): pass
TOK = re.compile(rb"\s*(?:%[^\r\n]*\s*)*(?:(<<|>>|\[|\])|/([^\s<>\[\]()/%{}]*)|<([0-9A-Fa-f\s]*)>|(\()|(\d+)\s+(\d+)\s+R(?![A-Za-z])|([-+]?(?:\d+\.?\d*|\.\d+))(?![^\s<>\[\]()/%])|([^\s<>\[\]()/%]+))")
ESC = {110: 10, 114: 13, 116: 9, 98: 8, 102: 12}


def _string(b, i):
    out, deep = bytearray(), 1
    while i < len(b):
        c = b[i]; i += 1
        if c == 92 and i < len(b):
            c = b[i]; i += 1
            if 48 <= c < 56:
                n = c - 48
                for _ in range(2):
                    if i < len(b) and 48 <= b[i] < 56: n = n * 8 + b[i] - 48; i += 1
                out.append(n & 255)
            elif c == 13: i += b[i:i + 1] == b"\n"
            elif c != 10: out.append(ESC.get(c, c))
            continue
        if c == 40: deep += 1
        elif c == 41:
            deep -= 1
            if not deep: break
        out.append(c)
    return bytes(out), i


def tokens(b, i=0):
    """each thing in b, lists and dicts complete: (thing, place after it)"""
    stack = []
    while True:
        m = TOK.match(b, i)
        if not m or m.end() == i: return
        i = m.end()
        if m[1] in (b"<<", b"["): stack.append((m[1], [])); continue
        if m[1]:
            if not stack: continue
            kind, L = stack.pop(); v = dict(zip(L[::2], L[1::2])) if kind == b"<<" else L
        elif m[2] is not None: v = Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda x: bytes([int(x[1], 16)]), m[2]).decode("latin-1"))
        elif m[3] is not None: h = re.sub(rb"\s", b"", m[3]); v = bytes.fromhex((h + b"0" * (len(h) % 2)).decode())
        elif m[4]: v, i = _string(b, i)
        elif m[5]: v = Ref(m[5])
        elif m[7]: v = float(m[7]) if b"." in m[7] else int(m[7])
        else: v = {b"true": True, b"false": False, b"null": None}.get(m[8], Word(m[8].decode("latin-1")))
        if stack: stack[-1][1].append(v)
        else: yield v, i


class Pdf:
    def __init__(self, path, pw=""):
        if isinstance(path, bytes): b = path
        else:
            with open(path, "rb") as f: b = f.read()
        self.b, self.pw = b, pw
        self.at, self.had, self.key, self.packed = {}, {}, None, {}
        for m in re.finditer(rb"(?<!\d)(\d+)\s+(\d+)\s+obj\b", b): self.at[int(m[1])] = (m.end(), int(m[2]))
        trailer, self.enc = {}, None
        for m in re.finditer(rb"trailer\s*(?=<<)", b):
            v = next(tokens(b, m.end()), ({},))[0]; trailer.update({k: x for k, x in v.items()})
        for n in list(self.at):
            o = self.get(n)
            if isinstance(o, tuple) and o[0].get("Type") == "XRef": trailer.update(o[0])
        if "Encrypt" in trailer:
            e = trailer["Encrypt"]; self.enc = int(e) if isinstance(e, Ref) else -1; self.unlock(self.val(e), (self.val(trailer.get("ID")) or [b""])[0])
        self.had = {}
        for n in list(self.at):
            o = self.get(n)
            if isinstance(o, tuple) and o[0].get("Type") == "ObjStm":
                d = self.data(o, n); L = [int(x) for x in d[:self.val(o[0]["First"])].split()]
                for k, p in zip(L[::2], L[1::2]):
                    if k not in self.at: self.packed[k] = next(tokens(d, self.val(o[0]["First"]) + p), (None,))[0]
        self.root = self.val(trailer.get("Root")) or next((o for n in self.at for o in [self.get(n)] if isinstance(o, dict) and o.get("Type") == "Catalog"), {})

    def unlock(self, e, fid):
        v, r, pad = e.get("V", 0), e.get("R", 2), bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")
        how = (self.val((self.val(e.get("CF")) or {}).get(e.get("StmF"))) or {}).get("CFM") if v >= 4 else "V2"; self.aes = how in ("AESV2", "AESV3"); self.long = v >= 5
        if v >= 5:
            U = e["U"]; w = self.pw.encode()[:127]
            if _hash(w, U[32:40], r) != U[:32]: raise Locked("this PDF needs a password")
            self.key = decrypt(_hash(w, U[40:48], r), b"\0" * 16, e["UE"][:32]); return
        n = e.get("Length", 40) // 8 if r >= 3 else 5; k = hashlib.md5((self.pw.encode("latin-1", "replace") + pad)[:32] + e["O"][:32] + struct.pack("<I", e["P"] & 0xffffffff) + fid + (b"\xff" * 4 if r >= 4 and e.get("EncryptMetadata") is False else b"")).digest()
        if r >= 3:
            for _ in range(50): k = hashlib.md5(k[:n]).digest()
        k = k[:n]; t = _rc4(k, pad) if r < 3 else _rc4(k, hashlib.md5(pad + fid).digest())
        for i in range(1, 20) if r >= 3 else (): t = _rc4(bytes(x ^ i for x in k), t)
        if t[:16] != e["U"][:16]: raise Locked("this PDF needs a password")
        self.key = k

    def open(self, d, n):
        k = self.key
        if not self.long: k = hashlib.md5(k + struct.pack("<I", n)[:3] + struct.pack("<I", self.at[n][1])[:2] + (b"sAlT" if self.aes else b"")).digest()[:min(16, len(k) + 5)]
        if not self.aes: return _rc4(k, d)
        d = decrypt(k, d[:16], d[16:]) if len(d) >= 32 else b""; return d[:-d[-1]] if d and 0 < d[-1] <= 16 else d

    def get(self, n):
        """a dict, a list ..., or for a stream (dict, its raw bytes)"""
        if n in self.packed: return self.packed[n]
        if n not in self.had:
            self.had[n] = None
            if n not in self.at: return None
            v, i = next(tokens(self.b, self.at[n][0]), (None, 0)); m = re.compile(rb"\s*stream(\r\n|\n|\r)").match(self.b, i) if isinstance(v, dict) else None
            if m:
                a = m.end(); L = v.get("Length"); L = self.get(int(L)) if isinstance(L, Ref) else L
                if not isinstance(L, int) or not re.match(rb"\s*endstream", self.b[a + L:a + L + 12]): L = self.b.find(b"endstream", a) - a
                v = (v, self.b[a:a + L])
            self.had[n] = v
        return self.had[n]

    def val(self, x): return self.get(int(x)) if isinstance(x, Ref) else x

    def data(self, o, n):
        h, d = o
        if self.key and n is not None and h.get("Type") != "XRef": d = self.open(d, n)
        F = self.val(h.get("Filter")) or []
        for f in F if isinstance(F, list) else [F]:
            if f == "FlateDecode": d = zlib.decompressobj().decompress(d)
            elif f == "ASCII85Decode": import base64; d = base64.a85decode(re.sub(rb"\s|~>.*", b"", d, flags=re.S))
            else: return b""
        P = self.val(h.get("DecodeParms")) or {}
        if isinstance(P, dict) and P.get("Predictor", 1) >= 10:
            w = P.get("Columns", 1) + 1; old, out = bytes(w - 1), []
            for i in range(0, len(d), w):
                t, r = d[i], bytearray(d[i + 1:i + w])
                if t == 1: r = bytearray(__import__("itertools").accumulate(r, lambda a, b: a + b & 255))
                elif t == 2: r = bytearray(a + b & 255 for a, b in zip(r, old))
                old = bytes(r); out.append(old)
            d = b"".join(out)
        return d


# ---------- letters ----------
GLYPH = {"space": " ", "adieresis": "ä", "odieresis": "ö", "udieresis": "ü", "Adieresis": "Ä", "Odieresis": "Ö", "Udieresis": "Ü", "germandbls": "ß", "Euro": "€", "comma": ",", "period": ".", "hyphen": "-", "minus": "-", "endash": "–", "slash": "/", "percent": "%", "colon": ":", "semicolon": ";", "parenleft": "(", "parenright": ")", "asterisk": "*", "plus": "+", "ampersand": "&", "section": "§", "underscore": "_", "equal": "=", "quotesingle": "'", "quotedbl": '"', "numbersign": "#", "at": "@",
         **dict(zip("zero one two three four five six seven eight nine".split(), "0123456789"))}


def _umap(d):
    out, num = {}, lambda h: int(h, 16); s = lambda h: bytes.fromhex(h).decode("utf-16-be", "ignore"); t = d.decode("latin-1")
    for blk in re.findall(r"beginbfchar(.*?)endbfchar", t, re.S):
        for a, u in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk): out[num(a)] = s(u)
    for blk in re.findall(r"beginbfrange(.*?)endbfrange", t, re.S):
        for a, z, u, L in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[([^\]]*)\])", blk):
            if u:
                for i in range(num(z) - num(a) + 1): out[num(a) + i] = s(u)[:-1] + chr(ord(s(u)[-1]) + i)
            else: out.update({num(a) + i: s(h) for i, h in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", L))})
    return out


class Font:
    def __init__(self, P, f):
        self.two = f.get("Subtype") == "Type0"; u = f.get("ToUnicode"); o = P.val(u); self.map = _umap(P.data(o, int(u) if isinstance(u, Ref) and int(u) in P.at else None)) if isinstance(o, tuple) else {}; self.w, self.dw = {}, 500
        if self.two:
            c = P.val(P.val(f.get("DescendantFonts"))[0]); W = P.val(c.get("W")) or []; self.dw = c.get("DW", 1000); i = 0
            while i < len(W) - 1:
                n = P.val(W[i + 1])
                if isinstance(n, list): self.w.update({W[i] + j: P.val(x) for j, x in enumerate(n)}); i += 2
                else: self.w.update({j: P.val(W[i + 2]) for j in range(W[i], n + 1)}); i += 3
        else:
            self.w = {P.val(f.get("FirstChar", 0)) + j: P.val(x) for j, x in enumerate(P.val(f.get("Widths")) or [])}; E = P.val(f.get("Encoding")); base = E if isinstance(E, str) else (E or {}).get("BaseEncoding", ""); code = "mac_roman" if base == "MacRomanEncoding" else "cp1252"; n = 0
            m = {i: bytes([i]).decode(code, "ignore") for i in range(256)}
            for x in P.val((E or {}).get("Differences")) or [] if isinstance(E, dict) else []:
                if isinstance(x, int): n = x
                else: m[n] = GLYPH.get(x, x if len(x) == 1 else chr(int(x[3:7], 16)) if re.match(r"uni[0-9A-F]{4}", x) else ""); n += 1
            # Deutsche Bank: a table for two bytes in a font of one byte. It numbers the drawings, not the letters, so the plain letters count
            off = isinstance(E, str) and self.map and isinstance(o, tuple) and re.search(rb"begincodespacerange\s*<[0-9A-Fa-f]{4}>", P.data(o, int(u) if isinstance(u, Ref) and int(u) in P.at else None))
            self.map = {**self.map, **m} if off else {**m, **self.map}

    def read(self, b):
        """for each letter: (letter, width, is it a blank)"""
        L = [b[i] << 8 | b[i + 1] for i in range(0, len(b) - 1, 2)] if self.two else b
        return [(self.map.get(c, ""), (self.w.get(c, self.dw) or 0) / 1000, c == 32 and not self.two) for c in L]


def _mul(a, b): return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _run(P, data, res, M, put, deep=0):
    data = re.sub(rb"(?<!\S)BI\s(?:[^\0]{0,600}?)\sID\s.*?\sEI(?=\s+(?:Q|q|BT|EMC|[\d.-]+)\s)", b" ", data, flags=re.S)  # a picture inside the page: its bytes are no words
    fonts, X = P.val((res or {}).get("Font")) or {}, P.val((res or {}).get("XObject")) or {}; had = {}; st, stack, A = {"M": M, "f": None, "s": 1, "c": 0, "w": 0, "h": 1, "l": 0}, [], []; tm = tl = (1, 0, 0, 1, 0, 0)
    def show(b):
        nonlocal tm
        f = st["f"]
        if not f or not isinstance(b, bytes): return
        m = _mul(tm, st["M"]); size = abs(st["s"] * m[3]) or st["s"]; x = 0; at, t = 0, ""
        for c, w, blank in f.read(b) + [(" ", 0, 0)]:
            if c.isspace() and t: put(m[0] * at + m[4], m[1] * at + m[5], m[0] * x + m[4], size, t); t = ""
            if not c.isspace():
                if not t: at = x
                t += c
            if w or c != " ": x += (w * st["s"] + st["c"] + st["w"] * blank) * st["h"]
        tm = _mul((1, 0, 0, 1, x, 0), tm)
    for v, i in tokens(data):
        if not isinstance(v, Word): A.append(v); continue
        a, A = A, []
        try:
            if v == "q": stack.append(dict(st))
            elif v == "Q" and stack: st = stack.pop()
            elif v == "cm": st["M"] = _mul(a[:6], st["M"])
            elif v == "BT": tm = tl = (1, 0, 0, 1, 0, 0)
            elif v == "Tf": 
                if a[0] not in had: d = P.val(fonts.get(a[0])); had[a[0]] = Font(P, d) if d else None
                st["f"], st["s"] = had[a[0]], a[1]
            elif v in ("Td", "TD"):
                if v == "TD": st["l"] = -a[1]
                tm = tl = _mul((1, 0, 0, 1, a[0], a[1]), tl)
            elif v == "Tm": tm = tl = tuple(a[:6])
            elif v == "TL": st["l"] = a[0]
            elif v == "Tc": st["c"] = a[0]
            elif v == "Tw": st["w"] = a[0]
            elif v == "Tz": st["h"] = a[0] / 100
            elif v == "T*": tm = tl = _mul((1, 0, 0, 1, 0, -st["l"]), tl)
            elif v == "Tj": show(a[0])
            elif v in ("'", '"'):
                if v == '"': st["w"], st["c"] = a[0], a[1]
                tm = tl = _mul((1, 0, 0, 1, 0, -st["l"]), tl); show(a[-1])
            elif v == "TJ":
                for x in a[0]:
                    if isinstance(x, bytes): show(x)
                    else: tm = _mul((1, 0, 0, 1, -x / 1000 * st["s"] * st["h"], 0), tm)
            elif v == "Do" and deep < 6:
                r = X.get(a[0]); o = P.val(r)
                if isinstance(o, tuple) and o[0].get("Subtype") == "Form": _run(P, P.data(o, int(r)), P.val(o[0].get("Resources")) or res, _mul(P.val(o[0].get("Matrix")) or (1, 0, 0, 1, 0, 0), st["M"]), put, deep + 1)
        except (IndexError, TypeError, KeyError): pass


def _pages(P, r, up=None, deep=0):
    p = P.val(r)
    if not isinstance(p, dict) or deep > 20: return
    res = p.get("Resources", up)
    if "Kids" in p:
        for k in P.val(p["Kids"]): yield from _pages(P, k, res, deep + 1)
    else: yield p, P.val(res)


def words(path, pw=""):
    P, out = Pdf(path, pw), []
    for n, (p, res) in enumerate(_pages(P, P.root.get("Pages"))):
        c = p.get("Contents"); L = c if isinstance(c, list) else P.val(c) if isinstance(P.val(c), list) else [c]; d = b"\n".join(P.data(P.val(r), int(r)) for r in L if isinstance(P.val(r), tuple)); W = []
        def put(x, y, e, size, t):
            """pieces that touch belong to one word"""
            l = W[-1] if W else None
            if l and abs(l[1] - y) < .5 and -.2 * size < x - l[2] < .16 * size: l[2] = e; l[4] += t
            else: W.append([x, y, e, size, t])
        _run(P, d, res, (1, 0, 0, 1, 0, 0), put); out += [(n, w[0], w[1], w[2], w[4].strip()) for w in W if w[4].strip()]
    return out


def lines(path, pw=""):
    out = []
    for n, x, y, e, t in sorted(words(path, pw), key=lambda w: (w[0], -w[2], w[1])):
        if out and out[-1][0] == n and abs(out[-1][1] - y) < 2.5: out[-1][2].append((x, e, t))
        else: out.append((n, y, [(x, e, t)]))
    for l in out: l[2].sort()
    return out


def text(path, pw=""): return "\n".join(" ".join(t for _, _, t in l[2]) for l in lines(path, pw))


def locked(b):
    """does this file (its bytes) open only with a password"""
    if b"/Encrypt" not in b: return False
    try: Pdf(b); return False
    except Locked: return True
    except Exception: return False
