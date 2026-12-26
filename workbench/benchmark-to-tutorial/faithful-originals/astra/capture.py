"""Mute-only, deny-network evidence runner: executes the nine fixed source blobs unchanged."""
import argparse,hashlib,json,time,sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
R=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--chrome',required=True);p.add_argument('--width',type=int,default=960);p.add_argument('--height',type=int,default=540);p.add_argument('--out',type=Path,default=R/'capture');p.add_argument('--stills',action='store_true');p.add_argument('--clip',action='store_true');p.add_argument('--clip-start',type=float,default=71.5);p.add_argument('--clip-seconds',type=float,default=4.0);p.add_argument('--fps',type=int,default=12);a=p.parse_args()
a.out.mkdir(exist_ok=False,parents=True)
def sha(b):return hashlib.sha256(b).hexdigest()
source=json.loads((R/'source-manifest.json').read_text()); files={}
for x in source['files']:
 raw=(R/'original'/x['file']).read_bytes();assert len(raw)==x['bytes'] and sha(raw)==x['sha256'];files[x['file']]=raw
start=time.monotonic();events=[];reqs=[];blocked=[];errors=[]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=a.chrome,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist','--mute-audio'])
 c=b.new_context(viewport={'width':a.width,'height':a.height},device_scale_factor=1,service_workers='block')
 pg=c.new_page();pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('console',lambda e:errors.append(e.text) if e.type=='error' else None)
 def route(r):
  u=urlparse(r.request.url); p=u.path.lstrip('/') or source['entry']
  if u.netloc!='astra.local' or p not in files:
   blocked.append(r.request.url);r.abort();return
  reqs.append(p);r.fulfill(body=files[p],content_type='text/html' if p.endswith('.html') else 'application/javascript')
 pg.route('**/*',route)
 pg.add_init_script("""window.audioConstructions=0; window.__authoredAnimationQueue=[]; window.requestAnimationFrame=(f)=>__authoredAnimationQueue.push(f);
 for(const n of ['AudioContext','webkitAudioContext','Audio']) if(window[n]) window[n]=class { constructor(){audioConstructions++;throw Error('Audio disabled for silent capture')} };""")
 pg.goto('http://astra.local/index.html',wait_until='domcontentloaded',timeout=220000)
 pg.wait_for_function("window.videoExport?.runs.includes('tour') && document.querySelectorAll('#menu button').length===20",timeout=200000)
 print('Loaded',round(time.monotonic()-start,2),flush=True)
 vw=pg.locator('#menu button').all_text_contents()
 meta=pg.evaluate("""()=>{let gl=renderer.getContext(),d=gl.getExtension('WEBGL_debug_renderer_info');return {three:T.REVISION,version:gl.getParameter(gl.VERSION),device:d?gl.getParameter(d.UNMASKED_RENDERER_WEBGL):null,drawingSize:[gl.drawingBufferWidth,gl.drawingBufferHeight],nativeViewNames:views.map(v=>v[0]),tourSeconds,tourCues:shots.map(q=>[q.start,q.end])}}""")
 def snap(label,where,extra={}):
  stats=pg.evaluate("""()=>({camera:camera.position.toArray(),target:target.toArray(),fov:camera.fov,sceneMeshNodes:(()=>{let k=0;scene.traverse(n=>{if(n.isMesh)k++});return k})(),render:renderer.info.render})""")
  raw=pg.screenshot(path=str(where),timeout=150000)
  events.append({'label':label,'file':str(where.relative_to(a.out)),'sha256':sha(raw),'bytes':len(raw),**stats,**extra})
  print(label,round(time.monotonic()-start,2),flush=True)
 if a.stills:
  # Native view menu/button action via JS dispatch is nontrusted and cannot initialize audio.
  for i in (0,11,12,2,9):
   pg.evaluate("""(i)=>{if(i)document.querySelectorAll('#menu button')[i].click();const now=(tween?tween.start+1020:t0);__authoredAnimationQueue.shift()(now);renderer.getContext().finish();}""",i)
   assert pg.locator('#name').inner_text()==meta['nativeViewNames'][i]
   snap(f'native-view-{i+1}',a.out/f'view-{i+1:02d}.png',{'viewId':i+1,'name':meta['nativeViewNames'][i]})
 opts=pg.evaluate("(fps)=>videoExport.begin('tour',{fps})",a.fps)
 for sec in ([0,23.75,38.0,55.0,74.6,89.0] if a.stills else []):
  idx=round(sec*a.fps);pg.evaluate('(i)=>videoExport.frame(i)',idx)
  snap(f'native-tour-{idx}',a.out/f'tour-{idx:04d}.png',{'index':idx,'seconds':idx/a.fps})
 if a.clip:
  d=a.out/'frames';d.mkdir()
  n=round(a.clip_seconds*a.fps)
  for i in range(n):
   idx=round(a.clip_start*a.fps)+i; assert idx<opts['frames']
   pg.evaluate('(i)=>videoExport.frame(i)',idx)
   # Capture stacked original scene/backdrop/grain canvases, not a substitute renderer.
   raw=pg.screenshot(path=str(d/f'{i:04d}.png'),timeout=150000)
   events.append({'label':'clip-frame','file':f'frames/{i:04d}.png','sha256':sha(raw),'bytes':len(raw),'index':idx,'seconds':idx/a.fps})
   if i%8==0:print('clip',i,'/',n,round(time.monotonic()-start,2),flush=True)
 pg.evaluate('videoExport.end()')
 report={**meta,'viewport':[a.width,a.height],'fps':a.fps,'tourFrames':opts['frames'],'browser':b.version,'events':events,'requests':reqs,'blocked':blocked,'errors':errors,'rafPolicy':'Queue viewer RAF by harness; call original loop at prescribed endpoint for menu stills; original videoExport handles all animation clip frames.', 'audioConstructions':pg.evaluate('audioConstructions'),'seconds':time.monotonic()-start}
 (a.out/'receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 assert set(reqs)==set(files) and not blocked and not errors and not report['audioConstructions'],report
 b.close()
