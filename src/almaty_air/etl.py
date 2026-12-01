"""Almaty air quality — step 2a: load, normalise and clean hourly PM2.5 (stdlib only).

Input: the pinned raw files of src/almaty_air/sources.py and openaq_fill.py (data/raw/almaty-air, outside Git).
Output (in memory): stations with a cleaned hourly series in UTC, plus counters of every row that was not used and why.

Three build profiles (methodology §1a, ALMATY_AIR_DATA_SOURCES §6):
  * analytical — Clarity and AirGradient (AAI files + OpenAQ fill) and the US Embassy monitor; AirKaz and Kazhydromet
    are left out (no confirmed right of use / no stated basis for publication). Only the study's own statistical
    results are written (build.py + results.py: no hourly values, no station x day series). This is what the
    repository and q-stat.ru carry;
  * licensed   — only files whose licence explicitly allows republication: the Clarity nodes from the OpenAQ archive
    (CC0 1.0, April 2024 – October 2025) and the US Embassy monitor (US public domain; AirData.kz copy, CC BY-NC 4.0);
    kept as a local copy (the restricted public variant of version 1.1);
  * full       — every source below with daily station series, for local research only.
Outputs of licensed and full go under data/ (never in Git or on the site).

Networks are never mixed (methodology §2):
  * reference — Kazhydromet automatic posts (AirData.kz sources kgmt + kgmt_auto, one series per post) and the
    US Embassy monitor (OpenAQ copy in AirData.kz);
  * lowcost   — AirKaz, Clarity and AirGradient sensors from the Almaty Air Initiative files (Clarity January–June 2025
    from the OpenAQ archive where the AAI files are empty).

Time: AirData.kz and OpenAQ give UTC (or an explicit offset). The AAI files are written in fixed UTC+5 in every year
(checked against the UTC series of the US Embassy monitor, 2023–2025, and of AirGradient sensors, 2026: 100 % of the
hours equal at +5 h, see ALMATY_AIR_METHODOLOGY §3), so AAI time - 5 h = UTC. Local civil time of Almaty is UTC+6 until
1 March 2024 00:00 and UTC+5 afterwards (local_offset); local days and hours of day use it.
"""
from __future__ import annotations

import csv
import datetime as dt
import glob
import gzip
import io
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import boundaries
from .sources import RAW

EPOCH = dt.datetime(2017, 1, 1)                 # hour index 0 = 2017-01-01 00:00 UTC
TZ_CHANGE_UTC = dt.datetime(2024, 2, 29, 18)    # 2024-03-01 00:00 at UTC+6 -> clocks become 2024-02-29 23:00 at UTC+5
AAI_OFFSET_H = 5
HARD_CAP = 1000.0                               # µg/m³; at or above = instrument ceiling / placeholder
STUCK_HOURS = 24                                # identical value for >= 24 h in a row -> frozen channel
DEAD_MEDIAN = 1.0                               # daily median below 1 µg/m³ ...
DEAD_DAYS, DEAD_WINDOW = 10, 30                 # ... on >= 10 days within 30 days -> dead channel days
MOVE_METRES = 250                               # a station that moved farther than this becomes a new station period
MIN_OPENAQ_READINGS = 2                         # an hour built from the OpenAQ sub-hourly readings needs >= 2 of ~3.5

PROFILES = ("analytical", "licensed", "full")
# Kazhydromet "address" posts that repeat a nearby AirKaz sensor (same addresses and numeric ids in the Kazhydromet
# bulletin, near-identical hourly values in Q4 2025): instrument type and independence are not confirmed, so they are not
# used as reference monitors (methodology §2; independent review of fb6e78d, section 3).
KGMT_UNCONFIRMED = frozenset({"155", "157", "159", "299", "300"})

PROVIDERS = {"kazhydromet": "reference", "us_embassy": "reference", "airkaz": "lowcost", "clarity": "lowcost",
             "airgradient": "lowcost"}


