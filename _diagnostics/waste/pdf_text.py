"""Minimal stdlib text extraction from the territorial-scheme PDF (diagnostics only, read-only).

Usage:
    python -I -X utf8 _diagnostics/waste/pdf_text.py "<pdf>" <out.txt>

Decompresses FlateDecode streams, reads ToUnicode CMaps (bfchar / bfrange) of fonts and decodes Tj/TJ strings of
page content streams in page order. Good enough to locate tables and headings; not a faithful layout. The output
file is a local working file (not committed): it may contain document metadata.
"""
import re
import sys
import zlib


def objects(raw):
    out = {}
    for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj(.*?)endobj", raw, re.S):
        out[int(m.group(1))] = m.group(3)
    return out


def stream(body):
    m = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, re.S)
    if not m:
        return None
    data = m.group(1)
    if b"FlateDecode" in body.split(b"stream")[0]:
        try:
            return zlib.decompress(data)
        except zlib.error:
            try:
                return zlib.decompressobj().decompress(data)
            except zlib.error:
                return None
    return data


def parse_cmap(data):
    cmap = {}
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            cmap[int(a, 16)] = bytes.fromhex(b.decode()).decode("utf-16-be", "ignore")
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for a, b, c in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            lo, hi, base = int(a, 16), int(b, 16), int(c, 16)
            for k in range(lo, hi + 1):
                cmap[k] = chr(base + k - lo)
    return cmap


def main(pdf, out_path):
    raw = open(pdf, "rb").read()
    obj = objects(raw)
    fonts = {}
    for n, body in obj.items():
        m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
        if m and b"/Font" in body:
            cm = stream(obj.get(int(m.group(1)), b""))
            if cm:
                fonts[n] = parse_cmap(cm)
    pages = [n for n, b in obj.items() if re.search(rb"/Type\s*/Page[^s]", b)]
    pages.sort()
    lines = []
    for pi, n in enumerate(pages, 1):
        body = obj[n]
        res = body
        rm = re.search(rb"/Resources\s+(\d+)\s+0\s+R", body)
        if rm:
            res = obj.get(int(rm.group(1)), b"")
        fmap = {}
        fd = re.search(rb"/Font\s*<<(.*?)>>", res, re.S)
        if not fd:
            fm = re.search(rb"/Font\s+(\d+)\s+0\s+R", res)
            if fm:
                fd = re.search(rb"<<(.*)>>", obj.get(int(fm.group(1)), b""), re.S)
        if fd:
            for name, ref in re.findall(rb"/(\w+)\s+(\d+)\s+0\s+R", fd.group(1)):
                fmap[name] = fonts.get(int(ref), {})
        cont = []
        cm = re.search(rb"/Contents\s*(\[.*?\]|\d+\s+0\s+R)", body, re.S)
        if cm:
            for ref in re.findall(rb"(\d+)\s+0\s+R", cm.group(1)):
                s = stream(obj.get(int(ref), b""))
                if s:
                    cont.append(s)
        text, cur = [], {}
        for s in cont:
            for tok in re.finditer(rb"/(\w+)\s+[\d.]+\s+Tf|<([0-9A-Fa-f]+)>|\((.*?)(?<!\\)\)|(T\*|Td|TD|Tm|ET|')", s, re.S):
                if tok.group(1):
                    cur = fmap.get(tok.group(1), {})
                elif tok.group(2):
                    h = tok.group(2).decode()
                    step = 4 if cur and max(cur, default=0) > 255 or len(h) % 4 == 0 and cur and any(k > 255 for k in cur) else 2
                    text.append("".join(cur.get(int(h[i:i + step], 16), "") for i in range(0, len(h), step)))
                elif tok.group(3) is not None:
                    bs = tok.group(3)
                    text.append("".join(cur.get(b, chr(b)) if cur else chr(b) for b in bs))
                elif tok.group(4):
                    text.append("\n" if tok.group(4) in (b"T*", b"Td", b"TD", b"Tm", b"ET", b"'") else "")
        page = re.sub(r"\n\s*\n+", "\n", "".join(text))
        lines.append(f"\n===== PAGE {pi} =====\n{page}")
    open(out_path, "w", encoding="utf-8").write("".join(lines))
    print(f"pages {len(pages)}, fonts with ToUnicode {len(fonts)}, chars {sum(len(x) for x in lines)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
