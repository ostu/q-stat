"""Stage 7 diagnostic (read-only): profile of the historical long-term_constructions materials.

Reads long-term_constructions/data.csv and the ODS sheet, compares their object lists with the table in __p__.jpg
(transcribed by hand below, 34 rows: name, start, planned deadline, «нарушение сроков, мес.»), checks dates,
coordinates and the Power Query parsing (QuoteStyle.None), and writes profile_local.json.
Usage: python -I _diagnostics/long-term_constructions/profile_local.py
"""
import collections
import csv
import datetime as dt
import io
import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "long-term_constructions"
OUT = Path(__file__).with_suffix(".json")

# __p__.jpg transcribed: (name, start as printed, planned deadline, delay months as printed)
IMAGE = [
    ("Пихтовая, 35", "15.03.1993", "31.12.1995", 277.8), ("Кипарисовая 26", "4 кв. 2005", "31.12.2009", 109.7),
    ("Славянская 17", "2007", "31.01.2008", 132.7), ("Олимп", "2007", "30.09.2009", 112.7),
    ("Партизанский, 52в", "2007", "30.09.2009", 112.7), ("Босфор", "июн.12", "31.12.2015", 37.7),
    ("Залесная горка, Адонис", "2014", "30.06.2016", 31.7), ("Залесная горка, Вереск", "2014", "30.06.2016", 31.7),
    ("Залесная горка, Ирис", "2014", "30.06.2016", 31.7), ("Залесная горка, Лотос", "2014", "30.06.2016", 31.7),
    ("Лайф, д.2", "мар.15", "30.06.2016", 31.7), ("Одиссей", "2 кв. 2014", "30.06.2016", 31.7),
    ("Магнум", "3 кв. 2013", "30.09.2016", 28.7), ("Снеговая падь, д.25", "2015", "30.06.2017", 19.7),
    ("Снеговая падь, д.26", "2015", "30.06.2017", 19.7), ("Варяг-центр, д.1", "4 кв. 2016", "31.12.2017", 13.6),
    ("Лайф, д.1", "мар.15", "31.12.2017", 13.6), ("Лайф, д.3", "мар.16", "31.12.2017", 13.6),
    ("Лайф, д.4", "мар.16", "31.12.2017", 13.6), ("Снеговая падь, д.1", "2017", "30.03.2018", 10.7),
    ("Снеговая падь, д.2", "2015", "30.03.2018", 10.7), ("Снеговая падь, д.3", "2015", "30.03.2018", 10.7),
    ("Снеговая падь, д.4", "2015", "30.03.2018", 10.7), ("Аркада Арт", "апр.16", "30.06.2018", 7.7),
    ("Молодежный", "1 кв. 2016", "30.06.2018", 7.7), ("Фрегат-2, д.2", "4 кв. 2016", "30.06.2018", 7.7),
    ("Эко Сити", "1 кв. 2016", "30.06.2018", 7.7), ("Сафонов", "4 кв. 2016", "30.09.2018", 4.7),
    ("Солнечная долина, д.1", "2 кв. 2015", "30.09.2018", 4.7), ("Солнечная долина, д.2", "2 кв. 2015", "30.09.2018", 4.7),
    ("Солнечная долина, д.3", "2 кв. 2015", "30.09.2018", 4.7), ("Солнечная долина, д.4", "2 кв. 2015", "30.09.2018", 4.7),
    ("Байдукова 2б", "фев.17", "31.12.2018", 1.6), ("Вертикаль", "3 кв. 2016", "31.12.2018", 1.6),
]


def d(s):
    s = (s or "").strip()
    for f in ("%d.%m.%y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def num(s):
    try:
        return float(str(s).replace(",", ".").strip())
    except ValueError:
        return None


def ods_rows(path):
    ns = {"t": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "x": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
          "o": "urn:oasis:names:tc:opendocument:xmlns:office:1.0"}
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("content.xml"))
    rows = []
    for row in root.iter(f"{{{ns['t']}}}table-row"):
        cells = []
        for c in row.findall(f"{{{ns['t']}}}table-cell"):
            rep = min(int(c.get(f"{{{ns['t']}}}number-columns-repeated", "1")), 20)
            v = c.get(f"{{{ns['o']}}}date-value") or c.get(f"{{{ns['o']}}}value")
            txt = "".join(p.text or "" for p in c.iter(f"{{{ns['x']}}}p"))
            cells += [v or txt] * rep
        while cells and cells[-1] == "":
            cells.pop()
        if cells:
            rows.append(cells)
    meta = z.read("meta.xml").decode("utf-8")
    return rows, {"created": (re.findall(r"<meta:creation-date>([^<]*)", meta) or [None])[0],
                  "modified": (re.findall(r"<dc:date>([^<]*)", meta) or [None])[0]}


