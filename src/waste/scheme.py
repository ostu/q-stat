"""Extraction of the official tables of the 2019 territorial waste scheme of Primorsky Krai (read-only).

Source: «Территориальная схема обращения с отходами, в том числе с ТКО, в Приморском крае», appendix to the order of
the Department of Natural Resources and Environmental Protection of Primorsky Krai of 25.02.2019 No. 37-01-09/38,
PDF «waste/Территориальная схема по обращению с отходами  2019для публикации.pdf» (SHA-256 pinned below).

Every table function returns rows plus provenance (table number, pages, period, units). Values are parsed from the
PDF text layer (src.waste.pdf); the checks in `verify()` reconcile them with totals printed in the same tables and with
the 2019 hackathon CSV files where those were copied from the scheme.
"""
from __future__ import annotations

import csv
import hashlib
import re
from functools import lru_cache
from pathlib import Path

from src.waste.pdf import pages_text

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "waste"
PDF = SRC / "Территориальная схема по обращению с отходами  2019для публикации.pdf"
PDF_SHA256 = None            # filled by build (recorded in meta); checked in tests against the committed lock
DOC = {"title": "Территориальная схема обращения с отходами, в том числе с ТКО, в Приморском крае",
       "approved": "2019-02-25", "act": "приказ департамента природных ресурсов и охраны окружающей среды Приморского края № 37-01-09/38"}
NUM = r"\d{1,3}(?: \d{3})*,\d+"


def flat(s: str) -> str:
    s = s.replace("en-US", " ").replace("enJrp", " ")
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(\d)\s*,\s*(\d)", r"\1,\2", s)                    # «2 , 8005» → «2,8005»
    return s.strip()


def to_f(s: str) -> float:
    return float(s.replace(" ", "").replace(",", "."))


@lru_cache(maxsize=1)
def pages() -> dict:
    return {k: flat(v) for k, v in pages_text(PDF).items()}


def sha256() -> str:
    return hashlib.sha256(PDF.read_bytes()).hexdigest()


