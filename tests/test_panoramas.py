"""Panoramas Stage 10a: observations only (no interpolation, no daily rows, nothing past the last observation),
latest values, intervals, negative changes, rounding, yearly changes, upload series, no trip data; Stage 10b export
script (pagination, resume, retries, no image URLs) with a mocked HTTP layer."""
import csv
import datetime as dt
import json
from pathlib import Path

import pytest

from src.panoramas import export_catalog as E
from src.panoramas import history as H

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "panoramas" / "data"
REPORT = ROOT / "web" / "reports" / "panoramas"


@pytest.fixture(scope="module")
def S():
    return H.load(expected_sha=H.HIST_SHA256)


@pytest.fixture(scope="module")
def pub():
    return {n: json.loads((DATA / f"{n}.json").read_text(encoding="utf-8")) for n in ("meta", "history", "manifest")}


def raw_rows():
    with H.HIST_CSV.open(encoding="ascii") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ observations
def test_dates_unique_and_pinned(S, pub):
    rows = raw_rows()
    assert len(rows) == 762 and len({r["StatDate"] for r in rows}) == 762
    assert H.file_sha256(H.HIST_CSV) == H.HIST_SHA256
    assert pub["meta"]["n_snapshots"] == 762


def test_observations_are_exactly_the_filled_cells(S, pub):
    rows = raw_rows()
    for m in H.METRICS:
        filled = {dt.datetime.strptime(r["StatDate"], "%d.%m.%Y").date().isoformat() for r in rows if (r.get(m) or "").strip().lstrip("-").isdigit()}
        exported = {o[0] for o in pub["history"]["obs"][m]}
        assert exported == filled, m                                  # no artificial or interpolated rows


def test_no_values_after_last_observation_and_no_daily_series(pub):
    for m, obs in pub["history"]["obs"].items():
        if not obs:
            continue
        last = pub["meta"]["last"][m]["date"]
        assert max(o[0] for o in obs) == last
    days = (dt.date.fromisoformat(pub["meta"]["last_obs"]) - dt.date.fromisoformat(pub["meta"]["first_obs"])).days
    assert len(pub["history"]["obs"]["Panoramas_views"]) < days / 3   # not a daily calendar (3 900+ days)


def test_latest_values_are_not_sums(S, pub):
    L = pub["meta"]["last"]
    assert (L["Panoramas"]["value"], L["Panoramas"]["date"]) == (19200, "2022-12-14")
    assert (L["Panoramas_views"]["value"], L["Panoramas_views"]["date"]) == (67800000, "2022-12-14")
    assert (L["Photos_views"]["value"], L["Photos_views"]["date"]) == (84532337, "2023-12-12")
    assert L["Reviews_views_yandex"]["date"] == "2022-12-14"              # 7th column is read (P4)
    assert L["Panoramas_views"]["value"] == max(o.value for o in S["Panoramas_views"].obs)


def test_bad_cells_are_not_values(S, pub):
    assert sorted(pub["meta"]["bad_cells"]["Photos_views"]) == ["2019-05-20", "2019-10-07"]
    assert "2019-10-07" not in {o.date.isoformat() for o in S["Photos_views"].obs}


# ------------------------------------------------------------------ intervals, negatives, rounding
def test_intervals(S):
    s = S["Panoramas_views"]
    iv = H.intervals(s)
    assert len(iv) == len(s.obs) - 1
    for a, b, x in zip(s.obs, s.obs[1:], iv):
        assert x["days"] == (b.date - a.date).days and x["delta"] == b.value - a.value
        assert x["per_day"] == round((b.value - a.value) / x["days"], 1)
        assert x["long_gap"] == (x["days"] > 30)


