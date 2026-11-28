"""Checks of a built site (QSTAT_WEBSITE_ARCHITECTURE §7).

    python -m src.site.check --profile production [--build]

Writes dist/_build/<profile>/check.json and prints a summary; exit code 1 if any error is found.
Errors never print matched secret values — only the type and the file.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import config as C
from . import redirects
from ..common.secrets_scan import scan_text

TEXT = {".html", ".css", ".js", ".json", ".xml", ".txt", ".svg", ".htaccess", ""}
FORBIDDEN_SUFFIX = {".sql", ".php", ".pbix", ".pbit", ".xls", ".xlsx", ".csv", ".log", ".py", ".pyc", ".toml", ".md",
                    ".env", ".ini", ".bak", ".zip", ".7z", ".gz", ".kml", ".kmz", ".rda", ".pdf", ".map", ".cmd", ".bat",
                    # Stage 20c (S20B-02): backups, editor leftovers, local databases
                    ".old", ".orig", ".swp", ".swo", ".tmp", ".save", ".backup", ".sqlite", ".sqlite3", ".db", ".yml",
                    ".yaml", ".rar", ".tgz", ".tar", ".dump", ".sh"}
FORBIDDEN_NAMES = {"wp-config.php", "error_log", "token.json", "credentials.json", ".env", "wp-login.php", "xmlrpc.php",
                   "php_errorlog", "php_error_log", ".DS_Store", "Thumbs.db", ".user.ini"}
FORBIDDEN_PARTS = {"data", "_diagnostics", "tests", "test-results", "_docs", "src", "wp-admin", "wp-includes",
                   "plugins", "themes", "private", "credentials", "originals", "__pycache__", ".git"}
FORBIDDEN_TEXT = {  # strings that must never appear in the production build
    "powerbi_url": re.compile(r"app\.powerbi\.com"),
    "google_sheet": re.compile(r"docs\.google\.com/spreadsheets"),
    "google_maps_profile": re.compile(r"google\.[a-z.]+/maps/contrib"),
    "metrika_when_disabled": re.compile(r"mc\.yandex\.ru|metrika/tag\.js"),
    "local_marker": re.compile(r'class="local-(?:banner|flag)'),
    "wordpress_marker": re.compile(r"wp-json|wp-includes|wp-admin|wp-block-|<!-- wp:"),
}
EXTERNAL_RUNTIME = re.compile(r"""<(?:script|img|iframe|link|source|video|audio|embed|object)\b[^>]*\b(?:src|href)=["'](?:https?:)?//""", re.I)
FETCH_EXTERNAL = re.compile(r"""(?:fetch|import)\(\s*['"](?:https?:)?//""")
PAGE_BUDGET = 150_000      # bytes of HTML per page (images excluded)
FILE_BUDGET = 5_000_000


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs, self.ids, self.meta, self.links, self.title, self._t = [], set(), {}, [], 0, False
        self.lang = None
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.refs.append(("a", a["href"]))
        if tag in ("img", "script", "source") and a.get("src"):
            self.refs.append((tag, a["src"]))
        if tag == "link" and a.get("href"):
            self.links.append(a)
            if a.get("rel") in ("stylesheet", "icon"):
                self.refs.append(("link", a["href"]))
        if tag == "meta":
            k = a.get("name") or a.get("property")
            if k:
                self.meta.setdefault(k, a.get("content", ""))
        if tag == "title":
            self.title += 1


def _target_file(root: Path, path: str) -> Path | None:
    p = root / unquote(path).lstrip("/")
    if p.is_dir():
        for idx in ("index.html", "index.xml"):
            if (p / idx).is_file():
                return p / idx
        return None
    return p if p.is_file() else None


