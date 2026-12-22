"""R7-A progressive loader browser verification (Playwright + system Chromium).

Measures first-screen payload bytes, boot timings, on-demand chunk fetch for a
late step, cached-hit state, and horizontal overflow, then writes an evidence
JSON. Vertex-by-vertex reconstruction equality is checked in Python by
engine/lesson_chunks.plan_chunks (deep equality over pieces/frames/track);
this script records browser-side observables only.

Note: this headless environment cannot seek the <video> element (every seek
snaps back to 0), so step rendering cannot be observed through video time here;
the evidence records which chunks were fetched on demand and leaves the
geometry equality claim to the Python reconstruction check.

Usage:
  python3 tools/r7_progressive_verify.py --preview-url http://127.0.0.1:8137 \
      --baseline-dir /home/user/Doubao/chats/38461596872740610/r7-baseline \
      --out docs/media/evidence/r7-progressive.json
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROMIUM = "/usr/local/bin/chromium"
LATE_STEP = 33  # step 34 (0-indexed 33) in the 35-step goblet lesson


def _serve(root, port):
    proc = subprocess.Popen(
        f"python3 -m http.server {port}", cwd=root, shell=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    return proc


def _nav_timing(page):
    return page.evaluate(
        "() => { const t=performance.timing; return {"
        "dom_contentloaded_ms: t.domContentLoadedEventStart - t.navigationStart,"
        "load_ms: t.loadEventEnd - t.navigationStart } }")


def _chunk_index(url):
    name = url.rsplit("/", 1)[-1]
    if "-chunk-" in name:
        return int(name.rsplit("-chunk-", 1)[1].split(".")[0])
    return None


def _load_course(page, base_url, course, record):
    responses = []
    page.on("response", lambda r: responses.append(r))
    page.goto(f"{base_url}/practice/{course}/index.html", wait_until="domcontentloaded")
    page.wait_for_timeout(1200)
    data_js = next((r for r in responses if r.url.endswith("lesson.data.js")), None)
    chunks = [r for r in responses if "/chunks/" in r.url]
    record["base_data_bytes"] = len(data_js.body()) if data_js else 0
    record["boot_chunk_bytes"] = sum(len(r.body()) for r in chunks)
    record["boot_chunk_files"] = sorted(r.url.split("/")[-1] for r in chunks)
    record["nav"] = _nav_timing(page)
    record["overflow_x"] = page.evaluate(
        "() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    record["nav_options"] = page.evaluate("() => document.querySelectorAll('#jump option').length")
    record["chunk_manifest"] = page.evaluate(
        "() => (window.MOTION_LESSON_DATA?.chunks || []).map(c => ({steps: c.steps, file: c.file}))")
    return responses


def _jump(page, responses, step_index, record, key):
    before = {_chunk_index(r.url) for r in responses if "/chunks/" in r.url}
    started = time.perf_counter()
    page.select_option("#jump", str(step_index))
    deadline = time.perf_counter() + 10.0
    fetched = set()
    while time.perf_counter() < deadline:
        fetched = {_chunk_index(r.url) for r in responses if "/chunks/" in r.url} - before
        if fetched:
            break
        time.sleep(0.05)
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    record[key] = {"step": step_index + 1, "elapsed_ms": elapsed,
                   "chunk_fetched": sorted(x for x in fetched if x is not None)}
    return fetched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-url", default="http://127.0.0.1:8137")
    ap.add_argument("--baseline-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    baseline = Path(args.baseline_dir)
    harness = Path(tempfile.mkdtemp(prefix="r7-baseline-"))
    for course in ("goblet", "chair"):
        d = harness / course
        d.mkdir()
        shutil.copy(baseline / f"{course}.lesson.data.js", d / "lesson.data.js")
        shutil.copy(baseline / "player.js", d / "player.js")
        shutil.copy(baseline / "viewer.css", d / "viewer.css")
        (d / "index.html").write_text(
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<link rel="stylesheet" href="viewer.css"></head><header></header><main></main>'
            '<script src="lesson.data.js"></script><script src="player.js"></script></html>',
            encoding="utf-8")
    base_proc = _serve(harness, 8138)

    evidence = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "environment": {"headless_video_seek": "unavailable: seeks snap back to 0"},
                "courses": {}}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True,
                                         args=["--no-sandbox", "--use-gl=swiftshader"])
            for course in ("goblet", "chair"):
                rec = {"progressive": {}, "baseline": {}}
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                responses = _load_course(page, args.preview_url, course, rec["progressive"])
                _jump(page, responses, LATE_STEP, rec["progressive"], "jump_late")
                cached_before = {_chunk_index(r.url) for r in responses if "/chunks/" in r.url}
                _jump(page, responses, LATE_STEP - 1, rec["progressive"], "cached_jump")
                rec["progressive"]["cached_chunks_present"] = sorted(
                    x for x in cached_before if x is not None)
                page.close()

                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.goto(f"http://127.0.0.1:8138/{course}/index.html",
                          wait_until="domcontentloaded")
                page.wait_for_timeout(1200)
                rec["baseline"]["nav"] = _nav_timing(page)
                rec["baseline"]["data_bytes"] = (
                    baseline / f"{course}.lesson.data.js").stat().st_size
                rec["baseline"]["overflow_x"] = page.evaluate(
                    "() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                page.close()

                prog, base = rec["progressive"], rec["baseline"]
                prog["base_reduction_pct"] = round(
                    100 * (1 - prog["base_data_bytes"] / base["data_bytes"]), 1)
                evidence["courses"][course] = rec
            browser.close()
    finally:
        base_proc.terminate()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
