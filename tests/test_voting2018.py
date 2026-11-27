"""voting2018 (Stage 12): protocol checks, totals, denominators, precinct correspondence, annulled precincts,
sensitivity analysis, reproducible statistics, coordinates, neutrality and secrets."""
import json
import random
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "voting2018" / "data"
REPORT = ROOT / "web" / "reports" / "voting2018"
HIST = ROOT / "voting2018"
needs_hist = pytest.mark.skipif(not (HIST / "voting20180909").exists(), reason="historical directory (outside Git) not available")


@pytest.fixture(scope="module")
def out():
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    uik = json.loads((DATA / "uik.json").read_text(encoding="utf-8"))
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
    col = {c: i for i, c in enumerate(uik["columns"])}
    rows = [{c: r[i] for c, i in col.items()} for r in uik["rows"]]
    return meta, uik, stats, rows


def by_day(rows, d):
    return [r for r in rows if r["day"] == d]


# ------------------------------------------------------------------ protocols and totals
def test_counts_and_uniqueness(out):
    meta, uik, _, rows = out
    assert [len(by_day(rows, d)) for d in range(3)] == [1549, 1537, 1569]
    keys = Counter((r["day"], r["tik"], r["uik"]) for r in rows)
    assert max(keys.values()) == 1                                         # no double counting
    assert all(len({r["uik"] for r in by_day(rows, d)}) == len(by_day(rows, d)) for d in range(3))
    assert len(meta["tiks"]) == 38 and sum(1 for t in meta["tiks"] if t["group"] == "vladivostok") == 5


def test_control_ratios_and_no_missing(out):
    meta, _, _, rows = out
    for d in meta["days"]:
        n = d["total"]["uik"]
        for k in ("boxes_eq_valid_plus_invalid", "candidates_eq_valid", "issued_le_registered", "boxes_le_issued", "received_balance", "complete"):
            assert d["checks"].get(f"{k}:True") == n, (d["date"], k)
        assert d["missing_values"] == 0
    for r in rows:
        assert r["boxes"] == r["valid"] + r["invalid"] and sum(r["votes"]) == r["valid"]
        assert r["early"] + r["in_room"] + r["outside"] <= r["registered"]
    assert meta["sum_columns"]["ok"] == meta["sum_columns"]["n"]


def test_reconciliation_with_stage11_and_published(out):
    meta = out[0]
    assert len(meta["reconciliation"]) >= 20 and all(r["ok"] for r in meta["reconciliation"])
    t = {d["date"]: d["total"] for d in meta["days"]}
    assert t["2018-09-09"]["registered"] == 1465538 and t["2018-09-16"]["issued"] == 511024 and t["2018-12-16"]["registered"] == 1467211


def test_totals_are_sums_of_rows(out):
    meta, uik, _, rows = out
    for di, d in enumerate(meta["days"]):
        rs = by_day(rows, di)
        tot = d["total"]
        assert tot["registered"] == sum(r["registered"] for r in rs) and tot["boxes"] == sum(r["boxes"] for r in rs)
        for ci, c in enumerate(uik["candidates"][d["date"]]):
            assert tot["candidates"][c]["votes"] == sum(r["votes"][ci] for r in rs)


def test_denominators_and_ratio_of_sums(out):
    meta, _, _, rows = out
    for di, d in enumerate(meta["days"]):
        t = d["total"]
        cs = t["candidates"].values()
        assert sum(c["of_valid"] for c in cs) == pytest.approx(1, abs=1e-5)
        assert sum(c["of_boxes"] for c in cs) + t["invalid_share"] == pytest.approx(1, abs=1e-5)
        assert all(c["of_registered"] < c["of_boxes"] for c in cs)
        rs = by_day(rows, di)
        mean_of_pct = sum((r["early"] + r["in_room"] + r["outside"]) / r["registered"] for r in rs) / len(rs)
        assert t["turnout"] == pytest.approx(t["issued"] / t["registered"]) and abs(t["turnout"] - mean_of_pct) > 0.05   # never a mean of %
    assert round(meta["days"][0]["total"]["turnout"], 4) == 0.3024 and round(meta["days"][1]["total"]["candidates"]["Тарасенко Андрей Владимирович"]["of_boxes"], 4) == 0.4955


