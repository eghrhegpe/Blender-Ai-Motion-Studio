from playwright.sync_api import sync_playwright
from pathlib import Path
import json
base=Path(__file__).parent
chrome='/tmp/opus-browser/runtime/opt/arachne/resources/runtime/browser/chrome-headless-shell'
proof=[]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=chrome,args=['--no-sandbox'])
 for width in (390,1280):
  page=b.new_page(viewport={'width':width,'height':900}); errors=[]
  page.on('pageerror',lambda e: errors.append(str(e)))
  page.goto((base/'opus-original-base-lesson.html').as_uri()); page.wait_for_selector('#hero')
  assert page.locator('#tris').inner_text()=='96'
  for i,t in enumerate([96,992,3552,4704,384]):
   page.locator('#nav button').nth(i).click()
   assert page.locator('#tris').inner_text()==str(t)
   assert page.locator('#nav button').nth(i).get_attribute('aria-current')=='true'
  page.locator('#nav button').nth(0).click()
  page.locator('input[value="384"]').check();page.locator('#check').click()
  assert '正确！' in page.locator('#feedback').inner_text()
  assert page.locator('#picture img').count()==2
  assert ']], 32);' in page.locator('#code').inner_text()
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  assert not errors
  page.screenshot(path=str(base/f'evidence/page-{width}.png'),full_page=True)
  proof.append({'width':width,'stages':5,'practiceCorrect':True,'overflow':False,'consoleErrors':errors})
  page.close()
 b.close()
(base/'evidence/ui-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
