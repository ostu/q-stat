"""Stage 17 — polite read-only audit of the live q-stat.ru (public GET/HEAD only, ~1 request/s).

Modes
  (default)            online audit of public q-stat.ru URLs; stops at the first sign of a WAF block
  --rebuild            offline: rebuild live_audit.json from data/derived/website/live/requests.log
                       and the cached page HTML (no network)
  --external           check GitHub and external links found in posts (other hosts only, not q-stat.ru)

Output: live_audit.json next to this script (commit-safe: statuses, redirects, SEO tags; no Power BI
ids, no analytics counter ids, no raw HTML). Raw HTML -> data/derived/website/live/ (outside Git).

Incident 2026-11-27 (Stage 17): the first online run also requested /error_log, /wp-config.php and the
dump file name to check public exposure. Shortly after, the BitNinja WAF answered 403 to every request
from this machine (greylist). Such probes are removed: sensitive-path checks belong to the owner
(QSTAT_WEBHOST1_DEPLOYMENT_PLAN §2), not to automated runs. Do not re-run online mode while blocked.

Run:  .venv\\Scripts\\python.exe -I _diagnostics/website/live_audit.py [--rebuild | --external]
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RAW = ROOT / "data" / "derived" / "website" / "live"
OUT = HERE / "live_audit.json"
SITE = "https://q-stat.ru"
UA = "qstat-migration-audit/1.0 (read-only, low rate)"
DELAY = 1.0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def cache_name(url: str) -> Path:
    return RAW / (re.sub(r"[^A-Za-z0-9]+", "_", url)[-120:] + ".html")


def fetch(url: str, method: str = "GET", keep: bool = False) -> dict:
    time.sleep(DELAY)
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.5"})
    rec = {"url": url, "method": method}
    try:
        with OPENER.open(req, timeout=25) as r:
            rec["status"] = r.status
            rec["content_type"] = r.headers.get("Content-Type")
            body = r.read() if method == "GET" else b""
            if keep:
                rec["_body"] = body.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        rec["status"] = e.code
        rec["location"] = e.headers.get("Location")
    except Exception as e:  # network errors are findings, not crashes
        rec["status"] = None
        rec["error"] = type(e).__name__ + ": " + str(e)[:120]
    return rec


def seo(doc: str) -> dict:
    def meta(attr, name):
        m = re.search(rf'<meta[^>]+{attr}=["\']{re.escape(name)}["\'][^>]*content=["\']([^"\']*)', doc, re.I) \
            or re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*{attr}=["\']{re.escape(name)}["\']', doc, re.I)
        return html.unescape(m.group(1)) if m else None
    title = re.search(r"<title>(.*?)</title>", doc, re.S | re.I)
    canon = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', doc, re.I)
    imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)', doc, re.I)
    return {
        "title": html.unescape(title.group(1).strip()) if title else None,
        "html_lang": (re.search(r"<html[^>]*\slang=[\"']([^\"']+)", doc, re.I) or [None, None])[1],
        "meta_description": meta("name", "description"),
        "robots": meta("name", "robots"),
        "canonical": canon.group(1) if canon else None,
        "og_title": meta("property", "og:title"),
        "og_description": meta("property", "og:description"),
        "og_image": meta("property", "og:image"),
        "twitter_card": meta("name", "twitter:card"),
        "hreflang": re.findall(r'hreflang=["\']([^"\']+)["\'][^>]*href=["\']([^"\']+)', doc, re.I),
        "jsonld_types": re.findall(r'"@type"\s*:\s*"([^"]+)"', " ".join(
            re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', doc, re.S | re.I))),
        "h1": [re.sub(r"<[^>]+>", "", h).strip()[:120] for h in re.findall(r"<h1[^>]*>(.*?)</h1>", doc, re.S | re.I)],
        "iframes": len(re.findall(r"<iframe\b", doc, re.I)),
        "powerbi_iframes": len(re.findall(r"<iframe[^>]+powerbi\.com", doc, re.I)),
        "upload_images_http": sum(1 for i in imgs if i.startswith("http://q-stat.ru/wp-content/uploads/")),
        "yandex_metrika": bool(re.search(r"mc\.yandex\.ru|ym\(", doc)),
        "generator": meta("name", "generator"),
        "comment_form": bool(re.search(r'id=["\']commentform', doc)),
        "search_form": bool(re.search(r'role=["\']search|name=["\']s["\']', doc)),
        "bytes": len(doc.encode("utf-8")),
    }


def page_urls(reg):
    yield SITE + "/", "home", None
    yield SITE + "/en/", "home_en", None
    for it in reg:
        if it["original_url"]:
            yield it["original_url"], it["type"], it["source_id"]
            if it["original_url_en"]:
                yield it["original_url_en"], it["type"] + "_en", it["source_id"]


def service_urls(reg):
    cats = sorted({c for it in reg for c in it["categories"]})
    return [f"{SITE}/category/{c}/" for c in cats] + [f"{SITE}/en/category/{cats[0]}/"] + [
        SITE + "/author/admin/", SITE + "/feed/", SITE + "/en/feed/", SITE + "/comments/feed/",
        SITE + "/?s=power", SITE + "/page/2/", SITE + "/2019/", SITE + "/2019/11/", SITE + "/tag/power-bi/",
        SITE + "/dtp-russia/gen340x2_2718402/", SITE + "/?attachment_id=29", SITE + "/wp-json/",
        SITE + "/wp-json/wp/v2/users", SITE + "/xmlrpc.php", SITE + "/reports/cs2-tournament/",
        SITE + "/reports/cs2-tournament", SITE + "/qstat-audit-nonexistent-page/", SITE + "/sitemap.xml",
        SITE + "/wp-sitemap.xml", SITE + "/robots.txt", SITE + "/readme.html", SITE + "/license.txt",
    ]


def rebuild(reg) -> dict:
    """Offline: statuses from requests.log, SEO from cached HTML."""
    log = (RAW / "requests.log").read_text("utf-8").splitlines()
    pages = list(page_urls(reg))
    page_status = {}  # the log starts with the page lines in page_urls() order (keys are truncated, so match by order)
    for (url, _, _), ln in zip(pages, log):
        page_status[url] = int(ln.split()[0]) if ln.split()[0].isdigit() else None
    log = log[len(pages):]
    status: dict[str, tuple] = {}
    old_slug_lines, media_lines = [], []
    for ln in log:
        m = re.match(r"^(\d{3}|None) (\S+)(?: -> (\S+))?", ln)
        if not m:
            continue
        code, rest, loc = m.group(1), m.group(2), m.group(3)
        if rest == "old":
            mm = re.match(r"^(\d{3}) old slug (\d+) -> (\S+)", ln)
            old_slug_lines.append({"status": int(mm.group(1)), "source_id": int(mm.group(2)), "location": mm.group(3)})
        elif rest == "media":
            media_lines.append({"status": int(code), "path": ln.split(" media ", 1)[1]})
        else:
            status[rest[:110]] = (int(code) if code != "None" else None, None if loc in (None, "None") else loc)
    out = {"mode": "rebuilt offline from requests.log + cached HTML (online run stopped by WAF block)",
           "pages": [], "variants": [], "old_slugs": old_slug_lines, "taxonomy_and_service": [], "media": media_lines,
           "github": [], "external": []}
    for url, kind, sid in pages:
        rec = {"url": url, "kind": kind, "source_id": sid, "status": page_status.get(url)}
        cp = cache_name(url)
        if cp.exists():
            rec["seo"] = seo(cp.read_text("utf-8"))
        out["pages"].append(rec)
    svc = service_urls(reg)
    for u in svc:
        st = status.get(u[:110])
        out["taxonomy_and_service"].append({"url": u, "status": st[0] if st else "not_checked", "location": st[1] if st else None})
    for k, (code, loc) in status.items():
        if not any(k == s[:110] for s in svc):
            out["variants"].append({"url": k, "status": code, "location": loc})
    sens = [{"path": p, "status": status.get(SITE + p, (None,))[0]} for p in ("/error_log", "/u946446_q-stat.sql", "/wp-config.php")]
    out["sensitive_paths_checked_once"] = sens
    out["waf_block"] = {"observed": "403 for every request after the sensitive-path probes (BitNinja WAF)",
                        "media_checks": "invalid (403 = block, not missing files); local archive has all 39 originals"}
    return out


def external(reg, out: dict) -> dict:
    out["github"], out["external"] = [], []
    for g in sorted({g for it in reg for g in it["github_links"]}):
        r = fetch(g, method="HEAD")
        out["github"].append(r)
        print(r["status"], g, flush=True)
    for e in sorted({e for it in reg for e in it["external_links"] if "…" not in e and urlparse(e).netloc}):
        if "q-stat.ru" in urlparse(e).netloc:
            continue
        r = fetch(e, method="HEAD")
        if r.get("status") in (405, 403, 404, None):
            r = fetch(e, method="GET")
        out["external"].append(r)
        print(r.get("status"), e[:110], flush=True)
    return out


def online(reg) -> dict:
    RAW.mkdir(parents=True, exist_ok=True)
    out = {"mode": "online", "pages": [], "taxonomy_and_service": []}
    blocked = 0
    for url, kind, sid in page_urls(reg):
        r = fetch(url, keep=True)
        body = r.pop("_body", None)
        if r.get("status") == 403:
            blocked += 1
            if blocked >= 2:
                print("WAF block suspected — stopping", flush=True)
                out["stopped"] = "403 twice"
                return out
        if body:
            cache_name(url).write_text(body, "utf-8")
            r["seo"] = seo(body)
        r.update(kind=kind, source_id=sid)
        out["pages"].append(r)
        print(r["status"], url[:110], flush=True)
    for u in service_urls(reg):
        r = fetch(u)
        out["taxonomy_and_service"].append(r)
        print(r["status"], u[:110], "->", r.get("location"), flush=True)
    return out


def main(argv) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    reg = json.loads((HERE / "content_registry.json").read_text("utf-8"))
    prev = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    if "--rebuild" in argv:
        out = rebuild(reg)
        out["github"], out["external"] = prev.get("github", []), prev.get("external", [])
    elif "--external" in argv:
        out = external(reg, prev)
    else:
        out = online(reg)
    out["written"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out["user_agent"] = UA
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print("written", OUT.name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
