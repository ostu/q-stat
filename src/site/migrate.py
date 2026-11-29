"""Stage 18: one-time, deterministic migration of the old WordPress content into site/content.

    python -m src.site.migrate            # (re)write site/content/posts/* and the generated registries
    python -m src.site.migrate --check    # verify that a re-run gives byte-identical files (no writes)

Reads the SQL dump in data/q-stat.ru as data (no MySQL, no PHP, nothing written to the archive).
This is the single preparation step of the public text (Stage 21b, QSTAT_PUBLICATION_DECISIONS §3):
site/content/posts/<id>-<slug>/body.<lang>.html is exactly what the site publishes.
  * owner's social profiles, map links and the Google Maps contributor profile are kept (owner, 29.11.2026);
  * links to Google Sheets (hs-duels: other players' nicknames, A9 / Q7) are withheld;
  * team-member names are published only for the team whose rights the owner confirmed (TEAM_NAMES_PUBLIC);
    other team lists keep role labels (Q6);
  * Power BI iframes are replaced by a neutral marker (no report key is stored); the note links the
    historical GitHub repository instead.
There is no second, fuller text layer any more: what is not published is not produced.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import config as C
from .htmlclean import clean, plain_text
from .tomlw import dumps

ASCII_DIR = {387: "dax-2025", 415: "cs2-dashboard"}
TEAM_HEADING = re.compile(r"(<h[2-6][^>]*>\s*(?:Наша команда|Our team)\s*</h[2-6]>\s*)<(ul|ol)>(.*?)</\2>", re.S | re.I)
WITHHOLD = (  # host/path test -> label (Stage 21b: social profiles and maps are published again)
    (lambda h, p: h == "docs.google.com", "A9"),
    (lambda h, p: "powerbi.com" in h, "WEB-B2"),
)
TEAM_NAMES_PUBLIC = {85, 123}   # team «Путёвка» (waste 2019, wasteRussia): rights and names confirmed by the owner
# technical fixes of broken links (text untouched); recorded as editorial notes
LINK_FIXES = {
    (177, "en"): ("http://On the FORMAT", "https://docs.microsoft.com/en-us/dax/format-function-dax",
                  "broken link (the href contained a sentence instead of an address) pointed to the FORMAT "
                  "function page, as in the Russian version"),
}
TODAY = "2026-11-28"
ESCAPED_EMBED = re.compile(r"<p>(?:&lt;figure&gt;)?&lt;iframe[^<]*?app\.powerbi\.com[^<]*?&lt;/iframe&gt;(?:&lt;/figure&gt;)?</p>")


def _split_lang(text: str) -> dict[str, str]:
    if "{:" not in text:
        return {"ru": text} if text.strip() else {}
    out: dict[str, str] = {}
    for lang, body in re.findall(r"\{:([a-z]{2})\}(.*?)\{:\}", text, re.S):
        out[lang] = out.get(lang, "") + body
    return {k: v for k, v in out.items() if v.strip()}


def _redirects() -> dict[str, str]:
    """old decoded path -> new decoded path (from the Stage 17 URL map)."""
    rows = json.loads(C.URL_MAP.read_text(encoding="utf-8"))
    out = {}
    for r in rows:
        if r["handling"] == "redirect_301" and r["old_url"].startswith(C.BASE_URL + "/") and "?" not in r["old_url"]:
            out[unquote(urlparse(r["old_url"]).path)] = unquote(urlparse(r["new_url"]).path)
    return out


def _embed_fingerprint(src: str) -> dict:
    """Power BI publish-to-web: keep only an 8-character prefix of the report key (no tenant, no token)."""
    q = parse_qs(urlparse(src.replace("&amp;", "&")).query)
    r = (q.get("r") or [""])[0]
    fp = ""
    try:
        data = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)).decode("utf-8"))
        fp = str(data.get("k", ""))[:8]
    except Exception:
        fp = hashlib.sha256(r.encode()).hexdigest()[:8] if r else ""
    host = urlparse(src).netloc
    return {"host": host, "key_prefix": fp}


class _Rewriter:
    def __init__(self, post_id: int, lang: str, redirects: dict, withhold: bool):
        self.post_id, self.lang, self.redirects, self.withhold = post_id, lang, redirects, withhold
        self.notes: list[str] = []

    def href(self, href: str):
        h0 = href.strip().replace("&amp;", "&")
        fix = LINK_FIXES.get((self.post_id, self.lang))
        if fix and h0.startswith(fix[0]):
            self.notes.append(fix[2])
            h0 = fix[1]
        if h0.startswith("#") or h0.startswith("mailto:"):
            return h0, None
        p = urlparse(h0)
        host = p.netloc.lower()
        if host in ("q-stat.ru", "www.q-stat.ru") or (not host and h0.startswith("/")):
            path = unquote(p.path) or "/"
            if path.startswith("/wp-content/uploads/"):
                return C.url_quote(path), None
            if not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:
                path += "/"
            new = self.redirects.get(path, path)
            if new != path:
                self.notes.append(f"internal link {C.url_quote(path)} updated to the current address {C.url_quote(new)}")
            elif p.scheme == "http":
                self.notes.append(f"internal link {C.url_quote(path)} switched from http:// to a site-relative address")
            return C.url_quote(new) + (f"#{p.fragment}" if p.fragment else ""), None
        for test, label in WITHHOLD:
            if test(host, p.path):
                if self.withhold or label == "WEB-B2":
                    return None, label
                return h0, None
        return h0, None

    def src(self, src: str) -> str:
        p = urlparse(src.strip())
        path = unquote(p.path)
        if "/wp-content/uploads/" in path:
            return C.url_quote(path[path.index("/wp-content/uploads/"):])
        return src


def _withhold_team(body: str, lang: str) -> tuple[str, int]:
    """Replace member names in the 'Our team' list by neutral labels, keeping the stated roles."""
    count = 0

    def repl(m):
        nonlocal count
        items = re.findall(r"<li>(.*?)</li>", m.group(3), re.S)
        out = []
        for i, it in enumerate(items, 1):
            text = plain_text(it)
            parts = re.split(r"\s+[-–—]\s+", text, maxsplit=1)
            role = parts[1].strip() if len(parts) == 2 else ""
            label = (f"Участник {i}" if lang == "ru" else f"Member {i}") + (f" — {role}" if role else "")
            out.append(f"<li>{label}</li>")
            count += 1
        note = ("<p class=\"qs-editorial\">Имена участников команды скрыты при переносе (2026) до получения их согласия.</p>"
                if lang == "ru" else
                "<p class=\"qs-editorial\">Team members' names are withheld in the 2026 migration pending their consent.</p>")
        return f"{m.group(1)}<{m.group(2)}>{''.join(out)}</{m.group(2)}>{note}"

    return TEAM_HEADING.sub(repl, body), count


def migrate(write: bool = True) -> dict:
    sys.path.insert(0, str(C.ROOT / "_diagnostics" / "website"))
    import wp_dump  # noqa: E402  (read-only parser of the Stage 17 audit)

    registry = [r for r in json.loads(C.REGISTRY.read_text(encoding="utf-8")) if r["type"] in ("post", "page")]
    rows = {r["ID"]: r for r in wp_dump.as_dicts(C.DUMP, "wp_posts")}
    redirects = _redirects()
    files: dict[Path, str] = {}
    embeds_out, comparison, media_use = [], [], {}

    for item in registry:
        pid = item["source_id"]
        row = rows[pid]
        slug = unquote(item["slug"])
        folder = f"{pid:04d}-{ASCII_DIR.get(pid, slug)}"
        url = f"/{slug}/"
        bodies = _split_lang(row["post_content"])
        langs = sorted(bodies, key=lambda x: C.LANGS.index(x))
        notes, pbi, images, withheld_all = [], [], set(), set()
        team_withheld = 0
        for lang in langs:
            variants = {}
            for withhold in (True, False):
                rw = _Rewriter(pid, lang, redirects, withhold)
                res = clean(bodies[lang], rw.href, rw.src)
                body = res.html
                # an embed code that the old site displayed as plain text (EN of post 282) is an embed, not text
                found = [re.search(r'src="([^"]+)"', m.group(0)) for m in ESCAPED_EMBED.finditer(body)]
                body, n_txt = ESCAPED_EMBED.subn(lambda m: f'<div class="qs-legacy-embed" data-embed="{len(res.embeds) + 1}"></div>', body)
                res.embeds.extend(f.group(1) for f in found if f)
                if n_txt and withhold:
                    notes.append({"date": TODAY, "lang": lang, "note": "a Power BI embed code that was displayed as plain text was replaced by the embed note (the report key is not kept)"})
                if withhold:
                    body, n = _withhold_team(body, lang) if pid not in TEAM_NAMES_PUBLIC else (body, 0)
                    team_withheld += n
                    withheld_all.update(res.withheld)
                    for n_ in sorted(set(rw.notes)):
                        notes.append({"date": TODAY, "lang": lang, "note": n_})
                    for i, src in enumerate(res.embeds, 1):
                        pbi.append({"lang": lang, "position": i, **_embed_fingerprint(src)})
                    images.update(res.images)
                    if res.unknown_tags:
                        notes.append({"date": TODAY, "lang": lang,
                                      "note": "unwrapped unsupported tags: " + ", ".join(sorted(res.unknown_tags))})
                variants[withhold] = body
            files[C.POSTS / folder / f"body.{lang}.html"] = variants[True]
            # iframes (and the embed code shown as text in post 282 EN) are replaced by a note, not text
            src_raw = re.sub(r"<iframe.*?</iframe>", " ", bodies[lang], flags=re.S)
            src_raw = re.sub(r"(?:&lt;figure&gt;)?&lt;iframe.*?&lt;/iframe&gt;(?:&lt;/figure&gt;)?", " ", src_raw, flags=re.S)
            src_txt = plain_text(src_raw)
            comparison.append({
                "id": pid, "lang": lang, "source_chars": len(src_txt),
                "original_chars": len(plain_text(variants[False])), "committed_chars": len(plain_text(variants[True])),
                "original_identical_text": plain_text(variants[False]) == src_txt,
                "original_identical_ignoring_spaces": re.sub(r"\s", "", plain_text(variants[False])) == re.sub(r"\s", "", src_txt),
            })
        if team_withheld:
            notes.append({"date": TODAY, "lang": "*", "note": f"{team_withheld} team-member names replaced by role labels pending the owner's decision (Q6)"})
        for label in sorted(withheld_all):
            notes.append({"date": TODAY, "lang": "*", "note": f"links withheld in the committed text pending decision {label}"})
        if pbi:
            notes.append({"date": TODAY, "lang": "*", "note": f"{len(pbi)} Power BI publish-to-web iframe(s) replaced by a note; the historical embed is not loaded (WEB-B2)"})
        for im in images:
            media_use.setdefault(unquote(im).replace("/wp-content/uploads/", ""), []).append(pid)

        rev = item.get("revisions") or {}
        published = item["published_local"]
        date_note = ""
        if pid == 1:  # WEB-D3 (Stage 17 default): show the first saved revision, keep the CMS date as a note
            published = rev["first"].replace(" ", "T") + f"+{C.GMT_OFFSET:02d}:00"
            date_note = ("CMS date 2016-05-10 is inherited from the default 'hello-world' post; the first saved "
                         "revision of this text is 2018-08-25 (wp_posts revisions); shown date = first revision")
        meta = {
            "id": pid, "type": item["type"], "slug": slug, "url": url, "folder": folder,
            "published": published, "published_cms": item["published_local"],
            "modified": item["modified_local"], "first_revision": (rev.get("first") or "").replace(" ", "T"),
            "date_note": date_note, "author": "Q-Stat (single author account of the site owner)",
            "categories": [c for c in item["categories"]], "languages": langs,
            "study": item.get("new_study") or "", "study_relation": item.get("study_relation") or "",
            "old_slugs": [unquote(s) for s in item.get("old_slugs", [])],
            # the site owner's historical repository first (the Power BI note links the first one)
            "github": sorted(item.get("github_links", []), key=lambda u: "github.com/q-stat-ru/" not in u),
            "flags": item.get("publication_flags", []),
            "historical_featured_image": item.get("featured_image") or "",
            "images": sorted(images), "powerbi_embeds": len(pbi),
            "title": {k: v for k, v in item["title"].items() if k in langs},
            "source": {"table": "wp_posts", "id": pid, "original_url": item["original_url"]},
            "editorial_notes": notes,
        }
        if team_withheld:
            meta["team_names_withheld"] = team_withheld
        files[C.POSTS / folder / "meta.toml"] = dumps(meta)
        if pbi:
            embeds_out.append({"id": pid, "slug": slug, "url": url, "embeds": pbi})

    files[C.CONTENT / "legacy" / "powerbi_embeds.json"] = json.dumps(embeds_out, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    files[C.CONTENT / "legacy" / "migration_comparison.json"] = json.dumps(comparison, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    files[C.CONTENT / "media_registry.json"] = json.dumps(_media_registry(media_use), ensure_ascii=False, indent=1, sort_keys=True) + "\n"

    changed = []
    for path, text in sorted(files.items()):
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != text:
            changed.append(path)
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
    return {"files": len(files), "changed": changed}


def _media_registry(media_use: dict) -> list:
    inv = json.loads(C.MEDIA_INVENTORY.read_text(encoding="utf-8"))
    review = tomllib.loads((C.CONTENT / "media_review.toml").read_text(encoding="utf-8"))["files"]
    registry = json.loads(C.REGISTRY.read_text(encoding="utf-8"))
    featured = {r["featured_image"]: r["source_id"] for r in registry if r.get("featured_image")}
    out = []
    for m in inv:
        if m["kind"] == "plugin_cache":
            use = "plugin cache (WPForms) — never migrated"
        elif m["path"] in media_use:
            use = "inline image"
        elif m["path"] in featured:
            use = "historical featured image (replaced by a generated cover)"
        elif m["kind"] == "original":
            use = "attachment original, not referenced in text"
        else:
            use = "unreferenced thumbnail"
        rv = review.get(m["path"], {})
        out.append({
            "path": m["path"], "kind": m["kind"], "bytes": m["bytes"], "sha256_12": m["sha256_12"],
            "attachment_id": m["attachment_id"], "rights": m["rights"], "use": use,
            "used_by": sorted(set(media_use.get(m["path"], [])) | ({featured[m["path"]]} if m["path"] in featured else set())),
            "review": rv.get("review", ""), "recommendation": rv.get("recommendation", ""),
            "copy_local": m["path"] in media_use,
        })
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="do not write; fail if a re-run would change files")
    a = ap.parse_args(argv)
    if not C.DUMP.exists():
        print("archive dump not found (data/q-stat.ru) — migration needs the local archive")
        return 2
    r = migrate(write=not a.check)
    print(f"files: {r['files']}, changed: {len(r['changed'])}")
    for p in r["changed"][:20]:
        print("  ", p.relative_to(C.ROOT))
    return 1 if (a.check and r["changed"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
