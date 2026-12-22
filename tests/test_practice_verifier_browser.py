# test-suite: manual
"""Real browser smoke on a built shelf course (monolithic and/or split).

python tests/test_practice_verifier_browser.py path/to/index.html [split/index.html]
Set MOTION_STUDIO_BROWSER for an alternate Chromium executable.

R8: practice keeps one visible parameter trial (R7 #practiceLab), while the
upstream #wbLab is disabled; #jump, lab seek and workbench prev stay in sync.
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from toolchain import browser_launch_options


def check(browser, path, shots):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def screenshot(stage):
        if shots:
            page.screenshot(path=shots / f"{path.parent.name}-{stage}.png")

    page.goto(path.resolve().as_uri())
    page.wait_for_function("document.querySelector('#model')?.dataset.frame!==undefined && document.querySelector('video')?.readyState>=1")
    page.locator('button[data-study-mode="practice"]').click()
    page.wait_for_function("document.querySelector('#wbMeta').textContent.startsWith('01 /')")
    assert page.locator('#practiceLab').is_visible()
    assert page.locator('#wbLab').is_hidden()
    screenshot("practice")

    total = 38 if "chair" in path.as_posix().lower() else 35
    def at(step):
        token = f"{step:02d} /"
        return (
            f"document.querySelector('#progress').textContent.startsWith('{token}')"
            f" && document.querySelector('#wbMeta').textContent.startsWith('{token}')"
            f" && document.querySelector('#labCrumb').textContent.includes('{step}/{total}')"
        )
    # #jump drives #progress, workbench and lab from the same player step.
    page.select_option("#jump", "1")
    page.wait_for_function(at(2))
    # The lab chapter/arrow navigation is hidden in practice (workbench owns it),
    # but its DOM/programmatic path must still land on the same state.
    page.evaluate("window.practiceLab.seek(3)")
    page.wait_for_function(at(4))
    page.evaluate("document.querySelector('#labNextStep').click()")
    page.wait_for_function(at(5))
    page.evaluate("document.querySelector('#labPrevStep').click()")
    page.wait_for_function(at(4))
    page.click("#practicePrev")
    page.wait_for_function(at(3))
    page.select_option("#jump", "1")
    page.wait_for_function(at(2))
    page.evaluate("document.activeElement?.blur?.()")
    is_chair = "chair" in path.as_posix().lower()
    keys = ("s", "z", "0", ".", "1", "Enter") if is_chair else ("s", "0", ".", "5", "5", "Enter")
    authored = "0.1" if is_chair else "0.55"
    for key in keys:
        page.keyboard.press(key)
    page.wait_for_function(
        "document.querySelector('#practiceFeedback').textContent.includes('正确')"
        " && document.querySelector('#labTrialState').textContent==='可试算'"
        " && !document.querySelector('video').seeking"
    )
    assert page.locator('#wbLab').is_hidden()
    assert page.locator('#labTrialRange').is_visible()
    assert page.locator('#labTrialRange').input_value() == authored
    page.locator("#labTrialRange").fill("2")
    page.wait_for_function("document.querySelector('#labTrialNum').value==='2'")
    screenshot("trial")
    page.click("#labTrialReset")
    page.wait_for_function(f"document.querySelector('#labTrialNum').value==='{authored}'")
    page.locator('button[data-study-mode="watch"]').click()
    page.wait_for_function("document.querySelector('#practiceWorkbench').hidden")
    assert page.locator('#practiceLab').is_visible()
    assert page.locator('#labTrialRange').input_value() == authored
    assert not errors, errors
    page.close()
    print(path, "R8 single-trial/step-sync smoke PASS")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", nargs="+", type=Path)
    cli.add_argument("--chromium", help="Chromium executable or channel")
    cli.add_argument("--screenshots", type=Path)
    opt = cli.parse_args()
    if opt.screenshots:
        opt.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**browser_launch_options(opt.chromium),
                                     args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"])
        for path in opt.html:
            check(browser, path, opt.screenshots)
        browser.close()