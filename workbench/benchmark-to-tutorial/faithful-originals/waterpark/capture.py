"""Original benchmark source, exact local files, author's camera/animation; no generated scene."""
import base64,hashlib,json,pathlib,time,argparse
from urllib.parse import urlparse,unquote
from playwright.sync_api import sync_playwright
P=argparse.ArgumentParser();P.add_argument('--browser',required=True);P.add_argument('--width',type=int,default=640);P.add_argument('--height',type=int,default=360);P.add_argument('--out',required=True);P.add_argument('--motion-only',action='store_true');P.add_argument('--hero-only',action='store_true');a=P.parse_args()
root=pathlib.Path(__file__).resolve().parent;src=root/'original';out=pathlib.Path(a.out);out.mkdir(exist_ok=False,parents=True)
manifest=json.loads((root/'source-manifest.json').read_text());files={x['path']:x for x in manifest['files']}
for f,x in files.items():
 b=(src/f).read_bytes();assert hashlib.sha256(b).hexdigest()==x['sha256']
start=time.monotonic();observations=[];requests=[];blocked=[];errors=[];warn=[]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=a.browser,headless=True,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage'])
 page=browser.new_page(viewport={'width':a.width,'height':a.height},device_scale_factor=1,service_workers='block')
 page.on('pageerror',lambda e:(errors.append(str(e)),print('ERROR',e,flush=True)));page.on('console',lambda m:warn.append(m.text[:800]) if m.type in ('warning','error') else None)
 page.add_init_script("""window.visualOnlyAudioAttempts=0; for(const k of ['AudioContext','webkitAudioContext','Audio']) if(globalThis[k])globalThis[k]=class{constructor(){visualOnlyAudioAttempts++;throw new Error('visual-only');}}""")
 def route(r):
  u=urlparse(r.request.url);f=unquote(u.path).lstrip('/') or 'index.html'
  if u.netloc!='original.local' or f not in files:blocked.append(r.request.url);r.abort();return
  b=(src/f).read_bytes();requests.append(f);r.fulfill(body=b,content_type={'.html':'text/html','.css':'text/css','.js':'text/javascript','.txt':'text/plain'}[pathlib.Path(f).suffix])
 page.route('**/*',route)
 print('loading',flush=True);page.goto('http://original.local/index.html',wait_until='commit',timeout=180000);page.wait_for_function("!!window.videoExport&&document.querySelector('#views').hidden===false",timeout=180000)
 print('READY',time.monotonic()-start,flush=True)
 # Freeze the author's export clock using actual API; no geometry or rendering edits.
 q=page.evaluate("async()=>await videoExport.begin('tour',{fps:6})");print('TOUR',q,flush=True)
 def frame(name,action):
  t=time.monotonic();r=page.evaluate(action)
  b=base64.b64decode(r.pop('png').split(',')[1]);(out/(name+'.png')).write_bytes(b)
  obs=dict(name=name,sha256=hashlib.sha256(b).hexdigest(),seconds=time.monotonic()-t,**r);observations.append(obs)
  print(name,obs,flush=True)
  (out/'partial.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2))
 # Author's sequence; capture actual camera matrices and original scene state.
 action="""async()=>{await videoExport.frame(%d);return {png:renderer.domElement.toDataURL('image/png'),camera:camera.position.toArray(),matrix:camera.matrixWorld.toArray(),fov:camera.fov,time:clockTime.value,lastPassTriangles:renderer.info.render.triangles,revision:THREE.REVISION}}"""
 if a.motion_only:
  for i in range(12):frame('motion-%02d'%i,action%(150+i))
 elif a.hero_only:
  for n,i in [('tour-opening',0),('tour-rides',26*6)]:frame(n,action%i)
 else:
  for n,i in [('tour-opening',0),('tour-rides',26*6),('tour-resort',62*6)]:frame(n,action%i)
  # Native fixed viewpoints, same original live time, export mode remains true for deterministic control.
  for i in [0,2,7,15]:
   frame('view-%02d'%i,"""()=>{selectView(%d,true);frameScene(20);renderer.getContext().finish();return {png:renderer.domElement.toDataURL('image/png'),camera:camera.position.toArray(),matrix:camera.matrixWorld.toArray(),fov:camera.fov,time:clockTime.value,view:viewpoints[%d][0],lastPassTriangles:renderer.info.render.triangles,revision:THREE.REVISION}}"""%(i,i))
  # Only if actual frame runtime is modest, capture a one-second native sequence. Otherwise stills are the result.
  if max(o['seconds'] for o in observations[:3])<5:
   for i in range(6):frame('motion-%02d'%i,action%(i+24))
 result=dict(source=manifest['commit'],width=a.width,height=a.height,authorVideoExportFrames=q['frames'],authorFps=6,captures=observations,requests=sorted(set(requests)),blocked=blocked,errors=errors,warnings=warn[:20],audioActivationAttempts=page.evaluate('window.visualOnlyAudioAttempts'),browser=browser.version,wallSeconds=time.monotonic()-start)
 (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));assert not errors and result['audioActivationAttempts']==0 and not blocked
 browser.close()
