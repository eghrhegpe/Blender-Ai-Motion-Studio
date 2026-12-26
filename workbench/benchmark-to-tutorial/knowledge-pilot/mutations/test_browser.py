"""Use BROWSER=/path/to/chromium python test_browser.py after npm run build."""
import os,json,base64,time
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
path=os.environ.get('BROWSER','/tmp/opus-shared/runtime/opt/arachne/resources/runtime/browser/chrome-headless-shell')
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=path,args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage'])
 page=b.new_page(viewport={'width':1050,'height':750}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto((root/'panel-history.html').as_uri());page.wait_for_function('window.probe !== undefined');start=time.perf_counter();rows=[];imgs=[];prev=None
 for i in range(7):
  im=[]
  for native in [True,False]:
   data=page.evaluate('([i,live])=>window.probe.draw(i,live)',[i,native]);raw=base64.b64decode(data.split(',')[1]);im.append(np.array(Image.open(BytesIO(raw)).convert('RGB')))
  assert np.array_equal(im[0],im[1]),i
  diff=int(np.any(im[1]!=prev,axis=2).sum()) if prev is not None else None
  assert diff is None or diff>0,(i,diff)
  imgs.append(Image.fromarray(im[1]));rows.append({'state':i,'pixelMismatchNativeVsReplay':0,'pixelsChangedFromPrevious':diff});prev=im[1]
 page.evaluate('probe.go(1)');page.locator('#compare').click();assert page.locator('#mode').text_content()=='上一步状态';page.locator('#compare').click();page.locator('#next').click();assert '抬起一角'==page.locator('#title').text_content()
 page.locator('#jump').select_option('3');page.locator('#angle').fill('50');page.screenshot(path=str(root/'desktop.png'));page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(root/'mobile.png'))
 thumb=Image.new('RGB',(800,2*210),(14,32,38))
 for k,i in enumerate([0,1,2,3,4,5,6]):
  c=ImageOps.contain(imgs[i],(197,170));x=(k%4)*200;y=(k//4)*210;thumb.paste(c,(x,y+25));ImageDraw.Draw(thumb).text((x+8,y+5),str(i+1),fill='white')
 thumb.save(root/'comparison.jpg',quality=90)
 assert not errors,errors
 (root/'browser-check.json').write_text(json.dumps({'browser':b.version,'viewportDesktop':[1050,750],'viewportMobile':[390,844],'controls':'compare, next, chapter select, orbit','errors':errors,'elapsedSec':time.perf_counter()-start,'states':rows,'frameSize':list(imgs[0].size)},indent=2));print((root/'browser-check.json').read_text());b.close()
