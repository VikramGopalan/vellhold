"""ocr.py: the text of a PDF that holds only pictures (a scan, a letter taken with the phone), read by the text recognition of the Mac itself. Nothing leaves the computer.
  text(path)   line by line, the pages one after the other; "" where the Mac cannot do it"""
import json, re, subprocess, sys

JS = """ObjC.import("AppKit");ObjC.import("PDFKit");ObjC.import("Vision");
function run(a){var d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0])),out=[];if(d.isNil())return "[]";
for(var i=0;i<Math.min(Number(d.pageCount),60);i++){var p=d.pageAtIndex(i),b=p.boundsForBox(0),w=Number(b.size.width),h=Number(b.size.height),z=2400/Math.max(w,h),g=p.thumbnailOfSizeForBox($.NSMakeSize(w*z,h*z),0),r=$.VNRecognizeTextRequest.alloc.init;
r.recognitionLevel=0;r.usesLanguageCorrection=false;r.recognitionLanguages=$(["de-DE","en-US"]);
$.VNImageRequestHandler.alloc.initWithDataOptions(g.TIFFRepresentation,$.NSDictionary.dictionary).performRequestsError($.NSArray.arrayWithObject(r),null);
var o=r.results;if(o.isNil())continue;for(var k=0;k<Number(o.count);k++){var x=o.objectAtIndex(k),c=x.topCandidates(1);if(!Number(c.count))continue;var q=x.boundingBox,l=x.topLeft,m=x.topRight,e=Number(m.x)-Number(l.x);out.push([i,Number(q.origin.x),Number(q.origin.y),Number(q.size.height),ObjC.unwrap(c.objectAtIndex(0).string),e,e>0?(Number(m.y)-Number(l.y))/e:0])}}
return JSON.stringify(out)}"""


def lines(W):
    """[page, x, y from the bottom, height, text, width, slope] of every piece, put together to lines. A page that lies crooked is put straight first"""
    out = []
    for pg in sorted({w[0] for w in W}):
        S = sorted((w[6], w[5]) for w in W if w[0] == pg and len(w) > 6 and w[5] > .08); half = sum(b for _, b in S) / 2; tilt = 0
        for s, b in S:
            half -= b
            if half <= 0: tilt = s; break
        P, L = [], []
        for w in W:
            if w[0] == pg: wide = w[5] if len(w) > 5 else 0; P.append((w[2] + w[3] / 2 - tilt * (w[1] + wide / 2), max(.004, w[3] - abs(tilt) * wide), w[1], w[4]))
        for m, h, x, t in sorted(P, key=lambda p: -p[0]):
            if L and abs(L[-1][0] - m) < max(.004, min(h, L[-1][1]) * .55): L[-1][2].append((x, t))
            else: L.append([m, h, [(x, t)]])
        out += [" ".join(t for _, t in sorted(l[2], key=lambda q: q[0])) for l in L]
    return "\n".join(out)


def pieces(path):
    if sys.platform != "darwin": return []
    try:
        r = subprocess.run(["osascript", "-l", "JavaScript", "-e", JS, path], capture_output=True, text=True, timeout=240)
        if r.returncode: print("Text recognition:", r.stderr.strip()[-200:], flush=True)
        return json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except Exception as e: print("Text recognition:", type(e).__name__, flush=True); return []


def text(path): return lines(pieces(path))


def words(path, P=None):
    """the same as pdfwords.lines(): (page, y, [(x, end, word)]), for a statement that is only a picture. Points of a page of 595 by 842"""
    out = []
    for w in sorted(P if P is not None else pieces(path), key=lambda w: (w[0], -(w[2] + w[3] / 2), w[1])):
        t = str(w[4]).replace("|", " "); n = max(1, len(t)); wide = (w[5] if len(w) > 5 and w[5] > 0 else n * w[3] * .4) * 595; x0 = w[1] * 595; y = (w[2] + w[3] / 2) * 842; at = 0; Q = []
        for z in t.split():
            at = t.index(z, at); Q.append((x0 + wide * at / n, x0 + wide * (at + len(z)) / n, z)); at += len(z)
        Q = [q for q in Q if not re.fullmatch(r"[_~—=«»]+", q[2])]
        if not Q: continue
        if out and out[-1][0] == w[0] and abs(out[-1][1] - y) < max(3, w[3] * 842 * .5): out[-1][2].extend(Q)
        else: out.append((w[0], y, Q))
    for l in out: l[2].sort()
    return out
