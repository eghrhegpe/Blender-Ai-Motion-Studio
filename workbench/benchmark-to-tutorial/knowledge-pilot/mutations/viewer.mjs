import * as T from 'three';import {steps,run} from './part.mjs';import {replay,restore} from './history.mjs';import h from './history.json';import rp from './report.json';
const $=id=>document.getElementById(id);const cv=$('view');let renderer=new T.WebGLRenderer({canvas:cv,antialias:true,preserveDrawingBuffer:true});renderer.setPixelRatio(1);renderer.setClearColor(0x152c32);
let n=0,before=false,az=.43;let last=null;
function draw(i,live=false){if(last)last.traverse(o=>{o.geometry?.dispose();o.material?.dispose()});const s=live?run(i):restore(replay(h,i));last=s;
// The same diagnostic material and lighting are applied to both the native and replay views.
for(const m of s.children){const old=m.material;if(!m.geometry.getAttribute('normal') && m.name==='panel')m.geometry.computeVertexNormals();
m.material=new T.MeshStandardMaterial({color:old.color.clone(),vertexColors:old.vertexColors,side:old.side,flatShading:m.name==='panel',roughness:.73,metalness:.04,polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1});old.dispose()}
s.add(new T.HemisphereLight(0xfffbec,0x8bafb8,1.5));let light=new T.DirectionalLight(0xffedd6,2.1);light.position.set(-3,5,6);s.add(light);
let wire=new T.LineSegments(new T.WireframeGeometry(s.getObjectByName('panel').geometry),new T.LineBasicMaterial({color:0x194845}));wire.renderOrder=3;wire.material.depthTest=true;s.add(wire);
const width=Math.max(1,Math.round(cv.clientWidth)),height=Math.max(1,Math.round(cv.clientHeight));renderer.setSize(width,height,false);let aspect=width/height,half=Math.max(2.14,2.14/aspect);
let cam=new T.OrthographicCamera(-half*aspect,half*aspect,half,-half,.1,100);cam.position.set(7*Math.sin(az),-2,7*Math.cos(az));cam.lookAt(0,0,.12);renderer.render(s,cam);return cv.toDataURL('image/png')}
function go(i,prev=false){n=i;before=prev;let show=before?Math.max(0,n-1):n;draw(show);$('progress').textContent='第 '+(n+1)+' / '+steps.length+' 步';$('title').textContent=steps[n][0];$('body').textContent=steps[n][1];$('tag').textContent=steps[n][2];$('mode').textContent=before?'上一步状态':'当前实际状态';$('count').textContent='面板 '+rp.steps[show].triangles.panel+' 个三角面 · '+(rp.steps[show].triangles.pin?'定位帽在场':'定位帽已移除');$('prev').disabled=n===0;$('next').disabled=n===steps.length-1;$('compare').disabled=!n;$('compare').textContent=before?'回到当前状态':'对比上一步';$('jump').value=n;$('note').textContent='状态摘要 '+rp.steps[show].sha256.slice(0,14)}
steps.forEach((s,i)=>$('jump').add(new Option((i+1)+'. '+s[0],i)));$('jump').onchange=e=>go(+e.target.value);$('prev').onclick=()=>go(n-1);$('next').onclick=()=>go(n+1);$('compare').onclick=()=>go(n,!before);
$('angle').oninput=e=>{az=e.target.valueAsNumber*.01;go(n,before)};window.addEventListener('resize',()=>go(n,before));window.probe={go,draw};go(0);
