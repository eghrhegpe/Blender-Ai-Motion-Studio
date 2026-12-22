"""Real-browser acceptance for the Goblet online practice viewer (desktop + phone).

Defaults to the deployed GitHub Pages site, so it checks what a learner actually opens:
  * page loads at 390 / 420 / 1280 px; no page-level horizontal overflow;
  * video metadata matches the course (1440x810, ~103 s) and lesson.mp4 supports Range 206;
  * the 3D canvas has real size and painted pixels (not a blank panel);
  * timeline slider exists and step navigation changes step counter + video time;
  * play() advances the video without errors; +1 / -1 frame moves the video time / frame readout;
  * phone primary controls stay inside the viewport;
  * learning-loop links exist: home -> learn/goblet player shell, practice centre -> shell,
    course -> shell, shell -> verified practice/goblet viewer, course -> Goblet practice task
    (goal -> checklist), projects -> Goblet task (prerequisite -> goal -> checklist).

Transient GitHub Pages CDN hiccups (503 or a stalled range seek) retry the whole viewport
up to 3 times; the report records which attempt produced the result.

Usage:
  python tools/verify_goblet_online.py [--base-url URL] [--shots DIR] [--chromium PATH] [--json-out FILE]
"""
import argparse
import json
from pathlib import Path
import re
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

DEFAULT_BASE = "https://eghrhegpe.github.io/Blender-Ai-Motion-Studio"
WIDTHS = (390, 420, 1280)
PHONE_MAX = 640
UA = "Mozilla/5.0 (X11; Linux x86_64) verify-goblet-online/1.0"


def http_get(url, headers=None, retries=6, timeout=45):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
        except Exception as error:  # noqa: BLE001 - CDN flakes are retried, final error reported
            last = error
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def check_links(base):
    checks = {}
    status, _, body = http_get(base + "/index.html")
    html = body.decode("utf-8", "replace")
    checks["home_links_goblet"] = (status == 200 and 'href="learn/goblet/index.html"' in html)
    status, _, body = http_get(base + "/courses/goblet/index.html")
    checks["course_links_shell"] = (status == 200 and b'href="../../learn/goblet/index.html"' in body)
    checks["course_links_practice_task"] = (
        status == 200 and b'id="practice-task"' in body
        and b'href="../../projects/index.html#project-goblet-variant"' in body
        and "离开逐步提示，从空场景独立完成".encode() in body)
    status, _, shell_body = http_get(base + "/learn/goblet/index.html")
    checks["shell_links_viewer"] = (
        status == 200
        and b'src="../../practice/goblet/index.html"' in shell_body
        and "切换课程".encode() in shell_body
        and b"<script" not in shell_body)
    status2, _, projects_body = http_get(base + "/projects/index.html")
    checks["projects_links_goblet_task"] = (
        status2 == 200 and b'id="project-goblet-variant"' in projects_body
        and "先修：".encode() in projects_body
        and "《高脚花器（薄壳版）》".encode() in projects_body
        and "<dt>学习方法</dt>".encode() not in projects_body)
    status, _, body = http_get(base + "/practice/index.html")
    checks["practice_links_shell"] = (
        status == 200 and b'href="../learn/goblet/index.html"' in body)
    studio, headers, _ = http_get(base + "/practice/goblet/lesson.mp4",
                                  headers={"Range": "bytes=0-1023"})
    checks["lesson_range_206"] = (studio == 206
                                  and headers.get("content-range", "").startswith("bytes 0-1023/")
                                  and headers.get("content-length") == "1024")
    return checks, headers.get("content-range", "")


def open_viewer(page, url, retries=5):
    """Open the viewer, retrying transient Pages 503s or video errors instead of testing an error page."""
    last = ""
    for attempt in range(retries):
        started = time.monotonic()
        try:
            response = page.goto(url, wait_until="load", timeout=120000)
            if response is None or response.status != 200:
                last = f"http {response.status if response else 'none'}"
            else:
                page.wait_for_selector("video", timeout=20000)
                page.wait_for_function(
                    "() => { const v = document.querySelector('video'); return !!v && (v.readyState >= 2 || v.error); }",
                    timeout=30000)
                state = page.evaluate("() => { const v = document.querySelector('video'); return {ready: v.readyState, err: v.error ? v.error.code : null}; }")
                if state["err"] is None and state["ready"] >= 2:
                    return response, round((time.monotonic() - started) * 1000), attempt + 1
                last = f"video ready={state['ready']} err={state['err']}"
        except Exception as error:  # noqa: BLE001 - retry timeout/503, report if never loads
            last = str(error).splitlines()[0]
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"viewer did not load after {retries} attempts: {last}")


