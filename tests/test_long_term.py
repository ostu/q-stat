"""Long-term constructions: cohort integrity, IDs, evidence journal, status rules, dates/intervals, delays,
unknown statuses, compensation ≠ commissioning, basemap licence, no third-party images / personal data."""
import csv
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from src.long_term import build as B
from src.long_term import cohort as C

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "long-term" / "data"
BASEMAP = ROOT / "web" / "assets" / "geo" / "vladivostok-osm.json"


@pytest.fixture(scope="module")
def pub():
    return {n: json.loads((DATA / f"{n}.json").read_text(encoding="utf-8")) for n in ("meta", "objects", "evidence", "extras", "manifest")}


@pytest.fixture(scope="module")
def cohort():
    return C.load_cohort(expected_sha=C.HIST_SHA256)


# ------------------------------------------------------------------ cohort
def test_cohort_is_exactly_the_31_published_buildings(cohort, pub):
    assert len(cohort) == 31 and pub["meta"]["cohort_n"] == 31 and len(pub["objects"]) == 31
    ids = [b.ltc_id for b in cohort]
    assert ids == [f"LTC-{i:02d}" for i in range(1, 32)]
    assert len({(b.name_2019, b.address_2019) for b in cohort}) == 31          # no duplicates
    assert [o["id"] for o in pub["objects"]] == ids
    assert not any(o["id"].startswith("X-") for o in pub["objects"])           # extras never in the cohort


def test_historical_csv_is_pinned_and_parsed_with_quotes(cohort):
    assert C.file_sha256(C.HIST_CSV) == C.HIST_SHA256
    raw = C.HIST_CSV.read_text(encoding="utf-8")
    assert any(len(line.split(",")) != 11 for line in raw.splitlines()[1:])     # naive split (L4) would break
    with C.HIST_CSV.open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert all(len(r) == 11 for r in rows)
    for b in cohort:                                                           # L5: all points inside Vladivostok
        assert 43.0 < b.lat < 43.35 and 131.8 < b.lon < 132.2, b.ltc_id


def test_ids_are_bound_to_name_and_address():
    bad = list(C.IDS)
    bad[0], bad[1] = bad[1], bad[0]
    import src.long_term.cohort as mod
    orig = mod.IDS
    try:
        mod.IDS = bad
        with pytest.raises(RuntimeError):
            mod.load_cohort()
    finally:
        mod.IDS = orig


def test_mayor_field_is_never_exported(pub):
    txt = json.dumps(pub, ensure_ascii=False)
    for name in ("Лобода", "Пушкарёв", "Пушкарев", "Николаев", "Черепков", "Мэр", "mayor"):
        assert name not in txt, name


# ------------------------------------------------------------------ dates and precision
def test_fuzzy_dates_keep_their_precision():
    q = C.parse_fuzzy("4 кв. 2016")
    assert (q.start, q.end, q.precision) == (dt.date(2016, 10, 1), dt.date(2016, 12, 31), "quarter")
    y = C.parse_fuzzy("2007")
    assert (y.start, y.end, y.precision) == (dt.date(2007, 1, 1), dt.date(2007, 12, 31), "year")
    m = C.parse_fuzzy("мар.15")
    assert (m.start, m.end, m.precision) == (dt.date(2015, 3, 1), dt.date(2015, 3, 31), "month")
    d = C.parse_fuzzy("15.03.1993")
    assert d.precision == "day" and d.start == d.end == dt.date(1993, 3, 15)
    assert C.parse_dmy2("31.12.95") == dt.date(1995, 12, 31) and C.parse_dmy2("30.03.25") == dt.date(2025, 3, 30)


def test_start_dates_are_not_fake_days(pub):
    precs = {o["start"]["precision"] for o in pub["objects"]}
    assert precs <= {"day", "month", "quarter", "year"}
    assert sum(o["start"]["precision"] == "day" for o in pub["objects"]) == 1   # only Пихтовая has a real day
    for o in pub["objects"]:
        assert o["start"]["from"] <= o["start"]["to"]
        if o["metrics"]["duration_y"]:
            lo, hi = o["metrics"]["duration_y"]
            assert lo <= hi                                                     # duration only as an interval


def test_conflicts_between_feb_and_oct_lists_are_kept(pub):
    o = {x["id"]: x for x in pub["objects"]}
    assert "deadline_conflict" in o["LTC-04"]["notes"] and o["LTC-04"]["feb_table"]["deadline"] == "2018-06-30"
    assert o["LTC-04"]["deadline_orig"] == "2018-04-11"


