"""JHU CSSE global time series: loading, statistical units, aggregation of provinces.

Unit of observation (CORONAVIRUS_METRIC_SPEC §1): JHU `Country/Region`, i.e. the sum of all its rows
(provinces / listed dependencies). Units are identified by the ISO3 of the JHU country-level lookup row;
special units without territory get synthetic ids.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

ISO_FIX = {"XKS": "XKX"}   # Kosovo: JHU uses XKS, UN WPP / World Bank use XKX
SPECIAL = {
    "Diamond Princess": ("QS_DIAMOND_PRINCESS", "Круизный лайнер Diamond Princess"),
    "MS Zaandam": ("QS_MS_ZAANDAM", "Круизный лайнер MS Zaandam"),
    "Summer Olympics 2020": ("QS_OLYMPICS_2020", "Летние Олимпийские игры 2020"),
    "Winter Olympics 2022": ("QS_OLYMPICS_2022", "Зимние Олимпийские игры 2022"),
    "Antarctica": ("ATA", "Антарктида"),
}
# Russian display names that must follow the JHU statistical unit (not a CLDR territory name)
RU_OVERRIDES = {
    "West Bank and Gaza": "Западный берег и сектор Газа",
    "Taiwan*": "Тайвань*",
    "Holy See": "Святой Престол",
    "Congo (Kinshasa)": "Конго (Киншаса)",
    "Congo (Brazzaville)": "Конго (Браззавиль)",
    "Kosovo": "Косово",
    "Korea, North": "КНДР",
    "Korea, South": "Республика Корея",
}


def parse_jhu_date(s: str) -> dt.date:
    m, d, y = s.split("/")
    return dt.date(2000 + int(y), int(m), int(d))


def load_series(path: Path):
    """Return (dates, {(province, country): [int, ...]}). Empty cells are not present in the final files;
    if they were, they would be carried forward (JHU encodes missing reports by repeating values)."""
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        dates = [parse_jhu_date(x) for x in header[4:]]
        rows = {}
        for row in r:
            vals, prev = [], 0
            for x in row[4:]:
                v = int(float(x)) if x.strip() else prev
                vals.append(v)
                prev = v
            rows[(row[0].strip(), row[1].strip())] = vals
    return dates, rows


# The global "US" row equals the sum of the JHU US file, which includes these five territories
# (verified 2026-11-26: 103 802 702 confirmed in both, see CORONAVIRUS_IMPLEMENTATION_REPORT.md).
US_TERRITORIES = ("American Samoa", "Guam", "Northern Mariana Islands", "Puerto Rico", "Virgin Islands")


def load_lookup(path: Path):
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["Admin2"] != "":
                continue
            if r["Country_Region"] == "US" and r["Province_State"]:
                if r["Province_State"] in US_TERRITORIES:
                    out[("__US_TERRITORY__", r["Province_State"])] = r
                continue
            out[(r["Province_State"], r["Country_Region"])] = r
    return out


@dataclass
class Unit:
    id: str
    name_en: str           # JHU Country/Region (source statistical unit name)
    name_ru: str
    type: str              # "country" | "special"
    iso2: str | None
    members: list[str] = field(default_factory=list)   # ISO3 codes aggregated in the unit
    rows: list[tuple[str, str]] = field(default_factory=list)
    region: str | None = None
    subregion: str | None = None
    pop: dict[int, float] = field(default_factory=dict)
    pop_missing_members: list[str] = field(default_factory=list)


def build_units(confirmed_rows, lookup, cldr_ru: dict) -> dict[str, Unit]:
    by_country: dict[str, list] = {}
    for key in confirmed_rows:
        by_country.setdefault(key[1], []).append(key)
    units: dict[str, Unit] = {}
    for country, rows in sorted(by_country.items()):
        if country in SPECIAL:
            uid, ru = SPECIAL[country]
            units[uid] = Unit(id=uid, name_en=country, name_ru=ru, type="special", iso2=None, rows=rows,
                              members=[] if uid != "ATA" else ["ATA"])
            continue
        crow = lookup.get(("", country))
        if crow is None or not crow["iso3"]:
            raise ValueError(f"No country-level lookup row with ISO3 for {country!r}")
        uid = ISO_FIX.get(crow["iso3"], crow["iso3"])
        members = set()
        for key in rows:
            lr = lookup.get(key)
            if lr and lr["iso3"]:
                members.add(ISO_FIX.get(lr["iso3"], lr["iso3"]))
        members.add(uid)
        if country == "US":
            for t in US_TERRITORIES:
                lr = lookup.get(("__US_TERRITORY__", t))
                if lr and lr["iso3"]:
                    members.add(lr["iso3"])
        iso2 = crow["iso2"] or None
        ru = RU_OVERRIDES.get(country) or (cldr_ru.get(iso2) if iso2 else None) or country
        units[uid] = Unit(id=uid, name_en=country, name_ru=ru, type="country", iso2=iso2,
                          members=sorted(members), rows=sorted(rows))
    return units


def load_cldr_territories(path: Path) -> dict:
    j = json.loads(path.read_text(encoding="utf-8"))
    loc = next(iter(j["main"].values()))
    names = loc["localeDisplayNames"]["territories"]
    return {k: v for k, v in names.items() if "-alt-" not in k}


def aggregate(rows: dict, units: dict[str, Unit], n: int) -> dict[str, list[int]]:
    """Sum province/dependency rows into units. Rows not covered by any unit raise an error,
    and each row is used exactly once (no double counting)."""
    row_to_unit = {}
    for u in units.values():
        for key in u.rows:
            if key in row_to_unit:
                raise ValueError(f"row {key} assigned twice")
            row_to_unit[key] = u.id
    out = {uid: [0] * n for uid in units}
    for key, vals in rows.items():
        uid = row_to_unit.get(key)
        if uid is None:
            # e.g. recovered file has a national "|Canada" row instead of provinces
            uid = next((u.id for u in units.values() if u.name_en == key[1]), None)
            if uid is None:
                raise ValueError(f"row {key} not mapped to any unit")
        acc = out[uid]
        for i, v in enumerate(vals):
            acc[i] += v
    return out