PROBE = """
() => {
  const video = document.querySelector('video');
  const canvas = document.querySelector('canvas');
  const ranges = [...document.querySelectorAll('input[type=range]')];
  const stepButtons = [...document.querySelectorAll('button')].filter(b => /下一步|上一步|重播本步/.test(b.innerText));
  const rect = (el) => { const r = el.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height, right: r.right}; };
  return {
    title: document.title,
    innerWidth: window.innerWidth,
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    body: document.body.innerText,
    video: video ? {ready: video.readyState, paused: video.paused, t: video.currentTime,
                    dur: video.duration, w: video.videoWidth, h: video.videoHeight,
                    err: video.error ? video.error.code : null} : null,
    canvas: canvas ? {w: canvas.clientWidth, h: canvas.clientHeight, ...rect(canvas)} : null,
    ranges: ranges.map(r => ({max: r.max, value: r.value, min: r.min})),
    buttons: stepButtons.map(b => ({text: b.innerText.trim(), ...rect(b)})),
    controls: [...document.querySelectorAll('button')].length,
  };
}
"""


def step_and_frame(text):
    step = re.search(r"(\d{2})\s*/\s*35", text)
    frame = re.search(r"F\s*(\d{5})", text)
    return (step.group(1) if step else None, frame.group(1) if frame else None)


def canvas_variance(png_bytes):
    from io import BytesIO
    from PIL import Image, ImageStat
    image = Image.open(BytesIO(png_bytes)).convert("L")
    return round(ImageStat.Stat(image).stddev[0], 2)


