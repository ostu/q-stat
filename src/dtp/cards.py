"""Parsing and normalisation of cached ДТП cards (Госавтоинспекция API) → compact records.

Only fields needed for aggregate statistics are kept. Personal attributes (sex, driving experience, alcohol,
seat belt, vehicle make/colour) and exact addresses are NOT carried into any output.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

CRASH_TYPES = [  # (group id, matcher prefix list) — order matters
    ("collision", ["Столкновение"]),
    ("pedestrian", ["Наезд на пешехода"]),
    ("obstacle", ["Наезд на препятствие", "Наезд на внезапно возникшее препятствие"]),
    ("overturn", ["Опрокидывание"]),
    ("parked_vehicle", ["Наезд на стоящее ТС"]),
    ("passenger_fall", ["Падение пассажира"]),
    ("run_off_road", ["Съезд с дороги"]),
    ("cyclist", ["Наезд на велосипедиста"]),
    ("animal", ["Наезд на животное", "Наезд на гужевой транспорт"]),
]
ROLE = [("driver", "Водитель"), ("passenger", "Пассажир"), ("pedestrian", "Пешеход"), ("cyclist", "Велосипедист")]
LIGHT = {"Светлое время суток": "day", "Сумерки": "twilight", "В темное время суток, освещение включено": "dark_lit",
         "В темное время суток, освещение отсутствует": "dark_unlit", "В темное время суток, освещение не включено": "dark_off"}
SURFACE = {"Сухое": "dry", "Мокрое": "wet", "Заснеженное": "snow_ice", "Со снежным накатом": "snow_ice",
           "Гололедица": "snow_ice", "Обработанное противогололедными материалами": "treated",
           "Залитое (покрытое) водой": "wet"}
WEATHER = {"Ясно": "clear", "Пасмурно": "overcast", "Дождь": "rain", "Снегопад": "snow", "Метель": "snow",
           "Туман": "fog", "Ураганный ветер": "wind", "Температура ниже -30С": "extreme_temp", "Температура выше +30С": "extreme_temp"}
ROAD = [("federal", "Федеральная"), ("regional", "Региональная"), ("local", "Местного значения"), ("private", "Частная")]
RU_BBOX = (41.0, 82.5)  # latitude range; longitude 19..180 or -180..-168 (Chukotka east of 180°)


def crash_type(s: str) -> str:
    for gid, prefixes in CRASH_TYPES:
        if any(s.startswith(p) for p in prefixes):
            return gid
    return "other"


def role(s: str) -> str:
    for rid, prefix in ROLE:
        if s.startswith(prefix):
            return rid
    return "other"


def outcome(s: str) -> str:
    """Participant outcome. From 2021 the cards use a new wording for the injured: «Получил телесные повреждения
    с показанием к лечению в медицинских организациях (кроме разовой медицинской помощи)»; wordings that
    explicitly say «к категории раненый не относится» are not injured (checked against card totals `ran`)."""
    if s.startswith("Скончался"):
        return "killed"
    if "не относится" in s:
        return "minor"
    if s.startswith("Раненый") or s.startswith("Получил телесные повреждения с показанием к лечению"):
        return "injured"
    if s.startswith("Не пострадал"):
        return "unharmed"
    if not s:
        return "unknown"
    return "minor"   # e.g. «получил травмы с оказанием разовой медицинской помощи» — not counted as injured


def road(s: str) -> str:
    for rid, prefix in ROAD:
        if s.startswith(prefix):
            return rid
    return "not_specified" if (not s or s.startswith("Не указано")) else "other"


def valid_coord(lat, lon) -> bool:
    if lat is None or lon is None or lat == 0 or lon == 0:
        return False
    return RU_BBOX[0] <= lat <= RU_BBOX[1] and (19.0 <= lon <= 180.0 or -180.0 <= lon <= -168.0)


@dataclass(slots=True)
class Card:
    unit: str            # comparable or full unit id (resolved by caller)
    gibdd: str
    card_id: str
    date: dt.date
    hour: int | None
    ctype: str
    killed: int
    injured: int
    n_vehicles: int
    n_participants: int
    lat: float | None
    lon: float | None
    coord_ok: bool
    in_settlement: str   # in / out / unknown
    road: str
    light: str
    surface: str
    weather: tuple
    deficiencies: tuple  # normalised: () if «Не установлены»
    roles: tuple         # ((role, outcome), ...)
    violations: tuple    # ((role, violation), ...) excluding «Нет нарушений»
    month_mismatch: bool
    content_sha: str     # SHA-256 of the card's canonical JSON (dedup key; never published)


def card_key(gibdd: str, c: "Card"):
    """Deduplication key: region code + SHA-256 of the full card content.

    Card numbers are NOT a key: from 2021 the source reuses numbers within a region (≈ 153 thousand repeats,
    mostly 12 and 24 months apart, all with different content), and 52 % of cards have no number at all;
    fingerprints of date/time/place/type also collide for different crashes. Only byte-identical cards are
    duplicates (see _diagnostics/dtp/check_duplicates.json: 0 in the 2015–2025 download)."""
    return (gibdd, c.content_sha)


def iter_cell(path: Path, gibdd: str, ym: str):
    d = json.loads(gzip.open(path).read())
    if "results" in d:          # single-region requests cache the whole response; group requests the region subtree
        d = d["results"]["region_list"][0]
    for c in d["pok_list"][0]["result"][0]["dtpcardlist"]["info_dtp"]:
        try:
            date = dt.datetime.strptime(c["date_dtp"], "%d.%m.%Y").date()
        except (ValueError, TypeError, KeyError):
            continue
        try:
            hour = int(str(c.get("time", "")).split(":")[0])
            hour = hour if 0 <= hour <= 23 else None
        except ValueError:
            hour = None
        lat, lon = c.get("coord_w"), c.get("coord_l")
        try:
            lat = float(lat) if lat not in (None, "") else None
            lon = float(lon) if lon not in (None, "") else None
        except (TypeError, ValueError):
            lat = lon = None
        u = c.get("dor_usl") or {}
        kul = c.get("k_ul") or ""
        parts = [x for t in (c.get("ts_info") or []) for x in (t.get("ts_uch") or [])] + list(c.get("uch_info") or [])
        roles = tuple((role(x.get("kt_uch") or ""), outcome(x.get("s_t") or "")) for x in parts)
        viol = tuple((role(x.get("kt_uch") or ""), v) for x in parts for v in (x.get("npdd") or [])
                     if v and v != "Нет нарушений")
        nd = tuple(sorted({v for v in (u.get("ndu") or []) if v and v != "Не установлены"}))
        yield Card(
            unit="", gibdd=gibdd, card_id=str(c.get("empt_number") or ""), date=date, hour=hour,
            ctype=crash_type(c.get("dtpv") or ""), killed=int(c.get("pog") or 0), injured=int(c.get("ran") or 0),
            n_vehicles=int(c.get("k_ts") or 0), n_participants=int(c.get("k_uch") or 0), lat=lat, lon=lon,
            coord_ok=valid_coord(lat, lon),
            in_settlement="out" if kul == "Вне НП" else ("in" if kul else "unknown"),
            road=road(c.get("dor_z") or ""), light=LIGHT.get(u.get("osv") or "", "unknown"),
            surface=SURFACE.get(u.get("s_pch") or "", "other" if u.get("s_pch") else "unknown"),
            weather=tuple(sorted({WEATHER.get(w, "other") for w in (u.get("spog") or [])})) or ("unknown",),
            deficiencies=nd, roles=roles, violations=viol,
            month_mismatch=f"{date.year:04d}-{date.month:02d}" != ym,
            content_sha=hashlib.sha256(json.dumps(c, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        )
