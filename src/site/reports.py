"""Stage 19: interactive reports as pages of the site.

The sources in web/reports/<id>/ are not changed: the build writes a copy of index.html with
  * page metadata (description, canonical, hreflang ru / ?lang=en, Open Graph with an own generated image,
    favicon, JSON-LD Report with the data period and the update date);
  * <script type="application/json" id="qs-site"> — links to the site home, the study catalogue and the
    related historical articles, read by the shared header (web/components/widgets.js: shell);
  * the cover band with the authorship link (study_covers.report_cover) right before #app, outside the part the
    report re-renders, and its stylesheet;
  * a static summary inside #app (title, question, data period, sources, articles) — readable without
    JavaScript and replaced by the report when it starts.
CS2 (the ninth report) is the pinned build of the CS2 repository (src/site/cs2.py).
"""
from __future__ import annotations

import html
import json

from . import config as C
from . import cs2, study_covers

E = html.escape
LABELS = {"ru": {"home": "Q-Stat", "studies": "Исследования", "article": "Историческая статья", "nav": "Навигация по сайту Q-Stat",
                 "period": "Период данных", "updated": "Обновлено", "sources": "Источники", "loading": "Загрузка интерактивного отчёта…",
                 "noscript": "Для интерактивной части нужен JavaScript."},
          "en": {"home": "Q-Stat", "studies": "Studies", "article": "Historical article", "nav": "Q-Stat site navigation",
                 "period": "Data period", "updated": "Updated", "sources": "Sources", "loading": "Loading the interactive report…",
                 "noscript": "The interactive part needs JavaScript."}}


def related_articles(r, s) -> list:
    out = []
    for pid in s.get("articles", []) + s.get("related_articles", []):
        p = r.site.post(pid)
        if not p or r.post_mode(p) == "hidden":
            continue
        a = {"year": p.published.year, "ru": {"title": p.title("ru"), "url": C.url_quote(p.path("ru"))}}
        if "en" in p.langs:
            a["en"] = {"title": p.title("en"), "url": C.url_quote(p.path("en"))}
        out.append(a)
    return out


