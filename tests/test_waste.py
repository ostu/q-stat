"""waste (Stage 14): pinned sources, PDF table extraction, reconciliations, balance identities, 2-ТП layouts,
comparability, exclusion of simulated data, denominators, infrastructure flags, privacy, secrets and i18n."""
import hashlib
import json
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "web" / "reports" / "waste"
DATA = REPORT / "data"
HIST = ROOT / "waste"
RAW = ROOT / "data" / "raw" / "waste" / "rpn"
needs_hist = pytest.mark.skipif(not (HIST / "dumps.csv").exists(), reason="historical directory (outside Git) not available")
needs_rpn = pytest.mark.skipif(not (RAW / "2tp_section1_subjects_2025.xlsx").exists(), reason="2-ТП files (outside Git) not downloaded")


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def out():
    return load("meta.json"), load("historical.json"), load("modern.json")


# ------------------------------------------------------------------ sources
def test_rpn_lock_seven_years_pinned():
    lock = json.loads((ROOT / "src" / "waste" / "rpn_lock.json").read_text(encoding="utf-8"))
    assert lock["source_page"].startswith("https://rpn.gov.ru/")
    assert sorted(lock["files"]) == [str(y) for y in range(2019, 2026)]
    for y, f in lock["files"].items():
        assert f["status"] == "ok" and len(f["sha256"]) == 64 and f["bytes"] > 30000 and f["url"].startswith("https://rpn.gov.ru/upload/")
        assert f["file"] == f"2tp_section1_subjects_{y}.xlsx" and f["retrieved"].startswith("20")
    assert lock["terms"]


@needs_rpn
def test_rpn_files_match_lock():
    lock = json.loads((ROOT / "src" / "waste" / "rpn_lock.json").read_text(encoding="utf-8"))
    for f in lock["files"].values():
        b = (RAW / f["file"]).read_bytes()
        assert len(b) == f["bytes"] and hashlib.sha256(b).hexdigest() == f["sha256"]


@needs_hist
def test_historical_sources_pinned(out):
    meta = out[0]
    for f in meta["files"]:
        assert hashlib.sha256((ROOT / f["file"]).read_bytes()).hexdigest() == f["sha256"], f["file"]


def test_manifest_matches_outputs():
    man = load("manifest.json")
    assert set(man["files"]) == {"meta.json", "historical.json", "modern.json"}
    for name, info in man["files"].items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == info["sha256"]


# ------------------------------------------------------------------ PDF extraction and reconciliations
def test_tko_table_3_2(out):
    t = out[1]["tko"]
    assert t["sum_verified"]["n"] == 32 and abs(t["sum_verified"]["tko_kt"] - 747.0) < 0.05
    assert t["table_total"]["tko_kt_per_year"] == 780.5 and t["table_total"]["pop_2015_01_01"] == 2075586
    assert t["table_total"]["footnote_mark"] is True
    unver = [r for r in t["rows"] if r["source"] == "team_csv_only"]
    assert len(unver) == 2 and len(t["rows"]) == 34                       # shown, but marked and excluded from 747.0
    assert {r["source"] for r in t["rows"]} <= {"pdf_text", "pdf_numbers_csv_name", "team_csv_only"}
    assert t["census_2010_total"] == 1956497


def test_hazard_class_sums_match_table(out):
    hz = out[1]["hazard"]
    assert hz["n_rows"] == 1313 and not hz["unparsed"]
    assert abs(hz["total"]["generated"] - 34207593.323) < 0.01 and abs(hz["total"]["stock_start"] - 1139960588.895) < 0.01
    for c in hz["classes"].values():
        assert abs(c["rows_sum_generated"] - c["generated"]) <= 0.01 and abs(c["rows_sum_stock"] - c["stock_start"]) <= 0.01
    assert sum(c["n_codes"] for c in hz["classes"].values()) == 1313
    assert abs(sum(c["generated"] for c in hz["classes"].values()) - hz["total"]["generated"]) < 0.05
    cc = hz["concentration"]
    assert 0 < cc["top1"] < cc["top5"] < cc["top10"] <= 1


