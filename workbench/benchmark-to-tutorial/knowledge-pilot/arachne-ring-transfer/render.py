import pathlib,sys,base64
from playwright.sync_api import sync_playwright
root=pathlib.Path(sys.argv[1]).resolve();browserpath=sys.argv[2]; three=pathlib.Path(sys.argv[3]).resolve()
glb=(root/'rings.glb').read_bytes()
page='''<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#10212a;color:#dcebe6;font:20px system-ui} main{display:grid;grid-template-columns:60% 40%;height:560px} h1{font-size:40px;line-height:1.1;margin:0 0 20px} p{line-height:1.5;color:#acc7c2} .panel{padding:56px 24px 24px 12px} table{font-size:19px;text-align:left;border-collapse:collapse} th,td{padding:10px 8px;border-bottom:1px solid #3d5a5b} small{color:#90a7a4} .eyebrow{font-size:14px;letter-spacing:.15em;color:#8adad0;margin-bottom:17px}
</style><script type="importmap">{"imports":{"three":"/build/three.module.js"}}</script></head><body><main><div id="view"></div><div class="panel"><div class="eyebrow">ARACHNE · 独立参数练习</div><h1>从截面到<br>嵌套旋转环</h1><p>同一圆环构造，不同半径、轴向宽度和径向厚度。各环共用中心，独立设定角度。</p><table><thead><tr><th>环</th><th>R</th><th>宽</th><th>厚</th></tr></thead><tbody><tr><td>黄铜</td><td>125</td><td>16</td><td>8</td></tr><tr><td>红铜</td><td>101</td><td>12</td><td>6</td></tr><tr><td>青玉</td><td>74</td><td>9</td><td>5</td></tr></tbody></table><p><small>单位 mm · 真实 Arachne GLB<br>最小保守净隙 16.57mm · 静态练习；未制作支轴和运动</small></p></div></main><script type="module">
import * as THREE from 'three'; import { GLTFLoader } from '/examples/jsm/loaders/GLTFLoader.js';
const el=document.querySelector('#view');const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(648,560);renderer.setPixelRatio(1);renderer.setClearColor(0x10212a);el.append(renderer.domElement);const scene=new THREE.Scene(); const camera=new THREE.OrthographicCamera(-.195,.195,.1685,-.1685,.01,10);camera.position.set(.42,.35,.54);camera.lookAt(0,0,0);scene.add(new THREE.HemisphereLight(0xffffff,0x70808a,3));for(const [p,i] of [[[.4,.6,.3],3],[[-.3,.4,-.5],4]]){let l=new THREE.DirectionalLight(0xffffff,i);l.position.set(...p);scene.add(l)}const loader=new GLTFLoader(); const g=await loader.loadAsync('/rings.glb'); scene.add(g.scene);renderer.render(scene,camera);window.ready=true;window.meshes=[];g.scene.traverse(o=>{if(o.isMesh) meshes.push([o.name,o.geometry.index.count/3])});
</script></body></html>'''
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=browserpath,headless=True,args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    pg=browser.new_page(viewport={'width':1080,'height':560},device_scale_factor=1)
    errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
    def route(r):
        rel=r.request.url.removeprefix('http://ring.local/')
        if rel=='index.html':r.fulfill(body=page,content_type='text/html')
        elif rel=='rings.glb':r.fulfill(body=glb,content_type='model/gltf-binary')
        else:
            f=(three/rel).resolve()
            if f.is_relative_to(three) and f.is_file():r.fulfill(body=f.read_bytes(),content_type='application/javascript')
            else:r.abort()
    pg.route('**/*',route);pg.goto('http://ring.local/index.html');pg.wait_for_function('window.ready===true',timeout=30000)
    assert not errors and pg.evaluate('window.meshes.length')==3 and sum(x[1] for x in pg.evaluate('window.meshes'))==1152
    pg.screenshot(path=str(root/'ring-transfer.png'));browser.close()
