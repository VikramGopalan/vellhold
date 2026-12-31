"""ownlogos.py: your own company logos. Every picture in the folder data/logos replaces or adds a logo.
Name: ticker, ISIN or name of the company, for example AXP.png or American Express.svg. With " dark" or " light" at the end it counts only for dark or only for light themes.
png, jpg, svg, webp, gif. The picture is put into a frame of 300 x 180, so that all logos look equally large."""
import base64, os, re, struct, sys
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths
KIND = {"png": "png", "jpg": "jpeg", "jpeg": "jpeg", "svg": "svg+xml", "webp": "webp", "gif": "gif"}
def folder(): return paths.LOGOS if os.path.isdir(paths.LOGOS) else None
def size(b, kind):
    if kind == "png" and b[:4] == b"\x89PNG": return struct.unpack(">II", b[16:24])
    if kind == "gif": return struct.unpack("<HH", b[6:10])
    if kind == "jpeg":
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF: i += 1; continue
            m = b[i + 1]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC): h, w = struct.unpack(">HH", b[i + 5:i + 9]); return w, h
            i += 1 if m in (0xFF, 0x01) or 0xD0 <= m <= 0xD8 else 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    if kind == "webp" and b[8:12] == b"WEBP":
        if b[12:16] == b"VP8X": return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
        if b[12:16] == b"VP8L": n = int.from_bytes(b[21:25], "little"); return (n & 0x3FFF) + 1, (n >> 14 & 0x3FFF) + 1
        return struct.unpack("<H", b[26:28])[0] & 0x3FFF, struct.unpack("<H", b[28:30])[0] & 0x3FFF
    if kind == "svg+xml":
        t = b.decode("utf-8", "ignore"); g = re.search(r"<svg[^>]*>", t, re.S); g = g.group(0) if g else ""; v = re.search(r'viewBox\s*=\s*["\']([^"\']+)', g); n = lambda k: re.search(r'\b%s\s*=\s*["\']([\d.]+)(?:px)?["\']' % k, g)
        if v: q = [float(x) for x in re.split(r"[\s,]+", v.group(1).strip())]; return q[2], q[3]
        if n("width") and n("height"): return float(n("width").group(1)), float(n("height").group(1))
    raise ValueError("size not readable")
def framed(p):
    kind = KIND[p.rsplit(".", 1)[1].lower()]; b = open(p, "rb").read()
    if len(b) > 1500000: raise ValueError("larger than 1.5 MB")
    w, h = size(b, kind); k = min(226 / w, 128 / h); w, h = round(w * k, 1), round(h * k, 1); x, y = round(150 - w / 2, 1), round(90 - h / 2, 1)
    s = f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="300" height="180" viewBox="0 0 300 180"><image x="{x}" y="{y}" width="{w}" height="{h}" xlink:href="data:image/{kind};base64,{base64.b64encode(b).decode()}"/></svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(s.encode()).decode(), [x, y, w, h]
def add(logos, names):
    """names: {isin: [every name it may have]}. A picture that cannot be read is skipped and named, it never stops the pages."""
    d = folder(); plain = lambda t: re.sub(r"[^a-z0-9]", "", t.lower()); who = {plain(n): i for i, l in names.items() for n in [i, *l] if n}
    for f in sorted(os.listdir(d), key=lambda f: ("dark" in f.lower() or "light" in f.lower(), f)) if d else []:
        if f.startswith(".") or f.rsplit(".", 1)[-1].lower() not in KIND: continue
        t = f.rsplit(".", 1)[0]; m = re.search(r"[ _-]+(dark|light)$", t, re.I); i = who.get(plain(t)) or (who.get(plain(t[:m.start()])) if m else None)
        if not i: print("Logo", f, "belongs to no company", file=sys.stderr); continue
        try: u, box = framed(os.path.join(d, f))
        except Exception as e: print("Logo", f, "could not be read:", e, file=sys.stderr); continue
        o = logos.setdefault(i, dict(d=u, l=u, b=box, bl=box)); part = m and i != who.get(plain(t)) and m.group(1).lower()
        if part != "light": o.update(d=u, b=box)
        if part != "dark": o.update(l=u, bl=box)
    return logos
