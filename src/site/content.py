"""Loading of the public site content (posts, studies, topics, site texts) and the publication list site/publish.toml."""
from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field, replace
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
    uses_original: dict             # kept for compatibility: always False (no private overlay since Stage 21b)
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
    """The publication list site/publish.toml (Stage 21b). There is one public build: the same content for the
    local preview, staging and production. The list names reports and articles only — never files or hashes."""

    def __init__(self, profile: str, data: dict):
        self.profile = profile
        self.data = data
        self.switches = data.get("site", {})
        self.media_files = set(data.get("media", {}).get("files", []))

    def post_mode(self, pid: int) -> str:
        """text (default) | card."""
        return str(self.data.get("posts", {}).get(str(pid), "text"))

    effective_post_mode = post_mode

    def report_entry(self, rid: str) -> dict:
        e = self.data.get("reports", {}).get(rid, "card")
        return dict(e) if isinstance(e, dict) else {"mode": e}

    def report_mode(self, rid: str) -> str:
        return self.report_entry(rid).get("mode", "card")

    effective_report_mode = report_mode

    def study_kpis(self) -> bool:
        return bool(self.switches.get("study_kpis", False))

    def update_blocks(self) -> bool:
        return bool(self.switches.get("update_blocks", False))

    def media_allowed(self, path: str) -> bool:
        """An old-site image is published when it is listed and its prepared copy exists in site/media."""
        return path in self.media_files and (C.MEDIA / "uploads" / path).is_file()


# Study fields: the public ones always; the 2026 texts and key indicators by their switches in publish.toml.
STUDY_PUBLIC_FIELDS = ("id", "order", "kind", "title", "question", "sources", "geography", "period", "theme",
                       "cover_motif", "report", "articles", "related_articles", "updated", "github")
STUDY_GATED_FIELDS = {"update": "update_blocks", "changes": "update_blocks", "data_period": "update_blocks",
                      "kpis": "study_kpis"}


def study_view(policy: "Policy", s: dict) -> dict:
    """Public fields plus the switched-on gated fields; unknown fields are left out."""
    out = {k: s[k] for k in STUDY_PUBLIC_FIELDS if k in s}
    for k, gate in STUDY_GATED_FIELDS.items():
        if k in s and getattr(policy, gate)():
            out[k] = s[k]
    return out


def published_view(site: Site) -> Site:
    return replace(site, studies=[study_view(site.policy, s) for s in site.studies])


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def load(profile: str) -> Site:
    policy = Policy(profile, _toml(C.SITE / "publish.toml"))
    posts = []
    for d in sorted(C.POSTS.iterdir()):
        if not (d / "meta.toml").exists():
            continue
        meta = _toml(d / "meta.toml")
        body = {lang: (d / f"body.{lang}.html").read_text(encoding="utf-8") for lang in meta["languages"]}
        orig = {lang: False for lang in meta["languages"]}
        p = Post(meta["id"], meta, body, orig, _dt(meta["published"]), _dt(meta["modified"]))
        posts.append(p)
    posts.sort(key=lambda p: (p.published, p.id), reverse=True)
    studies = sorted((_toml(f) for f in C.STUDIES.glob("*.toml")), key=lambda s: s["order"])
    topics = _toml(C.CONTENT / "topics.toml")
    texts = _toml(C.CONTENT / "site.toml")
    media = {m["path"]: m for m in json.loads((C.CONTENT / "media_registry.json").read_text(encoding="utf-8"))}
    i18n = _toml(C.SITE / "i18n.toml")
    return Site(profile, posts, studies, topics, texts, policy, media, i18n)
