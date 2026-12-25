# test-suite: manual
"""Real-browser check for the 方法选型 section on a built course page.

python tests/test_method_selection_browser.py build/site-cards/courses/tshirt-d/index.html
Set MOTION_STUDIO_BROWSER for an alternate Chromium executable.

Why this is a browser test instead of assertions on site.css: the contracts that
matter are things a reader sees — the 代码入口 link jumps to the table, the table
fits a phone without sideways scrolling, and the cells stay readable once the
narrow layout turns each row into "列名：值". Asserting on CSS source text instead
pinned declarations that nobody can see, and blocked harmless refactors.
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from toolchain import browser_launch_options

WIDE = {"width": 1440, "height": 900}
PHONE = {"width": 375, "height": 780}


def check(browser, path, shots):
    errors = []
    page = browser.new_page(viewport=WIDE)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(path.resolve().as_uri())

    callout = page.locator('a[href="#method-selection"]').first
    assert callout.is_visible(), "方法选型入口在宽屏不可见"
    callout.click()
    page.wait_for_function("location.hash === '#method-selection'")
    heading = page.locator("#method-selection-title")
    assert heading.is_visible(), "点入口后没落到方法选型一节"
    assert heading.text_content().strip().startswith("方法选型")
    if shots:
        page.screenshot(path=shots / "method-wide.png", full_page=True)

    # Wide layout: numbers sit in the table, one row per method, readable size.
    rows = page.locator("#method-selection tbody tr")
    assert rows.count() == 4, rows.count()
    size = page.evaluate(
        "getComputedStyle(document.querySelector('#method-selection tbody td')).fontSize")
    assert float(size.rstrip("px")) >= 12, size
    page.close()

    page = browser.new_page(viewport=PHONE)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(path.resolve().as_uri())
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 1, f"手机上横向溢出 {overflow}px"
    # Narrow layout stacks each cell as "列名：值"; the label comes from ::before, so
    # read it back through the computed content instead of guessing at CSS text.
    first = page.locator("#method-selection tbody td").first
    label = page.evaluate(
        "el => getComputedStyle(el, '::before').content", first.element_handle())
    assert "仓库对照" in label, label
    assert first.is_visible() and first.bounding_box()["height"] > 0
    if shots:
        page.screenshot(path=shots / "method-phone.png", full_page=True)
    page.close()

    assert not errors, errors
    print(path, "方法选型 宽屏/手机 smoke PASS")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", nargs="+", type=Path)
    cli.add_argument("--chromium", help="Chromium executable or channel")
    cli.add_argument("--screenshots", type=Path)
    opt = cli.parse_args()
    if opt.screenshots:
        opt.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**browser_launch_options(opt.chromium))
        for path in opt.html:
            check(browser, path, opt.screenshots)
        browser.close()