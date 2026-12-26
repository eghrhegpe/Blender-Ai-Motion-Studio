import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import {pathToFileURL} from 'node:url';
import nativeRoute from '../scripts/arachne_native_route.js';
import {floatingHudOverlay,measuredNativePopupRegion} from '../scripts/arachne_floating_hud.mjs';
import {compactHud,hudTrust} from '../scripts/arachne_hud.mjs';

const fixture={name:'plank',params:{shape:'cube',size:[.337,.044,.447],position:[-2.89,-.022,-2.235],rotation:[0,0,0],material:{name:'wood'}},
 gui:{status:'candidate-not-executed',menu:['物体模式','Shift+A','网格','立方体'],dimensionsXYZ_Zup_m:[.337,.447,.044],positionXYZ_Zup_m:[-2.89,2.235,-.022],rotationXYZ_Zup_deg:[0,0,0],notes:['选定对应对象后按 N（仅未打开时），项目→变换；填写精确数值；不猜测鼠标位置。']},
 teaching:{perPartReplayVerified:true,geometry:{sourcePart:{shape:'cube',size:[.337,.044,.447],version:1,units:'m',id:'a'.repeat(64),bevel:null,radius:null}},
 singlePartCLI:{kind:'part add',part:'plank',input:'micro/006.json',argv:['--json','part','add','--file','state.json','--from','micro/006.json'],shell:'arachne --json part add --file state.json --from micro/006.json',sha256:'b'.repeat(64)}}};
