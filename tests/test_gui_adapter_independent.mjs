import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {verifyGuiEvidence,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
const require=createRequire(import.meta.url),sharp=require('sharp');
const digest=x=>createHash('sha256').update(x).digest('hex');
const buf=x=>Buffer.from(JSON.stringify(x));
const png=async color=>sharp({create:{width:16,height:16,channels:3,background:color}}).png().toBuffer();
const original=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]];
const faces=[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]];
const edges=[...new Set(faces.flatMap(f=>f.map((v,j)=>[v,f[(j+1)%4]].sort((a,b)=>a-b).join(','))))].map(s=>s.split(',').map(Number));
const sourceSha256=Object.fromEntries(['observer.py','reference.py','run_gui_proof.py'].map(n=>[n,digest(n)]));
const expected={software:'Blender',case:'cube-scale',step:1,operation:'S 0.25',blenderVersion:'5.2.3',buildHash:'abc12345',sessionNonce:'independent-test-only',sourceSha256};
const snapshot=(scale,monoNs,background=false)=>({version:expected.blenderVersion,buildHash:expected.buildHash,nonce:expected.sessionNonce,monoNs,background,active:'Cube',objects:[{
 source:'object_mesh',selected:true,name:'Cube',mode:'OBJECT',vertices:original,worldVertices:original.map(v=>v.map(x=>x*scale)),matrix:Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>i===j?(i===3?1:scale):0)),faces,edges,selectedVertices:[0],selectedEdges:[],selectedFaces:[]} ]});
function artifacts(r,images){const s=r.steps[0];return {'before.json':buf(s.before),'after.json':buf(s.after),'events.json':buf(s.inputEvents),'expected-scale.json':buf(s.expected),...images};}
async function fixture(){
 const images={'before.png':await png('#202020'),'after.png':await png('#404040')};
 const inputEvents=[['xdotool','key','s'],['xdotool','type','--delay','70','0.25'],['xdotool','key','Return']].map((argv,j)=>({command:'xdotool',argv,exitCode:0,monotonicNs:20+j*10,completedNs:21+j*10}));
 const r={result:'pass',schema:'bams.gui.evidence.v1',case:expected.case,sessionNonce:expected.sessionNonce,blenderVersion:expected.blenderVersion,buildHash:expected.buildHash,sourceSha256,steps:[{id:1,command:expected.operation,inputEvents,before:snapshot(1,10),after:snapshot(.25,100),expected:snapshot(.25,200,true),images:{before:{path:'before.png',sha256:digest(images['before.png'])},after:{path:'after.png',sha256:digest(images['after.png'])}}}]};
 // Synthetic fixture only: independent host-side image trust anchors are established from
 // the fixture images before receipt mutations, never from claims inside the receipt.
 const imagePins={beforeSha256:digest(images['before.png']),afterSha256:digest(images['after.png'])};
 return {r,images,imagePins};
}
function check(r,images,imagePins,anchor=digest(buf(r))){return verifyGuiEvidence({receiptBytes:buf(r),evidenceFiles:artifacts(r,images),expected:{...expected,...imagePins,receiptSha256:anchor}});}
test('synthetic control validates proof structure, but unbound claims cannot upgrade',async()=>{
 const {r,images,imagePins}=await fixture();
 const v=check(r,images,imagePins);assert(v);
 const exactContext={...expected,...imagePins,receiptSha256:digest(buf(r))};
 assert.equal(isTrustedGuiVerification(v,exactContext),true);
 assert.equal(isTrustedGuiVerification({...v},exactContext),false);
 assert.equal(isTrustedGuiVerification(JSON.parse(JSON.stringify(v)),exactContext),false);
 assert.equal(isTrustedGuiVerification(v,{...exactContext,software:'Arachne'}),false);
 assert.equal(isTrustedGuiVerification(v,{...exactContext,operation:'S 0.5'}),false);
 assert.equal(isTrustedGuiVerification(v,{...exactContext,step:2}),false);
 assert.equal(check(r,images,imagePins,'0'.repeat(64)),null);
 // Replaced raw screenshot bytes but receipt remains signed.
 assert.equal(check(r,{...images,'after.png':images['before.png']},imagePins),null);
 // Even a forged receipt whose own screenshot digest agrees with replacement
 // bytes is rejected against the immutable host-side screenshot digest.
 const q=structuredClone(r);q.steps[0].images.after.sha256=digest(images['before.png']);
 assert.equal(check(q,{...images,'after.png':images['before.png']},imagePins),null);
 assert.equal(check(r,images,{beforeSha256:imagePins.beforeSha256}),null);
});
test('even newly bound synthetic receipts cannot escape geometry/event/source checks',async()=>{
 const {r,images,imagePins}=await fixture();
 const controls=[
  x=>x.steps[0].inputEvents[1].argv[4]='0.5',
  x=>x.steps[0].inputEvents[2].completedNs=101,
  x=>x.steps[0].after.objects[0].worldVertices[0][0]=0,
  x=>x.steps[0].after.objects[0].selectedVertices=[1],
  x=>x.steps[0].after.background=true,
  x=>x.steps[0].expected.objects[0].matrix[0][0]=0.5,
  x=>x.sourceSha256['observer.py']='0'.repeat(64),
  x=>x.steps[0].after.nonce='wrong-run-token',
  x=>x.steps[0].after.objects[0].faces[0]=[3,1,2,0],
  x=>x.steps[0].after.objects[0].edges[0]=x.steps[0].after.objects[0].edges[1],
 ];
 for(const mutate of controls){const q=structuredClone(r);mutate(q);assert.equal(check(q,images,imagePins),null);}
});
