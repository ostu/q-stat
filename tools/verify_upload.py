"""Check that the files on the hosting are byte for byte the verified release (owner's tool; stdlib only).

    python verify_upload.py --base https://new.q-stat.ru --sums SHA256SUMS-staging.txt --user <login>
    python verify_upload.py --base https://q-stat.ru --sums SHA256SUMS-site.txt

Every file of the list is downloaded once over HTTPS (with a pause between requests, so that the hosting firewall
is not alarmed) and its SHA-256 is compared with the list. `index.html` files are requested by their folder
address (/path/), as visitors open them. `.htaccess` must NOT be downloadable (403/404/410 expected); its size is
to be compared by hand in the FTP client or file manager. The password for --user is asked interactively and is
never stored. Exit code 0 only when every file matches; the last line says RESULT: OK or RESULT: FAILED."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import quote


def url_of(base: str, path: str) -> str:
    if path == "index.html":
        path = ""
    elif path.endswith("/index.html"):
        path = path[: -len("index.html")]
    return base.rstrip("/") + "/" + quote(path, safe="/-_.~")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="site address, e.g. https://new.q-stat.ru")
    ap.add_argument("--sums", required=True, help="SHA256SUMS-staging.txt or SHA256SUMS-site.txt of the backup")
    ap.add_argument("--user", help="login of the protected test folder (the password is asked)")
    ap.add_argument("--delay", type=float, default=0.7, help="pause between requests, seconds")
    a = ap.parse_args(argv)
    rows = [line.rstrip("\n").split("  ", 1) for line in open(a.sums, encoding="utf-8") if line.strip()]
    handlers = []
    if a.user:
        pm = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        pm.add_password(None, a.base, a.user, getpass.getpass(f"Password for {a.user}: "))
        handlers.append(urllib.request.HTTPBasicAuthHandler(pm))
    opener = urllib.request.build_opener(*handlers)
    opener.addheaders = [("User-Agent", "q-stat-release-verify/1.0")]
    ok, bad = 0, []
    for i, (want, path) in enumerate(rows, 1):
        u = url_of(a.base, path)
        try:
            with opener.open(u, timeout=30) as r:
                body, status = r.read(), r.status
        except urllib.error.HTTPError as e:
            body, status = e.read(), e.code
        except Exception as e:                      # network error: report and continue
            bad.append(f"{path}: {e.__class__.__name__}: {e}")
            continue
        if path == ".htaccess":
            if status in (403, 404, 410):
                ok += 1
            else:
                bad.append(f".htaccess is downloadable (HTTP {status}) — it must not be")
        elif status != 200:
            bad.append(f"{path}: HTTP {status}")
        elif hashlib.sha256(body).hexdigest() != want:
            bad.append(f"{path}: content differs from the verified release")
        else:
            ok += 1
        if i % 50 == 0:
            print(f"  {i} / {len(rows)} checked")
        time.sleep(a.delay)
    print(f"{ok} / {len(rows)} files as verified")
    for b in bad[:50]:
        print("  FAIL", b)
    print("RESULT: OK" if not bad else f"RESULT: FAILED ({len(bad)})")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
