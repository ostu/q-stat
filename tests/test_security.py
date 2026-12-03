"""No secrets, personal paths or forbidden file types in the new (publishable) artifacts."""
import subprocess
from pathlib import Path

from src.common.secrets_scan import scan_paths

ROOT = Path(__file__).resolve().parents[1]
NEW_ARTIFACTS = ["src", "web", "tests", "tools", "_docs", "_diagnostics", "start-report.cmd", "deploy-production.ps1", "README.md",
                 "requirements-dev.txt", ".gitignore", "pytest.ini"]
FORBIDDEN_SUFFIXES = {".pbix", ".pbit", ".xls", ".xlsx", ".ods", ".kml", ".kmz", ".rda", ".pdf"}
HISTORICAL_DIRS = ["_common_info", "coronavirus", "dtp", "hs-duels", "long-term_constructions", "Panoramas",
                   "voting2018", "waste", "wasteRussia"]


def test_scanner_detects_planted_values(tmp_path):
    f = tmp_path / "x.js"
    f.write_text("const k='AIza" + "B" * 35 + "'; const t='pk.eyJ" + "a" * 40 + "';\nmysql" + "://u:p@h/db\n")
    kinds = {k for _, _, k in scan_paths([tmp_path])}
    assert {"google_api_key", "mapbox_token", "connection_string"} <= kinds


def test_new_artifacts_have_no_secrets():
    paths = [ROOT / p for p in NEW_ARTIFACTS if (ROOT / p).exists()]
    findings = [f for f in scan_paths(paths) if "test_security.py" not in f[0]]
    assert findings == [], findings


def test_no_forbidden_file_types_in_new_artifacts():
    bad = [p for d in NEW_ARTIFACTS if (ROOT / d).is_dir() for p in (ROOT / d).rglob("*")
           if p.suffix.lower() in FORBIDDEN_SUFFIXES]
    assert bad == []


def test_git_index_excludes_historical_sources():
    if not (ROOT / ".git").exists():
        return
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    assert files, "empty index"
    for f in files:
        assert f.split("/")[0] not in HISTORICAL_DIRS, f
        assert Path(f).suffix.lower() not in FORBIDDEN_SUFFIXES, f
        assert not f.startswith((".venv/", "data/")), f


def test_report_has_no_external_runtime_urls():
    """Runtime code must not load anything from third-party hosts (links in text are allowed)."""
    import re
    web = ROOT / "web"
    for p in list(web.rglob("*.html")) + list(web.rglob("*.js")):
        if "vendor" in p.parts:
            continue
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"<script[^>]+src=[\"']https?://", text), p
        assert not re.search(r"<link[^>]+href=[\"']https?://", text), p
        assert not re.search(r"fetch\(\s*[\"']https?://", text), p