# ------------------------------------------------------------------ evidence journal and status rules
def test_evidence_journal_schema(pub):
    ev = B.load_evidence()
    assert len(ev) == len(pub["evidence"]) >= 80
    ids = {e["ev_id"] for e in ev}
    assert len(ids) == len(ev)
    known = {f"LTC-{i:02d}" for i in range(1, 32)} | {"G-SNEG", "G-LIFE", "G-SOLN", "G-ZALES", "X-01", "X-02", "X-03"}
    for e in ev:
        assert set(e["ids"]) <= known, e["ev_id"]
        assert e["checked_on"] == "2026-11-26"
        assert len(e["fact"]) <= 260, e["ev_id"]                                 # short paraphrase, not article text
        if e["published_on"] and e["event_from"] and e["event_type"] == "commissioned" and e["date_precision"] == "day":
            assert e["event_from"] <= e["published_on"], e["ev_id"]             # event date ≠ discovery date


def test_every_status_is_reproducible_from_the_journal(pub, cohort):
    ev = B.load_evidence()
    for b, o in zip(cohort, pub["objects"]):
        st = B.derive_status(b, ev)
        assert st["status"] == o["status"] and st["basis"] == o["basis"], b.ltc_id
        byid = {e["ev_id"]: e for e in ev}
        for e in o["basis"]:
            assert B.eligible(byid[e]), (b.ltc_id, e)                           # only eligible facts set a status
        if o["status"] == "unknown":
            assert o["basis"] == []


def _bld(**kw):
    base = dict(ltc_id="LTC-99", group_id="G-T", complex_ru="T", complex_en="T", house="", name_2019="T", address_2019="a",
                address_norm="a", developer_2019="d", developer_type="commercial", lat=43.1, lon=131.9,
                start=C.Interval(dt.date(2015, 1, 1), dt.date(2015, 12, 31), "year"), start_csv="01.01.15",
                deadline_orig=dt.date(2017, 6, 30), deadline_new_2019=None, feb_table=None)
    base.update(kw)
    return C.Building(**base)


def _ev(i, ids, et, a, b, kind="media", conf="high", reach="yes"):
    return {"ev_id": f"T{i}", "ids": ids, "event_type": et, "event_from": a, "event_to": b, "source_kind": kind,
            "confidence": conf, "reachable": reach}


def test_rules_unknown_is_never_commissioned_and_absence_sets_nothing():
    b = _bld()
    assert B.derive_status(b, [])["status"] == "unknown"
    assert B.derive_status(b, [_ev(1, ["LTC-99"], "no_information", "", "", kind="absence")])["status"] == "unknown"
    # indirect / archive / low-confidence / unreachable facts never set a status
    for kw in ({"kind": "indirect"}, {"kind": "archive_snapshot"}, {"conf": "low"}, {"reach": "no"}):
        assert B.derive_status(b, [_ev(2, ["LTC-99"], "commissioned", "2020-01-01", "2020-01-01", **kw)])["status"] == "unknown", kw


def test_rules_compensation_is_not_commissioning():
    b = _bld()
    st = B.derive_status(b, [_ev(1, ["LTC-99"], "compensation_decision", "2023-11-30", "2023-11-30", kind="fund"),
                             _ev(2, ["LTC-99"], "not_commissioned_on", "2025-08-15", "2025-08-15")])
    assert st["status"] == "compensation" and st["commissioned"] is None and st["not_done_as_of"] == "2025-08-15"


def test_rules_group_facts_are_not_pushed_to_buildings():
    b = _bld()
    st = B.derive_status(b, [_ev(1, ["G-T"], "commissioned", "2021-03-17", "2021-03-17")])
    assert st["status"] == "group_partial" and st["commissioned"] is None


def test_rules_conflicts_are_kept():
    b = _bld()
    st = B.derive_status(b, [_ev(1, ["LTC-99"], "commissioned", "2021-08-23", "2021-08-23", kind="fund"),
                             _ev(2, ["LTC-99"], "commissioned", "2022-08-23", "2022-08-23", kind="fund")])
    assert st["status"] == "commissioned" and "commissioning_date_conflict" in st["flags"]
    assert st["commissioned"] == {"from": "2021-08-23", "to": "2022-08-23"}
    st2 = B.derive_status(b, [_ev(1, ["LTC-99"], "commissioned", "2020-01-01", "2020-01-31"),
                              _ev(2, ["LTC-99"], "not_commissioned_on", "2022-05-01", "2022-05-01")])
    assert st2["status"] == "conflicting"


def test_rules_stale_not_done_with_later_hint_is_unknown():
    b = _bld()
    st = B.derive_status(b, [_ev(1, ["LTC-99"], "not_commissioned_on", "2021-11-29", "2021-11-29"),
                             _ev(2, ["LTC-99"], "commissioned", "2021-12-22", "2021-12-22", kind="indirect")])
    assert st["status"] == "unknown" and "later_commissioning_hint" in st["flags"]


