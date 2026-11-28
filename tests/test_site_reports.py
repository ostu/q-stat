"""Stage 19: interactive reports as part of the site (build level; browser checks in tests/e2e/test_site_reports_ui.py)."""
from __future__ import annotations

import json
import re
import tomllib

import pytest

from src.site import config as C
from src.site import cs2
from src.site.build import build
from src.site.check import check

STUDIES = {s["id"]: s for s in (tomllib.loads(f.read_text(encoding="utf-8")) for f in C.STUDIES.glob("*.toml"))}
HAS_CS2 = cs2.available()


@pytest.fixture(scope="module")
def builds():
    return {p: build(p) for p in ("local", "production")}


def _html(prof, rel):
    return (C.PROFILES[prof] / rel).read_text(encoding="utf-8")


def test_local_build_has_all_reports(builds):
    expected = list(C.REPORT_IDS) + (["cs2-tournament"] if HAS_CS2 else [])
    assert builds["local"]["full_reports"] == expected
    for rid in expected:
        assert (C.PROFILES["local"] / "reports" / rid / "index.html").exists(), rid
    assert check("local")["errors"] == []


@pytest.mark.parametrize("rid", C.REPORT_IDS)
def test_report_page_metadata(builds, rid):
    s = STUDIES[rid]
    t = _html("local", f"reports/{rid}/index.html")
    url = f"https://q-stat.ru/reports/{rid}/"
    for need in (f'<link rel="canonical" href="{url}">', f'<link rel="alternate" hreflang="en" href="{url}?lang=en">',
                 '<link rel="alternate" hreflang="x-default"', 'property="og:title"', 'property="og:description"',
                 f'property="og:image" content="https://q-stat.ru/assets/og/study-{rid}.png"', '<link rel="icon" href="/assets/site/favicon.svg"',
                 f'<meta name="dcterms.modified" content="{s["updated"]}">', 'id="qs-site"', 'data-testid="static-summary"'):
        assert need in t, need
    assert t.count("<title>") == 1
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', t, re.S).group(1))
    assert ld["@type"] == "Report" and ld["dateModified"] == s["updated"] and ld["temporalCoverage"]
    site = json.loads(re.search(r'<script type="application/json" id="qs-site">(.*?)</script>', t, re.S).group(1))
    assert site["home"] == {"ru": "/", "en": "/en/"}
    assert len(site["articles"]) >= 1
    # the description of the study is readable without JavaScript
    summary = t[t.index('data-testid="static-summary"'):t.index('</div></div>', t.index('data-testid="static-summary"'))]
    assert s["title"]["ru"] in summary and s["question"]["ru"] in summary and s["data_period"]["ru"] in summary
    # the source in web/ is unchanged apart from what the build injects
    src = (C.WEB / "reports" / rid / "index.html").read_text(encoding="utf-8")
    assert 'id="qs-site"' not in src and '<script type="module" src="./app.js"></script>' in t


def test_report_back_links_to_articles(builds):
    for rid, s in STUDIES.items():
        if rid == "cs2-tournament" and not HAS_CS2:
            continue
        t = _html("local", f"reports/{rid}/index.html")
        site = json.loads(re.search(r'id="qs-site">(.*?)</script>', t, re.S).group(1))
        urls = [a["ru"]["url"] for a in site["articles"]]
        assert len(urls) == len(s["articles"]) + len(s.get("related_articles", [])), rid
        for u in urls:
            from urllib.parse import unquote
            assert (C.PROFILES["local"] / unquote(u).strip("/") / "index.html").exists(), u


def test_update_blocks_local_and_not_in_production(builds):
    for rid, s in STUDIES.items():
        for pid in s["articles"]:
            meta = next(tomllib.loads((d / "meta.toml").read_text(encoding="utf-8")) for d in C.POSTS.iterdir() if d.name.startswith(f"{pid:04d}-"))
            t = _html("local", meta["url"].strip("/") + "/index.html")
            block = t[t.index(f'data-study="{rid}"'):]
            block = block[:block.index("</section>")]
            assert s["data_period"]["ru"] in block and "update__changes" in block and f'href="{C.url_quote(s["report"])}"' in block, rid
            if rid in C.REPORT_IDS:
                assert f'{s["report"]}#methodology' in block
            assert 'class="update"' not in _html("production", meta["url"].strip("/") + "/index.html")
    en = _html("local", "en/dtp-russia/index.html")
    assert 'href="/reports/dtp/?lang=en"' in en


def test_catalogue_cards(builds):
    loc, prod = _html("local", "reports/index.html"), _html("production", "reports/index.html")
    assert loc.count('class="study-card ') == len(STUDIES) == prod.count('class="study-card ')
    assert "study-card__kpis" in loc and "study-card__kpis" not in prod      # key indicators: local only until Stage 21
    for s in STUDIES.values():
        assert s["title"]["ru"] in loc and s["question"]["ru"] in loc
    assert "study-card__articles" in prod and "обновлено" in prod


