import json,os
from pathlib import Path
from playwright.sync_api import sync_playwright
P=Path(__file__).resolve().parent
browser=os.environ.get('CHROME','/tmp/opus-shared/runtime/opt/arachne/resources/runtime/browser/chrome-headless-shell')
results=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=browser,headless=True,args=['--no-sandbox'])
 for w,h in [(1280,920),(390,844),(320,740)]:
  page=b.new_page(viewport={'width':w,'height':h})
  errors=[];requests=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.on('request',lambda r:requests.append(r.url))
  page.goto((P/'three-extrusion-cross-author.html').as_uri())
  assert page.locator('h1').inner_text()=='成品预览'
  assert page.locator('img').evaluate('(img)=>img.complete && img.naturalWidth')==960
  page.locator('#next').click();assert page.locator('h1').inner_text()=='闭合路径扫掠'
  assert page.locator('svg circle').count()==3 and 'CatmullRomCurve3' in page.locator('pre').first.text_content()
  page.locator('select').select_option('1');assert page.locator('h1').inner_text()=='开放路径扫掠'
  assert page.locator('svg circle').count()==10 and 'for ( let i =' in page.locator('article pre').first.text_content()
  page.locator('#ablate').uncheck();assert '//\n' in page.locator('#all-code pre').text_content();assert page.locator('h1').inner_text()=='开放路径扫掠'
  page.locator('#ablate').check();assert '//\n' not in page.locator('#all-code pre').text_content()
  page.locator('#focus').click();assert '局部特写' in page.locator('.mark').inner_text()
  page.screenshot(path=str(P/'capture'/f'lesson-{w}.png'),full_page=True)
  page.locator('#next').click();assert '倒角' in page.locator('h1').inner_text()
  page.locator('#variant').click();assert '24 → 36' in page.locator('b').inner_text()
  page.locator('#focus').click();assert '24 → 36' not in page.locator('b').inner_text()
  assert page.evaluate('document.documentElement.scrollWidth===innerWidth')
  assert not errors and requests==[(P/'three-extrusion-cross-author.html').as_uri()],(errors,requests)
  results.append({'viewport':[w,h],'engine':'Chromium','checks':'file://; hero/chapters; actual profile; source; focus; depth comparison; no overflow; zero network/runtime errors'})
  page.close()
 b.close()
(P/'capture'/'ui-results.json').write_text(json.dumps(results,indent=2)+'\n')
print(results)
