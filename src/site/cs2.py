"""CS2 Tournament Analytics — the ninth Q-Stat report, built from the archived static report.

Source (read-only, outside Git): data/q-stat.ru/reports/cs2-tournament/index.html — byte-identical to
`dashboard.html` of the owner's repository ostu/cs2-tournament-analytics (Stage 18 audit). The source hash is
pinned in site/content/cs2_source.json. Data and calculations are not changed; the build only:
  * moves the three inline scripts into files (config+data -> data.js, app -> app.js) so that a strict CSP
    (script-src 'self') applies;
  * replaces the jsDelivr ECharts 5.5.1 by a local copy (shared 6.1.0 or vendored 5.5.1, see ECHARTS);
  * removes the HTML comment about the CDN, adds site metadata, favicon, the Q-Stat bar and a static summary.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import config as C

SOURCE = C.ARCHIVE / "reports" / "cs2-tournament" / "index.html"
LOCK = C.CONTENT / "cs2_source.json"
CDN = '<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>'
ECHARTS = {"6.1.0": "../../assets/vendor/echarts/echarts.min.js", "5.5.1": "../../assets/vendor/echarts-5.5.1/echarts.min.js"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'")


def available() -> bool:
    return SOURCE.exists()


def source_check() -> dict:
    data = SOURCE.read_bytes()
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    return {"sha256": hashlib.sha256(data).hexdigest(), "expected": lock["sha256"], "ok": hashlib.sha256(data).hexdigest() == lock["sha256"]}


def transform(head_extra: str, body_top: str, echarts: str | None = None) -> dict[str, str]:
    """Return {relative file name: text} for reports/cs2-tournament/."""
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    echarts = echarts or lock["echarts"]
    html = SOURCE.read_text(encoding="utf-8")
    if not source_check()["ok"]:
        raise SystemExit("CS2 source changed — re-audit before building (site/content/cs2_source.json)")
    scripts = re.findall(r"<script>\n?(.*?)</script>", html, flags=re.S)
    assert len(scripts) == 2, "unexpected CS2 structure"
    data_js, app_js = scripts
    out = html
    out = out.replace(f"<script>\n{data_js}</script>", '<script src="./data.js"></script>', 1) if f"<script>\n{data_js}</script>" in out else out.replace(f"<script>{data_js}</script>", '<script src="./data.js"></script>', 1)
    out = out.replace(f"<script>\n{app_js}</script>", '<script src="./app.js"></script>', 1) if f"<script>\n{app_js}</script>" in out else out.replace(f"<script>{app_js}</script>", '<script src="./app.js"></script>', 1)
    assert CDN in out
    out = out.replace(CDN, f'<script src="{ECHARTS[echarts]}"></script>')
    out = re.sub(r"<!--.*?-->\n?", "", out, flags=re.S)
    assert "<script>" not in out and "cdn.jsdelivr" not in out
    out = out.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="' + CSP + '">', 1)
    out = out.replace("<title>CS2 Tournament Report</title>", "<title>Любительские турниры CS2: интерактивный дашборд — Q-Stat</title>", 1)
    out = out.replace("</head>", head_extra + "\n</head>", 1)
    out = out.replace("<body>", "<body>\n" + body_top, 1)
    return {"index.html": out, "data.js": data_js, "app.js": app_js}
