"""HTML pages of the Q-Stat site (stdlib string templates; every URL is a physical index.html)."""
from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from datetime import datetime

from . import config as C
from .covers import image_size
from . import study_covers
from .htmlclean import plain_text

E = html.escape


def T(site, lang: str, key: str, **kw) -> str:
    s = site.i18n[lang].get(key, key)
    return s.format(**kw) if kw and isinstance(s, str) else s


def fmt_date(dt: datetime, lang: str, site) -> str:
    m = site.i18n[lang]["months_gen"][dt.month - 1]
    return f"{dt.day} {m} {dt.year}" if lang == "ru" else f"{dt.day} {m} {dt.year}"


def short_date(dt: datetime, lang: str) -> str:
    return dt.strftime("%d.%m.%Y") if lang == "ru" else dt.strftime("%Y-%m-%d")


def href(path: str) -> str:
    return C.url_quote(path)


def excerpt(fragment: str, limit: int = 160) -> str:
    text = plain_text(fragment)
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:—-")
    return cut + "…"


class Renderer:
    def __init__(self, site, base_url: str = C.BASE_URL):
        self.site = site
        self.base = base_url.rstrip("/")
        self.files: dict[str, str | bytes] = {}
        self.uploads: dict[str, str] = {}          # upload path (decoded) -> reason copied
        self.pages: list[dict] = []
        self.noindex_all = site.profile == "staging"   # staging must never be indexed (S20-07)

    # ------------------------------------------------------------------ helpers
    def t(self, lang, key, **kw):
        return T(self.site, lang, key, **kw)

    def abs(self, path: str) -> str:
        return self.base + href(path)

    def topic_name(self, slug: str, lang: str) -> str:
        t = self.site.topics.get(slug)
        return t[lang] if t else slug

    def topic_pages(self):
        return sorted((s for s, t in self.site.topics.items() if t.get("page", True)), key=lambda s: self.site.topics[s]["order"])

    def post_mode(self, p) -> str:
        return self.site.policy.effective_post_mode(p.id)

    def visible_posts(self, pages=False):
        return [p for p in self.site.posts if pages or p.type == "post"]

    def post_link(self, p, lang):
        """(href, label-suffix) for a post in the context of `lang` (RU-only posts link to RU)."""
        if lang in p.langs:
            return href(p.path(lang)), ""
        return href(p.path("ru")), f' <span class="badge">{E(self.t(lang, "only_ru"))}</span>'

    def study_target(self, s, lang) -> tuple[str, str]:
        """(href, mode) of a study for this profile."""
        mode = self.site.policy.effective_report_mode(s["id"])
        if mode == "full":
            return href(s["report"]) + ("?lang=en" if lang == "en" else ""), mode
        return href(C.lang_path(s["report"], lang)), mode

    def status_label(self, s, mode, lang):
        if s.get("kind") == "historical":
            return self.t(lang, "status_historical")
        if s.get("kind") == "new" and mode == "full":
            return self.t(lang, "status_new")
        return self.t(lang, {"full": "status_full", "card": "status_card"}.get(mode, "status_unavailable"))

    def cover(self, key):
        return f"/assets/covers/{key}.svg"

    def study_cover_img(self, s, lang, card=True):
        """Approved cover (study_covers.py); the generated SVG only for a study that has none yet."""
        if study_covers.has_cover(s):
            if card:
                return study_covers.card_img(s, "study-card__cover", "(max-width: 700px) 100vw, (max-width: 1100px) 50vw, 400px")
            return study_covers.page_img(s, lang, "study-page__cover")
        cls = "study-card__cover" if card else "study-page__cover"
        return (f'<img class="{cls}" src="{self.cover("study-" + s["id"])}" alt="" width="800" height="450"'
                + (' loading="lazy" decoding="async">' if card else ">"))

    def study_card_credit(self, s, lang):
        """Authorship link over the card cover (study_covers.card_credit); none for a study without an approved cover."""
        return study_covers.card_credit(s, self.site.texts["author"], lang) if study_covers.has_cover(s) else ""

    def og(self, key):
        """Social preview: the approved cover for a study ("study-<id>"), a generated picture otherwise."""
        if key.startswith("study-"):
            s = self.site.study(key[len("study-"):])
            if s and study_covers.has_cover(s):
                return study_covers.files(s["id"])["og"]
        return f"/assets/og/{key}.png"

    # ------------------------------------------------------------------ page shell
    def page(self, lang, path, title, description, main, *, alternates=None, og_key="site", og_type="website",
             jsonld=None, crumbs=None, active="", noindex=False, extra_head="", body_class=""):
        site = self.site
        alternates = alternates or {lang: path}
        full_title = title if title.startswith("Q-Stat") else f"{title} — Q-Stat"
        head = [
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; img-src 'self' data:; "
            "script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-src 'none'\">" if not self.analytics_enabled() else
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; img-src 'self' data: https://mc.yandex.ru https://mc.yandex.com; "
            "script-src 'self' https://mc.yandex.ru; style-src 'self'; font-src 'self'; connect-src 'self' https://mc.yandex.ru https://mc.yandex.com; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-src 'none'\">",
            f"<title>{E(full_title)}</title>",
            f'<meta name="description" content="{E(description)}">',
            f'<link rel="canonical" href="{E(self.abs(path))}">',
        ]
        if self.noindex_all or noindex:
            head.append('<meta name="robots" content="noindex, nofollow">')
        if len(alternates) > 1:
            for l in C.LANGS:
                if l in alternates:
                    head.append(f'<link rel="alternate" hreflang="{l}" href="{E(self.abs(alternates[l]))}">')
            head.append(f'<link rel="alternate" hreflang="x-default" href="{E(self.abs(alternates.get("ru", path)))}">')
        og_img = self.abs(self.og(og_key))
        head += [
            f'<meta property="og:site_name" content="Q-Stat">',
            f'<meta property="og:type" content="{og_type}">',
            f'<meta property="og:title" content="{E(title)}">',
            f'<meta property="og:description" content="{E(description)}">',
            f'<meta property="og:url" content="{E(self.abs(path))}">',
            f'<meta property="og:image" content="{E(og_img)}">',
            '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
            f'<meta property="og:locale" content="{"ru_RU" if lang == "ru" else "en_US"}">',
            '<meta name="twitter:card" content="summary_large_image">',
            '<link rel="icon" href="/assets/site/favicon.svg" type="image/svg+xml">',
            f'<link rel="alternate" type="application/rss+xml" title="Q-Stat RSS" href="{C.lang_path("/feed/", lang)}">',
            '<link rel="stylesheet" href="/assets/css/qstat.css">',
            '<link rel="stylesheet" href="/assets/site/site.css">',
            '<script src="/components/theme-boot.js"></script>',
            '<script src="/assets/site/site.js" defer></script>',
        ]
        if extra_head:
            head.append(extra_head)
        if jsonld:
            head.append('<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False, sort_keys=True).replace("</", "<\\/") + "</script>")
        head.append(self.analytics_tag(lang))
        other = "en" if lang == "ru" else "ru"
        other_href = alternates.get(other) or C.lang_path("/", other)
        nav = [("studies", "/reports/", "nav_studies"), ("articles", "/articles/", "nav_articles"),
               ("archive", "/archive/", "nav_archive"), ("about", "/about/", "nav_about")]
        nav_html = "".join(
            f'<li><a href="{href(C.lang_path(p, lang))}"{" aria-current=\"page\"" if a == active else ""}>{E(self.t(lang, k))}</a></li>'
            for a, p, k in nav)
        theme_btns = "".join(f'<button type="button" data-theme-set="{m}" aria-pressed="false">{E(self.t(lang, "theme_" + m))}</button>'
                             for m in ("system", "light", "dark"))
        header = f"""<a class="skip" href="#main">{E(self.t(lang, "skip"))}</a>
<header class="site-header"><div class="site-header__row">
<a class="site-brand" href="{href(C.lang_path("/", lang))}"><span class="qs-logo" aria-hidden="true">Q</span><span class="site-brand__name">Q-Stat</span></a>
<button class="site-menu-btn" type="button" aria-expanded="false" aria-controls="site-nav" hidden>{E(self.t(lang, "nav_menu"))}</button>
<nav id="site-nav" class="site-nav" aria-label="{E(self.t(lang, "nav_menu"))}"><ul>{nav_html}</ul></nav>
<div class="site-tools">
<a class="site-search-link{" is-active" if active == "search" else ""}" href="{href(C.lang_path("/search/", lang))}" aria-label="{E(self.t(lang, "nav_search"))}"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15.5 15.5 21 21" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><span class="site-tools__label">{E(self.t(lang, "nav_search"))}</span></a>
<a class="site-lang" href="{href(other_href)}" hreflang="{other}" lang="{other}" data-lang-set="{other}">{"EN" if other == "en" else "RU"}</a>
<div class="qs-toggle site-theme" role="group" aria-label="{E(self.t(lang, "theme"))}" hidden>{theme_btns}</div>
</div></div></header>"""
        banner = ""
        crumbs_html = ""
        if crumbs:
            items = "".join(f'<li><a href="{href(p)}">{E(n)}</a></li>' for n, p in crumbs)
            crumbs_html = f'<nav class="crumbs" aria-label="{E(self.t(lang, "breadcrumbs"))}"><ol>{items}</ol></nav>'
        footer = f"""<footer class="site-footer"><div class="site-footer__row">
<p><strong>Q-Stat</strong> — {E(self.t(lang, "footer_about").split("— ", 1)[-1])}</p>
<ul class="site-footer__links"><li><a href="{href(C.lang_path("/methodology/", lang))}">{E(self.t(lang, "footer_method"))}</a></li>
<li><a href="{href(C.lang_path("/about/", lang))}">{E(self.t(lang, "nav_about"))}</a></li>
<li><a href="{href(C.lang_path("/feed/", lang))}">{E(self.t(lang, "footer_rss"))}</a></li>
<li><a href="{E(site.texts["github"])}" rel="noopener noreferrer">GitHub</a></li>
<li><a href="{href(C.lang_path("/privacy/", lang))}">{E(self.t(lang, "privacy_title"))}</a></li>{
f'<li><button type="button" class="linklike" data-consent-settings>{E(self.t(lang, "consent_settings"))}</button></li>' if self.analytics_enabled() else ""}</ul>
<p class="muted">{E(self.t(lang, "footer_rights"))} {E(self.t(lang, "footer_static")) if not self.analytics_enabled() else ""}</p>
<p class="muted">© 2018–2026 Q-Stat</p>
</div></footer>"""
        doc = (f'<!doctype html>\n<html lang="{lang}">\n<head>\n' + "\n".join(head) + "\n</head>\n"
               f'<body class="{body_class}">\n{header}\n{banner}\n<main id="main" class="site-main">\n{crumbs_html}\n{main}\n</main>\n{footer}\n</body>\n</html>\n')
        self.write_page(path, doc)
        self.pages.append({"path": path, "lang": lang, "title": title, "description": description,
                           "alternates": alternates, "indexable": not noindex, "kind": body_class or "page"})
        return doc

    def write_page(self, path: str, doc: str):
        rel = path.lstrip("/")
        if not rel.endswith(".html"):
            rel = rel + "index.html"
        self.files[rel] = doc

    # ------------------------------------------------------------------ analytics (WEB-B9)
    def analytics_cfg(self):
        return self.site.texts.get("_analytics", {}).get("metrika", {})

    def analytics_enabled(self) -> bool:
        m = self.analytics_cfg()
        return bool(m.get("enabled")) and self.site.profile in m.get("profiles", [])

    def analytics_tag(self, lang: str) -> str:
        """consent.js: Yandex.Metrika is loaded only after the visitor's consent (152-FZ art. 9; Stage 21b).
        Nothing from mc.yandex.ru is requested and no counter cookie is set before that."""
        if not self.analytics_enabled():
            return ""
        m = self.analytics_cfg()
        opts = {"webvisor": bool(m.get("webvisor")), "clickmap": bool(m.get("clickmap")),
                "trackLinks": bool(m.get("track_links")), "accurateTrackBounce": bool(m.get("accurate_track_bounce"))}
        texts = {k: self.t(lang, "consent_" + k) for k in ("text", "accept", "decline", "more")}
        return (f'<script src="/assets/site/consent.js" defer data-counter="{E(m["counter_id"])}" '
                f'data-options="{E(json.dumps(opts, sort_keys=True))}" data-texts="{E(json.dumps(texts, ensure_ascii=False, sort_keys=True))}" '
                f'data-consent-url="{href(C.lang_path("/consent/", lang))}" data-privacy-url="{href(C.lang_path("/privacy/", lang))}"></script>')

    # ------------------------------------------------------------------ cards and lists
    def study_articles(self, s, lang, related=True):
        out = []
        for pid in s.get("articles", []) + (s.get("related_articles", []) if related else []):
            p = self.site.post(pid)
            if p and self.post_mode(p) != "hidden":
                link, badge = self.post_link(p, lang)
                out.append((p, link, badge))
        return out

    def study_card(self, s, lang, heading="h3"):
        target, mode = self.study_target(s, lang)
        status = self.status_label(s, mode, lang)
        cls = "is-full" if mode == "full" else ("is-historical" if s.get("kind") == "historical" else "is-limited")
        theme_label = self.site.i18n[lang]["theme_label_studies"].get(s["theme"], s["theme"])
        kpis = ""
        if self.site.policy.study_kpis() and s.get("kpis"):
            kpis = '<ul class="study-card__kpis">' + "".join(f"<li>{E(k)}</li>" for k in s["kpis"][lang]) + "</ul>"
        arts = self.study_articles(s, lang, related=False)
        art_html = ""
        if arts:
            art_html = (f'<p class="study-card__articles">{E(self.t(lang, "study_article"))}: '
                        + ", ".join(f'<a href="{link}">{E(p.title(lang))}</a> ({p.published.year})' for p, link, _ in arts) + "</p>")
        updated = datetime.fromisoformat(s["updated"])
        return f"""<article class="study-card {cls}" data-theme-filter="{E(s["theme"])}" data-study="{E(s["id"])}">
<a class="study-card__link" href="{target}">
{self.study_cover_img(s, lang, card=True)}
<{heading} class="study-card__title">{E(s["title"][lang])}</{heading}></a>{self.study_card_credit(s, lang)}
<p class="study-card__q">{E(s["question"][lang])}</p>{kpis}
<p class="study-card__meta"><span>{E(theme_label)}</span> · <span>{E(self.t(lang, "study_period"))}: {E(s["period"])}</span> · <span>{E(self.t(lang, "study_updated"))} {short_date(updated, lang)}</span></p>
{art_html}<p class="study-card__status"><span class="status-dot" aria-hidden="true"></span>{E(status)}</p>
</article>"""

    def post_item(self, p, lang, with_cover=True, heading="h3"):
        link, badge = self.post_link(p, lang)
        cats = ", ".join(E(self.topic_name(c, lang)) for c in p.categories if c != "uncategorized")
        cover = (f'<img class="post-item__cover" src="{self.cover(p.key())}" alt="" width="800" height="450" loading="lazy" decoding="async">'
                 if with_cover else "")
        l = lang if lang in p.langs else "ru"
        ex = excerpt(p.body[l], 180) if self.post_mode(p) == "text" else self.t(lang, "card_note_post")
        return f"""<article class="post-item">{cover}<div class="post-item__body">
<p class="post-item__meta"><time datetime="{p.published.date().isoformat()}">{short_date(p.published, lang)}</time>{(" · " + cats) if cats else ""}</p>
<{heading} class="post-item__title"><a href="{link}">{E(p.title(lang))}</a>{badge}</{heading}>
<p class="post-item__excerpt">{E(ex)}</p></div></article>"""

    # ------------------------------------------------------------------ home
    def home(self, lang):
        s = self.site.texts
        studies = "".join(self.study_card(st, lang) for st in self.site.studies)
        latest = "".join(self.post_item(p, lang, with_cover=False) for p in self.visible_posts()[:6])
        chips = "".join(f'<li><a class="chip" href="{href(C.lang_path(f"/category/{t}/", lang))}">{E(self.topic_name(t, lang))}</a></li>'
                        for t in self.topic_pages())
        hist = "".join(f'<li><span class="timeline__year">{h["year"]}</span><span>{E(h[lang])}</span></li>' for h in s["history"])
        mod = s["modernisation"]
        main = f"""<section class="hero">
<div class="hero__text"><h1 class="hero__title">Q-Stat <span>{E(s["tagline"][lang])}</span></h1>
<p class="hero__lead">{E(s["lead"][lang])}</p>
<p class="hero__cta"><a class="btn btn--primary" href="{href(C.lang_path("/reports/", lang))}">{E(self.t(lang, "home_cta_studies"))} →</a>
<a class="btn" href="{href(C.lang_path("/methodology/", lang))}">{E(self.t(lang, "home_cta_method"))}</a></p></div>
<aside class="hero__update"><h2>{E(mod["title_" + lang])}</h2><p>{E(mod[lang])}</p></aside>
</section>
<section class="block" aria-labelledby="h-studies"><div class="block__head"><h2 id="h-studies">{E(self.t(lang, "home_studies"))}</h2>
<a href="{href(C.lang_path("/reports/", lang))}">{E(self.t(lang, "home_cta_studies"))} →</a></div>
<div class="study-grid">{studies}</div></section>
<section class="block" aria-labelledby="h-topics"><h2 id="h-topics">{E(self.t(lang, "home_topics"))}</h2><ul class="chips">{chips}</ul></section>
<div class="home-cols">
<section class="block" aria-labelledby="h-latest"><div class="block__head"><h2 id="h-latest">{E(self.t(lang, "home_latest"))}</h2>
<a href="{href(C.lang_path("/articles/", lang))}">{E(self.t(lang, "home_all_articles"))} →</a></div>
<div class="post-list">{latest}</div>
<p><a href="{href(C.lang_path("/archive/", lang))}">{E(self.t(lang, "home_archive"))} →</a></p></section>
<section class="block" aria-labelledby="h-history"><h2 id="h-history">{E(self.t(lang, "home_history"))}</h2><ol class="timeline">{hist}</ol></section>
</div>"""
        ld = {"@context": "https://schema.org", "@type": "WebSite", "name": "Q-Stat", "url": self.abs(C.lang_path("/", lang)),
              "inLanguage": lang, "description": s["tagline"][lang],
              "potentialAction": {"@type": "SearchAction", "target": self.abs(C.lang_path("/search/", lang)) + "?q={search_term_string}",
                                  "query-input": "required name=search_term_string"}}
        self.page(lang, C.lang_path("/", lang), f"Q-Stat — {s['tagline'][lang]}", s["lead"][lang], main,
                  alternates={l: C.lang_path("/", l) for l in C.LANGS}, jsonld=ld, body_class="home")

    # ------------------------------------------------------------------ studies catalogue + cards
    def studies_page(self, lang):
        themes = []
        for s in self.site.studies:
            if s["theme"] not in themes:
                themes.append(s["theme"])
        labels = self.site.i18n[lang]["theme_label_studies"]
        filt = f'<button type="button" data-filter="" aria-pressed="true">{E(self.t(lang, "filter_all"))}</button>' + "".join(
            f'<button type="button" data-filter="{t}" aria-pressed="false">{E(labels.get(t, t))}</button>' for t in themes)
        cards = "".join(self.study_card(s, lang, heading="h2") for s in self.site.studies)
        main = f"""<header class="page-head"><h1>{E(self.t(lang, "studies_title"))}</h1><p class="lead">{E(self.t(lang, "studies_lead"))}</p></header>
<div class="filters qs-toggle" role="group" hidden>{filt}</div>
<div class="study-grid study-grid--catalogue">{cards}</div>"""
        self.page(lang, C.lang_path("/reports/", lang), self.t(lang, "studies_title"), self.t(lang, "studies_lead"), main,
                  alternates={l: C.lang_path("/reports/", l) for l in C.LANGS}, active="studies", body_class="studies")

    def study_card_page(self, s, lang):
        """Information page at the report URL when the interactive report is not published (production)."""
        target, mode = self.study_target(s, lang)
        status = self.status_label(s, mode, lang)
        arts = []
        for pid in s.get("articles", []) + s.get("related_articles", []):
            p = self.site.post(pid)
            if p and self.post_mode(p) != "hidden":
                link, badge = self.post_link(p, lang)
                arts.append(f'<li><a href="{link}">{E(p.title(lang))}</a>{badge} <span class="muted">({p.published.year})</span></li>')
        src = "".join(f"<li>{E(x)}</li>" for x in s["sources"][lang])
        gh = f'<p><a href="{E(s["github"])}" rel="noopener noreferrer">{E(self.t(lang, "files"))}: GitHub</a></p>' if s.get("github") else ""
        note = s["update"][lang] if s.get("kind") == "historical" and "update" in s else self.t(lang, "card_note_report")
        main = f"""<article class="study-page">
<header class="page-head"><p class="eyebrow">{E(self.t(lang, "studies_title"))}</p><h1>{E(s["title"][lang])}</h1>
<p class="lead">{E(s["question"][lang])}</p></header>
{self.study_cover_img(s, lang, card=False)}
<p class="notice notice--info"><strong>{E(status)}.</strong> {E(note)}</p>
<dl class="facts"><dt>{E(self.t(lang, "study_period"))}</dt><dd>{E(s["period"])}</dd>
<dt>{E(self.t(lang, "study_geo"))}</dt><dd>{E(s["geography"][lang])}</dd>
<dt>{E(self.t(lang, "study_sources"))}</dt><dd><ul>{src}</ul></dd></dl>
{f'<h2>{E(self.t(lang, "study_article"))}</h2><ul>{"".join(arts)}</ul>' if arts else ""}{gh}
</article>"""
        path = C.lang_path(s["report"], lang)
        self.page(lang, path, s["title"][lang], s["question"][lang], main,
                  alternates={l: C.lang_path(s["report"], l) for l in C.LANGS}, og_key="study-" + s["id"],
                  crumbs=[(self.t(lang, "studies_title"), C.lang_path("/reports/", lang))], active="studies", body_class="study")

    # ------------------------------------------------------------------ article body processing
    def process_body(self, p, lang) -> tuple[str, list]:
        body = p.body[lang]
        site = self.site
        study = site.study(p.study) if p.study else None

        def embed(m):
            links = []
            if study:
                target, _ = self.study_target(study, lang)
                links.append(f'<a href="{target}">{E(self.t(lang, "legacy_embed_study"))}: {E(study["title"][lang])}</a>')
            for g in [g for g in p.meta.get("github", []) if "github.com/q-stat-ru/" in g][:1]:
                links.append(f'<a href="{E(g)}" rel="noopener noreferrer">{E(self.t(lang, "legacy_embed_github"))}</a>')
            extra = f'<span class="legacy-note__links">{" · ".join(links)}</span>' if links else ""
            return (f'<aside class="legacy-note" data-legacy-embed="{m.group(1)}"><span class="legacy-note__icon" aria-hidden="true">▦</span>'
                    f'<span>{E(self.t(lang, "legacy_embed"))} {extra}</span></aside>')
        body = re.sub(r'<div class="qs-legacy-embed" data-embed="(\d+)"></div>', embed, body)

        def withheld(m):
            label, inner = m.group(1), m.group(2)
            text = self.t(lang, "withheld_" + label)
            if inner == f"[{label}]":
                return f'<span class="withheld">[{E(text)}]</span>'
            return f'<span class="withheld" title="{E(text)}">{inner}</span>'
        body = re.sub(r'<span class="qs-withheld" data-withheld="([^"]+)">(.*?)</span>', withheld, body, flags=re.S)

        def img(m):
            tag = m.group(0)
            src = re.search(r'src="([^"]+)"', tag).group(1)
            from urllib.parse import unquote
            path = unquote(src).replace("/wp-content/uploads/", "", 1)
            if site.policy.media_allowed(path):   # listed in publish.toml and prepared in site/media
                file = C.MEDIA / "uploads" / path
                self.uploads[path] = "listed"
                size = image_size(file.read_bytes()[:200000])
                if size and "width=" not in tag:
                    tag = tag.replace("<img", f'<img width="{size[0]}" height="{size[1]}"', 1)
                return tag
            return f'<span class="img-withheld" role="note">{E(self.t(lang, "img_withheld"))}</span>'
        body = re.sub(r"<img\b[^>]*>", img, body)

        # wrap tables for horizontal scrolling; ids for headings (table of contents)
        body = re.sub(r"(<table\b.*?</table>)", r'<div class="table-scroll">\1</div>', body, flags=re.S)
        toc, n = [], 0

        def head(m):
            nonlocal n
            level, attrs, inner = m.group(1), m.group(2), m.group(3)
            text = plain_text(inner)
            if not text:
                return m.group(0)
            idm = re.search(r'id="([^"]+)"', attrs)
            if idm:
                hid = idm.group(1)
            else:
                n += 1
                hid = f"s{n}"
                attrs = f' id="{hid}"' + attrs
            toc.append((int(level), hid, text))
            return f"<h{level}{attrs}>{inner}</h{level}>"
        body = re.sub(r"<h([2-5])([^>]*)>(.*?)</h\1>", head, body, flags=re.S)
        return body, toc

    # ------------------------------------------------------------------ article page
    def article(self, p, lang):
        site = self.site
        mode = self.post_mode(p)
        path = p.path(lang)
        alternates = {l: p.path(l) for l in p.langs}
        cats = [c for c in p.categories if c != "uncategorized"]
        cat_links = ", ".join(f'<a href="{href(C.lang_path(f"/category/{c}/", lang))}">{E(self.topic_name(c, lang))}</a>' for c in cats)
        lang_links = " | ".join(
            (f'<a href="{href(p.path(l))}" hreflang="{l}" lang="{l}">{l.upper()}</a>' if l != lang else f"<strong>{l.upper()}</strong>")
            for l in p.langs) if len(p.langs) > 1 else ""
        notes_html, toc_html, body_html, update_html, flags_html = "", "", "", "", ""
        words = 0
        if mode == "text":
            body_html, toc = self.process_body(p, lang)
            words = len(plain_text(body_html).split())
            if len(toc) >= 3:
                items = "".join(f'<li class="toc__l{lvl}"><a href="#{E(hid)}">{E(txt)}</a></li>' for lvl, hid, txt in toc)
                toc_html = f'<details class="toc" open><summary>{E(self.t(lang, "toc"))}</summary><ol>{items}</ol></details>'
            notes_html = self.editorial_notes(p, lang)
            update_html = self.update_block(p, lang)
        else:
            body_html = f'<p class="notice notice--info">{E(self.t(lang, "card_note_post"))}</p>'
        date_note = ""
        if p.meta.get("date_note"):
            cms = datetime.fromisoformat(p.meta["published_cms"])
            date_note = f'<p class="date-note">{E(self.t(lang, "first_revision_note", cms=short_date(cms, lang)))}</p>'
        reading = f' · {max(1, round(words / 180))} {E(self.t(lang, "reading"))}' if words else ""
        modified = ""
        if p.modified.date() > p.published.date():
            modified = f' · {E(self.t(lang, "modified"))} <time datetime="{p.modified.date().isoformat()}">{short_date(p.modified, lang)}</time>'
        hist = ""
        if p.meta.get("powerbi_embeds"):
            hist = f'<p class="eyebrow">{E(self.t(lang, "historical", year=p.published.year))}</p>'
        gh = ""
        if mode == "text" and p.meta.get("github"):
            gh = (f'<section class="article-files"><h2>{E(self.t(lang, "files"))}</h2><ul>'
                  + "".join(f'<li><a href="{E(g)}" rel="noopener noreferrer">{E(g.replace("https://", ""))}</a></li>' for g in p.meta["github"])
                  + "</ul></section>")
        related = self.related(p, lang)
        main = f"""<article class="article" lang="{lang}">
<header class="article__head">{hist}<h1>{E(p.title(lang))}</h1>
<p class="article__meta">{E(self.t(lang, "published"))} <time datetime="{p.published.date().isoformat()}">{fmt_date(p.published, lang, site)}</time>{modified}{(" · " + cat_links) if cat_links else ""}{reading}{(" · " + lang_links) if lang_links else ""}</p>
{date_note}{flags_html}</header>
<div class="article__layout">{f'<aside class="article__toc">{toc_html}</aside>' if toc_html else ""}
<div class="article__body prose">{body_html}</div></div>
{update_html}{gh}{notes_html}{related}
</article>"""
        desc = excerpt(p.body[lang]) if mode == "text" else self.t(lang, "card_note_post")
        crumbs = [(self.t(lang, "nav_articles"), C.lang_path("/articles/", lang))]
        if cats:
            crumbs.append((self.topic_name(cats[0], lang), C.lang_path(f"/category/{cats[0]}/", lang)))
        ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": p.title(lang)[:110],
              "datePublished": p.published.isoformat(), "dateModified": p.modified.isoformat(), "inLanguage": lang,
              "mainEntityOfPage": self.abs(path), "url": self.abs(path), "image": self.abs(self.og(p.key())),
              "author": {"@type": "Organization", "name": "Q-Stat", "url": self.abs("/")},
              "publisher": {"@type": "Organization", "name": "Q-Stat", "logo": {"@type": "ImageObject", "url": self.abs("/assets/site/logo.png")}},
              "description": desc}
        if cats:
            ld["articleSection"] = [self.topic_name(c, lang) for c in cats]
        extra = (f'<meta property="article:published_time" content="{p.published.isoformat()}">'
                 f'<meta property="article:modified_time" content="{p.modified.isoformat()}">')
        self.page(lang, path, p.title(lang), desc, main, alternates=alternates, og_key=p.key(), og_type="article",
                  jsonld=ld, crumbs=crumbs, active="articles", extra_head=extra, body_class="article-page")

    def editorial_notes(self, p, lang):
        out = []
        for n in p.meta.get("editorial_notes", []):
            if n["lang"] not in (lang, "*"):
                continue
            text = n["note"]
            if p.uses_original.get(lang) and ("team-member names" in text or "links withheld" in text):
                continue  # the local full text does not withhold these
            if text.startswith("unwrapped unsupported tags"):
                continue
            out.append(f'<li><time datetime="{n["date"]}">{short_date(datetime.fromisoformat(n["date"]), lang)}</time> — {E(_note(text, lang))}</li>')
        if not out:
            return ""
        return (f'<section class="editorial"><h2>{E(self.t(lang, "editorial"))}</h2><p class="muted">{E(self.t(lang, "editorial_lead"))}</p>'
                f'<ul>{"".join(out)}</ul></section>')

    def update_block(self, p, lang):
        site = self.site
        if not site.policy.update_blocks():
            return ""
        blocks = []
        for s in site.studies:
            direct = p.id in s.get("articles", [])
            rel = p.id in s.get("related_articles", [])
            if not (direct or rel) or s.get("kind") == "historical":
                continue
            target, mode = self.study_target(s, lang)
            title = self.t(lang, "update_title" if direct else "update_related")
            draft = f'<p class="update__draft">{E(self.t(lang, "update_draft"))}</p>' if site.texts.get("text_status") != "approved" else ""
            method = (f' <a class="btn" href="{target}#methodology">{E(self.t(lang, "study_method"))}</a>'
                      if mode == "full" and s["id"] in C.REPORT_IDS else "")
            status = "" if mode == "full" else f'<p class="muted">{E(self.status_label(s, mode, lang))}</p>'
            body = ""
            if direct:
                changes = "".join(f"<li>{E(c)}</li>" for c in s.get("changes", {}).get(lang, []))
                body = (f"<p>{E(s['update'][lang])}</p>"
                        f'<p class="update__period"><strong>{E(self.t(lang, "study_period"))}:</strong> {E(s["data_period"][lang])}</p>'
                        + (f'<p class="update__changes-title"><strong>{E(self.t(lang, "update_changes"))}</strong></p><ul class="update__changes">{changes}</ul>' if changes else ""))
            blocks.append(f"""<section class="update" aria-label="{E(title)}" data-study="{E(s["id"])}">
<p class="update__label">{E(title)} · {E(self.t(lang, "update_added"))} <time datetime="2026-11-28">{short_date(datetime(2026, 11, 28), lang)}</time></p>
<h2 class="update__title">{E(s["title"][lang])}</h2>{body}{status}
<p class="update__actions"><a class="btn btn--primary" href="{target}">{E(self.t(lang, "open_study" if mode == "full" else "open_card"))} →</a>{method}</p>
<p class="update__note">{E(self.t(lang, "update_note"))}</p>{draft}</section>""")
        return "".join(blocks)

    def related(self, p, lang):
        cats = set(c for c in p.categories if c != "uncategorized")
        cands = [q for q in self.visible_posts() if q.id != p.id and cats & set(q.categories)][:3]
        if not cands:
            return ""
        return (f'<section class="related"><h2>{E(self.t(lang, "related"))}</h2><div class="post-list">'
                + "".join(self.post_item(q, lang, with_cover=False) for q in cands) + "</div></section>")

    # ------------------------------------------------------------------ listings
    def listing(self, lang, path, title, lead, posts, active, alternates=None, crumbs=None, kind="listing"):
        items = "".join(self.post_item(p, lang) for p in posts)
        main = f"""<header class="page-head"><h1>{E(title)}</h1>{f'<p class="lead">{E(lead)}</p>' if lead else ""}</header>
<div class="post-list post-list--covers">{items}</div>"""
        self.page(lang, path, title, lead or title, main, alternates=alternates or {l: C.lang_path(path if lang == "ru" else path[3:], l) for l in C.LANGS},
                  active=active, crumbs=crumbs, body_class=kind)

    def articles_page(self, lang):
        self.listing(lang, C.lang_path("/articles/", lang), self.t(lang, "articles_title"), self.t(lang, "articles_lead"),
                     self.visible_posts(), "articles", alternates={l: C.lang_path("/articles/", l) for l in C.LANGS})

    def category_pages(self, lang):
        for slug in self.topic_pages():
            posts = [p for p in self.visible_posts() if slug in p.categories]
            name = self.topic_name(slug, lang)
            self.listing(lang, C.lang_path(f"/category/{slug}/", lang), name, f'{self.t(lang, "category")}: {name}', posts, "articles",
                         alternates={l: C.lang_path(f"/category/{slug}/", l) for l in C.LANGS},
                         crumbs=[(self.t(lang, "nav_articles"), C.lang_path("/articles/", lang))], kind="category")

    def archive_pages(self, lang):
        by_year = defaultdict(lambda: defaultdict(list))
        for p in self.visible_posts():
            by_year[p.published.year][p.published.month].append(p)
        months = self.site.i18n[lang]["months"]
        blocks = []
        for y in sorted(by_year, reverse=True):
            mlist = "".join(
                f'<li><a href="{href(C.lang_path(f"/{y}/{m:02d}/", lang))}">{E(months[m - 1])}</a> <span class="muted">({len(by_year[y][m])})</span><ul>'
                + "".join(f'<li><a href="{self.post_link(p, lang)[0]}">{E(p.title(lang))}</a></li>' for p in by_year[y][m]) + "</ul></li>"
                for m in sorted(by_year[y], reverse=True))
            blocks.append(f'<section class="archive-year"><h2><a href="{href(C.lang_path(f"/{y}/", lang))}">{y}</a></h2><ul class="archive-months">{mlist}</ul></section>')
            arch = [(self.t(lang, "archive_title"), C.lang_path("/archive/", lang))]
            yposts = [p for m in sorted(by_year[y], reverse=True) for p in by_year[y][m]]
            self.listing(lang, C.lang_path(f"/{y}/", lang), f'{self.t(lang, "archive_title")}: {y}', "", yposts, "archive",
                         alternates={l: C.lang_path(f"/{y}/", l) for l in C.LANGS}, crumbs=arch, kind="archive-year")
            for m in by_year[y]:
                self.listing(lang, C.lang_path(f"/{y}/{m:02d}/", lang), f"{months[m - 1].capitalize()} {y}", "", by_year[y][m], "archive",
                             alternates={l: C.lang_path(f"/{y}/{m:02d}/", l) for l in C.LANGS},
                             crumbs=arch + [(str(y), C.lang_path(f"/{y}/", lang))], kind="archive-month")
        main = f"""<header class="page-head"><h1>{E(self.t(lang, "archive_title"))}</h1><p class="lead">{E(self.t(lang, "archive_lead"))}</p></header>
{"".join(blocks)}"""
        self.page(lang, C.lang_path("/archive/", lang), self.t(lang, "archive_title"), self.t(lang, "archive_lead"), main,
                  alternates={l: C.lang_path("/archive/", l) for l in C.LANGS}, active="archive", body_class="archive")
        return sorted((y, m) for y in by_year for m in by_year[y])

    # ------------------------------------------------------------------ static pages
    def about(self, lang):
        s = self.site.texts
        hist = self.site.post(74)
        archive = ""
        if hist and self.post_mode(hist) == "text" and lang in hist.langs:
            body, _ = self.process_body(hist, lang)
            archive = (f'<section class="archive-copy"><h2>{E(self.t(lang, "about_archive"))}</h2>'
                       f'<div class="prose">{body}</div>{self.editorial_notes(hist, lang)}</section>')
        main = f"""<article class="article"><header class="article__head"><h1>{E(self.t(lang, "about_title"))}</h1></header>
<div class="prose">{s["about"][lang]}</div>{archive}</article>"""
        self.page(lang, C.lang_path("/about/", lang), self.t(lang, "about_title"), excerpt(s["about"][lang]), main,
                  alternates={l: C.lang_path("/about/", l) for l in C.LANGS}, active="about", body_class="about")

    def methodology(self, lang):
        s = self.site.texts
        rows = []
        for st in self.site.studies:
            target, mode = self.study_target(st, lang)
            m = (f' · <a href="{target}#methodology">{E(self.t(lang, "study_method"))}</a>'
                 if mode == "full" else "")
            rows.append(f'<li><a href="{target}">{E(st["title"][lang])}</a>{m}<br><span class="muted">{E("; ".join(st["sources"][lang]))}</span></li>')
        main = f"""<article class="article"><header class="article__head"><h1>{E(self.t(lang, "methodology_title"))}</h1></header>
<div class="prose">{s["methodology"][lang]}<h2>{E(self.t(lang, "studies_title"))}</h2><ul class="method-list">{"".join(rows)}</ul></div></article>"""
        self.page(lang, C.lang_path("/methodology/", lang), self.t(lang, "methodology_title"), excerpt(s["methodology"][lang]), main,
                  alternates={l: C.lang_path("/methodology/", l) for l in C.LANGS}, body_class="methodology")

    def search(self, lang):
        main = f"""<header class="page-head"><h1>{E(self.t(lang, "search_title"))}</h1><p class="lead">{E(self.t(lang, "search_hint"))}</p></header>
<form class="search-form" role="search" action="{href(C.lang_path("/search/", lang))}" method="get">
<label for="q">{E(self.t(lang, "search_label"))}</label>
<div class="search-form__row"><input id="q" name="q" type="search" autocomplete="off" spellcheck="false">
<button class="btn btn--primary" type="submit">{E(self.t(lang, "search_button"))}</button></div></form>
<p class="search-status" id="search-status" role="status" aria-live="polite" data-empty="{E(self.t(lang, "search_empty"))}" data-found="{E(self.t(lang, "search_found"))}"></p>
<ol class="search-results" id="search-results"></ol>
<noscript><p class="notice">{E(self.t(lang, "search_noscript"))}</p></noscript>"""
        self.page(lang, C.lang_path("/search/", lang), self.t(lang, "search_title"), self.t(lang, "search_hint"), main,
                  alternates={l: C.lang_path("/search/", l) for l in C.LANGS}, active="search", noindex=True,
                  extra_head=f'<script src="/assets/site/search.js" defer data-index="/assets/site/search-index.{lang}.json"></script>',
                  body_class="search")

    def privacy(self, lang):
        """Privacy notice (152-FZ art. 18.1). Describes the site as built: without Metrika — no cookies, no counters;
        with Metrika — the counter, Yandex as processor, consent and its withdrawal (QSTAT_SOURCE_LICENSES §8)."""
        pv = self.site.texts["privacy"]
        parts = [pv["intro"][lang], pv["static"][lang]]
        if self.analytics_enabled():
            m = self.analytics_cfg()
            parts.append(pv["metrika"][lang].replace("{contact}", E(m.get("operator_contact", ""))))
            self.consent_page(lang)
        else:
            parts.append(pv["metrika_off"][lang])
        parts.append(pv["contact"][lang])
        main = f"""<article class="article"><header class="article__head"><h1>{E(self.t(lang, "privacy_title"))}</h1>
<p class="article__meta">{E(self.t(lang, "privacy_updated"))} <time datetime="{pv["updated"]}">{short_date(datetime.fromisoformat(pv["updated"]), lang)}</time></p></header>
<div class="prose">{"".join(parts)}</div></article>"""
        self.page(lang, C.lang_path("/privacy/", lang), self.t(lang, "privacy_title"), self.t(lang, "privacy_lead"), main,
                  alternates={l: C.lang_path("/privacy/", l) for l in C.LANGS}, body_class="privacy")

    def consent_page(self, lang):
        """The consent text as a separate document (152-FZ art. 9 as amended by 156-FZ). Built only with Metrika."""
        pv = self.site.texts["privacy"]
        m = self.analytics_cfg()
        main = f"""<article class="article"><header class="article__head"><h1>{E(self.t(lang, "consent_title"))}</h1></header>
<div class="prose">{pv["consent"][lang].replace("{contact}", E(m.get("operator_contact", "")))}</div></article>"""
        self.page(lang, C.lang_path("/consent/", lang), self.t(lang, "consent_title"), self.t(lang, "consent_title"), main,
                  alternates={l: C.lang_path("/consent/", l) for l in C.LANGS}, noindex=True, body_class="privacy")

    def not_found(self):
        blocks = "".join(
            f'<section class="nf" lang="{l}" data-lang="{l}"><h1>{E(self.t(l, "not_found_title"))}</h1><p>{E(self.t(l, "not_found_text"))}</p>'
            f'<p><a class="btn btn--primary" href="{href(C.lang_path("/", l))}">{E(self.t(l, "not_found_home"))}</a> '
            f'<a class="btn" href="{href(C.lang_path("/search/", l))}">{E(self.t(l, "nav_search"))}</a> '
            f'<a class="btn" href="{href(C.lang_path("/archive/", l))}">{E(self.t(l, "nav_archive"))}</a></p></section>'
            for l in C.LANGS)
        self.page("ru", "/404.html", self.t("ru", "not_found_title"), self.t("ru", "not_found_text"), blocks, noindex=True, body_class="not-found")