def run_viewport(browser, width, url, shots_dir=None):
    phone = width <= PHONE_MAX
    context = browser.new_context(viewport={"width": width, "height": 844}, device_scale_factor=1,
                                  is_mobile=phone, has_touch=phone)
    context.set_default_timeout(30000)
    page = context.new_page()
    try:
        response, load_ms, load_attempts = open_viewer(page, url)
        page.wait_for_timeout(1200)
        r = page.evaluate(PROBE)
        step0, _ = step_and_frame(r["body"])
        checks = {}
        checks["http_200"] = bool(response and response.status == 200)
        checks["title"] = "高脚花器" in (r["title"] or "") and "跟练" in (r["title"] or "")
        checks["steps_35"] = "35" in r["body"] and step0 == "00"
        checks["video_meta"] = bool(r["video"] and r["video"]["ready"] >= 2
                                    and abs((r["video"]["dur"] or 0) - 103.2) < 2.0
                                    and r["video"]["w"] == 1440 and r["video"]["h"] == 810)
        checks["timeline_range"] = len(r["ranges"]) >= 1 and any(float(x["max"] or 0) > 0 for x in r["ranges"])
        checks["canvas_size"] = bool(r["canvas"] and r["canvas"]["w"] >= (300 if phone else 500)
                                     and r["canvas"]["h"] >= 150)
        checks["overflow"] = r["overflow"] <= 1
        if phone:
            checks["controls_in_viewport"] = all(
                b["x"] >= -1 and b["right"] <= width + 1 and b["h"] >= 28 for b in r["buttons"])

        # 3D canvas actually paints something (not a blank dark panel)
        cpath = Path(tempfile.mkstemp(suffix=".png")[1])
        page.locator("canvas").first.screenshot(path=str(cpath))
        variance = canvas_variance(cpath.read_bytes())
        cpath.unlink(missing_ok=True)
        checks["canvas_painted"] = variance >= 3.0

        # Step navigation: wait for the progress readout while auto-play enters the target step,
        # then pause at once so playback cannot drift past the step boundary while we assert it.
        def click_and_pause(label, expect):
            page.get_by_role("button", name=label).click()
            page.wait_for_function(
                "prefix => (document.getElementById('progress')?.textContent || '').trim().startsWith(prefix)",
                arg=expect, timeout=20000)
            page.evaluate("() => document.querySelector('video').pause()")
            page.wait_for_timeout(400)
            return page.evaluate(PROBE)

        after_next = click_and_pause("下一步", "01")
        step1, _ = step_and_frame(after_next["body"])
        checks["next_step"] = (step1 == "01" and after_next["video"]["t"] > 1.9)
        after_second = click_and_pause("下一步", "02")
        step2, _ = step_and_frame(after_second["body"])
        after_prev = click_and_pause("上一步", "01")
        step_back, _ = step_and_frame(after_prev["body"])
        checks["next_step_2"] = (step2 == "02" and after_second["video"]["t"] > after_next["video"]["t"])
        checks["prev_step"] = (step_back == "01" and after_prev["video"]["t"] < after_second["video"]["t"])

        # play / pause: currentTime advances and no media error
        page.evaluate("() => { const v = document.querySelector('video'); v.muted = true; const p = v.play(); if (p && p.catch) p.catch(() => {}); }")
        page.wait_for_timeout(1800)
        playing = page.evaluate(PROBE)
        checks["play_advances"] = (playing["video"]["t"] > 1.5 and not playing["video"]["paused"]
                                   and playing["video"]["err"] is None)
        page.evaluate("() => document.querySelector('video').pause()")
        page.wait_for_timeout(250)

        # frame stepping (+1 / -1 frame)
        before_frame = page.evaluate(PROBE)
        _, f_before = step_and_frame(before_frame["body"])
        page.evaluate("document.activeElement?.blur?.()")
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(400)
        plus1 = page.evaluate(PROBE)
        _, f_plus = step_and_frame(plus1["body"])
        checks["frame_plus1"] = (plus1["video"]["t"] > before_frame["video"]["t"]
                                 and f_plus is not None and f_plus != f_before)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(400)
        minus1 = page.evaluate(PROBE)
        checks["frame_minus1"] = (minus1["video"]["t"] < plus1["video"]["t"])

        checks["load_under_15s"] = load_ms <= 15000
        ok = all(checks.values())
        info = {
            "load_ms": load_ms, "load_attempts": load_attempts, "step_initial": step0,
            "step_after_next": step1, "step_after_second": step2, "step_after_prev": step_back,
            "video": r["video"], "canvas": r["canvas"], "canvas_variance": variance,
            "controls": r["controls"], "ranges": r["ranges"], "checks": checks,
        }
        if not ok:
            info["details"] = {"play": playing["video"], "plus1": plus1["video"],
                               "minus1": minus1["video"], "after_next": after_next["video"],
                               "after_second": after_second["video"], "after_prev": after_prev["video"]}
        if shots_dir:
            shots_dir.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shots_dir / f"goblet-online-{width}.png"), full_page=True)
        return info, ok
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--shots", type=Path, help="directory for full-page PNG screenshots")
    parser.add_argument("--chromium", type=Path, help="Chromium executable (default: Playwright's own)")
    parser.add_argument("--json-out", type=Path, help="write the full acceptance report as JSON")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    url = base + "/practice/goblet/index.html"

    report = {"url": url, "links": {}, "viewports": {}, "failures": []}
    try:
        links, content_range = check_links(base)
    except Exception as error:  # noqa: BLE001
        links, content_range = {"links_error": str(error)}, ""
    report["links"] = links
    report["content_range"] = content_range
    for name, ok in links.items():
        ok = bool(ok) and name != "links_error"
        print(f"links {name:24s} {'PASS' if ok else 'FAIL'}")
        if not ok:
            report["failures"].append(f"link:{name}")

    with sync_playwright() as pw:
        browser = (pw.chromium.launch(executable_path=str(args.chromium), args=["--no-sandbox"])
                   if args.chromium else pw.chromium.launch(args=["--no-sandbox"]))
        for width in WIDTHS:
            info, ok, attempts, last_error = None, False, 0, ""
            for attempt in range(1, 4):
                attempts = attempt
                try:
                    info, ok = run_viewport(browser, width, url, args.shots)
                    if ok:
                        break
                    last_error = ""
                except Exception as error:  # noqa: BLE001 - retry CDN stalls per viewport
                    info, last_error = None, str(error).splitlines()[0]
                time.sleep(2 * attempt)
            if info is None:
                report["failures"].append(f"viewport:{width}:error:{last_error}")
                print(f"{width:4d} goblet   FAIL after {attempts} attempts: {last_error}")
                continue
            info["viewport_attempts"] = attempts
            report["viewports"][str(width)] = info
            checks = info["checks"]
            if not ok:
                report["failures"].append(f"viewport:{width}:" + ",".join(k for k, v in checks.items() if not v))
            print(f"{width:4d} goblet   {'PASS' if ok else 'FAIL'} load={info['load_ms']}ms "
                  f"(load try {info['load_attempts']}, viewport try {attempts}) "
                  f"canvas={info['canvas']['w']:.0f}x{info['canvas']['h']:.0f} variance={info['canvas_variance']} "
                  f"video={info['video']['dur']:.1f}s {info['video']['w']}x{info['video']['h']} "
                  f"step 00->{info['step_after_next']}->{info['step_after_second']}->{info['step_after_prev']} "
                  f"overflow={0 if checks['overflow'] else 'FAIL'}")
            if not ok:
                print("     failed:", [k for k, v in checks.items() if not v], "details:", info.get("details"))
        browser.close()

    report["ok"] = not report["failures"]
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if report["failures"]:
        print("FAILED:", ", ".join(report["failures"]))
        return 1
    print("goblet online OK: 390/420/1280 browser acceptance passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
