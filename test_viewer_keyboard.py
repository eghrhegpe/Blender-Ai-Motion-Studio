"""Browser smoke for keyboard ownership in a generated local course.
Pass index.html and optionally a Chromium executable (otherwise pick the platform browser:
Edge on Windows, system Chrome/Chromium on Linux/macOS, or MOTION_STUDIO_BROWSER).
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))
from toolchain import BROWSER_ENV, launch_browser


def test_keyboard(page, html):
    page.goto(html.resolve().as_uri())
    page.wait_for_function("initialized && gl && v.readyState >= 1")
    page.evaluate("v.pause(); v.currentTime = (ir.steps[0].start + 5.25) / fps")
    page.wait_for_function("!v.seeking && displayed === ir.steps[0].start + 5")
    frame = page.evaluate("displayed")

    wire = page.locator("#wire")
    current = wire.get_attribute("aria-pressed")
    wire.focus()
    page.keyboard.press("Space")
    assert wire.get_attribute("aria-pressed") != current, "Space should activate the focused button"
    assert page.evaluate("(f) => v.paused && displayed === f", frame)

    page.evaluate("""window.addEventListener('keydown', event => {
      window.shortcutCancelled = event.defaultPrevented
    })""")
    page.locator("#scrub").focus()
    page.keyboard.press("ArrowRight")
    assert page.evaluate("shortcutCancelled === false"), "Range should own ArrowRight"
    page.wait_for_function("!v.seeking")

    page.evaluate("""if (!document.querySelector('#exam')) {
      const dialog = document.createElement('dialog'); dialog.id = 'exam';
      document.body.append(dialog);
    }
    document.querySelector('#exam').showModal()""")
    page.keyboard.press("ArrowRight")
    assert page.evaluate("shortcutCancelled === false"), "Modal should not frame-step the course behind it"
    page.evaluate("document.querySelector('#exam').close(); document.activeElement.blur()")
    frame = page.evaluate("displayed")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("(f) => !v.seeking && displayed === f + 1", arg=frame)
    assert page.evaluate("shortcutCancelled === true")


def test_resident_pose(page):
    """Actual viewer/WebGL: repeated loads do not replace the live buffer."""
    page.emulate_media(reduced_motion="reduce")
    probe_frame = page.evaluate("""() => ir.track.find(p => p[2] > 0 &&
      p[0] >= ir.steps[p[2] - 1].start &&
      p[0] < ir.steps[p[2] - 1].start + ir.steps[p[2] - 1].length)?.[0]""")
    assert probe_frame is not None, "fixture needs a visible pose"
    page.evaluate("f => { v.pause(); v.currentTime = (f + .25) / fps }", probe_frame)
    page.wait_for_function("f => !v.seeking && displayed === f", arg=probe_frame)
    page.evaluate("""() => {
      window.uploads = 0
      const upload = gl.bufferData.bind(gl)
      gl.bufferData = (...args) => { ++window.uploads; return upload(...args) }
    }""")
    page.evaluate("document.querySelector('#isolate').click()")
    assert page.evaluate("uploads === 1 && Boolean(previousPose?.[2])")
    before = page.locator("#model").screenshot()
    assert page.evaluate("() => { uploads = 0; show(i, previousPose); return uploads }") == 0
    assert page.locator("#model").screenshot() == before
    # Invalidation is checked separately from the no-op, so a disabled upload
    # or no WebGL context cannot satisfy the regression.
    assert page.evaluate("""() => {
      uploads = 0
      document.querySelector('#isolate').click()
      return uploads
    }""") == 1
    assert page.evaluate("() => { uploads = 0; show(i, previousPose); return uploads }") == 0

    # Seed a two-edge drill on this real generated pose, then use the normal
    # answer handler; both visual bins and the coach's miss counter are live.
    assert page.evaluate("""() => {
      uploads = 0
      exercise = {edges: [0, 1], round: 0, picked: new Set(), misses: 0}
      displayRound()
      return uploads
    }""") == 1
    assert page.evaluate("""() => {
      uploads = 0
      answerEdge(-1)
      return [uploads, exercise.misses]
    }""") == [0, 1]
    assert "本轮误选 1" in page.locator("#score").inner_text()
    before_new_targets = page.locator("#model").screenshot()
    assert page.evaluate("""() => {
      uploads = 0
      exercise.edges[0] = 2
      displayRound()
      return uploads
    }""") == 1
    assert page.locator("#model").screenshot() != before_new_targets
    assert page.evaluate("() => { uploads = 0; answerEdge(0); return uploads }") == 1
    assert page.evaluate("() => { uploads = 0; answerEdge(0); return uploads }") == 0
    assert page.evaluate("() => { uploads = 0; cancelPractice(); return uploads }") == 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", type=Path)
    cli.add_argument("--chromium", type=Path,
                     help=f"browser executable; defaults to {BROWSER_ENV} or the platform browser")
    args = cli.parse_args()
    with sync_playwright() as pw:
        if args.chromium:
            browser = pw.chromium.launch(executable_path=str(args.chromium))
        else:
            browser = launch_browser(pw)
        page = browser.new_page()
        test_keyboard(page, args.html)
        test_resident_pose(page)
        browser.close()
    print("Keyboard ownership and resident WebGL pose OK")
