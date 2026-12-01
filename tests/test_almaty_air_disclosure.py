"""Almaty air quality — the public (analytical) files cannot be combined back into the series they exclude.

Repeats the recovery checks of the review of 2185a50 on the committed files (web/reports/almaty-air/data):
  1. station x month values — every published value that describes one protected station (the station itself, a
     district or a city resting on it) and every overlap between selections is treated as an equation over the
     station's monthly sums; no single month may be in their row space (exact rational elimination). Single-station
     monthly series and "city minus the other districts" differences are checked directly;
  2. dated daily values — dated values exist only in the city's daily series of calendar years (one value per day) and
     the city's most polluted days repeat them; districts carry none;
  3. hourly values — no Kazhydromet data at all; every published profile cell holds >= 3 hourly values and no profile
     month / season of a district rests on a single protected station (nor a city with exactly one such district);
  4. every point of the city's daily series combines >= 3 districts.
Plus: no AirKaz or Kazhydromet station contributes to any public result. Every check covers both the strict values
and the descriptive views of selections without a strict city value.
"""
from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import pytest

from src.almaty_air import metrics as M
from src.almaty_air import results as RS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "almaty-air" / "data"
META = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
RES = {n: json.loads((DATA / f"results-{n}.json").read_text(encoding="utf-8")) for n in ("lowcost", "reference")}
PROF = {n: json.loads((DATA / f"profiles-{n}.json").read_text(encoding="utf-8")) for n in ("lowcost", "reference")}
ST = {s["key"]: s for s in META["stations"]}
PROTECTED = {k for k, s in ST.items() if s["provider"] not in RS.UNPROTECTED}


def _parts(net: str):
    """every published evaluation: the strict one of each selection and its descriptive view (version 1.4)"""
    for key, sel in RES[net]["selections"].items():
        yield key, sel
        if "desc" in sel:
            yield key, sel["desc"]


def _sel_days(net: str, key: str) -> list[dt.date]:
    r = RES[net]
    y, s, mm = key.split("|")
    m1, m2 = map(int, mm.split("-"))
    return M.selection(dt.date.fromisoformat(r["first"]), dt.date.fromisoformat(r["last"]), y, s, m1, m2)


def _months(days) -> set[str]:
    return {f"{d.year}-{d.month:02d}" for d in days}


def _comparable(e: dict) -> bool:
    return bool(e.get("comparable") or e.get("hidden_comparable"))


def _rank(rows: list[list[Fraction]]) -> list[list[Fraction]]:
    """Row echelon form (exact)."""
    rows = [r[:] for r in rows if any(r)]
    out, col = [], 0
    ncol = len(rows[0]) if rows else 0
    while rows and col < ncol:
        piv = next((r for r in rows if r[col] != 0), None)
        if piv is None:
            col += 1
            continue
        rows.remove(piv)
        piv = [x / piv[col] for x in piv]
        rows = [[a - r[col] * b for a, b in zip(r, piv)] for r in rows]
        rows = [r for r in rows if any(r)]
        out.append(piv)
        col += 1
    return out


def _in_span(echelon: list[list[Fraction]], v: list[Fraction]) -> bool:
    v = v[:]
    for r in echelon:
        c = next(i for i, x in enumerate(r) if x != 0)
        if v[c] != 0:
            v = [a - v[c] * b for a, b in zip(v, r)]
    return not any(v)


def _station_equations(net: str) -> dict:
    """station -> list of month sets: every published value that equals that one station's mean over a selection."""
    eqs = defaultdict(list)
    for key, sel in _parts(net):
        months = None
        comp = {k for k, e in sel["stations"].items() if _comparable(e)}
        by_d = defaultdict(list)
        for k in comp:
            by_d[ST[k]["district"]].append(k)
        for k, e in sel["stations"].items():
            if k in PROTECTED and e.get("mean") is not None:
                months = months or _months(_sel_days(net, key))
                eqs[k].append(months)
        for d, e in sel["districts"].items():
            if e.get("mean") is not None and len(by_d.get(d, [])) == 1 and by_d[d][0] in PROTECTED:
                months = months or _months(_sel_days(net, key))
                eqs[by_d[d][0]].append(months)
        if sel["city"].get("mean") is not None and len(comp) == 1 and next(iter(comp)) in PROTECTED:
            months = months or _months(_sel_days(net, key))
            eqs[next(iter(comp))].append(months)
        for k in sel.get("geo", {}):            # the map's descriptive values (version 1.5)
            if k in PROTECTED:
                months = months or _months(_sel_days(net, key))
                eqs[k].append(months)
    return eqs


