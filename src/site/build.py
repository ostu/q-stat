"""Build the Q-Stat static site — one public build (Stage 21b, QSTAT_SIMPLIFIED_BUILD_PLAN).

    python -m src.site.build                                          # -> dist/site (the site; also the local preview)
    python -m src.site.build --profile staging --base-url https://new.q-stat.ru   # -> dist/staging
    python -m src.site.build --profile all

Input is public content only: site/ (texts, static files, prepared images in site/media), web/ (reports and shared
assets) and the pinned CS2 package (checked against its pin). The archive, raw and private data are never read.
Staging is the same content with the test-subdomain settings: robots Disallow, noindex, X-Robots-Tag, Basic Auth.
The build writes into an empty temporary folder and replaces the output folder only when everything succeeded.
It is deterministic: same content -> byte-identical files (MANIFEST.json lists SHA-256 of every file).
Build reports go to dist/_build/<profile>/, outside the web root.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tomllib
from email.utils import format_datetime
from html import escape as E
from pathlib import Path

from . import config as C
from . import boundary, covers, redirects, reports, study_covers
from .content import load, published_view
from .htmlclean import plain_text
from .render import Renderer, excerpt


def search_index(r: Renderer, lang: str) -> list:
    site = r.site
    out = []
    for p in r.visible_posts(pages=True):
        l = lang if lang in p.langs else "ru"
        mode = r.post_mode(p)
        text = plain_text(p.body[l]) if mode == "text" else ""
        study = site.study(p.study)
        out.append({
            "t": p.title(lang), "u": C.url_quote(p.path(l)), "d": p.published.date().isoformat(), "l": l,
            "c": [r.topic_name(c, lang) for c in p.categories if c != "uncategorized"],
            "s": study["title"][lang] if study else "", "x": text[:8000],
            "e": excerpt(p.body[l], 200) if mode == "text" else r.t(lang, "card_note_post"),
        })
    for s in site.studies:
        target, _ = r.study_target(s, lang)
        out.append({"t": s["title"][lang], "u": target, "d": "", "l": lang, "c": [], "s": s["title"][lang],
                    "x": " ".join(study_search_text(site, s, lang)), "e": s["question"][lang], "k": "study"})
    return out


def study_search_text(site, s, lang) -> list:
    """Searchable text of a study = the fields of its allowed view (content.study_view, S20-04): the 2026 update
    texts and the data period only when update blocks are allowed (WEB-B10), key indicators only with study_kpis."""
    parts = [s["question"][lang], " ".join(s["sources"][lang]), s["geography"][lang], s["period"]]
    if "update" in s:
        parts.append(s["update"][lang])
    parts += [" ".join(s.get("changes", {}).get(lang, [])), s.get("data_period", {}).get(lang, ""),
              " ".join(s.get("kpis", {}).get(lang, []))]
    return [x for x in parts if x]


def rss(r: Renderer, lang: str) -> str:
    posts = [p for p in r.visible_posts() if lang in p.langs][:20]
    items = []
    for p in posts:
        url = r.abs(p.path(lang))
        desc = excerpt(p.body[lang], 300) if r.post_mode(p) == "text" else r.t(lang, "card_note_post")
        cats = "".join(f"<category>{E(r.topic_name(c, lang))}</category>" for c in p.categories if c != "uncategorized")
        items.append(f"<item><title>{E(p.title(lang))}</title><link>{E(url)}</link><guid isPermaLink=\"true\">{E(url)}</guid>"
                     f"<pubDate>{format_datetime(p.published)}</pubDate>{cats}<description>{E(desc)}</description></item>")
    last = max(p.modified for p in posts)
    home = r.abs(C.lang_path("/", lang))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f"<title>Q-Stat</title><link>{E(home)}</link><description>{E(r.site.texts['tagline'][lang])}</description>"
            f"<language>{lang}</language><lastBuildDate>{format_datetime(last)}</lastBuildDate>"
            f'<atom:link href="{E(r.abs(C.lang_path("/feed/", lang)))}" rel="self" type="application/rss+xml"/>'
            + "".join(items) + "</channel></rss>\n")


def sitemap(r: Renderer) -> str:
    last_post = max(p.modified for p in r.site.posts).date().isoformat()
    mod = {}
    for p in r.site.posts:
        for l in p.langs:
            mod[p.path(l)] = p.modified.date().isoformat()
    urls = []
    for pg in sorted(r.pages, key=lambda x: x["path"]):
        if not pg["indexable"] or pg["path"].endswith(".html"):
            continue
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{E(r.abs(pg["alternates"][l]))}"/>'
                       for l in C.LANGS if l in pg["alternates"]) if len(pg["alternates"]) > 1 else ""
        urls.append(f"<url><loc>{E(r.abs(pg['path']))}</loc><lastmod>{mod.get(pg['path'], last_post)}</lastmod>{alts}</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(urls) + "\n</urlset>\n")


def robots(r: Renderer) -> str:
    if r.site.profile == "staging":
        return "# Staging build — not for indexing (S20-07)\nUser-agent: *\nDisallow: /\n"
    return f"User-agent: *\nDisallow: /search/\nDisallow: /en/search/\n\nSitemap: {r.base}/sitemap.xml\n"


def _analytics(site, profile: str) -> dict:
    cfg = tomllib.loads((C.SITE / "analytics.toml").read_text(encoding="utf-8"))
    m = cfg.get("metrika", {})
    if m.get("enabled"):
        problems = []
        if not str(m.get("counter_id", "")).isdigit():
            problems.append("counter_id must be the confirmed numeric ID")
        if not m.get("privacy_notice_url"):
            problems.append("privacy_notice_url is required (152-FZ notice)")
        if not m.get("operator_contact"):
            problems.append("operator_contact is required (privacy notice, Q11)")
        if not m.get("rkn_notification"):
            problems.append("rkn_notification must record the notification of Roskomnadzor (152-FZ art. 22, Q11)")
        if problems:
            raise SystemExit("analytics.toml: Metrika enabled but " + "; ".join(problems))
    return cfg


def _public_files(folder: Path, prefix: str) -> dict[str, Path]:
    """Every file of a public folder, by its site path, walked without following any link (S21C-01). Nothing is
    filtered here: a file that must not be published must not be in a public folder (check.public_source_errors
    stops the build before anything is read or written)."""
    if not folder.is_dir():
        return {}
    return {prefix + f.relative_to(folder).as_posix(): f for f in boundary.files(folder)}


def _rename(src: Path, dst: Path, attempts: int = 8) -> None:
    """Folder rename with a few short retries: on Windows a just-written folder can be held for a moment by an
    indexer or antivirus scan (WinError 5/32). A persistent failure is raised to the caller."""
    import time
    for i in range(attempts):
        try:
            src.rename(dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.25 * (i + 1))


def replace_output(tmp: Path, out: Path) -> None:
    """Put the finished build in place without losing the previous one (Stage 21d, S21C-03).
    The previous output is first renamed to _prev-<name>; only when the new build is in place is it deleted.
    If putting the new build in place fails, the previous output is renamed back, the new build stays in
    _tmp-<name> for inspection, and the build stops with an error. If even that fails, the message names the
    folder that holds the previous output."""
    prev = out.parent / ("_prev-" + out.name)
    if prev.exists():
        shutil.rmtree(prev)
    had_previous = out.exists()
    if had_previous:
        _rename(out, prev)
    try:
        _rename(tmp, out)
    except OSError as e:
        if had_previous:
            try:
                _rename(prev, out)
            except OSError as e2:
                raise SystemExit(f"could not put the new build in place ({e}); the previous build is kept in {prev} "
                                 f"(could not be moved back: {e2}); the new build is in {tmp}")
            raise SystemExit(f"could not put the new build in place ({e}); the previous build was restored at {out}; "
                             f"the new build is in {tmp}")
        raise SystemExit(f"could not put the new build in place ({e}); the new build is in {tmp}")
    if had_previous:
        shutil.rmtree(prev, ignore_errors=True)


def build(profile: str = "production", base_url: str = C.BASE_URL, out: Path | None = None) -> dict:
    if profile not in C.PROFILES:
        raise SystemExit(f"unknown profile {profile!r}: production | staging (one public build, Stage 21b)")
    from .check import public_source_errors
    problems = public_source_errors()
    if problems:   # a private or forbidden file inside a public folder: nothing is built (AC-3)
        raise SystemExit("public content contains files that must not be published:\n  " + "\n  ".join(problems[:20]))
    site = published_view(load(profile))
    site.texts["_analytics"] = _analytics(site, profile)
    r = Renderer(site, base_url)
    out = out or C.PROFILES[profile]

    for lang in C.LANGS:
        r.home(lang)
        r.studies_page(lang)
        r.articles_page(lang)
        r.category_pages(lang)
        r.archive_pages(lang)
        r.about(lang)
        r.methodology(lang)
        r.privacy(lang)
        r.search(lang)
        for p in site.posts:
            if p.id == 74 or lang not in p.langs:
                continue  # 74 = historical About page, rendered inside /about/
            r.article(p, lang)
        for s in site.studies:
            if site.policy.report_mode(s["id"]) != "full":
                r.study_card_page(s, lang)
    r.not_found()

    files = dict(r.files)
    for lang in C.LANGS:
        files[C.lang_path("/feed/", lang).lstrip("/") + "index.xml"] = rss(r, lang)
        files[f"assets/site/search-index.{lang}.json"] = json.dumps(search_index(r, lang), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    files["robots.txt"] = robots(r)
    R = redirects.rules()
    files[".htaccess"] = redirects.htaccess(R, base_url, staging=profile == "staging")

    # generated images
    files["assets/site/favicon.svg"] = covers.favicon_svg()
    files["assets/site/logo.png"] = covers.logo_png()
    files["assets/og/site.png"] = covers.og_png("site", "open-data", "bars")
    for p in site.posts:
        theme = _post_theme(site, p)
        label, sub = _post_label(site, p)
        files[f"assets/covers/{p.key()}.svg"] = covers.svg_cover(p.key(), theme, _motif(site, p), label, sub)
        files[f"assets/og/{p.key()}.png"] = covers.og_png(p.key(), theme, _motif(site, p))
    for s in site.studies:   # studies use the approved covers (web/assets/covers, study_covers.py); generated ones only as fallback
        if study_covers.has_cover(s):
            continue
        files[f"assets/covers/study-{s['id']}.svg"] = covers.svg_cover("study-" + s["id"], s["theme"], s["cover_motif"],
                                                                       s["title"]["ru"].split(":")[0][:34], s["period"])
        files[f"assets/og/study-{s['id']}.png"] = covers.og_png("study-" + s["id"], s["theme"], s["cover_motif"])

    # public folders, copied as they are: site/static, web/assets, web/components, the published reports
    copies: dict[str, Path] = {}
    copies.update(_public_files(C.STATIC, "assets/site/"))
    if r.analytics_enabled():   # the consent script is shipped only with Metrika (QSTAT_SIMPLIFIED_BUILD_PLAN §6)
        copies["assets/site/consent.js"] = C.SITE / "analytics" / "consent.js"
    copies.update(_public_files(C.WEB / "assets", "assets/"))
    copies.update(_public_files(C.WEB / "components", "components/"))
    full_reports = [rid for rid in C.REPORT_IDS if site.policy.report_mode(rid) == "full"]
    cs2_full = site.policy.report_mode("cs2-tournament") == "full"
    for rid in full_reports:
        copies.update(_public_files(C.WEB / "reports" / rid, f"reports/{rid}/"))
        st = site.study(rid)   # the report page itself: a copy of index.html with site metadata
        files[f"reports/{rid}/index.html"] = reports.report_index(r, st)
        r.pages.append({"path": st["report"], "lang": "ru", "title": st["title"]["ru"], "description": st["question"]["ru"],
                        "alternates": {"ru": st["report"]}, "indexable": profile == "production", "kind": "report"})
    if cs2_full:
        st = site.study("cs2-tournament")
        files.update(reports.cs2_files(r, st))
        full_reports = full_reports + ["cs2-tournament"]
        r.pages.append({"path": st["report"], "lang": "ru", "title": st["title"]["ru"], "description": st["question"]["ru"],
                        "alternates": {"ru": st["report"]}, "indexable": profile == "production", "kind": "report"})
    for up in sorted(r.uploads):   # old-site images: the prepared copies in site/media (python -m src.site.media)
        copies["wp-content/uploads/" + up] = C.MEDIA / "uploads" / up

    files["sitemap.xml"] = sitemap(r)
    for k in files:
        copies.pop(k, None)   # generated files replace copied sources (report index.html with site metadata)

    # write into an empty temporary folder; replace the output only when everything was written (AC-4)
    tmp = out.parent / ("_tmp-" + out.name)
    if tmp.exists():
        shutil.rmtree(tmp)
    manifest = {}
    for rel in sorted(set(files) | set(copies)):
        dest = tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel in files:
            data = files[rel]
            data = data.encode("utf-8") if isinstance(data, str) else data
        else:
            src = copies[rel]   # checked again right before reading (S21C-01): inside a public folder, no redirection
            boundary.checked(src, boundary.root_of(src))
            data = src.read_bytes()
        dest.write_bytes(data)
        manifest[rel] = hashlib.sha256(data).hexdigest()
    replace_output(tmp, out)

    meta = C.DIST / "_build" / profile
    meta.mkdir(parents=True, exist_ok=True)
    report = {
        "profile": profile, "output": out.relative_to(C.ROOT).as_posix() if out.is_relative_to(C.ROOT) else "<outside the project>/" + out.name,
        "base_url": base_url, "files": len(manifest), "bytes": sum((out / k).stat().st_size for k in manifest),
        "pages": len(r.pages), "uploads_copied": sorted(r.uploads), "full_reports": full_reports,
        "publish_version": site.policy.data.get("version"),
        "posts": {str(p.id): site.policy.post_mode(p.id) for p in site.posts},
        "reports": {s["id"]: site.policy.report_mode(s["id"]) for s in site.studies},
        "media_410_reclassified_404": R["media_410_reclassified_404"],
        "cs2_variant": site.policy.report_entry("cs2-tournament").get("variant") if cs2_full else None,
        "analytics": r.analytics_enabled(),
    }
    (meta / "MANIFEST.json").write_text(json.dumps(manifest, indent=0, sort_keys=True), encoding="utf-8")
    (meta / "build.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    (meta / "pages.json").write_text(json.dumps(r.pages, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    rj = {"paths": R["paths"], "prefix": R["prefix"], "regex": R["regex"], "search": R["search"], "gone": R["gone"],
          "query": [[k, v, t] for (k, v), t in sorted(R["query"].items())]}
    (meta / "redirects.json").write_text(json.dumps(rj, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    return report


THEME_BY_CAT = {"powerbi": "powerbi", "vladivostok": "city", "primorskiy-krai": "open-data", "russia": "open-data", "open-data": "open-data"}


def _post_theme(site, p) -> str:
    s = site.study(p.study) if p.study else None
    if s and p.meta.get("study_relation") == "direct":
        return s["theme"]
    if p.id == 415:
        return "games"
    for c in p.categories:
        if c in THEME_BY_CAT:
            return THEME_BY_CAT[c]
    return "default"


def _motif(site, p) -> str:
    s = site.study(p.study) if p.study else None
    if s and p.meta.get("study_relation") == "direct":
        return s["cover_motif"]
    return {"powerbi": "lines"}.get(p.categories[0] if p.categories else "", "bars") if p.id != 415 else "ladder"


def _post_label(site, p) -> tuple[str, str]:
    cats = [c for c in p.categories if c != "uncategorized"]
    label = site.topics[cats[0]]["ru"] if cats else "Q-Stat"
    if p.id in (270, 282):
        label = "Хакатон 2020"
    if p.id in (85, 123):
        label = "Отходы"
    if p.id == 348:
        label = "Hearthstone"
    if p.id == 415:
        label = "CS2"
    if p.id == 250:
        label = "Street View"
    return label, str(p.published.year)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["production", "staging", "all"], default="production",
                    help="production = the site (dist/site, also the local preview); staging = the same content for the test subdomain")
    ap.add_argument("--base-url", default=C.BASE_URL, help="absolute site URL used in canonical/OG/redirects (e.g. a staging subdomain)")
    a = ap.parse_args(argv)
    for prof in (list(C.PROFILES) if a.profile == "all" else [a.profile]):
        rep = build(prof, a.base_url)
        print(f"[{prof}] {rep['pages']} pages, {rep['files']} files, {rep['bytes'] / 1e6:.1f} MB -> {rep['output']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