def test_negative_changes_kept(S, pub):
    neg = [i for i in H.intervals(S["Panoramas"]) if i["negative"]]
    assert [(n["from"], n["delta"]) for n in neg] == [("2014-09-06", -1), ("2018-05-05", -28), ("2019-11-05", -574)]
    assert {c["from"] for c in pub["history"]["corrections"] if c["metric"] == "Panoramas"} == {"2014-09-06", "2018-05-05", "2019-11-05"}
    assert all(c["delta"] < 0 for c in pub["history"]["corrections"])
    assert not any(n["from"] == s["from"] for s in pub["history"]["series"] for n in neg)


def test_rounding_regime(S, pub):
    p = pub["meta"]["precision"]
    assert p["Panoramas_views"] == {"unit": 100000, "since": "2020-09-03", "n": 31}
    assert p["Panoramas"]["unit"] == 100 and p["Photos_views"] is None
    for o in S["Panoramas_views"].obs:
        assert (o.rounded_to == 100000) == (o.date >= dt.date(2020, 9, 3)), o.date
    iv = [i for i in H.intervals(S["Panoramas_views"]) if i["rounded"]]
    assert iv and all(i["per_day_uncertainty"] > 0 for i in iv)


def test_yearly_only_with_boundary_observations(S):
    y = {r["year"]: r for r in H.yearly(S["Panoramas_views"])}
    assert y[2015]["change"] is None and y[2016]["change"] is None              # no snapshots near 1 January
    r = y[2019]
    a, b = H.value_near(S["Panoramas_views"], dt.date(2019, 1, 1), 31), H.value_near(S["Panoramas_views"], dt.date(2020, 1, 1), 31)
    assert r["change"] == b.value - a.value and r["span_from"] == a.date.isoformat()
    assert y[2021]["rounded"] is True


# ------------------------------------------------------------------ series
def _series(vals, metric="Panoramas"):
    s = H.Series(metric)
    d0 = dt.date(2020, 1, 1)
    s.obs = [H.Obs(d0 + dt.timedelta(days=d), v, "hist") for d, v in vals]
    return s


def test_series_detection_rule():
    s = _series([(0, 1000), (5, 1010), (10, 1200), (12, 1300), (40, 1300), (45, 1250), (50, 1600)])
    out = H.detect_series(s)
    assert [(x["from"], x["to"], x["added"], x["steps"]) for x in out] == [("2020-01-06", "2020-01-13", 290, 2), ("2020-02-15", "2020-02-20", 350, 1)]
    assert out[0]["bracket_days"] == 7


def test_views_around_requires_observations():
    views = _series([(0, 0), (60, 600), (61, 700), (121, 1900)], "Panoramas_views")
    ser = {"from": "2020-03-01", "to": "2020-03-02"}
    r = H.views_around(views, ser)
    assert r["comparable"] and r["before"]["per_day"] == 10.0 and r["after"]["per_day"] == 20.0 and r["ratio"] == 2.0
    sparse = _series([(0, 0), (200, 9000)], "Panoramas_views")
    assert H.views_around(sparse, ser)["comparable"] is False


def test_series_in_data(pub):
    s = pub["history"]["series"]
    assert len(s) >= 8
    big = max(s, key=lambda x: x["added"])
    assert (big["from"], big["to"], big["added"]) == ("2019-08-23", "2019-09-23", 8400)
    for x in s:
        assert x["added"] > 0 and x["bracket_days"] >= 1
        if x["views"]["comparable"]:
            assert not x["views"]["before"]["rounded"] and not x["views"]["after"]["rounded"]


# ------------------------------------------------------------------ owner snapshots (P-L6)
def test_new_snapshots_are_appended_and_duplicates_rejected(tmp_path):
    new = tmp_path / "new.csv"
    new.write_text("StatDate,Panoramas,Panoramas_views,Photos,Photos_views,Reviews_views,Reviews_views_yandex\n01.12.2026,19300,90000000,,,,\n", encoding="utf-8")
    S2 = H.load(new=new)
    last = S2["Panoramas"].obs[-1]
    assert (last.date, last.value, last.source) == (dt.date(2026, 12, 1), 19300, "owner_new")
    new.write_text("StatDate,Panoramas,Panoramas_views,Photos,Photos_views,Reviews_views,Reviews_views_yandex\n14.12.2022,1,1,,,,\n", encoding="utf-8")
    with pytest.raises(ValueError):
        H.load(new=new)
    assert H.NEW_CSV.read_text(encoding="utf-8").count("\n") == 1             # versioned file: header only, no invented points


