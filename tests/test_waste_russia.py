"""wasteRussia (Stage 16) and the shared Rosprirodnadzor layer src/common/rpn: checksums, units, subject identifiers,
section I identities, section II totals vs sums, no summation of sections, ФККО without double counting, concentration,
population validation, OSM de-duplication and licensing, absence of simulated data, privacy and i18n."""
import hashlib
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "web" / "reports" / "wasteRussia"
DATA = REPORT / "data"
RAW_OK = (ROOT / "data" / "raw" / "rpn" / "fkko" / "2tp_section1_fkko_2025.xlsx").exists()
needs_raw = pytest.mark.skipif(not RAW_OK, reason="raw Rosprirodnadzor files (outside Git) not available")
# SHA-256 prefixes of lower-cased surname tokens of the 2019 team (the names themselves are never stored in Q-Stat files)
TEAM_TOKEN_HASHES = {"3ddbe7926d15763d", "4dc583ca204d60e6", "934fa839d5319e54", "ef68415e6cc21b8d"}
YEARS = [str(y) for y in range(2019, 2026)]


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def out():
    return {n: load(f"{n}.json") for n in ("meta", "s1", "s2", "fkko", "osm", "percapita")}


# ------------------------------------------------------------------ shared layer: registry and checksums
def test_lock_covers_three_datasets_seven_years():
    lock = json.loads((ROOT / "src" / "common" / "rpn" / "lock.json").read_text(encoding="utf-8"))
    keys = {k for k, v in lock["files"].items() if v.get("status") == "ok"}
    assert keys == {f"{d}:{y}" for d in ("section1", "section2", "fkko") for y in range(2019, 2026)}
    for v in lock["files"].values():
        assert len(v["sha256"]) == 64 and v["url"].startswith("https://rpn.gov.ru/upload/") and v["retrieved"]
    assert lock["source_page"].startswith("https://rpn.gov.ru/") and lock["terms"]


def test_no_duplicate_raw_copies():
    lock = json.loads((ROOT / "src" / "common" / "rpn" / "lock.json").read_text(encoding="utf-8"))
    paths = [v["path"] for v in lock["files"].values()]
    assert len(paths) == len(set(paths))
    assert all(v["path"].startswith("data/raw/waste/rpn/") for k, v in lock["files"].items() if k.startswith("section1"))
    sha = [v["sha256"] for v in lock["files"].values()]
    assert len(sha) == len(set(sha))                                       # no file registered twice under another name
    old = json.loads((ROOT / "src" / "waste" / "rpn_lock.json").read_text(encoding="utf-8"))["files"]
    for y, r in old.items():
        assert lock["files"][f"section1:{y}"]["sha256"] == r["sha256"]       # Stage 14 files adopted, not re-downloaded


@needs_raw
def test_all_raw_files_match_lock():
    from src.common.rpn import registry as R
    assert set(R.verify().values()) == {"ok"}


def test_manifest_matches_outputs():
    man = load("manifest.json")
    for name, info in man["files"].items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == info["sha256"], name


# ------------------------------------------------------------------ subjects, geography, coverage
def test_subject_ids_and_aliases():
    from src.common.rpn import subjects as S
    assert S.unit_id("Ханты-Мансийский автономный округ - Югра") == S.unit_id("Ханты-Мансийский автономный округ") == "RU-KHM"
    assert S.unit_id("Чувашская республика") == S.unit_id("Чувашская Республика") == "RU-CU"
    assert S.unit_id("Республика Северная Осетия - Алания") == "RU-SE"
    assert S.unit_id("Республика Дагестан**") == "RU-DA"
    with pytest.raises(KeyError):
        S.unit_id("Несуществующая область")
    assert len(S.comparable_ids()) == 85


def test_coverage_85_subjects_every_year_and_geometry(out):
    meta = out["meta"]
    assert meta["n_subjects"] == 85 and len(meta["subjects"]) == 85
    for y in YEARS:
        c = meta["coverage"][y]
        assert c["section1"] == c["section2"] == 85 and c["same_set"] and c["equals_reference_85"]
    geo = json.loads((ROOT / "web" / "assets" / "geo" / "ru-regions-ne10m.json").read_text(encoding="utf-8"))
    assert {f["properties"]["unit"] for f in geo["features"]} == {s["id"] for s in meta["subjects"]}
    names = " ".join(s["ru"] for s in meta["subjects"])
    assert not re.search(r"Донецк|Луганск|Запорож|Херсон", names)          # absent in the source → not shown, not zero


