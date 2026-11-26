"""DTP: loader (statuses, errors, resume), card parsing/dedup, reference, МВД aggregates, rates, reconciliation,
disclosure control and the absence of personal data in browser artefacts."""
import csv
import gzip
import json
import random
import re
from pathlib import Path

import pytest

from src.dtp import cards as C
from src.dtp import load_cards as L
from src.dtp import privacy as P

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "dtp" / "data"
GEO = ROOT / "web" / "assets" / "geo" / "ru-regions-ne10m.json"
REF = ROOT / "src" / "common" / "reference" / "regions_ru_v2026-11.csv"
K = P.K


@pytest.fixture(scope="module")
def pub():
    return {n: json.loads((DATA / f"{n}.json").read_text(encoding="utf-8"))
            for n in ("meta", "official", "national", "regional", "grid", "quality", "manifest")}


# ------------------------------------------------------------------ synthetic API responses
def card(no, pog=0, ran=1, date="05.07.2015", time="14:30", parts=None):
    parts = parts if parts is not None else [{"kt_uch": "Водитель", "s_t": "Раненый, находящийся (находившийся) на амбулаторном лечении",
                                              "npdd": ["Нет нарушений"]}] * ran
    return {"empt_number": no, "date_dtp": date, "time": time, "dtpv": "Столкновение", "pog": pog, "ran": ran,
            "k_ts": 1, "k_uch": len(parts), "coord_w": "55.75", "coord_l": "37.61", "k_ul": "", "dor_z": "",
            "dor_usl": {}, "ts_info": [], "uch_info": parts}


def region(reg, cards_, countcard=None, pog_v=None, ran_v=None):
    return {"reg_code": reg, "pok_list": [{"result": [{
        "countcard": len(cards_) if countcard is None else countcard,
        "pog_v": sum(c["pog"] for c in cards_) if pog_v is None else pog_v,
        "ran_v": sum(c["ran"] for c in cards_) if ran_v is None else ran_v,
        "dtpcardlist": {"info_dtp": cards_}}]}]}


