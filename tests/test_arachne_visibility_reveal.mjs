import test from 'node:test';
import assert from 'node:assert/strict';
import {VISIBILITY_CLOSE_MODE as mode,VISIBILITY_CLOSE_WHY as why,validateVisibilityClose,visibilityRevealEvidence} from '../scripts/arachne_visibility_reveal.mjs';
const camera={eye:[.27,1.25,.4],target:[.06,1.304,1.02],up:[0,1,0],fov:37,projection:'perspective',orthoHeight:1};
const director=()=>({sourceStart:397,sourceStepCount:21,sourceGroup:{kind:'verified-native-chapter-span'},visibilityClose:{steps:[416,417],groupSteps:[414,415,416,417],camera},frames:[
 {frame:116,sourceStep:415,representative:false,mode:'layout',why:'batch growth',camera},
 {frame:117,sourceStep:416,representative:true,mode,why,camera},
 {frame:118,sourceStep:416,representative:true,mode,why,camera},
 {frame:119,sourceStep:417,representative:true,mode,why,camera}]});
test('V6 plan remains accepted without any visibility-close declaration',()=>{
 const d=director();
 delete d.visibilityClose;
 d.frames=d.frames.map(r=>({...r,mode:'focus',why:'first material variant'}));
 assert.equal(validateVisibilityClose(d,[397,401,414]),null);
 assert.equal(validateVisibilityClose(null),null);
});
test('complete shared alternate camera for both states accepted, no linked-detail overlap',()=>{
 const d=director();
 assert.deepEqual(validateVisibilityClose(d,[397,401,414]),d.visibilityClose);
 assert.throws(()=>validateVisibilityClose(d,[416]),/conflicts/);
});
test('reject partial, mismatched, unmarked or undeclared reveal camera rows',()=>{
 let d=director();
 d.frames[2]={...d.frames[2],mode:'focus',why:'first material variant'};
 assert.throws(()=>validateVisibilityClose(d),/shared camera hold/);
 d=director();d.frames[3]={...d.frames[3],camera:{...camera,eye:[2,3,4]}};
 assert.throws(()=>validateVisibilityClose(d),/shared camera hold/);
 d=director();d.frames[1]={...d.frames[1],representative:false};
 assert.throws(()=>validateVisibilityClose(d),/shared camera hold/);
 d=director();d.frames[1]={...d.frames[1],mode:'focus'};
 assert.throws(()=>validateVisibilityClose(d),/Unmarked/);
 d=director();delete d.visibilityClose;
 assert.throws(()=>validateVisibilityClose(d),/declaration/);
 d=director();d.visibilityClose.steps=[416];
 assert.throws(()=>validateVisibilityClose(d),/shared camera hold/);
 d=director();d.visibilityClose.groupSteps=[416,417,418];
 assert.throws(()=>validateVisibilityClose(d),/declaration/);
});
function sample(){
 const shot=director().frames[1],row={step:416,outputIndex:118,visible:416,triangles:41200,anchor:[510.5,376.1],actualCamera:camera,
 visibilityProbe:{firstHitTarget:'Reflector',anchor:[510.5,376.1],sampleCount:7,inFrustumSamples:7,targetFirstHits:5,safeFirstHits:4}};
 const rawFile='native-reveal/000118.png',rawSha256='a'.repeat(64),rawAnchorPixel={x:510,y:376,rgba:[240,233,160,255]};
 return{row,shot,rawFile,rawSha256,rawAnchorPixel};
}
function evidence(f){return visibilityRevealEvidence(f.row,f.shot,'Reflector',415,f.rawFile,f.rawSha256,f.rawAnchorPixel,1280,720);}
test('native first hit output records raw evidence and readback provenance',()=>{
 const f=sample(),r=evidence(f);
 assert.equal(r.kind,'native-full-frame');
 assert.equal(r.firstHitTarget,'Reflector');assert.equal(r.firstHitNode,415);
 assert.equal(r.visible,416);assert.equal(r.targetFirstHits,5);
 assert.equal(r.rawSha256,f.rawSha256);assert.deepEqual(r.anchor,f.row.anchor);
});
test('reject hidden, misplaced, stale camera, wrong prefix, transparent pixel and invalid source evidence',()=>{
 const variants=[f=>f.row.visibilityProbe=null,f=>f.row.visible=415,
  f=>f.row.visibilityProbe.firstHitTarget='Shade',f=>f.row.visibilityProbe.safeFirstHits=0,
  f=>f.row.actualCamera={...camera,eye:[2,3,4]},
  f=>{f.row.anchor=[510.5,100];f.row.visibilityProbe.anchor=[510.5,100];f.rawAnchorPixel.y=100;},
  f=>f.rawAnchorPixel.rgba[3]=0,f=>f.rawAnchorPixel.x=511,f=>f.rawSha256='bad',f=>f.rawFile='native-reveal/other.png'];
 for(const mutate of variants){const f=sample();mutate(f);assert.throws(()=>evidence(f),/Missing actual native/);}
});

test('automatic middle-pair policy filters only existing first-three detail reps',async()=>{
 const {visibleAutoDetailSteps,VISIBILITY_PAIR_POLICY,VISIBILITY_PAIR_WHY}=await import('../scripts/arachne_visibility_reveal.mjs');
 const d=director();
 d.sourceStart=781;d.sourceStepCount=16;d.sourceGroup.repSteps=[781,786,793,794];
 d.visibilityClose={steps:[786,787],groupSteps:[784,785,786,787],camera,policy:VISIBILITY_PAIR_POLICY};
 d.frames=[
  {frame:0,sourceStep:785,representative:false,mode:'layout',why:'batch growth',camera},
  {frame:1,sourceStep:786,representative:true,mode,why:VISIBILITY_PAIR_WHY,camera},
  {frame:2,sourceStep:787,representative:true,mode,why:VISIBILITY_PAIR_WHY,camera},
  {frame:3,sourceStep:788,representative:false,mode:'growth',why:'batch growth',camera}
 ];
 const details=visibleAutoDetailSteps(d);
 assert.deepEqual(details,[781,793]);
 assert.deepEqual(validateVisibilityClose(d,details),d.visibilityClose);
 assert.throws(()=>validateVisibilityClose(d,[786]),/conflicts/);
 d.frames[1].why=why;
 assert.throws(()=>validateVisibilityClose(d,details),/shared camera hold/);
 d.frames[1].why=VISIBILITY_PAIR_WHY;d.visibilityClose.policy='unknown';
 assert.throws(()=>validateVisibilityClose(d,details),/declaration/);
 const old=director();old.sourceGroup.repSteps=[397,401,414,416];
 assert.deepEqual(visibleAutoDetailSteps(old),[397,401,414]);
});
