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
    """The one public build (dist/site) and its staging variant (Stage 21b)."""
    return {"production": build("production"), "staging": build("staging")}


PUTYOVKA = (85, 123)   # team «Путёвка»: the owner confirmed the rights and the publication of the names (Stage 21a)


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


# The one permitted mention of a team member's name outside posts 85/123: the owner's own name as the author of the
# cover credit (site.toml [author], spelling given by the owner on 03.12.2026). Only these two exact lines inside the
# [author] table are exempt; any other value, key or table — including [author].project_* — is still checked.
AUTHOR_NAME_LINES = ('ru = "Алексей Федорищев"', 'en = "Aleksei Fedorishchev"')


def _without_author_name(text: str) -> str:
    start = text.index("\n[author]\n")
    end = text.find("\n[", start + 1)
    end = len(text) if end < 0 else end
    lines = text[start:end].split("\n")
    for allowed in AUTHOR_NAME_LINES:
        assert lines.count(allowed) == 1, f"[author] must contain exactly one line {allowed!r}"
    kept = [ln for ln in lines if ln not in AUTHOR_NAME_LINES]
    return text[:start] + "\n".join(kept) + text[end:]


def test_author_exception_is_narrow():
    """The exemption hides only the two approved name lines; the owner's name anywhere else is still caught."""
    text = (C.CONTENT / "site.toml").read_text(encoding="utf-8")
    assert not _tokens(_without_author_name(text)) & TEAM_TOKEN_HASHES
    surname = AUTHOR_NAME_LINES[0].split()[-1].strip('"')
    tampered = [
        text.replace('project_ru = "Проект Q-Stat"', f'project_ru = "Проект {surname}"'),          # other key of [author]
        text.replace("\n[author]\n", f'\n[author]\nco = "{surname}"\n', 1),                          # extra key
        text.replace('ru = "Независимая аналитика открытых данных"', f'ru = "{surname}"', 1),      # another table
        text + f'\n[extra]\nru = "{surname}"\n',                                                     # appended table
    ]
    for t in tampered:
        assert t != text
        assert _tokens(_without_author_name(t)) & TEAM_TOKEN_HASHES
    with pytest.raises(AssertionError):                       # a changed author line is not exempt either
        _without_author_name(text.replace(AUTHOR_NAME_LINES[0], 'ru = "Алексей Федорищев и другие"'))


def test_team_names_only_for_the_confirmed_team():
    """Names of team members appear only in the articles of the team whose rights the owner confirmed (85, 123);
    the 2020 hackathon teams keep role labels (Q6)."""
    allowed = {_meta()[pid] for pid in PUTYOVKA}
    for f in list(C.POSTS.rglob("*")) + list(C.CONTENT.glob("*.toml")) + list(C.STUDIES.glob("*.toml")):
        if f.is_file() and f.parent not in allowed:
            text = f.read_text(encoding="utf-8")
            if f == C.CONTENT / "site.toml":
                text = _without_author_name(text)
            assert not _tokens(text) & TEAM_TOKEN_HASHES, f.name
    for pid in (270, 282):
        m = tomllib.loads((_meta()[pid] / "meta.toml").read_text(encoding="utf-8"))
        assert m["team_names_withheld"] >= 3
    for pid in PUTYOVKA:
        m = tomllib.loads((_meta()[pid] / "meta.toml").read_text(encoding="utf-8"))
        assert "team_names_withheld" not in m


def test_name_check_is_effective():
    t = (_meta()[85] / "body.ru.html").read_text(encoding="utf-8")
    assert _tokens(t) & TEAM_TOKEN_HASHES  # the hashes do detect the names (published for team «Путёвка»)


def test_withheld_and_restored_links_in_committed_text():
    for f in C.POSTS.rglob("body.*.html"):
        t = f.read_text(encoding="utf-8")
        assert "docs.google.com/spreadsheets" not in t, f                     # hs-duels sheets (A9 / Q7)
        if "facebook.com/" in t or "vk.com/" in t:
            assert f.parent == _meta()[74], f                                # only the owner's profiles on «About»
        if re.search(r"google\.[a-z.]+/maps", t):
            assert f.parent in (_meta()[199], _meta()[250]), f               # public maps restored (owner, Stage 21a)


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
    for prof in ("production", "staging"):
        res = check(prof)
        assert res["errors"] == [], res["errors"][:10]