# ------------------------------------------------------------------ correspondence between days
def test_annulled_runoff_precincts(out):
    meta, uik, _, rows = out
    ann = set(meta["annulled_runoff"])
    sov = next(i for i, t in enumerate(meta["tiks"]) if t["id"] == "vl-sov")
    assert len(ann) == 13
    assert not [r for r in by_day(rows, 1) if r["tik"] == sov and r["uik"] in ann]          # absent, never zeros
    miss = [m for m in uik["missing"]["rows"] if m[0] == 1 and m[3] == "annulled"]
    assert sorted(m[2] for m in miss) == sorted(ann) and all(m[1] == sov for m in miss)


def test_correspondence_categories(out):
    meta, uik, _, rows = out
    c = meta["correspondence"]
    assert sum(c["runoff_vs_first"]["runoff"].values()) == 1537 and sum(c["runoff_vs_first"]["first_only"].values()) == 24
    assert c["runoff_vs_first"]["first_only"] == {"absent": 11, "annulled": 13}
    assert sum(c["repeat_vs_first"]["repeat"].values()) == 1569
    first = {(r["tik"], r["uik"]) for r in by_day(rows, 0)}
    for r in by_day(rows, 1) + by_day(rows, 2):
        if r["match"] == "matched":
            assert (r["tik"], r["uik"]) in first                                         # same ТИК and number
        if r["match"] == "new":
            assert (r["tik"], r["uik"]) not in first
    assert all(r["tik_source"] == "file" for r in by_day(rows, 0) + by_day(rows, 1))
    unknown = [r for r in by_day(rows, 2) if r["tik"] < 0]
    assert all(r["match"] != "matched" for r in unknown)


@needs_hist
def test_december_tik_never_by_number_alone():
    from src.voting2018 import build as B
    data, *_ = B.load_all()
    sep = {}
    for d in (B.FIRST, B.RUNOFF):
        for p in data[d]:
            sep[p.uik] = p.tik
    for p in data[B.REPEAT]:
        if p.tik_source == "file":
            assert sep[p.uik] == p.tik
        assert p.tik_source in ("file", "hierarchy", "block", "unknown")


# ------------------------------------------------------------------ sensitivity analysis
def test_sensitivity_reproduces_2018_and_fixes_denominator(out):
    _, _, stats, _ = out
    S = {s["id"]: s for s in stats["sensitivity"]}
    I, T = "Ищенко Андрей Сергеевич", "Тарасенко Андрей Владимирович"
    h = S["hist2018"]
    assert h["excluded_uik"] == 46 and h["excluded_new_or_uncertain"] == 12
    assert h["excluded_votes"] == {I: 6314, T: 39047}
    assert round(h["display_2018_inconsistent"][I], 4) == 0.4682 and round(h["display_2018_inconsistent"][T], 4) == 0.4191
    assert round(h["remaining"]["candidates"][I]["of_boxes"], 4) == 0.5141 and round(h["remaining"]["candidates"][T]["of_boxes"], 4) == 0.4602
    for s in S.values():                                                     # consistent denominators: shares of valid sum to 1
        assert sum(c["of_valid"] for c in s["remaining"]["candidates"].values()) == pytest.approx(1, abs=1e-5)
    assert S["baseline"]["excluded_uik"] == 0
    assert S["k2"]["excluded_new_or_uncertain"] == 0                        # new precincts are not outliers by default
    assert S["k2_new_excluded"]["excluded_new_or_uncertain"] > 0
    assert S["k1.5"]["excluded_uik"] > S["k2"]["excluded_uik"] > S["k3"]["excluded_uik"] > S["k4"]["excluded_uik"]


