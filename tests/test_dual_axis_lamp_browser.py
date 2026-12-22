# test-suite: manual
"""Optional real-browser playback proof for a built dual-axis-lamp lesson."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from toolchain import browser_launch_options


def check(html, browser_name, screenshots=None):
    offline=json.loads(html.with_name('lesson.ir.json').read_text(encoding='utf-8'))
    wanted=[]
    for i in (23,24,28):
        rows=[row for row in offline['track'] if row[1]==i and row[3] is not None]
        assert len(rows)>=5, (i,len(rows))
        wanted.extend(rows[k] for k in (len(rows)//4,len(rows)//2,3*len(rows)//4))
    errors=[]
    hashes={}
    if screenshots:screenshots.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(**browser_launch_options(browser_name),
                                  args=['--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        try:
            page=browser.new_page(viewport={'width':1440,'height':900},reduced_motion='reduce')
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.goto(html.resolve().as_uri())
            page.wait_for_function('initialized && gl && v.readyState >= 1')
            assert '0, 0, 0.33' in page.locator('footer').inner_text()
            page.evaluate("""() => {
              const load=viewport.load;
              viewport.load=(n,pose)=>{window.lastConsumed={n,pose};return load(n,pose)}
            }""")
            for row in wanted:
                f,step,*_=row
                page.evaluate('f => {v.pause(); v.currentTime=(f+.25)/fps}',f)
                page.wait_for_function('f => !v.seeking && displayed===f && lastConsumed?.pose?.[0]===f',arg=f)
                actual=page.evaluate('() => lastConsumed')
                assert actual=={'n':step,'pose':row}, (step,f)
                assert page.evaluate('() => gl.getError()===gl.NO_ERROR')
                assert page.locator('#model').get_attribute('data-frame')==str(f)
                data=page.locator('#model').screenshot()
                hashes.setdefault(step,set()).add(hashlib.sha256(data).hexdigest())
                if screenshots:(screenshots/f'step-{step+1}-frame-{f}.png').write_bytes(data)
            assert all(len(h)==3 for h in hashes.values()),hashes
            assert not errors,errors
            print(f'Browser: {len(wanted)} real video seeks loaded exact serialized poses; distinct rendered canvases, no page/WebGL errors')
        finally:
            browser.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('html',type=Path)
    ap.add_argument('--browser')
    ap.add_argument('--screenshots',type=Path)
    args=ap.parse_args()
    check(args.html,args.browser,args.screenshots)
