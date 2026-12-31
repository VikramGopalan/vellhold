"""Minimal PDF text extraction (stdlib only) for simple generated PDFs."""
import base64, re, zlib

def _objects(b):
    objs = {}
    for m in re.finditer(rb'(\d+)\s+0\s+obj(.*?)endobj', b, re.S):
        objs[int(m.group(1))] = m.group(2)
    return objs

def _stream(body):
    m = re.search(rb'stream\r?\n(.*?)\r?\n?endstream', body, re.S)
    if not m: return None
    data = m.group(1)
    if b'ASCII85Decode' in body.split(b'stream')[0]:
        try: data = base64.a85decode(re.sub(rb'\s', b'', data).removeprefix(b'<~').removesuffix(b'~>'))
        except Exception: return None
    if b'FlateDecode' in body.split(b'stream')[0]:
        try: return zlib.decompress(data)
        except Exception:
            try: return zlib.decompressobj().decompress(data)
            except Exception: return None
    return data

def _cmap(data):
    cmap = {}
    txt = data.decode('latin-1')
    for blk in re.findall(r'beginbfchar(.*?)endbfchar', txt, re.S):
        for a, u in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', blk):
            cmap[int(a, 16)] = bytes.fromhex(u).decode('utf-16-be', 'ignore')
    for blk in re.findall(r'beginbfrange(.*?)endbfrange', txt, re.S):
        for a, b2, rest in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)', blk):
            lo, hi = int(a, 16), int(b2, 16)
            if rest.startswith('['):
                vals = re.findall(r'<([0-9A-Fa-f]+)>', rest)
                for i, v in enumerate(vals):
                    cmap[lo + i] = bytes.fromhex(v).decode('utf-16-be', 'ignore')
            else:
                start = int(rest[1:-1], 16)
                for i in range(hi - lo + 1):
                    cmap[lo + i] = chr(start + i)
    return cmap

def extract_text(path):
    b = open(path, 'rb').read()
    objs = _objects(b)
    # font name -> cmap  (resource dict: /F1 12 0 R ; font obj: /ToUnicode 13 0 R)
    font_cmap = {}
    for num, body in objs.items():
        if b'/Type /Font' in body or b'/Type/Font' in body:
            m = re.search(rb'/ToUnicode\s+(\d+)\s+0\s+R', body)
            if m and int(m.group(1)) in objs:
                s = _stream(objs[int(m.group(1))])
                if s: font_cmap[num] = _cmap(s)
    res_fonts = {}
    for num, body in objs.items():
        for m in re.finditer(rb'/Font\s*<<(.*?)>>', body, re.S):
            for n, ref in re.findall(rb'/([A-Za-z0-9_+.-]+)\s+(\d+)\s+0\s+R', m.group(1)):
                if int(ref) in font_cmap: res_fonts[n.decode()] = font_cmap[int(ref)]
    lines = []
    for num, body in objs.items():
        if b'/Length' not in body or b'stream' not in body: continue
        s = _stream(body)
        if not s or (b'Tj' not in s and b'TJ' not in s): continue
        txt = s.decode('latin-1')
        cur = None; y = None; items = []
        for tok in re.finditer(r'/([A-Za-z0-9_+.-]+)\s+[\d.]+\s+Tf|([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+Tm|([-\d.]+)\s+([-\d.]+)\s+Td|(<[0-9A-Fa-f]*>|\((?:\\.|[^\\)])*\))\s*Tj|\[(.*?)\]\s*TJ', txt, re.S):
            if tok.group(1): cur = res_fonts.get(tok.group(1)); continue
            if tok.group(2) is not None: y = float(tok.group(7)); x = float(tok.group(6)); continue
            if tok.group(8) is not None:
                try: y = (y or 0) + float(tok.group(9))
                except Exception: pass
                continue
            parts = [tok.group(10)] if tok.group(10) else re.findall(r'<[0-9A-Fa-f]*>|\((?:\\.|[^\\)])*\)', tok.group(11) or '')
            out = ''
            for p in parts:
                if p.startswith('<'):
                    h = p[1:-1]
                    if cur:
                        step = 4 if len(h) % 4 == 0 else 2
                        out += ''.join(cur.get(int(h[i:i+step], 16), '') for i in range(0, len(h), step))
                    else:
                        out += bytes.fromhex(h).decode('latin-1', 'ignore')
                else:
                    out += re.sub(r'\\([0-7]{3})', lambda q: chr(int(q.group(1), 8)), p[1:-1]).replace('\\(', '(').replace('\\)', ')')
            items.append((round(y or 0, 1), out))
        # group by y
        rows = {}
        order = []
        for yy, t in items:
            if yy not in rows: rows[yy] = []; order.append(yy)
            rows[yy].append(t)
        for yy in order: lines.append(' '.join(rows[yy]))
    return '\n'.join(lines)

if __name__ == '__main__':
    import sys; print(extract_text(sys.argv[1]))
