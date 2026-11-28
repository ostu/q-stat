"""Build the Q-Stat static site.

    python -m src.site.build                       # local profile -> dist/local
    python -m src.site.build --profile production  # deny-by-default public build -> dist/production
    python -m src.site.build --profile all

The build is deterministic: same content -> byte-identical files (MANIFEST.json lists SHA-256 of every file).
Build reports (manifest, redirect table, media decisions) go to dist/_build/<profile>/, outside the web root.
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
from . import assets, covers, redirects, reports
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
    if r.site.profile == "local":
        return "# Local build — not for indexing\nUser-agent: *\nDisallow: /\n"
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
        if problems:
            raise SystemExit("analytics.toml: Metrika enabled but " + "; ".join(problems))
    return cfg


def build(profile: str, base_url: str = C.BASE_URL, out: Path | None = None) -> dict:
    site = published_view(load(profile))   # every output is generated from the allowed view (S20-04)
    if site.policy.production:   # one permission check before anything is generated or written (Stage 20e, S20-01)
        assets.ensure_permissions(assets.load())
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
        r.search(lang)
        for p in site.posts:
            if p.id == 74 or lang not in p.langs or r.post_mode(p) == "hidden":
                continue  # 74 = historical About page, rendered inside /about/
            r.article(p, lang)
        for s in site.studies:
            if site.policy.effective_report_mode(s["id"]) != "full":
                r.study_card_page(s, lang)
    r.not_found()
    if r.local:
        r.owner_images()   # local-only page for the owner (WEB-M1); never in production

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
        if r.post_mode(p) == "hidden":
            continue   # a hidden post leaves no derived files (S20-08)
        theme = _post_theme(site, p)
        label, sub = _post_label(site, p)
        files[f"assets/covers/{p.key()}.svg"] = covers.svg_cover(p.key(), theme, _motif(site, p), label, sub)
        files[f"assets/og/{p.key()}.png"] = covers.og_png(p.key(), theme, _motif(site, p))
    for s in site.studies:
        files[f"assets/covers/study-{s['id']}.svg"] = covers.svg_cover("study-" + s["id"], s["theme"], s["cover_motif"],
                                                                       s["title"]["ru"].split(":")[0][:34], s["period"])
        files[f"assets/og/study-{s['id']}.png"] = covers.og_png("study-" + s["id"], s["theme"], s["cover_motif"])

    # static site assets + shared report assets
    public = site.policy.production
    copies: dict[str, Path] = {}
    excluded_unapproved: list[str] = []
    full_reports = [rid for rid in C.REPORT_IDS if site.policy.effective_report_mode(rid) == "full"]
    cs2_full = site.policy.effective_report_mode("cs2-tournament") == "full"
    if public:
        # deny by default (S20-01): only files listed in site/release_assets.toml, with verified hashes
        approved = assets.load()
        static, excluded = assets.static_for_public(approved)
        files.update({"assets/site/" + rel: data for rel, data in static.items()})
        excluded_unapproved += ["site/static/" + x for x in excluded]
        files.update(assets.approved_files("shared", ["assets/css/qstat.css", "components/theme-boot.js"], approved))
        if r.analytics_enabled():
            files.update({"assets/site/metrika.js": assets.approved_files("static", ["metrika.js"], approved)["metrika.js"]})
        if full_reports or cs2_full:
            files.update(assets.approved_files("interactive", sorted(approved["interactive"]), approved))
        for rid in full_reports:
            files.update(assets.report_files(rid, approved))
    else:
        for f in sorted((C.STATIC).rglob("*")):
            if f.is_file():
                files["assets/site/" + f.relative_to(C.STATIC).as_posix()] = f.read_bytes()
        if r.analytics_enabled():
            files["assets/site/metrika.js"] = (C.SITE / "optional" / "metrika.js").read_bytes()
        files["assets/css/qstat.css"] = (C.WEB / "assets" / "css" / "qstat.css").read_bytes()
        files["components/theme-boot.js"] = (C.WEB / "components" / "theme-boot.js").read_bytes()
        if full_reports or cs2_full:
            for sub in ("assets", "components"):
                for f in sorted((C.WEB / sub).rglob("*")):
                    if f.is_file():
                        copies[f.relative_to(C.WEB).as_posix()] = f
            for rid in full_reports:
                for f in sorted((C.WEB / "reports" / rid).rglob("*")):
                    if f.is_file():
                        copies[f.relative_to(C.WEB).as_posix()] = f
    for rid in full_reports:   # the report page itself: a copy of index.html with site metadata (sources unchanged)
        st = site.study(rid)
        files[f"reports/{rid}/index.html"] = reports.report_index(r, st)
        r.pages.append({"path": st["report"], "lang": "ru", "title": st["title"]["ru"], "description": st["question"]["ru"],
                        "alternates": {"ru": st["report"]}, "indexable": not r.local, "kind": "report"})
    if cs2_full:
        st = site.study("cs2-tournament")
        files.update(reports.cs2_files(r, st))
        full_reports = full_reports + ["cs2-tournament"]
        r.pages.append({"path": st["report"], "lang": "ru", "title": st["title"]["ru"], "description": st["question"]["ru"],
                        "alternates": {"ru": st["report"]}, "indexable": not r.local, "kind": "report"})
    for name in site.policy.defaults.get("verification_files", []):   # webmaster verification (owner decision)
        if "/" not in name and (C.ARCHIVE / name).is_file():
            copies[name] = C.ARCHIVE / name
    for up in sorted(r.uploads):
        copies["wp-content/uploads/" + up] = C.UPLOADS / up

    files["sitemap.xml"] = sitemap(r)

    # write (clean output dir first: the build is the only writer of dist/<profile>)
    if out.exists():
        shutil.rmtree(out)
    manifest = {}
    for rel in sorted(set(files) | set(copies)):
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel in files:
            data = files[rel]
            data = data.encode("utf-8") if isinstance(data, str) else data
        else:
            data = copies[rel].read_bytes()
        dest.write_bytes(data)
        manifest[rel] = hashlib.sha256(data).hexdigest()

    meta = C.DIST / "_build" / profile
    meta.mkdir(parents=True, exist_ok=True)
    report = {
        "profile": profile, "base_url": base_url, "files": len(manifest), "bytes": sum((out / k).stat().st_size for k in manifest),
        "pages": len(r.pages), "uploads_copied": sorted(r.uploads), "full_reports": full_reports,
        "policy_version": site.policy.data.get("version"), "production_ready": bool(site.policy.data.get("production_ready")),
        "posts": {str(p.id): site.policy.effective_post_mode(p.id) for p in site.posts},
        "reports": {s["id"]: site.policy.effective_report_mode(s["id"]) for s in site.studies},
        "media_410_reclassified_404": R["media_410_reclassified_404"],
        "excluded_unapproved": excluded_unapproved,
        "cs2_variant": (site.policy.report_entry("cs2-tournament").get("variant") if public else reports.cs2.lock()["local_variant"]) if cs2_full else None,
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
    ap.add_argument("--profile", choices=["local", "production", "staging", "all"], default="local")
    ap.add_argument("--base-url", default=C.BASE_URL, help="absolute site URL used in canonical/OG/redirects (e.g. a staging subdomain)")
    a = ap.parse_args(argv)
    for prof in (["local", "production"] if a.profile == "all" else [a.profile]):
        rep = build(prof, a.base_url)
        print(f"[{prof}] {rep['pages']} pages, {rep['files']} files, {rep['bytes'] / 1e6:.1f} MB -> {C.PROFILES[prof].relative_to(C.ROOT)}"
              f"{'' if prof == 'local' else ' (PRELIMINARY — not for upload)' if not rep['production_ready'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
