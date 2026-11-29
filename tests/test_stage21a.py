"""Stage 21a — S20-06: the CS2 integrity check must judge what index.html ACTUALLY loads.

Until Stage 20e the check looked for the text `<script src="../../assets/vendor/echarts/echarts.min.js"></script>`
anywhere in the page and for the text `src="vendor/`. Each page below passed that substring check although the
browser would load ECharts from elsewhere, twice, too late or not at all. The check now parses the page
(stdlib html.parser) and considers only executable <script> elements (cs2.echarts_loading_problems). The manifest
checks of Stage 20e are unchanged."""
from __future__ import annotations

import hashlib
import json

import pytest

from src.site import check, cs2
from site_iso import iso  # noqa: F401  (iso is a fixture)

T = cs2.ECHARTS_SRC
FILES = {"theme-boot.js", "i18n.js", "build.js", "data.js", "app.js", "styles.css", "index.html"}
HEAD = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="styles.css">'
        '<script src="theme-boot.js"></script>'
        '<script type="application/ld+json">{"@type":"Dataset"}</script>'
        '<script type="application/json" id="qs-site">{"home":"/"}</script>')
TAIL = '<script src="i18n.js"></script><script src="build.js"></script><script src="data.js"></script><script src="app.js"></script></head><body></body></html>'
GOOD = HEAD + f'<script src="{T}"></script>' + TAIL


def old_check(html: str) -> bool:
    """The Stage 20e rule, kept here to show that every case below used to pass."""
    return f'<script src="{T}"></script>' in html and 'src="vendor/' not in html


BYPASSES = {
    "commented_trusted_tag_and_cdn": HEAD + f'<!-- <script src="{T}"></script> -->'
                                     '<script src="https://cdn.example.org/echarts.min.js"></script>' + TAIL,
    "trusted_tag_inside_template": HEAD + f'<template><script src="{T}"></script></template>' + TAIL,
    "trusted_tag_inside_a_data_block": HEAD + f'<script type="text/plain"><script src="{T}"></script>' + TAIL,
    "second_copy_single_quotes": HEAD + f'<script src="{T}"></script>' + "<script src='vendor/echarts/echarts.min.js'></script>" + TAIL,
    "second_copy_from_cdn": HEAD + f'<script src="{T}"></script>'
                            '<script src="//cdn.example.org/echarts@5/dist/echarts.js"></script>' + TAIL,
    "base_element_retargets": HEAD.replace("<head>", '<head><base href="https://mirror.example.org/">') + f'<script src="{T}"></script>' + TAIL,
    "deferred_echarts": HEAD + f'<!-- <script src="{T}"></script> --><script defer src="{T}"></script>' + TAIL,
    "report_script_before_echarts": HEAD + '<script src="app.js"></script>' + f'<script src="{T}"></script>' + TAIL,
    "inline_code": HEAD + f'<script src="{T}"></script>' + "<script>window.echarts = undefined</script>" + TAIL,
    "foreign_script": HEAD + f'<script src="{T}"></script>' + '<script src="https://stats.example.org/t.js"></script>' + TAIL,
    "climbs_out_of_the_package": HEAD + f'<script src="{T}"></script>' + '<script src="../../../x/app.js"></script>' + TAIL,
    "unlisted_file": HEAD + f'<script src="{T}"></script>' + '<script src="extra.js"></script>' + TAIL,
}


def test_s20_06_the_integrated_page_pattern_is_accepted():
    assert cs2.echarts_loading_problems(GOOD, FILES) == []


@pytest.mark.parametrize("case", sorted(BYPASSES))
def test_s20_06_substring_bypasses_are_rejected(case):
    html = BYPASSES[case]
    assert old_check(html), "the Stage 20e substring rule accepted this page"
    assert cs2.echarts_loading_problems(html, FILES), case


def _installed():
    """The installed CS2 page of the public build (the real integrated index.html)."""
    from src.site import config as C
    from src.site.build import build
    d = C.PROFILES["production"] / "reports" / "cs2-tournament"
    if not (d / "manifest.json").is_file():
        build("production")
    return d


@pytest.mark.skipif(not cs2.available("aggregated"), reason="pinned CS2 build not present")
def test_s20_06_real_integrated_page_passes_the_parsed_check():
    d = _installed()
    files = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["files"]
    assert cs2.echarts_loading_problems((d / "index.html").read_text(encoding="utf-8"), files) == []
    assert cs2.verify_integrated(d) == []


@pytest.mark.skipif(not cs2.available("aggregated"), reason="pinned CS2 build not present")
def test_s20_06_codex_style_rewrite_with_consistent_manifest_is_detected(iso):
    """The page is rewritten (trusted tag commented out, ECharts from another host) and the manifest hash of
    index.html is updated so that every hash check passes: only the parsed check can see it — in the site check of
    the local profile as well."""
    from src.site.build import build
    build("production")
    root = iso.out("production")
    d = root / "reports" / "cs2-tournament"
    page = d / "index.html"
    html = page.read_text(encoding="utf-8")
    tag = f'<script src="{T}"></script>'
    page.write_text(html.replace(tag, f"<!-- {tag} --><script src=\"https://cdn.example.org/echarts.min.js\"></script>", 1)
                    .replace("</head>", f"<!-- {tag} --></head>", 1), encoding="utf-8")
    assert old_check(page.read_text(encoding="utf-8"))
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["index.html"] = hashlib.sha256(page.read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    probs = cs2.verify_integrated(d)
    assert any("does not load ECharts from the trusted shared address" in p for p in probs), probs
    assert "index.html does not load ECharts from the trusted shared address" in check.cs2_integrity_errors(root, "production")
