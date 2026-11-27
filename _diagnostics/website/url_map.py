"""Stage 17 — old → new URL map for the q-stat.ru migration (proposal; nothing is deployed).

Inputs: content_registry.json, media_inventory.json, live_audit.json (optional), the dump (attachments).
Output: url_map.csv and url_map.json next to this script.

handling:
  keep            — same URL, physical static file in the new site (HTTP 200), no redirect
  keep_rewrite    — same public URL; served from an ASCII directory by an internal .htaccess rewrite
                    (only for Cyrillic slugs, fallback = UTF-8 directory name)
  redirect_301    — permanent redirect to new_url
  gone_410        — removed on purpose (WordPress internals, denied media, spam feeds)
  new             — URL that did not exist before
Patterns (rows with '*') are implemented as .htaccess rules, not files.

Run:  .venv\\Scripts\\python.exe -I _diagnostics/website/url_map.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from urllib.parse import quote, unquote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wp_dump  # noqa: E402

ROOT = HERE.parent.parent
DUMP = ROOT / "data" / "q-stat.ru" / "u946446_q-stat.sql"
S = "https://q-stat.ru"
ALLOWED_MEDIA = {"owner_brand", "owner_screenshot"}  # proposal; still needs owner confirmation (WEB-B4)
REPORTS = ["coronavirus", "dtp", "hs-duels", "long-term", "panoramas", "voting2018", "waste", "wasteRussia"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    reg = json.loads((HERE / "content_registry.json").read_text("utf-8"))
    media = json.loads((HERE / "media_inventory.json").read_text("utf-8"))
    live = {}
    lp = HERE / "live_audit.json"
    if lp.exists():
        la = json.loads(lp.read_text("utf-8"))
        for sect in ("pages", "variants", "taxonomy_and_service"):
            for r in la.get(sect, []):
                live[r["url"]] = r
        # media HEAD results are not used: they were answered by the WAF block (403), not by the files
    rows = []

    def add(old, new, kind, handling, sid=None, lang=None, note=""):
        lv = live.get(old, {})
        rows.append({"old_url": old, "new_url": new, "type": kind, "handling": handling,
                     "redirect_301": "yes" if handling == "redirect_301" else "no",
                     "source_id": sid, "lang": lang,
                     "live_status": lv.get("status"), "live_location": lv.get("location"), "note": note})

    add(S + "/", S + "/", "home", "keep", lang="ru", note="new home page (WordPress front = latest posts)")
    add(S + "/en/", S + "/en/", "home", "keep", lang="en")
    by_id = {}
    for it in reg:
        by_id[it["source_id"]] = it
        if not it["original_url"]:
            continue
        cyr = bool(it["slug_percent_encoded"])
        h = "keep_rewrite" if cyr else "keep"
        study = f"; add 2026 block -> /reports/{it['new_study']}/" if it["study_relation"] == "direct" else ""
        note = ("Cyrillic slug: canonical stays percent-encoded lower-case" if cyr else "") + study
        add(it["original_url"], it["original_url"], it["type"], h, it["source_id"], "ru", note.strip("; "))
        if it["original_url_en"]:
            add(it["original_url_en"], it["original_url_en"], it["type"], h, it["source_id"], "en")
        else:
            add(f"{S}/en/{it['slug_percent_encoded'] or it['slug']}/", it["original_url"], it["type"] + " (no EN text)",
                "redirect_301", it["source_id"], "en", "WPGlobus answers /en/ with RU fallback; not checked live")
        for old in it["old_slugs"]:
            add(f"{S}/{quote(old)}/", it["original_url"], it["type"] + " (old slug)", "redirect_301",
                it["source_id"], "ru", "WordPress _wp_old_slug; today served by WordPress")
        qkey = "page_id" if it["type"] == "page" else "p"
        add(f"{S}/?{qkey}={it['source_id']}", it["original_url"], it["type"] + " (shortlink)", "redirect_301",
            it["source_id"], None, "query-string rule in .htaccess")
        add(f"{S}/{it['slug_percent_encoded'] or it['slug']}/feed/", S + "/feed/", "comment feed", "redirect_301",
            it["source_id"], None, "per-post comment feed; comments are not migrated")

    cats = sorted({c for it in reg for c in it["categories"]})
    for c in cats:
        if c == "uncategorized":
            add(f"{S}/category/{c}/", S + "/archive/", "category", "redirect_301", note="'Uncategorized' is not a topic")
            add(f"{S}/en/category/{c}/", S + "/en/archive/", "category", "redirect_301", lang="en")
        else:
            add(f"{S}/category/{c}/", f"{S}/category/{c}/", "category", "keep", lang="ru", note="topic page")
            add(f"{S}/en/category/{c}/", f"{S}/en/category/{c}/", "category", "keep", lang="en")
    years = sorted({it["published_local"][:4] for it in reg if it["original_url"]})
    months = sorted({it["published_local"][:7] for it in reg if it["original_url"]})
    for y in years:
        add(f"{S}/{y}/", f"{S}/{y}/", "year archive", "keep", note="physical year page")
    for m in months:
        y, mo = m.split("-")
        add(f"{S}/{y}/{mo}/", f"{S}/{y}/{mo}/", "month archive", "keep", note="linked from the WordPress Archives widget")
    add(S + "/author/admin/", S + "/about/", "author archive", "redirect_301", note="also removes login-name exposure")
    add(S + "/feed/", S + "/feed/", "rss", "keep", lang="ru", note="static RSS 2.0 (served via DirectoryIndex/rewrite)")
    add(S + "/en/feed/", S + "/en/feed/", "rss", "keep", lang="en")
    add(S + "/comments/feed/", "", "comments rss", "gone_410", note="no comments on the new site")
    add(S + "/sitemap.xml", S + "/sitemap.xml", "sitemap", "keep", note="today 301 -> /wp-sitemap.xml")
    add(S + "/wp-sitemap.xml", S + "/sitemap.xml", "sitemap", "redirect_301")
    add(S + "/wp-sitemap-*.xml", S + "/sitemap.xml", "sitemap", "redirect_301", note="pattern")
    add(S + "/robots.txt", S + "/robots.txt", "robots", "keep", note="rewritten for the static site")
    add(S + "/?s=*", S + "/search/?q=*", "search", "redirect_301", note="pattern; WordPress search -> local search")
    add(S + "/page/*", S + "/archive/", "pagination", "redirect_301", note="pattern; WP had 1 page (100 per page)")

    # attachments (pages and files)
    posts = wp_dump.as_dicts(DUMP, "wp_posts")
    rights = {m["path"]: m for m in media}
    for a in (p for p in posts if p["post_type"] == "attachment"):
        parent = by_id.get(a["post_parent"])
        target = parent["original_url"] if parent and parent["original_url"] else S + "/"
        add(f"{S}/?attachment_id={a['ID']}", target, "attachment page", "redirect_301", a["ID"])
        if parent and parent["original_url"]:
            add(f"{parent['original_url']}{a['post_name']}/", target, "attachment page", "redirect_301", a["ID"],
                note="WordPress attachment permalink")
    for m in media:
        if m["kind"] == "plugin_cache":
            continue
        url = S + "/wp-content/uploads/" + quote(m["path"])
        if m["rights"] in ALLOWED_MEDIA:
            h, note = "keep", f"same path in public build; rights={m['rights']} (owner confirms)"
        else:
            h, note = "gone_410", f"rights={m['rights']}: excluded from public build (deny by default)"
        if m["kind"] == "thumbnail" and not m["referenced_by_content"]:
            note += "; unreferenced thumbnail — not copied (404 acceptable)"
            h = "gone_410" if h == "gone_410" else "drop_404"
        add(url, url if h == "keep" else "", "media/" + m["kind"], h, m["attachment_id"], note=note)

    for pat, note in [("/wp-admin/*", ""), ("/wp-login.php", ""), ("/xmlrpc.php", ""), ("/wp-json/*", "REST API exposes the user list"),
                      ("/wp-includes/*", ""), ("/wp-content/plugins/*", ""), ("/wp-content/themes/*", ""),
                      ("/wp-*.php", ""), ("/readme.html", "reveals WordPress"), ("/license.txt", ""), ("/error_log", "must never be public"),
                      ("/u946446_q-stat.sql", "must never be public"), ("/wp-config.php", "")]:
        add(S + pat, "", "wordpress internal", "gone_410", note=("pattern; " if "*" in pat else "") + note)
    for f in ("mailru-domainn7e4e9PdHARmFClH.html", "yandex_b4b41ffb885c80e3.html"):
        add(f"{S}/{f}", f"{S}/{f}", "webmaster verification", "keep", note="copy only if the owner still uses the service")
    add(S + "/reports/cs2-tournament/", S + "/reports/cs2-tournament/", "static report", "keep",
        note="already static; public build only after WEB-B6 (player nicknames)")
    add(S + "/reports/cs2-tournament", S + "/reports/cs2-tournament/", "static report", "redirect_301", note="trailing slash (Apache mod_dir)")
    for r in REPORTS:
        add("", f"{S}/reports/{r}/", "interactive report", "new", note="from web/reports; public build per QSTAT_PUBLICATION_BLOCKERS")
    for p_, n in [("/reports/", "study catalogue"), ("/archive/", "archive by year"), ("/search/", "local search"),
                  ("/methodology/", "sources & methodology hub"), ("/en/reports/", ""), ("/en/archive/", ""),
                  ("/en/search/", ""), ("/en/methodology/", ""), ("/404.html", "ErrorDocument 404")]:
        add("", S + p_, "site page", "new", note=n)
    add("http://q-stat.ru/*", "https://q-stat.ru/*", "host", "redirect_301", note="today HTTP answers 200 (duplicate host)")
    add("https://www.q-stat.ru/*", "https://q-stat.ru/*", "host", "redirect_301", note="already 301 today")

    fields = list(rows[0])
    with (HERE / "url_map.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    (HERE / "url_map.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    from collections import Counter
    print(len(rows), "rows", dict(Counter(r["handling"] for r in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