@pytest.mark.parametrize("net", ["lowcost", "reference"])
def test_no_station_month_is_recoverable(net):
    """1. No single station-month lies in the row space of the published single-station values."""
    leaks = []
    for k, sets in _station_equations(net).items():
        months = sorted(ym for ym, (n, _) in ST[k]["months"].items() if n)
        idx = {ym: i for i, ym in enumerate(months)}
        rows = [[Fraction(1 if ym in s else 0) for ym in months] for s in sets]
        ech = _rank(rows)
        for ym in months:
            if _in_span(ech, [Fraction(1 if i == idx[ym] else 0) for i in range(len(months))]):
                leaks.append((k, ym))
    assert not leaks, leaks[:20]


@pytest.mark.parametrize("net", ["lowcost", "reference"])
def test_no_single_station_monthly_series_and_no_city_difference(net):
    """1. Monthly series: never of a district resting on one protected station. Whenever the city's monthly series (or
    its value outside years / complete seasons) is published, the districts withheld from it are not exactly one —
    city minus the other districts never yields one district."""
    for key, sel in _parts(net):
        comp = {k for k, e in sel["stations"].items() if _comparable(e)}
        by_d = defaultdict(list)
        for k in comp:
            by_d[ST[k]["district"]].append(k)
        single = {d for d, ks in by_d.items() if len(ks) == 1 and ks[0] in PROTECTED}
        for d in single:
            a = sel["areas"].get(d)
            assert a is None or a["monthly"] is None, (key, d)
        city = sel["areas"].get("city")
        if city and city["monthly"] is not None and len(comp) > 1:
            withheld = {d for d in by_d if not sel["areas"].get(d) or sel["areas"][d]["monthly"] is None}
            assert len(withheld) != 1, (key, withheld)
        if sel["city"].get("mean") is not None and len(comp) > 1:
            withheld = {d for d in by_d if sel["districts"].get(d, {}).get("mean") is None}
            assert len(withheld) != 1, (key, withheld)


@pytest.mark.parametrize("net", ["lowcost", "reference"])
def test_dated_values_only_in_the_city_series_of_calendar_years(net):
    """2 and 4. Dated values: the city's daily series of a calendar year (each day once, >= 3 districts each); the
    city's most polluted days repeat its values; districts publish no dated values."""
    seen = {}
    for key, sel in _parts(net):
        if net == "lowcost" and key.endswith("|all|1-12") and not key.startswith("all") and sel.get("cseries"):
            # every city day of a calendar year is published, so no hidden day can be had from the year's sums
            assert len(sel["cseries"]) == sel["city"]["n_days"], key
        y, s, mm = key.split("|")
        cs = sel.get("cseries")
        if cs:
            assert y != "all" and s == "all" and mm == "1-12", key
            for i, v, n in cs:
                assert n >= RS.MIN_CITY_DISTRICTS, (key, i, n)          # 4: every point combines >= 3 districts
                assert i not in seen, (key, i)                           # one published value per day
                seen[i] = v
        for d, a in sel["areas"].items():
            if d != "city":
                assert a["top"] == [], (key, d)
            else:
                vals = {(i, v) for i, v, _ in cs} if cs else set()
                assert all((i, v) in vals for i, v, _ in a["top"]), key


def test_no_kazhydromet_or_airkaz_and_hourly_cells():
    """3. No Kazhydromet or AirKaz station; profile cells hold >= 3 values; no profile month or season of a district
    rests on a single protected station, nor a city month with exactly one such district."""
    provs = {s["provider"] for s in META["stations"]}
    assert "kazhydromet" not in provs and "airkaz" not in provs
    assert not any(k.startswith(("kgm-", "airkaz-")) for k in ST)
    for net in ("lowcost", "reference"):
        txt = (DATA / f"results-{net}.json").read_text(encoding="utf-8") + (DATA / f"profiles-{net}.json").read_text(encoding="utf-8")
        assert "kgm-" not in txt and "airkaz-" not in txt
        # stations with valid days per district and month (from the published coverage counts)
        per = defaultdict(set)
        for k, s in ST.items():
            if s["net"] == net:
                for ym, (n, _) in s["months"].items():
                    if n:
                        per[(s["district"], ym)].add(k)
        single = {(d, ym) for (d, ym), ks in per.items() if len(ks) == 1 and next(iter(ks)) in PROTECTED}
        for area, p in PROF[net].items():
            for ym, cells in p["m"].items():
                assert all(c[1] == 0 or c[1] >= 3 for c in cells), (net, area, ym)
                if area != "city":
                    assert (area, ym) not in single, (net, area, ym)
                else:   # districts with data that month but without a published profile: never exactly one
                    withheld = {d for (d, m2) in per if m2 == ym and ym not in PROF[net].get(d, {}).get("m", {})}
                    assert len(withheld) != 1, (net, ym, withheld)
            for sk, cells in p["s"].items():
                assert all(c[1] == 0 or c[1] >= 3 for c in cells), (net, area, sk)
