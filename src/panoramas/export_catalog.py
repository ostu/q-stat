"""Stage 10b helper: export the METADATA catalogue of the owner's own Street View panoramas (no images).

Run by the OWNER on their own computer, with their own Google Cloud OAuth client. Q-Stat never sees passwords or tokens.

    python -m src.panoramas.export_catalog --client-secret PATH\\client_secret.json
    python -m src.panoramas.export_catalog --client-secret PATH\\client_secret.json   # same command resumes
    python -m src.panoramas.export_catalog --to-csv                                    # rebuild the CSV only

What it does
- OAuth 2.0 «installed app» flow with PKCE and a loopback redirect (http://127.0.0.1:<random port>/): the owner signs in
  and consents in their own browser; scope https://www.googleapis.com/auth/streetviewpublish only.
- GET https://streetviewpublish.googleapis.com/v1/photos?view=BASIC&pageSize=100&pageToken=… — view=BASIC returns no
  download URL, so no image bytes are referenced or fetched. downloadUrl and thumbnailUrl are dropped anyway.
- Every page is appended to data/raw/panoramas/catalog/photos.jsonl and the next page token to state.json, so an
  interrupted run continues where it stopped. HTTP 429/5xx are retried with backoff; 401 refreshes the access token
  (if a refresh token was issued); 403 stops with a message.
- At the end writes data/raw/panoramas/catalog/catalog_<date>.csv (one row per photo_id, deduplicated).
Storage: everything under data/ (excluded from Git by .gitignore). Tokens are kept in memory only, unless
--save-token is given (then data/private/panoramas/token.json — never commit or share it).
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import hashlib
import http.server
import json
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "data" / "raw" / "panoramas" / "catalog"
TOKEN_FILE = ROOT / "data" / "private" / "panoramas" / "token.json"
SCOPE = "https://www.googleapis.com/auth/streetviewpublish"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
LIST_URL = "https://streetviewpublish.googleapis.com/v1/photos"
DROP = ("downloadUrl", "thumbnailUrl")          # never keep links to image bytes
PAGE_SIZE = 100
PAUSE = 0.5                                     # seconds between pages (daily quota: 2 000 requests)
BACKOFF = [5, 15, 45, 120]
CSV_FIELDS = ["photo_id", "capture_time", "upload_time", "lat", "lon", "altitude", "heading", "view_count", "share_link",
              "maps_publish_status", "transfer_status", "place_ids", "place_names", "export_date"]


class Stop(RuntimeError):
    pass


# ------------------------------------------------------------------ OAuth (owner's browser; nothing is stored by default)
def _http_json(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def load_client(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    c = d.get("installed") or d.get("web")
    if not c or "client_id" not in c:
        raise Stop("client_secret.json: expected a Desktop app («installed») OAuth client")
    return c


def authorize(client: dict, open_browser=webbrowser.open) -> dict:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Готово. Окно можно закрыть. / Done. You can close this window.".encode("utf-8"))

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_address[1]}/"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent", "state": state})
    print("Откройте ссылку в браузере и войдите своей учётной записью Google / Open this link and sign in:\n" + url, flush=True)
    open_browser(url)
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    t.join(timeout=600)
    srv.server_close()
    if got.get("state") != state or "code" not in got:
        raise Stop(f"authorization was not completed ({got.get('error', 'no code')})")
    body = urllib.parse.urlencode({"code": got["code"], "client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
                                   "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}).encode()
    tok = _http_json(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    tok["obtained"] = time.time()
    return tok


def refresh(client: dict, tok: dict) -> dict:
    if not tok.get("refresh_token"):
        raise Stop("access token expired and no refresh token: run the same command again to sign in")
    body = urllib.parse.urlencode({"client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
                                   "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}).encode()
    new = _http_json(TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    tok.update(new)
    tok["obtained"] = time.time()
    return tok


# ------------------------------------------------------------------ listing with resume
def http_get(url: str, token: str):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read() if e.fp else b""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, str(e).encode()


def load_state(out_dir: Path) -> dict:
    p = out_dir / "state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"next_page_token": "", "pages": 0, "photos": 0, "finished": False}


def save_state(out_dir: Path, st: dict):
    tmp = out_dir / "state.tmp"
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    tmp.replace(out_dir / "state.json")


def export(get_token, refresh_token=None, out_dir: Path = OUT_DIR, http=http_get, sleep=time.sleep) -> dict:
    """get_token() → current access token; refresh_token() → new token after a 401 (optional)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    st = load_state(out_dir)
    if st.get("finished"):
        return st
    st.setdefault("started", dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    while True:
        q = {"view": "BASIC", "pageSize": PAGE_SIZE}
        if st["next_page_token"]:
            q["pageToken"] = st["next_page_token"]
        url = LIST_URL + "?" + urllib.parse.urlencode(q)
        for attempt in range(len(BACKOFF) + 1):
            status, body = http(url, get_token())
            if status == 200:
                break
            if status == 401 and refresh_token:
                refresh_token()
                continue
            if status == 403:
                save_state(out_dir, st)
                raise Stop("HTTP 403: the API is not enabled for the project or the account has no access — see the guide")
            if attempt < len(BACKOFF) and (status in (429, 500, 502, 503, 504) or status is None):
                sleep(BACKOFF[attempt])
                continue
            save_state(out_dir, st)
            raise Stop(f"HTTP {status}: stopped; run the same command to resume")
        page = json.loads(body.decode("utf-8") or "{}")
        photos = page.get("photos", [])
        with (out_dir / "photos.jsonl").open("a", encoding="utf-8") as f:
            for p in photos:
                f.write(json.dumps({k: v for k, v in p.items() if k not in DROP}, ensure_ascii=False) + "\n")
        st["pages"] += 1
        st["photos"] += len(photos)
        st["next_page_token"] = page.get("nextPageToken", "")
        if not st["next_page_token"]:
            st["finished"] = True
            st["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save_state(out_dir, st)
        print(f"[export] pages {st['pages']}, photos {st['photos']}", flush=True)
        if st["finished"]:
            return st
        sleep(PAUSE)


def _nan(x):
    return None if x is None or (isinstance(x, float) and x != x) else x


def to_csv(out_dir: Path = OUT_DIR) -> Path:
    rows, seen = [], set()
    export_date = load_state(out_dir).get("finished_at", dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))[:10]
    src = out_dir / "photos.jsonl"
    for line in src.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        p = json.loads(line)
        pid = (p.get("photoId") or {}).get("id")
        if not pid or pid in seen:
            continue
        seen.add(pid)
        pose = p.get("pose") or {}
        ll = pose.get("latLngPair") or {}
        places = p.get("places") or []
        rows.append({"photo_id": pid, "capture_time": p.get("captureTime"), "upload_time": p.get("uploadTime"),
                     "lat": _nan(ll.get("latitude")), "lon": _nan(ll.get("longitude")), "altitude": _nan(pose.get("altitude")),
                     "heading": _nan(pose.get("heading")), "view_count": p.get("viewCount"), "share_link": p.get("shareLink"),
                     "maps_publish_status": p.get("mapsPublishStatus"), "transfer_status": p.get("transferStatus"),
                     "place_ids": ";".join(x.get("placeId", "") for x in places), "place_names": ";".join(x.get("name", "") for x in places),
                     "export_date": export_date})
    path = out_dir / f"catalog_{export_date}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"[export] {len(rows)} unique photos → {path}")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--client-secret", type=Path, help="Desktop-app OAuth client JSON downloaded from Google Cloud Console (keep it outside Git)")
    ap.add_argument("--save-token", action="store_true", help="keep the token in data/private/panoramas/token.json (default: memory only)")
    ap.add_argument("--to-csv", action="store_true", help="only rebuild the CSV from photos.jsonl")
    a = ap.parse_args(argv)
    if a.to_csv:
        to_csv()
        return 0
    if not a.client_secret:
        ap.error("--client-secret is required")
    client = load_client(a.client_secret)
    tok = json.loads(TOKEN_FILE.read_text(encoding="utf-8")) if (a.save_token and TOKEN_FILE.exists()) else authorize(client)
    if a.save_token:
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(json.dumps(tok), encoding="utf-8")

    def do_refresh():
        refresh(client, tok)
        if a.save_token:
            TOKEN_FILE.write_text(json.dumps(tok), encoding="utf-8")
    try:
        st = export(lambda: tok["access_token"], do_refresh)
    except Stop as e:
        print(f"[export] STOPPED: {e}")
        return 2
    print(f"[export] finished: {st['photos']} photos in {st['pages']} pages")
    to_csv()
    return 0


if __name__ == "__main__":
    sys.exit(main())
