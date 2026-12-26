"""Run original Jungle Trail source and token-identical comment ablation through its public debug camera/step controls."""
import argparse,base64,hashlib,json,subprocess,time,re
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
P=argparse.ArgumentParser(description=__doc__);P.add_argument('--chrome',required=True);P.add_argument('--mode',choices=('original','stripped','both'),default='both');P.add_argument('--stops',default='.04,.88,.96');P.add_argument('--width',type=int,default=760);P.add_argument('--height',type=int,default=440);P.add_argument('--module',action='store_true');P.add_argument('--bake-cap',type=int,default=0);a=P.parse_args()
needle='89820b205d515dbbc1fc084b532d5d7e289ab5b1'
assert subprocess.check_output(['git','-C',str(ROOT/'original'),'rev-parse','HEAD'],text=True).strip()==needle
assert not subprocess.check_output(['git','-C',str(ROOT/'original'),'status','--porcelain'],text=True).strip()
assert json.loads((ROOT/'node_modules/three/package.json').read_text())['version']=='0.170.0'
out=ROOT/('capture-module' if a.module else ('capture' if not a.bake_cap else f'capture-cap{a.bake_cap}'));out.mkdir(exist_ok=True)
time0=time.monotonic()
def digest(b):return hashlib.sha256(b).hexdigest()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=a.chrome,args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist','--enable-webgl','--disable-dev-shm-usage','--disable-background-timer-throttling','--renderer-process-limit=1'])
 print('browser',b.version,flush=True)
 for mode in ('original','stripped') if a.mode=='both' else (a.mode,):
  ctx=b.new_context(viewport={'width':a.width,'height':a.height},device_scale_factor=1,service_workers='block')
  page=ctx.new_page(); errs=[]; blocked=[]; resolved={}; warnings=[]
  def console(e):
   if e.type=='error': errs.append(e.text); print('console',e.text[:260],flush=True)
   elif e.type=='warning': warnings.append(e.text[:1000])
  page.on('console',console);page.on('pageerror',lambda e:(errs.append(str(e)),print('pageerror',e,flush=True)))
  def route(r):
   u=urlparse(r.request.url)
   if u.netloc=='localhost' and u.path in ('','/'):
    f=ROOT/('module.html' if a.module else 'original/index.html'); mime='text/html'
   elif a.module and u.netloc=='localhost' and u.path=='/module-view.mjs':
    f=ROOT/'module-view.mjs';mime='text/javascript'
   elif u.netloc=='localhost' and re.fullmatch(r'/src/[A-Za-z0-9_./-]+\.js',u.path):
    d=(ROOT/(mode if mode=='stripped' else 'original')).resolve()
    f=(d/u.path[1:]).resolve(); mime='text/javascript'
    if not f.is_relative_to(d):blocked.append(r.request.url);return r.abort()
   elif u.netloc=='cdn.jsdelivr.net' and u.path.startswith('/npm/three@0.170.0/') and u.path.endswith('.js'):
    d=(ROOT/'node_modules/three').resolve(); f=(d/u.path.removeprefix('/npm/three@0.170.0/')).resolve(); mime='text/javascript'
    if not f.is_relative_to(d):blocked.append(r.request.url);return r.abort()
   else:
    blocked.append(r.request.url); return r.abort()
   if not f.is_file():blocked.append(r.request.url);return r.abort()
   raw=f.read_bytes(); resolved[r.request.url]=digest(raw)
   if a.bake_cap and u.path=='/src/gfx/bake.js':
    for sig,default in [(b'export function bakeSurface(renderer, surfGlsl, opts = {}) {',1024),(b'export function bakeImage(renderer, fragBody, opts = {}) {',512)]:
     assert raw.count(sig)==1
     policy=f'\nopts = {{...opts,size:Math.min(opts.size??{default},{a.bake_cap})}};'.encode()
     raw=raw.replace(sig,sig+policy)
   r.fulfill(body=raw,content_type=mime)
  page.route('**/*',route)
  page.add_init_script("""window.audioActivationAttempts=0; for(const k of ['AudioContext','webkitAudioContext','Audio']) if(globalThis[k]) globalThis[k]=class {constructor(){audioActivationAttempts++;throw Error('Audio disabled in visual-only evidence runner')}};""")
  print('loading',mode,flush=True)
  page.goto('http://localhost/?hud=0#manual&tier=low',wait_until='commit',timeout=180000)
  page.wait_for_function('!!window.__game',timeout=240000,polling=400)
  print('booted',mode,time.monotonic()-time0,flush=True)
  page.add_script_tag(content=(ROOT/'probe.js').read_text())
  observations=[]
  for j,s in enumerate(map(float,a.stops.split(','))):
   q=page.evaluate('([s,v]) => trailEvidence.capture(__game,s,v)',[s,j==0])
   for name,k in q.items():
    f=out/f'{mode}-{j}-{name}.png'; f.write_bytes(base64.b64decode(k.pop('png')))
    k['sha256Png']=digest(f.read_bytes());k['file']=f.name
   observations.append({'stop':s,**q})
   print('captured',mode,j,s,q['base']['info']['calls'],q['base']['info']['triangles'],time.monotonic()-time0,flush=True)
   if j==0:
    snap=page.evaluate('trailEvidence.snapshot(__game)')
    (out/f'{mode}-instances.json').write_text(json.dumps(snap,separators=(',',':')))
    print('instance evidence',len(snap['instances']),len(snap['geometries']),len(snap['paired']),flush=True)
  attempted=page.evaluate('window.audioActivationAttempts')
  report={'mode':mode,'sourceCommit':needle,'browser':b.version,'bakeCap':a.bake_cap,'moduleStudy':a.module,'seconds':time.monotonic()-time0,
   'resolvedFiles':resolved,'blockedRequests':blocked,'errors':errs,'warnings':warnings,'audioActivationAttempts':attempted,'frames':observations}
  (out/f'{mode}.json').write_text(json.dumps(report,indent=2))
  assert not errs and not blocked and attempted==0,report
  ctx.close()
 b.close()