# ------------------------------------------------------------------ section I
def test_section1_units_layouts_totals(out):
    s1 = out["s1"]
    assert s1["layout"] == {"2019": 18, **{y: 29 for y in YEARS[1:]}}
    for y in YEARS:
        for k, v in s1["check_total_vs_sum"][y].items():
            assert v is None or abs(v) < 1e-9, (y, k)
        gen = sum(x for x in s1["metrics"]["generated"][y] if x is not None)
        assert gen == pytest.approx(s1["total_source"][y]["generated"], rel=1e-9)


@needs_raw
def test_section1_unit_is_tonnes():
    from src.common.rpn import parse as P
    for y in range(2019, 2026):
        d = P.section1(y)
        assert "тонна" in d["unit_source"] and "168" in d["unit_source"] and d["unit"] == "т"


def test_section1_balance_identity_closes_2020_2025(out):
    s1 = out["s1"]
    for y in YEARS[1:]:
        assert all(x is not None and abs(x) <= 1 for x in s1["residual"][y]), y
    assert sum(1 for x in s1["residual"]["2019"] if x is not None and abs(x) <= 1) < 85     # reduced 2019 form


def test_identity_formula_definition():
    from src.common.rpn import forms as F
    v = {"stock_start": 100, "generated": 50, "received_total": 10, "received_own_objects": 0, "generated_after_processing": 5, "processed": 5,
         "utilised": 20, "neutralised": 1, "tko_to_regop": 2, "transfer_processing": 3, "transfer_utilisation": 0, "transfer_neutralisation": 0,
         "transfer_storage": 0, "transfer_burial": 4, "transfer_own_objects": 0, "placed_burial": 10, "placed_storage": 7, "stock_end": 120,
         "received_other_subjects": 999, "transfer_processing_other_subjects": 999}                     # sub-columns must be ignored
    assert F.balance_residual(v) == 0
    assert F.balance_residual({**v, "stock_end": None}) is None


def test_final_methods_structure_denominator(out):
    s1 = out["s1"]
    assert s1["final"] == ["utilised", "neutralised", "placed_storage", "placed_burial"]
    for y in YEARS:
        rf = s1["final_methods"][y]["rf"]
        assert rf["utilised"] == pytest.approx(sum(x or 0 for x in s1["metrics"]["utilised"][y]))
    js = (REPORT / "sections" / "handling.js").read_text(encoding="utf-8")
    assert "/ s1.total_source" not in js and "generated[" not in js        # no «share of generated» for handling


# ------------------------------------------------------------------ concentration
def test_concentration(out):
    for y in YEARS:
        c = out["s1"]["concentration"][y]
        assert sum(c["shares"]) == pytest.approx(1.0, abs=1e-4)                # JSON rounded to 6 decimals
        assert c["top5"] == pytest.approx(sum(c["shares"][:5]), abs=1e-5) and c["top10"] == pytest.approx(sum(c["shares"][:10]), abs=1e-5)
        assert c["shares"] == sorted(c["shares"], reverse=True)
        assert c["hhi"] == pytest.approx(sum(s * s for s in c["shares"]), abs=1e-5)
        assert c["cum"][c["n_for_half"] - 1] >= 0.5 > (c["cum"][c["n_for_half"] - 2] if c["n_for_half"] > 1 else 0)
    assert out["s1"]["concentration"]["2025"]["order"][0] == "RU-KEM"


# ------------------------------------------------------------------ section II
def test_section2_structure_totals_and_missing(out):
    s2 = out["s2"]
    assert s2["columns"]["2019"] == ["generated", "processing", "utilisation"]
    for y in YEARS[1:]:
        assert s2["columns"][y] == ["stock_start", "generated", "processing", "neutralisation", "utilisation", "burial", "stock_end"]
        assert s2["rel_sum_vs_total"][y]["generated"] > 0.03                # source total* below the sum of subjects
        assert "межрегиональ" in " ".join(s2["notes"][y]) or "между субъектами" in " ".join(s2["notes"][y])
    assert "RU-DA" in s2["missing"]["2020"]
    da = [s["id"] for s in out["meta"]["subjects"]].index("RU-DA")
    assert s2["metrics"]["2020"]["generated"][da] is None                  # missing, not zero
    assert s2["share_burial"]["2020"][da] is None