# ------------------------------------------------------------------ privacy
def test_no_trip_information_anywhere():
    trips = list(csv.DictReader((ROOT / "Panoramas" / "comments.csv").read_text(encoding="utf-8").splitlines()))
    words = {r["Comment"].strip() for r in trips} | {w for r in trips for w in r["Comment"].split() if len(w) > 3}
    dates = {r["DateStart"] for r in trips} | {r["DateEnd"] for r in trips}
    published = [p for p in list(DATA.glob("*.json")) + list(REPORT.rglob("*.js")) + list(REPORT.rglob("*.json")) + list(REPORT.rglob("*.html"))]
    for p in published:
        txt = p.read_text(encoding="utf-8")
        # catalog.json (Stage 10b) legitimately names countries/cities in its GEOGRAPHIC aggregates (P-L3); there the
        # check is structural (tests/test_panoramas_catalog.py: no place names in time aggregates, no trip dates)
        for w in ([] if p.name == "catalog.json" else words):
            assert w.lower() not in txt.lower(), (p.name, w)
        for d in dates:
            assert d not in txt, (p.name, d)
    for src in (ROOT / "src" / "panoramas").glob("*.py"):
        assert "comments.csv" not in src.read_text(encoding="utf-8").replace("Panoramas/comments.csv) are never read", ""), src.name


def test_no_images_or_external_requests():
    for f in list(REPORT.rglob("*.js")) + list(REPORT.rglob("*.html")) + list(REPORT.rglob("*.css")):
        t = f.read_text(encoding="utf-8")
        assert "<img" not in t and "http://" not in t and "https://" not in t, f


def test_manifest(pub):
    import hashlib
    for name, info in pub["manifest"]["files"].items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == info["sha256"]


# ------------------------------------------------------------------ Stage 10b export script (mocked HTTP, nothing sent to Google)
def _photo(i, views=10):
    return {"photoId": {"id": f"P{i}"}, "pose": {"latLngPair": {"latitude": 43.1 + i / 1000, "longitude": 131.9}, "heading": float("nan")},
            "captureTime": "2019-08-01T10:00:00Z", "uploadTime": "2019-08-20T10:00:00Z", "viewCount": str(views),
            "shareLink": f"https://maps.example/p{i}", "downloadUrl": "https://img.example/x", "thumbnailUrl": "https://img.example/t",
            "mapsPublishStatus": "PUBLISHED", "places": [{"placeId": "abc", "name": "Place"}]}