# ------------------------------------------------------------------ statistics
def test_integer_percent_model_reproducible():
    from src.voting2018.build import integer_pct
    pairs = [(n // 3 + (i % 7), n) for i, n in enumerate(range(100, 400, 3))]
    groups = ["a" if i % 2 else "b" for i in range(len(pairs))]
    r1 = integer_pct(pairs, groups, "own", random.Random(5), trials=50)
    r2 = integer_pct(pairs, groups, "own", random.Random(5), trials=50)
    assert r1 == r2 and r1["observed"] == sum(1 for v, n in pairs if (100 * v) % n == 0 and 0 < v < n)
    for m in ("smoothed", "tik"):
        assert integer_pct(pairs, groups, m, random.Random(5), trials=20)["model"] == m


def test_integer_percent_results_recorded(out):
    _, _, stats, _ = out
    ip = stats["integer_percent"]
    assert stats["seed"] == 20180916 and stats["trials"] >= 200
    assert len(ip) == 30 and {r["model"] for r in ip} == {"own", "smoothed", "tik"}
    assert all(r["n_precincts"] > 1000 for r in ip if r["min_size"] == 100)
    # no stable excess: no test beyond |z| 3 and never all models significant at the same time
    assert max(abs(r["z"]) for r in ip) < 3


def test_robust_outliers():
    from src.voting2018.build import robust_z
    z = robust_z({"t": [(i, x) for i, x in enumerate([0.3, 0.31, 0.29, 0.3, 0.32, 0.28, 0.3, 0.31, 0.9])]})
    assert abs(z[8]) > 3.5 and all(abs(z[i]) < 3.5 for i in range(8))
    assert robust_z({"t": [(1, 0.3)] * 3}) == {}                              # too few precincts in the ТИК


# ------------------------------------------------------------------ coordinates, neutrality, secrets
@needs_hist
def test_coordinates_are_not_invented(out):
    from src.voting2018 import build as B
    coords, _ = B.coordinates(B.P.tik_reference())
    _, _, _, rows = out
    for r in rows:
        if r["lat"] is not None:
            assert r["coord"] == "verified"
            c = coords[r["uik"]]
            assert (round(c["lat"], 5), round(c["lon"], 5)) == (r["lat"], r["lon"])
        else:
            assert r["coord"] in ("none", "tik_unconfirmed", "outside_region")
    assert sum(1 for r in by_day(rows, 1) if r["lat"] is not None) == 1294


def test_neutral_wording():
    for lang in ("ru", "en"):
        d = json.loads((REPORT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for k, v in d.items():
            stripped = re.sub(r"«[^»]*»|“[^”]*”", "", v)                      # quoted titles / historical wording allowed
            assert not re.search(r"вброс|фальсифик|stuffing|falsif|fraud|rigg", stripped, re.I), (lang, k)
    js = " ".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    assert not re.search(r"вброс|фальсифик", js, re.I)


def test_no_external_resources_or_secrets():
    for f in list(REPORT.rglob("*.js")) + list(REPORT.rglob("*.html")) + list(REPORT.rglob("*.css")):
        t = f.read_text(encoding="utf-8")
        assert "<img" not in t and "http://" not in t and "https://" not in t and "mapbox" not in t.lower() and "bing" not in t.lower(), f
    token = re.compile(r"\b[ps]k\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}")
    for d in (REPORT, ROOT / "src" / "voting2018", ROOT / "_diagnostics" / "voting2018"):
        for f in d.rglob("*"):
            if f.is_file() and f.suffix in (".js", ".json", ".py", ".html", ".css", ".csv", ".md"):
                assert not token.search(f.read_text(encoding="utf-8", errors="ignore")), f
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    assert not [t for t in tracked if t.lower().endswith((".pbix", ".pbit")) or t.startswith("voting2018/")]


def test_sources_pinned_and_manifest(out):
    import hashlib
    meta = out[0]
    assert len(meta["sources"]) >= 80 and all(len(s["sha256"]) == 64 for s in meta["sources"])
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    for name, info in man["files"].items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == info["sha256"]


def test_i18n_parity():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert set(ru) == set(en) and len(ru) > 250
    assert all(f"err_E{i}" in ru and f"fix_E{i}" in ru for i in range(1, 15))