def site_json(r, s) -> str:
    data = {"home": {"ru": "/", "en": "/en/"}, "studies": {"ru": "/reports/", "en": "/en/reports/"},
            "articles": related_articles(r, s), "labels": {l: {k: LABELS[l][k] for k in ("home", "studies", "article", "nav")} for l in C.LANGS}}
    return ('<script type="application/json" id="qs-site">' + json.dumps(data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/") + "</script>")


def head_extra(r, s, path: str, bilingual: bool = True) -> str:
    url = r.abs(path)
    desc = s["question"]["ru"]
    ld = {"@context": "https://schema.org", "@type": "Report", "name": s["title"]["ru"], "alternateName": s["title"]["en"],
          "description": desc, "url": url, "inLanguage": ["ru", "en"] if bilingual else ["ru"], "dateModified": s["updated"],
          "isPartOf": {"@type": "WebSite", "name": "Q-Stat", "url": r.abs("/")},
          "publisher": {"@type": "Organization", "name": "Q-Stat", "logo": {"@type": "ImageObject", "url": r.abs("/assets/site/logo.png")}},
          "image": r.abs(r.og("study-" + s["id"]))}
    if "data_period" in s:   # only when the study view allows it (S20-04, WEB-B10)
        ld["temporalCoverage"] = s["data_period"]["en"]
    tags = [
        f'<meta name="description" content="{E(desc)}">',
        f'<link rel="canonical" href="{E(url)}">',
    ]
    if r.noindex_all:   # staging (S20-07): every report page, CS2 included; never production
        tags.append('<meta name="robots" content="noindex, nofollow">')
    if bilingual:
        tags += [f'<link rel="alternate" hreflang="ru" href="{E(url)}">',
                 f'<link rel="alternate" hreflang="en" href="{E(url)}?lang=en">',
                 f'<link rel="alternate" hreflang="x-default" href="{E(url)}">']
    tags += [
        '<meta property="og:site_name" content="Q-Stat">', '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{E(s["title"]["ru"])}">',
        f'<meta property="og:description" content="{E(desc)}">',
        f'<meta property="og:url" content="{E(url)}">',
        f'<meta property="og:image" content="{E(r.abs(r.og("study-" + s["id"])))}">',
        '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
    ]
    if study_covers.has_cover(s):
        tags += ['<meta property="og:image:type" content="image/jpeg">',
                 f'<meta property="og:image:alt" content="{E(study_covers.alt(s, "ru"))}">',
                 f'<link rel="stylesheet" href="{study_covers.CSS}">']
    tags += [
        '<meta property="og:locale" content="ru_RU">' + ('<meta property="og:locale:alternate" content="en_US">' if bilingual else ""),
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="dcterms.modified" content="{E(s["updated"])}">',
        '<link rel="icon" href="/assets/site/favicon.svg" type="image/svg+xml">',
        '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, sort_keys=True).replace("</", "<\\/") + "</script>",
        site_json(r, s),
    ]
    return "\n  ".join(tags)


def static_summary(r, s, lang: str = "ru") -> str:
    L = LABELS[lang]
    arts = "".join(f'<li><a href="{a[lang]["url"] if lang in a else a["ru"]["url"]}">{E((a.get(lang) or a["ru"])["title"])}</a> ({a["year"]})</li>'
                   for a in related_articles(r, s))
    src = "".join(f"<li>{E(x)}</li>" for x in s["sources"][lang])
    return (f'<div class="qs-static" data-testid="static-summary"><p class="qs-static__nav"><a href="/">← Q-Stat</a> · <a href="/reports/">{E(L["studies"])}</a></p>'
            f'<h1>{E(s["title"][lang])}</h1><p>{E(s["question"][lang])}</p>'
            + (f'<p><strong>{E(L["period"])}:</strong> {E(s["data_period"][lang])}. ' if "data_period" in s else "<p>")
            + f'<strong>{E(L["updated"])}:</strong> {E(s["updated"])}.</p>'
            f'<p><strong>{E(L["sources"])}:</strong></p><ul>{src}</ul>'
            + (f'<p><strong>{E(L["article"])}:</strong></p><ul>{arts}</ul>' if arts else "")
            + f'<p class="qs-loading">{E(L["loading"])}</p></div>')


def report_index(r, s) -> str:
    """Copy of web/reports/<id>/index.html with site metadata."""
    src = (C.WEB / "reports" / s["id"] / "index.html").read_text(encoding="utf-8")
    out = src.replace("</title>", "</title>\n  " + head_extra(r, s, s["report"]), 1)
    loading = '<div id="app"><div class="qs-loading">Загрузка данных… / Loading data…</div></div>'
    assert loading in out, s["id"]
    out = out.replace(loading, cover_band(r, s) + f'<div id="app">{static_summary(r, s)}</div>', 1)
    return out


def cover_band(r, s) -> str:
    """The cover band (study_covers.report_cover) placed right before #app: outside the part the report re-renders."""
    return study_covers.report_cover(s, r.site.texts["author"]) + "\n  " if study_covers.has_cover(s) else ""


def cs2_files(r, s) -> dict:
    """The pinned CS2 build (src/site/cs2.py) with the Q-Stat metadata and the #qs-site block. Only the variant
    named in site/publish.toml, which must be a public variant (S20-03): the full variant is never published."""
    policy = r.site.policy
    variant = policy.report_entry("cs2-tournament").get("variant")
    if variant not in cs2.PUBLIC_VARIANTS:
        raise SystemExit(f"CS2 mode=full needs variant = {' | '.join(cs2.PUBLIC_VARIANTS)} in site/publish.toml "
                         f"(got {variant!r}); the full variant is never published")
    if not cs2.available(variant):
        raise SystemExit(f"CS2 variant '{variant}' is listed but its pinned build is missing")
    title = E(s["title"]["ru"]) + " — Q-Stat"
    files = cs2.files(head_extra(r, s, s["report"], bilingual=True), title, variant, public=True, body_prefix=cover_band(r, s))
    return {f"reports/cs2-tournament/{k}": v for k, v in files.items()}
