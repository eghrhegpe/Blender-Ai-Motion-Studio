from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,sys
lesson=Path(sys.argv[1]).resolve().as_uri()
proof=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ['CHROME'],args=['--no-sandbox'])
 for w in (390,1280):
  page=b.new_page(viewport={'width':w,'height':900})
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(lesson)
  page.wait_for_function("document.querySelector('#motion-lab').dataset.geometryStable === 'true'")
  for i in range(5):
   page.locator('#nav button').nth(i).click()
   assert page.locator('#picture img').count()>=1
   assert page.locator('#picture img').evaluate_all('(imgs)=>imgs.every(i=>i.complete&&i.naturalWidth>0)')
  for choice,word in [('96','再想想'),('384','正确')]:
   page.locator('input[name=answer][value="'+choice+'"]').check()
   page.locator('#check').click()
   assert word in page.locator('#feedback').inner_text()
  page.locator('#ml-check').click(); assert page.locator('#ml-result').get_attribute('data-pass')=='false'
  page.locator('#ml-offset').fill('30')
  page.locator('#ml-time').evaluate("e=>{e.value=30;e.dispatchEvent(new Event('input'))}")
  page.locator('#ml-next').click()
  page.locator('#ml-check').click(); assert page.locator('#ml-result').get_attribute('data-pass')=='true'
  st=page.locator('#motion-lab').evaluate('(e)=>e.motionLab.draw()')
  assert st['coplanar'] and st['stable'] and st['t']==78
  measured=json.load(open('motion-evidence.json'))['cases'][1]['records'][78]
  assert max(abs(a-b) for A,B in zip(st['normals'],measured['normal']) for a,b in zip(A,B))<1e-12
  assert max(abs(a-b) for a,b in zip(st['satellite'],measured['satellite0']))<1e-12
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
  assert page.locator('#hero').evaluate('(e)=>e.complete&&e.naturalWidth===960')
  assert page.locator('#final-detail').evaluate('(e)=>e.complete&&e.naturalWidth>0')
  assert not errors,errors
  proof.append({'width':w,'baseStates':5,'basePositive':True,'baseNegative':True,'liveMotionPositive':True,'liveMotionNegative':True,'geometryStable':True,'liveNodeParity':True,'originalImage':True,'noOverflow':True,'errors':errors})
  page.close()
 b.close()
Path('combined-browser-proof.json').write_text(json.dumps(proof,indent=2))
print(proof)
