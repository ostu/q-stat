"""Redirect / Gone rules derived from the Stage 17 URL map, a resolver (used by the local server and tests)
and the .htaccess template for Apache (WebHost1; to be verified on a staging subdomain, WEB-O1–O8).

Decisions (Stage 18, documented in WEBSITE_IMPLEMENTATION_REPORT):
* 410 only for WordPress internals and the comments feed — addresses that certainly do not exist on a
  static site. Media excluded for unconfirmed rights get a plain 404 (reversible once rights are confirmed).
* No forced-HTTPS rule is enabled (TLS ends at the BitNinja proxy; variants are kept commented).
* Redirect targets are absolute (https://q-stat.ru/...) so that a proxy speaking plain HTTP to Apache
  cannot turn them into http:// URLs.
"""
from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, unquote, urlparse, urlsplit

from . import config as C

GONE = [  # (kind, value) — WordPress internals and feeds that cannot exist on the static site
    ("prefix", "/wp-admin/"), ("exact", "/wp-admin"), ("prefix", "/wp-includes/"), ("prefix", "/wp-json/"),
    ("exact", "/wp-json"), ("prefix", "/wp-content/plugins/"), ("prefix", "/wp-content/themes/"),
    ("prefix", "/wp-content/cache/"), ("prefix", "/wp-content/upgrade/"), ("prefix", "/wp-content/uploads/wpforms/"),
    ("regex", r"^/wp-[^/]*\.php$"), ("exact", "/xmlrpc.php"), ("exact", "/readme.html"), ("exact", "/license.txt"),
    ("exact", "/error_log"), ("regex", r"^/[^/]*\.sql$"),
    # any source/data/backup file anywhere (the .htaccess answers these with RedirectMatch gone, S20-09)
    ("regex", r"(?i)^/.*\.(sql|log|bak|old|orig|ini|toml|py|pyc|md|pbix|pbit|xls|xlsx|csv|env|sh|cmd|bat|zip|7z|tar|gz)$"), ("exact", "/comments/feed/"), ("exact", "/en/comments/feed/"),
]
EXTRA_301 = {  # WEB-D3: the DTP article is dated by its first revision (2018-08), the 2016 archive is empty
    "/2016/": "/2018/", "/2016/05/": "/2018/08/", "/en/2016/": "/en/2018/", "/en/2016/05/": "/en/2018/08/",
}


def rules() -> dict:
    rows = json.loads(C.URL_MAP.read_text(encoding="utf-8"))
    paths, query, prefix, regex = {}, {}, {}, []
    search = None
    media_404 = 0
    for r in rows:
        old, new = r["old_url"], r["new_url"]
        if r["handling"] == "gone_410" and r["type"].startswith("media"):
            media_404 += 1
            continue
        if r["handling"] != "redirect_301" or r["type"] == "host":
            continue
        u = urlparse(old.replace("*", "STAR"))
        target = unquote(urlparse(new).path) if new else "/"
        if u.query:
            k, v = u.query.split("=", 1)
            if k == "s":
                search = "/search/"
            else:
                query[(k, v)] = target
            continue
        path = unquote(u.path)
        if "STAR" in path:
            if path.endswith("/STAR"):
                prefix[path[:-4]] = target
            else:
                regex.append(("^" + re.escape(path).replace("STAR", ".*") + "$", target))
            continue
        paths[path] = target
    paths.update(EXTRA_301)
    return {"paths": paths, "query": query, "prefix": prefix, "regex": regex, "search": search,
            "gone": GONE, "media_410_reclassified_404": media_404}


def resolve(path: str, query: str = "", R: dict | None = None) -> tuple[int, str]:
    """(status, location) as the .htaccess rules would answer; (0, '') = no rule (serve the file or 404)."""
    R = R or rules()
    path = unquote(path)
    for kind, v in R["gone"]:
        if (kind == "exact" and path == v) or (kind == "prefix" and path.startswith(v)) or (kind == "regex" and re.match(v, path)):
            return 410, ""
    if path == "/" and query:
        q = parse_qs(query)
        for (k, v), target in sorted(R["query"].items()):
            if q.get(k) == [v]:
                return 301, target
        if "s" in q and R["search"]:
            return 301, R["search"] + "?q=" + q["s"][0]
    for cand in (path, path.rstrip("/") + "/"):
        if cand in R["paths"]:
            return 301, R["paths"][cand]
    for pre, target in R["prefix"].items():
        if path.startswith(pre):
            return 301, target
    for pat, target in R["regex"]:
        if re.match(pat, path):
            return 301, target
    return 0, ""


def _esc(s: str) -> str:
    return "".join("\\" + ch if ch in ".^$|()[]{}*+?\\" else ch for ch in s)