NOTE_RU = [
    (r"^internal link (\S+) updated to the current address (\S+)$", "внутренняя ссылка обновлена на текущий адрес {1}"),
    (r"^internal link (\S+) switched from http:// to a site-relative address$", "внутренняя ссылка {0} переведена с http:// на адрес внутри сайта"),
    (r"^broken link .*FORMAT.*$", "исправлена битая ссылка: адрес вёл на описание функции FORMAT, как в русской версии"),
    (r"^(\d+) team-member names replaced.*$", "имена участников команды ({0}) заменены ролями до получения их согласия"),
    (r"^links withheld in the committed text pending decision (\S+)$", "ссылки скрыты до решения владельца ({0})"),
    (r"^(\d+) Power BI publish-to-web iframe\(s\) replaced.*$", "встроенный отчёт Power BI ({0}) заменён пояснением; историческое встраивание не загружается"),
]
NOTE_EN = [
    (r"^internal link (\S+) updated to the current address (\S+)$", "internal link updated to the current address {1}"),
    (r"^internal link (\S+) switched from http:// to a site-relative address$", "internal link {0} switched from http:// to a site address"),
    (r"^broken link .*FORMAT.*$", "broken link fixed: it pointed to the FORMAT function page, as in the Russian version"),
    (r"^(\d+) team-member names replaced.*$", "team members' names ({0}) replaced by roles pending their consent"),
    (r"^links withheld in the committed text pending decision (\S+)$", "links withheld pending the owner's decision ({0})"),
    (r"^(\d+) Power BI publish-to-web iframe\(s\) replaced.*$", "embedded Power BI report ({0}) replaced by a note; the historical embed is not loaded"),
]


def _note(text: str, lang: str) -> str:
    from urllib.parse import unquote
    for pat, tpl in (NOTE_RU if lang == "ru" else NOTE_EN):
        m = re.match(pat, text)
        if m:
            return tpl.format(*[unquote(g) for g in m.groups()])
    return text
