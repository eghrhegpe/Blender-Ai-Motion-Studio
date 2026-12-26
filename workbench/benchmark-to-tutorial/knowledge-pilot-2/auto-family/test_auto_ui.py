"""Offline user entry: all automatically selected views and evidence tables."""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright
P=argparse.ArgumentParser(description=__doc__)
P.add_argument('--browser',type=Path,required=True)
P.add_argument('--html',type=Path,default=Path('opus-auto-family.html'))
P.add_argument('--out',type=Path,default=Path('auto-screens'))
a=P.parse_args();a.out.mkdir(exist_ok=True)
report=[]
with sync_playwright() as p:
    br=p.chromium.launch(executable_path=str(a.browser))
    for width in (1280,390):
        page=br.new_page(viewport={'width':width,'height':1000},service_workers='block')
        err=[];requests=[]
        page.on('pageerror',lambda e:err.append(str(e)))
        page.on('request',lambda r:requests.append(r.url) if r.url.startswith('http') else None)
        page.goto(a.html.resolve().as_uri(),wait_until='load')
        buttons=page.locator('button.tab')
        buttons.first.wait_for()
        expected=[4,4,48,36,6,4,11,3]
        assert buttons.count()==len(expected)
        for i,n in enumerate(expected):
            buttons.nth(i).click()
            page.wait_for_function("['#detail','#assembly','#context'].every(s=>{let x=document.querySelector(s);return x.complete&&x.naturalWidth===850})")
            assert page.locator('#table tbody tr').count()==n
            assert page.locator('#dims line').count()>=2
            assert page.evaluate('document.documentElement.scrollWidth===innerWidth')
            if i in (0,6):
                assert page.locator('#variant option').count()>1
                first=page.locator('#detail').get_attribute('src')
                page.locator('#variant').focus()
                page.keyboard.press('ArrowDown')
                assert page.locator('#detail').get_attribute('src')!=first
                page.wait_for_function("document.querySelector('#detail').complete")
                page.screenshot(path=str(a.out/f'chapter-{i+1}-{width}.png'))
                page.locator('#params summary').click()
                assert '\u89d2\u901f\u5ea6' not in page.locator('#table').inner_text()
                page.locator('#params summary').click()
        assert not err and not requests
        report.append(dict(width=width,chapterRows=expected,noOverflow=True,externalRequests=requests,pageErrors=err))
        page.close()
    br.close()
(a.out/'ui-proof.json').write_text(json.dumps(report,indent=2))
print(report)
