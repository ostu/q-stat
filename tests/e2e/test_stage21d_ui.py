"""Stage 21d (S21C-02 / S21C-04): the browser check of the release artefact (src/site/release_check.py,
check-release.cmd) passes on a correct build and fails on the Codex 21c pages that passed every structural check
before: ECharts inside <noscript> and a wrong SRI. Runs on isolated copies (fixture `iso`)."""
from __future__ import annotations

import base64
import hashlib
import json

import pytest

from src.site import config as C, cs2, release_check
from src.site.build import build
from site_iso import iso  # noqa: F401  (iso is a fixture)

pytestmark = pytest.mark.e2e
T = f'<script src="{cs2.ECHARTS_SRC}"></script>'


def _build(iso):
    iso.publish(lambda d: d["reports"].update({"cs2-tournament": {"mode": "full", "variant": "aggregated"}}))
    build("production")
    return iso.out("production")


@pytest.mark.skipif(not cs2.available("aggregated"), reason="pinned CS2 build not present")
def test_release_check_passes_on_the_artefact(browser, iso):
    root = _build(iso)
    res = release_check.release_check("production", browser=browser)
    assert res["ok"], (res["manifest"], res["static_errors"][:5], res["browser"][:5])
    runs = {k: v for k, v in res["details"].items() if not k.startswith("/")}
    assert len(runs) == 2 * (len(C.REPORT_IDS) + 1)                       # every interactive report (+ CS2) x desktop and phone width
    assert all(v["charts"] > 0 and v["echarts"] and all(tuple(x) == (release_check.ECHARTS_PATH, 200) for x in v["echarts"])
               for v in runs.values())
    assert (root.parent / "_build" / "production" / "release-check.json").exists()


@pytest.mark.skipif(not cs2.available("aggregated"), reason="pinned CS2 build not present")
@pytest.mark.parametrize("case", ["noscript_inert", "invalid_sri"])
def test_release_check_catches_pages_where_echarts_does_not_run(browser, iso, case):
    root = _build(iso)
    d = root / "reports" / "cs2-tournament"
    wrong = "sha384-" + base64.b64encode(hashlib.sha384(b"synthetic wrong digest").digest()).decode()
    new = {"noscript_inert": f"<noscript>{T}</noscript>",
           "invalid_sri": T.replace("<script ", f'<script integrity="{wrong}" ', 1)}[case]
    page = d / "index.html"
    html = page.read_bytes().replace(T.encode(), new.encode(), 1)
    page.write_bytes(html)
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["index.html"] = hashlib.sha256(html).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    res = release_check.release_check("production", browser=browser)
    assert not res["ok"]
    cs2_runs = [p for p in res["browser"] if p.startswith("cs2-tournament@")]
    assert any("ECharts was not executed" in p for p in cs2_runs), res["browser"]
    assert any("no ECharts chart initialised" in p for p in cs2_runs)
    assert any("CS2 integrated manifest" in e for e in res["static_errors"])      # the structural check agrees now
    assert not [p for p in res["browser"] if not p.startswith("cs2-tournament@")]   # the other reports are fine
