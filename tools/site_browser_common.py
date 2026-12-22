"""Shared browser/static-server helpers for site verification tools.

Small standard-library + Playwright helpers used by ``verify_learning_layout.py``
and ``verify_narrow_pages.py`` so static-server setup, Chromium launch arguments
and retry-aware page loads are defined once.
"""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import threading
import time


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def start_server(directory):
    """Serve ``directory`` on an ephemeral localhost port; returns (httpd, base_url)."""
    handler = functools.partial(_QuietHandler, directory=str(directory))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_port}/"


def browser_launch_kwargs(chromium=None):
    """Playwright Chromium launch options, optionally pointing at a local binary."""
    kwargs = {"args": ["--no-sandbox"]}
    if chromium:
        kwargs["executable_path"] = str(chromium)
    return kwargs


def launch_browser(pw, chromium=None):
    """Launch headless Chromium with the repo's standard flags."""
    return pw.chromium.launch(**browser_launch_kwargs(chromium))


def load_page(page, url, retries=5, timeout=45000):
    """Navigate with retries for Pages CDN/cache races; return None or an error string."""
    last = ""
    for _ in range(retries):
        try:
            resp = page.goto(url, wait_until="load", timeout=timeout)
            if resp and resp.status == 200:
                return None
            last = f"status {resp.status if resp else None}"
        except Exception as error:  # CDN / local reload race
            last = str(error)
        time.sleep(1.2)
    return last