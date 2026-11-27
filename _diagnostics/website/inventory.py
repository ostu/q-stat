"""Stage 17 — offline inventory of the q-stat.ru WordPress archive (data/q-stat.ru, read-only).

Reads the mysqldump and the file tree as DATA (no PHP is executed, nothing is written into the
archive, no network). Writes sanitised, commit-safe outputs next to this script:

  archive_profile.json   — size, structure, CMS/WP/plugin/theme versions, sensitive-file presence (no values)
  content_registry.json  — every post/page/form with dates, taxonomy, languages, media, links, mapping
  media_inventory.json   — attachments and upload files, references, rights class

Sanitising rules (SECURITY_AUDIT, Stage 17 brief): no secret values, no e-mails/IPs, no Power BI
publish-to-web ids (counted only), Google document / Maps ids truncated, personal social links
reduced to host, names of hackathon team members never copied (texts are not exported here).

Run:  .venv\\Scripts\\python.exe -I _diagnostics/website/inventory.py
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wp_dump  # noqa: E402

ROOT = HERE.parent.parent
ARCHIVE = ROOT / "data" / "q-stat.ru"
DUMP = ARCHIVE / "u946446_q-stat.sql"
SITE = "https://q-stat.ru"
GMT_OFFSET = 10  # wp_options.gmt_offset

# ---- editorial mapping (Stage 17 decisions proposed to the owner) -------------------------------
STUDY = {  # post slug -> (new study id, relation)
    "coronavirus-2019-ncov": ("coronavirus", "direct"),
    "dtp-russia": ("dtp", "direct"),
    "hearthstone-duels-analytics": ("hs-duels", "direct"),
    "unfinished-buildings-vladivostok": ("long-term", "direct"),
    "google-street-view-panoramas-statistics": ("panoramas", "direct"),
    "elections-and-rigging-2018": ("voting2018", "direct"),
    "waste-in-the-primorskiy-kray": ("waste", "direct"),
    "recycling-in-the-russian-federation": ("wasteRussia", "direct"),
    "date-total-vs-by-day": ("panoramas", "related"),  # technique article built on the panoramas model
    "open-data": (None, "sources page for coronavirus/dtp"),
}
TEAM_PROJECT = {  # posts that describe team work (names in the original text) -> blocker id
    "waste-in-the-primorskiy-kray": "WS-10",
    "recycling-in-the-russian-federation": "WR-11",
    "lod2020-gazprombank": "WEB-B5",
    "lod2020-final": "WEB-B5",
}
# rights class of uploaded originals (by file name); anything absent = "unknown"
RIGHTS = {
    "q-logo.png": "owner_brand", "q-logo-1.png": "owner_brand", "cropped-q-logo.png": "owner_brand",
    "cropped-logo_w60.jpg": "owner_brand", "cropped-logo_w60-1.jpg": "owner_brand",
    "gen340x2_2718402.jpg": "third_party_unverified", "vybory.jpg": "third_party_unverified",
    "r5_213_2030_1357_w1200_h678_fmax.jpg": "third_party_unverified",
    "1516966401_gulflifestyle-15062017-business-01.jpg": "third_party_unverified",
    "5074279.jpg": "third_party_unverified", "1525664528260_big_vlru.jpg": "third_party_unverified",
    "s1.jpg": "owner_screenshot", "pbi02_s2-1.jpg": "owner_screenshot", "pbi02_s3.jpg": "owner_screenshot",
    "mini_screen2.jpg": "owner_screenshot", "pbi01_main.jpg": "owner_screenshot", "pbi03_main.jpg": "owner_screenshot",
    "pbi03_s1.jpg": "owner_screenshot", "pbi04_s1.jpg": "owner_screenshot", "pbi04_s2.jpg": "owner_screenshot",
    "pbi04_s3.jpg": "owner_screenshot", "pbi04_s4.jpg": "owner_screenshot", "pbi04_s5.jpg": "owner_screenshot",
    "pbi04_main.jpg": "owner_screenshot", "pbi04_s6.jpg": "owner_screenshot",
    "pbi_coronavirus_main.jpg": "owner_screenshot", "pbi_coronavirus_main2.jpg": "owner_screenshot",
    "google_street_views_stats_example.jpg": "owner_screenshot", "pbi05_main.jpg": "owner_screenshot",
    "pbi06_main.jpg": "owner_screenshot", "hs-duels_main.jpg": "owner_screenshot",
    "map.png": "team_screenshot", "map350_216.png": "team_screenshot", "screen_for_logo.jpg": "team_screenshot",
    "main.jpg": "unknown", "main_image.jpg": "unknown",
}
RIGHTS_NOTE = {
    "owner_brand": "logo of the site; owner confirms",
    "owner_screenshot": "screenshot of the owner's own Power BI report; may contain third-party base maps/data",
    "team_screenshot": "screenshot of a hackathon team product (WEB-B5)",
    "third_party_unverified": "stock/news photo, origin not recorded — deny by default",
    "ai_generated": "AI-generated illustration; owner confirms the generator's terms",
    "unknown": "origin not established — deny by default",
}


def _rights(name: str) -> str:
    if name.lower().startswith("chatgpt-image"):
        return "ai_generated"
    return RIGHTS.get(name, "unknown")


def _split_lang(text: str) -> dict[str, str]:
    """WPGlobus stores '{:ru}…{:}{:en}…{:}'. Plain text = ru."""
    if "{:" not in text:
        return {"ru": text} if text else {}
    out = {}
    for lang, body in re.findall(r"\{:([a-z]{2})\}(.*?)\{:\}", text, re.S):
        out[lang] = out.get(lang, "") + body
    return out


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|<!--.*?-->", " ", html, flags=re.S)).strip()


def _sanitize_url(u: str) -> str | None:
    """Return a commit-safe form of an external URL, or None for Power BI embeds (counted elsewhere)."""
    u = u.replace("&amp;", "&")
    p = urlparse(u)
    h = p.netloc.lower()
    if "powerbi.com" in h:
        return None
    if h == "docs.google.com":
        m = re.search(r"/d/([A-Za-z0-9_\-]+)", p.path)
        return f"https://docs.google.com/spreadsheets/d/{m.group(1)[:6]}…" if m else "https://docs.google.com/…"
    if "google." in h and "/maps" in p.path:
        return f"https://{h}/maps/… (personal map/contributor link, id withheld)"
    if h in ("www.facebook.com", "facebook.com", "vk.com"):
        return f"https://{h}/… (personal social profile)"
    return u


def _local(ts: str) -> str:
    return ts.replace(" ", "T") + f"+{GMT_OFFSET:02d}:00"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not DUMP.exists():
        print("archive dump not found:", DUMP.relative_to(ROOT))
        return 1
    cols = wp_dump.columns(DUMP)
    rows = wp_dump.read_tables(DUMP)
    posts = [dict(zip(cols["wp_posts"], r)) for r in rows["wp_posts"]]
    pmeta = [dict(zip(cols["wp_postmeta"], r)) for r in rows["wp_postmeta"]]
    opts = {r[1]: r[2] for r in rows["wp_options"]}
    terms = {r[0]: r for r in rows["wp_terms"]}
    tt = {r[0]: r for r in rows["wp_term_taxonomy"]}
    rel = [r for r in rows["wp_term_relationships"]]
    comments = [dict(zip(cols["wp_comments"], r)) for r in rows.get("wp_comments", [])]

    by_id = {p["ID"]: p for p in posts}
    meta: dict[int, dict[str, list]] = {}
    for m in pmeta:
        meta.setdefault(m["post_id"], {}).setdefault(m["meta_key"], []).append(m["meta_value"])
    revisions: dict[int, list[str]] = {}
    for p in posts:
        if p["post_type"] == "revision":
            revisions.setdefault(p["post_parent"], []).append(p["post_date"])
    tax: dict[int, dict[str, list[str]]] = {}
    for oid, ttid, _ in rel:
        t = tt[ttid]
        tax.setdefault(oid, {}).setdefault(t[2], []).append(terms[t[1]][2])

    # ---- files -----------------------------------------------------------------------------------
    uploads = ARCHIVE / "wp-content" / "uploads"
    upload_files = sorted(p for p in uploads.rglob("*") if p.is_file())
    attach_files = {}
    for p in posts:
        if p["post_type"] == "attachment":
            rel_path = (meta.get(p["ID"], {}).get("_wp_attached_file") or [""])[0]
            attach_files[p["ID"]] = rel_path

    # ---- registry --------------------------------------------------------------------------------
    url_rx = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""")
    registry = []
    referenced_uploads: Counter = Counter()
    for p in sorted(posts, key=lambda x: x["ID"]):
        if p["post_type"] not in ("post", "page", "wpforms"):
            continue
        pid = p["ID"]
        content = p["post_content"]
        langs = _split_lang(content)
        titles = _split_lang(p["post_title"])
        slug_raw = p["post_name"]
        slug = unquote(slug_raw)
        urls = url_rx.findall(content)
        pbi = sorted({u for u in urls if "powerbi.com" in u})
        internal, external, github, images = [], [], [], []
        for u in dict.fromkeys(urls):
            host = urlparse(u).netloc.lower()
            if host in ("q-stat.ru", "www.q-stat.ru"):
                path = urlparse(u).path
                if "/wp-content/uploads/" in path:
                    images.append(unquote(path.split("/wp-content/uploads/")[1]))
                else:
                    internal.append(u)
            elif u.startswith("#"):
                continue
            elif "powerbi.com" in host:
                continue
            else:
                s = _sanitize_url(u)
                if s and host == "github.com":
                    github.append(s)
                elif s:
                    external.append(s)
        for img in images:
            referenced_uploads[img] += 1
        thumb_id = int((meta.get(pid, {}).get("_thumbnail_id") or [0])[0] or 0)
        featured = attach_files.get(thumb_id)
        if featured:
            referenced_uploads[featured] += 1
        children = [a for a in posts if a["post_type"] == "attachment" and a["post_parent"] == pid]
        missing = [i for i in images if not (uploads / i).exists()]
        study, relation = STUDY.get(slug, (None, None))
        is_public = p["post_status"] == "publish" and p["post_type"] in ("post", "page")
        url = f"{SITE}/{slug_raw}/" if is_public else None
        en_url = f"{SITE}/en/{slug_raw}/" if is_public and "en" in langs else None
        revs = sorted(revisions.get(pid, []))
        date_note = None
        if pid == 1:
            date_note = ("post_date 2016-05-10 is inherited from the default 'hello-world' post (old slug); "
                         "WordPress user registered 2018-08-24; see PROJECT_TIMELINE contradiction #1")
        flags = []
        if slug in TEAM_PROJECT:
            flags.append(f"team_members_named_in_text ({TEAM_PROJECT[slug]})")
        if any("personal social profile" in e for e in external):
            flags.append("personal_social_links")
        if any("personal map" in e for e in external):
            flags.append("personal_maps_contributor_link")
        if slug == "hearthstone-duels-analytics":
            flags.append("links_to_published_google_sheets (A9)")
        if slug.startswith("разработка-интерактивного-дашборда"):
            flags.append("links_to_static_report /reports/cs2-tournament/ (player nicknames — check)")
        if pbi:
            method = "migrate_text_ru_en; replace Power BI iframe by archived screenshot + note"
        else:
            method = "migrate_text_ru_en" if "en" in langs else "migrate_text_ru"
        if study and relation == "direct":
            method += f"; add dated block 'Updated interactive study, 2026' -> /reports/{study}/"
        if p["post_type"] == "wpforms":
            method = "exclude (inactive WPForms form, never embedded)"
        registry.append({
            "source_id": pid,
            "type": p["post_type"],
            "status": p["post_status"],
            "title": {k: _plain(v) for k, v in titles.items()},
            "slug": slug,
            "slug_percent_encoded": slug_raw if slug_raw != slug else None,
            "original_url": url,
            "original_url_en": en_url,
            "published_local": _local(p["post_date"]) if p["post_date"] else None,
            "published_gmt": p["post_date_gmt"].replace(" ", "T") + "Z" if p["post_date_gmt"] else None,
            "modified_local": _local(p["post_modified"]) if p["post_modified"] else None,
            "revisions": {"count": len(revs), "first": revs[0] if revs else None, "last": revs[-1] if revs else None},
            "date_note": date_note,
            "author": "site owner (single WordPress account)" if p["post_author"] else None,
            "categories": tax.get(pid, {}).get("category", []),
            "tags": tax.get(pid, {}).get("post_tag", []),
            "languages": sorted(langs),
            "wpglobus_language_meta": (meta.get(pid, {}).get("wpglobus_language") or [None])[0],
            "has_text": bool(_plain(content)),
            "text_chars": {k: len(_plain(v)) for k, v in langs.items()},
            "featured_image": featured,
            "inline_images": images,
            "missing_local_images": missing,
            "attachments": [a["ID"] for a in children],
            "embeds": {
                "powerbi_publish_to_web": len(pbi),
                "iframes": len(re.findall(r"<iframe\b", content, re.I)),
                "code_blocks": len(re.findall(r"<pre\b", content, re.I)),
                "tables": len(re.findall(r"<table\b", content, re.I)),
                "shortcodes": sorted(set(re.findall(r"\[([a-z_\-]+)[ \]]", content))),
            },
            "github_links": sorted(set(github)),
            "internal_links": sorted(set(internal)),
            "external_links": sorted(set(external)),
            "old_slugs": [unquote(s) for s in meta.get(pid, {}).get("_wp_old_slug", [])],
            "comments": {"status": p["comment_status"], "count_field": p["comment_count"]},
            "new_study": study,
            "study_relation": relation,
            "rights": ("owner text; team project — consent needed for names/materials" if slug in TEAM_PROJECT
                       else "owner text (single author account)") if is_public else "n/a",
            "publication_flags": flags,
            "migration": method,
        })

    # ---- media -----------------------------------------------------------------------------------
    media = []
    size_rx = re.compile(r"-(\d+)x(\d+)(\.[a-z]+)$", re.I)
    originals = set(attach_files.values())
    for f in upload_files:
        rel_path = f.relative_to(uploads).as_posix()
        if rel_path.startswith("wpforms/"):
            kind = "plugin_cache"
        elif rel_path in originals:
            kind = "original"
        elif size_rx.search(rel_path) and size_rx.sub(r"\3", rel_path) in originals:
            kind = "thumbnail"
        else:
            kind = "orphan"
        name = Path(size_rx.sub(r"\3", rel_path)).name
        media.append({
            "path": rel_path,
            "bytes": f.stat().st_size,
            "sha256_12": hashlib.sha256(f.read_bytes()).hexdigest()[:12],
            "kind": kind,
            "attachment_id": next((i for i, a in attach_files.items() if a == rel_path), None),
            "referenced_by_content": referenced_uploads.get(rel_path, 0),
            "rights": _rights(name) if kind != "plugin_cache" else "n/a",
        })
    missing_attachments = [{"id": i, "path": a} for i, a in attach_files.items() if not (uploads / a).exists()]

    # ---- archive profile (no values of secrets) ---------------------------------------------------
    def dsize(p: Path) -> int:
        return sum(x.stat().st_size for x in p.rglob("*") if x.is_file()) if p.is_dir() else p.stat().st_size

    top = {p.name: dsize(p) for p in sorted(ARCHIVE.iterdir())}
    ver = re.search(r"\$wp_version = '([^']+)'", (ARCHIVE / "wp-includes" / "version.php").read_text("utf-8", "replace"))
    def header(p: Path, key: str):
        m = re.search(rf"^\s*\*?\s*{key}:\s*(.+)$", p.read_text("utf-8", "replace"), re.M) if p.exists() else None
        return m.group(1).strip() if m else None
    plugins = {}
    for d in sorted((ARCHIVE / "wp-content" / "plugins").iterdir()):
        if d.is_dir():
            main_file = next((f for f in d.glob("*.php") if "Plugin Name:" in f.read_text("utf-8", "replace")), None)
            plugins[d.name] = {"version": "v" + header(main_file, "Version") if main_file else None,
                               "active": d.name + "/" in "".join(re.findall(r'"([^"]+\.php)"', opts.get("active_plugins", "")))}
    themes = {d.name: {"version": ("v" + header(d / "style.css", "Version")) if header(d / "style.css", "Version") else None, "active": d.name == opts.get("stylesheet")}
              for d in sorted((ARCHIVE / "wp-content" / "themes").iterdir()) if d.is_dir()}
    secret_options = [k for k in ("mailserver_pass", "mailserver_login", "ninja_forms_oauth_client_secret", "admin_email")
                      if opts.get(k)]
    cfg = (ARCHIVE / "wp-config.php").read_text("utf-8", "replace") if (ARCHIVE / "wp-config.php").exists() else ""
    salts = len(re.findall(r"define\(\s*'(AUTH|SECURE_AUTH|LOGGED_IN|NONCE)_(KEY|SALT)'", cfg))
    comment_stats = Counter(f"{c['comment_type'] or 'comment'}:{c['comment_approved']}" for c in comments)
    profile = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "archive_path": "data/q-stat.ru (outside Git; read-only)",
        "total_bytes": sum(top.values()),
        "file_count": sum(1 for _ in ARCHIVE.rglob("*") if _.is_file()),
        "top_level_bytes": top,
        "cms": "WordPress", "wordpress_version": ver.group(1) if ver else None,
        "db_version": opts.get("db_version"), "initial_db_version": opts.get("initial_db_version"),
        "locale": opts.get("WPLANG"), "gmt_offset": opts.get("gmt_offset"),
        "permalink_structure": opts.get("permalink_structure"),
        "category_base": opts.get("category_base") or "(default: category)",
        "show_on_front": opts.get("show_on_front"), "posts_per_page": opts.get("posts_per_page"),
        "default_comment_status": opts.get("default_comment_status"),
        "blog_public": opts.get("blog_public"),
        "active_theme": opts.get("stylesheet"), "themes": themes, "plugins": plugins,
        "multilingual": "WPGlobus — URL prefix /en/ for English, RU default without prefix",
        "sidebar_widgets": re.findall(r's:\d+:"([a-z\-]+-\d+)"', opts.get("sidebars_widgets", "")),
        "tables": {t: len(rows.get(t, [])) for t in cols},
        "posts_by_type_status": dict(Counter(f"{p['post_type']}:{p['post_status']}" for p in posts)),
        "comments": dict(comment_stats),
        "users": len(rows.get("wp_users", [])),
        "sensitive_presence": {
            "wp_config_php": bool(cfg),
            "wp_config_db_credentials": bool(re.search(r"define\(\s*'DB_PASSWORD'", cfg)),
            "wp_config_salts_defined": salts,
            "sql_dump": DUMP.name,
            "sql_dump_contains": ["wp_users (password hash, e-mail)", "wp_usermeta (session tokens)",
                                   "wp_comments (spam: author e-mail/IP)", "wp_options secret-bearing keys: "
                                   + ", ".join(secret_options)],
            "error_log_bytes": (ARCHIVE / "error_log").stat().st_size if (ARCHIVE / "error_log").exists() else 0,
            "error_log_reveals": "server account path; PHP fatals from direct hits on wp-settings.php",
            "htaccess_files": [p.relative_to(ARCHIVE).as_posix() for p in ARCHIVE.rglob(".htaccess")
                                if "plugins" not in p.parts and "themes" not in p.parts],
            "verification_files": [p.name for p in ARCHIVE.glob("*.html") if p.name != "readme.html"],
            "executables_outside_wp": [p.relative_to(ARCHIVE).as_posix() for p in ARCHIVE.rglob("*")
                                       if p.suffix.lower() in (".exe", ".dll", ".sh", ".bat", ".cmd", ".so", ".phar")],
            "backups_archives": [p.relative_to(ARCHIVE).as_posix() for p in ARCHIVE.rglob("*")
                                 if re.search(r"\.(zip|tar|gz|tgz|bak|old|sql\.gz|wpress)$", p.name, re.I)],
            "other_dirs": {"reports/cs2-tournament": "static HTML dashboard (2026), linked from post 415",
                           "blogs/media": "empty", "tmp": "ava.jpg (unreferenced)"},
        },
        "uploads": {"files": len(upload_files), "bytes": sum(f.stat().st_size for f in upload_files),
                    "by_kind": dict(Counter(m["kind"] for m in media)),
                    "attachments": len(attach_files), "missing_attachment_files": missing_attachments},
    }
    (HERE / "archive_profile.json").write_text(json.dumps(profile, ensure_ascii=False, indent=1), "utf-8")
    (HERE / "content_registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=1), "utf-8")
    (HERE / "media_inventory.json").write_text(json.dumps(media, ensure_ascii=False, indent=1), "utf-8")
    print(f"registry {len(registry)} items; uploads {len(upload_files)} files; attachments {len(attach_files)}; "
          f"missing attachment files {len(missing_attachments)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
