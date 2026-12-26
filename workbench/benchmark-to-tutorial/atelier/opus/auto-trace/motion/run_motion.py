"""Run original fixed local capture.js with read-only observation and two executed controls."""
import argparse,base64,hashlib,json,re,sys,math
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw,ImageFont
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--browser',type=Path,default=Path('/usr/bin/chromium'));a=p.parse_args()
here=Path(__file__).resolve().parent;root=a.source.resolve();out=a.out.resolve()
out.mkdir(parents=True,exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(root/'src/scene/starglobe.js').read_bytes()
assert sha(raw)=='c929e445562d2fad00023365c6e756d672124b16b01f91520f0bdae0a0c64997'
cap=(here/'capture-original.js').read_bytes()
assert sha(cap)=='7c49ace84948c5de7ab9bed12fc7efb0e41debf14ee62ed44e0f3b29d74578d2'
# Preserve the exact published marker injection and capture course stages.
lines=raw.decode().splitlines();labels={i:s[4:].strip(' —') for i,s in enumerate(lines,1) if 15<=i<=45 and s.startswith('  //')};labels[61]='周边仪器'
starts=list(labels);probe=lines.copy()
for start,end in zip(starts,starts[1:]+[63]):probe[end-2]+=f'\n  ctx.mark({start});'
probe='\n'.join(probe)
code=cap.decode();observer=(here/'motion-observer.js').read_text()
assert code.count('const frames = [];')==1
code=code.replace('const frames = [];','const frames = [];\n'+observer)
needle='  renderer.render(scene,cam);'
assert code.count(needle)==1
code=code.replace(needle,needle+'\n  if(stage===stages.at(-1)) observeMotion(time,"actual",line);')
needle='window.framesOut = frames;'
assert code.count(needle)==1
code=code.replace(needle,'''// Negative 1: execute original updates then make all four ring transforms static.
for(const time of [9,21,69]){
 for(const update of ctx.anim)update(time,{shade:()=>0});
 for(const m of ringMeshes)m.quaternion.identity();
 observeMotion(time,"static-rings-negative",stages.at(-1).line);
}
// Negative 2: execute original animation with the wrong, +1-second phase offset.
for(const time of [9,21,69]){
 for(const update of ctx.anim)update(time,{shade:()=>0,alignOffset:22});
 observeMotion(time,"wrong-phase-negative",stages.at(-1).line);
}
window.motionOut=measurements;
window.framesOut = frames;''')
(out/'capture-observed.js').write_text(code)
(out/'starglobe-observed.js').write_text(probe)
# Restrict every request to explicit, trusted local module bytes served by synthetic route.
approved=json.loads((root.parent/'source-manifest.json').read_bytes())
allowed={}
for k,v in approved['files'].items():
    f=(root/k).resolve()
    assert f.is_relative_to(root)
    data=f.read_bytes()
    assert sha(data)==v['sha256'],k
    allowed[k]=data
seen=[];blocked=[];errors=[]
def serve(route):
    url=urlparse(route.request.url)
    if url.scheme!='http' or url.netloc!='lesson.local' or url.query or url.fragment:
        blocked.append(route.request.url);return route.abort()
    name=url.path.removeprefix('/');seen.append(name)
    if name=='':return route.fulfill(content_type='text/html',body='<script type=module src="/capture.js"></script>')
    if name=='src/scene/starglobe.js':body=probe
    elif name=='capture.js':body=code
    elif name in allowed:body=allowed[name]
    else:blocked.append(route.request.url);return route.abort()
    route.fulfill(content_type='text/javascript',body=body)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=str(a.browser),args=['--enable-unsafe-swiftshader','--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND'])
    context=browser.new_context(service_workers='block')
    page=context.new_page();page.route('**/*',serve);page.on('pageerror',lambda e:errors.append(str(e.stack)))
    page.goto('http://lesson.local/');page.wait_for_function('window.framesOut !== undefined && window.motionOut !== undefined',timeout=30000)
    frames,motion=page.evaluate('({frames:window.framesOut,motion:window.motionOut})').values()
    browser.close()
assert not errors,errors
assert [f['line'] for f in frames[:-2]]==starts
assert sorted((m['time'] for m in motion if m['case']=='actual'))==[9,21,69]
assert len(motion)==9
for i,f in enumerate(frames):
    im=base64.b64decode(f.pop('image').split(',')[1]);fname=f'frame-{i:02d}-{f["time"]}s.jpg';(out/fname).write_bytes(im);f.update(file=fname,sha256=sha(im))
full=[f for f in frames if f['line']==starts[-1]]
assert len(full)==3
# Real original geometry snapshots; the replacement lighting remains exactly original BAMS capture.js.
contact=Image.new('RGB',(2100,780),'#101b2b');d=ImageDraw.Draw(contact);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',30);small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',20)
for i,f in enumerate(full):
    contact.paste(Image.open(out/f['file']).convert('RGB'),(i*700,0));d.text((i*700+24,718),f'{f["time"]} s — actual geometry snapshot',font=font,fill='white')
d.text((25,754),'Opus 5.6 original geometry + BAMS local simplified material capture; not the original fully shaded film',font=small,fill='white')
contact.save(out/'motion-contact.jpg',quality=92)
manifest={'BAMSCommit':'2879ae3','upstreamCommit':'c083134787cb132a1cf887357833838cd430ae6f','sourceStarglobeSha256':sha(raw),'captureOriginalSha256':sha(cap),'sourceModules':{k:sha(v) for k,v in sorted(allowed.items())},'served':seen,'blocked':blocked,'pageErrors':errors,'frames':frames,'measurements':motion}
(out/'actual-motion.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
print('Actual frames:',[(f['time'],f['triangles'],f['objects']) for f in full], 'requests',len(seen),'blocked',blocked)