def hour_index(t: dt.datetime) -> int:
    return int((t - EPOCH).total_seconds() // 3600)


def hour_dt(h: int) -> dt.datetime:
    return EPOCH + dt.timedelta(hours=h)


def local_offset(h: int) -> int:
    """UTC offset of Almaty civil time (hours) for UTC hour index h."""
    return 6 if hour_dt(h) < TZ_CHANGE_UTC else 5


def local_time(h: int) -> dt.datetime:
    return hour_dt(h) + dt.timedelta(hours=local_offset(h))


def local_day(h: int) -> dt.date:
    return local_time(h).date()


def day_hours(d: dt.date) -> int:
    """Clock hours in a local day: 25 on 29 Feb 2024 (the hour 23:00-24:00 is lived twice), otherwise 24."""
    return 25 if d == dt.date(2024, 2, 29) else 24


def metres(lat1, lon1, lat2, lon2) -> float:
    k = math.pi / 180
    x = (lon2 - lon1) * k * math.cos((lat1 + lat2) / 2 * k)
    return 6371000 * math.hypot(x, (lat2 - lat1) * k)


@dataclass
class Station:
    key: str
    provider: str
    source_id: str
    name: str
    lat: float
    lon: float
    origin: str                                   # dataset: airdata | aai | aai+openaq
    district: str | None = None
    hours: dict = field(default_factory=dict)     # hour index -> µg/m³ (cleaned)
    interval: dict = field(default_factory=dict)  # (year, month) -> native reporting interval in hours (1 or 2)
    coords: list = field(default_factory=list)    # [(lat, lon, first hour, last hour, rows)] before splitting

    @property
    def network(self) -> str:
        return PROVIDERS[self.provider]


class Log:
    """Counters of rows / hours by stage and reason (published in quality.json)."""

    def __init__(self):
        self.c = Counter()

    def add(self, network: str, reason: str, n: int = 1):
        self.c[(network, reason)] += n

    def table(self) -> list:
        return [{"network": k[0], "reason": k[1], "n": v} for k, v in sorted(self.c.items())]


# ---------------------------------------------------------------------------------------------- reading
AAI_ORIGIN = {  # (origin, source) of the AAI files -> provider, or an exclusion reason
    ("AirKaz", "airkaz"): "airkaz", ("Clarity Node", "clarity"): "clarity", ("AirGradient", "airgradient"): "airgradient",
}
AAI_EXCLUDE = {
    ("Reference Site", "clarity"): "dup_us_embassy",       # the US Embassy monitor, already in the reference network
    ("Clarity", "openaq"): "dup_clarity_openaq",           # Clarity nodes republished through OpenAQ (same values)
}


def aai_reason(origin: str, source: str) -> str:
    if (origin, source) in AAI_EXCLUDE:
        return AAI_EXCLUDE[(origin, source)]
    if source == "waqi":
        return "waqi_republication"                        # WAQI copies of Kazhydromet, AirKaz, sensor.community …
    if source == "iqair":
        return "iqair_terms"                               # IQAir network: redistribution terms (sources doc)
    return "other_origin"


def _num(s: str):
    if s in ("", "NaN", "nan", "None", None):
        return None
    return float(s)


def read_airdata(log: Log, profile: str = "full") -> dict:
    """{station key: {meta, rows: [(h, value, lat, lon)]}} for the reference network.
    The licensed profile keeps only the US Embassy monitor (US public domain): no licence explicitly allows
    republishing the Kazhydromet series."""
    out: dict = {}
    p = RAW / "airdata_pm25" / "almaty_pm25.csv.gz"
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            src = r["source"]
            if src in ("kgmt", "kgmt_auto"):
                num = r["station_id"].split("_", 1)[1]
                if num in KGMT_UNCONFIRMED:
                    log.add("reference", "kgmt_unconfirmed_instrument")
                    continue
                if profile in ("licensed", "analytical"):
                    log.add("reference", "not_licensed_for_publication")
                    continue
                prov, key = "kazhydromet", "kgm-" + num
            elif r["station_id"] == "oaq_8876":
                prov, key = "us_embassy", "us-embassy"
            else:
                reason = {"airgradient": "dup_aai_network", "airkaz": "dup_aai_network", "waqi": "waqi_republication",
                          "openaq": "dup_clarity_openaq"}.get(src, "other_origin")
                log.add("airdata", reason)
                continue
            v = _num(r["value_ugm3"])
            if v is None:
                log.add("reference", "missing")
                continue
            # unit normalisation check: Kazhydromet reports mg/m³; AirData.kz publishes µg/m³ = raw × 1000
            if r["raw_unit"] in ("mg/m3", "mg/m³") and r["raw_value"]:
                if abs(float(r["raw_value"]) * 1000 - v) > 0.01 + 1e-6 * v:
                    log.add("reference", "unit_mismatch")
                    continue
            t = dt.datetime.fromisoformat(r["datetime_utc"]).astimezone(dt.timezone.utc).replace(tzinfo=None)
            if t.minute or t.second:
                t = t.replace(minute=0, second=0)
            name = r["station_name"]
            if prov == "kazhydromet" and name.startswith("PCP #"):
                name = "ПНЗ №" + name[5:]
            elif prov == "us_embassy":
                name = "Посольство США"
            s = out.setdefault(key, {"provider": prov, "source_id": r["station_id"], "name": name, "origin": "airdata", "rows": []})
            s["rows"].append((hour_index(t), v, float(r["lat"]), float(r["lon"])))
    return out


def read_aai(log: Log) -> dict:
    out: dict = {}
    files = sorted(glob.glob(str(RAW / "aai_20*" / "*.csv")))
    for fp in files:
        with open(fp, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                prov = AAI_ORIGIN.get((r["origin"], r["source"]))
                if prov is None:
                    log.add("aai", aai_reason(r["origin"], r["source"]))
                    continue
                v = _num(r["pm25"])
                if v is None:
                    log.add("lowcost", "missing")
                    continue
                if str(r.get("is_valid", "true")).lower() != "true":
                    log.add("lowcost", "source_invalid")
                    continue
                if not r["lat"] or not r["lon"]:
                    log.add("lowcost", "no_coordinates")
                    continue
                t = dt.datetime.fromisoformat(r["datetime"][:19]) - dt.timedelta(hours=AAI_OFFSET_H)
                key = {"airkaz": "airkaz-", "clarity": "clarity-", "airgradient": "ag-"}[prov] + r["id"]
                s = out.setdefault(key, {"provider": prov, "source_id": r["id"], "name": r["name"], "origin": "aai", "rows": []})
                s["rows"].append((hour_index(t), v, float(r["lat"]), float(r["lon"])))
    return out


def read_openaq_public(log: Log) -> dict:
    """The low-cost network of the licensed build: every pinned Clarity location of the OpenAQ archive (CC0 1.0), all
    archive months; one station per OpenAQ location, hourly means of the sub-hourly readings (>= 2 per hour)."""
    import json
    from . import openaq_fill as OF
    lock = json.loads(OF.LOCK.read_text(encoding="utf-8"))
    out: dict = {}
    for loc, meta in lock["locations"].items():
        rows = []
        for t, (v, n) in sorted(OF.hourly(loc).items()):
            if n < MIN_OPENAQ_READINGS:
                log.add("lowcost", "openaq_hour_too_few_readings")
                continue
            rows.append((hour_index(t), v, meta["lat"], meta["lon"]))
        if rows:
            out["clarity-oaq" + loc] = {"provider": "clarity", "source_id": "openaq:" + loc, "name": meta["name"],
                                        "origin": "openaq", "rows": rows}
    return out


def read_openaq_fill(aai: dict, log: Log) -> None:
    """Add OpenAQ hours to the Clarity nodes for the hours the AAI files do not have (fill months only)."""
    from . import openaq_fill as OF
    try:
        lock = OF.download(update=False) if not OF.LOCK.exists() else __import__("json").loads(OF.LOCK.read_text(encoding="utf-8"))
    except Exception:   # noqa: BLE001 - the fill is optional; without it 2025 H1 simply has no Clarity data
        log.add("lowcost", "openaq_fill_unavailable")
        return
    # match OpenAQ location -> Clarity node by name and position (both copies carry the same node name)
    nodes = {}
    for key, s in aai.items():
        if s["provider"] == "clarity" and s["rows"]:
            lat, lon = s["rows"][0][2], s["rows"][0][3]
            nodes[(s["name"].strip().lower(), round(lat, 3), round(lon, 3))] = key
    fill = set(OF.FILL_MONTHS)
    for loc, meta in lock["locations"].items():
        k = nodes.get((meta["name"].strip().lower(), round(meta["lat"], 3), round(meta["lon"], 3)))
        if not k:
            log.add("lowcost", "openaq_unmatched_location")
            continue
        have = {h for h, *_ in aai[k]["rows"]}
        for h, (v, n) in OF.hourly(loc).items():
            t = hour_dt(h) if isinstance(h, int) else h
            hi = hour_index(t)
            if (t.year, t.month) not in fill:
                continue
            if n < MIN_OPENAQ_READINGS:
                log.add("lowcost", "openaq_hour_too_few_readings")
                continue
            if hi in have:
                log.add("lowcost", "dup_aai_hour")
                continue
            aai[k]["rows"].append((hi, v, meta["lat"], meta["lon"]))
            aai[k]["origin"] = "aai+openaq"
            log.add("lowcost", "openaq_fill_hours")


# ---------------------------------------------------------------------------------------------- cleaning
def split_moves(key: str, s: dict) -> list[dict]:
    """One station per position: positions farther apart than MOVE_METRES are separate station periods."""
    clusters: list[dict] = []
    for row in sorted(s["rows"]):
        h, v, lat, lon = row
        for c in clusters:
            if metres(lat, lon, c["lat"], c["lon"]) <= MOVE_METRES:
                c["rows"].append(row)
                break
        else:
            clusters.append({"lat": lat, "lon": lon, "rows": [row]})
    clusters.sort(key=lambda c: c["rows"][0][0])
    hist = [(c["lat"], c["lon"], c["rows"][0][0], c["rows"][-1][0], len(c["rows"])) for c in clusters]
    out = []
    for i, c in enumerate(clusters):
        k = key if len(clusters) == 1 else f"{key}~{i + 1}"
        out.append({**{kk: vv for kk, vv in s.items() if kk != "rows"}, "key": k, "lat": c["lat"], "lon": c["lon"],
                    "rows": c["rows"], "coords": hist})
    return out


def dedupe(rows: list, network: str, log: Log) -> dict:
    """hour -> value; several values in one hour (archive + live copy) -> the first one, counted."""
    hours = {}
    for h, v, *_ in rows:
        if h in hours:
            log.add(network, "duplicate_hour")
            continue
        hours[h] = v
    return hours


def range_checks(hours: dict, network: str, log: Log) -> dict:
    out = {}
    for h, v in hours.items():
        if v < 0:
            log.add(network, "negative")
        elif v >= HARD_CAP:
            log.add(network, "above_cap")
        else:
            out[h] = v
    return out


def stuck_runs(hours: dict, max_gap: int = 2) -> set:
    """Hours inside runs of an identical value lasting >= STUCK_HOURS (readings at most max_gap hours apart)."""
    bad: set = set()
    run: list = []
    for h in sorted(hours):
        if run and hours[h] == hours[run[-1]] and h - run[-1] <= max_gap:
            run.append(h)
            continue
        if run and run[-1] - run[0] + 1 >= STUCK_HOURS:
            bad.update(run)
        run = [h]
    if run and run[-1] - run[0] + 1 >= STUCK_HOURS:
        bad.update(run)
    return bad


def dead_days(hours: dict) -> set:
    """Local days whose median is < DEAD_MEDIAN when >= DEAD_DAYS such days fall within DEAD_WINDOW days."""
    by_day = defaultdict(list)
    for h, v in hours.items():
        by_day[local_day(h)].append(v)
    low = sorted(d for d, vs in by_day.items() if _median(vs) < DEAD_MEDIAN)
    bad = set()
    for i, d in enumerate(low):
        j = i
        while j + 1 < len(low) and (low[j + 1] - d).days < DEAD_WINDOW:
            j += 1
        if j - i + 1 >= DEAD_DAYS:
            bad.update(low[i:j + 1])
    return bad


def _median(vs):
    s = sorted(vs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def native_interval(hours: dict, provider: str = "airkaz") -> dict:
    """(year, month) -> 2 when an AirKaz sensor reports every second hour in that month (its schedule until 2024),
    else 1. Decided from the data: >= 95 % of the readings on one parity of the hour index and a median of <= 13
    readings per local day. Other providers report hourly; a gappy month of theirs is not relaxed to two hours."""
    by_m = defaultdict(list)
    for h in hours:
        t = hour_dt(h)
        by_m[(t.year, t.month)].append(h)
    out = {}
    for ym, hs in by_m.items():
        par = Counter(h % 2 for h in hs)
        per_day = Counter(local_day(h) for h in hs)
        med = _median(list(per_day.values()))
        out[ym] = 2 if provider == "airkaz" and max(par.values()) / len(hs) >= 0.95 and med <= 13 else 1
    return out


def clean(raw: dict, network: str, log: Log) -> list[Station]:
    stations = []
    for key, s in sorted(raw.items()):
        for part in split_moves(key, s):
            log.add(network, "rows_read", len(part["rows"]))
            hours = dedupe(part["rows"], network, log)
            hours = range_checks(hours, network, log)
            gap = 2 if part["provider"] == "airkaz" else 1
            st = stuck_runs(hours, max_gap=gap)
            log.add(network, "stuck", len(st))
            hours = {h: v for h, v in hours.items() if h not in st}
            dd = dead_days(hours)
            nd = sum(1 for h in hours if local_day(h) in dd)
            log.add(network, "dead_channel", nd)
            hours = {h: v for h, v in hours.items() if local_day(h) not in dd}
            if not hours:
                continue
            stations.append(Station(key=part["key"], provider=part["provider"], source_id=part["source_id"],
                                    name=part["name"].strip(), lat=part["lat"], lon=part["lon"], origin=part["origin"],
                                    hours=hours, interval=native_interval(hours, part["provider"]), coords=part["coords"]))
    return stations


def assign_districts(stations: list[Station], log: Log) -> list[Station]:
    """District by point-in-polygon in the OSM boundaries; stations outside the city are left out of the analysis."""
    dists = boundaries.districts()
    kept = []
    for s in stations:
        s.district = boundaries.assign(s.lon, s.lat, dists)
        if s.district is None:
            log.add(s.network, "outside_city_hours", len(s.hours))
            log.add(s.network, "outside_city_stations")
            continue
        log.add(s.network, "valid_hours", len(s.hours))
        kept.append(s)
    return kept


def load(with_fill: bool = True, log: Log | None = None, profile: str = "full") -> tuple[list[Station], Log]:
    assert profile in PROFILES, profile
    log = log or Log()
    ref = read_airdata(log, profile)
    if profile == "licensed":
        low = read_openaq_public(log)
    else:
        low = read_aai(log)
        if with_fill:
            read_openaq_fill(low, log)
        if profile == "analytical":
            # AirKaz: the operator forbids any use without consent (airkaz.org); no right to use it could be confirmed,
            # so it contributes to no public result, including mixed aggregates (ALMATY_AIR_DATA_SOURCES §6)
            for k in [k for k, s in low.items() if s["provider"] == "airkaz"]:
                log.add("lowcost", "airkaz_not_confirmed", len(low.pop(k)["rows"]))
    stations = clean(ref, "reference", log) + clean(low, "lowcost", log)
    return assign_districts(stations, log), log


def openaq_check() -> dict:
    """Method check of the OpenAQ fill: hourly means built from the OpenAQ sub-hourly readings against the AAI hourly
    values of the same Clarity node in the overlap month (December 2024)."""
    import json
    from . import openaq_fill as OF
    lock = json.loads(OF.LOCK.read_text(encoding="utf-8"))
    y, m = OF.VALIDATION_MONTH
    aai = {}
    with open(next(iter(glob.glob(str(RAW / f"aai_{y}_{m:02d}" / "*.csv")))), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["origin"] == "Clarity Node" and r["pm25"]:
                t = dt.datetime.fromisoformat(r["datetime"][:19]) - dt.timedelta(hours=AAI_OFFSET_H)
                aai[(r["name"].strip().lower(), hour_index(t))] = float(r["pm25"])
    diffs = []
    for loc, meta in lock["locations"].items():
        for t, (v, n) in OF.hourly(loc).items():
            if (t.year, t.month) != (y, m) or n < MIN_OPENAQ_READINGS:
                continue
            a = aai.get((meta["name"].strip().lower(), hour_index(t)))
            if a is not None:
                diffs.append(v - a)
    diffs.sort()
    n = len(diffs)
    return {"month": f"{y}-{m:02d}", "pairs": n, "median_diff": diffs[n // 2] if n else None,
            "within_1": sum(abs(d) <= 1 for d in diffs) / n if n else None,
            "p95_abs": sorted(abs(d) for d in diffs)[int(0.95 * (n - 1))] if n else None}


def read_text_gz(p: Path) -> str:
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return io.StringIO(f.read()).getvalue()
