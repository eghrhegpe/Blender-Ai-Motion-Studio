# test-suite: manual
"""Playback pacing smoke test on a built lesson: continuous default, optional pause modes, persisted choice."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from toolchain import launch_browser

html = Path(sys.argv[1] if len(sys.argv) > 1 else "build/desk/output/desk/index.html")
with sync_playwright() as pw:
    browser = launch_browser(pw)
    page = browser.new_page(viewport=dict(width=1440, height=830))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(html.resolve().as_uri())
    page.wait_for_function("v.readyState >= 1")

    # The removed edge-click drill controls must not render in the course viewer.
    assert page.locator("#practiceJump").count() == 0
    assert page.locator("#coach").count() == 0
    assert "选边练习" not in page.locator("body").inner_text()
    assert page.locator("#pace option").all_inner_texts() == ["连续播放", "每步暂停", "逐键暂停"]
    assert page.evaluate("pace.selectedIndex") == 0

    # The move list opens as a read-only control-table lookup and closes without changing pace.
    assert page.locator("#movesToggle").count() == 1
    page.click("#movesToggle")
    assert page.locator("#movesDialog").evaluate("d => d.open")
    assert page.locator("#movesDialog .moves-chapter").count() >= 1
    assert page.locator("#movesDialog .move-row").count() == page.locator("aside button").count()
    page.keyboard.press("Escape")
    assert not page.locator("#movesDialog").evaluate("d => d.open")
    assert page.evaluate("pace.selectedIndex") == 0

    # Choosing an opt-in pause rhythm lives in 播放设置 and persists through the shared preference object.
    page.click("#settingsToggle")
    page.select_option("#pace", index=1)
    assert page.evaluate("JSON.parse(localStorage.getItem(PRESENTATION_SPEC.storageKey)).pace") == 1
    page.reload()
    page.wait_for_function("v.readyState >= 1")
    assert page.evaluate("pace.selectedIndex") == 1
    page.click("#settingsToggle")
    page.select_option("#pace", index=0)
    assert page.evaluate("JSON.parse(localStorage.getItem(PRESENTATION_SPEC.storageKey)).pace") == 0

    assert not errors, errors
    print("Continuous default, three pace modes, persisted choice OK")
    browser.close()
