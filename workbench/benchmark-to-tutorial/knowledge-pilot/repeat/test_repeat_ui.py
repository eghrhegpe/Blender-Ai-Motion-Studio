"""Open the actual file:// deliverable in the pinned Chromium."""
import argparse,json
from pathlib import Path
from playwright.sync_api import sync_playwright
P=argparse.ArgumentParser(description=__doc__)
P.add_argument('--browser',type=Path,required=True)
P.add_argument('--html',type=Path,default=Path('opus-repeat.html'))
P.add_argument('--out',type=Path,default=Path('screens'))
a=P.parse_args();a.out.mkdir(exist_ok=True)
receipt=[]
with sync_playwright() as w:
 browser=w.chromium.launch(executable_path=str(a.browser))
 for width in (1280,390):
  p=browser.new_page(viewport={'width':width,'height':1000},service_workers='block')
  errors=[];remote=[]
  p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda rq:remote.append(rq.url) if rq.url.startswith('http') else None)
  p.goto(a.html.resolve().as_uri(),wait_until='load')
  def images_ready():
   p.wait_for_function("['#detail','#assembly','#context'].every(s=>{const i=document.querySelector(s);return i.complete&&i.naturalWidth===850})")
  p.locator('button.tab').first.wait_for();assert p.locator('button.tab').count()==3
  images_ready()
  p.screenshot(path=a.out/f'globe-{width}.png',full_page=width!=1280)
  src=p.locator('#detail').get_attribute('src');p.locator('#variant').focus();p.keyboard.press('ArrowDown');images_ready()
  assert p.locator('#detail').get_attribute('src')!=src and p.locator('#dims line').count()==3
  p.locator('#params summary').click();assert p.locator('#table tbody tr').count()==4
  assert '11.25' in p.locator('#table tbody tr').first.inner_text()
  p.locator('#params summary').click()
  p.locator('button.tab').nth(1).click(); images_ready(); assert p.locator('#table tbody tr').count()==36
  p.locator('button.tab').nth(2).click();images_ready();assert p.locator('#table tbody tr').count()==32
  p.locator('#variant').focus();p.keyboard.press('ArrowDown');images_ready()
  p.screenshot(path=a.out/f'tatami-{width}.png',full_page=width!=1280)
  assert p.evaluate('document.documentElement.scrollWidth===innerWidth')
  p.locator('#scene summary').click();images_ready()
  assert not errors and not remote,(errors,remote)
  receipt.append({'width':width,'stateTabs':3,'keyboard_select':True,'imageDecoded':True,'params':[4,36,32],'externalRequests':remote,'errors':errors,'noOverflow':True})
  p.close()
 browser.close()
(a.out/'ui-proof.json').write_text(json.dumps(receipt,indent=2))
print('PASS',receipt)
