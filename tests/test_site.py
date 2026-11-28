"""Stage 18: static website — migration, builds, routes, SEO, policy (no browser; see tests/e2e/test_site_ui.py)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from src.site import config as C
from src.site import redirects
from src.site.build import build
from src.site.check import check
from src.site.htmlclean import clean, plain_text

ROOT = C.ROOT
REGISTRY = [r for r in json.loads(C.REGISTRY.read_text(encoding="utf-8")) if r["type"] in ("post", "page")]
HAS_ARCHIVE = C.DUMP.exists()
# SHA-256 prefixes of name tokens of hackathon team members (names themselves are never stored in the repository)
TEAM_TOKEN_HASHES = {
    "05b7bb101a5cdec5", "10c0f64e8d7f1ee3", "1f29f2d29f02f260", "29edfaeda08ea3e2", "38bf34fa8a3d04b7", "3ddbe7926d15763d",
    "4dc583ca204d60e6", "53ace7b91a7158ea", "814e2ae0398348d9", "82bfaf56f3d1ab26", "8398ebf266cbf15e", "8487a6325840958d",
    "8562b222d8ec8997", "863b35fc57f16b0b", "90e61fd0c8a40f52", "934fa839d5319e54", "96239babaf0c31c8", "9999116ec6e1052e",
    "9a0f9cedc4487146", "9b3c677c5b39217f", "9cbb0aeda3d54683", "9f2a08fde416cef2", "a88b8c642e112980", "aa1a3b965e27293c",
    "bd0aa0d5df7bb10d", "be4b542241be62fe", "c08a1749f1845568", "c69204b931bd05d6", "d217e1716cb7b36f", "d85862e44d1a2f6f",
    "dc7a385c6b8ca0e4", "df87b787d0028b62", "e2d279cba45ada22", "e8cb799469e61fc8", "e9c61da384f671fa", "ef68415e6cc21b8d",
    "ef9d5b2b10fedb7c", "f08b78b59043a13a",
}


def _tokens(text: str) -> set:
    return {hashlib.sha256(w.lower().encode()).hexdigest()[:16] for w in re.findall(r"[A-Za-zА-Яа-яЁё]{3,}", text)}


def _meta() -> dict:
    return {tomllib.loads((d / "meta.toml").read_text(encoding="utf-8"))["id"]: d for d in C.POSTS.iterdir()}


@pytest.fixture(scope="module")
def builds():
    out = {p: build(p) for p in ("local", "production")}
    return out


# ------------------------------------------------------------------ content migration
def test_all_20_items_migrated():
    meta = _meta()
    assert sorted(meta) == sorted(r["source_id"] for r in REGISTRY) and len(meta) == 20
    for r in REGISTRY:
        m = tomllib.loads((meta[r["source_id"]] / "meta.toml").read_text(encoding="utf-8"))
        assert m["title"]["ru"] == r["title"]["ru"]
        assert m["languages"] == [l for l in C.LANGS if l in r["languages"]]
        assert m["categories"] == r["categories"]
        assert m["url"] == "/" + unquote(r["slug"]) + "/"
        for lang in m["languages"]:
            assert (meta[r["source_id"]] / f"body.{lang}.html").stat().st_size > 300


def test_original_text_preserved():
    comp = json.loads((C.CONTENT / "legacy" / "migration_comparison.json").read_text(encoding="utf-8"))
    assert len(comp) == 38  # 20 items, 18 of them in two languages
    assert all(c["original_identical_ignoring_spaces"] for c in comp)
    for c in comp:  # the committed text differs only where names/links are withheld
        assert c["committed_chars"] >= 0.9 * c["original_chars"], c


@pytest.mark.skipif(not HAS_ARCHIVE, reason="local archive not present")
def test_migration_is_deterministic():
    from src.site.migrate import migrate
    assert migrate(write=False)["changed"] == []


def test_no_machine_translation_for_ru_only():
    meta = _meta()
    for pid in (387, 415):
        assert not (meta[pid] / "body.en.html").exists()
        m = tomllib.loads((meta[pid] / "meta.toml").read_text(encoding="utf-8"))
        assert m["languages"] == ["ru"] and "en" not in m["title"]


def test_dates_and_dtp_first_revision():
    meta = _meta()
    for r in REGISTRY:
        m = tomllib.loads((meta[r["source_id"]] / "meta.toml").read_text(encoding="utf-8"))
        assert m["published_cms"] == r["published_local"] and m["modified"] == r["modified_local"]
        if r["source_id"] == 1:
            assert m["published"].startswith("2018-08-25") and "2016-05-10" in m["date_note"]
        else:
            assert m["published"] == r["published_local"]


def test_powerbi_embeds_replaced_and_inventoried():
    emb = json.loads((C.CONTENT / "legacy" / "powerbi_embeds.json").read_text(encoding="utf-8"))
    allem = [e for x in emb for e in x["embeds"]]
    assert len(allem) == 28 and len({e["key_prefix"] for e in allem}) == 15   # 27 iframes + 1 embed code shown as text
    assert all(len(e["key_prefix"]) == 8 for e in allem)
    for f in list(C.POSTS.rglob("*.html")) + list(C.CONTENT.rglob("*.json")):
        t = f.read_text(encoding="utf-8")
        assert "powerbi.com/view" not in t and "<iframe" not in t, f


def test_team_names_withheld_in_repository_content():
    for f in list(C.POSTS.rglob("*")) + list(C.CONTENT.glob("*.toml")) + list(C.STUDIES.glob("*.toml")):
        if f.is_file():
            assert not _tokens(f.read_text(encoding="utf-8")) & TEAM_TOKEN_HASHES, f.name
    for pid in (85, 123, 270, 282):
        m = tomllib.loads((_meta()[pid] / "meta.toml").read_text(encoding="utf-8"))
        assert m["team_names_withheld"] >= 3


@pytest.mark.skipif(not (C.ORIGINALS / "0270").exists(), reason="local full-text layer not present")
def test_name_check_is_effective_on_originals():
    t = (C.ORIGINALS / "0270" / "body.ru.html").read_text(encoding="utf-8")
    assert _tokens(t) & TEAM_TOKEN_HASHES  # the hashes do detect the names in the local full text


def test_withheld_links_in_committed_text():
    for f in C.POSTS.rglob("body.*.html"):
        t = f.read_text(encoding="utf-8")
        assert "docs.google.com/spreadsheets" not in t and "facebook.com/" not in t and "vk.com/" not in t, f
        assert not re.search(r"google\.[a-z.]+/maps", t), f


PBI = "https://app.powerbi" + ".com/view" + "?r=abc"   # split so that the secrets scanner does not flag the fixture


def test_cleaner_whitelist():
    raw = ('<!-- wp:paragraph --><p style="color:red" onclick="x()">Текст <script>alert(1)</script><span class="a">ok</span></p>'
           '<div><iframe src="' + PBI + '"></iframe></div><img src="http://q-stat.ru/wp-content/uploads/2019/11/s1.jpg" class="wp-image-1">')
    res = clean(raw, lambda h: (h, None), lambda s: "/x.jpg")
    assert "<script" not in res.html and "onclick" not in res.html and "style=" not in res.html and "<iframe" not in res.html
    assert '<div class="qs-legacy-embed" data-embed="1"></div>' in res.html and res.embeds == [PBI]
    assert plain_text(res.html) == "Текст ok"


# ------------------------------------------------------------------ builds
def test_builds_pass_checks(builds):
    for prof in ("local", "production"):
        res = check(prof)
        assert res["errors"] == [], res["errors"][:10]


def test_all_historical_urls_exist(builds):
    for prof in ("local", "production"):
        root = C.PROFILES[prof]
        for r in REGISTRY:
            slug = unquote(r["slug"])
            assert (root / slug / "index.html").exists(), (prof, slug)
            if "en" in r["languages"]:
                assert (root / "en" / slug / "index.html").exists(), (prof, slug)
        for p in ("index.html", "en/index.html", "404.html", "sitemap.xml", "robots.txt", "feed/index.xml", "en/feed/index.xml",
                  "reports/index.html", "articles/index.html", "archive/index.html", "search/index.html", "methodology/index.html",
                  "about/index.html", "category/powerbi/index.html", "2019/11/index.html", "2021/index.html", ".htaccess"):
            assert (root / p).exists(), (prof, p)


def test_cyrillic_urls_physical_and_canonical(builds):
    root = C.PROFILES["production"]
    slug = "разработка-интерактивного-дашборда"
    html = (root / slug / "index.html").read_text(encoding="utf-8")
    assert f'<link rel="canonical" href="https://q-stat.ru{C.url_quote("/" + slug + "/")}">' in html
    assert "%d1%80%d0%b0" in html  # lower-case percent-encoding, as WordPress published it


def test_categories_and_archives(builds):
    root = C.PROFILES["production"]
    t = (root / "category" / "powerbi" / "index.html").read_text(encoding="utf-8")
    for slug in ("time-period-selection", "comparison-of-time-periods", "creating-multimeasure-in-power-bi",
                 "creating-a-table-using-multimeasures", "power-query-regexp", "date-total-vs-by-day"):
        assert f'href="/{slug}/"' in t
    assert 'href="/dtp-russia/"' in (root / "2018" / "08" / "index.html").read_text(encoding="utf-8")
    assert not (root / "2016").exists() and not (root / "category" / "uncategorized").exists()


def test_seo_tags_on_article(builds):
    t = (C.PROFILES["production"] / "coronavirus-2019-ncov" / "index.html").read_text(encoding="utf-8")
    for s in ('<link rel="canonical" href="https://q-stat.ru/coronavirus-2019-ncov/">',
              '<link rel="alternate" hreflang="ru" href="https://q-stat.ru/coronavirus-2019-ncov/">',
              '<link rel="alternate" hreflang="en" href="https://q-stat.ru/en/coronavirus-2019-ncov/">',
              '<link rel="alternate" hreflang="x-default"', 'property="og:title"', 'property="og:description"',
              'property="og:image" content="https://q-stat.ru/assets/og/post-0199.png"', 'property="og:type" content="article"',
              'article:published_time" content="2020-01-26T23:14:43+10:00"', '<html lang="ru">'):
        assert s in t, s
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', t).group(1))
    assert ld["@type"] == "BlogPosting" and ld["datePublished"].startswith("2020-01-26") and ld["inLanguage"] == "ru"


def test_sitemap_rss_robots(builds):
    root = C.PROFILES["production"]
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text for e in ET.parse(root / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
    assert "https://q-stat.ru/" in locs and "https://q-stat.ru/en/dtp-russia/" in locs
    assert not any("/search/" in l or "404" in l for l in locs)
    items = ET.parse(root / "feed" / "index.xml").getroot().findall("channel/item")
    assert len(items) >= 15
    assert "Sitemap: https://q-stat.ru/sitemap.xml" in (root / "robots.txt").read_text(encoding="utf-8")
    assert "Disallow: /" in (C.PROFILES["local"] / "robots.txt").read_text(encoding="utf-8")


def test_search_index(builds):
    for lang in C.LANGS:
        idx = json.loads((C.PROFILES["local"] / "assets" / "site" / f"search-index.{lang}.json").read_text(encoding="utf-8"))
        urls = {i["u"] for i in idx}
        assert len([i for i in idx if i.get("k") == "study"]) == 9
        assert any(("мультимер" if lang == "ru" else "multimeasure") in i["x"] for i in idx)
        assert "/dtp-russia/" in urls or "/en/dtp-russia/" in urls


def test_production_deny_by_default(builds):
    root = C.PROFILES["production"]
    assert not (root / "wp-content").exists()                # no screenshot or photo without confirmed rights
    assert not list(root.glob("reports/*/app.js"))           # no interactive report before Stage 19-21 decisions
    assert not (root / "reports" / "cs2-tournament" / "data").exists()
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".xml"):
            t = f.read_text(encoding="utf-8")
            assert not _tokens(t) & TEAM_TOKEN_HASHES, f
    card = (root / "lod2020-final" / "index.html").read_text(encoding="utf-8")
    assert "Наша команда" not in card and "card_note_post" not in card
    pol = tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8"))
    assert pol["production_ready"] is False and pol["defaults"]["media_rights"] == []


def test_local_build_flags_and_full_text(builds):
    root = C.PROFILES["local"]
    assert (root / "reports" / "waste" / "index.html").exists()
    t = (root / "lod2020-final" / "index.html").read_text(encoding="utf-8")
    assert 'class="local-flag-block"' in t and 'noindex, nofollow' in t
    assert (root / "wp-content" / "uploads" / "2020" / "01" / "pbi04_s1.jpg").exists()
    copied = {p.relative_to(root / "wp-content" / "uploads").as_posix() for p in (root / "wp-content" / "uploads").rglob("*") if p.is_file()}
    reg = {m["path"]: m for m in json.loads((C.CONTENT / "media_registry.json").read_text(encoding="utf-8"))}
    review = tomllib.loads((C.CONTENT / "media_review.toml").read_text(encoding="utf-8"))["files"]
    owner_page = {p for p, v in review.items() if v["recommendation"] == "ok-after-owner-confirms"}   # local review page (Stage 19)
    assert copied <= {p for p, m in reg.items() if m["copy_local"]} | owner_page   # never the whole uploads


def test_media_registry_covers_all_uploads():
    reg = json.loads((C.CONTENT / "media_registry.json").read_text(encoding="utf-8"))
    assert len(reg) == 308 and len([m for m in reg if m["kind"] == "original"]) == 39
    third = [m for m in reg if m["rights"] == "third_party_unverified" and m["kind"] == "original"]
    assert len(third) == 6 and not any(m["copy_local"] for m in third)


def test_reproducible_build(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    build("production", out=a)
    m1 = (C.DIST / "_build" / "production" / "MANIFEST.json").read_text()
    build("production", out=b)
    m2 = (C.DIST / "_build" / "production" / "MANIFEST.json").read_text()
    assert m1 == m2
    build("production")  # restore the default output


# ------------------------------------------------------------------ routes
URL_ROWS = json.loads(C.URL_MAP.read_text(encoding="utf-8"))


def test_redirects_cover_url_map_and_do_not_loop():
    R = redirects.rules()
    for r in URL_ROWS:
        if r["handling"] != "redirect_301" or r["type"] == "host":
            continue
        u = urlsplit(r["old_url"].replace("*", "x"))
        st, loc = redirects.resolve(u.path, u.query, R)
        assert st == 301, r["old_url"]
        st2, _ = redirects.resolve(loc.split("?")[0], "", R)
        assert st2 == 0, (r["old_url"], loc)   # one hop, no chains or loops


def test_410_only_for_wordpress_internals():
    R = redirects.rules()
    assert R["media_410_reclassified_404"] == 132
    for r in URL_ROWS:
        u = urlsplit(r["old_url"].replace("*", "x"))
        st, _ = redirects.resolve(u.path, u.query, R)
        if r["type"].startswith("media") or r["handling"] in ("keep", "keep_rewrite", "new"):
            assert st != 410, r["old_url"]
    for p in ("/wp-login.php", "/wp-admin/", "/xmlrpc.php", "/wp-json/wp/v2/users", "/error_log", "/u946446_q-stat.sql",
              "/wp-config.php", "/comments/feed/"):
        assert redirects.resolve(p)[0] == 410, p


def test_htaccess_template():
    h = redirects.htaccess(redirects.rules())
    active = [l for l in h.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    # no unconfirmed forced HTTPS: host rules exist only inside <IfDefine QSTAT_HOST_RULES>, which is defined on the
    # local Apache stand (Stage 20a, S20-02) and not on the hosting
    outside, depth = [], 0
    for l in active:
        if l.strip().startswith("<IfDefine QSTAT_HOST_RULES>"):
            depth += 1
        elif l.strip().startswith("</IfDefine>") and depth:
            depth -= 1
        elif not depth:
            outside.append(l)
    assert not any("X-Forwarded-Proto" in l or "%{HTTPS}" in l for l in outside)
    assert "<IfDefine QSTAT_HOST_RULES>" in h
    assert "RewriteRule ^выборы-и-фальсификация-приморский-кр/?$ https://q-stat.ru/elections-and-rigging-2018/ [R=301,L,NE]" in h
    assert "RewriteRule ^reports/cs2-tournament$ https://q-stat.ru/reports/cs2-tournament/ [R=301,L,NE]" in h
    assert "ErrorDocument 404 /404.html" in h and "Options -Indexes" in h
    for l in active:
        if "RewriteRule" in l and "[R=301" in l:
            assert " https://q-stat.ru/" in l or "https://q-stat.ru%{REQUEST_URI}" in l or "https://%{HTTP_HOST}" in l or "?q=%2" in l, l   # absolute https targets


def test_local_server_routes(builds):
    import threading
    import urllib.request
    import urllib.error
    from src.site.serve import make_server
    srv = make_server(C.PROFILES["production"])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(NoRedirect)

    def get(path):
        try:
            r = op.open(base + path)
            return r.status, r.headers.get("Location"), r.headers.get("Content-Type")
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Location"), e.headers.get("Content-Type")
    try:
        assert get("/")[0] == 200
        assert get("/hello-world/")[:2] == (301, "/dtp-russia/")
        assert get("/?p=177")[:2] == (301, "/creating-a-table-using-multimeasures/")
        assert get(C.url_quote("/выборы-и-фальсификация-приморский-кр/"))[0] == 301
        assert get(C.url_quote("/разработка-интерактивного-дашборда/"))[0] == 200
        assert get("/wp-login.php")[0] == 410
        assert get("/no-such-page/")[0] == 404
        assert get("/reports")[:2] == (301, "/reports/")
        st, _, ct = get("/feed/")
        assert st == 200 and "rss" in ct
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ analytics
def test_metrika_off_by_default_and_guarded(tmp_path, monkeypatch, builds):
    cfg = tomllib.loads((C.SITE / "analytics.toml").read_text(encoding="utf-8"))
    assert cfg["metrika"]["enabled"] is False and cfg["metrika"]["counter_id"] == ""
    for prof in ("local", "production"):
        for f in C.PROFILES[prof].rglob("*.html"):
            assert "mc.yandex" not in f.read_text(encoding="utf-8")
        assert not (C.PROFILES[prof] / "assets" / "site" / "metrika.js").exists()
    import src.site.build as B
    site_dir = tmp_path / "site"
    shutil.copytree(C.SITE, site_dir)
    (site_dir / "analytics.toml").write_text('[metrika]\nenabled = true\ncounter_id = ""\n', encoding="utf-8")
    monkeypatch.setattr(C, "SITE", site_dir)
    with pytest.raises(SystemExit):
        B._analytics(None, "production")
