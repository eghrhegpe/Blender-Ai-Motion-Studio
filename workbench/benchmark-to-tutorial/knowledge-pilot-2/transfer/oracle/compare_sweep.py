import pathlib,sys,json
from playwright.sync_api import sync_playwright
root=pathlib.Path(sys.argv[1]).resolve();browserpath=sys.argv[2];three=pathlib.Path(sys.argv[3]).resolve()
page='''<!doctype html><html lang="zh"><head><meta charset="utf-8"><style>
*{box-sizing:border-box} body{margin:0;background:#10212a;color:#edf2eb;font:20px system-ui} main{padding:35px 48px 32px}.eye{color:#80d4c7;letter-spacing:.14em;font-size:15px} h1{font-size:42px;line-height:1.05;margin:8px 0 10px} p{color:#b7cdca;line-height:1.35;margin:8px 0 15px} .grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}.card{background:#162e36;border:1px solid #37535b;border-radius:12px;overflow:hidden;position:relative}.head{padding:15px 22px 0;font-size:23px;font-weight:650;color:#d9e3d3}.sub{font-size:15px;color:#b5d0cb;padding:5px 22px 10px}.view{width:100%;height:360px;display:grid;place-items:center}.foot{padding:13px 22px;background:#1a303a;font-size:15px;color:#bdd4cd}.green{color:#93dac8}.note{font-size:16px;padding-top:17px;color:#b2c6c7}
</style><script type="importmap">{"imports":{"three":"/build/three.module.js"}}</script></head><body><main>
<div class="eye">ARACHNE · 同模型双组盲测</div><h1>空间渐缩椭圆扫掠：第二组对照</h1><p>七个非共面截面，16点/环，沿空间路径渐缩；实际 Arachne 原生放样与顶点编辑。</p>
<div class="grid"><div class="card"><div class="head">A · 未提供教学知识</div><div class="sub">原始任务 + 原生 CLI 帮助</div><div class="view" id="a"></div><div class="foot"><span class="green">几何全通过</span>　1 连通闭合网格 · 220 三角面</div></div>
<div class="card"><div class="head">B · 提供构造知识</div><div class="sub">相同任务 + 规律提取 (投影标架 / 变径截面)</div><div class="view" id="b"></div><div class="foot"><span class="green">几何全通过</span>　1 连通闭合网格 · 220 三角面</div></div></div>
<div class="note">原生 Arachne GLB 的同尺度真实渲染，铜色非实测金属材质。两组最终几何达标；A 使用平行移动标架，B 使用原作投影法。不同离散算法均合法。</div></main>
<script type="module">import * as THREE from 'three';import {GLTFLoader} from '/examples/jsm/loaders/GLTFLoader.js';const loader=new GLTFLoader();window.proof=[];
async function draw(id,url){let e=document.querySelector(id),W=520,H=360;let r=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);r.setPixelRatio(1);r.setClearColor(0x162e36);r.toneMapping=THREE.ACESFilmicToneMapping;r.toneMappingExposure=.78;e.append(r.domElement);let s=new THREE.Scene();let c=new THREE.OrthographicCamera(-.119,.119,.0824,-.0824,.01,10);c.position.set(.26,.18,.37);c.lookAt(.047,.0635,.029);s.add(new THREE.HemisphereLight(0xffffff,0x60788a,1.35));for(const [p,i] of [[[.25,.45,.20],1.8],[[-.22,.4,-.3],2.3]]){let l=new THREE.DirectionalLight(0xffffff,i);l.position.set(...p);s.add(l)}let g=await loader.loadAsync(url);s.add(g.scene);r.render(s,c);let m=0,t=0;g.scene.traverse(o=>{if(o.isMesh){m++;t+=o.geometry.index.count/3}});window.proof.push({url,m,t,drawn:r.info.render.triangles});}await draw('#a','/control.glb');await draw('#b','/guided.glb');window.ready=true;</script></body></html>'''
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=browserpath,headless=True,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 pg=browser.new_page(viewport={'width':1200,'height':670},device_scale_factor=1);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
 def route(r):
  rel=r.request.url.removeprefix('http://dial.local/')
  if rel=='index.html':r.fulfill(body=page,content_type='text/html')
  elif rel in {'control.glb','guided.glb'}:r.fulfill(body=(root/rel).read_bytes(),content_type='model/gltf-binary')
  else:
   f=(three/rel).resolve()
   if f.is_relative_to(three) and f.is_file():r.fulfill(body=f.read_bytes(),content_type='application/javascript')
   else:r.abort()
 pg.route('**/*',route);pg.goto('http://dial.local/index.html');pg.wait_for_function('window.ready===true',timeout=30000)
 proof=pg.evaluate('window.proof');assert all(x['m']==1 and x['t']==220 and x['drawn']==220 for x in proof) and not errors
 pg.screenshot(path=str(root/'sweep-blind-comparison.png'),full_page=True);(root/'render-proof.json').write_text(json.dumps(proof,indent=2));browser.close()