def _pat(path: str) -> str:
    """Path -> mod_rewrite pattern (decoded UTF-8, as Apache matches it)."""
    core = path.strip("/")
    return f"^{_esc(core)}/?$" if core else "^$"


def subst(url: str) -> str:
    """Literal mod_rewrite substitution (S20-02): in a substitution '%N' and '$N' are back-references, so the
    percent signs of an encoded URL (e.g. '%d1%82' contains '%8') must be written as '\\%'. Rules that carry such
    targets use the NE flag, otherwise Apache would escape the remaining '%' once more as '%25'."""
    return url.replace("\\", "\\\\").replace("%", "\\%").replace("$", "\\$")


SECRET_EXT = "sql|log|bak|old|orig|ini|toml|py|pyc|md|pbix|pbit|xls|xlsx|csv|env|sh|cmd|bat|zip|7z|tar|gz"
# Stage 20c (S20B-02): editor / backup leftovers and local databases, and service file names at ANY depth.
BACKUP_EXT = "swp|swo|tmp|save|backup|sqlite|sqlite3|db|yml|yaml|rar|tgz|dump"
SERVICE_NAMES = r"error_log|php_?error_?log|\.env[^/]*|\.DS_Store|Thumbs\.db|\.user\.ini|wp-config\.php[^/]*"


