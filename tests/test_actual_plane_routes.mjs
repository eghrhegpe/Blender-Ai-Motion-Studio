/** Opt-in actual Blender exports + captured floating HUD evidence, not GUI input.
 * BAMS_PLANE_PROOFS is a JSON array of compose_blender_shared.py output dirs.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,verifyPlaneSurface} from '../scripts/bams_compiled_evidence.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const dirs=JSON.parse(process.env.BAMS_PLANE_PROOFS??'[]');
const skip=!dirs.length?'actual plane capture manifests required':false;
function load(dir){
 const host=JSON.parse(fs.readFileSync(path.join(dir,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(dir,p))]));
 return host.frames.map(e=>{
  const stem=path.join(dir,'raw','frame-'+String(e.frame).padStart(6,'0'));
  return {...shared,rawBytes:fs.readFileSync(stem+'.raw.png'),factsBytes:fs.readFileSync(stem+'.json'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...e.expected}};
 });
}
test('actual plane initial and later held frames prove menu and measured dimensions, not historical input',{skip},()=>{
 for(const dir of dirs)for(const input of load(dir)){
  const {verified:v,reason}=verifyCompiledBamsEvidence(input);
  assert(v,reason);assert.equal(v.operation,'PLANE');
  assert.equal(v.level,'equivalent-derived');assert.equal(v.scope,'等效推导 · 未实测');
  assert.deepEqual(v.keys,['Shift+A']);assert.deepEqual(v.sequence,['Shift+A','网格','平面']);
  assert.equal(v.dimension,'2 × 2 m');assert.equal(v.menu,'网格 › 平面');
 }
});
function corrupt(input,mutate){
 const data=JSON.parse(input.meshBytes),idx=input.expected.stepIndex;
 const obj=data[1][idx].at(-1),rows=data[0][obj[0]];
 mutate(rows,obj);
 const meshBytes=Buffer.from(JSON.stringify(data)),meshSha256=sha(meshBytes);
 const facts=JSON.parse(input.factsBytes);facts.source.meshSha256=meshSha256;
 const factsBytes=Buffer.from(JSON.stringify(facts));
 return {...input,meshBytes,factsBytes,expected:{...input.expected,meshSha256,factsSha256:sha(factsBytes)}};
}
test('re-bound plane endpoint errors reject before trusting the rendered receipt',{skip},()=>{
 for(const dir of dirs){
  const input=load(dir).at(-1);
  const bad=[
   [(r)=>{r[0][2]+=.01;},/plane vertices/],
   [(r)=>{[r[1],r[2]]=[r[2],r[1]];},/plane triangle area or upward winding/],
   [(r)=>{r[3]=r[0];r[4]=r[1];r[5]=r[2];},/plane vertices|plane triangles/],
   // Keep four corners and two nondegenerate triangles, but overlap across an edge.
   [(r)=>{const unique=[...new Map(r.map(p=>[JSON.stringify(p.slice(0,3)),p])).values()];const a=unique.find(p=>p[0]===-1&&p[1]===-1),b=unique.find(p=>p[0]===1&&p[1]===-1),c=unique.find(p=>p[0]===1&&p[1]===1),d=unique.find(p=>p[0]===-1&&p[1]===1);assert(a&&b&&c&&d);r.splice(0,6,a,b,c,a,b,d);},/plane triangles do not share the actual diagonal/],
   [(r,o)=>{o[1][0]+=.005;},/plane transform/]
  ];
  for(const [fn,reason] of bad){
   const out=verifyCompiledBamsEvidence(corrupt(input,fn));assert.equal(out.verified,null);assert.match(out.reason,reason);
  }
 }
});

test('plane geometry accepts either actual diagonal but rejects overlap, inversion and displacement',()=>{
 const corners=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]];
 const triangles=(ids,cursor=[0,0,0])=>ids.map(i=>corners[i].map((x,j)=>x+cursor[j]));
 for(const cursor of [[0,0,0],[.25,-.5,.75]]) for(const ids of [[0,1,2,0,2,3],[0,1,3,1,2,3]]) {
  assert.doesNotThrow(()=>verifyPlaneSurface(triangles(ids,cursor),cursor));
 }
 for(const ids of [[0,1,2,0,1,3],[0,2,1,0,2,3],[0,1,2,0,1,2],[0,1,2,0,3,3]]){
  assert.throws(()=>verifyPlaneSurface(triangles(ids),[0,0,0]),/plane/);
 }
 assert.throws(()=>verifyPlaneSurface(triangles([0,1,2,0,2,3],[0,0,.01]),[0,0,0]),/plane/);
});
