"""Loading of site content (posts, studies, topics, site texts) and the publication policy."""
from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import config as C


def _toml(p: Path) -> dict:
    return tomllib.loads(p.read_text(encoding="utf-8"))


@dataclass
class Post:
    id: int
    meta: dict
    body: dict                      # lang -> HTML used by this profile
    uses_original: dict             # lang -> True when the local full-text overlay is used
    published: datetime = None
    modified: datetime = None

    @property
    def type(self) -> str:
        return self.meta["type"]

    @property
    def url(self) -> str:
        return self.meta["url"]

    @property
    def langs(self) -> list:
        return self.meta["languages"]

    @property
    def categories(self) -> list:
        return self.meta["categories"]

    @property
    def study(self) -> str:
        return self.meta.get("study") or ""

    def title(self, lang: str) -> str:
        t = self.meta["title"]
        return t.get(lang) or t["ru"]

    def path(self, lang: str) -> str | None:
        if lang not in self.langs:
            return None
        return C.lang_path(self.url, lang)

    def key(self) -> str:
        return f"post-{self.id:04d}"


@dataclass
class Site:
    profile: str
    posts: list
    studies: list
    topics: dict
    texts: dict
    policy: "Policy"
    media: dict = field(default_factory=dict)   # upload path -> registry entry
    i18n: dict = field(default_factory=dict)

    def post(self, pid: int) -> Post | None:
        return next((p for p in self.posts if p.id == pid), None)

    def study(self, sid: str) -> dict | None:
        return next((s for s in self.studies if s["id"] == sid), None)


class Policy:
    """Deny-by-default publication rules. The local profile shows everything (with flags)."""

    def __init__(self, profile: str, data: dict):
        self.profile = profile
        self.data = data
        self.defaults = data.get("defaults", {})

    @property
    def production(self) -> bool:
        """True for every public profile (production and staging): deny by default."""
        return self.profile in C.PUBLIC_PROFILES

    def post_entry(self, pid: int) -> dict:
        return self.data.get("posts", {}).get(str(pid), {})

    def post_mode(self, pid: int) -> str:
        """Production mode of a post: text | card | hidden."""
        return self.post_entry(pid).get("mode", self.defaults.get("post_mode", "hidden"))

    def effective_post_mode(self, pid: int) -> str:
        return self.post_mode(pid) if self.production else "text"

    def report_entry(self, rid: str) -> dict:
        return self.data.get("reports", {}).get(rid, {})

    def report_mode(self, rid: str) -> str:
        return self.report_entry(rid).get("mode", self.defaults.get("report_mode", "unavailable"))

    def effective_report_mode(self, rid: str) -> str:
        if self.production:
            return self.report_mode(rid)
        if rid == "cs2-tournament":
            from . import cs2
            return "full" if cs2.available() else "card"
        return "full" if (C.WEB / "reports" / rid / "index.html").exists() else "card"

    def study_kpis(self) -> bool:
        """Key indicators on study cards: local always; production only when the policy allows (Stage 21)."""
        return True if not self.production else bool(self.defaults.get("study_kpis", False))

    def update_blocks(self) -> bool:
        return True if not self.production else bool(self.defaults.get("update_blocks", False))

    def media_allowed(self, path: str, entry: dict | None) -> tuple[bool, str]:
        """(allowed, reason-if-not) for an upload path in this profile."""
        if entry is None:
            return False, "not in the media registry"
        if not self.production:
            return True, ""
        if entry.get("recommendation", "").startswith("exclude"):
            return False, entry["recommendation"]
        if path in self.defaults.get("media_files", []) or entry.get("rights") in self.defaults.get("media_rights", []):
            return True, ""
        return False, f"rights '{entry.get('rights')}' not confirmed (WEB-B4)"


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def load(profile: str) -> Site:
    policy = Policy(profile, _toml(C.SITE / "publication_policy.toml"))
    posts = []
    for d in sorted(C.POSTS.iterdir()):
        if not (d / "meta.toml").exists():
            continue
        meta = _toml(d / "meta.toml")
        body, orig = {}, {}
        for lang in meta["languages"]:
            committed = (d / f"body.{lang}.html").read_text(encoding="utf-8")
            overlay = C.ORIGINALS / f"{meta['id']:04d}" / f"body.{lang}.html"
            if profile == "local" and overlay.exists():
                body[lang], orig[lang] = overlay.read_text(encoding="utf-8"), True
            else:
                body[lang], orig[lang] = committed, False
        p = Post(meta["id"], meta, body, orig, _dt(meta["published"]), _dt(meta["modified"]))
        posts.append(p)
    posts.sort(key=lambda p: (p.published, p.id), reverse=True)
    studies = sorted((_toml(f) for f in C.STUDIES.glob("*.toml")), key=lambda s: s["order"])
    topics = _toml(C.CONTENT / "topics.toml")
    texts = _toml(C.CONTENT / "site.toml")
    media = {m["path"]: m for m in json.loads((C.CONTENT / "media_registry.json").read_text(encoding="utf-8"))}
    i18n = _toml(C.SITE / "i18n.toml")
    return Site(profile, posts, studies, topics, texts, policy, media, i18n)
