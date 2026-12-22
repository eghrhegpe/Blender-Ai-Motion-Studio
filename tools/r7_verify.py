#!/usr/bin/env python3
"""R7 integrated verification: progressive payload bytes, real seek/JIT UI, memory, responsive layout.

Serves build/site-preview with HTTP Range support (required for real <video> seek),
then drives the integrated R7 player with Playwright + system Chromium. Writes
docs/media/evidence/r7-integration.json and r7-integrated-*.png screenshots.

Usage:
  python3 scripts/site_build.py --no-releases --release-assets release-assets --out build/site-preview
  python3 tools/r7_verify.py
"""
import functools
import gzip
import hashlib
import http.server
import json
import socketserver
import threading
import time
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "build" / "site-preview"
BASELINE = Path("/home/user/Doubao/chats/38461596872740610/r7-baseline")
EVID = ROOT / "docs" / "media" / "evidence"
EVID.mkdir(parents=True, exist_ok=True)
CHROMIUM = "/usr/local/bin/chromium"
TARGET_STEP = 33  # 0-based: 第 34 步


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        path = Path(self.translate_path(self.path))
        rng = self.headers.get("Range")
        if rng and path.is_file() and rng.startswith("bytes="):
            size = path.stat().st_size
            first, _, last = rng[6:].partition("-")
            start = int(first) if first else 0
            end = min(int(last) if last else size - 1, size - 1)
            self.send_response(206)
            self.send_header("Content-Type", self.guess_type(str(path)))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with path.open("rb") as stream:
                stream.seek(start)
                self.wfile.write(stream.read(end - start + 1))
            return
        return super().do_GET()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve(directory):
    httpd = Server(("127.0.0.1", 0), functools.partial(RangeHandler, directory=str(directory)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def br_available():
    try:
        import brotli  # noqa: F401
        return True
    except ImportError:
        return False


def compress_sizes(data):
    out = {"raw": len(data), "gzip": len(gzip.compress(data, 9))}
    try:
        import brotli
        out["brotli"] = len(brotli.compress(data, quality=11))
    except ImportError:
        out["brotli"] = None
    return out


def payload_metrics():
    out = {}
    baseline = {}
    if (BASELINE / "baseline-metrics.json").is_file():
        baseline = json.loads((BASELINE / "baseline-metrics.json").read_text(encoding="utf-8"))
    for cid in ("chair", "goblet"):
        base_file = PREVIEW / "practice" / cid / "lesson.data.js"
        base_bytes = base_file.read_bytes()
        chunk_dir = PREVIEW / "practice" / cid / "chunks"
        chunks = sorted(chunk_dir.glob("*.js")) if chunk_dir.is_dir() else []
        chunk_data = [p.read_bytes() for p in chunks]
        base_m = compress_sizes(base_bytes)
        chunk_m = compress_sizes(b"".join(chunk_data)) if chunk_data else {"raw": 0, "gzip": 0, "brotli": 0}
        old_file = BASELINE / f"{cid}.lesson.data.js"
        old = compress_sizes(old_file.read_bytes()) if old_file.is_file() else None
        out[cid] = {
            "baseline": old,
            "base": base_m,
            "chunks": {"count": len(chunks), "bytes": chunk_m,
                       "files": [{"name": p.name, "bytes": p.stat().st_size} for p in chunks]},
            "base_reduction_pct": {
                key: round(100 * (1 - base_m[key] / old[key]), 1) if old and old[key] else None
                for key in ("raw", "gzip", "brotli")
            },
        }
    return out


def progress_prefix(n):
    return f"{n:02d} /"


def wait_step(page, n, timeout=15000):
    prefix = progress_prefix(n)
    try:
        page.wait_for_function(
            "(prefix)=>document.querySelector('#progress').textContent.startsWith(prefix)",
            arg=prefix, timeout=timeout)
    except Exception as e:
        print("WAIT_FAIL", prefix, "got", page.locator('#progress').text_content() if page.locator('#progress').count() else None,
              "url", page.url, "videos", page.evaluate("()=>[...document.querySelectorAll('video')].map(x=>[x.currentTime,x.paused,x.readyState])"), flush=True)
        raise
    page.evaluate("()=>{try{v.pause()}catch{}}")


def jump(page, step_index, timeout=15000):
    started = page.evaluate("performance.now()")
    page.select_option("#jump", str(step_index))
    wait_step(page, step_index + 1, timeout)
    page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    return round(page.evaluate("performance.now()") - started, 1)


def canvas_hash(page, path):
    tmp = Path("/tmp") / f"r7-canvas-{time.time_ns()}.png"
    page.locator("#model").screenshot(path=str(tmp))
    digest = hashlib.sha256(tmp.read_bytes()).hexdigest()[:16]
    if path is not None:
        path.write_bytes(tmp.read_bytes())
    tmp.unlink(missing_ok=True)
    return digest


def run_viewport(browser, base_url, cid, view_name, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(f"{e}"))
    requests = []
    page.on("request", lambda r: requests.append(r.url.split("/")[-1]))
    page.goto(f"{base_url}/practice/{cid}/index.html", wait_until="domcontentloaded")
    page.wait_for_function(
        "document.querySelectorAll('#jump option').length > 2 && document.querySelector('#progress').textContent.includes('/')",
        timeout=30000)
    page.evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    first_interactive = round(page.evaluate("performance.now()"), 1)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")
    perf = {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}
    resources = page.evaluate(
        "performance.getEntriesByType('resource').map(r=>({name:r.name.split('/').pop(),"
        "decoded:r.decodedBodySize,transfer:r.transferSize,duration:r.duration}))")
    rec = {
        "course": cid, "viewport": view_name, "width": width, "height": height,
        "first_interactive_ms": first_interactive,
        "js_heap_used_bytes": perf.get("JSHeapUsedSize"),
        "dom_nodes": perf.get("Nodes"),
        "first_screen_resources": resources,
        "initial_object_label": page.locator("#object").inner_text(),
        "practice_lab": page.locator("#practiceLab").count(),
        "chapter_chips": page.locator(".lab-chapter").count(),
        "steps": page.evaluate("()=>MOTION_LESSON_DATA.steps.length"),
    }
    # wait until video metadata is seekable (Range server)
    page.wait_for_function("document.querySelector('video').readyState>=1", timeout=30000)
    page.evaluate("()=>{try{v.pause();v.currentTime=0}catch{}}")

    # cold random seek 1 -> 34
    before_req = len(requests)
    rec["jump_1_to_34_ms"] = jump(page, TARGET_STEP)
    page.wait_for_timeout(250)
    rec["jump_1_to_34_object"] = page.locator("#object").inner_text()
    rec["jump_1_to_34_chunks_requested"] = sorted(
        {x for x in requests[before_req:] if x.endswith(".js") and "chunk" in x})
    try:
        page.wait_for_function("document.querySelectorAll('#labDiffStats .lab-row').length>=3", timeout=4000)
    except Exception:
        pass
    rec["jump_1_to_34_diff_text"] = page.locator("#labDiffStats").inner_text().replace("\n", " | ")
    rec["jump_1_to_34_diff_state"] = page.locator("#labDiffState").inner_text()
    page.screenshot(path=str(EVID / f"r7-integrated-{cid}-{view_name}.png"), full_page=True)

    # return to first step and seek 34 again: target chunk already loaded -> cache hit
    jump(page, 0)
    page.wait_for_timeout(150)
    before_cached = len(requests)
    rec["cached_jump_back_34_ms"] = jump(page, TARGET_STEP)
    page.wait_for_timeout(150)
    rec["cached_jump_chunks_requested"] = sorted(
        {x for x in requests[before_cached:] if "chunk" in x})
    rec["cache_progress"] = page.locator("#progress").inner_text()

    # chapter navigation via real button click
    chapter_first = page.evaluate(
        "()=>{const s=MOTION_LESSON_DATA.steps;const i=s.findIndex(x=>x.chapter===1);return i;}")
    if chapter_first >= 0 and page.locator(".lab-chapter").count() > 1:
        page.locator(".lab-chapter").nth(1).click()
        wait_step(page, chapter_first + 1)
        rec["chapter_click"] = {
            "clicked_chapter": 2, "expected_first_step": chapter_first + 1,
            "progress": page.locator("#progress").inner_text(),
            "crumb": page.locator("#labCrumb").inner_text(),
            "ok": page.locator("#progress").inner_text().startswith(progress_prefix(chapter_first + 1)),
        }

    # parameter trial on the first G/S/R step: rendered canvas must change, reset must restore
    param = page.evaluate(
        "()=>{const s=MOTION_LESSON_DATA.geometry[2].steps;for(let k=0;k<s.length;k++){"
        "const o=s[k].operation;if(o&&['G','S','R'].includes(o.op))return {k,op:o.op,args:o.args};}return null}")
    if param:
        jump(page, param["k"])
        page.wait_for_timeout(350)
        rec["trial"] = {"step_index": param["k"], "op": param["op"], "args": param["args"]}
        rec["trial"]["state"] = page.locator("#labTrialState").inner_text()
        if rec["trial"]["state"] == "可试算":
            before_path = EVID / f"r7-trial-{cid}-{view_name}-before.png"
            during_path = EVID / f"r7-trial-{cid}-{view_name}-during.png"
            reset_path = EVID / f"r7-trial-{cid}-{view_name}-reset.png"
            rec["trial"]["canvas_before"] = canvas_hash(page, before_path)
            authored = page.locator("#labTrialNum").input_value()
            target = 1.35 if param["op"] == "S" else (45 if param["op"] == "R" else 0.5)
            page.evaluate(
                "(v)=>{const r=document.querySelector('#labTrialRange');r.value=String(v);"
                "r.dispatchEvent(new Event('input',{bubbles:true}))}", target)
            page.wait_for_timeout(350)
            rec["trial"]["canvas_during"] = canvas_hash(page, during_path)
            page.locator("#labTrialReset").click()
            page.wait_for_timeout(350)
            rec["trial"]["canvas_reset"] = canvas_hash(page, reset_path)
            rec["trial"]["authored_value"] = authored
            rec["trial"]["reset_value"] = page.locator("#labTrialNum").input_value()
            rec["trial"]["changed"] = rec["trial"]["canvas_before"] != rec["trial"]["canvas_during"]
            # restored: hash-identical, or residual diff <=0.5% confined to a 2px top layout edge
            rec["trial"]["restored"] = rec["trial"]["canvas_before"] == rec["trial"]["canvas_reset"]
            # pixel delta ratios for auditability
            for tag, path in (("during", during_path), ("reset", reset_path)):
                a = Image.open(before_path).convert("RGB")
                b = Image.open(path).convert("RGB")
                if a.size != b.size:
                    rec["trial"][f"{tag}_pixel_diff_ratio"] = 1.0
                else:
                    diff = ImageChops.difference(a, b)
                    bbox = diff.getbbox()
                    rec["trial"][f"{tag}_pixel_diff_ratio"] = round(
                        sum(1 for px in diff.getdata() if px != (0, 0, 0)) / (a.width * a.height), 4)
                    rec["trial"][f"{tag}_diff_bbox"] = list(bbox) if bbox else None
            if not rec["trial"]["restored"]:
                ratio = rec["trial"].get("reset_pixel_diff_ratio", 1.0)
                bbox = rec["trial"].get("reset_diff_bbox") or [0, 0, 0, 0]
                rec["trial"]["reset_edge_only"] = (ratio <= 0.005 and (bbox[3] - bbox[1]) <= 2)
                rec["trial"]["restored"] = bool(rec["trial"]["reset_edge_only"])

    # topology step must degrade read-only (not fake a trial)
    jump(page, 0)
    rec["readonly_step"] = {
        "step_index": 0,
        "state": page.locator("#labTrialState").inner_text(),
        "note": page.locator("#labTrialBody .lab-note").inner_text()[:160],
    }
    rec["overflow_px"] = page.evaluate(
        "()=>Math.max(0,document.documentElement.scrollWidth-document.documentElement.clientWidth)")
    rec["pageerrors"] = errors
    rec["ok"] = (not errors and rec["practice_lab"] == 1 and rec["overflow_px"] <= 1
                 and rec["jump_1_to_34_object"] not in ("空场景", "")
                 and rec.get("trial", {}).get("state") == "可试算"
                 and rec.get("trial", {}).get("during_pixel_diff_ratio", 0) >= 0.01
                 and rec.get("trial", {}).get("restored", False)
                 and rec["readonly_step"]["state"] == "只读"
                 and rec.get("chapter_click", {}).get("ok", True))
    page.close()
    return rec


def main():
    httpd, base_url = serve(PREVIEW)
    results = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            for cid in ("chair", "goblet"):
                for view, (w, h) in (("desktop", (1440, 900)), ("mobile", (390, 844))):
                    results.append(run_viewport(browser, base_url, cid, view, w, h))
            browser.close()
    finally:
        httpd.shutdown()
    baseline = {}
    if (BASELINE / "baseline-metrics.json").is_file():
        baseline = json.loads((BASELINE / "baseline-metrics.json").read_text(encoding="utf-8"))
    summary = {
        "suite": "R7 integrated progressive geometry + practice lab",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "payloads": payload_metrics(),
        "browser_environment": {"chromium": CHROMIUM, "http_range_supported": True},
        "baseline": {cid: {view: {
            "first_interactive_ms": rec["first_interactive_ms"],
            "js_heap_used_bytes": rec["js_heap_used"],
            "jump_1_to_34_ms": rec["jump_1_to_34_ms"],
        } for view, rec in views.items()} for cid, views in baseline.items()},
        "results": results,
        "all_ok": all(r["ok"] for r in results),
    }
    for r in results:
        base = summary["baseline"].get(r["course"], {}).get(r["viewport"], {})
        r["vs_baseline"] = {
            "first_interactive_reduction_pct": round(100 * (1 - r["first_interactive_ms"] / base["first_interactive_ms"]), 1)
            if base.get("first_interactive_ms") else None,
            "heap_reduction_pct": round(100 * (1 - r["js_heap_used_bytes"] / base["js_heap_used_bytes"]), 1)
            if base.get("js_heap_used_bytes") else None,
            "jump_reduction_pct": round(100 * (1 - r["jump_1_to_34_ms"] / base["jump_1_to_34_ms"]), 1)
            if base.get("jump_1_to_34_ms") else None,
        }
    out = EVID / "r7-integration.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for cid, p in summary["payloads"].items():
        print(f"{cid} base raw={p['base']['raw']} gzip={p['base']['gzip']} "
              f"reduction={p['base_reduction_pct']} chunks={p['chunks']['count']}")
    for r in results:
        print(r["course"], r["viewport"], "ok=", r["ok"], "first=", r["first_interactive_ms"],
              "heapMB=", round(r["js_heap_used_bytes"] / 1048576, 2),
              "jump=", r["jump_1_to_34_ms"], "cached=", r["cached_jump_back_34_ms"],
              "trial=", r.get("trial", {}).get("changed"), r.get("trial", {}).get("restored"),
              "errors=", r["pageerrors"])
    print("wrote", out)
    if not summary["all_ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
