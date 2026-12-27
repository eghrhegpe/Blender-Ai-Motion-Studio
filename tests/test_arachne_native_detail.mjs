import test from 'node:test';import assert from 'node:assert/strict';
import {deriveNativeDetailCamera,deriveNativeDetailCandidates,deriveNativeFullframeCandidates,fullframeTeachingPolicy,fullframeDetailPhaseForHold,fullframeDetailWideCameras,nativeFullframeMagnification,nativeFullframeMagnificationFromRect,fullframeDetailSafe,nativeDetailMagnification,nativeDetailProjectedRect,contextTransform,contextPoint,contextRect,detailCrop,detailTransitionForHold,buildDetailTransitionMap,detailPanelPosition,verifyReservedPanel,hasOccupiedAlpha,denseHudContext,denseHudRail,denseHudCoverage,fitContextGrid} from '../scripts/arachne_native_detail.mjs';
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

test('window coverage measures the right rail independently of the opening',()=>{
 const raw=Buffer.alloc(1280*720*4),[left,top,right,bottom]=denseHudRail;
 for(let y=top;y<bottom;y++)raw.fill(255,(1280*y+left)*4,(1280*y+right)*4);
 assert.equal(denseHudCoverage(raw,1280,720,denseHudRail),1);
 assert.equal(denseHudCoverage(raw),(right-left)*(bottom-top)/(1232*586));
 for(const region of [[0,0,0,720],[-1,0,1280,720],[0,0,1280,720.1]])
  assert.throws(()=>denseHudCoverage(raw,1280,720,region),/region/);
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

// Real native diagnostic run 52137711921, range 106–178, artifact 17987318944.
// Camera readbacks and verified source world bounds, not a native render test.
const diag106={"camera":{"projection":"perspective","eye":[1.447547421889435,3.9915865740506504,-0.8556232969125315],"target":[0.19999999999999996,1.82,2.388],"up":[0,1,0],"fov":42,"orthoHeight":3.1461169314160746},"bounds":[[-0.9,0.9200000000000002,2.3600000000000003],[-0.82,2.7199999999999998,2.54]],"shown":[[[1.4418004966573448,3.9915865740506504,-0.8578278125369296],[0.19999999999999996,1.82,2.388]],[[1.4403631559681402,3.9915865740506504,-0.8583773507485932],[0.19999999999999996,1.82,2.388]],[[1.438925572090009,3.9915865740506504,-0.8589262524668064],[0.19999999999999996,1.82,2.388]],[[1.437487745304807,3.9915865740506504,-0.8594745175839518],[0.19999999999999996,1.82,2.388]],[[1.4360496758944394,3.9915865740506504,-0.8600221459925343],[0.19999999999999996,1.82,2.388]],[[1.4346113641408573,3.9915865740506504,-0.860569137585184],[0.19999999999999996,1.82,2.388]],[[1.4331728103260606,3.9915865740506504,-0.8611154922546573],[0.19999999999999996,1.82,2.388]],[[1.4317340147320954,3.9915865740506504,-0.8616612098938332],[0.19999999999999996,1.82,2.388]],[[1.4302949776410558,3.9915865740506504,-0.8622062903957173],[0.19999999999999996,1.82,2.388]],[[1.428855699335084,3.9915865740506504,-0.8627507336534399],[0.19999999999999996,1.82,2.388]]]};
const diag141={"camera":{"projection":"perspective","eye":[1.072649743516938,3.9915865740506504,-0.9759187099685569],"target":[0.19999999999999996,1.82,2.388],"up":[0,1,0],"fov":42,"orthoHeight":3.1461169314160746},"bounds":[[-0.4952827296110282,1.3692398610948677,2.43125],[-0.4598932703889718,1.4888781389051324,2.4347499999999997]],"shown":[[[1.0666903441623894,3.9915865740506504,-0.9774590339911104],[0.19999999999999996,1.82,2.388]],[[1.0652000687793257,3.9915865740506504,-0.9778424655828659],[0.19999999999999996,1.82,2.388]],[[1.0637096237628163,3.9915865740506504,-0.9782252372585214],[0.19999999999999996,1.82,2.388]],[[1.0622190094050823,3.9915865740506504,-0.9786073489430303],[0.19999999999999996,1.82,2.388]],[[1.0607282259983766,3.9915865740506504,-0.9789888005614729],[0.19999999999999996,1.82,2.388]],[[1.0592372738349864,3.9915865740506504,-0.9793695920390619],[0.19999999999999996,1.82,2.388]],[[1.0577461532072323,3.9915865740506504,-0.9797497233011381],[0.19999999999999996,1.82,2.388]],[[1.0562548644074674,3.9915865740506504,-0.980129194273172],[0.19999999999999996,1.82,2.388]],[[1.054763407728077,3.9915865740506504,-0.9805080048807637],[0.19999999999999996,1.82,2.388]],[[1.053271783461481,3.9915865740506504,-0.9808861550496424],[0.19999999999999996,1.82,2.388]]]};

const wideFrom=d=>d.shown.map(([eye,target])=>({...d.camera,eye,target}));
test('independent second-camera direction restores real failed jamb projection without shrinking overview',()=>{
 const {camera,bounds}=diag106,wide=wideFrom(diag106);
 const old=deriveNativeDetailCamera(camera,bounds,1280,720,true);
 assert.ok(Math.abs(nativeDetailMagnification(old,bounds,1280,720,wide)-.6709923214627891)<1e-8);
 const candidates=deriveNativeDetailCandidates(camera,bounds,1280,720,wide);
 assert.ok(candidates.length>=1&&candidates.length<=48);
 assert.notDeepEqual(candidates[0].eye,old.eye);
 assert.ok(nativeDetailMagnification(candidates[0],bounds,1280,720,wide)>=1.35);
 for(const c of candidates){
  assert.deepEqual(c.target,old.target);
  assert.ok(Math.hypot(...diff(c.eye,c.target))<Math.hypot(...diff(camera.eye,camera.target))*.8);
  assert.ok(nativeDetailProjectedRect(c,bounds,1280,720));
  assert.ok(nativeDetailMagnification(c,bounds,1280,720,wide)>=1.25);
 }
 assert.equal(detailTransitionForHold(5,18,true).contextTransform.width,752);
});
test('real previously sufficient detail remains exact original camera',()=>{
 const {camera,bounds}=diag141,wide=wideFrom(diag141);
 const old=deriveNativeDetailCamera(camera,bounds,1280,720,true);
 assert.ok(nativeDetailMagnification(old,bounds,1280,720,wide)>22);
 assert.deepEqual(deriveNativeDetailCandidates(camera,bounds,1280,720,wide),[old]);
});

test('adaptive camera candidates never accept missing/invalid shown projections',()=>{
 const {camera,bounds}=diag106,wide=wideFrom(diag106);
 assert.throws(()=>deriveNativeDetailCandidates(camera,bounds,1280,720,[]),/every shown wide projection/);
 assert.throws(()=>deriveNativeDetailCandidates(camera,bounds,1280,720,[...wide,{...camera,target:camera.eye.map((x,i)=>2*x-camera.target[i])}]),/every shown wide projection/);
 assert.throws(()=>deriveNativeDetailCandidates({...camera,projection:'orthographic'},bounds,1280,720,wide),/requires perspective/);
});

test('an adequate original perspective remains first but can lazily seek alternate first-hit views',()=>{
 const {camera,bounds}=diag141,wide=wideFrom(diag141);
 const original=deriveNativeDetailCandidates(camera,bounds,1280,720,wide);
 const rescue=deriveNativeDetailCandidates(camera,bounds,1280,720,wide,{searchAlternates:true});
 assert.equal(original.length,1);assert.deepEqual(rescue[0],original[0]);
 assert.ok(rescue.length>1&&rescue.length<=48);
 assert.ok(rescue.slice(1).every(c=>nativeDetailMagnification(c,bounds,1280,720,wide)>=1.25));
});
test('bounded full-frame second camera rescues an inset that cannot reach dual-axis magnification',()=>{
 const camera={eye:[0,0,3],target:[0,0,0],up:[0,1,0],projection:'perspective',fov:42,orthoHeight:3};
 const bounds=[[-1,-.4,-.2],[1,.4,.2]];
 assert.deepEqual(deriveNativeDetailCandidates(camera,bounds,1280,720,[camera],{allowEmpty:true}),[]);
 const candidates=deriveNativeFullframeCandidates(camera,bounds,1280,720,[camera]);
 assert.ok(candidates.length>=1&&candidates.length<=48);
 for(const c of candidates){
  const rect=nativeDetailProjectedRect(c,bounds),[l,t,r,b]=fullframeDetailSafe;
  assert.ok(rect[0]>=l&&rect[1]>=t&&rect[2]<=r&&rect[3]<=b);
  assert.ok(nativeFullframeMagnification(c,bounds,1280,720,[camera])>=1.25);
  assert.ok(Math.hypot(...diff(c.eye,c.target))<2.4);
 }
 assert.deepEqual(deriveNativeFullframeCandidates(camera,bounds,1280,720,[camera]),candidates);
 const crowded={...camera,eye:[0,0,1.75]};
 assert.ok(nativeDetailProjectedRect(crowded,bounds));
 assert.deepEqual(deriveNativeFullframeCandidates(crowded,bounds,1280,720,[crowded]),[]);
 assert.throws(()=>deriveNativeFullframeCandidates(camera,bounds,1280,720,[]));
 assert.equal(nativeFullframeMagnificationFromRect([26,81,1254,664],bounds,1280,720,[camera]),null);
 assert.equal(nativeFullframeMagnificationFromRect([26,82,1255,664],bounds,1280,720,[camera]),null);
});

// Unchanged H-8 close proof budget, but a contiguous six-frame teaching beat.
test('full-frame teaching rail retains both raw wide endpoints and exact close camera budget',()=>{
 assert.equal(fullframeTeachingPolicy,'native-wide-teaching-rail-v1');
 for(const h of [12,18,20,60]){
  const phases=Array.from({length:h},(_,j)=>fullframeDetailPhaseForHold(j,h));
  assert.deepEqual(phases,['wide',...Array(6).fill('teaching'),...Array(h-8).fill('close'),'wide']);
  const frames=Array.from({length:h},(_,j)=>({camera:{id:j}}));
  assert.deepEqual(fullframeDetailWideCameras(frames),frames.slice(7,-1).map(f=>f.camera));
 }
 assert.throws(()=>fullframeDetailPhaseForHold(0,11));
 assert.throws(()=>fullframeDetailPhaseForHold(12,12));
 assert.throws(()=>fullframeDetailWideCameras(Array(12).fill({})));
});