def test_export_pagination_resume_and_no_image_urls(tmp_path):
    pages = {"": {"photos": [_photo(1), _photo(2)], "nextPageToken": "t2"},
             "t2": {"photos": [_photo(2), _photo(3)], "nextPageToken": "t3"},
             "t3": {"photos": [_photo(4)]}}
    calls, fail = [], {"t3": 1}

    def http(url, token):
        import urllib.parse as up
        q = dict(up.parse_qsl(up.urlparse(url).query))
        assert q["view"] == "BASIC" and q["pageSize"] == "100" and token == "AT"
        tok = q.get("pageToken", "")
        calls.append(tok)
        if fail.get(tok):
            fail[tok] -= 1
            return 500, b""
        return 200, json.dumps(pages[tok]).encode()

    with pytest.raises(E.Stop):                       # first run: page t3 fails after the retries are exhausted
        E.BACKOFF, saved = [], E.BACKOFF
        try:
            E.export(lambda: "AT", None, out_dir=tmp_path, http=http, sleep=lambda s: None)
        finally:
            E.BACKOFF = saved
    st = E.load_state(tmp_path)
    assert st["next_page_token"] == "t3" and st["pages"] == 2 and not st["finished"]
    st2 = E.export(lambda: "AT", None, out_dir=tmp_path, http=http, sleep=lambda s: None)   # same command resumes
    assert st2["finished"] and calls == ["", "t2", "t3", "t3"]
    raw = (tmp_path / "photos.jsonl").read_text(encoding="utf-8")
    assert "downloadUrl" not in raw and "thumbnailUrl" not in raw and "img.example" not in raw
    path = E.to_csv(tmp_path)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["photo_id"] for r in rows] == ["P1", "P2", "P3", "P4"]          # deduplicated
    assert rows[0]["heading"] == "" and rows[0]["view_count"] == "10" and rows[0]["share_link"].startswith("https://maps.example")


def test_export_retries_429_and_stops_on_403(tmp_path):
    seq = [(429, b""), (200, json.dumps({"photos": [_photo(1)]}).encode())]
    slept = []
    st = E.export(lambda: "AT", None, out_dir=tmp_path / "a", http=lambda u, t: seq.pop(0), sleep=slept.append)
    assert st["finished"] and slept == [E.BACKOFF[0]]
    with pytest.raises(E.Stop, match="403"):
        E.export(lambda: "AT", None, out_dir=tmp_path / "b", http=lambda u, t: (403, b""), sleep=lambda s: None)


def test_export_refreshes_on_401(tmp_path):
    tok = {"v": "OLD"}
    seq = [(401, b""), (200, json.dumps({"photos": []}).encode())]

    def http(u, t):
        status, body = seq.pop(0)
        assert (status == 401) == (t == "OLD")
        return status, body
    st = E.export(lambda: tok["v"], lambda: tok.update(v="NEW"), out_dir=tmp_path, http=http, sleep=lambda s: None)
    assert st["finished"]


def test_export_outputs_are_outside_git():
    import subprocess
    for p in ("data/raw/panoramas/catalog/photos.jsonl", "data/raw/panoramas/catalog/manifest.json", "data/raw/panoramas/catalog_trial/photos.jsonl",
              "data/private/panoramas/token.json", "data/private/panoramas/auth_url.txt", "src/panoramas/client_secret.json",
              "data/credentials/google_oauth_client.json", "src/panoramas/google_oauth_client.json", "tools/credentials/x.json"):
        r = subprocess.run(["git", "check-ignore", "-q", p], cwd=ROOT)
        assert r.returncode == 0, p


def test_export_trial_page_limit_field_report_and_manifest(tmp_path):
    def http(url, token):
        import urllib.parse as up
        q = dict(up.parse_qsl(up.urlparse(url).query))
        n = int(q["pageSize"])
        tok = q.get("pageToken", "")
        return 200, json.dumps({"photos": [_photo(i) for i in range(n)] + ([_photo(0)] if tok == "x" else []),
                                "nextPageToken": "" if tok == "x" else "x"}).encode()
    st = E.export(lambda: "AT", None, out_dir=tmp_path, http=http, sleep=lambda s: None, page_size=3, max_pages=1)
    assert st["pages"] == 1 and st["photos"] == 3 and not st["finished"]          # trial stops after one page
    rep = E.field_report(E.read_raw(tmp_path))
    assert rep["records"] == 3 and rep["present"]["photoId"] == 3 and rep["present"]["pose.heading"] == 3
    assert "Place" not in json.dumps(rep) and "43.1" not in json.dumps(rep)       # counts only, never values
    E.export(lambda: "AT", None, out_dir=tmp_path, http=http, sleep=lambda s: None, page_size=3)
    m = E.write_manifest(tmp_path, E.to_csv(tmp_path))
    assert m["raw_lines"] == 7 and m["unique_photo_ids"] == 3 and m["duplicates"] == 4 and m["csv_rows"] == 3
    assert all(m["checks"].values()) and len(m["sha256"]) == 2


