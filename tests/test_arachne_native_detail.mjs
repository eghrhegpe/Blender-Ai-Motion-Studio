import test from 'node:test';import assert from 'node:assert/strict';
import {deriveNativeDetailCamera,contextTransform,contextPoint,contextRect,detailCrop} from '../scripts/arachne_native_detail.mjs';
const camera={eye:[5,6,7],target:[0,0,0],up:[0,1,0],projection:'perspective',fov:50,orthoHeight:10},bounds=[[1,0,2],[2.5,.04,2.2]];
const diff=(a,b)=>a.map((x,i)=>x-b[i]),unit=v=>v.map(x=>x/Math.hypot(...v)),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function check(camera,aspect){
 const z=unit(diff(camera.eye,camera.target)),x=unit(cross(camera.up,z)),y=cross(z,x),tan=Math.tan(camera.fov*Math.PI/360);
 for(const i of [bounds[0][0],bounds[1][0]])for(const j of [bounds[0][1],bounds[1][1]])for(const k of [bounds[0][2],bounds[1][2]]){
 const v=diff([i,j,k],camera.eye),depth=-dot(v,z);
 const half=camera.projection==='perspective'?tan*depth:camera.orthoHeight/2;
 assert(depth>0);assert(Math.abs(dot(v,x)/half/aspect)<=.79);assert(Math.abs(dot(v,y)/half)<=.79);
 }
}
test('native perspective detail fits all corners without changing azimuth',()=>{const d=deriveNativeDetailCamera(camera,bounds,1280,720);assert.deepEqual(d.target,[1.75,.02,2.1]);check(d,16/9);assert(Math.hypot(...diff(d.eye,d.target))<Math.hypot(...camera.eye));assert(Math.abs(dot(unit(diff(d.eye,d.target)),unit(camera.eye))-1)<1e-10);assert.deepEqual(camera.eye,[5,6,7]);});
test('portrait and orthographic native details fit',()=>{check(deriveNativeDetailCamera(camera,bounds,720,1280),9/16);check(deriveNativeDetailCamera({...camera,projection:'orthographic'},bounds,1280,720),16/9);});
test('reject missing/nonfinite/degenerate bounds or camera',()=>{assert.throws(()=>deriveNativeDetailCamera(camera,[[0,0,0],[0,0,0]],1280,720));assert.throws(()=>deriveNativeDetailCamera(camera,[[NaN,0,0],[0,0,1]],1280,720));assert.throws(()=>deriveNativeDetailCamera({...camera,target:camera.eye},bounds,1280,720));});
test('complete context affine reserves a right-hand popover without cropping',()=>{assert.deepEqual(contextPoint([0,0]),[12,140]);assert.deepEqual(contextPoint([1280,720]),[844,608]);assert.deepEqual(contextRect([100,200,300,400]),[77,270,207,400]);assert(1280-844>362+16);assert.equal(contextTransform.width/contextTransform.height,16/9);assert.equal(contextPoint(null),null);});


test('tight real-camera crop preserves entire elongated board and restores magnification',()=>{
 const rect=[519.2029282570785,208.89452454176956,840.6053363516907,622.499886970653];
 const [x,y,w,h]=detailCrop(rect);
 assert.ok(x<=rect[0] && y<=rect[1] && x+w>=rect[2] && y+h>=rect[3]);
 assert.equal(w*9,h*16);
 assert.ok((rect[2]-rect[0])*346/w/86.7>=1.25);
 assert.throws(()=>detailCrop([-1,0,20,20]));
});
