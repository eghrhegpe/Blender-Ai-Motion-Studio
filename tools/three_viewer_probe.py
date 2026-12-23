#!/usr/bin/env python3
"""Route B/C probe: measure a local Three.js renderer as a viewer replacement candidate.

Requires an unpacked ``three`` npm package, e.g.::

    mkdir -p /tmp/three_probe && cd /tmp/three_probe
    npm pack three@0.188.0 && tar -xzf three-0.188.0.tgz
    cd - && python3 tools/three_viewer_probe.py --three-dir /tmp/three_probe/package

Measures raw/gzip payload of the shipped ES modules, then renders a small
indexed mesh in real headless Chromium and records module-load and first-render
timing.  It does NOT modify the shipped viewer or add an npm dependency.
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import gzip
import http.server
import json
import os
import socketserver
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import browser_launch_options  # noqa: E402

HTML = """<!doctype html><meta charset="utf-8"><body style="margin:0;background:#101820">
<canvas id="c" width="256" height="256"></canvas>
<script type="module">
const t0 = performance.now();
const THREE = await import('./build/three.module.js');
const loadMs = performance.now() - t0;
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({canvas, antialias: true, alpha: true});
renderer.setSize(256, 256, false);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
camera.position.set(2.4, 1.8, 2.8); camera.lookAt(0, 0, 0);
const mesh = new THREE.Mesh(new THREE.IcosahedronGeometry(1, 2), new THREE.MeshNormalMaterial());
scene.add(mesh);
const r0 = performance.now();
renderer.render(scene, camera);
const renderMs = performance.now() - r0;
const gl = renderer.getContext();
window.__probe = {
  loadMs, renderMs, totalMs: performance.now() - t0,
  calls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
  glVersion: gl.getParameter(gl.VERSION),
  resources: performance.getEntriesByType('resource').map(r => [r.name.split('/').pop(), r.encodedBodySize]),
};
document.title = 'READY';
</script>"""


def package_sizes(three_dir: Path):
    build = three_dir / "build"
    rows = []
    for name in ("three.module.js", "three.core.js"):
        path = build / name
        if path.exists():
            raw = path.read_bytes()
            rows.append({"file": name, "raw_bytes": len(raw),
                         "gzip_bytes": len(gzip.compress(raw, 9))})
    return rows


def repo_js_sizes():
    files = sorted((ROOT / "engine").glob("*.js"))
    raw = [p.read_bytes() for p in files]
    return {"files": len(files), "raw_bytes": sum(len(b) for b in raw),
            "gzip_bytes": sum(len(gzip.compress(b, 9)) for b in raw)}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run_probe(three_dir: Path):
    result = {"schema": 1, "three_dir": str(three_dir), "package": package_sizes(three_dir),
              "current_engine_js": repo_js_sizes()}
    if not result["package"]:
        raise SystemExit(f"three build files not found under {three_dir / 'build'}")
    with tempfile.TemporaryDirectory(prefix="three-probe-") as td:
        tmp = Path(td)
        (tmp / "index.html").write_text(HTML, encoding="utf-8")
        os.symlink(three_dir / "build", tmp / "build")
        handler = functools.partial(QuietHandler, directory=str(tmp))
        srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                kwargs = browser_launch_options()
                kwargs.setdefault("args", []).append("--no-sandbox")
                browser = pw.chromium.launch(headless=True, **kwargs)
                page = browser.new_page(viewport={"width": 256, "height": 256})
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="load", timeout=30000)
                page.wait_for_function("window.__probe", timeout=15000)
                result["probe"] = page.evaluate("window.__probe")
                result["page_errors"] = errors
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("--three-dir", type=Path, default=Path("/tmp/three_probe/package"))
    cli.add_argument("--json-out", type=Path)
    args = cli.parse_args(argv)
    out = run_probe(args.three_dir.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pkg = out["package"]
    cur = out["current_engine_js"]
    probe = out["probe"]
    print(f"three package: {sum(x['raw_bytes'] for x in pkg)/1024:.1f} KB raw, "
          f"{sum(x['gzip_bytes'] for x in pkg)/1024:.1f} KB gzip; "
          f"current engine JS: {cur['raw_bytes']/1024:.1f} KB raw, {cur['gzip_bytes']/1024:.1f} KB gzip")
    print(f"chromium probe: load={probe['loadMs']:.1f}ms render={probe['renderMs']:.1f}ms "
          f"calls={probe['calls']} tris={probe['triangles']} gl={probe['glVersion']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
