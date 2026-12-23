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

class _RangeHandler(SimpleHTTPRequestHandler):
    """Static handler with HTTP Range support (video seeking needs 206 responses)."""

    def log_message(self, *_args):
        pass

    def do_GET(self):
        import os
        import re as _re
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.isfile(path):
            self.send_error(404)
            return
        data = open(path, "rb").read()
        ctype = self.guess_type(path)
        rng = self.headers.get("Range")
        try:
            if rng and _re.match(r"bytes=\d*-\d*$", rng.strip()):
                a, b = rng.strip()[6:].split("-")
                if a == "":
                    start = max(0, len(data) - int(b))
                else:
                    start = int(a)
                end = int(b) if b else len(data) - 1
                end = min(end, len(data) - 1)
                if start > end:
                    self.send_error(416)
                    return
                chunk = data[start:end + 1]
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
            else:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


def start_range_server(directory):
    """Serve ``directory`` on an ephemeral localhost port with Range support."""
    handler = functools.partial(_RangeHandler, directory=str(directory))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_port}/"
