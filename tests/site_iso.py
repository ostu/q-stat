"""Shared fixture for site tests: isolated copies of site/ and web/ with their own dist/ (Stage 21b).

The real content, the publication list site/publish.toml and dist/ are never changed by a test that uses `iso`."""
from __future__ import annotations

import shutil
import tomllib

import pytest

from src.site import config as C
from src.site import cs2
from src.site.tomlw import dumps

REAL_SITE, REAL_WEB = C.SITE, C.WEB


def _docker() -> bool:
    try:
        import subprocess
        from src.site.apache_check import IMAGE
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
    except OSError:
        return False


@pytest.fixture()
def iso(tmp_path, monkeypatch):
    site, web, dist = tmp_path / "site", tmp_path / "web", tmp_path / "dist"
    shutil.copytree(REAL_SITE, site)
    shutil.copytree(REAL_WEB, web)
    for k, v in dict(SITE=site, CONTENT=site / "content", POSTS=site / "content" / "posts",
                     STUDIES=site / "content" / "studies", STATIC=site / "static", MEDIA=site / "media", WEB=web,
                     DIST=dist, PROFILES={"production": dist / "site", "staging": dist / "staging"}).items():
        monkeypatch.setattr(C, k, v)
    monkeypatch.setattr(cs2, "LOCK", site / "content" / "cs2_source.json")

    class Iso:
        root = tmp_path

        @staticmethod
        def _edit(path, update):
            d = tomllib.loads(path.read_text(encoding="utf-8"))
            update(d)
            path.write_text(dumps(d), encoding="utf-8")

        @classmethod
        def publish(cls, update):
            cls._edit(site / "publish.toml", update)

        @classmethod
        def analytics(cls, update):
            cls._edit(site / "analytics.toml", update)

        @classmethod
        def study(cls, sid, update):
            cls._edit(site / "content" / "studies" / f"{sid}.toml", update)

        @staticmethod
        def out(profile):
            return C.PROFILES[profile]
    return Iso
