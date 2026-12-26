from pathlib import Path
from playwright.sync_api import sync_playwright
import sys,os
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ['CHROME'],headless=True,args=['--no-sandbox'])
 for w in [390,1280]:
  page=b.new_page(viewport={'width':w,'height':800}); fails=[];page.on('pageerror',lambda e:fails.append(str(e)));page.goto(Path(sys.argv[1]).resolve().as_uri());assert page.locator('select option').count()==18 and page.locator('nav button').count()==14
  imagecount=0
  page.get_by_text('机位与原始参数',exact=True).click()
  for v in page.locator('option').evaluate_all('(a)=>a.map(o=>o.value)'):
   page.select_option('select',v)
   assert '望向' in page.locator('#details').inner_text()
   if page.locator('#fig').is_visible():
    page.wait_for_function('im.complete && im.naturalWidth>0');imagecount+=1
  for btn in page.locator('nav button').all():btn.click();assert btn.inner_text() in page.locator('#shot').inner_text()
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth') and not fails, fails
  print(w,'px: 18 viewpoints, 14 shots,',imagecount,'decoded images; no overflow/JS errors');page.close()
 b.close()
