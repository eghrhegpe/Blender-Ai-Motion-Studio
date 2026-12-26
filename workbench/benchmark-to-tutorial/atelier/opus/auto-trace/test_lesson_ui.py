import json,argparse
from pathlib import Path
from playwright.sync_api import sync_playwright
P=argparse.ArgumentParser();P.add_argument('--root',type=Path,required=True);P.add_argument('--browser',type=Path,required=True);a=P.parse_args();root=a.root.resolve();B=a.browser.resolve()
out=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=str(B))
 for name,n in [('globe',13),('studio',29)]:
  for w,h in [(1280,800),(390,844)]:
   page=b.new_page(viewport={'width':w,'height':h});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.route('http**/*',lambda route:route.abort())
   page.goto((root/f'{name}-lesson.html').as_uri());page.wait_for_function('document.querySelector("img").complete')
   assert page.locator('h1').inner_text()=='成品预览'
   assert page.locator('select option').count()==n+1
   page.click('#next');assert '1 /' in page.locator('small').inner_text()
   page.click('#next');assert '2 /' in page.locator('small').inner_text()
   page.select_option('select',str(n-1));assert f'{n} /' in page.locator('small').inner_text()
   assert page.locator('#next').is_disabled()
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),'horizontal overflow'
   page.locator('#hero').click();assert page.locator('h1').inner_text()=='成品预览'
   page.screenshot(path=str(root/f'{name}-{w}.png'),full_page=True)
   assert not errors,errors
   out.append({'lesson':name,'width':w,'chapters':n,'hero':True,'next':True,'select':True,'noOverflow':True,'errors':errors})
   page.close()
 b.close()
(root/'ui-proof.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('PASS',len(out),'desktop/mobile states')