def htaccess(R: dict, base: str = C.BASE_URL, staging: bool = False) -> str:
    q = lambda p: subst(base + C.url_quote(p))  # noqa: E731
    host = urlsplit(base).hostname or "q-stat.ru"
    L = [
        "# Q-Stat static site — Apache .htaccess TEMPLATE (generated by src/site/redirects.py, Stage 18).",
        "# Verify on a staging subdomain before production (QSTAT_WEBHOST1_DEPLOYMENT_PLAN; WEB-O1–O8).",
        "# This file is UTF-8: Cyrillic patterns match the decoded URL path. Transfer it in binary mode.",
        "",
        "Options -Indexes",
        "DirectoryIndex index.html index.xml",
        "AddDefaultCharset utf-8",
        "ErrorDocument 404 /404.html",
        "ErrorDocument 410 /404.html",
        "",
        "<IfModule mod_mime.c>",
        "  AddType text/javascript .js .mjs",
        "  AddType application/json .json",
        "  AddType image/svg+xml .svg",
        "  AddType application/xml .xml",
        "  AddType text/plain .txt",
        "  AddCharset utf-8 .html .css .js .json .xml .svg .txt",
        "</IfModule>",
        '<Files "index.xml">',
        '  ForceType "application/rss+xml; charset=utf-8"',
        "</Files>",
        "",
        "# Never serve source, data, log or backup files or version-control folders, even if uploaded by mistake:",
        "# 410 Gone, as in the URL map (S20-09), at any directory depth (Stage 20c/20e, S20B-02). Two layers:",
        "# mod_alias when it is loaded; otherwise the same rules with mod_rewrite (after RewriteBase), which this",
        "# file requires anyway (without mod_rewrite every request fails with 500 — the configuration fails closed).",
        "<IfModule mod_alias.c>",
        f'  RedirectMatch gone "(?i)\\.({SECRET_EXT}|{BACKUP_EXT})$"',
        f'  RedirectMatch gone "(?i)(^|/)({SERVICE_NAMES})$"',
        '  RedirectMatch gone "~$"',
        '  RedirectMatch gone "(?i)(^|/)\\.(git|svn|hg)(/|$)"',
        "</IfModule>",
        "",
        "<IfModule mod_headers.c>",
        '  Header always set X-Content-Type-Options "nosniff"',
        '  Header always set Referrer-Policy "strict-origin-when-cross-origin"',
        '  Header always set X-Frame-Options "SAMEORIGIN"',
        '  Header always set Permissions-Policy "camera=(), microphone=(), geolocation=(), interest-cohort=()"',
        '  <FilesMatch "\\.html$">',
        '    Header set Cache-Control "no-cache"',
        "  </FilesMatch>",
        '  <FilesMatch "\\.(css|js|json|xml)$">',
        '    Header set Cache-Control "public, max-age=3600"',
        "  </FilesMatch>",
        '  <FilesMatch "\\.(svg|png|jpe?g|webp|ico)$">',
        '    Header set Cache-Control "public, max-age=604800"',
        "  </FilesMatch>",
        "</IfModule>",
        "<IfModule mod_deflate.c>",
        "  AddOutputFilterByType DEFLATE text/html text/css text/javascript application/javascript application/json",
        "  AddOutputFilterByType DEFLATE image/svg+xml application/xml application/rss+xml text/plain",
        "</IfModule>",
        "",
        "RewriteEngine On",
        "RewriteBase /",
        "",
        "# Service, log and backup files and version-control folders without mod_alias (Stage 20e, S20B-02):",
        "# the same 410 through mod_rewrite, before any other rule (mod_alias answers earlier when it is loaded).",
        "<IfModule !mod_alias.c>",
        f'  RewriteRule "\\.({SECRET_EXT}|{BACKUP_EXT})$" - [NC,G]',
        f'  RewriteRule "(^|/)({SERVICE_NAMES})$" - [NC,G]',
        '  RewriteRule "~$" - [G]',
        '  RewriteRule "(^|/)\\.(git|svn|hg)(/|$)" - [NC,G]',
        "</IfModule>",
        "",
        "# --- HTTPS / host: NOT ACTIVE on the hosting (QSTAT_HOST_RULES is not defined there) ---",
        "# TLS ends at the hosting proxy; choose a variant after the WEB-O checks. Variant A: 'Force HTTPS' in the",
        "# hosting panel (preferred). Variant B below is active only when httpd runs with -D QSTAT_HOST_RULES",
        "# (local Apache stand: tools/apache-stand), which is how the two host rows of the URL map are tested.",
        "<IfDefine QSTAT_HOST_RULES>",
        "  RewriteCond %{HTTP:X-Forwarded-Proto} =http",
        f"  RewriteRule ^ https://{host}%{{REQUEST_URI}} [R=301,L,NE]",
        "  RewriteCond %{HTTP_HOST} ^www\\." + host.replace(".", "\\.") + "$ [NC]",
        f"  RewriteRule ^ https://{host}%{{REQUEST_URI}} [R=301,L,NE]",
        "</IfDefine>",
        "",
        "# --- 410 Gone: WordPress internals and the comments feed (no static equivalent) ---",
    ]
    for kind, v in R["gone"]:
        if kind == "regex":
            L.append(f"RewriteRule {v.replace('^/', '^', 1)} - [G,L]")
        elif kind == "prefix":
            L.append(f"RewriteRule ^{_esc(v.lstrip('/'))} - [G,L]")
        else:
            L.append(f"RewriteRule ^{_esc(v.lstrip('/'))}$ - [G,L]")
    L += ["", "# --- old query-string addresses (?p=, ?page_id=, ?attachment_id=, ?s=) ---"]
    for (k, v), target in sorted(R["query"].items(), key=lambda x: (x[0][0], int(x[0][1]) if x[0][1].isdigit() else 0)):
        L += [f"RewriteCond %{{QUERY_STRING}} (^|&){k}={re.escape(v)}(&|$)", f"RewriteRule ^$ {q(target)} [R=301,L,QSD,NE]"]
    if R["search"]:
        L += ["RewriteCond %{QUERY_STRING} (^|&)s=([^&]*)", f"RewriteRule ^$ {base}{R['search']}?q=%2 [R=301,L,NE]"]
    L += ["", "# --- moved addresses: old slugs, RU-only /en/ versions, feeds, archives ---"]
    for old, target in sorted(R["paths"].items()):
        # a slash-only redirect must not match its own target (loop)
        pat = f"^{_esc(old.lstrip('/'))}$" if old.rstrip("/") == target.rstrip("/") else _pat(old)
        L.append(f"RewriteRule {pat} {q(target)} [R=301,L,NE]")
    for pre, target in sorted(R["prefix"].items()):
        L.append(f"RewriteRule ^{_esc(pre.lstrip('/'))} {q(target)} [R=301,L,NE]")
    for pat, target in R["regex"]:
        L.append(f"RewriteRule {pat.replace('^/', '^', 1)} {q(target)} [R=301,L,NE]")
    L += [
        "",
        "# --- directories without a trailing slash: redirect to https (instead of mod_dir's http:// redirect) ---",
        "# The path is taken from the raw request line (THE_REQUEST) so that a Cyrillic path keeps its percent-encoding;",
        "# a $1 back-reference would put decoded UTF-8 bytes into Location. The query string is kept.",
        "# Verify on staging; if mod_dir still answers first, uncomment the next line.",
        "# DirectorySlash Off",
        "RewriteCond %{REQUEST_FILENAME} -d",
        r"RewriteCond %{THE_REQUEST} ^[A-Z]+\s([^?\s]*[^/?\s])[?\s]",
        "RewriteRule ^ https://%{HTTP_HOST}%1/ [R=301,L,NE]",
        "",
    ]
    if staging:   # S20-07: a staging copy must never be indexed; protect it with HTTP auth on the hosting
        L += [
            "# --- STAGING ONLY ---",
            "<IfModule mod_headers.c>",
            '  Header always set X-Robots-Tag "noindex, nofollow"',
            "</IfModule>",
            "# HTTP Basic auth (create the password file in the hosting panel; never store it in the web root):",
            "#   AuthType Basic",
            '#   AuthName "Q-Stat staging"',
            "#   AuthUserFile /home/<account>/.htpasswd-qstat-staging",
            "#   Require valid-user",
            "",
        ]
    return "\n".join(L)
