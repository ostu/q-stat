"""Secret / sensitive-identifier scanner for files that may be published (Q-Stat common).

Reports only the TYPE of a match and its location — never the matched value.
Usage: python -m src.common.secrets_scan <path> [<path> ...]   (exit code 1 if anything is found)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    "mapbox_token": re.compile(r"\b[ps]k\.eyJ[0-9A-Za-z_\-\.]{20,}"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "password_assignment": re.compile(r"(?i)\b(password|passwd|pwd)\s*[=:]\s*['\"]?[^\s'\";,]{4,}"),
    "connection_string": re.compile(r"(?i)\b(mysql|postgres(?:ql)?|mssql|mongodb)://[^\s\"']+"),
    "bearer_token": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-_\.=]{20,}"),
    "telegram_bot_token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b"),
    "url_with_key_param": re.compile(r"(?i)[?&](key|api_key|apikey|token|access_token)=[A-Za-z0-9_\-\.]{12,}"),
    "powerbi_artifact_id": re.compile(r"\"(DatasetId|ReportId)\"\s*:\s*\"[0-9a-f\-]{36}\""),
    "powerbi_publish_to_web": re.compile(r"app\.powerbi\.com/view\?r="),
    "ipv4_address": re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"),
    "windows_user_path": re.compile(r"(?i)\b[C-Z]:\\(?:Users|Documents and Settings)\\[^\\\s\"']+"),
}
# IPv4-looking strings that are not addresses in our artifacts (version numbers, localhost)
IPV4_ALLOW = re.compile(r"^(127\.0\.0\.1|0\.0\.0\.0|\d+\.\d+\.\d+\.\d+)$")
TEXT_SUFFIXES = {".py", ".js", ".mjs", ".css", ".html", ".json", ".md", ".txt", ".cmd", ".bat", ".ini",
                 ".toml", ".cfg", ".yml", ".yaml", ".csv", ".svg", ".gitignore", ".gitattributes", ".ps1"}


def _ipv4_is_suspicious(s: str) -> bool:
    if s in ("127.0.0.1", "0.0.0.0"):
        return False
    parts = [int(p) for p in s.split(".")]
    # private / documentation ranges are not secrets, but still flagged as suspicious except loopback
    return not (parts[0] == 0 or parts == [255, 255, 255, 255])


def scan_text(text: str):
    for name, rx in PATTERNS.items():
        for m in rx.finditer(text):
            if name == "ipv4_address" and not _ipv4_is_suspicious(m.group(0)):
                continue
            yield name, text.count("\n", 0, m.start()) + 1


def scan_paths(paths, skip_dirs=(".venv", ".git", "__pycache__", "node_modules", ".pytest_cache")):
    findings = []
    for root in paths:
        root = Path(root)
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
        for p in files:
            if any(part in skip_dirs for part in p.parts):
                continue
            if p.suffix.lower() not in TEXT_SUFFIXES and p.name not in (".gitignore",):
                continue
            # vendored third-party minified library is scanned too, but its version strings are not IPs
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for name, line in scan_text(text):
                if name == "ipv4_address" and "vendor" in p.parts:
                    continue
                findings.append((str(p), line, name))
    return findings


def main(argv):
    findings = scan_paths(argv or ["."])
    for path, line, name in findings:
        print(f"{path}:{line}: {name}")   # type and location only
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
