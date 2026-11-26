"""Reference of statistical units for the DTP report (new version; historical _common_info files are untouched).

Builds `src/common/reference/regions_ru_v2026-11.csv` from:
  - _common_info/region_code.csv (historical snapshot: names, OKATO, ISO 3166-2) — read only;
  - the Госавтоинспекция API region dictionary (codes used by the card API);
  - explicit alias tables below for МВД open-data subject names (they vary between years);
  - Natural Earth Admin-1 v5.1.2 ISO 3166-2 codes (geometry join).

Unit identifiers: ISO 3166-2 code where it exists; synthetic ids for units of the source without one.
Composite МВД rows ("с АО", "ГУ МВД ... СПб и Лен. обл.") are explicitly excluded to avoid double counting.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF_CSV = ROOT / "src" / "common" / "reference" / "regions_ru_v2026-11.csv"

# Units of the card source that are not in the historical 85-subject snapshot.
EXTRA_UNITS = {
    # gibdd_code: (unit_id, name_ru as in the source, name_en, comparable_parent)
    "1255": ("QS-SIRIUS", "Федеральная территория «Сириус»", "Sirius federal territory", "RU-KDA"),
    "1123": ("SRC-1123", "Донецкая Народная Республика", "Donetsk People's Republic (source name)", None),
    "1121": ("SRC-1121", "Луганская Народная Республика", "Luhansk People's Republic (source name)", None),
    "1113": ("SRC-1113", "Запорожская область", "Zaporozhye oblast (source name)", None),
    "1102": ("SRC-1102", "Херсонская область", "Kherson oblast (source name)", None),
}
GIBDD_NAME_FIX = {"гор. Москва": "Москва", "гор. Санкт-Петербург": "Санкт-Петербург", "гор. Севастополь": "Севастополь"}
# МВД open-data names that are not single statistical units (double counting) → excluded
MVD_EXCLUDE = {"Архангельская обл. (с АО )", "Тюменская область (с а/о)", "ГУ МВД России по г.Санкт-Петерб. и Лен.обл.",
               "ГУВД г.Санкт-Петерб. и Лен.обл", "Крымский ФО"}
MVD_ALIAS = {
    "Архангельская обл. (без а/о)": "Архангельская область", "Тюменская обл. (без а/о)": "Тюменская область",
    "Еврейская АО": "Еврейская автономная область", "Ненецкий АО": "Ненецкий автономный округ",
    "Чукотский АО": "Чукотский автономный округ", "Ямало-Ненецкий АО": "Ямало-Ненецкий автономный округ",
    "Ханты-Мансийский АО - Югра": "Ханты-Мансийский автономный округ", "Кабардино-Балкарская Респ.": "Кабардино-Балкарская Республика",
    "Карачаево-Черкесская Респ.": "Карачаево-Черкесская Республика", "Респ. Сев.Осетия - Алания": "Республика Северная Осетия",
    "Кемеровская область - Кузбасс": "Кемеровская область", "Новгородская  область": "Новгородская область",
    "г. Москва": "Москва", "г. Санкт-Петербург": "Санкт-Петербург", "г. Севастополь": "Севастополь",
    'ФТ "Сириус"': "QS-SIRIUS",
}
# Natural Earth v5.1.2 Admin-1 join fixes (verified 2026-11-26 by feature centroids):
#  - NE codes for Moscow are swapped vs ISO 3166-2: NE "RU-MOW" is the oblast (55.15N 38.67E), NE "RU-MOS" the city;
#  - Republic of Crimea / Sevastopol geometries carry Ukrainian ISO codes in NE (adm0_a3 = RUS) — geometry only;
#  - NE "RU-ALT" geometry is Altai Krai (52.4N 82.9E) although its name_ru label says «Республика Алтай».
NE_ISO_OVERRIDE = {"RU-MOW": "RU-MOS", "RU-MOS": "RU-MOW", "RU-CR": "UA-43", "RU-SEV": "UA-40"}
# extra NE pieces assigned to a unit (geometry only): a minor island inside Yamalo-Nenets AO
NE_EXTRA_PIECES = {"RU-X01~": "RU-YAN"}
FD_EN = {"Центральный": "Central", "Северо-Западный": "Northwestern", "Южный": "Southern", "Северо-Кавказский": "North Caucasian",
         "Приволжский": "Volga", "Уральский": "Ural", "Сибирский": "Siberian", "Дальневосточный": "Far Eastern"}


NAME_EN_OVERRIDE = {"RU-MOW": "Moscow", "RU-MOS": "Moscow Oblast", "RU-SPE": "Saint Petersburg",
                    "RU-LEN": "Leningrad Oblast", "RU-ALT": "Altai Krai", "RU-AL": "Altai Republic",
                    "RU-CR": "Republic of Crimea (source unit)", "RU-SEV": "Sevastopol (source unit)",
                    "RU-KHM": "Khanty-Mansi Autonomous Okrug", "RU-YAN": "Yamalo-Nenets Autonomous Okrug",
                    "RU-NEN": "Nenets Autonomous Okrug", "RU-CHU": "Chukotka Autonomous Okrug", "RU-YEV": "Jewish Autonomous Oblast"}


def english_name(iso: str, name_ru: str, nep) -> str:
    if iso in NAME_EN_OVERRIDE:
        return NAME_EN_OVERRIDE[iso]
    base = (nep or {}).get("name_en") or (nep or {}).get("name") or iso
    low = name_ru.lower()
    if any(w in base for w in ("Republic", "Oblast", "Krai", "Okrug")):
        return base
    if "область" in low:
        return f"{base} Oblast"
    if "край" in low:
        return f"{base} Krai"
    return base


def norm(s: str) -> str:
    s = s.lower().replace("ё", "е").replace("—", "-").replace("–", "-")
    s = re.sub(r"^\d+\.\s*", "", s)
    s = s.replace("(адыгея)", "").replace("(татарстан)", "").replace("- чувашия", "").replace("- югра", "")
    s = s.replace("-алания", "").replace("- кузбасс", "")
    return re.sub(r"[^a-zа-я0-9]+", " ", s).strip()


def build_reference(gibdd_dict_path: Path, ne_admin1_path: Path):
    """Return list of unit dicts (federal districts are filled later from the МВД file, see set_federal_districts)."""
    rc = list(csv.DictReader(open(ROOT / "_common_info" / "region_code.csv", encoding="utf-8")))
    gib = json.loads(gibdd_dict_path.read_text(encoding="utf-8"))["regions"]
    ne = json.loads(ne_admin1_path.read_text(encoding="utf-8"))
    ne_by_iso = {f["properties"]["iso_3166_2"]: f["properties"] for f in ne["features"] if f["properties"].get("adm0_a3") == "RUS"}
    by_norm = {norm(r["Region"]): r for r in rc}
    units = []
    used_gibdd = set()
    for r in rc:
        iso = r["ISOCode"].strip()
        n = norm(r["Region"])
        g = next((x for x in gib if norm(GIBDD_NAME_FIX.get(x["name"], x["name"])) == n), None)
        if g is None:
            raise ValueError(f"no GIBDD code for {r['Region']}")
        used_gibdd.add(g["code"])
        ne_iso = NE_ISO_OVERRIDE.get(iso, iso)
        nep = ne_by_iso.get(ne_iso)
        units.append({"unit_id": iso, "name_ru": r["Region"], "name_en": english_name(iso, r["Region"], nep),
                      "okato": r["OKATOCode"].strip(), "gibdd_code": g["code"], "gibdd_name": g["name"],
                      "ne_iso": ne_iso if nep else "", "federal_district": "",
                      "comparable": "1", "comparable_unit": iso, "source_note": ""})
    for code, (uid, name_ru, name_en, parent) in EXTRA_UNITS.items():
        g = next((x for x in gib if x["code"] == code), None)
        units.append({"unit_id": uid, "name_ru": name_ru, "name_en": name_en, "okato": "", "gibdd_code": code,
                      "gibdd_name": g["name"] if g else "", "ne_iso": "",
                      "federal_district": "",
                      "comparable": "0", "comparable_unit": parent or "",
                      "source_note": "merged into parent unit in comparable mode" if parent else "present in the card source only from a later year; full-coverage mode only"})
        used_gibdd.add(code)
    missing = [x for x in gib if x["code"] not in used_gibdd]
    if missing:
        raise ValueError(f"GIBDD codes without unit: {missing}")
    return units


def set_federal_districts(units, fd_by_unit: dict[str, str]):
    for u in units:
        fd = fd_by_unit.get(u["unit_id"]) or fd_by_unit.get(u["comparable_unit"]) or ""
        u["federal_district"] = fd
        u["federal_district_en"] = FD_EN.get(fd, "")


def write_reference(units):
    REF_CSV.parent.mkdir(parents=True, exist_ok=True)
    cols = ["unit_id", "name_ru", "name_en", "okato", "gibdd_code", "gibdd_name", "ne_iso", "federal_district",
            "federal_district_en", "comparable", "comparable_unit", "source_note"]
    with open(REF_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for u in units:
            w.writerow({c: u[c] for c in cols})


def mvd_unit_lookup(units):
    """Map МВД subject name → unit_id (None for excluded composite rows)."""
    by_name = {norm(u["name_ru"]): u["unit_id"] for u in units}

    def resolve(raw: str):
        name = re.sub(r"^\d+\.\s*", "", raw.strip()).strip()
        if name in MVD_EXCLUDE:
            return None
        alias = MVD_ALIAS.get(name, name)
        if alias.startswith("QS-"):
            return alias
        uid = by_name.get(norm(alias))
        if uid is None:
            raise KeyError(f"unmapped МВД subject: {raw!r}")
        return uid
    return resolve
