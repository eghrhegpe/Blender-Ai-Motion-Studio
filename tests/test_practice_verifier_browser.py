# test-suite: manual
"""Real browser smoke on a built shelf course, monolithic and/or split.

python tests/test_practice_verifier_browser.py path/to/index.html [split/index.html]
Set MOTION_STUDIO_BROWSER for an alternate Chromium executable.
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from toolchain import browser_launch_options


def check(browser, path, shots):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda req: requests.append(req.url))

    def screenshot(stage):
        if shots:
            page.screenshot(path=shots / f"{path.parent.name}-{stage}.png")

    page.goto(path.resolve().as_uri())
    page.wait_for_function("document.querySelector('#model')?.dataset.frame!==undefined && document.querySelector('video')?.readyState>=1")
    page.locator('button[data-study-mode="practice"]').click()
    page.wait_for_function("document.querySelector('#wbMeta').textContent.startsWith('01 /')")
    page.click("#wbVerifyChapter")
    assert "尚未完成章末" in page.locator("#wbContractState").inner_text()
    if page.locator('#practiceLab').count():
        assert page.locator('#practiceLab').is_hidden()
    screenshot("early")
    page.locator('button[data-study-mode="watch"]').click()
    page.click("#movesToggle")
    btn = page.locator('.move-practice[data-practice="6"]')
    btn.evaluate("e=>e.closest('details').open=true")
    btn.click()
    page.wait_for_function("document.querySelector('#wbMeta').textContent.startsWith('07 /') && document.querySelector('#practicePrompt').textContent.startsWith('第 1 /')")
    chunks = page.evaluate("window.MOTION_LESSON_DATA?.chunks || []")
    for chunk in chunks:
        if not chunk["embedded"] and any(chunk["steps"][0] <= i < chunk["steps"][1] for i in (5, 6)):
            assert any(url.endswith(chunk["file"]) for url in requests), chunk
    page.click("#wbVerifyChapter")
    assert "尚未完成章末" in page.locator("#wbContractState").inner_text()
    for key in ("g", "x", "-", "0", ".", "3", "9", "Enter"):
        page.keyboard.press(key)
    page.wait_for_function("!document.querySelector('#wbLab').hidden && !document.querySelector('video').seeking")
    page.click("#wbVerifyChapter")
    assert "2 项浏览器通过" in page.locator("#wbContractState").inner_text()
    assert "不代表你的 Blender 模型已验收" in page.locator("#wbContractNote").inner_text()
    screenshot("terminal")
    page.locator("#wbLabRange").fill("1.5")
    page.click("#wbVerifyChapter")
    assert "试调对照" in page.locator("#wbContractState").inner_text()
    assert "未经过 Blender 校验" in page.locator("#wbContractNote").inner_text()
    screenshot("trial")
    canvas = page.locator("#model")
    before = canvas.screenshot()
    page.evaluate("document.querySelector('video').dispatchEvent(new Event('seeked'))")
    assert before == canvas.screenshot(), "delayed video callback replaced trial geometry"
    page.evaluate("document.querySelector('video').currentTime=2")
    page.wait_for_function("!document.querySelector('video').seeking && document.documentElement.dataset.studyMode==='watch'")
    assert page.locator("#practiceWorkbench").is_hidden()
    assert not errors, errors
    page.close()
    print(path, "chapter verification and trial playback PASS")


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
