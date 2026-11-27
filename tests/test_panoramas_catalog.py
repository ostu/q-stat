"""Stage 10b: catalogue aggregates (web/reports/panoramas/data/catalog.json), city rule, privacy separation, local-only
files and secrets. Tests that need the local raw export (data/, outside Git) are skipped when it is absent."""
import csv
import datetime as dt
import json
import math
import re
import subprocess
from pathlib import Path

import pytest

from src.panoramas import catalog as C
from src.panoramas import catalog_build as B

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "web" / "reports" / "panoramas" / "data" / "catalog.json"
RAW = ROOT / "data" / "raw" / "panoramas" / "catalog"
needs_raw = pytest.mark.skipif(not (RAW / "manifest.json").exists(), reason="local raw export (outside Git) is not available")


@pytest.fixture(scope="module")
def cat():
    return json.loads(CAT.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ totals and statistics
def test_totals(cat):
    M, A, P = cat["meta"], cat["sets"]["all"], cat["sets"]["published"]
    assert M["n"] == A["n"] == 18915 and M["views"] == A["views"] == 74475717
    assert M["n_published"] == P["n"] == 9123 and M["views_published"] == P["views"] == 38478008
    assert M["n_countries"] == 16 and M["n_admin1"] == 40 and M["export_date"] == "2026-11-27"
    assert all(M["export_checks"].values())
    assert cat["statuses"]["total"] == {"PUBLISHED": 9123, "REJECTED_UNKNOWN": 9792}
    assert sum(cat["statuses"]["views"].values()) == 74475717


@needs_raw
def test_totals_match_raw_export():
    rows = C.load(C.latest_csv())
    raw = [json.loads(x) for x in (RAW / "photos.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(rows) == len({p["photoId"]["id"] for p in raw}) == 18915
    assert sum(r["views"] for r in rows) == sum(int(p["viewCount"]) for p in raw) == 74475717


def test_quantiles_and_concentration_helpers():
    v = list(range(1, 101))                                   # 1..100
    q = B.quantiles(v)
    assert q["p50"] == 50.5 and q["p10"] == 10 and q["p90"] == 90 and q["p99"] == 99 and q["max"] == 100
    c = B.concentration([50, 30, 10, 5, 5])
    assert c["top1"] == 0.5 and c["pareto_n"] == {"50%": 1, "80%": 2, "90%": 3}
    assert B.concentration([7] * 10)["gini"] == 0
    lor = B.lorenz([50, 30, 10, 5, 5], points=5)
    assert lor[0] == [0.0, 0.0] and lor[-1] == [1.0, 1.0] and all(b >= a for (_, a), (_, b) in zip(lor, lor[1:]))
    h = B.log_bins([1, 1, 3, 7, 12, 999, 1000, 2_000_000])
    assert sum(b["n"] for b in h) == 8 and h[0]["from"] == 1 and h[-1]["to_excl"] > 2_000_000
    assert [b["from"] for b in h[:6]] == [1, 2, 5, 10, 20, 50]


def test_popularity_and_pareto(cat):
    P = cat["sets"]["all"]["popularity"]
    assert P["quantiles"]["p50"] == 417 and P["quantiles"]["max"] == 1186562 and P["zero"] == 0
    assert sum(b["n"] for b in P["hist"]) == 18915
    c = P["concentration"]
    assert c["pareto_n"] == {"50%": 282, "80%": 1804, "90%": 3673} and c["top1"] == pytest.approx(0.4412, abs=1e-3)
    assert c["top10"] == pytest.approx(0.8073, abs=1e-3) and c["gini"] == pytest.approx(0.876, abs=1e-3)
    assert P["lorenz"][-1] == [1.0, 1.0]


def test_cohorts_by_upload_year(cat):
    G = {g["cohort"]: g for g in cat["sets"]["all"]["generations"]}
    assert list(G) == ["2013", "2014", "2015–2017", "2018", "2019", "2020", "2021", "2022–2025"]
    assert sum(g["n"] for g in G.values()) == 18915
    assert G["2019"]["n"] == 9868 and G["2019"]["quantiles"]["p50"] == 393
    assert G["2013"]["age_days_median"] > G["2022–2025"]["age_days_median"]
    small = [g for g in cat["sets"]["published"]["generations"] if g["small"]]
    assert all("quantiles" not in g for g in small)              # no statistics for small cohorts
    pubs = cat["sets"]["all"]["publications"]
    assert sum(pubs["by_year"].values()) == 18915 and pubs["cumulative"][-1][1] == 18915


def test_lag_whole_days_no_negative(cat):
    L = cat["sets"]["all"]["publications"]["lag"]
    assert L["negative"] == 0 and L["n"] == 18915 and L["quantiles"]["p50"] == 1 and L["quantiles"]["max"] == 981
    assert sum(b["n"] for b in L["buckets"]) == 18915


def test_history_vs_catalogue_is_not_deletions(cat):
    Hc = cat["history"]
    assert Hc["counter"]["value"] == 19200 and Hc["catalogue_n"] == 18915 and Hc["counter_minus_catalogue"] == 285
    assert Hc["catalogue_uploaded_by_counter_date"] + Hc["catalogue_uploaded_after_counter_date"] == 18915
    assert len(Hc["series"]) == 11
    s08 = next(s for s in Hc["series"] if s["id"] == "S08")
    assert s08["counter_added"] == 8400 and s08["catalogue_in_bracket"] == 8196


def test_impact_is_separate(cat):
    imp = cat["meta"]["impact"]
    assert imp["all_time_media_views"]["value"] == 94552850 and imp["all_time_media_views"]["origin"] == "owner_screenshot_google_maps_impact"
    txt = json.dumps(cat)
    for total in (94552850 + 74475717, 94552850 + 84532337, 74475717 + 67800000):
        assert str(total) not in txt


# ------------------------------------------------------------------ geography
def test_geography_sums_and_suppression(cat):
    G = cat["sets"]["all"]["geography"]
    assert sum(c["n"] for c in G["countries"]) + G["countries_other"]["n"] + G["unassigned"] == 18915
    assert all(c["n"] >= 3 for c in G["countries"] + G["admin1"])
    assert all(c["n"] >= 3 for c in G["cities"])
    assert sum(c["n"] for c in G["cities"]) + G["cities_other"]["n"] == G["city_assigned"]
    assert G["coastal_total"] == 3395 and G["unassigned"] == 1
    names = {c["en"] for c in G["cities"]}
    assert {"Rome", "Istanbul", "Moscow", "Paris", "Vladivostok"} <= names
    assert not names & {"Küçükçekmece", "Üsküdar", "Ümraniye", "Bukit Bintang"}      # districts counted as their city


def test_city_rule_distance_country_region():
    c = B.Cities.__new__(B.Cities)
    from collections import defaultdict
    c.cell, c.ne = defaultdict(list), defaultdict(list)
    def add(gid, name, lat, lon, cc, pop, a1):
        c.cell[(math.floor(lat), math.floor(lon))].append((gid, name, None, lat, lon, cc, pop, a1, name))
    add(1, "Big", 41.90, 12.50, "IT", 2_800_000, "IT.07")
    add(2, "District", 41.95, 12.55, "IT", 150_000, "IT.07")
    add(3, "Village", 42.30, 12.90, "IT", 2_000, "IT.07")
    add(4, "Abroad", 41.91, 12.45, "VA", 800, "VA.00")
    assert c.assign(41.96, 12.56, "IT")[0][1] == "Big"                     # largest within its radius wins
    assert c.assign(41.91, 12.45, "VA")[0][1] == "Abroad"                  # other country never takes the point
    assert c.assign(42.31, 12.91, "IT")[0][1] == "Village"                 # 50 km from Big: outside its 30 km
    assert c.assign(42.6, 13.3, "IT")[0] is None                           # no place within any radius
    assert c.assign(41.96, 12.56, "IT", "IT.99")[0] is None                # region must match when known
    assert B.city_limit_km(5_000_000) == 30 and B.city_limit_km(500) == 4


def test_grid_cells_at_least_1km_and_merged(cat):
    Gr = cat["sets"]["all"]["grid"]
    assert Gr["cells"] and all(c["km"] in (1, 5, 25) and c["n"] >= 3 for c in Gr["cells"])
    assert sum(c["n"] for c in Gr["cells"]) + sum(Gr["hidden"].values()) == 18915
    for c in Gr["cells"]:                                       # published coordinates are cell centres, not points
        key, centre = B._cell(c["lat"], c["lon"], c["km"])
        assert centre == (c["lat"], c["lon"])
    # home region (Primorsky Krai bbox): no 1 km cells
    assert not [c for c in Gr["cells"] if c["km"] == 1 and c["iso3"] == "RUS" and 42.3 <= c["lat"] <= 48.5 and 130.4 <= c["lon"] <= 139.1]
    shown = {c["gid"] for c in cat["sets"]["all"]["geography"]["cities"]}
    assert all(c["city"] is None or c["city"] in shown for c in Gr["cells"])


# ------------------------------------------------------------------ privacy: geography and time are separate sets
TIME_KEYS = {"generations", "publications"}
GEO_KEYS = {"geography", "grid"}
YEAR = re.compile(r"^(20(1[3-9]|2[0-6]))(-\d\d)?$")


def _strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str):
        yield x                                                   # numbers (counts, views) are not dates


def test_geography_has_no_time_and_time_has_no_geography(cat):
    for set_ in cat["sets"].values():
        geo_txt = list(_strings({k: set_[k] for k in GEO_KEYS if k in set_}))
        assert not [s for s in geo_txt if YEAR.match(s)], "years/months inside geographic aggregates"
        places = {c[k] for c in set_["geography"]["countries"] + set_["geography"]["admin1"] + set_["geography"]["cities"] for k in ("ru", "en", "iso3")}
        time_txt = set(_strings({k: set_[k] for k in TIME_KEYS}))
        assert not places & time_txt, "place names inside time aggregates"
    St = cat["statuses"]
    assert "cohort" not in json.dumps(St["by_country"]) and "iso3" not in json.dumps(St["by_cohort"])


def test_no_identifiers_links_points_or_exact_dates(cat):
    txt = json.dumps(cat, ensure_ascii=False)
    assert "google.com" not in txt and "http" not in txt
    assert not re.search(r"(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{30,}", txt)   # photo ids: long mixed-case tokens
    # exact dates that appear must be snapshot dates or historical-series brackets (already public in Stage 10a)
    series_dates = {s[k] for s in cat["history"]["series"] for k in ("from", "to")} | {"2026-11-27", "2022-12-14"}
    assert set(re.findall(r"\d{4}-\d\d-\d\d", txt)) <= series_dates
    assert len(CAT.read_bytes()) < 200_000


@needs_raw
def test_no_trip_dates_and_places_only_in_geography(cat):
    trips = list(csv.DictReader((ROOT / "Panoramas" / "comments.csv").read_text(encoding="utf-8").splitlines()))
    words = {w.lower() for r in trips for w in r["Comment"].split() if len(w) > 3}
    dates = {r["DateStart"] for r in trips} | {r["DateEnd"] for r in trips}
    txt = json.dumps(cat, ensure_ascii=False)
    assert not [d for d in dates if d in txt]
    for set_ in cat["sets"].values():
        t = json.dumps({k: set_[k] for k in TIME_KEYS}, ensure_ascii=False).lower()
        assert not [w for w in words if w in t]
    t = json.dumps({k: v for k, v in cat.items() if k not in ("sets", "statuses")}, ensure_ascii=False).lower()
    assert not [w for w in words if w in t]


# ------------------------------------------------------------------ local-only files and secrets
@needs_raw
def test_status_sample_local_and_balanced():
    p = ROOT / "data" / "private" / "panoramas"
    rows = list(csv.DictReader((p / "status_check.csv").open(encoding="utf-8")))
    assert 10 <= len(rows) <= 15
    st = {r["api_status"] for r in rows}
    assert st == {"PUBLISHED", "REJECTED_UNKNOWN"}
    assert len({r["country"] for r in rows}) >= 5 and len({r["upload_year"] for r in rows}) >= 4
    assert all(r["public_check"] == "" for r in rows)                     # the check is the owner's, not filled in
    for f in ("status_check.html", "status_check.csv", "top_candidates.html"):
        assert subprocess.run(["git", "check-ignore", "-q", f"data/private/panoramas/{f}"], cwd=ROOT).returncode == 0


@needs_raw
def test_no_secrets_in_tracked_or_report_files():
    cred = ROOT / "data" / "credentials" / "google_oauth_client.json"
    if not cred.exists():
        pytest.skip("no local OAuth client")
    c = json.loads(cred.read_text(encoding="utf-8"))["installed"]
    needles = [c["client_id"].split("-")[0], c["client_secret"][-12:]]
    tok = ROOT / "data" / "private" / "panoramas" / "token.json"
    if tok.exists():
        t = json.loads(tok.read_text(encoding="utf-8"))
        needles += [t.get("access_token", "")[-16:], t.get("refresh_token", "")[-16:]]
    needles = [n for n in needles if len(n) >= 8]
    files = [f for d in ("web", "src", "tests", "_docs", "_diagnostics") for f in (ROOT / d).rglob("*")
             if f.is_file() and f.suffix in (".js", ".json", ".py", ".md", ".html", ".csv", ".css")]
    for f in files:
        t = f.read_text(encoding="utf-8", errors="ignore")
        assert not [n for n in needles if n in t], f
