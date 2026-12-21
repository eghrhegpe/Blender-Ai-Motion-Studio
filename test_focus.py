"""Offline desk viewer regression. Pass a release index.html or use build/desk."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

html = Path(sys.argv[1] if len(sys.argv)>1 else 'build/desk/output/desk/index.html')
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')
    page = browser.new_page(viewport=dict(width=1440, height=830))
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(html.resolve().as_uri())
    page.wait_for_function('initialized && gl && v.readyState >= 1')

    def seek(f):
        page.evaluate('f=>{v.pause();v.currentTime=(f+.25)/fps}', f)
        page.wait_for_function('f=>!v.seeking && displayed===f', arg=f)

    def picture():
        assert page.evaluate('gl.getError()===0')
        return page.locator('#model').screenshot()

    for step in [24, 61]:
        seek(page.evaluate('n=>ir.steps[n-1].start+5', step))
        assert page.evaluate("canvas.dataset.focus==='目标轮廓' && ir.steps[i].focus.edges.length===4")
    seek(10575)
    assert page.evaluate("canvas.dataset.focus==='倒角细节'")
    initial = picture()
    page.click('#focusMode')
    assert picture() != initial
    page.click('#focusMode')
    assert picture() == initial
    page.click('#isolate')
    assert picture() != initial
    page.click('#isolate')
    page.locator('#model').hover()
    page.mouse.down()
    page.mouse.move(1150, 260, steps=5)
    page.mouse.up()
    rotated = picture()
    assert rotated != initial
    page.click('#forwardFrame')
    page.wait_for_function('!v.seeking && displayed===10576')
    assert picture() != rotated
    page.click('#backFrame')
    page.wait_for_function('!v.seeking && displayed===10575')
    assert picture() == rotated
    page.click('#home')
    assert picture() == initial
    assert not errors, errors
    browser.close()
    print('Desk focus, isolation, rotation, reset and frame roundtrip OK')
