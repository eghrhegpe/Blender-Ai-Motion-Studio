from playwright.sync_api import sync_playwright
import argparse,json
from pathlib import Path
P=argparse.ArgumentParser();P.add_argument('--chrome',required=True);P.add_argument('--file',type=Path,default=Path('jungle-trail-lesson.html'));a=P.parse_args()
rs=[]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=a.chrome)
 for width in (320,390,1280):
  p=b.new_page(viewport={'width':width,'height':900})
  errs=[];requests=[]
  p.on('pageerror',lambda e:errs.append(str(e)));p.on('request',lambda r:requests.append(r.url) if r.url.startswith('http') else None)
  p.goto(a.file.resolve().as_uri());p.wait_for_function("document.querySelector('#content img')?.naturalWidth>0")
  p.locator('[data-view=instance]').click();assert p.locator('tbody tr').count()>=2
  p.locator('[data-view=wind]').click();p.wait_for_function("[...document.querySelectorAll('#content img')].every(i=>i.complete && i.naturalWidth>0)")
  assert p.locator('#content img').count()==2
  assert p.evaluate('document.documentElement.scrollWidth===innerWidth') and not errs and not requests
  p.screenshot(path=str(a.file.parent/f'jungle-lesson-{width}.png'),full_page=True)
  rs.append(dict(width=width,entry='file:',structureRows=True,twoShaderFrames=True,noOverflow=True,externalRequests=requests,pageErrors=errs));p.close()
 b.close()
(a.file.parent/'lesson-ui.json').write_text(json.dumps(rs,indent=2))
print(rs)
