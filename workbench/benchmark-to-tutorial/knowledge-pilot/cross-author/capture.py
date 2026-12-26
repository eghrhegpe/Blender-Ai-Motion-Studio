from pathlib import Path
import json,base64,hashlib,os,time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
from io import BytesIO

P=Path(__file__).resolve().parent; S=P/'source'; C=P/'capture'
browser=Path(os.environ.get('CHROME', '/tmp/opus-shared/runtime/opt/arachne/resources/runtime/browser/chrome-headless-shell'))
src='webgl_geometry_extrude_shapes.html'
probe=(P/'probe.js').read_text()
seed='''(() => {let state=0x379a;{
const random=Math.random; Math.random=function(){
 if(!(new Error().stack.includes('randFloat')))return random();
 state=(Math.imul(1664525,state)+1013904223)>>>0;return state/4294967296;};
}})();'''
def sha(data):return hashlib.sha256(data).hexdigest()
def canon(obj):return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def decode(s):return base64.b64decode(s.split(',',1)[1])
def rgb(data):return Image.open(BytesIO(data)).convert('RGB')
def equal(a,b):return rgb(a).size==rgb(b).size and ImageChops.difference(rgb(a),rgb(b)).getbbox() is None
routes={
'/examples/main.css':S/'examples/main.css',
'/examples/jsm/controls/TrackballControls.js':S/'examples/jsm/controls/TrackballControls.js',
'/build/three.module.js':P/'node_modules/three/build/three.module.js',
'/build/three.core.js':P/'node_modules/three/build/three.core.js',
}
manifest=json.loads((P/'source.json').read_text())
for name, item in manifest['sources'].items():
 assert sha((P/name).read_bytes())==item['sha256'],name
for name,digest in manifest['dependencies'].items():
 assert sha((P/name).read_bytes())==digest,name
all_data={}
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=str(browser),headless=True,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for name in ['original','baseline','instrumented','stripped','variant']:
  page=b.new_page(viewport={"width":960,"height":540},device_scale_factor=1)
  page.add_init_script(seed if name=='original' else seed+'\n'+probe)
  errors=[];denied=[];requests=[]
  def route(r):
   u=urlsplit(r.request.url); requests.append(r.request.url)
   if u.netloc=='lesson.test' and u.path in routes:r.fulfill(path=routes[u.path]);return
   if r.request.url==f'http://lesson.test/examples/{src}':
    r.fulfill(path=((S/'examples'/src) if name=='original' else (C/f'{name}.html')));return
   denied.append(r.request.url);r.abort()
  page.route('**/*',route)
  page.on('pageerror',lambda e: errors.append(str(e)))
  page.goto('http://lesson.test/examples/'+src)
  page.locator('canvas').wait_for()
  if name=='original':
   overlay=page.locator('body>div').first.bounding_box()
   data={'image':'data:image/png;base64,'+base64.b64encode(page.locator('canvas').screenshot(animations='disabled')).decode(),'events':[],'overlay':overlay}
  else:
   data=page.evaluate('crossObservation.snapshot()')
  assert not errors and not denied,(name,errors,denied)
  data['requests']=requests
  all_data[name]=data
  page.close()
 b.close()
for name,d in all_data.items():
 (C/f'{name}-full.png').write_bytes(decode(d.pop('image')))
 (C/f'{name}-state.json').write_bytes(canon(d.pop('state',None)))
 for i,e in enumerate(d['events']):
  for k in ('image','focus'):
   binary=decode(e.pop(k));(C/f'{name}-{i}-{k}.png').write_bytes(binary)
  e['stateSha256']=sha(canon(e.pop('state')))
 (C/f'{name}-events.json').write_bytes(canon(d['events']))
print({n:[len(d['events']),d['requests']] for n,d in all_data.items()})
def file(n):return (C/n).read_bytes()
for name in ['instrumented','stripped']:
 assert file('baseline-state.json')==file(f'{name}-state.json'),f'{name}: instrument changed model'
 assert equal(file('baseline-full.png'), file(f'{name}-full.png')),f'{name}: page framebuffer differs from baseline canvas'
 a,b=rgb(file('original-full.png')),rgb(file(f'{name}-full.png'))
 bbox=ImageChops.difference(a,b).getbbox()
 ov=all_data['original']['overlay']
 assert bbox is None or (bbox[0]>=ov['x'] and bbox[1]>=ov['y'] and bbox[2]<=ov['x']+ov['width'] and bbox[3]<=ov['y']+ov['height']),bbox
assert file('instrumented-events.json')==file('stripped-events.json'),'removing comments changed executable lesson evidence'
for i in range(3):
 for k in ('image','focus'):
  assert equal(file(f'instrumented-{i}-{k}.png'),file(f'stripped-{i}-{k}.png'))
 baseline_states=json.loads(file('baseline-state.json'))
 events=all_data['instrumented']['events']
 assert events[i]['stateSha256']==sha(canon(baseline_states[:i+1]))
V=all_data['variant']['events'];O=all_data['instrumented']['events']
assert V[:2]==O[:2] and O[2]['stateSha256']!=V[2]['stateSha256']
def span(e):return e['localBounds'][1][2]-e['localBounds'][0][2]
assert span(V[2])-span(O[2])==12 and all(e['triangles']==v['triangles'] for e,v in zip(O,V))
for n in ('instrumented','stripped','variant'):
 assert len(all_data[n]['events'])==3
proof=dict(source='mrdoob/three.js, webgl_geometry_extrude_shapes.html',commit='0af9729d0c143a86a1d725d6e2c3ad83301f3f34',sourceSha256=sha((S/'examples'/src).read_bytes()),seed='LCG 0x379a, Three.js randFloat calls only',
 omitted=['InstancedMesh (not present)','custom ShaderMaterial (not present)','GPU animation not exercised'],
 chapters=len(O),loopSamples=sum(len(e['geometry']['profile']['repeated'])+len(((e['geometry'].get('path') or {}).get('source') or {}).get('repeated',[])) for e in O),
 uniqueLoopSamples=sum(len(x) for x in {tuple((tuple(v['loopLines']),tuple(v['value'])) for v in vals) for e in O for vals in [e['geometry']['profile']['repeated'],((e['geometry'].get('path') or {}).get('source') or {}).get('repeated',[])]}),
 chapterFinalMeshCount=[e['sceneMeshes'] for e in O], chapterTriangles=[e['triangles'] for e in O],overlayStateHashes=[e['stateSha256'] for e in O],
 originalBrowserPixelEqualOutsideStaticDOMHeader=True,originalStaticDomHeader=all_data['original']['overlay'],instrumentedBaselineFullCanvasPixelEqual=True,commentAblationEvidenceAndPixelsEqual=True,baselineGeometryAndWorldStateExact=True,variantDepth=[O[2]['geometry']['options']['depth'],V[2]['geometry']['options']['depth']],variantMeasuredDepth=[span(O[2]),span(V[2])],externalRequests=0,
 files={f.name:sha(f.read_bytes()) for f in C.iterdir() if f.suffix=='.png' or f.name.endswith(('-events.json','-state.json'))},requestsBySource=all_data['instrumented']['requests'],sourceManifestSha256=sha((P/'source.json').read_bytes()))
(C/'proof.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:v for k,v in proof.items() if k!='files'},indent=2,ensure_ascii=False))