@pytest.mark.skipif(not HAS_CS2, reason="pinned CS2 build not present")
def test_cs2_pinned_bundle_in_local_build(builds):
    d = C.PROFILES["local"] / "reports" / "cs2-tournament"
    m = cs2.verify()                                                   # manifest pin + every file hash + shared ECharts
    lock = cs2.lock()
    assert m["source_commit"] == lock["source_commit"] and m["bundle_version"] == lock["bundle_version"]
    t = (d / "index.html").read_text(encoding="utf-8")
    assert "cdn." not in t and "<script>" not in t and "<!--" not in t and "script-src 'self'" in t
    assert '<script src="../../assets/vendor/echarts/echarts.min.js"></script>' in t and not (d / "vendor").exists()
    assert 'id="qs-site"' in t and t.count("<title>") == 1 and t.count('name="description"') == 1
    assert '<link rel="alternate" hreflang="en" href="https://q-stat.ru/reports/cs2-tournament/?lang=en">' in t
    src = cs2.bundle_dir()
    for rel in ("data.js", "app.js", "i18n.js", "build.js"):          # data and code copied byte for byte
        assert (d / rel).read_bytes() == (src / rel).read_bytes(), rel
    # Stage 20a, S20-06: the upstream manifest is kept byte for byte as provenance, manifest.json describes the
    # integrated tree that is actually distributed
    assert (d / "upstream-manifest.json").read_bytes() == (src / "manifest.json").read_bytes()
    assert cs2.verify_integrated(d) == []


@pytest.mark.skipif(not HAS_CS2, reason="pinned CS2 build not present")
def test_cs2_pin_rejects_a_changed_file(tmp_path, monkeypatch):
    import shutil
    lock = cs2.lock()
    rel = tmp_path / "release"
    shutil.copytree(cs2.bundle_dir().parent / lock["local_variant"], rel / lock["local_variant"])
    p = rel / lock["local_variant"] / "data.js"
    p.write_bytes(p.read_bytes() + b"\n")
    lk = dict(lock, release_dir=str(rel))
    monkeypatch.setattr(cs2, "lock", lambda: lk)
    with pytest.raises(SystemExit):
        cs2.verify()


def test_cs2_source_pinned_without_data():
    lock = json.loads((C.CONTENT / "cs2_source.json").read_text(encoding="utf-8"))
    assert set(lock["manifests"]) == {"full", "teams-pseudonymized", "aggregated"}
    assert all(len(v) == 64 for v in lock["manifests"].values()) and len(lock["source_commit"]) == 40
    assert lock["local_variant"] == "full"                                  # local only; production stays a card
    assert not list(C.ROOT.joinpath("web", "reports").glob("cs2*"))   # CS2 data are not stored in this repository


def test_production_blocked_reports(builds):
    root = C.PROFILES["production"]
    pol = tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8"))
    for rid in list(C.REPORT_IDS) + ["cs2-tournament"]:
        assert pol["reports"][rid]["mode"] in ("card", "unavailable")
        for lang in ("", "en/"):
            t = _html("production", f"{lang}reports/{rid}/index.html")
            assert "app.js" not in t and "qs-site" not in t and 'class="notice notice--info"' in t
        assert not (root / "reports" / rid / "data").exists() and not (root / "reports" / rid / "app.js").exists()
    assert not (root / "assets" / "vendor").exists() and not (root / "components" / "core.js").exists()
    assert not (root / "_owner").exists()
    sm = _html("production", "sitemap.xml")
    assert "_owner" not in sm and "cs2-tournament/app" not in sm
    for f in ("feed/index.xml", "en/feed/index.xml", "assets/site/search-index.ru.json", "assets/site/search-index.en.json"):
        t = _html("production", f)
        assert "_owner" not in t and "data.js" not in t


def test_owner_images_page_local_only(builds):
    t = _html("local", "_owner/images/index.html")
    assert t.count("<tr><td>") == 5 and "noindex" in t
    for path in ("pbi_coronavirus_main.jpg", "pbi_coronavirus_main2.jpg", "2020/08/main.jpg", "screen_for_logo.jpg", "ChatGPT-Image"):
        assert path in t or C.url_quote(path) in t
    assert "_owner" not in _html("local", "sitemap.xml")


def test_verification_files_not_copied_by_default(builds):
    for prof in ("local", "production"):
        assert not list(C.PROFILES[prof].glob("yandex_*.html")) and not list(C.PROFILES[prof].glob("mailru-*.html"))


def test_shared_settings_code():
    core = (C.WEB / "components" / "core.js").read_text(encoding="utf-8")
    assert "localStorage.getItem('qstat-lang')" in core and "storeLang(patch.lang)" in core
    assert "qstat-lang" in (C.STATIC / "site.js").read_text(encoding="utf-8")
    assert "siteLinks()" in (C.WEB / "components" / "widgets.js").read_text(encoding="utf-8")


def test_both_builds_reproducible(tmp_path):
    for prof in ("local", "production"):
        build(prof, out=tmp_path / f"{prof}-a")
        m1 = (C.DIST / "_build" / prof / "MANIFEST.json").read_text()
        build(prof, out=tmp_path / f"{prof}-b")
        assert m1 == (C.DIST / "_build" / prof / "MANIFEST.json").read_text(), prof
        build(prof)
