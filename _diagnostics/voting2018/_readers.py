"""Stdlib-only readers for historical Q-Stat files (xlsx, BIFF8 xls, PBIX/PBIT parts). Copied from _diagnostics/hs-duels.

Used by the diagnostics in this folder. Nothing here prints or returns raw player nicknames:
callers are responsible for aggregating or masking values before output.
"""
import json
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def read_xlsx(path):
    """Return {sheet_name: [(row_number, {column_letter: str_value})]} and the open ZipFile."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in wb.find("m:sheets", _NS):
        target = rels[s.get("{%s}id" % _NS["r"])].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        rows = []
        for row in ET.fromstring(z.read(target)).iter("{%s}row" % _NS["m"]):
            cells = {}
            for c in row.findall("m:c", _NS):
                col = re.match(r"[A-Z]+", c.get("r")).group(0)
                v = c.find("m:v", _NS)
                t = c.get("t")
                if t == "s" and v is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
                else:
                    val = v.text if v is not None else None
                if val is not None:
                    cells[col] = val
            rows.append((int(row.get("r")), cells))
        out[s.get("name")] = rows
    return out, z


# ---------------------------------------------------------------- BIFF8 (.xls) minimal reader
def _ole_stream(data, wanted=("Workbook", "Book")):
    sec = 1 << struct.unpack_from("<H", data, 30)[0]
    msec = 1 << struct.unpack_from("<H", data, 32)[0]
    nfat = struct.unpack_from("<I", data, 44)[0]
    dir_start = struct.unpack_from("<I", data, 48)[0]
    cutoff = struct.unpack_from("<I", data, 56)[0]
    minifat_start = struct.unpack_from("<I", data, 60)[0]
    difat = list(struct.unpack_from("<109I", data, 76))[:nfat]

    def sector(i):
        return data[512 + i * sec: 512 + (i + 1) * sec]

    fat = []
    for s in difat:
        fat += struct.unpack("<%dI" % (sec // 4), sector(s))

    def chain(start):
        out = []
        while start < 0xFFFFFFFA:
            out.append(start)
            start = fat[start]
        return out

    directory = b"".join(sector(i) for i in chain(dir_start))
    entries = []
    for i in range(len(directory) // 128):
        e = directory[i * 128:(i + 1) * 128]
        nl = struct.unpack_from("<H", e, 64)[0]
        start, size = struct.unpack_from("<II", e, 116)
        entries.append((e[:max(nl - 2, 0)].decode("utf-16-le"), start, size))
    ministream = b"".join(sector(i) for i in chain(entries[0][1]))
    minifat = []
    if minifat_start < 0xFFFFFFFA:
        for s in chain(minifat_start):
            minifat += struct.unpack("<%dI" % (sec // 4), sector(s))
    for name, start, size in entries:
        if name in wanted:
            if size < cutoff:
                parts, st = [], start
                while st < 0xFFFFFFFA:
                    parts.append(ministream[st * msec:(st + 1) * msec])
                    st = minifat[st]
                return b"".join(parts)[:size]
            return b"".join(sector(i) for i in chain(start))[:size]
    raise ValueError("no Workbook stream")


def _rk(v):
    if v & 2:
        x = v >> 2
        val = float(x if x < (1 << 29) else x - (1 << 30))
    else:
        val = struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
    return val / 100 if v & 1 else val


def read_xls(path, codepage="cp1251"):
    """Return (sheet_names, {(sheet, row, col): value}) for a simple BIFF8 workbook."""
    b = _ole_stream(open(path, "rb").read())
    recs, pos = [], 0
    while pos + 4 <= len(b):
        op, ln = struct.unpack_from("<HH", b, pos)
        recs.append((op, b[pos + 4: pos + 4 + ln]))
        pos += 4 + ln
    sst, cells, sheets, sheet = [], {}, [], -1
    for idx, (op, body) in enumerate(recs):
        if op == 0x0085:
            cch, fl = body[6], body[7]
            raw = body[8: 8 + cch * (2 if fl & 1 else 1)]
            sheets.append(raw.decode("utf-16-le" if fl & 1 else codepage))
        elif op == 0x00FC:
            segs = [body]
            j = idx + 1
            while j < len(recs) and recs[j][0] == 0x003C:
                segs.append(recs[j][1])
                j += 1
            si, p, buf = 0, 8, segs[0]
            for _ in range(struct.unpack_from("<I", body, 4)[0]):
                if p >= len(buf):
                    si += 1
                    buf, p = segs[si], 0
                cch = struct.unpack_from("<H", buf, p)[0]
                fl = buf[p + 2]
                p += 3
                rt = fe = 0
                if fl & 8:
                    rt = struct.unpack_from("<H", buf, p)[0]
                    p += 2
                if fl & 4:
                    fe = struct.unpack_from("<I", buf, p)[0]
                    p += 4
                s, left, wide = "", cch, fl & 1
                while left > 0:
                    if p >= len(buf):
                        si += 1
                        buf = segs[si]
                        wide, p = buf[0] & 1, 1
                    w = 2 if wide else 1
                    n = min(left, (len(buf) - p) // w)
                    s += buf[p: p + n * w].decode("utf-16-le" if wide else codepage)
                    p += n * w
                    left -= n
                p += rt * 4 + fe
                while p > len(buf):
                    p -= len(buf)
                    si += 1
                    buf = segs[si]
                sst.append(s)
        elif op == 0x0809:
            if struct.unpack_from("<H", body, 2)[0] == 0x10:
                sheet += 1
        elif op == 0x00FD:
            r, c, _, k = struct.unpack_from("<HHHI", body)
            cells[(sheet, r, c)] = sst[k]
        elif op == 0x0203:
            r, c, _, v = struct.unpack_from("<HHHd", body)
            cells[(sheet, r, c)] = v
        elif op == 0x027E:
            r, c, _, v = struct.unpack_from("<HHHI", body)
            cells[(sheet, r, c)] = _rk(v)
        elif op == 0x00BD:
            r, c = struct.unpack_from("<HH", body)
            for k in range((len(body) - 6) // 6):
                cells[(sheet, r, c + k)] = _rk(struct.unpack_from("<I", body, 4 + k * 6 + 2)[0])
    return sheets, cells


# ---------------------------------------------------------------- PBIX / PBIT parts
def read_pbi_json(path, part):
    raw = zipfile.ZipFile(path).read(part)
    return json.loads(raw.decode("utf-16-le").lstrip("﻿"))


def joined(expr):
    return expr if isinstance(expr, str) else "\n".join(expr or [])


GOOGLE_ID = re.compile(r"/d/(e/)?[A-Za-z0-9_-]{20,}")


def redact_ids(text):
    """Replace Google document IDs with a short, non-reversible tag (last 4 chars)."""
    return GOOGLE_ID.sub(lambda m: "/d/" + (m.group(1) or "") + "<id..." + m.group(0)[-4:] + ">", text)
