"""Parser of the МВД open-data set 3.1 (annual versions) → official region × year aggregates."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

IND = {
    "Количество ДТП с пострадавшими": "crashes",
    "Количество лиц, погибших в результате ДТП": "killed",
    "Количество лиц, получивших ранения в результате совершения ДТП": "injured",
    "Число погибших на 100 пострадавших": "killed_per_100_victims",
    "Смертность населения в ДТП в расчете на 100 тыс. человек населения": "killed_per_100k",
    "Число погибших на 10 тыс. транспортных средств": "killed_per_10k_vehicles",
}


def _decode(b: bytes) -> str:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("unknown encoding")


def _num(s: str):
    s = s.strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    if s in ("", "-", "—"):
        return None
    return float(s)


def parse_file(path: Path, year: int, resolve):
    """Return (rows_by_unit, russia_total, fd_by_unit, header_period).

    rows_by_unit: {unit_id: {indicator: value}}; russia_total: {indicator: value} from the «Всего по России» row.
    Federal district headers («... фед.округ») set the district of the following subjects.
    """
    t = _decode(path.read_bytes())
    first = t.splitlines()[0]
    delim = ";" if first.count(";") > first.count(",") else ","
    rows = list(csv.reader(io.StringIO(t), delimiter=delim))
    period = re.search(r"\(за ([^)]*)\)", rows[0][3]).group(1)
    if str(year) not in period or "декабр" not in period:
        raise ValueError(f"{path.name}: not a full-year version ({period})")
    data, total, fd_by_unit = {}, {}, {}
    current_fd = ""
    for r in rows[2:]:
        if len(r) < 4:
            continue
        subj, ind, val = r[0].strip(), r[2].strip(), r[3]
        key = IND.get(ind)
        if key is None:
            raise ValueError(f"{path.name}: unknown indicator {ind!r}")
        low = subj.lower()
        if "фед" in low and "округ" in low:
            current_fd = re.sub(r"^\d+\.\s*", "", subj).split()[0]
            continue
        if low.startswith("всего"):
            total[key] = _num(val)
            total["_label"] = subj
            continue
        uid = resolve(subj)
        if uid is None:
            continue
        data.setdefault(uid, {})[key] = _num(val)
        if current_fd and not current_fd.startswith("Крымский"):
            fd_by_unit[uid] = current_fd
    return data, total, fd_by_unit, period