def response(regs, ym="2015-07"):
    return json.dumps({"results": {"date": L.api_date(ym), "region_list": regs}}).encode()


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "CACHE", tmp_path)
    monkeypatch.setattr(L, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(L, "LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(L, "BACKOFF", [0, 0, 0, 0])
    monkeypatch.setattr(L, "MIN_INTERVAL", 0)
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    return tmp_path


def fake_http(monkeypatch, replies):
    calls = []

    def http_get(url):
        calls.append(url)
        r = replies.pop(0) if replies else (404, b"", "")
        return r
    monkeypatch.setattr(L, "http_get", http_get)
    return calls


# ------------------------------------------------------------------ loader
def test_validate_statuses():
    ok = response([region("1145", [card("1"), card("2", pog=1, ran=0, parts=[{"kt_uch": "Пешеход", "s_t": "Скончался на месте ДТП"}])])])
    assert L.validate(ok, "1145", "2015-07")[0] == "ok"
    assert L.validate(response([region("1145", [])]), "1145", "2015-07")[0] == "empty_confirmed"
    assert L.validate(response([region("1145", [card("1")], countcard=5)]), "1145", "2015-07")[0] == "incomplete"
    assert L.validate(response([region("1145", [card("1")], ran_v=7)]), "1145", "2015-07")[0] == "incomplete"
    assert L.validate(response([region("1146", [card("1")])]), "1145", "2015-07")[0] == "invalid"        # wrong region
    assert L.validate(response([region("1145", [card("1")])], "2015-08"), "1145", "2015-07")[0] == "invalid"  # wrong month
    assert L.validate(b"<html>error</html>", "1145", "2015-07")[0] == "invalid"
    assert L.validate(b"{not json", "1145", "2015-07")[0] == "invalid"
    assert L.validate(b'{"results": {}}', "1145", "2015-07")[0] == "invalid"
    with pytest.raises(L.AccessDenied):
        L.validate(b"<html>captcha required</html>", "1145", "2015-07")


def test_random_404_is_unconfirmed_not_empty(sandbox, monkeypatch):
    calls = fake_http(monkeypatch, [(404, b"", "")] * L.MAX_ATTEMPTS)
    rec = L.load_cell("1145", "2015-07", {})
    assert rec["status"] == "unconfirmed" and rec["status"] not in L.FINAL
    assert len(calls) == L.MAX_ATTEMPTS                       # bounded retries
    assert not (sandbox / "1145" / "2015-07.json.gz").exists()   # nothing cached as «zero accidents»


def test_404_then_success_is_cached_with_checksum(sandbox, monkeypatch):
    body = response([region("1145", [card("1"), card("2")])])
    fake_http(monkeypatch, [(404, b"", ""), (None, b"timeout", ""), (200, body, "application/json")])
    rec = L.load_cell("1145", "2015-07", {})
    assert rec["status"] == "ok" and rec["n_cards"] == 2 and rec["attempts"] == 3
    path = sandbox / "1145" / "2015-07.json.gz"
    import hashlib
    assert hashlib.sha256(gzip.open(path).read()).hexdigest() == rec["sha256"]
    assert [c.card_id for c in C.iter_cell(path, "1145", "2015-07")] == ["1", "2"]


def test_access_denied_stops_without_retry(sandbox, monkeypatch):
    calls = fake_http(monkeypatch, [(429, b"", "")])
    with pytest.raises(L.AccessDenied):
        L.load_cell("1145", "2015-07", {})
    assert len(calls) == 1


def test_incomplete_response_is_retried_and_not_final(sandbox, monkeypatch):
    bad = response([region("1145", [card("1")], countcard=3)])
    fake_http(monkeypatch, [(200, bad, "")] * L.MAX_ATTEMPTS)
    assert L.load_cell("1145", "2015-07", {})["status"] == "incomplete"


def test_group_request_validates_each_region(sandbox, monkeypatch):
    body = response([region("1145", [card("1")]), region("1146", [card("9")], countcard=2)])   # 1147 missing
    fake_http(monkeypatch, [(200, body, "")])
    out = L.load_group(["1145", "1146", "1147"], "2015-07", {})
    assert out["1145|2015-07"]["status"] == "ok"
    assert out["1146|2015-07"]["status"] == "incomplete"
    assert out["1147|2015-07"]["status"] == "incomplete"
    # the region subtree is cached and parsed like a full response
    assert [c.card_id for c in C.iter_cell(sandbox / "1145" / "2015-07.json.gz", "1145", "2015-07")] == ["1"]


def test_resume_skips_verified_cells_and_survives_interruption(sandbox, monkeypatch):
    regions, ms = ["1145", "1146"], ["2015-07", "2015-08"]
    L.save_state({"1145|2015-07": {"status": "ok"}, "1146|2015-07": {"status": "empty_confirmed"},
                  "1145|2015-08": {"status": "unconfirmed"}})
    seen = []

    def load_group(regs, m, state):
        seen.append((tuple(regs), m))
        if len(seen) == 1:
            raise L.AccessDenied("stop")
        return {f"{r}|{m}": {"status": "ok"} for r in regs}
    monkeypatch.setattr(L, "load_group", load_group)
    monkeypatch.setattr(L, "status_report", lambda *a: None)
    assert L.run_grouped(regions, ms) == 2                      # interrupted, state kept
    assert L.load_state()["1145|2015-08"]["status"] == "unconfirmed"
    assert L.run_grouped(regions, ms) == 0                      # same command resumes
    assert seen[0] == (("1145", "1146"), "2015-08") and seen[1] == (("1145", "1146"), "2015-08")
    assert all(m == "2015-08" for _, m in seen)                 # verified month never requested again
    assert all(v["status"] in L.FINAL for v in L.load_state().values())


def test_months_and_api_date():
    ms = list(L.months(*L.PERIOD))
    assert len(ms) == 132 and ms[0] == "2015-01" and ms[-1] == "2025-12"
    assert L.api_date("2015-07") == "7.2015"
    assert L.BASE.startswith("http://")    # documented: no HTTPS on the source


# ------------------------------------------------------------------ card parsing, dedup
def test_card_parsing_and_dedup_key(tmp_path):
    parts = [{"kt_uch": "Водитель", "s_t": "Скончался на месте ДТП", "npdd": ["Превышение установленной скорости движения"]},
             {"kt_uch": "Пассажир", "s_t": "Раненый, находящийся (находившийся) на стационарном лечении", "npdd": []}]
    body = response([region("1145", [card("7", pog=1, ran=1, parts=parts), card("7", pog=1, ran=1, parts=parts),
                                     card("", time="99:00", date="31.07.2015")])])
    p = tmp_path / "c.json.gz"
    p.write_bytes(gzip.compress(body))
    cs = list(C.iter_cell(p, "1145", "2015-07"))
    assert cs[0].roles == (("driver", "killed"), ("passenger", "injured"))
    assert cs[0].violations == (("driver", "Превышение установленной скорости движения"),)
    assert cs[2].hour is None and cs[0].hour == 14 and cs[0].coord_ok
    keys = [C.card_key("1145", c) for c in cs]
    assert keys[0] == keys[1] != keys[2]                               # only identical content is a duplicate
    assert C.card_key("1145", cs[0]) != C.card_key("1146", cs[0])
    # the source reuses card numbers (from 2021): same number, different crash → NOT a duplicate
    reuse = response([region("1145", [card("7", date="05.07.2015"), card("7", date="05.07.2016")])])
    p2 = tmp_path / "r.json.gz"
    p2.write_bytes(gzip.compress(reuse))
    a, b = list(C.iter_cell(p2, "1145", "2015-07"))
    assert a.card_id == b.card_id and C.card_key("1145", a) != C.card_key("1145", b)
    assert not C.valid_coord(0, 0) and not C.valid_coord(None, 37) and C.valid_coord(64.7, -177.5)


def test_outcome_wordings_including_2021_change():
    assert C.outcome("Скончался на месте ДТП по прибытию скорой медицинской помощи") == "killed"
    assert C.outcome("Раненый, находящийся (находившийся) на стационарном лечении") == "injured"
    assert C.outcome("Получил телесные повреждения с показанием к лечению в медицинских организациях "
                     "(кроме разовой медицинской помощи)") == "injured"            # wording used from 2021
    assert C.outcome("Получил телесные повреждения с показанием к лечению в медицинских организациях, "
                     "фактически лечение не проходил, к категории раненый не относится") == "minor"
    assert C.outcome("Получил травмы с оказанием разовой медицинской помощи, к категории раненый не относится") == "minor"
    assert C.outcome("Не пострадал") == "unharmed" and C.outcome("") == "unknown"


# ------------------------------------------------------------------ disclosure control
def random_matrix(rng, r=8, c=12):
    return {i: {j: rng.choice([0, 0, 1, 3, 7, 9, 12, 40, 200]) for j in range(c)} for i in range(r)}


def test_protect_matrix_rules_hold_on_random_tables():
    rng = random.Random(7)
    for _ in range(300):
        m = random_matrix(rng, rng.randint(1, 9), rng.randint(2, 14))
        out, p, s = P.protect_matrix(m)
        assert P.check_matrix(m, out) == [], (m, out)


def test_protect_matrix_example():
    m = {"a": {1: 50, 2: 3, 3: 40}, "b": {1: 60, 2: 70, 3: 80}}
    out, p, s = P.protect_matrix(m)
    assert out["a"][2] is None and p == 1 and s >= 2          # the single small cell drags others with it
    assert P.check_matrix(m, out) == []


def test_protect_grid_rules():
    rng = random.Random(3)
    years = list(range(2015, 2026))
    cells = {}
    for i in range(400):
        ys = [rng.choice([0, 1, 4, 11, 30]) for _ in years]
        cells[i] = {"n": sum(ys), "fatal": rng.choice([0, 1, 2, 12]), "years": ys, "region": f"R{i % 7}"}
    out, stats = P.protect_grid(cells, years)
    for reg in {c["region"] for c in cells.values()}:
        ids = [i for i, c in cells.items() if c["region"] == reg]
        hid = [cells[i]["n"] for i in ids if out[i]["n"] is None and cells[i]["n"] > 0]
        vis = [i for i in ids if out[i]["n"] is not None and cells[i]["n"] > 0]
        assert not hid or not vis or (len(hid) >= 2 and sum(hid) >= K)
        for yi in range(len(years)):
            hy = [cells[i]["years"][yi] for i in ids if out[i]["years"] is None and cells[i]["years"][yi] > 0]
            vy = [i for i in ids if out[i]["years"] is not None and cells[i]["years"][yi] > 0]
            assert not hy or not vy or (len(hy) >= 2 and sum(hy) >= K)
    for i, o in out.items():
        assert o["n"] is None or o["n"] >= K
        assert o["fatal"] is None or o["fatal"] >= K
        assert o["years"] is None or all(v >= K for v in o["years"])


def test_published_tables_respect_threshold(pub):
    def visible_small(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield from visible_small(v, f"{path}/{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                yield from visible_small(v, f"{path}[{i}]")
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool) and 0 < obj < K:
            yield path, obj
    for name in ("national", "regional"):
        bad = list(visible_small(pub[name]))
        assert bad == [], (name, bad[:10])
    for c in pub["grid"]["cells"]:
        i, j, n, fatal, years = c
        assert n is None or n >= K
        assert fatal is None or fatal >= K
        assert years is None or all(v >= K for v in years)
    assert pub["grid"]["cell_km"] >= 5 and pub["meta"]["privacy"]["grid_km"] >= 5
    for uid, ys in pub["quality"]["reconciliation"].items():
        for y, r in ys.items():
            if r["cards"] and not r["cards"].get("lt_k"):
                assert r["cards"]["crashes"] >= K, (uid, y)
    for uid, c in pub["quality"]["coordinates"].items():
        assert c.get("lt_k") or all(v == 0 or v >= K for v in (c["ok"], c["bad"])), uid


def test_regional_profiles_only_whole_period_and_comparable(pub):
    reg = pub["regional"]
    comparable = set(pub["meta"]["comparable_units"]) | {"QS-SIRIUS"}
    for table, rows in reg.items():
        assert set(rows) <= comparable, table
        for uid, row in rows.items():
            assert not any(re.fullmatch(r"20\d\d", str(k)) for k in row), (table, uid)   # no region × year cells


def test_no_personal_data_in_browser_artefacts():
    forbidden_keys = {"empt_number", "coord_w", "coord_l", "lat", "lon", "latitude", "longitude", "address", "street",
                      "house", "n_p", "pol", "v_st", "alco", "marka_ts", "m_ts", "color", "card_id", "uch_info", "ts_info"}
    files = list(DATA.glob("*.json"))
    assert files

    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield str(k)
                yield from keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys(v)
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        assert not (set(keys(d)) & forbidden_keys), (f.name, set(keys(d)) & forbidden_keys)
        txt = f.read_text(encoding="utf-8")
        assert not re.search(r"\b(ул\.|улица|д\.\s*\d|пр-т|проспект)\b", txt), f.name
        # no coordinate-like decimals with ≥4 fractional digits near Russian lat/lon ranges in card-derived files
        if f.name in ("national.json", "regional.json", "grid.json"):
            assert not re.search(r"\b(4\d|5\d|6\d|7\d)\.\d{4,}\b", txt), f.name


def test_raw_cards_not_tracked_by_git():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/" in gi or "/data" in gi
    assert str(L.CACHE).replace("\\", "/").split("/q-stat/")[-1].startswith("data/raw/")


# ------------------------------------------------------------------ reference, geography
def read_ref():
    with open(REF, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_reference_consistency(pub):
    ref = read_ref()
    ids = [r["unit_id"] for r in ref]
    assert len(ids) == len(set(ids))
    codes = [r["gibdd_code"] for r in ref if r["gibdd_code"]]
    assert len(codes) == len(set(codes)) == 90
    comp = [r for r in ref if r["comparable"] == "1"]
    assert len(comp) == 85
    sirius = next(r for r in ref if r["unit_id"] == "QS-SIRIUS")
    assert sirius["comparable"] == "0" and sirius["comparable_unit"] == "RU-KDA"
    for r in ref:
        if r["comparable"] == "0" and r["unit_id"] != "QS-SIRIUS":
            assert r["unit_id"].startswith("SRC-") and not r["ne_iso"]
    assert {r["unit_id"] for r in comp} == set(pub["meta"]["comparable_units"])
    # historical reference files are untouched (they live only in _common_info and are not regenerated)
    assert not any(p.name.startswith("regions_ru") for p in (ROOT / "_common_info").rglob("*")) if (ROOT / "_common_info").exists() else True


def test_geometry_one_unit_per_feature_no_double_counting(pub):
    geo = json.loads(GEO.read_text(encoding="utf-8"))
    units = [f["properties"]["unit"] for f in geo["features"]]
    comp = set(pub["meta"]["comparable_units"])
    assert set(units) == comp                                   # every comparable unit has geometry, nothing else
    names = {f["properties"]["unit"]: f["properties"]["name"] for f in geo["features"]}
    ref = {r["unit_id"]: r for r in read_ref()}
    assert ref["RU-MOW"]["name_ru"] == "Москва" and ref["RU-MOS"]["name_ru"] == "Московская область"
    # Moscow city must be the small feature: its bbox is far smaller than the oblast's
    def area(uid):
        xs, ys = [], []
        for f in geo["features"]:
            if f["properties"]["unit"] != uid:
                continue
            polys = [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]
            for poly in polys:
                for x, y in poly[0]:
                    xs.append(x); ys.append(y)
        return (max(xs) - min(xs)) * (max(ys) - min(ys))
    assert area("RU-MOW") < area("RU-MOS") / 2
    assert names


# ------------------------------------------------------------------ МВД aggregates, rates, reconciliation
def test_mvd_units_sum_to_official_totals(pub):
    off, T = pub["official"], pub["official"]["totals"]
    for y in map(str, range(2014, 2026)):
        for k in ("crashes", "killed", "injured"):
            s_full = sum((v.get(y) or {}).get(k) or 0 for v in off["units"].values())
            s_comp = sum((v.get(y) or {}).get(k) or 0 for v in off["comparable"].values())
            assert s_full == T[y][k] == s_comp, (y, k)


def test_official_totals_pinned_values(pub):
    T = pub["official"]["totals"]
    assert (T["2015"]["crashes"], T["2015"]["killed"], T["2015"]["injured"]) == (184000, 23114, 231197)
    assert (T["2025"]["crashes"], T["2025"]["killed"], T["2025"]["injured"]) == (127994, 13928, 158826)
    assert T["2014"]["killed"] == 26850 and "КФО" in T["2014"]["label"]


def test_implied_denominators_and_rates(pub):
    off = pub["official"]
    for uid, ys in off["units"].items():
        for y, v in ys.items():
            if v.get("pop_implied"):
                assert abs(v["killed"] / v["pop_implied"] * 1e5 - v["killed_per_100k"]) < 1e-3   # JSON keeps 4 decimals
                assert 10_000 < v["pop_implied"] < 15_000_000, (uid, y, v["pop_implied"])
            if v.get("veh_implied") and v.get("pop_implied"):
                assert 120 <= v["veh_implied"] / v["pop_implied"] * 1000 <= 900, (uid, y)
            if "veh_denominator_implausible" in (v.get("flags") or []):
                assert v["killed_per_10k_vehicles"] is None and v["killed_per_10k_vehicles_raw"] is not None
            if v.get("killed_per_100_victims") is not None and v["killed"] + v["injured"] > 0 and v["killed"] >= 20:
                assert abs(v["severity_check"] - v["killed_per_100_victims"]) < 0.1, (uid, y)
    pops = sum(v["2025"]["pop_implied"] for v in off["comparable"].values() if v.get("2025", {}).get("pop_implied"))
    assert 140e6 < pops < 150e6                                  # Russia population (comparable units) ~146M
    anomalies = {(a["unit"], a["year"]) for a in pub["quality"]["mvd_anomalies"]}
    assert ("RU-TYU", "2016") in anomalies and len(anomalies) <= 10       # listed, never silently replaced
    kda = off["comparable"]["RU-KDA"]["2025"]
    assert kda.get("merged_with") == "QS-SIRIUS"
    assert kda["killed"] == off["units"]["RU-KDA"]["2025"]["killed"] + off["units"]["QS-SIRIUS"]["2025"]["killed"]


def test_reconciliation_and_completeness(pub):
    q, meta = pub["quality"], pub["meta"]
    months = q["completeness"]["months"]
    assert len(months) == 132
    for uid, sts in q["completeness"]["units"].items():
        assert len(sts) == 132 and set(sts) <= {"ok", "empty_confirmed", "incomplete", "unconfirmed", "invalid", "access_denied", "not_requested"}
    flat = [s for sts in q["completeness"]["units"].values() for s in sts]
    assert sum(meta["status_count"].values()) == len(flat) == 90 * 132
    for y, r in q["national_reconciliation"].items():
        c, f = r["cards_comparable"], r["cards_full"]
        if c and not c.get("lt_k") and not f.get("lt_k"):
            assert c["crashes"] <= f["crashes"]
        # for years whose comparable units are fully verified, cards must be close to МВД (not adjusted, only measured)
        idx = [i for i, m in enumerate(months) if m.startswith(y)]
        complete = all(q["completeness"]["units"][u][i] in ("ok", "empty_confirmed") for u in meta["comparable_units"] for i in idx)
        if complete:
            assert 0.85 < c["crashes"] / r["mvd_total"]["crashes"] < 1.05, (y, c, r["mvd_total"])
    ch = meta["card_checks"]
    assert ch["no_victims"] <= 5
    assert ch["killed_matches_participants"] / ch["cards"] > 0.99
    assert ch["injured_matches_participants"] / ch["cards"] > 0.99
    g = pub["grid"]["cells_for_share"]
    assert int(g["25"]) < int(g["50"]) < int(g["75"])


def test_manifest_matches_files(pub):
    import hashlib
    for name, info in pub["manifest"]["files"].items():
        b = (DATA / name).read_bytes()
        assert hashlib.sha256(b).hexdigest() == info["sha256"] and len(b) == info["bytes"], name


def test_browser_payload_size():
    total = sum(f.stat().st_size for f in DATA.glob("*.json")) + GEO.stat().st_size
    assert total < 3_000_000, total