# ------------------------------------------------------------------ Table 3.2: ТКО by municipality, average 2013–2015
def table_3_2():
    """32 rows + the table's own total. Names of the rows on p. 27 are absent from the PDF text layer: they are taken
    from the 2019 team CSV only when BOTH numbers (population and ТКО) of a CSV row match the PDF row exactly."""
    P = pages()
    p26 = P[26][P[26].index("Таблица 3.2"):].split("тыс.т/год", 1)[1]
    p27 = P[27][P[27].index("тыс.т/год.") + len("тыс.т/год."):]
    named = [(re.sub(r"\s+", " ", n).strip(), int(a), to_f(b)) for n, a, b in re.findall(r"([А-ЯЁ][^\d]*?)\s(\d{4,6})\s(\d+,\d)", p26)]
    pairs = re.findall(r"(\d{4,7})\s(\d+,\d)(\*?)", p27)
    total = next(((int(a), to_f(b)) for a, b, star in pairs if star or int(a) > 1_000_000), None)
    unnamed = [(None, int(a), to_f(b)) for a, b, star in pairs if not star and int(a) < 1_000_000]
    with (SRC / "EstimatedLocalWaste.csv").open(encoding="utf-8", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    by_val = {}
    for c in csv_rows:
        by_val.setdefault((int(c["pop2015"]), to_f(c["waste2015"])), []).append(c["LocalityName"])
    rows = []
    for i, (name, pop, w) in enumerate(named + unnamed):
        cands = by_val.get((pop, w), [])
        rows.append({"n": i + 1, "mo": name or (cands[0] if len(cands) == 1 else None),
                     "mo_source": "pdf" if name else ("csv_both_numbers_match" if len(cands) == 1 else "unresolved"),
                     "pop_2015_01_01": pop, "tko_kt_per_year": w, "in_csv": bool(cands)})
    matched = {(r["pop_2015_01_01"], r["tko_kt_per_year"]) for r in rows}
    csv_only = [{"mo": c["LocalityName"], "pop": int(c["pop2015"]), "tko": to_f(c["waste2015"])}
                for c in csv_rows if (int(c["pop2015"]), to_f(c["waste2015"])) not in matched]
    return rows, {"table": "3.2", "pages": [26, 27], "period": "среднее 2013–2015",
                  "units": {"tko": "тыс. т/год", "population": "чел. на 01.01.2015"},
                  "table_total": {"pop_2015_01_01": total[0], "tko_kt_per_year": total[1], "footnote_mark": True} if total else None,
                  "csv_rows_not_in_table": csv_only,
                  "note": "Названия МО на с. 27 в текстовом слое PDF отсутствуют; они взяты из файла команды 2019 г. только при "
                          "точном совпадении обоих чисел строки."}


# ------------------------------------------------------------------ Table 4.1: waste by hazard class and ФККО code, 2017
CLASS = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def _line_marker(n: int) -> str:
    return f"{n // 1000} {n % 1000:03d}" if n >= 1000 else str(n)


def table_4_1():
    """Sequential parse by printed line numbers («1 316» for 1316): the text between line n and line n+1 is one row.
    Class rows («N класс …») carry the class totals; other rows carry an 11-digit ФККО code and two values."""
    P = pages()
    body = " ".join(P[p] for p in range(54, 146))
    body = re.sub(r"\s*\d{1,3}\s*№ строки Наименование видов отходов.*?Образование отходов за 2017 год, т\s*", " ", body)
    body = body[body.index(" 1 ВСЕГО") if " 1 ВСЕГО" in body else body.index("1 ВСЕГО"):]
    i42 = body.find("Таблица 4.2")
    body = " " + (body if i42 < 0 else body[:i42]) + " "
    starts, pos, n = [], 0, 1
    while True:
        m = re.compile(rf"(?<=[\s]){re.escape(_line_marker(n))} (?=[^\d\s])").search(body, pos)
        if not m:
            break
        starts.append((n, m.start(), m.end()))
        pos, n = m.end(), n + 1
    rows, classes, total, cur, unparsed = [], {}, None, None, []
    for i, (line, s0, s1) in enumerate(starts):
        seg = body[s1:starts[i + 1][1] if i + 1 < len(starts) else len(body)].strip()
        vals = re.findall(NUM, seg)
        if seg.startswith("ВСЕГО"):
            total = {"stock_start": to_f(vals[0]), "generated": to_f(vals[1])}
            continue
        mc = re.match(r"(I|II|III|IV|V) класс", seg)
        if mc:
            cur = CLASS[mc.group(1)]
            classes[cur] = {"line": line, "stock_start": to_f(vals[0]), "generated": to_f(vals[1])}
            continue
        m = re.match(rf"(.+?) (\d{{13}}|\d{{11}}|Не указан) ({NUM}) ({NUM})(.*)$", seg)   # 11-digit ФККО-2017 or 13-digit ФККО-2002 code; name may continue after a page break
        if not m:
            unparsed.append(line)
            continue
        rows.append({"line": line, "name": (m.group(1) + " " + m.group(5)).strip(), "fkko": None if m.group(2) == "Не указан" else m.group(2), "hazard_class": cur,
                     "stock_start": to_f(m.group(3)), "generated": to_f(m.group(4))})
    return {"total": total, "classes": classes, "rows": rows, "unparsed_lines": unparsed, "last_line": starts[-1][0] if starts else None}, \
        {"table": "4.1", "pages": [54, 145], "period": "2017 (наличие — на начало 2017 г., образование — за 2017 г.)", "units": "т",
         "scope": "все отходы края, по классам опасности и кодам ФККО"}


# ------------------------------------------------------------------ Table 8.1: balance 2015–2017 (million t)
BAL_FIELDS = ["stock_start", "generated", "processed", "utilised", "received_total", "received_import", "neutralised",
              "placed_own_storage", "placed_on_territory", "transferred_total", "transferred_export", "stock_end"]


def table_8_1():
    P = pages()
    t = P[295][P[295].index("Таблица 8.1"):P[295].index("Таблица 8.2")]
    t = re.sub(r"(\d,\d\d) (\d)(?![,\d])", r"\1\2", t)                       # «0,00 6» → «0,006» (split digits in the text layer)
    rows, pos = [], t.index("на конец года")
    for y in ("2015", "2016", "2017"):
        pos = t.index(f" {y} ", pos)
        seg = t[pos + 6:]
        pos += 6
        vals = re.findall(r"-|\d+,\d+", seg)[:12]
        rows.append({"year": int(y), **{k: (None if v == "-" else to_f(v)) for k, v in zip(BAL_FIELDS, vals)}})
    return rows, {"table": "8.1", "pages": [295], "period": "2015–2017", "units": "млн т", "scope": "все отходы (все классы опасности)",
                  "fields": BAL_FIELDS,
                  "note": "Порядок столбцов по заголовку таблицы: остаток на начало; образовано; обработано; использовано (утилизировано); "
                          "поступило (всего, в т.ч. по импорту); обезврежено; размещено на собственных объектах хранения; размещено на "
                          "территории края; передано другим организациям (всего, в т.ч. по экспорту); остаток на конец."}


# ------------------------------------------------------------------ Table 4.5: normative forecast of ТКО (t/yr)
def table_4_5():
    P = pages()
    t = P[160][P[160].index("Таблица 4.5"):] + " " + P[161]
    years = [int(y) for y in re.findall(r"\b(20[12]\d)\b", t[:400])][:10]
    rows = []
    for m in re.finditer(rf"([А-ЯЁ][А-Яа-яЁё\- .]+?) ((?:{NUM} ?){{10}})", t):
        vals = re.findall(NUM, m.group(2))
        if len(vals) == 10:
            rows.append({"area": m.group(1).strip(), **{str(y): to_f(v) for y, v in zip(years, vals)}})
    return rows, {"table": "4.5", "pages": [160, 161], "period": "прогноз 2018–2027", "units": "т/год",
                  "note": "Расчёт по нормативам накопления (приказ от 14.12.2017 № 365); прогноз, не наблюдение."}


# ------------------------------------------------------------------ Table 6.3: largest dumps and mothballed objects (ha)
HEADING = re.compile(r"\s((?:Городской округ|Город ской округ)[^\d,;:()]*?|[А-ЯЁ][А-Яа-яЁё\- ]+?(?:городск ?ой округ|муниципальн ?ый район|муниципальн ?ый округ))\s*$")


def table_6_3():
    """Rows 1…127 found sequentially by their printed numbers («1 1» = 11). Municipality headings sit between rows; the
    area (ha) is the last number of a row. The table footer gives the official composition."""
    P = pages()
    t = " ".join(P[p] for p in range(185, 192))
    t = t[t.index("Таблица 6.3"):]
    t = re.sub(r"\s*\d{3}\s*№ п/п Наименование объекта Местонахождение объекта \(адресная привязка объекта, кадастровый номер участка, при наличии\) Площадь объекта, га", " ", t)
    footer = re.search(r"Итого: ([^.]*?свалок ТКО[^.]*?хвостохранилищ)", t)
    t = t[:t.index("Итого:")] if "Итого:" in t else t
    head_end = t.index("Площадь объекта, га") + len("Площадь объекта, га")
    starts, pos, n = [], head_end, 1
    while True:
        m = re.compile(r"(?<![,:]) " + r"\s?".join(str(n)) + r" (?=[А-ЯЁа-яё])").search(t, pos)
        if not m:
            break
        starts.append((m.start(), m.end()))
        pos, n = m.end(), n + 1
    mo = t[head_end:starts[0][0]].strip() if starts else None
    rows = []
    for i, (s0, s1) in enumerate(starts):
        seg = t[s1:starts[i + 1][0] if i + 1 < len(starts) else len(t)].strip()
        h = HEADING.search(" " + seg)
        nxt = None
        if h:
            nxt = re.sub(r"\s+", " ", h.group(1)).replace("муниципальн ый", "муниципальный").replace("городск ой", "городской").strip()
            seg = seg[:len(seg) - len(h.group(0)) + 1].strip()
        two = re.search(r"(\d+,\d+) (\d+)\s*$", seg)                  # «11,2 27»: a stray integer after the area (row 115)
        area = two if two else re.search(r"(\d+(?:,\d+)?)\s*$", seg)
        name = re.match(r"(.+?(?:Свалка|свалка|Хвостохранилище|хвостохранилище|Золоотвал|золоотвал|Шламонакопитель)[^,]*?)(?:\s[гпсоб]\.|\s[А-ЯЁ]|$)", seg)
        rows.append({"n": i + 1, "mo": re.sub(r"\b([А-ЯЁ]) ([а-яё])", r"\1\2", mo) if mo else mo, "text": seg,
                     "area_ha": to_f(area.group(1)) if area else None, "area_note": "ambiguous_trailing_number" if two else None,
                     "kind": "хвостохранилище" if re.search(r"(?i)хвостохран", seg) else "золоотвал" if re.search(r"(?i)золоотвал", seg)
                     else "свалка ТКО" if re.search(r"(?i)с\s?в\s?а\s?л\s?к", seg) else "иное"})
        if nxt:
            mo = nxt
    return rows, {"table": "6.3", "pages": [185, 191], "period": "состояние на 2019", "units": "га",
                  "scope": "реестр наиболее крупных мест накопления ТКО (свалки) и выведенных из эксплуатации объектов",
                  "footer": footer.group(1) if footer else None}
