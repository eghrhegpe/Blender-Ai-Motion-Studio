import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,verifyEdgeModeClear} from '../scripts/bams_compiled_evidence.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');

test('selection-only PRE must preserve cage and clear every selection',()=>{
 const pre={mode:'VERT',v:[[0,0,0],[1,0,0],[0,1,0]],e:[[0,1],[1,2],[2,0]],f:[[0,1,2]],sel:[[0,1,2],[0,1,2],[0]]};
 const post={...pre,mode:'EDGE',sel:[[],[],[]]};
 assert.doesNotThrow(()=>verifyEdgeModeClear(pre,post));
 for(const mutate of [
  a=>a.mode='VERT',a=>a.v[0][0]=.001,a=>a.e[0]=[1,2],a=>a.f[0].reverse(),
  a=>a.sel[0].push(0),a=>a.sel[1].push(0),a=>a.sel[2].push(0)
 ]){const a=structuredClone(post);mutate(a);assert.throws(()=>verifyEdgeModeClear(pre,a));}
});
const roots=(process.env.BAMS_PRE_PROOF_DIRS??'').split(path.delimiter).filter(Boolean);
test('real PRE frames from distinct courses and rehashed negative controls',{skip:roots.length<2?'two real course proof bundles required':false},()=>{
 let accepted=0;
 for(const root of roots){
  const host=JSON.parse(fs.readFileSync(path.join(root,'trusted-host-manifest.json')));
  const files=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(v)]));
  for(const entry of host.frames){
   const stem=path.join(root,'raw','frame-'+String(entry.frame).padStart(6,'0'));
   const req={...files,rawBytes:fs.readFileSync(stem+'.raw.png'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),factsBytes:fs.readFileSync(stem+'.json'),expected:{...host.expected,...entry.expected}};
   const got=verifyCompiledBamsEvidence(req);assert(got.verified,got.reason);
   assert.equal(got.verified.operation,'PRE');assert.equal(got.verified.level,'equivalent-derived');
   assert.deepEqual(got.verified.keys,['2','Alt+A']);assert.deepEqual(got.verified.topology.after.selected,[0,0,0]);
   accepted++;
  }
  const tail=host.frames.at(-1),idx=tail.expected.stepIndex-1,stem=path.join(root,'raw','frame-'+String(tail.frame).padStart(6,'0'));
  const req={...files,rawBytes:fs.readFileSync(stem+'.raw.png'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),factsBytes:fs.readFileSync(stem+'.json'),expected:{...host.expected,...tail.expected}};
  for(const mutate of [
   t=>t[idx].mode='VERT',
   t=>t[idx].sel[1].push(0),
   t=>t[idx].v[0][0]+=.001,
   t=>t[idx].f[0].reverse(),
  ]){
   const t=JSON.parse(files.topologyBytes);mutate(t);
   const topologyBytes=Buffer.from(JSON.stringify(t)),topologySha256=sha(topologyBytes);
   const facts=JSON.parse(req.factsBytes);facts.source.topologySha256=topologySha256;
   const factsBytes=Buffer.from(JSON.stringify(facts));
   assert.equal(verifyCompiledBamsEvidence({...req,topologyBytes,factsBytes,expected:{...req.expected,topologySha256,factsSha256:sha(factsBytes)}}).verified,null);
  }
 }
 assert(accepted>=6);
});
