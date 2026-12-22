# test-suite: manual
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
 if len(sys.argv)>2:
  p.add_init_script('Math.random=()=>'+str(float(sys.argv[2])))
 p.goto(html.resolve().as_uri())
 p.click('#transfer')
 f=p.frames[-1]
 p.wait_for_timeout(350)
 assert not errors,errors
 for j in range(4):
  f.wait_for_function('j=>results.length===j&&!exercise.done',arg=j,timeout=3500)
  box=f.locator('#model').bounding_box()
  assert not f.is_visible('#areaHint') and not f.is_visible('#snap')
  coords=f.evaluate("""()=>{
   const [v,e]=geometry[0].trial
   const lo=[0,1,2].map(k=>Math.min(...v.map(a=>a[k]))), hi=lo.map((_,k)=>Math.max(...v.map(a=>a[k])))
   const [a,b]=exercise.view.map(n=>n*Math.PI/180)
   const w=canvas.clientWidth,h=canvas.clientHeight
   const scale=.85*Math.min(w,h)/Math.hypot(...hi.map((x,k)=>x-lo[k]))
   return exercise.edges.map(id=>{
    const [u,t]=e[id]
    const [x,y,z]=v[u].map((x,k)=>(x+v[t][k]-lo[k]-hi[k])/2)
    return [w/2+scale*(x*Math.cos(a)+y*Math.sin(a)),h/2-scale*((y*Math.cos(a)-x*Math.sin(a))*Math.sin(b)+z*Math.cos(b))]
   })
  }""")
  def click(x,y):p.mouse.click(box['x']+x,box['y']+y)
  click(25,25)
  assert f.evaluate('exercise.misses===1')
  for k,pt in enumerate(coords):
   click(*pt)
   assert f.evaluate('exercise.picked.size')==k+1,(f.inner_text('#challenge'),k,pt,errors)
   if k==0:click(*pt)
  assert f.evaluate('exercise.misses===1')
  print(f.evaluate('exercise.q.title'))
 assert f.is_visible('#again')
 f.click('#again')
 assert f.evaluate('results.length===0&&exercise.misses===0')
 p.click('#returnCourse')
 assert not errors,errors
 b.close()