def test_all_historical_urls_exist(builds):
    for prof in ("production", "staging"):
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
    assert "Disallow: /\n" in (C.PROFILES["staging"] / "robots.txt").read_text(encoding="utf-8")


def test_search_index(builds):
    for lang in C.LANGS:
        idx = json.loads((C.PROFILES["production"] / "assets" / "site" / f"search-index.{lang}.json").read_text(encoding="utf-8"))
        urls = {i["u"] for i in idx}
        assert len([i for i in idx if i.get("k") == "study"]) == len(list(C.STUDIES.glob('*.toml')))
        assert any(("мультимер" if lang == "ru" else "multimeasure") in i["x"] for i in idx)
        assert "/dtp-russia/" in urls or "/en/dtp-russia/" in urls


def test_public_build_contents(builds):
    """One public build: all nine reports, only the listed old-site images, no local-only material."""
    root = C.PROFILES["production"]
    pub = tomllib.loads((C.SITE / "publish.toml").read_text(encoding="utf-8"))
    copied = sorted(p.relative_to(root / "wp-content" / "uploads").as_posix() for p in (root / "wp-content" / "uploads").rglob("*") if p.is_file())
    assert copied == sorted(pub["media"]["files"])
    for rid in C.REPORT_IDS:
        assert (root / "reports" / rid / "app.js").exists(), rid
    assert not (root / "_owner").exists() and not list(root.rglob("*local-flag*"))
    for f in root.rglob("*.html"):
        assert 'class="local-' not in f.read_text(encoding="utf-8"), f
    for slug in ("lod2020-final", "lod2020-gazprombank"):                    # role labels, no names (Q6)
        t = (root / slug / "index.html").read_text(encoding="utf-8")
        assert not _tokens(t) & TEAM_TOKEN_HASHES and "Участник 1" in t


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
    for prof in ("production", "staging"):
        for f in C.PROFILES[prof].rglob("*.html"):
            assert "mc.yandex" not in f.read_text(encoding="utf-8")
        assert not (C.PROFILES[prof] / "assets" / "site" / "consent.js").exists()
    import src.site.build as B
    site_dir = tmp_path / "site"
    shutil.copytree(C.SITE, site_dir)
    (site_dir / "analytics.toml").write_text('[metrika]\nenabled = true\ncounter_id = ""\n', encoding="utf-8")
    monkeypatch.setattr(C, "SITE", site_dir)
    with pytest.raises(SystemExit):
        B._analytics(None, "production")


def test_study_order_rule(builds):
    """Studies on the home page and in the catalogue (RU and EN) follow one rule (REPORT_DESIGN_STANDARD §3.5):
    updating, periodic, completed, archive; inside a group the most recent data first."""
    import re as _re
    from src.site import content as CT
    studies = CT.load("production").studies
    ids = [s["id"] for s in studies]
    assert ids[0] == "almaty-air" and ids[-1] == "voting2018"
    ranks = [CT.UPDATE_STATUSES.index(s["update_status"]) for s in studies]
    assert ranks == sorted(ranks)
    for a, b in zip(studies, studies[1:]):
        if a["update_status"] == b["update_status"]:
            assert CT.data_actual_key(a["data_actual"]) >= CT.data_actual_key(b["data_actual"]), (a["id"], b["id"])
    out = C.PROFILES["production"]          # built by the `builds` fixture
    for page in ("index.html", "en/index.html", "reports/index.html", "en/reports/index.html"):
        html = (out / page).read_text(encoding="utf-8")
        seen = []
        for m in _re.finditer(r'href="/reports/([A-Za-z0-9-]+)/', html):
            if m.group(1) in ids and m.group(1) not in seen:
                seen.append(m.group(1))
        assert seen and seen == [i for i in ids if i in seen], (page, seen)
        assert seen[0] == "almaty-air", page