def test_dumps_127_and_footer_composition(out):
    d = out[1]["dumps"]
    assert d["summary"]["n"] == 127 and len(d["rows"]) == 127
    assert d["summary"]["by_kind"] == {"свалка ТКО": 119, "золоотвал": 1, "хвостохранилище": 7}
    assert abs(sum(r["area_ha"] for r in d["rows"]) - d["summary"]["area_total"]) < 1e-6
    assert [r["n"] for r in d["rows"]] == list(range(1, 128))


def test_balance_8_1_residuals_and_continuity(out):
    b = out[1]["balance"]
    assert [r["year"] for r in b["rows"]] == [2015, 2016, 2017]
    for w in b["within_year"]:
        assert abs(w["residual"]) <= 1.5
    gaps = {(c["from"], c["to"]): c["gap"] for c in b["continuity"]}
    assert gaps[(2015, 2016)] == pytest.approx(-20.37, abs=0.01) and gaps[(2016, 2017)] == pytest.approx(-65.01, abs=0.01)
    assert b["sankey"] is False and b["sankey_reason"]                   # no Sankey when the balance does not close


def test_balance_2017_agrees_with_table_4_1(out):
    h = out[1]
    r17 = next(r for r in h["balance"]["rows"] if r["year"] == 2017)
    assert r17["stock_start"] == pytest.approx(h["hazard"]["total"]["stock_start"] / 1e6, abs=0.01)
    assert r17["generated"] == pytest.approx(h["hazard"]["total"]["generated"] / 1e6, abs=0.01)


def test_forecast_separate_from_records(out):
    fc = out[1]["forecast"]
    assert fc["total"] and fc["provenance"]["period"].startswith("прогноз")
    assert "forecast" not in json.dumps(out[1]["tko"]["rows"])


# ------------------------------------------------------------------ 2-ТП
def test_rpn_seven_years_layouts_and_identity(out):
    mod = out[2]
    ys = mod["years"]
    assert [y["year"] for y in ys] == list(range(2019, 2026)) and mod["missing_years"] == []
    assert ys[0]["layout"].startswith("2019") and all(y["layout"].startswith("2020+") for y in ys[1:])
    for y in ys[1:]:
        assert abs(y["residual"]) < 1, y["year"]                          # balance identity closes 2020–2025 (t)
    assert ys[0]["residual"] == pytest.approx(961508.5, abs=1)            # 2019 form lacks columns — documented
    assert all("тонна" in y["unit"] for y in ys)


def test_rpn_2022_reclassification_visible(out):
    y22 = next(y for y in out[2]["years"] if y["year"] == 2022)["values"]
    assert y22["placed_burial"] / 1e6 == pytest.approx(1101.517, abs=0.01)
    assert y22["stock_end"] / 1e6 == pytest.approx(111.161, abs=0.01)
    assert out[2]["section2_tko"]["downloaded"] is False


@needs_rpn
def test_rpn_parse_matches_output(out):
    from src.waste import rpn
    for y in out[2]["years"]:
        p = rpn.parse_year(y["year"])
        assert p["values"] == pytest.approx(y["values"], rel=1e-9)


def test_comparability_table(out):
    cmp = out[0]["comparability"]
    st = {c["indicator"]: c["status"] for c in cmp}
    assert st["stock"] == "partial" and st["tko"] == "not_comparable" and st["hazard"] == "absent"
    assert set(st.values()) <= {"partial", "conditional", "not_comparable", "absent"}
    for c in cmp:
        assert set(c["ru"]) == set(c["en"]) == {"hist", "modern", "reason"}
    stock = next(c for c in cmp if c["indicator"] == "stock")["ru"]["reason"]
    assert "наблюдаемое изменение" in stock and "учётный перевод" not in stock          # WS-13


