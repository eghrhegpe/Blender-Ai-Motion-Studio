from pathlib import Path
from playwright.sync_api import sync_playwright
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from toolchain import launch_browser
html=Path(sys.argv[1] if len(sys.argv)>1 else 'build/desk/output/desk/index.html')
with sync_playwright() as pw:
 b=launch_browser(pw)
 p=b.new_page(viewport=dict(width=1440,height=830))
 errors=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 p.goto(html.resolve().as_uri())
 for n in [23,60]:
  p.click('#practiceJump')
  p.wait_for_function('n=>i===n&&exercise&&v.paused&&!v.seeking',arg=n,timeout=5000)
  stage=p.locator('.stage')
  box=stage.bounding_box()
  def click(x,y):p.mouse.click(box['x']+x,box['y']+y)
  for r in range(3):
   p.wait_for_function('r=>exercise?.round===r',arg=r)
   assert p.is_visible('#coach')
   assert p.is_visible('#areaHint')==(r==1)
   assert p.evaluate('exercise.misses===0')
   assert p.evaluate('displayed===exercise.frame&&exercise.picked.size===0')
   click(330,190)
   assert '未命中' in p.inner_text('#help')
   points=[(334,150),(182,190),(330,225),(485,190)] if n==23 else [(310,150),(200,220),(360,224),(466,155)]
   p.mouse.move(box['x']+points[0][0],box['y']+points[0][1])
   assert p.is_visible('#snap')==(r==0)
   assert p.evaluate('exercise.misses===1')
   click(*points[0])
   click(*points[0])
   assert '已选' in p.inner_text('#help'),p.inner_text('#help')
   p.mouse.down()
   p.mouse.move(box['x']+260,box['y']+200,steps=5)
   p.mouse.up()
   assert p.evaluate('exercise.picked.size===1')
   p.click('#home')
   for k,point in enumerate(points[1:],2):
    click(*point)
    assert p.evaluate('exercise.picked.size')==k,p.inner_text('#help')
   assert '全部选对' in p.inner_text('#help')
  p.wait_for_function('n=>!exercise&&!v.paused&&i===n+1',arg=n,timeout=4000)
  assert p.is_hidden('#coach')
 p.evaluate('go(23)')
 p.wait_for_function('exercise && !v.seeking')
 assert p.evaluate('exercise.picked.size===0')
 p.select_option('#pace',index=0)
 assert p.evaluate('!exercise')
 assert not errors,errors
 print('Both edge exercises, drag, retry, resume and mode switch OK')
