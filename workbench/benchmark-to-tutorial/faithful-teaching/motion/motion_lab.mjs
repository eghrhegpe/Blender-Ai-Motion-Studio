import * as T from './submission/vendor/three.module.js';
import { Ctx } from './submission/src/core/context.js';
import { buildStarGlobe, PERIOD } from './submission/src/scene/starglobe.js';
export function mountMotionLab(root){
 const $=id=>root.querySelector('#'+id);
 const scene=new T.Scene(),fx=new T.Scene();
 const ctx=Object.assign(Object.create(Ctx.prototype),{scene,fx,groups:new Map(),anim:[],refs:{},pipe:{fxU:{},reflectors:[]}});
 const dyn=ctx.dyn, actual=[];
 ctx.dyn=function(...args){const m=dyn.apply(this,args);actual.push(m);return m;};
 buildStarGlobe(ctx);ctx.flush();
 const rings=actual.slice(0,4),sat=actual[4];
 if(actual.length!==9||rings.some(m=>m.parent!==rings[0].parent))throw Error('Unexpected author scene');
 const geometryArrays=rings.map(m=>[m.geometry.attributes.position.array.slice(),m.geometry.index.array.slice()]);
 const rValues=[.835,.745,.655,.565];
 const colors=['#d7ad66','#6cdacc','#f5df9c','#b09bf4'];
 const v=new T.Vector3(),p=new T.Vector3();
 const canvas=$('ml-preview'),g=canvas.getContext('2d');
 // Schematic coordinate projection, NOT an authored visual render.
 const proj=point=>[canvas.width/2+point.x*95-point.z*45,canvas.height/2-point.y*90-point.x*27-point.z*42];
 function draw(){
  const t=+$('ml-time').value,offset=+$('ml-offset').value;
  for(const anim of ctx.anim)anim(t,{alignOffset:offset,shade:()=>.5});
  const normals=rings.map(m=>new T.Vector3(0,1,0).applyQuaternion(m.quaternion));
  const coplanar=normals.every(n=>Math.abs(n.y)>1-1e-10);
  g.clearRect(0,0,canvas.width,canvas.height);
  g.fillStyle='#102431';g.fillRect(0,0,canvas.width,canvas.height);
  g.strokeStyle='#557078';g.lineWidth=1;
  for(const vec of [[1,0,0],[0,1,0],[0,0,1]]){g.beginPath();g.moveTo(...proj(v.set(0,0,0)));g.lineTo(...proj(v.set(...vec)));g.stroke();}
  rings.forEach((m,i)=>{g.beginPath();for(let k=0;k<=128;k++){let a=2*Math.PI*k/128;p.set(rValues[i]*Math.cos(a),0,rValues[i]*Math.sin(a)).applyQuaternion(m.quaternion);const xy=proj(p);k?g.lineTo(...xy):g.moveTo(...xy);}g.strokeStyle=colors[i];g.lineWidth=2.5;g.stroke();});
  const xy=proj(sat.position);g.fillStyle='#ffdd94';g.beginPath();g.arc(...xy,4,0,Math.PI*2);g.fill();
  $('ml-status').textContent=coplanar?'四环共面':'四环尚未共面';
  $('ml-readout').textContent='t = '+t+' s · alignOffset = '+offset+' s';
  $('ml-details').innerHTML=normals.map((n,i)=>'<tr><td style="color:'+colors[i]+'">环 '+(i+1)+'</td><td>'+Math.acos(Math.min(1,Math.abs(n.y)))*180/Math.PI+'</td></tr>').join('');
  for(const tr of $('ml-details').querySelectorAll('tr'))tr.lastElementChild.textContent=(+tr.lastElementChild.textContent).toFixed(2)+'°';
  root.dataset.coplanar=String(coplanar);
  root.dataset.geometryStable=String(rings.every((m,i)=>[m.geometry.attributes.position.array,m.geometry.index.array].every((a,j)=>a.length===geometryArrays[i][j].length&&a.every((x,k)=>x===geometryArrays[i][j][k]))));
  return {t,offset,coplanar,normals:normals.map(n=>n.toArray()),satellite:sat.position.toArray(),stable:root.dataset.geometryStable==='true'};
 }
 root.querySelectorAll('input[type=range],input[type=number]').forEach(x=>x.addEventListener('input',draw));
 $('ml-original').onclick=()=>{$('ml-offset').value=21;$('ml-time').value=21;draw();$('ml-result').textContent='已恢复原作默认参数。'};
 $('ml-check').onclick=()=>{
  const offset=+$('ml-offset').value, desired=[30,78];
  const previous=$('ml-time').value;
  const checks=desired.map(t=>{$('ml-time').value=t;return draw();});
  $('ml-time').value=previous;draw();
  const oldPassed=checks.every(c=>c.coplanar&&c.stable);
  const pass=oldPassed&&offset===30;
  $('ml-result').textContent=pass?'通过！原作者的两个回调实跑均共面，四环几何保持不变。':'未通过：30秒 / 78秒须同时共面，且指定 alignOffset 必须等于30。继续调整。';
  $('ml-result').dataset.pass=String(pass);
 };
 $('ml-next').onclick=()=>{$('ml-time').value=+$('ml-time').value+PERIOD;if(+$('ml-time').value>140)$('ml-time').value=0;draw();};
 root.motionLab={draw};
 draw();
}
