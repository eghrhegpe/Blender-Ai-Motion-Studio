"""Render pinned original Opus browser entry via author-provided __dev/videoExport.
The browser never reads an external URL or any audio/assets except the allowlisted JS/CSS/HTML.
"""
import argparse,base64,hashlib,json,mimetypes,pathlib,re,time
from urllib.parse import urlparse,unquote
from PIL import Image
from playwright.sync_api import sync_playwright

BASE=pathlib.Path(__file__).resolve().parent
Q=argparse.ArgumentParser(description=__doc__);Q.add_argument('--chrome',required=True);Q.add_argument('--out',type=pathlib.Path,required=True)
Q.add_argument('--teach-detail',action='store_true');Q.add_argument('--size',default='640x360');Q.add_argument('--view',type=int,action='append',default=[]);Q.add_argument('--time',type=float,default=21)
Q.add_argument('--samples',type=int,default=1);Q.add_argument('--lite',action='store_true');Q.add_argument('--tour-count',type=int,default=0)
Q.add_argument('--animate-view',type=int,help='Animate one original VIEWS camera using author __dev.shot at successive times');Q.add_argument('--tour-dev',action='store_true',help='Use the author __dev.stage and __dev.tourFrame entry instead of videoExport for reduced samples');Q.add_argument('--tour-start',type=float,default=0);Q.add_argument('--fps',type=int,default=12);Q.add_argument('--root',type=pathlib.Path,default=BASE/'submission')
a=Q.parse_args();a.out.mkdir(parents=True,exist_ok=False);root=a.root.resolve();W,H=map(int,a.size.lower().split('x'));start=time.monotonic()
sha=lambda b:hashlib.sha256(b).hexdigest()
r={'size':[W,H],'params':{'t':a.time,'samples':a.samples,'lite':a.lite,'tourCount':a.tour_count,'tourDev':a.tour_dev,'tourStart':a.tour_start,'fps':a.fps},'resources':{},'frames':[],'consoleErrors':[],'consoleWarnings':[],'blocked':[]}
def write(): (a.out/'receipt.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
def frame(path,params):
 p=a.out/path
 with Image.open(p) as im:
  assert im.size==(W,H),im.size
  rgb=im.convert('RGB')
  assert min(hi-lo for lo,hi in rgb.getextrema())>8,im.getextrema()
  r['frames'].append(dict(file=p.name,sha256=sha(p.read_bytes()),rgbSha256=sha(rgb.tobytes()),bytes=p.stat().st_size,**params))
  write()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=a.chrome,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist','--disable-dev-shm-usage'])
 r['browser']=b.version
 c=b.new_context(viewport={'width':W,'height':H},device_scale_factor=1,service_workers='block')
 p=c.new_page()
 p.add_init_script("globalThis.audioActivationAttempts=0;for(const n of ['Audio','AudioContext','webkitAudioContext'])if(globalThis[n])globalThis[n]=class{constructor(){audioActivationAttempts++;throw Error('Audio disabled for visual-only capture')}}")
 p.on('pageerror',lambda e:(r['consoleErrors'].append(str(e)),print('PAGEERR',e,flush=True)))
 p.on('console',lambda e: (r['consoleErrors'].append(e.text),print('ERR',e.text[:500],flush=True)) if e.type=='error' else r['consoleWarnings'].append(e.text[:1000]) if e.type=='warning' else None)
 def route(req):
  u=urlparse(req.request.url)
  if u.netloc=='opus.local' and req.request.method=='POST' and re.fullmatch(r'/__shot/[a-zA-Z0-9_-]+\.jpg',u.path):
   data=req.request.post_data_buffer;assert data[:2]==b'\xff\xd8';(a.out/u.path.rsplit('/',1)[-1]).write_bytes(data)
   return req.fulfill(status=200,body='OK')
  if u.netloc=='opus.local' and req.request.method=='GET':
   path=unquote(u.path[1:] or 'index.html');f=(root/path).resolve()
   if f.is_relative_to(root) and f.is_file() and f.suffix in ('.html','.js','.mjs','.css'):
    data=f.read_bytes();r['resources'][path]={'sha256':sha(data),'bytes':len(data)}
    return req.fulfill(body=data,content_type=mimetypes.guess_type(f.name)[0] or 'application/javascript')
  r['blocked'].append(req.request.url);return req.abort()
 p.route('**/*',route)
 try:
  print('loading original',flush=True); p.goto('http://opus.local/?dev'+('&lite' if a.lite else ''),wait_until='commit',timeout=150000)
  p.wait_for_function('!!window.__dev',timeout=150000)
  q=p.evaluate('async()=>{await __dev.ready; const d=__dev,gl=d.pipe.r.getContext(),dbg=gl.getExtension("WEBGL_debug_renderer_info");return {phases:d.log,revision:d.THREE.REVISION,renderer:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),viewNames:d.VIEWS.map(v=>v.name||v.label||v.id||v.title),shotNames:d.SHOTS.map(x=>x.id),meshes:d.ctx.scene.children.length,fx:d.ctx.fx.children.length,animations:d.ctx.anim.length}}')
  r['runtime']=q;write();print('ready',q,round(time.monotonic()-start,3),flush=True)
  for i in a.view:
   name=f'view-{i:02d}'
   q=p.evaluate('async([i,name,o,detail])=>{const d=__dev,v=detail?{...d.VIEWS[i],name:"instructional detail derived from VIEWS14",pos:[-7.2,2.2,-2.9],look:[-8.6,1.39,-4.7],fov:37}:d.VIEWS[i];if(!v)throw Error("view index");return {readback:await d.shot(name,v,o),v,position:d.cam.position.toArray(),rotation:d.cam.quaternion.toArray()}}',[i,name,dict(w=W,h=H,t=a.time,s=a.samples),a.teach_detail])
   frame(name+'.jpg',dict(authorAPI='__dev.shot',viewIndex=i,derivedDetail=a.teach_detail,t=a.time,samples=a.samples,computed=q))
   print('wrote',name,round(time.monotonic()-start,3),q['readback'],flush=True)
  if a.tour_count and a.animate_view is not None:
   r['tour']={'mode':'original static VIEWS camera at successive live times','viewIndex':a.animate_view,'framesRequested':a.tour_count}
   for i in range(a.tour_count):
    n=round(a.tour_start*a.fps)+i; name=f'tour-{i:03d}'
    q=p.evaluate('async([i,name,o])=>{const d=__dev,v=d.VIEWS[i];if(!v)throw Error("view index");return {readback:await d.shot(name,v,o),v,position:d.cam.position.toArray(),rotation:d.cam.quaternion.toArray()}}',[a.animate_view,name,dict(w=W,h=H,t=n/a.fps,s=a.samples)])
    frame(name+'.jpg',dict(authorAPI='__dev.shot',viewIndex=a.animate_view,frameIndex=n,t=n/a.fps,samples=a.samples,computed=q))
    print('wrote',name,round(time.monotonic()-start,3),q['readback'],flush=True)
  elif a.tour_count:
   if a.tour_dev:
    p.evaluate('([w,h])=>{__dev.stage();__dev.pipe.resize(w,h)}',[W,H])
    r['tour']={'mode':'author __dev.stage and __dev.tourFrame','framesRequested':a.tour_count}
   else:
    r['tour']=p.evaluate('fps=>videoExport.begin("tour",{fps})',a.fps)
   write();print('tour started',r['tour'],round(time.monotonic()-start,3),flush=True)
   for i in range(a.tour_count):
    n=round(a.tour_start*a.fps)+i
    shot=p.evaluate('async ({n,t,dev,s})=>{const d=__dev,c=document.querySelector("#view");if(dev)d.tourFrame(t,s);else await videoExport.frame(n);return {png:c.toDataURL("image/png").split(",")[1],position:d.cam.position.toArray(),rotation:d.cam.quaternion.toArray(),fov:d.cam.fov,events:d.log,drawCalls:d.pipe.r.info.render.calls,triangles:d.pipe.r.info.render.triangles}}',{'n':n,'t':n/a.fps,'dev':a.tour_dev,'s':a.samples})
    dest=f'tour-{i:03d}.png';(a.out/dest).write_bytes(base64.b64decode(shot.pop('png')))
    frame(dest,dict(authorAPI='__dev.tourFrame' if a.tour_dev else 'videoExport.frame',frameIndex=n,t=n/a.fps,samples=a.samples if a.tour_dev else 4,computed=shot))
    print('wrote',dest,round(time.monotonic()-start,3),flush=True)
   p.evaluate('dev=>dev?__dev.strike():videoExport.end()',a.tour_dev)
  r['audioActivationAttempts']=p.evaluate('audioActivationAttempts')
  assert r['audioActivationAttempts']==0 and not r['blocked'],(r['audioActivationAttempts'],r['blocked'])
  assert not r['consoleErrors'],r['consoleErrors']
 finally:
  r['elapsedSeconds']=time.monotonic()-start;write();b.close()