def key(name):
    s = name.lower().replace("ё", "е")
    s = re.sub(r"жилой комплекс|жк|«|»|“|”|\"", " ", s)
    s = re.sub(r"[^\w]+", " ", s)
    return " ".join(s.split())


def main():
    raw = (SRC / "data.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(raw)))
    header = list(rows[0].keys())
    widths_none = collections.Counter(len(line.split(",")) for line in raw.splitlines()[1:])
    ods, ods_meta = ods_rows(SRC / "Электронная таблица OpenDocument.ods")
    ods_head, ods_data = ods[0], ods[1:]

    def profile(objs, name_f, start_f, due_f, new_f, lat_f, lon_f):
        starts = [d(o[start_f]) for o in objs]
        dues = [d(o[due_f]) for o in objs]
        news = [o[new_f] for o in objs]
        lats = [num(o[lat_f]) for o in objs]
        lons = [num(o[lon_f]) for o in objs]
        newd = [d(x) for x in news]
        return {
            "objects": len(objs),
            "names_unique": len({o[name_f].strip() for o in objs}),
            "start_years": dict(sorted(collections.Counter(s.year for s in starts if s).items())),
            "start_missing": sum(s is None for s in starts),
            "planned_years": dict(sorted(collections.Counter(x.year for x in dues if x).items())),
            "new_deadline_values": dict(collections.Counter("date" if x else (v.strip() or "empty") for x, v in zip(newd, news))),
            "new_deadline_years": dict(sorted(collections.Counter(x.year for x in newd if x).items())),
            "new_before_planned": sum(1 for a, b in zip(dues, newd) if a and b and b < a),
            "start_after_planned": sum(1 for a, b in zip(starts, dues) if a and b and a > b),
            "coords_valid": sum(1 for a, b in zip(lats, lons) if a and b and 42.9 < a < 43.5 and 131.6 < b < 132.4),
            "coord_pairs_duplicated": sum(n - 1 for n in collections.Counter(zip(lats, lons)).values() if n > 1),
            "start_day1": sum(1 for s in starts if s and s.day == 1),
        }

    csv_prof = profile(rows, "Название", "Начало строительства", "Срок сдачи", "Новый срок сдачи", "Широта", "Долгота")
    ods_named = [dict(zip(ods_head, r + [""] * (len(ods_head) - len(r)))) for r in ods_data]
    ods_prof = profile(ods_named, "Название", "Начало строительства", "Срок сдачи", "Новый срок сдачи", "Широта", "Долгота")

    csv_keys = {key(r["Название"]) for r in rows}
    ods_keys = {key(r["Название"]) for r in ods_named}
    img_keys = {key(n) for n, *_ in IMAGE}
    # delay in the image = months from the planned deadline to the snapshot date → recover the snapshot date
    snaps = []
    for n, _, due, months in IMAGE:
        due_d = d(due)
        snaps.append(due_d + dt.timedelta(days=months * 30.4375))
    snap_mean = dt.date.fromordinal(round(sum(s.toordinal() for s in snaps) / len(snaps)))
    mean_all = sum(m for *_, m in IMAGE) / len(IMAGE)
    after2010 = [m for n, st, _, m in IMAGE if re.search(r"(20)?(1\d)\b", st) and not re.search(r"(199|200)\d", st)]
    mayors = collections.Counter(r["Мэр"].strip() for r in rows)
    devs = collections.Counter(r["Застройщик"].strip() for r in rows)
    links = collections.Counter(r["Ссылка на vl.ru"].strip() for r in rows)
    out = {
        "files": {p.name: p.stat().st_size for p in sorted(SRC.iterdir())},
        "csv": {"header": header, "rows": len(rows), "profile": csv_prof,
                "power_query_quote_none_field_counts": dict(widths_none),
                "mayors": dict(mayors), "developers_distinct": len(devs),
                "vl_links_distinct": len(links), "image_urls_on_static_vl_ru": sum("static.vl.ru" in r["Картинка"] for r in rows)},
        "ods": {"header": ods_head, "rows": len(ods_data), "meta": ods_meta, "profile": ods_prof},
        "image_table": {"rows": len(IMAGE), "printed_mean_delay_months": 35.2, "recomputed_mean_delay_months": round(mean_all, 1),
                        "printed_mean_after_2010": 15.5, "recomputed_mean_after_2010": round(sum(after2010) / len(after2010), 1),
                        "n_after_2010": len(after2010), "implied_snapshot_date": snap_mean.isoformat()},
        "sets": {"csv_and_ods_same_names": csv_keys == ods_keys, "only_csv": sorted(csv_keys - ods_keys), "only_ods": sorted(ods_keys - csv_keys),
                 "image_not_in_csv": sorted(img_keys - csv_keys), "csv_not_in_image": sorted(csv_keys - img_keys)},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
