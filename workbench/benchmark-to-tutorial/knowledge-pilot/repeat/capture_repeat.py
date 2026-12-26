"""Local offline browser capture of verified trace groups (no external network)."""
import argparse, json, hashlib, base64
from pathlib import Path
from playwright.sync_api import sync_playwright
P=argparse.ArgumentParser(description=__doc__)
for k in ('root','transformed','trace','groups','browser','sha-js','renderer','out'):P.add_argument('--'+k,type=Path,required=True)
a=P.parse_args()
root,transform,out=a.root.resolve(),a.transformed.resolve(),a.out.resolve()
assert not out.exists();out.mkdir(parents=True)
trace=json.loads(a.trace.read_bytes());groups=json.loads(a.groups.read_bytes())
assert trace['prefix']['ok'] and groups['source']==trace['source']
manifest_bytes=(root.parent/'source-manifest.json').read_bytes()
assert hashlib.sha256(manifest_bytes).hexdigest()==trace['source']['sourceManifestSha256']
manifest=json.loads(manifest_bytes)
approved={p:(root/p).resolve() for p in manifest['files']}
for p,f in approved.items():assert f.is_relative_to(root) and hashlib.sha256(f.read_bytes()).hexdigest()==manifest['files'][p]['sha256']
entry=trace['source']['file']
approved[entry]=(transform/entry).resolve()
approved['trace-driver.mjs']=(transform/'trace-driver.mjs').resolve()
approved['sha256.min.js']=a.sha_js.resolve()
approved['render_trace.mjs']=a.renderer.resolve()
assert hashlib.sha256(approved[entry].read_bytes()).hexdigest()==trace['source']['transformedSha256']
assert hashlib.sha256(approved['trace-driver.mjs'].read_bytes()).hexdigest()==trace['source']['driverSha256']
assert hashlib.sha256(approved['sha256.min.js'].read_bytes()).hexdigest()==manifest['browserHashSha256']
approved["repeat_visual.mjs"]=(a.renderer.parent/"repeat_visual.mjs").resolve()
doc=f"""<!doctype html><script src="/sha256.min.js"></script><script>globalThis.__hashArray=a=>sha256(new Uint8Array(a.buffer,a.byteOffset,a.byteLength));</script>
<script type=module>
import {{result,runtimeVisualState as r}} from '/trace-driver.mjs';
import {{repeatVisual}} from '/repeat_visual.mjs';
try {{
const trace=JSON.parse(result);window.__browserTrace=trace;
window.__visual=repeatVisual(r,trace,{json.dumps(groups,ensure_ascii=True)});
}} catch(e) {{window.__failure=String(e.stack||e);}}
</script>"""
blocked=[];errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=str(a.browser),args=['--enable-unsafe-swiftshader','--disable-background-networking'])
 ctx=browser.new_context(service_workers='block',viewport={'width':900,'height':650})
 page=ctx.new_page()
 def route(r):
  url=r.request.url
  if not url.startswith('http://lesson.local/'):blocked.append(url);return r.abort()
  p=url.removeprefix('http://lesson.local/')
  if not p:return r.fulfill(content_type='text/html',body=doc)
  f=approved.get(p)
  if f is None:blocked.append(p);return r.abort()
  return r.fulfill(content_type='application/javascript',body=f.read_bytes())
 page.route('**/*',route);page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://lesson.local/',wait_until='commit')
 page.wait_for_function('window.__visual !== undefined || window.__failure !== undefined',timeout=180000)
 failure=page.evaluate('window.__failure??null')
 browser_trace=page.evaluate('window.__browserTrace??null')
 if browser_trace:(out/'browser-trace.json').write_text(json.dumps(browser_trace,ensure_ascii=False))
 if failure:raise RuntimeError(failure)
 if blocked or errors:raise RuntimeError(('blocked/errors',blocked,errors))
 # Node/browser source-only trace should agree on raw geometry prior to
 # material substitutions or rendering. Different runtime floats are not
 # silently promoted to exact hashes.
 node_core={k:v for k,v in trace.items() if k!='source'}
 assert browser_trace==node_core,'Node/browser trace mismatch'
 visual=page.evaluate('window.__visual');browser.close()

def save(obj,name):
 data=base64.b64decode(obj.pop('data').split(',',1)[1]); (out/name).write_bytes(data)
 obj.update(file=name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
for i,r in enumerate(visual['records']):
 for s in r['reps']:save(s,f'family-{i}-rep-{s["id"]}.jpg')
 save(r['assembly'],f'family-{i}-assembly.jpg')
save(visual['context'],'context.jpg')
visual.update(status='passed',browserTraceExact=True,source=groups['source'],traceSHA256=hashlib.sha256(a.trace.read_bytes()).hexdigest(),planSHA256=hashlib.sha256(a.groups.read_bytes()).hexdigest(),blockedRequests=blocked)
(out/'visual.json').write_text(json.dumps(visual,ensure_ascii=False,indent=2))
print('PASS',[(r['title'],r['events'],r['emitted'],len(r['reps']),r['assembly']['triangles']) for r in visual['records']])