test('placement is a scoped absolute Z-up candidate, not S/G or GUI proof',()=>{
 const r=nativeRoute.equivalentNativePlacement(fixture);
 assert.deepEqual(r.entry.keys,['Shift+A']);assert.deepEqual(r.transformPanel,{key:'N',optional:true,menu:'项目 › 变换',condition:'仅面板未打开时'});
 assert.deepEqual(r.dimensionsXYZ_Zup_m,[.337,.447,.044]);assert.deepEqual(r.positionXYZ_Zup_m,[-2.89,2.235,-.022]);
 assert.match(r.scope,/GUI 未实测/);assert.equal(hudTrust({nativeSource:true,sourceStep:fixture}).level,'procedural');
 assert.deepEqual(hudTrust({nativeSource:true,sourceStep:fixture}).keys,[]);
});
test('misbound axes, unproven panel or unsupported modifier cannot claim placement',()=>{
 for(const change of [
  x=>x.gui.notes=[],x=>x.gui.notes=['按 N'],x=>x.gui.positionXYZ_Zup_m[1]*=-1,
  x=>x.gui.dimensionsXYZ_Zup_m.reverse(),x=>x.gui.keys=['G'],x=>x.params.rotation[0]=15,
  x=>x.teaching.geometry.sourcePart.units='mm',x=>x.teaching.geometry.sourcePart.version=2,
  x=>x.teaching.geometry.sourcePart.id='bad',x=>x.teaching.geometry.sourcePart.size.reverse(),
  x=>x.params.customDeformation=true,x=>x.teaching.geometry.sourcePart.unknown=true,
  x=>x.params.bevel=false,x=>x.params.radius=.3,x=>x.teaching.perPartReplayVerified=false,
  x=>x.teaching.singlePartCLI.argv[2]='remove'
 ]){
  let s=structuredClone(fixture);change(s);
  assert.equal(nativeRoute.equivalentNativePlacement(s),null);
  assert.equal(nativeRoute.nativePlacementText(s),null);
 }
 // Existing inlet-only mapping compatibility is preserved if panel metadata unavailable.
 const legacy=structuredClone(fixture);delete legacy.gui.notes;
 assert.ok(nativeRoute.equivalentNativeRoute(legacy));assert.equal(nativeRoute.nativePlacementText(legacy),null);
});
test('real V8 fragments and guards preserve static header and unverified optional N',{skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'测试',credit:'DOT',theme:'测试'}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'添加立方体'}};
 const c=compactHud(frame,{nativeSource:true,sourceStep:fixture});
 const base={overlay,frame:c.frame,render:{anchors:{},grid:[]},plan,hudEvidence:c.evidence,sourceStep:fixture,occupied:()=>false};
 const h=floatingHudOverlay({...base,nativePlacementEnabled:true});
 assert.equal(h.popups.length,4);
 assert.ok(h.popups.every(p=>p.mode==='floating-card'));
 assert.deepEqual(h.popups.find(p=>p.kind==='keys').keys,['Shift+A']);
 assert.deepEqual(h.popups.find(p=>p.kind==='native-transform-panel').keys,['N']);
 assert.equal(h.popups.find(p=>p.kind==='native-transform-panel').optional,true);
 assert.deepEqual(h.popups.find(p=>p.kind==='native-position').values,[-2.89,2.235,-.022]);
 assert.deepEqual(h.popups.find(p=>p.kind==='dimensions').values,[.337,.447,.044]);
 for(let i=0;i<h.popups.length;i++)for(let j=i+1;j<h.popups.length;j++){
  const a=h.popups[i].rect,b=h.popups[j].rect;
  assert.ok(a[2]+12<=b[0]||b[2]+12<=a[0]||a[3]+12<=b[1]||b[3]+12<=a[1]);
 }
 const old=floatingHudOverlay(base);
 assert.deepEqual(h.header,old.header);assert.equal(h.operation.label,'程序化操作');
 const hidden=floatingHudOverlay({...base,nativePlacementEnabled:true,occupied:()=>true});
 assert.ok(hidden.popups.every(p=>p.mode==='suppressed-no-safe-space'));
 const growth=floatingHudOverlay({...base,nativePlacementEnabled:false,nativeEntryEnabled:false});
 assert.ok(!growth.popups.some(p=>['keys','native-position','native-transform-panel'].includes(p.kind)));
});
test('measured region uses true header mask bottom and refuses unsafe extent',()=>{
 const p={W:1280,H:720};
 assert.deepEqual(measuredNativePopupRegion(p,720,63),[24,80,1256,666]);
 assert.deepEqual(measuredNativePopupRegion(p,720,115),[24,128,1256,666]);
 assert.throws(()=>measuredNativePopupRegion(p,720,719),/safe extent/);
});
test('real native placement only exploits measured safe alpha pixels, never a header or model overlap',{skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'测试',credit:'DOT',theme:'测试'}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'添加立方体'}};
 const c=compactHud(frame,{nativeSource:true,sourceStep:fixture});
 const region=measuredNativePopupRegion(plan,720,63);
 const occupied=r=>r[3]>215; // the only certified empty alpha strip is immediately below the header.
 const base={overlay,frame:c.frame,render:{anchors:{},grid:[]},plan,hudEvidence:c.evidence,sourceStep:fixture,occupied,nativePlacementEnabled:true};
 const old=floatingHudOverlay(base);assert.ok(old.popups.every(p=>p.rect===null));
 const h=floatingHudOverlay({...base,region,strictNativeOccupancy:true});
 const cards=h.popups.filter(p=>p.rect);
 assert.ok(cards.some(p=>p.kind==='dimensions'));assert.ok(cards.some(p=>p.kind==='keys'));
 assert.ok(cards.every(p=>p.rect[1]>=80&&p.rect[3]<=215&&!occupied(p.rect)));
 assert.deepEqual(h.header,old.header);
 assert.throws(()=>floatingHudOverlay({...base,region,strictNativeOccupancy:true,occupied:null}),/actual alpha occupancy/);
});
test('actual N20 release proof projection and N20 floor route',{skip:!process.env.N20_STEPS_TEST},()=>{
 const raw=fs.readFileSync(process.env.N20_STEPS_TEST);
 const digest=crypto.createHash('sha256').update(raw).digest('hex');
 assert.equal(digest,'620458d6608e8b34c7b9051cc9bc91dc7f843e79355363f84140fccb8b19e910');
 const spec=JSON.parse(raw);
 assert.equal(spec.steps.filter(nativeRoute.equivalentNativePlacement).length,437);
 assert.equal(spec.steps.slice(0,71).filter(nativeRoute.equivalentNativePlacement).length,71);
 const p=nativeRoute.equivalentNativePlacement(spec.steps[5]);
 assert.deepEqual(p.positionXYZ_Zup_m,[-2.89,2.235,-.022]);
 assert.equal(nativeRoute.nativePlacementText(spec.steps[5]).dimensions,'XYZ 0.337 / 0.447 / 0.044 m');
 assert.equal(nativeRoute.equivalentNativePlacement(spec.steps[699]),null);
});