def test_sections_never_summed(out):
    blob = json.dumps(out["s1"]) + json.dumps(out["s2"]) + json.dumps(out["meta"])
    assert not re.search(r"s1_plus_s2|all_plus_tko|combined_total", blob)
    js = " ".join(p.read_text(encoding="utf-8") for p in (REPORT / "sections").glob("*.js"))
    assert not re.search(r"s1\.\w+[^;\n]*\+[^;\n]*s2\.|s2\.\w+[^;\n]*\+[^;\n]*s1\.", js)


# ------------------------------------------------------------------ ФККО
def test_fkko_no_double_counting(out):
    f = out["fkko"]
    for y in YEARS:
        d = f["years"][y]
        for k, v in f["check_total_vs_sum"][y].items():
            assert abs(v) < 1e-9, (y, k)
        tot = d["total_source"]["generated"]
        assert sum(d["block"].values()) == pytest.approx(tot, rel=1e-9)
        assert sum(d["type"].values()) == pytest.approx(tot, rel=1e-9)
        assert sum(d["hazard_class"].values()) == pytest.approx(tot, rel=1e-9)
        assert all(not t["code"].endswith("00000") and len(t["code"]) == 11 for t in d["top"])
    assert "субъект" not in json.dumps(f, ensure_ascii=False).lower()       # no regional dimension invented


def test_fkko_mining_dominates(out):
    d = out["fkko"]["years"]["2025"]
    assert d["block"]["2"] / d["total_source"]["generated"] > 0.9


# ------------------------------------------------------------------ population
def test_population_disabled_without_validated_file(out):
    pc = out["percapita"]
    if not pc["enabled"]:
        assert pc["reason"]
        assert out["meta"]["per_capita"]["enabled"] is False
    js = " ".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    assert "pop2018" not in js and "2018" not in re.sub(r"//.*", "", js)


