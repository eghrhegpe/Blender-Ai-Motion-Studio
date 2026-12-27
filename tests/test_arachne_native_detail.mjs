import test from 'node:test';import assert from 'node:assert/strict';
import {deriveNativeDetailCamera,contextTransform,contextPoint,contextRect,detailCrop,detailTransitionForHold,buildDetailTransitionMap,detailPanelPosition,verifyReservedPanel,hasOccupiedAlpha,denseHudContext,denseHudRail,denseHudCoverage,fitContextGrid} from '../scripts/arachne_native_detail.mjs';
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


test('detail transition uses exact hold budget, preserves endpoints and fades after reserve',()=>{
 const full={left:0,top:0,width:1280,height:720};
 for(const count of [18,20]){
  const seq=Array.from({length:count},(_,i)=>detailTransitionForHold(i,count));
  assert.deepEqual(seq[0].contextTransform,full);assert.deepEqual(seq[count-1].contextTransform,full);
  assert.deepEqual(seq.slice(0,4).map(x=>x.contextTransform),[
   full,{left:3,top:36,width:1168,height:657},{left:9,top:104,width:944,height:531},contextTransform]);
  assert.deepEqual(seq.slice(-4).map(x=>x.contextTransform),seq.slice(0,4).map(x=>x.contextTransform).reverse());
  assert.equal(seq.filter(x=>x.popupOpacity===0).length,8);
  assert.equal(seq.filter(x=>x.popupOpacity===.5).length,2);
  assert.equal(seq.filter(x=>x.popupOpacity===1).length,count-10);
  for(const row of seq){
   const t=row.contextTransform;assert.equal(t.width/t.height,16/9);
   assert.ok(t.left>=0&&t.top>=0&&t.left+t.width<=1280&&t.top+t.height<=720);
   if(row.popupOpacity>0)assert.deepEqual(t,contextTransform);
   assert.deepEqual(contextPoint([0,0],t),[t.left,t.top]);assert.deepEqual(contextPoint([1280,720],t),[t.left+t.width,t.top+t.height]);
  }
 }
 assert.throws(()=>detailTransitionForHold(-1,18));assert.throws(()=>detailTransitionForHold(0,11));
});

test('only contiguous selected representative source holds receive transition rows',()=>{
 const frames=[{sourceStep:5,representative:false},...Array.from({length:20},()=>({sourceStep:6,representative:true})),{sourceStep:7,representative:false},...Array.from({length:18},()=>({sourceStep:8,representative:true}))];
 const map=buildDetailTransitionMap(frames,[6,8]);assert.equal(map.size,38);assert.equal(map.get(1).holdIndex,0);assert.equal(map.get(20).holdIndex,19);assert.equal(map.get(22).holdCount,18);assert.equal(map.has(0),false);assert.equal(map.has(21),false);
 assert.throws(()=>buildDetailTransitionMap(frames,[6,6]));assert.throws(()=>buildDetailTransitionMap(frames,[9]));assert.throws(()=>buildDetailTransitionMap(frames,[5]));
 assert.throws(()=>buildDetailTransitionMap([...frames,...frames.slice(1,21)],[6]));
});

test('fixed card is in reserved strip and every nonzero halo alpha is detected',()=>{
 const panel={...detailPanelPosition,width:362,height:237};assert.equal(verifyReservedPanel(panel),true);
 assert.equal(verifyReservedPanel({...panel,x:863}),false);assert.equal(verifyReservedPanel({...panel,width:400}),false);
 assert.equal(verifyReservedPanel(panel,{left:0,top:0,width:1280,height:720}),false);
 assert.equal(hasOccupiedAlpha(Uint8Array.from([255,255,255,0,1,2,3,0])),false);
 assert.equal(hasOccupiedAlpha(Uint8Array.from([0,0,0,1])),true);assert.throws(()=>hasOccupiedAlpha(Uint8Array.from([0,0,0])));
});

