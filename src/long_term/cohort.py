"""The historical cohort: 31 buildings of the 2019 report «Долгострои Владивостока», read from the historical
`long-term_constructions/data.csv` (read-only, SHA-256 pinned) with correct CSV parsing, stable internal IDs,
normalised addresses and explicit date precision.

Fixes of the original data handling (see LONG_TERM_CONSTRUCTIONS_AUDIT §6):
- L4/L5: the CSV is parsed with proper quote handling (Power Query used QuoteStyle.None) and decimal commas;
- L8: buildings are keyed by a stable ID (LTC-01…LTC-31), not by the non-unique name;
- L9: construction start keeps its real precision (month / quarter / year) as an interval — never a fake day;
- L10: the snapshot date of the historical list is explicit (publication 2019-10-23).
The 'Мэр' column is read only to verify the file and is never exported (owner decision L4).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HIST_CSV = ROOT / "long-term_constructions" / "data.csv"
HIST_SHA256 = "e4efb4888bab9af6cd2b6f0cd3d04ecaa157a79c192963e84f7e42458d6226a4"   # verified 2026-11-26, = GitHub blob ef1cc02
PUBLISHED = dt.date(2019, 10, 23)          # q-stat.ru post and GitHub upload
FEB_TABLE_DATE = dt.date(2019, 2, 19)      # «нарушение сроков» in the February-2019 table is counted to ≈ this date
SNAPSHOT = dt.date(2026, 11, 26)           # fixed status snapshot (owner decision L9)

# Order of rows in data.csv → stable IDs. Key = (name, address) exactly as in the file (stripped).
IDS = [
    ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.1"), ("Варяг-центр, д.1", "ул. Русская, 89 стр. 1"),
    ("Сафонов", "ул. Сафонова, 7"), ("Фрегат-2, д.2", "ул. Нейбута, 17 кор. 2"), ("Вертикаль", "ул. Леонова, 70"),
    ("Аркада Арт", "ул. Фастовская, 33 стр. 1"), ("Лайф, д.3", "ул. Русская, 61Д стр. 1"), ("Лайф, д.4", "ул. Русская, 61Д стр. 2"),
    ("Эко Сити", "ул. Поселковая 2-я, 15 стр. 1"), ("Солнечная долина, д.1", "ул. 50 лет Октября, 1 стр. 2"),
    ("Солнечная долина, д.2", "ул. 50 лет Октября, 1 стр. 3"), ("Солнечная долина, д.3", "ул. 50 лет Октября, 1 стр. 4"),
    ("Солнечная долина, д.4", "ул. 50 лет Октября, 1 стр. 5"), ("Лайф, д.2", "ул. Русская, 61Г"), ("Лайф, д.1", "ул. Русская, 61Ж"),
    ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.25"), ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.26"),
    ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.2"), ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.3"),
    ("Жилой комплекс “Снеговая падь”", "Снеговая падь, д.4"), ("Одиссей", "ул. Поселковая 2-я, 3В"),
    ("Залесная горка, Адонис", "ул. Лесная, 30"), ("Залесная горка, Вереск", "ул. Лесная, 30"),
    ("Залесная горка, Ирис", "ул. Лесная, 30"), ("Залесная горка, Лотос", "ул. Лесная, 30"), ("Магнум", "ул. Володарского, 1"),
    ("Босфор", "пр-т Красного Знамени, 158А"), ("Олимп", "ул. Грибоедова, 46 стр. 1"),
    ("Жилой дом на Партизанском", "Партизанский 52в"), ("Жилой комплекс на Кипарисовой", "Кипарисовая 26"),
    ("Жилой комплекс на Пихтовой", "Пихтовая 35/1"),
]

# Complex (group) of each building: several buildings share a complex; group-level facts must not be pushed down to
# individual buildings without evidence.
GROUP = {"Снеговая падь": "G-SNEG", "Лайф": "G-LIFE", "Солнечная долина": "G-SOLN", "Залесная горка": "G-ZALES"}

# Normalised address (street type first, house/building notation unified) and English transliterated complex names.
ADDRESS_NORM = {
    "Снеговая падь, д.1": "ж/р Снеговая падь, д. 1", "Снеговая падь, д.25": "ж/р Снеговая падь, д. 25",
    "Снеговая падь, д.26": "ж/р Снеговая падь, д. 26", "Снеговая падь, д.2": "ж/р Снеговая падь, д. 2",
    "Снеговая падь, д.3": "ж/р Снеговая падь, д. 3", "Снеговая падь, д.4": "ж/р Снеговая падь, д. 4",
    "Партизанский 52в": "Партизанский пр-т, 52в", "Кипарисовая 26": "ул. Кипарисовая, 26", "Пихтовая 35/1": "ул. Пихтовая, 35/1",
    "ул. Поселковая 2-я, 15 стр. 1": "ул. 2-я Поселковая, 15 стр. 1", "ул. Поселковая 2-я, 3В": "ул. 2-я Поселковая, 3В",
    "пр-т Красного Знамени, 158А": "пр-т Красного Знамени, 158А",
}
NAME_EN = {
    "Снеговая падь": "Snegovaya Pad", "Варяг-центр": "Varyag-Tsentr", "Сафонов": "Safonov", "Фрегат-2": "Fregat-2",
    "Вертикаль": "Vertikal", "Аркада Арт": "Arkada Art", "Лайф": "Life", "Эко Сити": "Eko Siti",
    "Солнечная долина": "Solnechnaya Dolina", "Одиссей": "Odissey", "Залесная горка": "Zalesnaya Gorka", "Магнум": "Magnum",
    "Босфор": "Bosfor", "Олимп": "Olimp", "Жилой дом на Партизанском": "Building on Partizansky Ave",
    "Жилой комплекс на Кипарисовой": "Complex on Kiparisovaya St", "Жилой комплекс на Пихтовой": "Complex on Pikhtovaya St",
}

# The February-2019 table (__p__.jpg, transcribed in _diagnostics/long-term_constructions/profile_local.py):
# start as printed and the planned deadline. Mapping: 2019 cohort ID → table row name. Three table rows have no
# cohort building (EXTRA) and are described separately (owner decision L5).
FEB_TABLE = {
    "LTC-31": ("Пихтовая, 35", "15.03.1993", "31.12.1995"), "LTC-30": ("Кипарисовая 26", "4 кв. 2005", "31.12.2009"),
    "LTC-28": ("Олимп", "2007", "30.09.2009"), "LTC-29": ("Партизанский, 52в", "2007", "30.09.2009"),
    "LTC-27": ("Босфор", "июн.12", "31.12.2015"), "LTC-22": ("Залесная горка, Адонис", "2014", "30.06.2016"),
    "LTC-23": ("Залесная горка, Вереск", "2014", "30.06.2016"), "LTC-24": ("Залесная горка, Ирис", "2014", "30.06.2016"),
    "LTC-25": ("Залесная горка, Лотос", "2014", "30.06.2016"), "LTC-14": ("Лайф, д.2", "мар.15", "30.06.2016"),
    "LTC-21": ("Одиссей", "2 кв. 2014", "30.06.2016"), "LTC-26": ("Магнум", "3 кв. 2013", "30.09.2016"),
    "LTC-16": ("Снеговая падь, д.25", "2015", "30.06.2017"), "LTC-17": ("Снеговая падь, д.26", "2015", "30.06.2017"),
    "LTC-02": ("Варяг-центр, д.1", "4 кв. 2016", "31.12.2017"), "LTC-15": ("Лайф, д.1", "мар.15", "31.12.2017"),
    "LTC-07": ("Лайф, д.3", "мар.16", "31.12.2017"), "LTC-08": ("Лайф, д.4", "мар.16", "31.12.2017"),
    "LTC-01": ("Снеговая падь, д.1", "2017", "30.03.2018"), "LTC-18": ("Снеговая падь, д.2", "2015", "30.03.2018"),
    "LTC-19": ("Снеговая падь, д.3", "2015", "30.03.2018"), "LTC-20": ("Снеговая падь, д.4", "2015", "30.03.2018"),
    "LTC-06": ("Аркада Арт", "апр.16", "30.06.2018"), "LTC-04": ("Фрегат-2, д.2", "4 кв. 2016", "30.06.2018"),
    "LTC-09": ("Эко Сити", "1 кв. 2016", "30.06.2018"), "LTC-03": ("Сафонов", "4 кв. 2016", "30.09.2018"),
    "LTC-10": ("Солнечная долина, д.1", "2 кв. 2015", "30.09.2018"), "LTC-11": ("Солнечная долина, д.2", "2 кв. 2015", "30.09.2018"),
    "LTC-12": ("Солнечная долина, д.3", "2 кв. 2015", "30.09.2018"), "LTC-13": ("Солнечная долина, д.4", "2 кв. 2015", "30.09.2018"),
    "LTC-05": ("Вертикаль", "3 кв. 2016", "31.12.2018"),
}
EXTRA = [  # February-2019 table rows without a cohort building (owner decision L5: described separately, not counted)
    {"xid": "X-01", "name": "Славянская 17", "start_raw": "2007", "deadline": "2008-01-31", "delay_feb2019_months": 132.7},
    {"xid": "X-02", "name": "Молодежный", "start_raw": "1 кв. 2016", "deadline": "2018-06-30", "delay_feb2019_months": 7.7},
    {"xid": "X-03", "name": "Байдукова 2б", "start_raw": "фев.17", "deadline": "2018-12-31", "delay_feb2019_months": 1.6},
]

MONTHS_RU = {"янв": 1, "фев": 2, "мар": 3, "апр": 4, "май": 5, "мая": 5, "июн": 6, "июл": 7, "авг": 8, "сен": 9, "окт": 10, "ноя": 11, "дек": 12}


@dataclass
class Interval:
    """A date known with a given precision: [start, end] inclusive."""
    start: dt.date
    end: dt.date
    precision: str            # day | month | quarter | year
    raw: str = ""

    def iso(self):
        return {"from": self.start.isoformat(), "to": self.end.isoformat(), "precision": self.precision, "raw": self.raw}


def month_end(y, m):
    return (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))


def parse_fuzzy(raw: str) -> Interval:
    """'15.03.1993' | '4 кв. 2005' | '2007' | 'июн.12' | 'мар.15' → Interval with the real precision."""
    s = raw.strip().lower()
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", s)
    if m:
        d = dt.date(int(m[3]), int(m[2]), int(m[1]))
        return Interval(d, d, "day", raw)
    m = re.fullmatch(r"([1-4]) кв\. (\d{4})", s)
    if m:
        q, y = int(m[1]), int(m[2])
        return Interval(dt.date(y, 3 * q - 2, 1), month_end(y, 3 * q), "quarter", raw)
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        y = int(m[1])
        return Interval(dt.date(y, 1, 1), dt.date(y, 12, 31), "year", raw)
    m = re.fullmatch(r"([а-я]{3})\.(\d{2})", s)
    if m and m[1] in MONTHS_RU:
        y, mo = 2000 + int(m[2]), MONTHS_RU[m[1]]
        return Interval(dt.date(y, mo, 1), month_end(y, mo), "month", raw)
    raise ValueError(f"unparsed fuzzy date {raw!r}")


def parse_dmy2(s: str) -> dt.date | None:
    s = (s or "").strip()
    if not s:
        return None
    d, m, y = s.split(".")
    yy = int(y)
    return dt.date(1900 + yy if yy >= 50 else 2000 + yy, int(m), int(d))   # explicit century window (L-audit 4.4)


def num(s):
    return float(str(s).replace(",", ".").strip())


@dataclass
class Building:
    ltc_id: str
    group_id: str | None
    complex_ru: str
    complex_en: str
    house: str
    name_2019: str
    address_2019: str
    address_norm: str
    developer_2019: str
    developer_type: str
    lat: float
    lon: float
    start: Interval
    start_csv: str
    deadline_orig: dt.date
    deadline_new_2019: dt.date | None
    feb_table: dict | None
    notes: list = field(default_factory=list)


def developer_type(dev: str) -> str:
    d = dev.lower()
    if "жск" in d:
        return "cooperative"
    if "дирекция" in d or "кппк" in d or "приморкрайстрой" in d:
        return "regional_state"
    return "commercial"


def complex_and_house(name: str, address: str):
    n = name.replace("Жилой комплекс “Снеговая падь”", "Снеговая падь")
    if n == "Снеговая падь":
        return "Снеговая падь", "д. " + address.split("д.")[1].strip()
    m = re.match(r"(.+?), (д\.\d+|Адонис|Вереск|Ирис|Лотос)$", n)
    if m:
        return m[1], m[2].replace("д.", "д. ")
    return n, ""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cohort(path: Path = HIST_CSV, expected_sha: str | None = None) -> list[Building]:
    raw = path.read_bytes()
    if expected_sha and hashlib.sha256(raw).hexdigest() != expected_sha:
        raise RuntimeError("historical data.csv changed: SHA-256 mismatch")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))           # proper quote handling (fix L4)
    if len(rows) != len(IDS):
        raise RuntimeError(f"expected {len(IDS)} rows, got {len(rows)}")
    out = []
    for i, (r, key) in enumerate(zip(rows, IDS), 1):
        name, addr = r["Название"].strip(), r["Адрес"].strip()
        if (name, addr) != key:
            raise RuntimeError(f"row {i}: ({name!r}, {addr!r}) does not match the pinned ID table")
        ltc = f"LTC-{i:02d}"
        cx, house = complex_and_house(name, addr)
        start_csv = r["Начало строительства"].strip()
        ft = FEB_TABLE.get(ltc)
        # construction start: the February table keeps the original precision; the CSV turned it into the 1st of a month
        start = parse_fuzzy(ft[1]) if ft else Interval(parse_dmy2(start_csv), parse_dmy2(start_csv), "day", start_csv)
        b = Building(
            ltc_id=ltc, group_id=next((g for k, g in GROUP.items() if cx.startswith(k)), None), complex_ru=cx,
            complex_en=NAME_EN.get(cx, cx), house=house, name_2019=name, address_2019=addr,
            address_norm=ADDRESS_NORM.get(addr, addr), developer_2019=" ".join(r["Застройщик"].split()),
            developer_type=developer_type(r["Застройщик"]), lat=num(r["Широта"]), lon=num(r["Долгота"]),
            start=start, start_csv=start_csv, deadline_orig=parse_dmy2(r["Срок сдачи"]),
            deadline_new_2019=parse_dmy2(r["Новый срок сдачи"]),
            feb_table={"name": ft[0], "start_raw": ft[1], "deadline": parse_dmy2_full(ft[2]).isoformat()} if ft else None)
        d_csv = parse_dmy2(start_csv)
        if ft and not (start.start <= d_csv <= start.end):
            b.notes.append("start_conflict")      # CSV start outside the February-table interval — both kept
        if ft and parse_dmy2_full(ft[2]) != b.deadline_orig:
            b.notes.append("deadline_conflict")   # planned deadline differs between Feb and Oct 2019 lists — both kept
        out.append(b)
    return out


def parse_dmy2_full(s: str) -> dt.date:
    d, m, y = s.split(".")
    return dt.date(int(y), int(m), int(d))
