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
        browser.close()
    print("Focused button, range, modal and global frame shortcut OK")