# ------------------------------------------------------------------ simulated data, denominators, separation
def test_simulated_data_never_read(out):
    meta = out[0]
    assert set(meta["never_read"]) >= {"data.csv", "data.ods", "data222.csv"}
    src = (ROOT / "src" / "waste" / "build.py").read_text(encoding="utf-8")
    for name in ("data.csv", "data222.csv", "data.ods"):
        assert f'SRC / "{name}"' not in src and f"SRC / '{name}'" not in src
    used = {Path(f["file"]).name for f in meta["files"]}
    assert not used & set(meta["never_read"])


def test_no_prices_or_team_estimates_in_outputs(out):
    blob = json.dumps(out[1], ensure_ascii=False).lower()
    for w in ("price", "цена", "стоимост", "estimated", "deficit", "дефицит", "capacity", "мощност"):
        assert w not in blob, w
    for lic in out[1]["licensees"]["rows"]:
        assert set(lic) == {"name", "locality", "services", "in_table_7_3", "lat", "lon"}


@needs_hist
def test_no_values_from_simulated_data_csv(out):
    import csv
    with (HIST / "data.csv").open(encoding="utf-8", errors="ignore", newline="") as fh:
        rows = list(csv.reader(fh))
    nums = {c for r in rows[1:200] for c in r if re.fullmatch(r"\d+[.,]\d{3,}", c or "")}
    blob = json.dumps(out[1], ensure_ascii=False)
    hits = [n for n in nums if n.replace(",", ".") in blob]
    assert len(hits) <= max(2, len(nums) // 100), hits[:10]               # incidental coincidences only


def test_no_per_capita_metrics():
    js = " ".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    assert not re.search(r"per_?capita|на душу|/\s*\w*pop", js, re.I)
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    assert "не рассчитываются" in ru["tko_intro"] and "не считаются" in ru["me_pop_html"]


def test_tko_and_all_waste_separated():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    assert ru["cat_tko"] != ru["cat_all"] and "все отходы" in ru["cat_all"]
    sec = {p.stem: p.read_text(encoding="utf-8") for p in (REPORT / "sections").glob("*.js")}
    assert "cat_tko" in sec["tko"] and "cat_tko" not in sec["balance"] and "cat_all" in sec["balance"] and "cat_all" in sec["modern"]
    assert "cat_tko_regop" in sec["modern"]


def test_every_chart_card_has_meta_line():
    for p in (REPORT / "sections").glob("*.js"):
        s = p.read_text(encoding="utf-8")
        for m in re.finditer(r"card\(\{([^}]*?body: (\w+El)[^}]*)\}\)", s, re.S):
            assert "meta:" in m.group(1), (p.name, m.group(2))


def test_ambiguous_dumps_kept_and_coordinates_flagged(out):
    d = out[1]["dumps"]
    amb = [r for r in d["rows"] if r["flags"]]
    assert len(amb) == d["summary"]["ambiguous"] == 23 and len(d["rows"]) == 127
    flags = {f for r in amb for f in r["flags"]}
    assert flags <= {"same_coordinates", "same_place_and_mo", "area_differs_from_team_file"}
    prov = json.dumps(d["provenance"], ensure_ascii=False).lower() + json.dumps(out[1]["licensees"]["provenance"], ensure_ascii=False).lower()
    assert "неофициальн" in prov or "unofficial" in prov
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    assert "неофициальн" in ru["inf_map_note"] and "неофициальн" in ru["coord_team"]


def test_no_capacity_or_harm_claims():
    for lang in ("ru", "en"):
        d = json.loads((REPORT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert "не делается" in d["inf_capacity"] or "No conclusion" in d["inf_capacity"]
        assert d["st_harm"]
    js = " ".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    assert not re.search(r"harm_?weight|weighted_?harm|type:\s*'sankey'", js, re.I)


# ------------------------------------------------------------------ privacy, secrets, rights
def test_no_external_resources():
    for f in list(REPORT.rglob("*.js")) + list(REPORT.rglob("*.html")) + list(REPORT.rglob("*.css")):
        t = f.read_text(encoding="utf-8")
        assert "<img" not in t and "http://" not in t and "https://" not in t and "bing" not in t.lower(), f


def test_no_user_paths_or_tokens():
    pat = re.compile(r"[A-Za-z]:\\\\?Users\\\\?[^<\s]|/home/\w|\b[ps]k\.[A-Za-z0-9_\-]{20,}\.")
    for d in (REPORT, ROOT / "src" / "waste"):
        for f in d.rglob("*"):
            if f.is_file() and f.suffix in (".js", ".json", ".py", ".html", ".css", ".md"):
                assert not pat.search(f.read_text(encoding="utf-8", errors="ignore")), f


@needs_hist
def test_document_author_metadata_not_published():
    names = set()
    for x in ("dumps.xlsx",):
        core = zipfile.ZipFile(HIST / x).read("docProps/core.xml").decode("utf-8")
        names |= {n.strip() for n in re.findall(r"<(?:dc:creator|cp:lastModifiedBy)>([^<]+)<", core) if len(n.strip()) > 3}
    targets = list(REPORT.rglob("*.*")) + list((ROOT / "src" / "waste").rglob("*.py")) + list((ROOT / "_docs").glob("WASTE_*.md"))
    for f in targets:
        if f.suffix in (".js", ".json", ".py", ".html", ".css", ".md"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            for n in names:
                assert n not in t, f.name


def test_team_history_and_rights_after_owner_decision():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert "«Путёвка»" in ru["hist_h2"] and "4 участника" in ru["hist_h2"] and "q-stat-ru/waste" in ru["hist_h3"]
    assert "призовое место" in ru["hist_h2"] and "точное место не уточнено" in ru["hist_h2"]
    # Stage 21b: rights to the team's materials confirmed by the owner (29.11.2026); WS-10 is closed
    assert "29.11.2026" in ru["me_rights_html"] and "29.11.2026" in en["me_rights_html"] and "1259" in ru["me_rights_html"]
    assert "демонстрационные" in ru["me_rights_html"] and "rpn.gov.ru" in ru["me_rights_html"]


def test_i18n_parity_and_neutral():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert set(ru) == set(en) and len(ru) > 300
    assert all(f"err_E{i}" in ru and f"fix_E{i}" in ru for i in range(1, 15))
    for d in (ru, en):
        for k, v in d.items():
            assert not re.search(r"недостоверн\w* отчётност\w* доказ|fraud|falsif", v, re.I), k
    used = set()
    for f in REPORT.rglob("*.js"):
        used |= set(re.findall(r"i18n\.t\('([a-zA-Z0-9_]+)'[,)]", f.read_text(encoding="utf-8")))
    assert used <= set(ru), sorted(used - set(ru))


def test_build_does_not_touch_historical_dir():
    src = " ".join(p.read_text(encoding="utf-8") for p in (ROOT / "src" / "waste").glob("*.py"))
    assert not re.search(r"SRC\s*/\s*[^)\n]*\)\.(write_text|write_bytes|open\([^)]*['\"]w)", src)
    assert "shutil.rmtree" not in src and ".unlink(" not in src


def test_ws13_2022_wording_is_neutral():
    """WS-13: the 2022 change is an observed change of reported figures, not a documented accounting transfer"""
    import json as _j
    for lang in ("ru", "en"):
        d = _j.loads((REPORT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        text = " ".join(d[k] for k in ("ov_nosplice", "md_2022", "md_cont_note"))
        assert not re.search(r"учётн\w* перевод|изменение учёта|accounting transfer|change in accounting|recorded mostly as", text, re.I), lang
        assert ("наблюдаемое изменение" in text and "подтвержден" in text) or ("observed change" in text and "confirmation" in text), lang
    meta = load("meta.json")
    for c in meta["comparability"]:
        for lang in ("ru", "en"):
            assert not re.search(r"учётный перевод|accounting transfer|storage moved into burial|перераспределено", " ".join(c[lang].values()))
