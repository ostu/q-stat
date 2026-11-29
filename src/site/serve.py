"""Local preview server for the built site (127.0.0.1 only).

Emulates what the Apache .htaccess template does on the hosting: 301/410 rules from the URL map,
DirectoryIndex index.html/index.xml, directory trailing-slash redirect, custom 404 page, MIME types.

    python -m src.site.serve [--port 8848] [--profile production|staging]   # production = dist/site
"""
from __future__ import annotations

import argparse
import http.server
import sys
from functools import partial
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import config as C
from . import redirects

TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml",
         ".xml": "application/xml", ".css": "text/css", ".html": "text/html", ".png": "image/png", ".jpg": "image/jpeg",
         ".txt": "text/plain"}


class Handler(http.server.SimpleHTTPRequestHandler):
    rules = None

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _send_file(self, path: Path, status: int = 200, head_only: bool = False):
        data = path.read_bytes()
        ctype = TYPES.get(path.suffix.lower(), "application/octet-stream")
        if path.name == "index.xml":
            ctype = "application/rss+xml"
        if ctype.startswith("text/") or ctype in ("application/json", "application/xml", "application/rss+xml", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def _redirect(self, location: str):
        self.send_response(301)
        self.send_header("Location", quote(location, safe="/?=&%#:"))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _handle(self, head_only=False):
        root = Path(self.directory)
        parts = urlsplit(self.path)
        path = unquote(parts.path)
        status, loc = redirects.resolve(path, parts.query, self.rules)
        if status == 301:
            # like Apache: a path rule without '?' in the target keeps the query string (query rules use QSD)
            if parts.query and "?" not in loc and path != "/":
                loc += "?" + parts.query
            return self._redirect(loc)
        if status == 410:
            return self._send_file(root / "404.html", 410, head_only)
        target = (root / path.lstrip("/")).resolve()
        if root.resolve() not in target.parents and target != root.resolve():
            return self._send_file(root / "404.html", 404, head_only)
        if target.is_dir():
            if not path.endswith("/"):
                return self._redirect(path + "/" + (("?" + parts.query) if parts.query else ""))
            for idx in ("index.html", "index.xml"):
                if (target / idx).is_file():
                    return self._send_file(target / idx, 200, head_only)
            return self._send_file(root / "404.html", 404, head_only)
        if target.is_file() and target.name != ".htaccess":
            return self._send_file(target, 200, head_only)
        return self._send_file(root / "404.html", 404, head_only)

    def do_GET(self):
        self._handle()

    def do_HEAD(self):
        self._handle(head_only=True)


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def make_server(directory: Path, port: int = 0, verbose: bool = False) -> Server:
    Handler.rules = redirects.rules()
    srv = Server(("127.0.0.1", port), partial(Handler, directory=str(directory)))
    srv.verbose = verbose
    return srv


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8848)
    ap.add_argument("--profile", choices=["production", "staging"], default="production")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)
    d = C.PROFILES[a.profile]
    if not (d / "index.html").exists():
        print(f"{d} is empty — run build-site.cmd {a.profile} first")
        return 2
    srv = make_server(d, a.port, a.verbose)
    print(f"Q-Stat site ({a.profile}): http://127.0.0.1:{a.port}/   (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