def test_population_validation_rules():
    from src.common.rpn import subjects as S
    from src.wasteRussia import population as POP
    ids = S.comparable_ids()
    rows = [{"unit_id": u, "name_ru": "", "year": str(y), "avg_annual": str(146_000_000 // 85), "jan1": "", "source": "test"} for y in range(2019, 2026) for u in ids]
    ok = POP.validate(rows)
    assert ok["ok"] and ok["basis"] == "avg_annual"
    bad = POP.validate(rows[:-1])
    assert not bad["ok"]
    small = POP.validate([{**r, "avg_annual": "1000"} for r in rows])
    assert not small["ok"]


# ------------------------------------------------------------------ OpenStreetMap
def test_osm_licence_dedup_and_assignment(out):
    o = out["osm"]
    if o["status"] != "ok":
        pytest.skip("OSM snapshot unavailable")
    assert o["lock"]["licence"].startswith("ODbL") and o["lock"]["osm_base_timestamp"]
    assert "amenity" in o["lock"]["query"] and "recycling" in o["lock"]["query"] and "out center" in o["lock"]["query"]
    assert o["objects_after_dedup"] == o["elements_raw"] - sum(o["dropped"].values())
    assert sum(o["assignment"].values()) == o["objects_after_dedup"]
    assert o["objects_in_85"] == o["assignment"].get("inside", 0) + o["assignment"].get("nearest_15km", 0)
    assert len(o["points"]) == o["objects_in_85"] == sum(o["categories"].values())
    assert sum(sum(v) for v in o["by_subject"].values()) == o["objects_in_85"]
    assert set(o["categories"]) <= {"container", "centre", "other", "unspecified"}
    assert all(0 <= p[4] < 85 and 41 <= p[0] <= 82 for p in o["points"])
    assert all(0 <= v <= 1 for v in o["completeness"].values())


def test_osm_raw_matches_lock():
    lock = json.loads((ROOT / "src" / "wasteRussia" / "osm_lock.json").read_text(encoding="utf-8"))
    p = ROOT / lock["path"]
    if not p.exists():
        pytest.skip("raw OSM snapshot outside Git")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == lock["sha256"]


def test_osm_attribution_everywhere():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert "участники OpenStreetMap" in ru["footer_sources"] and "OpenStreetMap contributors" in en["footer_sources"]
    assert "ODbL" in ru["osm_attribution"] and "ODbL" in ru["me_rights_html"]
    assert "не полный перечень" in ru["osm_intro"] or "не является полным" in ru["lim_osm"]


# ------------------------------------------------------------------ simulated data, privacy, secrets
def test_no_prototype_data_read_or_published(out):
    src = " ".join(p.read_text(encoding="utf-8") for p in (ROOT / "src" / "wasteRussia").glob("*.py"))
    assert not re.search(r"ROOT\s*/\s*\"wasteRussia\"|wasteRussia/(data|facilities|vkusvill|shoko|containers|gen_data)[^\"]*\"\)", src.replace("NEVER_READ", ""))
    blob = " ".join(json.dumps(v, ensure_ascii=False) for v in out.values()).lower()
    for w in ("вкусвилл", "шоколадница", "перерабатывающий завод", "бонус", "цена", "price"):
        assert w not in blob, w
    for f in REPORT.rglob("*.js"):
        assert "data.csv" not in f.read_text(encoding="utf-8")


def test_no_external_resources_and_no_images():
    for f in list(REPORT.rglob("*.js")) + list(REPORT.rglob("*.html")) + list(REPORT.rglob("*.css")):
        t = f.read_text(encoding="utf-8")
        assert "<img" not in t and "http://" not in t and "https://" not in t and "bing" not in t.lower(), f
    assert not [p for p in REPORT.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".gif")]


def test_no_user_paths_tokens_or_team_names():
    pat = re.compile(r"[A-Za-z]:\\\\?Users\\\\?[^<\s]|/home/\w|\b[ps]k\.[A-Za-z0-9_\-]{20,}\.|2PACX-[A-Za-z0-9_\-]{20,}")
    files = [p for d in (REPORT, ROOT / "src" / "wasteRussia", ROOT / "src" / "common" / "rpn", ROOT / "_diagnostics" / "wasteRussia") for p in d.rglob("*")
             if p.is_file() and p.suffix in (".js", ".json", ".py", ".html", ".css", ".md")]
    files += list((ROOT / "_docs").glob("WASTERUSSIA_*.md")) + [ROOT / "_docs" / "WASTE_RPN_SECTION2_AUDIT.md"]
    for f in files:
        t = f.read_text(encoding="utf-8", errors="ignore")
        assert not pat.search(t), f.name
        toks = {hashlib.sha256(w.lower().encode()).hexdigest()[:16] for w in re.findall(r"[А-ЯЁ][а-яё]{5,}", t)}
        assert not toks & TEAM_TOKEN_HASHES, f.name


def test_history_is_team_work_without_claims():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    hist = " ".join(v for k, v in ru.items() if k.startswith(("hist_", "hi_")))
    assert "«Экосеть»" in hist and "«Путёвка»" in hist and "Казан" in hist and "27–29.09.2019" in hist and "Владивосток" in hist
    assert "командная работа" in ru["hi_open_html"] and "единоличное авторство" in ru["hi_open_html"]
    assert "27.11.2026" in ru["hi_open_html"] and "финалистом в Казани без призового места" in ru["hi_open_html"] and "29.11.2026" in ru["hi_open_html"]
    assert not re.search(r"побед|призёр|призер|1 место|первое место|награжд", hist, re.I)


def test_i18n_parity_and_neutral_wording():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert set(ru) == set(en) and len(ru) > 350
    assert all(f"err_E{i}" in ru and f"fix_E{i}" in ru for i in range(1, 16))
    used = set()
    for f in REPORT.rglob("*.js"):
        used |= set(re.findall(r"i18n\.t\('([a-zA-Z0-9_]+)'[,)]", f.read_text(encoding="utf-8")))
    assert used <= set(ru), sorted(used - set(ru))
    text = " ".join(ru.values()).lower()
    assert "рейтинг «экологичности» не строится" in text and "не мера экологического ущерба" in text


def test_methodology_versions(out):
    m = out["meta"]["methodology"]
    assert "627" in m["2020"]["order"] and "627" in m["2024"]["order"] and "614" in m["2025"]["order"]
    assert m["2019"]["form_s1"] == "18 граф"