def check(profile: str) -> dict:
    root = C.PROFILES[profile]
    prod = profile in C.PUBLIC_PROFILES          # production and staging: deny-by-default checks
    staging = profile == "staging"
    R = redirects.rules()
    errors, warnings = [], []
    files = sorted(p for p in root.rglob("*") if p.is_file())
    rel = {p: p.relative_to(root).as_posix() for p in files}

    # 1-2: secrets, forbidden files and markers
    for p in files:
        r = rel[p]
        parts = set(r.split("/")[:-1])
        if (p.suffix.lower() in FORBIDDEN_SUFFIX or p.name in FORBIDDEN_NAMES or parts & FORBIDDEN_PARTS
                or p.name.endswith("~") or p.name.startswith(".env")):
            if not (r.startswith("reports/") and p.suffix == ".json") and not (r.startswith("assets/vendor/") and p.suffix in (".md",)):
                errors.append(f"forbidden file: {r}")
        if p.stat().st_size > FILE_BUDGET:
            errors.append(f"file over {FILE_BUDGET} bytes: {r}")
        if p.suffix.lower() in TEXT or p.name == ".htaccess":
            text = p.read_text(encoding="utf-8", errors="replace")
            for name, line in scan_text(text):
                if name == "ipv4_address" and ("vendor" in r or r.startswith("reports/")):
                    continue
                errors.append(f"secret pattern {name}: {r}:{line}")
            if prod:
                for name, rx in FORBIDDEN_TEXT.items():
                    if name == "wordpress_marker" and (r == ".htaccess" or r.startswith("assets/site/search-index")):
                        continue
                    if rx.search(text):
                        errors.append(f"forbidden text {name}: {r}")
            if p.suffix == ".html" and re.search(r"<iframe", text, re.I):
                errors.append(f"iframe in page: {r}")
            if p.suffix == ".js" and FETCH_EXTERNAL.search(text) and "vendor" not in r:
                errors.append(f"external fetch in script: {r}")

    # production: no media without confirmed rights
    if prod:
        site_media = {m["path"]: m for m in json.loads((C.CONTENT / "media_registry.json").read_text(encoding="utf-8"))}
        from .content import Policy
        import tomllib
        pol = Policy("production", tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8")))
        for p in files:
            r = rel[p]
            if r.startswith("wp-content/uploads/"):
                up = r[len("wp-content/uploads/"):]
                ok, why = pol.media_allowed(up, site_media.get(up))
                if not ok:
                    errors.append(f"media without confirmed rights: {r} ({why})")

    # 3-4: links, anchors, SEO tags
    pages = [p for p in files if p.suffix == ".html"]
    ids_cache: dict[Path, set] = {}
    alt_map = {}
    for p in pages:
        r = rel[p]
        text = p.read_text(encoding="utf-8")
        if len(text.encode()) > PAGE_BUDGET and not r.startswith("reports/"):
            warnings.append(f"page over {PAGE_BUDGET} bytes: {r}")
        lp = _Links()
        lp.feed(text)
        ids_cache[p] = lp.ids
        canon = next((l.get("href") for l in lp.links if l.get("rel") == "canonical"), None)
        is_page = 'class="site-header"' in text or 'id="qs-site"' in text   # site pages and integrated reports
        if prod and "<!--" in text:
            errors.append(f"HTML comment in production page: {r}")
        if profile == "production" and is_page and "noindex" in text and r not in ("404.html", "search/index.html", "en/search/index.html"):
            errors.append(f"noindex on a public page: {r}")
        if staging and is_page and "noindex" not in text:
            errors.append(f"staging page without noindex: {r}")
        if is_page:
            if lp.title != 1:
                errors.append(f"title count {lp.title}: {r}")
            for k in ("description", "og:title", "og:description", "og:image", "og:url"):
                if not lp.meta.get(k):
                    errors.append(f"missing meta {k}: {r}")
            if lp.lang not in C.LANGS:
                errors.append(f"bad html lang: {r}")
            if not canon or not canon.startswith("https://") or "://www." in canon:
                errors.append(f"bad canonical: {r}")
            alts = {l["hreflang"]: l["href"] for l in lp.links if l.get("rel") == "alternate" and l.get("hreflang")}
            if alts:
                alt_map[canon] = alts
        for kind, ref in lp.refs:
            if kind != "a" and ref.startswith(("http://", "https://", "//")):
                errors.append(f"external runtime request ({kind}): {r}")
                continue
            if ref.startswith(("http://", "https://", "mailto:", "data:")):
                continue
            u = urlsplit(ref)
            if ref.startswith("#"):
                if unquote(ref[1:]) not in lp.ids:
                    errors.append(f"missing anchor {ref}: {r}")
                continue
            path = u.path if u.path.startswith("/") else "/" + (Path(r).parent / u.path).as_posix().lstrip("./")
            if not u.path:
                continue
            tf = _target_file(root, path)
            if tf is None:
                st, loc = redirects.resolve(path, u.query, R)
                if st == 301 and _target_file(root, loc.split("?")[0]):
                    warnings.append(f"link via redirect {ref} -> {loc}: {r}")
                    continue
                errors.append(f"broken link {ref}: {r}")
                continue
            if u.fragment and tf.suffix == ".html":
                if tf not in ids_cache:
                    lp2 = _Links()
                    lp2.feed(tf.read_text(encoding="utf-8"))
                    ids_cache[tf] = lp2.ids
                if unquote(u.fragment) not in ids_cache[tf] and not str(tf.relative_to(root)).startswith("reports"):
                    errors.append(f"missing anchor {ref}: {r}")
    # hreflang reciprocity
    for canon, alts in alt_map.items():
        for l, h in alts.items():
            if h == canon or h.split("?")[0] == canon:   # reports: one URL, English via ?lang=en
                continue
            back = alt_map.get(h)
            if back is None or canon not in back.values():
                errors.append(f"hreflang not reciprocal: {canon} -> {h}")
        if "x-default" not in alts:
            errors.append(f"hreflang without x-default: {canon}")

    # owner-only and blocked material must not be reachable in production
    if prod:
        for bad in ("_owner", "reports/cs2-tournament/data.js", "reports/cs2-tournament/app.js"):
            if (root / bad).exists():
                errors.append(f"local-only path in production: {bad}")
        for rep in (root / "reports").glob("*/data"):
            errors.append(f"report data in production without a 'full' policy: {rep.relative_to(root).as_posix()}")
    # search index and Open Graph images point to files of this build
    for lang in C.LANGS:
        idx = root / "assets" / "site" / f"search-index.{lang}.json"
        if idx.exists():
            for it in json.loads(idx.read_text(encoding="utf-8")):
                if _target_file(root, urlsplit(it["u"]).path) is None:
                    errors.append(f"search index URL without a page: {it['u']}")
    for p in pages:
        m = re.search(r'property="og:image" content="https?://[^/]+(/[^"]+)"', p.read_text(encoding="utf-8"))
        if m and _target_file(root, m.group(1)) is None:
            errors.append(f"og:image file missing: {rel[p]}")

    # 5: sitemap / robots / feeds
    try:
        sm = ET.parse(root / "sitemap.xml").getroot()
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in sm.findall("s:url/s:loc", ns)]
        for loc in locs:
            if _target_file(root, urlsplit(loc).path) is None:
                errors.append(f"sitemap URL without a page: {loc}")
    except ET.ParseError as e:
        errors.append(f"sitemap.xml not valid XML: {e}")
        locs = []
    robots = (root / "robots.txt").read_text(encoding="utf-8")
    if profile == "production" and "Sitemap: https://" not in robots:
        errors.append("robots.txt does not point to the sitemap")
    if staging:
        if "Disallow: /\n" not in robots:
            errors.append("staging robots.txt does not disallow everything")
        if 'X-Robots-Tag "noindex, nofollow"' not in (root / ".htaccess").read_text(encoding="utf-8"):
            errors.append("staging .htaccess does not send X-Robots-Tag noindex")
    if prod:
        errors += public_inventory_errors(root, profile)
        errors += unapproved_text_errors(root, profile)
    errors += [f"CS2 integrated manifest: {x}" for x in cs2_integrity_errors(root, profile)]   # every profile (S20-06)
    for f in ("feed/index.xml", "en/feed/index.xml"):
        try:
            ch = ET.parse(root / f).getroot().find("channel")
            if ch is None or not ch.findall("item"):
                errors.append(f"empty RSS: {f}")
        except (ET.ParseError, FileNotFoundError) as e:
            errors.append(f"bad RSS {f}: {e}")

    # 7: URL map coverage
    cov = url_map_coverage(root, profile, R)
    for row in cov["errors"]:
        errors.append(row)

    out = {"profile": profile, "files": len(files), "pages": len(pages), "sitemap_urls": len(locs),
           "errors": errors, "warnings": warnings, "url_map": cov["summary"]}
    meta = C.DIST / "_build" / profile
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def cs2_integrity_errors(root: Path, profile: str) -> list:
    """Stage 20e (S20-06): when the profile publishes the interactive CS2 report (local: the pinned build is
    available; public: policy mode = full), the integrated package and its manifest are mandatory and are checked
    against the variant the policy / lock prescribes. Without the interactive report only the study card page
    (reports/cs2-tournament/index.html) may exist; any other file there is checked as an installed package too."""
    import tomllib
    from . import cs2
    from .content import Policy
    pol = Policy(profile, tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8")))
    d = root / "reports" / "cs2-tournament"
    expected = pol.effective_report_mode("cs2-tournament") == "full"
    installed = d.is_dir() and any(f.is_file() and f.relative_to(d).as_posix() != "index.html" for f in d.rglob("*"))
    if not (expected or installed):
        return []
    variant = pol.report_entry("cs2-tournament").get("variant") if pol.production else cs2.lock()["local_variant"]
    if not d.is_dir():
        return ["interactive CS2 report expected by the policy but not installed"]
    return cs2.verify_integrated(d, root, expected_variant=variant)


def public_inventory_errors(root: Path, profile: str) -> list:
    """Every file of a public build must be explained (S20-01, S20-03, S20-08): a page listed in pages.json, a feed /
    sitemap / robots / .htaccess, a generated image of a published item, an approved static or shared file, an
    approved interactive report, an integrated CS2 file listed in its manifest, or media allowed by the policy."""
    import tomllib
    from . import assets
    from .content import Policy
    pol = Policy(profile, tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8")))
    appr = assets.load()
    pages_json = C.DIST / "_build" / profile / "pages.json"
    page_paths = {pg["path"] for pg in json.loads(pages_json.read_text(encoding="utf-8"))} if pages_json.exists() else set()
    page_files = {(pth.lstrip("/") + "index.html") if not pth.endswith(".html") else pth.lstrip("/") for pth in page_paths}
    posts = {}
    for d in C.POSTS.iterdir():
        if (d / "meta.toml").exists():
            mid = tomllib.loads((d / "meta.toml").read_text(encoding="utf-8"))["id"]
            posts[f"post-{mid:04d}"] = pol.effective_post_mode(mid)
    studies = {f.stem for f in C.STUDIES.glob("*.toml")}
    fixed = {"sitemap.xml", "robots.txt", ".htaccess", "feed/index.xml", "en/feed/index.xml", "assets/og/site.png",
             "assets/site/favicon.svg", "assets/site/logo.png", "assets/site/search-index.ru.json", "assets/site/search-index.en.json"}
    fixed |= {"assets/site/" + x for x in appr["static"]} | set(appr["shared"])
    interactive = [rid for rid in list(C.REPORT_IDS) + ["cs2-tournament"] if pol.report_mode(rid) == "full"]
    if interactive:
        fixed |= set(appr["interactive"])
    for rid in interactive:   # both approved parts of the report (Stage 20c: technical + materials)
        fixed |= assets.approved_report_paths(appr).get(rid, set())
    cs2_dir = root / "reports" / "cs2-tournament"
    cs2_files = set()
    if pol.report_mode("cs2-tournament") == "full" and (cs2_dir / "manifest.json").exists():
        cs2_files = {"reports/cs2-tournament/" + k for k in json.loads((cs2_dir / "manifest.json").read_text(encoding="utf-8"))["files"]}
        cs2_files.add("reports/cs2-tournament/manifest.json")
    errors = [f"permission conflict: {e}" for e in assets.permission_errors(appr)]   # Stage 20e, S20-01
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        r = f.relative_to(root).as_posix()
        if r in fixed or r in page_files or r in cs2_files or r.startswith("wp-content/uploads/"):
            continue
        m = re.fullmatch(r"assets/(covers|og)/(post-\d{4}|study-[\w-]+)\.(svg|png)", r)
        if m:
            key = m.group(2)
            if key.startswith("post-") and posts.get(key, "hidden") != "hidden":
                continue
            if key.startswith("study-") and key[6:] in studies:
                continue
            errors.append(f"derived file of an unpublished item: {r}")
            continue
        errors.append(f"unexplained file in public build: {r}")
    return errors


def unapproved_text_errors(root: Path, profile: str) -> list:
    """Texts that the policy keeps out of this profile must not appear in ANY output file (S20-04): the 2026 update
    blocks, changes and data period (WEB-B10) and the key indicators of the study cards."""
    import tomllib
    from .content import Policy
    pol = Policy(profile, tomllib.loads((C.SITE / "publication_policy.toml").read_text(encoding="utf-8")))
    banned = []
    for f in C.STUDIES.glob("*.toml"):
        st = tomllib.loads(f.read_text(encoding="utf-8"))
        for lang in C.LANGS:
            if not pol.update_blocks():
                banned += [st["update"][lang]] + list(st.get("changes", {}).get(lang, []))
                banned.append(st.get("data_period", {}).get(lang, ""))   # S20-04 (Stage 20c): also the data period
            if not pol.study_kpis():
                shown = " ".join([st["title"][lang], st["question"][lang], " ".join(st["sources"][lang]), st["geography"][lang], st["period"]])
                banned += [k for k in st.get("kpis", {}).get(lang, []) if k not in shown and any(ch.isdigit() for ch in k)]
    banned = [b for b in banned if b and len(b) > 12]
    errors = []
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".xml", ".js", ".txt"):
            t = f.read_text(encoding="utf-8", errors="replace")
            for b in banned:   # plain, JSON-escaped (both forms) and HTML-escaped (Stage 20c)
                if any(v in t for v in (b, json.dumps(b, ensure_ascii=False)[1:-1], json.dumps(b)[1:-1], html.escape(b))):
                    errors.append(f"text withheld by the policy found in {f.relative_to(root).as_posix()}: {b[:40]}…")
    return errors


def url_map_coverage(root: Path, profile: str, R: dict | None = None) -> dict:
    """Classify every Stage 17 URL-map row against the build. Rows withheld by the publication policy are
    reported, not errors (deny by default)."""
    R = R or redirects.rules()
    rows = json.loads(C.URL_MAP.read_text(encoding="utf-8"))
    summary: dict[str, int] = {}
    errs = []

    def bump(k):
        summary[k] = summary.get(k, 0) + 1

    for r in rows:
        h, t = r["handling"], r["type"]
        old = r["old_url"]
        u = urlsplit(old.replace("*", "x"))
        path, q = unquote(u.path), u.query
        if t == "host":
            bump("host: commented template (WEB-O)")
            continue
        if t == "webmaster verification":
            bump("webmaster verification: not copied (owner decision)")
            continue
        if h in ("keep", "keep_rewrite", "new"):
            target = unquote(urlsplit(r["new_url"]).path)
            if _target_file(root, target):
                bump(f"{h}: served")
            elif redirects.resolve(target, "", R)[0] == 301 and _target_file(root, redirects.resolve(target, "", R)[1]):
                bump(f"{h}: redirected by decision (WEB-D3 date of the DTP article)")
            elif t.startswith("media"):
                bump(f"{h} media: withheld by policy (404)")
            elif t == "interactive report" or target.startswith("/reports/"):
                errs.append(f"url map: report URL missing {target}") if not _target_file(root, target) else None
            else:
                errs.append(f"url map: {h} URL not served: {target}")
        elif h == "redirect_301":
            st, loc = redirects.resolve(path, q, R)
            if st != 301:
                errs.append(f"url map: no redirect for {old}")
            elif _target_file(root, loc.split("?")[0]) is None:
                errs.append(f"url map: redirect target missing {old} -> {loc}")
            else:
                bump("redirect_301: ok")
        elif h == "gone_410":
            st, _ = redirects.resolve(path, q, R)
            if t.startswith("media"):
                if _target_file(root, path):
                    bump("media (was 410): served — rights allowed")
                else:
                    bump("media (was 410): 404 until rights are confirmed")
            elif st == 410:
                bump("gone_410: ok")
            else:
                errs.append(f"url map: expected 410 for {old}")
        elif h == "drop_404":
            if _target_file(root, path):
                errs.append(f"url map: dropped file is served {path}")
            else:
                bump("drop_404: ok")
    return {"summary": dict(sorted(summary.items())), "errors": errs}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["local", "production", "staging", "all"], default="production")
    ap.add_argument("--build", action="store_true", help="rebuild the profile first")
    ap.add_argument("--base-url", default=C.BASE_URL, help="with --build: site URL (e.g. the staging subdomain)")
    a = ap.parse_args(argv)
    rc = 0
    for prof in (["local", "production"] if a.profile == "all" else [a.profile]):
        if a.build:
            from .build import build
            build(prof, a.base_url)
        res = check(prof)
        print(f"[{prof}] files {res['files']}, pages {res['pages']}, sitemap {res['sitemap_urls']}: "
              f"{len(res['errors'])} error(s), {len(res['warnings'])} warning(s)")
        for e in res["errors"][:40]:
            print("  ERROR", e)
        for k, v in res["url_map"].items():
            print(f"  url map — {k}: {v}")
        rc |= 1 if res["errors"] else 0
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