def test_export_finds_owner_client_file_location():
    assert E.CLIENT_CANDIDATES[0] == ROOT / "data" / "credentials" / "google_oauth_client.json"
    with pytest.raises(E.Stop, match="not found"):
        E.find_client(ROOT / "data" / "no-such-client.json")


def test_impact_source_is_separate_and_dated():
    from src.panoramas import impact as I
    obs = I.load()
    mv = {o.metric: o for o in obs}
    assert mv["all_time_media_views"].value == 94552850 and mv["all_time_media_views"].date == "2026-11-27"
    assert mv["media_views_last_7_days"].approx and mv["local_guide_level"].value == 9 and mv["local_guide_points"].value == 80965
    assert all(o.origin == "owner_screenshot_google_maps_impact" for o in obs)
    s = H.load()                                         # the historical series is untouched: no 2024-2026 observations
    assert max(o.date for ser in s.values() for o in ser.obs).isoformat() == "2023-12-12"
    c = I.compare_with_history(obs, ("2023-12-12", 84532337), ("2022-12-14", 67800000))
    assert c["days_between"] == 1081 and c["diff_vs_photos_views"] == 94552850 - 84532337
    assert c["media_views_below_photos_plus_panoramas"]


def test_catalog_metrics_pareto_buckets_suppression(tmp_path):
    from collections import Counter
    from src.panoramas import catalog as C
    p = C.pareto([50, 30, 10, 5, 5])
    assert p["50%"]["panoramas"] == 1 and p["80%"]["panoramas"] == 2 and p["90%"]["panoramas"] == 3
    assert p["top_10%_share_of_views"] == 0.5 and 0 < p["gini"] < 1
    assert C.pareto([1, 1, 1, 1])["gini"] == 0
    b = {x["from"]: x["panoramas"] for x in C.buckets([0, 0, 5, 50, 5000, 2_000_000])}
    assert b[0] == 2 and b[1] == 1 and b[10] == 1 and b[1000] == 1 and b[1_000_000] == 1
    s = C.suppress(Counter({"A": 10, "B": 3, "C": 2, "D": 1}))
    assert s == {"A": 10, "B": 3, "(other, groups < 3)": 3}


def test_catalog_offline_point_in_polygon(tmp_path):
    from src.panoramas import catalog as C
    gj = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"k": "SQ"}, "geometry": {"type": "Polygon", "coordinates": [
            [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]]}}]}
    f = tmp_path / "g.json"
    f.write_text(json.dumps(gj), encoding="utf-8")
    ix = C.PolyIndex(f, lambda pr: pr["k"])
    assert ix.find(1.5, 1.5) == "SQ" and ix.find(5, 5) is None and ix.find(11, 1) is None


def test_catalog_profile_publishes_no_identifiers(tmp_path):
    import datetime as dt
    from src.panoramas import catalog as C
    rows = [{"id": f"ID{i}", "capture": dt.datetime(2019, 8, 1, tzinfo=dt.timezone.utc), "upload": dt.datetime(2019, 8, 20, tzinfo=dt.timezone.utc),
             "lat": 43.1 + i / 1000, "lon": 131.9, "views": 10 * i, "share": True, "status": "PUBLISHED", "transfer": "", "places": [],
             "export_date": "2026-11-27", "country": "Россия", "admin1": "Приморский край"} for i in range(1, 6)]
    prof = C.profile(rows)
    assert prof["n_unique"] == 5 and prof["views"]["total"] == 150 and prof["lag_days"]["median"] == 19
    txt = json.dumps(prof, default=str)
    assert "ID1" not in txt and "43.10" not in txt and "2019-08-01" not in txt and "131.9" not in txt