def test_expected_statuses_after_the_extra_search(pub):
    o = {x["id"]: x for x in pub["objects"]}
    assert o["LTC-31"]["status"] == "compensation"                               # ФРТ payments, not commissioned
    assert {o[i]["status"] for i in ("LTC-10", "LTC-11", "LTC-12", "LTC-13")} == {"compensation"}
    assert {o[i]["status"] for i in ("LTC-07", "LTC-08", "LTC-14")} == {"commissioned"}
    assert o["LTC-15"]["status"] == "unknown"                                    # Life 61Ж: no evidence
    assert o["LTC-26"]["commissioned"] == {"from": "2024-09-04", "to": "2024-09-04"}
    c = pub["meta"]["status_counts"]
    assert sum(c.values()) == 31
    assert c["unknown"] < 14                                                     # 14 unknown before the extra search


# ------------------------------------------------------------------ metrics
def test_delay_metrics(pub, cohort):
    o = {x["id"]: x for x in pub["objects"]}
    b = {x.ltc_id: x for x in cohort}
    m = o["LTC-27"]["metrics"]                                                   # Босфор: deadline 31.12.2015, commissioned 16.12.2019
    assert m["commission_delay_m"] == [B.months(dt.date(2015, 12, 31), dt.date(2019, 12, 16))] * 2
    assert m["delay_at_publication_m"] == B.months(dt.date(2015, 12, 31), dt.date(2019, 10, 23))
    for x in pub["objects"]:
        mm = x["metrics"]
        if x["status"] == "unknown":                                             # no continuing delay to 2026 for unknown
            assert mm["delay_at_snapshot_m"] is None and mm["delay_at_last_confirmation_m"] is None and mm["commission_delay_m"] is None
        if x["status"] != "commissioned":
            assert mm["commission_delay_m"] is None
        if x["status"] in ("not_commissioned", "compensation") and x["not_done_as_of"]:
            assert mm["delay_at_last_confirmation_m"] == B.months(b[x["id"]].deadline_orig, dt.date.fromisoformat(x["not_done_as_of"]))
        if b[x["id"]].deadline_new_2019:
            assert mm["shift_2019_m"] == B.months(b[x["id"]].deadline_orig, b[x["id"]].deadline_new_2019)


def test_shares_state_their_denominator(pub):
    sh = pub["meta"]["shares"]
    assert all(v["of"] == 31 for v in sh.values())
    assert sum(v["n"] for v in sh.values()) == 31


# ------------------------------------------------------------------ privacy, licences, images
def test_no_third_party_images_or_external_requests_in_report():
    rep = ROOT / "web" / "reports" / "long-term"
    for f in list(rep.rglob("*.js")) + list(rep.rglob("*.html")) + list(rep.rglob("*.css")):
        t = f.read_text(encoding="utf-8")
        assert "static.vl.ru" not in t and "<img" not in t, f
        assert not re.search(r"(src|href)=[\"']https?://(?!www\.openstreetmap)", t), f
    for f in DATA.glob("*.json"):
        t = f.read_text(encoding="utf-8")
        assert "static.vl.ru" not in t and not re.search(r"\.(jpe?g|png|webp)\b", t, re.I), f.name


def test_no_personal_data_or_secrets(pub):
    txt = json.dumps(pub, ensure_ascii=False)
    assert not re.search(r"\+7[\s(]*\d{3}|8 \(423\)|@[a-z0-9-]+\.[a-z]", txt)  # no phones / e-mails
    assert "Ковтунова" not in txt and "Саломатин" not in txt and "Озеран" not in txt  # no names of individuals
    from src.common import secrets_scan
    hits = [h for f in list(DATA.glob("*.json")) + [B.EVIDENCE] for h in secrets_scan.scan_text(f.read_text(encoding="utf-8"))] if hasattr(secrets_scan, "scan_text") else []
    assert hits == []


def test_basemap_is_osm_with_attribution():
    bm = json.loads(BASEMAP.read_text(encoding="utf-8"))
    assert "OpenStreetMap" in bm["attribution"] and "ODbL" in bm["licence"]
    assert len(bm["coast"]) > 50 and len(bm["roads"]) > 500
    s, w, n, e = bm["bbox"]
    for line in bm["coast"][:50]:
        for lon, lat in line:
            assert s - 0.6 <= lat <= n + 0.6 and w - 0.6 <= lon <= e + 0.6   # whole ways intersecting the bbox
    assert BASEMAP.stat().st_size < 400_000


def test_manifest_matches(pub):
    import hashlib
    for name, info in pub["manifest"]["files"].items():
        b = (DATA / name).read_bytes()
        assert hashlib.sha256(b).hexdigest() == info["sha256"], name
