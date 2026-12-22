"""Opt-in full integration run. Build in a disposable copy or inspect existing outputs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
from toolchain import blender_command, launch_browser
COURSES = {"cup": (21, 79, 2), "chair": (37, 146, 6), "desk": (64, 327, 8), "bow": (78, 288, 3)}


def playback(browser, html, count, cues):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(html.as_uri())
    page.wait_for_function("v.readyState >= 1")
    assert page.locator("aside button").count() == count
    assert page.evaluate("""n => stops.length === n && stops.every((x,k) =>
        x > (stops[k-1] || 0) && x < v.duration)""", cues)
    def open_settings():
        if not page.locator("#playerSettings").is_visible():
            page.click("#settingsToggle")
    open_settings()
    page.select_option("#pace", index=2)
    page.click("#settingsClose")
    page.locator("aside button").first.click()
    page.wait_for_function("v.paused && !v.seeking && v.currentTime >= stops[0]")
    assert page.evaluate("v.currentTime < stops[0]+0.3 && v.videoWidth===1440")
    open_settings()
    page.select_option("#pace", index=1)
    page.click("#settingsClose")
    page.click("#nextstep")
    page.wait_for_function("i===1 && v.paused && !v.seeking && locked===1")
    open_settings()
    page.select_option("#pace", index=0)
    page.select_option("#rate", value="0.75")
    page.click("#settingsClose")
    page.click("#replay")
    page.wait_for_function("i===1 && !v.paused && !v.seeking && v.playbackRate===.75")
    page.locator("aside button").last.click()
    page.wait_for_function("i===list.length-1 && !v.seeking && !v.paused")
    page.wait_for_function("v.ended")
    # Seek backwards through the shared time base, including the final step.
    page.wait_for_function("initialized && gl")
    page.click("#viewMenu summary")
    page.click("#wire")
    for n in reversed(range(count)):
        page.evaluate("n=>{slider.value=+list[n].dataset.at+.1; slider.oninput()}", n)
        page.wait_for_function("""n=>!v.seeking && i===n && +canvas.dataset.step===n
                                && gl.getError()===0""", arg=n, timeout=5000)
    assert page.evaluate("geometry[1].length") == count
    page.click("#after")
    page.wait_for_function("!v.seeking && displayed===ir.steps[0].start+ir.steps[0].length-1")
    page.click("#backFrame")
    page.wait_for_function("!v.seeking && displayed===ir.steps[0].start+ir.steps[0].length-2")
    # Buttons keep focus after a mouse click (Chromium on Windows/Linux); release it so the
    # global frame-step shortcut owns ArrowRight, as it does for a user who clicks the canvas.
    page.evaluate("document.activeElement?.blur?.()")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("!v.seeking && displayed===ir.steps[0].start+ir.steps[0].length-1")
    page.click("#before")
    page.wait_for_function("!v.seeking && displayed===ir.steps[0].start && previousPose[2]===0")
    page.click("#isolate")
    assert page.locator("#isolate").get_attribute("aria-pressed") == "true"
    assert not errors, errors
    page.close()


def check(root, name, blender, browser):
    count, cues, objects = COURSES[name]
    base = root/"build"/name
    out = base/"output"/name
    subprocess.run([blender, "-b", "--factory-startup", out/"model.blend", "--python-exit-code", "1",
                    "--python-expr", "import bpy; obs=list(bpy.context.scene.objects); "
                    f"assert len(obs)=={objects} and all(o.mode=='OBJECT' and not o.data.validate() for o in obs)"], check=True)
    frames = []
    for video in (out/"lesson.mp4", base/"silent.mp4"):
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", video, "-f", "null", "-"], check=True)
        streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                                     "-of", "json", video]))["streams"]
        assert [x["codec_name"] for x in streams] == (["h264", "aac"] if video.parent == out else ["h264"])
        v = streams[0]
        assert (v["width"], v["height"], v["avg_frame_rate"]) == (1440, 810, "30/1")
        frames.append(int(v["nb_frames"]))
    assert frames[0] == frames[1] > 0
    manifest = out/"share"/"manifest.json"
    if manifest.exists():
        share = json.loads(manifest.read_text(encoding="utf8"))
        assert len(share["steps"]) == count
        for entry in share["steps"]:
            for key in ("gif", "webp", "vertical"):
                if key in entry:
                    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out/"share"/entry[key]),
                                    "-f", "null", "-"], check=True)
    if browser:
        playback(browser, out/"index.html", count, cues)
    print(name, frames[0], "frames OK", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", default=blender_command())
    parser.add_argument("--existing", type=Path, help="inspect an already built studio root")
    parser.add_argument("--browser", "--edge", dest="browser", action="store_true",
                        help="also run Playwright playback checks (--edge kept as an alias); needs the dev group")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = (args.existing or Path(tmp)).resolve()
        if not args.existing:
            shutil.copy2(ROOT/"studio.py", root)
            shutil.copytree(ROOT/"engine", root/"engine", ignore=shutil.ignore_patterns("__pycache__"))
            for name in COURSES:
                (root/"courses"/name).mkdir(parents=True)
                shutil.copy2(ROOT/"courses"/name/(name+".json"), root/"courses"/name)
                subprocess.run([sys.executable, "studio.py", "build", name, "--blender", args.blender], cwd=root, check=True)
        if args.browser:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = launch_browser(pw)
                print("Browser", browser.version)
                for name in COURSES:
                    check(root, name, args.blender, browser)
                browser.close()
        else:
            for name in COURSES:
                check(root, name, args.blender, None)


if __name__ == "__main__":
    main()
