"""Shared Playwright fixtures: one local static server over web/ and one Chromium for all UI tests."""
import functools
import http.server
import threading

import pytest
from playwright.sync_api import sync_playwright

from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class _Server(http.server.ThreadingHTTPServer):
    # the default listen backlog (5) refuses connections when a page requests many ES modules at once
    request_queue_size = 128
    daemon_threads = True


@pytest.fixture(scope="session")
def base_url():
    srv = _Server(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(WEB)))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="session")
def playwright_instance():
    # one Playwright per session: a second sync_playwright() inside a running one fails ("Sync API inside the asyncio loop")
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(playwright_instance):
    b = playwright_instance.chromium.launch()
    yield b
    b.close()
