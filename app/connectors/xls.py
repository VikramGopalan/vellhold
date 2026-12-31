"""xls.py: an older Excel file (.xls), as many banks still give it. Some of these files are only a text or a web page with another ending; they are read too.
rows(raw)   the largest sheet as a list of rows. Raises ValueError if it is no such file"""
import datetime as dt, html, re, struct


def _book(b):
    """the stream Workbook out of the container"""
    U = lambda f, o: struct.unpack_from(f, b, o); size, small = 1 << U("<H", 30)[0], 1 << U("<H", 32)[0]; sec = lambda n: b[(n + 1) * size:(n + 2) * size]
    fat = []; D = [x for x in U("<109I", 76) if x < 0xFFFFFFFA]; n = U("<I", 68)[0]; seen = 0
    while n < 0xFFFFFFFA and seen < 10000: s = struct.unpack("<%dI" % (size // 4), sec(n)); D += [x for x in s[:-1] if x < 0xFFFFFFFA]; n = s[-1]; seen += 1
    for x in D: fat += struct.unpack("<%dI" % (size // 4), sec(x).ljust(size, b"\xff"))
    def chain(n, T, get):
        out, k = [], 0
        while n < 0xFFFFFFFA:
            out.append(get(n)); n = T[n]; k += 1
            if k > len(T): raise ValueError("circle")
        return b"".join(out)
    root = chain(U("<I", 48)[0], fat, sec); E = []
    for o in range(0, len(root), 128):
        e = root[o:o + 128]; L = struct.unpack_from("<H", e, 64)[0]
        if L: E.append((e[:max(0, L - 2)].decode("utf-16-le", "ignore"), e[66], struct.unpack_from("<I", e, 116)[0], struct.unpack_from("<I", e, 120)[0]))
    w = next((e for e in E if e[0].lower() in ("workbook", "book")), None)
    if not w: raise ValueError("no book")
    if w[3] >= U("<I", 56)[0]: return chain(w[2], fat, sec)[:w[3]]
    mini = chain(E[0][2], fat, sec); mf = chain(U("<I", 60)[0], fat, sec); T = struct.unpack("<%dI" % (len(mf) // 4), mf); return chain(w[2], T, lambda n: mini[n * small:(n + 1) * small])[:w[3]]


def _strings(parts):
    """the shared texts. A text may go on in the next record, which then says again how wide its letters are"""
    data, cuts, k = b"", set(), 0
    for p in parts: k += len(p); cuts.add(k); data += p
    n = struct.unpack_from("<I", data, 4)[0]; o, out = 8, []; edge = sorted(cuts)
    for _ in range(n):
        if o + 3 > len(data): break
        c, f = struct.unpack_from("<HB", data, o); o += 3; runs = ext = 0
        if f & 8: runs = struct.unpack_from("<H", data, o)[0]; o += 2
        if f & 4: ext = struct.unpack_from("<I", data, o)[0]; o += 4
        t, wide = "", f & 1
        while c:
            stop = next((x for x in edge if x > o), len(data)); take = min(c, (stop - o) // (2 if wide else 1)); raw = data[o:o + take * (2 if wide else 1)]; t += raw.decode("utf-16-le" if wide else "latin-1", "ignore"); o += len(raw); c -= take
            if c:
                if o >= len(data): break
                wide = data[o] & 1; o += 1
        out.append(t); o += runs * 4 + ext
    return out


def _rk(v):
    x = (v >> 2) - (1 << 30 if v & 0x80000000 else 0) if v & 2 else struct.unpack("<d", b"\0\0\0\0" + struct.pack("<I", v & 0xFFFFFFFC))[0]; return x / 100 if v & 1 else x


def _old(b):
    s = _book(b); R, o = [], 0
    while o + 4 <= len(s): k, n = struct.unpack_from("<HH", s, o); R.append((k, s[o + 4:o + 4 + n])); o += 4 + n
    if any(k == 0x2F for k, _ in R): raise PermissionError("locked")
    text, form, xf, base, sheets, cur = [], {}, [], dt.date(1899, 12, 30), [], None
    for i, (k, d) in enumerate(R):
        if k == 0xFC:
            P = [d]
            for q, e in R[i + 1:]:
                if q != 0x3C: break
                P.append(e)
            text = _strings(P)
        elif k == 0x22 and d[:2] == b"\1\0": base = dt.date(1904, 1, 1)
        elif k == 0x41E and len(d) > 5: n, c, f = struct.unpack_from("<HHB", d, 0); form[n] = d[5:].decode("utf-16-le" if f & 1 else "latin-1", "ignore")
        elif k == 0xE0: xf.append(struct.unpack_from("<H", d, 2)[0])
        elif k == 0x809: cur = {} if struct.unpack_from("<H", d, 2)[0] == 0x10 else None; sheets += [cur] if cur is not None else []
        elif cur is not None:
            def day(x): f = xf[x] if x < len(xf) else 0; q = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", form.get(f, "")); return 14 <= f <= 17 or f == 22 or bool(re.search(r"[yd]", q, re.I)) and not re.search(r"[0#]", q)
            def number(v, x):
                if day(x) and 0 < v < 2.9e6: return (base + dt.timedelta(int(v))).isoformat()
                t = ("%.8f" % v).rstrip("0").rstrip("."); return t + ("0" if re.search(r"\.\d{3}$", t) else "")
            if k == 0xFD: r, c, x, n = struct.unpack_from("<HHHI", d); cur[r, c] = text[n] if n < len(text) else ""
            elif k == 0x203: r, c, x, v = struct.unpack_from("<HHHd", d); cur[r, c] = number(v, x)
            elif k == 0x27E: r, c, x, v = struct.unpack_from("<HHHI", d); cur[r, c] = number(_rk(v), x)
            elif k == 0xBD:
                r, c = struct.unpack_from("<HH", d)
                for j in range((len(d) - 6) // 6): x, v = struct.unpack_from("<HI", d, 4 + j * 6); cur[r, c + j] = number(_rk(v), x)
            elif k == 0x204 and len(d) > 8: r, c, x, n, f = struct.unpack_from("<HHHHB", d); cur[r, c] = d[9:].decode("utf-16-le" if f & 1 else "latin-1", "ignore")[:n]
            elif k == 0x6 and d[12:14] != b"\xff\xff": r, c, x, v = struct.unpack_from("<HHHd", d); cur[r, c] = number(v, x)
    best = max(sheets, key=len, default={}); rows = {}
    for (r, c), v in best.items(): rows.setdefault(r, {})[c] = " ".join(str(v).split())
    return [[o.get(i, "") for i in range(max(o) + 1)] for _, o in sorted(rows.items()) if any(o.values())]


def rows(raw):
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        try: return _old(raw)
        except (struct.error, IndexError, KeyError, OverflowError) as e: raise ValueError(str(e))
    for code in ("utf-16", "utf-8-sig", "cp1252", "latin-1"):
        if code == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"): continue
        try: t = raw.decode(code); break
        except UnicodeDecodeError: continue
    if re.search(r"<table|<tr[ >]", t[:20000], re.I): return [r for r in [[" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", x, re.S | re.I)] for x in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S | re.I)] if any(r)]
    if "\0" in t: raise ValueError("no text")
    import csv; L = t.splitlines(); d = max("\t;,", key=lambda q: sum(x.count(q) for x in L[:60])); return [[c.strip().lstrip("=").strip('"') for c in r] for r in csv.reader(L, delimiter=d) if any(c.strip() for c in r)]