test('auto detail uses a genuinely larger native crop with full frame context and preserves legacy',()=>{
 const wideRect=[293.83297362459905,347.31385353732094,577.7028768758462,434.0023684832496];
 const closeRect=[170.39592103311924,256.3829779188183,1005.4965794994805,507.77299906105395];
 const crop=detailCrop(closeRect,1280,720,true);
 assert.deepEqual(crop,[132,126,912,513]);
 const tr=detailTransitionForHold(5,20,true);
 assert.deepEqual(tr.contextTransform,{left:12,top:140,width:752,height:423});
 assert.equal(verifyReservedPanel({...detailPanelPosition,width:378,height:246},tr.contextTransform),true);
 const ratio=Math.min((closeRect[2]-closeRect[0])*362/crop[2]/((wideRect[2]-wideRect[0])*752/832),(closeRect[3]-closeRect[1])*204/crop[3]/((wideRect[3]-wideRect[1])*752/832));
 assert.ok(ratio>1.27);
 assert.deepEqual(detailCrop(closeRect),[100,108,976,549]);
 assert.deepEqual(detailTransitionForHold(5,20).contextTransform,contextTransform);
 assert.deepEqual(detailTransitionForHold(0,20,true).contextTransform,{left:0,top:0,width:1280,height:720});
 assert.deepEqual(detailTransitionForHold(19,20,true).contextTransform,{left:0,top:0,width:1280,height:720});
});

test('tight auto detail preserves context size while genuinely improving N19 foundation crop',()=>{
 const close=[310.8847922942156,218.6949488896854,1051.3948242562744,621.7307441398221];
 const target=[264.0541161483032,338.46190107209486,531.4262791468857,495.8652334748018];
 const crop=detailCrop(close,1280,720,true,true);
 assert.equal(crop[2],752);
 const transform=detailTransitionForHold(5,20,true).contextTransform;
 assert.equal(transform.width,752);
 assert.equal(verifyReservedPanel({...detailPanelPosition,width:386,height:250},transform),true);
 const ratio=Math.min((close[2]-close[0])*370/crop[2]/(target[2]-target[0]),(close[3]-close[1])*208/crop[3]/(target[3]-target[1]));
 assert.ok(ratio>=1.25);
 assert.ok(crop[0]<=close[0]&&crop[1]<=close[1]&&crop[0]+crop[2]>=close[2]&&crop[1]+crop[3]>=close[3]);
});

test('tall native target fills portrait popover without shrinking overview',()=>{
 const close=[455.2704548950095,93.68078377428895,808.5846615403841,588.4180007747433];
 const crop=detailCrop(close,1280,720,true,true,true);
 assert.deepEqual(crop.slice(2),[375,500]);
 const transform=detailTransitionForHold(5,20,true).contextTransform;
 assert.equal(transform.width,752);
 assert.equal(verifyReservedPanel({...detailPanelPosition,width:256,height:362},transform),true);
 assert.ok(crop[0]<=close[0]&&crop[1]<=close[1]&&crop[0]+crop[2]>=close[2]&&crop[1]+crop[3]>=close[3]);
});

test('dense chapter fit is stable from genuine opacity; detail eases from and back to the same base',()=>{
 const raw=Buffer.alloc(1280*720*4,255);assert.equal(denseHudCoverage(raw),1);
 raw.fill(0);assert.equal(denseHudCoverage(raw),0);assert.throws(()=>denseHudCoverage(raw,640,360));
 assert.deepEqual(contextPoint([1280,720],denseHudContext),[1036,648]);
 assert.ok(denseHudRail[0]-1036>=12);
 assert.deepEqual(fitContextGrid([[-1280,-720,2560,1440],[-10,-50,-10,100]],denseHudContext),[[12,72,1036,648]]);
 const t=Array.from({length:18},(_,i)=>detailTransitionForHold(i,18,true,denseHudContext));
 assert.deepEqual(t[0].contextTransform,denseHudContext);assert.deepEqual(t[17].contextTransform,denseHudContext);
 assert.equal(t[5].contextTransform.width,752);assert.deepEqual(t.slice(-4).map(v=>v.contextTransform),t.slice(0,4).reverse().map(v=>v.contextTransform));
});
