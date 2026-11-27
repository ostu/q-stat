"""Build the browser data of «Отходы Приморья: исторические данные и современная статистика» (Stage 14).

    python -m src.waste.rpn_fetch     # once: the seven 2-ТП files (outside Git, lock in src/waste/rpn_lock.json)
    python -m src.waste.build

Outputs web/reports/waste/data/{meta,historical,modern,manifest}.json. Only official data: the 2019 territorial
scheme (PDF tables) and Rosprirodnadzor 2-ТП (отходы). The 2019 hackathon simulations (data.csv, recyclable prices,
team estimates of waste/capacities) are never read into the analytical data; team coordinates of dumps and
licensees are carried with the flag «unofficial».
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from src.common.jsonio import write_json
from src.waste import rpn, scheme as S

ROOT = S.ROOT
SRC = S.SRC
OUT = ROOT / "web" / "reports" / "waste" / "data"
TEAM_FILES_USED = ["dumps.csv", "facilities.csv", "Category.csv", "Norm.csv", "Pop.csv", "EstimatedLocalWaste.csv"]
NEVER_READ = ["data.csv", "data.ods", "data222.csv", "данные для загрузки ЦП 13 58 08 06 2019.xlsx"]


def f(s):
    try:
        return float(str(s).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def norm(s: str) -> str:
    return re.sub(r"[^а-яёa-z0-9]", "", str(s).lower().replace("ё", "е"))


def stem(name: str) -> tuple[str, str]:
    """(stem, type) of a municipality name: type ГО or МР"""
    n = re.sub(r"\s+", " ", str(name)).replace(" - ", "-").replace("У сс у рий с кий", "Уссурийский")
    typ = "МР" if re.search(r"муниципальн|район", n, re.I) else "ГО"
    n = re.sub(r"(?i)городской округ|муниципальный район", " ", n)
    n = re.sub(r"(?<![А-Яа-яЁё])(?:[Гг]ород|ЗАТО|г\.|ГО)(?![А-Яа-яЁё])", " ", n).strip()   # whole words only
    return norm(n.split()[0] if n else "")[:7], typ


# ------------------------------------------------------------------ historical (scheme 2019)
def tko_by_mo():
    rows, meta = S.table_3_2()
    with (SRC / "EstimatedLocalWaste.csv").open(encoding="utf-8", newline="") as fh:
        team = list(csv.DictReader(fh))
    with (SRC / "Pop.csv").open(encoding="utf-8", newline="") as fh:
        pop = list(csv.DictReader(fh))
    census = defaultdict(int)
    for x in pop:
        census[(norm(x["District"])[:7], "МР" if x["TypeMO"] == "МР" else "ГО")] += int(f(x["pop2010"]))
    out = []
    for r in rows:
        out.append({"mo": r["mo"], "type": stem(r["mo"])[1], "pop_2015": r["pop_2015_01_01"], "tko_kt": r["tko_kt_per_year"],
                    "source": "pdf_text" if r["mo_source"] == "pdf" else "pdf_numbers_csv_name", "verified": True})
    for c in meta["csv_rows_not_in_table"]:
        out.append({"mo": c["mo"], "type": stem(c["mo"])[1], "pop_2015": c["pop"], "tko_kt": c["tko"],
                    "source": "team_csv_only", "verified": False})
    for r in out:
        k = stem(r["mo"])
        c10 = census.get(k)
        r["census_2010"] = c10
        r["equals_census_2010"] = c10 == r["pop_2015"]
        r["diff_vs_census_pct"] = round((r["pop_2015"] - c10) / c10 * 100, 1) if c10 else None
    ver = [r for r in out if r["verified"]]
    return {"rows": out, "sum_verified": {"pop_2015": sum(r["pop_2015"] for r in ver), "tko_kt": round(sum(r["tko_kt"] for r in ver), 1), "n": len(ver)},
            "sum_all": {"pop_2015": sum(r["pop_2015"] for r in out), "tko_kt": round(sum(r["tko_kt"] for r in out), 1), "n": len(out)},
            "table_total": meta["table_total"], "census_2010_total": sum(census.values()),
            "provenance": {k: v for k, v in meta.items() if k not in ("csv_rows_not_in_table",)}}


def forecast():
    rows, meta = S.table_4_5()
    return {"rows": [r for r in rows if not r["area"].startswith("Итого")], "total": next(r for r in rows if r["area"].startswith("Итого")),
            "provenance": meta}


def balance():
    rows, meta = S.table_8_1()
    checks = []
    for r in rows:
        g = lambda k: r.get(k) or 0.0  # noqa: E731
        expected = g("stock_start") + g("generated") + g("received_total") - g("utilised") - g("neutralised") - g("transferred_total") - g("placed_on_territory")
        checks.append({"year": r["year"], "stock_end": r["stock_end"], "computed": round(expected, 3), "residual": round(r["stock_end"] - expected, 3)})
    cont = [{"from": a["year"], "to": b["year"], "end": a["stock_end"], "next_start": b["stock_start"], "gap": round(b["stock_start"] - a["stock_end"], 2)}
            for a, b in zip(rows, rows[1:])]
    return {"rows": rows, "within_year": checks, "continuity": cont, "provenance": meta,
            "sankey": False, "sankey_reason": "остатки на конец и начало соседних лет не совпадают (разрывы 20–65 млн т), внутригодовые невязки 0–1,5 млн т; потоки неполные"}


def hazard():
    t, meta = S.table_4_1()
    rows = t["rows"]
    by_cls = {}
    for k, c in t["classes"].items():
        rs = [r for r in rows if r["hazard_class"] == k]
        by_cls[k] = {"stock_start": c["stock_start"], "generated": c["generated"], "n_codes": len(rs),
                     "rows_sum_generated": round(sum(r["generated"] for r in rs), 3), "rows_sum_stock": round(sum(r["stock_start"] for r in rs), 3)}
    gen = sorted(rows, key=lambda r: -r["generated"])
    tot = t["total"]["generated"]
    conc = {"top1": gen[0]["generated"] / tot, "top5": sum(r["generated"] for r in gen[:5]) / tot, "top10": sum(r["generated"] for r in gen[:10]) / tot,
            "codes_with_generation": sum(1 for r in rows if r["generated"] > 0)}
    keep = sorted({id(r) for r in gen[:150]} | {id(r) for r in sorted(rows, key=lambda r: -r["stock_start"])[:50]})
    top = [r for r in rows if id(r) in set(keep)]
    return {"total": t["total"], "classes": by_cls, "concentration": conc, "rows_top": sorted(top, key=lambda r: -r["generated"]),
            "n_rows": len(rows), "n_without_code": sum(1 for r in rows if not r["fkko"]), "n_old_13_digit": sum(1 for r in rows if r["fkko"] and len(r["fkko"]) == 13),
            "unparsed": t["unparsed_lines"], "provenance": meta}


def dumps():
    rows, meta = S.table_6_3()
    with (SRC / "dumps.csv").open(encoding="utf-8", newline="") as fh:
        team = list(csv.DictReader(fh))
    used, out = set(), []
    for x in rows:
        tx = norm(x["text"])
        cand = [r for r in team if r["NumDump"] not in used and norm(r["DumpLoc"]) and norm(r["DumpLoc"]) in tx]
        best = min(cand, key=lambda r: abs(f(r["AreaGA"]) - (x["area_ha"] or 0))) if cand else None
        if best:
            used.add(best["NumDump"])
        out.append({"n": x["n"], "mo": x["mo"], "kind": x["kind"], "area_ha": x["area_ha"], "area_note": x["area_note"],
                    "place": best["DumpLoc"].strip() if best else None,
                    "area_team": f(best["AreaGA"]) if best else None,
                    "lat": f(best["latitude"]) if best else None, "lon": f(best["longitude"]) if best else None})
    coord = Counter((r["lat"], r["lon"]) for r in out)
    namekey = Counter((r["mo"], r["place"]) for r in out)
    for r in out:
        flags = []
        if coord[(r["lat"], r["lon"])] > 1:
            flags.append("same_coordinates")
        if namekey[(r["mo"], r["place"])] > 1:
            flags.append("same_place_and_mo")
        if r["area_team"] is not None and r["area_ha"] is not None and abs(r["area_team"] - r["area_ha"]) > 0.06:
            flags.append("area_differs_from_team_file")
        r["flags"] = flags
    areas = sorted(r["area_ha"] for r in out)
    tot = sum(areas)
    top10 = sum(sorted(areas, reverse=True)[:10]) / tot
    return {"rows": out, "summary": {"n": len(out), "by_kind": dict(Counter(r["kind"] for r in out)), "area_total": round(tot, 4),
                                     "area_median": statistics.median(areas), "area_top10_share": top10,
                                     "dumps_tko_area": round(sum(r["area_ha"] for r in out if r["kind"] == "свалка ТКО"), 4),
                                     "team_matched": sum(1 for r in out if r["place"]), "ambiguous": sum(1 for r in out if r["flags"])},
            "provenance": {**meta, "coordinates": "неофициальные: добавлены командой 2019 г. (dumps.csv), в схеме координат нет"}}


SERVICES = ["сбор", "транспортирование", "обработка", "утилизация", "обезвреживание", "размещение"]


def licensees():
    with (SRC / "facilities.csv").open(encoding="utf-8", newline="") as fh:
        team = list(csv.DictReader(fh))
    P = S.pages()
    t = " ".join(P[p] for p in range(214, 300))
    t = t[t.index("Таблица 7.3"):]
    end = re.search(r"Таблица 7\.4", t)
    t = t[:end.start()] if end else t
    nt = norm(t)
    n_rows = max(int(x) for x in re.findall(r"(?<![\d,.]) (\d{1,3})\. (?=[А-ЯЁ])", " " + t))
    out = []
    for r in team:
        nm = norm(re.sub(r"«|»|ООО|АО|ПАО|ОАО|ЗАО|МУП|КГУП", "", r["FactoryName"]))
        types = [x.strip().lower().replace("размещение (захоронение)", "размещение") for x in r["Type"].split(";") if x.strip()]
        loc = r["FactoryLoc"]
        city = re.search(r"г\.\s*([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)*(?:\s[А-ЯЁ][а-яё]+)?)", loc)
        dist = re.search(r"([А-ЯЁ][а-яё]+(?:ий|ый|ой)) (?:муниципальный )?район", loc)
        place = re.search(r"(?:пгт|п|с)\.\s*([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)*)", loc)
        lead = re.match(r"\s*([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)*)\s*,", loc)          # «Артем,ул. …» without «г.»
        locality = city.group(1) if city else (dist.group(1) + " район") if dist else place.group(1) if place else lead.group(1) if lead else None
        out.append({"name": r["FactoryName"].strip(), "locality": locality, "services": sorted(set(types)),
                    "in_table_7_3": bool(nm and nm in nt), "lat": f(r["Latitude"]), "lon": f(r["Longitude"])})
    return {"rows": out, "table_7_3_rows": n_rows,
            "by_service": {s: sum(1 for r in out if s in r["services"]) for s in SERVICES},
            "by_locality": dict(Counter(r["locality"] or "—" for r in out).most_common()),
            "provenance": {"table": "7.3", "pages": [214, 220], "period": "2019", "scope": "лицензиаты, осуществляющие обработку, утилизацию, "
                           "обезвреживание, размещение отходов I–IV классов; список из 49 организаций отобран командой 2019 г.",
                           "coordinates": "неофициальные: добавлены командой 2019 г. (facilities.csv)"}}


def fkko():
    with (SRC / "Category.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    fix = lambda s: s.strip().replace("І", "I").replace("1", "I") or None  # noqa: E731
    codes = Counter(r["CodeFKKO"].strip() for r in rows)
    return {"n_codes": len(codes), "duplicates": sum(1 for v in codes.values() if v > 1),
            "by_class": dict(Counter(fix(r["HazardClass"]) or "—" for r in rows)),
            "source": "Росприроднадзор, Федеральный классификационный каталог отходов (фрагмент «Банка данных об отходах», 2019)"}


def norms():
    with (SRC / "Norm.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        pairs = re.findall(r"(\d+(?:,\d+)?)\s*м3\s*\((\d+(?:,\d+)?)\s*кг\)", r["Norm"])
        out.append({"mo": r["NameLocality"], "pairs_m3_kg": [[f(a), f(b)] for a, b in pairs], "text": re.sub(r"\s+", " ", r["Norm"])[:300]})
    return {"rows": out, "regional_2017": {"mkd_kg": 172.78, "izhs_kg": 312.007, "average_kg": 202.018,
                                           "source": "приказ департамента от 14.12.2017 № 365 (по табл. 4.5 схемы 2019, с. 159)"},
            "note": "Муниципальные нормативы — текст из файла команды 2019 г.; заменены единым краевым нормативом 2017 г. Не используются как знаменатели."}


# ------------------------------------------------------------------ modern (2-ТП)
def modern():
    years = rpn.load_all()
    ok = [y for y in years if y["status"] == "ok"]
    cont = []
    for a, b in zip(ok, ok[1:]):
        cont.append({"from": a["year"], "to": b["year"], "end": a["values"]["stock_end"], "next_start": b["values"]["stock_start"],
                     "gap": b["values"]["stock_start"] - a["values"]["stock_end"]})
    return {"years": [{k: v for k, v in y.items()} for y in years], "comparable_fields": rpn.COMPARABLE, "continuity": cont,
            "missing_years": [y["year"] for y in years if y["status"] != "ok"],
            "section2_tko": {"downloaded": False, "reason": "файлы раздела 2 (ТКО региональных операторов) — отдельные файлы, не входящие в одобренные семь"}}


COMPARABILITY = [
    {"indicator": "stock", "status": "partial",
     "ru": {"hist": "Остаток на начало и конец года (табл. 8.1, 2015–2017): 1 140–1 205 млн т",
            "modern": "Наличие на начало и конец года (2-ТП): 1 150–1 269 млн т в 2019–2022; 111–166 млн т в 2023–2025",
            "reason": "В 2019–2022 гг. уровень совпадает со схемой. В 2022 г. 1 101,5 млн т отражены как «размещение — захоронение», остаток на конец года — 111 млн т: наблюдаемое изменение отчётных показателей, причины требуют подтверждения; сокращением отходов не считается. Есть разрывы между концом и началом соседних лет."},
     "en": {"hist": "Stock at start/end of year (table 8.1, 2015–2017): 1,140–1,205 Mt",
            "modern": "Stock at start/end of year (2-TP): 1,150–1,269 Mt in 2019–2022; 111–166 Mt in 2023–2025",
            "reason": "In 2019–2022 the level matches the scheme. In 2022, 1,101.5 Mt were reported as «placement — burial» and the end-of-year stock fell to 111 Mt: an observed change in reported figures whose causes require confirmation; not treated as a reduction of waste. There are gaps between the end and the start of adjacent years."}},
    {"indicator": "generated", "status": "conditional",
     "ru": {"hist": "Образовано (табл. 8.1): 33,6–40,3 млн т/год", "modern": "Образование за год (2-ТП): 29,5–49,3 млн т",
            "reason": "Та же форма 2-ТП, но с изменениями граф с 2020 г.; скачок 2025 г. источником не объяснён"},
     "en": {"hist": "Generated (table 8.1): 33.6–40.3 Mt/yr", "modern": "Generated in the year (2-TP): 29.5–49.3 Mt",
            "reason": "Same 2-TP form, but with column changes from 2020; the 2025 jump is not explained by the source"}},
    {"indicator": "utilised", "status": "conditional",
     "ru": {"hist": "Использовано (утилизировано) (табл. 8.1)", "modern": "Утилизировано (2-ТП)", "reason": "Определение по 89-ФЗ; состав граф менялся"},
     "en": {"hist": "Used (utilised) (table 8.1)", "modern": "Utilised (2-TP)", "reason": "Definition per Federal Law 89-FZ; the set of columns changed"}},
    {"indicator": "neutralised", "status": "conditional",
     "ru": {"hist": "Обезврежено (табл. 8.1)", "modern": "Обезврежено (2-ТП)", "reason": "Малые величины; сопоставимо с оговорками формы"},
     "en": {"hist": "Neutralised (table 8.1)", "modern": "Neutralised (2-TP)", "reason": "Small amounts; comparable with the form caveats"}},
    {"indicator": "placement", "status": "not_comparable",
     "ru": {"hist": "Размещено на собственных объектах хранения / на территории края (табл. 8.1)", "modern": "Размещение: хранение / захоронение (2-ТП)",
            "reason": "Разные разрезы (собственные объекты и территория края против хранения и захоронения); в 2022 г. хранение в отчётности края резко снизилось, захоронение выросло (причины не указаны)"},
     "en": {"hist": "Placed on own storage objects / on the krai territory (table 8.1)", "modern": "Placement: storage / burial (2-TP)",
            "reason": "Different breakdowns (own objects and territory vs storage and burial); in 2022 the krai's reported storage dropped sharply and burial rose (reasons not given)"}},
    {"indicator": "tko", "status": "not_comparable",
     "ru": {"hist": "ТКО образовано по МО (табл. 3.2, среднее 2013–2015): 747,0 тыс. т (32 строки)", "modern": "Передача ТКО региональному оператору (2-ТП, раздел 1): 0,12–0,36 млн т",
            "reason": "Разные показатели: образование ТКО против передачи ТКО отчитывающимися организациями регоператору; раздел 2 (ТКО регоператоров) не входил в одобренные файлы"},
     "en": {"hist": "ТКО (municipal solid waste) generated by municipality (table 3.2, average 2013–2015): 747.0 kt (32 rows)",
            "modern": "ТКО transferred to the regional operator (2-TP, section 1): 0.12–0.36 Mt",
            "reason": "Different indicators: generation of ТКО vs transfer of ТКО by reporting organisations to the regional operator; section 2 (regional operators) was not among the approved files"}},
    {"indicator": "hazard", "status": "absent",
     "ru": {"hist": "Классы опасности и коды ФККО (табл. 4.1, 2017)", "modern": "Нет в файлах «по субъектам»", "reason": "Разрез по ФККО есть только в общероссийских файлах «по видам отходов ФККО» (не загружались)"},
     "en": {"hist": "Hazard classes and ФККО codes (table 4.1, 2017)", "modern": "Not in the «by subjects» files", "reason": "The ФККО breakdown exists only in the national «by waste types» files (not downloaded)"}},
    {"indicator": "territory", "status": "not_comparable",
     "ru": {"hist": "34 МО (2015) для ТКО; край — для баланса", "modern": "Край целиком", "reason": "Нет муниципального разреза; реформа МСУ 2019–2025 гг."},
     "en": {"hist": "34 municipalities (2015) for ТКО; the krai for the balance", "modern": "The krai as a whole", "reason": "No municipal breakdown; local-government reform 2019–2025"}},
]


def build(log=print):
    OUT.mkdir(parents=True, exist_ok=True)
    hist = {"tko": tko_by_mo(), "forecast": forecast(), "balance": balance(), "hazard": hazard(), "dumps": dumps(),
            "licensees": licensees(), "fkko": fkko(), "norms": norms()}
    mod = modern()
    files = [{"file": "waste/" + S.PDF.name, "sha256": sha(S.PDF), "role": "official: territorial scheme 2019"}] + \
        [{"file": "waste/" + n, "sha256": sha(SRC / n), "role": "team 2019 (official columns only, see provenance)"} for n in TEAM_FILES_USED]
    meta = {"title": {"ru": "Отходы Приморья: исторические данные и современная статистика", "en": "Waste in Primorsky Krai: Historical Data and Recent Statistics"},
            "scheme": S.DOC, "files": files, "never_read": NEVER_READ,
            "rpn": json.loads(rpn.LOCK.read_text(encoding="utf-8")), "comparability": COMPARABILITY,
            "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    man = {}
    for name, obj in (("meta.json", meta), ("historical.json", hist), ("modern.json", mod)):
        write_json(OUT / name, obj, decimals=6)
        man[name] = {"bytes": (OUT / name).stat().st_size, "sha256": sha(OUT / name)}
    (OUT / "manifest.json").write_text(json.dumps({"built": meta["built"], "files": man}, indent=1), encoding="utf-8")
    log(f"[waste] tko {hist['tko']['sum_verified']}, dumps {hist['dumps']['summary']['n']}, hazard rows {hist['hazard']['n_rows']}, "
        f"rpn years {[y['year'] for y in mod['years'] if y['status'] == 'ok']}")
    return meta, hist, mod


if __name__ == "__main__":
    build()
