/** Actual desk linked duplicates: alias equivalence must survive rekeying.
 * same geometry with independent keys is not linked identity.
 */
import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import {createHash} from 'node:crypto';
const H=process.env.BAMS_LINKED_HOST_MANIFEST,R=process.env.BAMS_LINKED_RAW_DIRECTORY,A=process.env.ADAPTER;
const skip=!(H&&R)?'actual independently timed linked desk capture bundle required':false;
const mod=skip?null:await import(A?pathToFileURL(path.resolve(A)):new URL('../scripts/bams_compiled_evidence.mjs',import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
function inputs(){
 const host=JSON.parse(fs.readFileSync(H)),m=JSON.parse(fs.readFileSync(path.join(R,'manifest.json'))),records=new Map(m.frames.map(x=>[x.frame,x]));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(H),v))]));
 return host.frames.map(e=>{
  const stem=path.join(R,'frame-'+String(e.frame).padStart(6,'0')),factsBytes=fs.readFileSync(stem+'.json'),rawBytes=fs.readFileSync(stem+'.raw.png'),compiledStepBytes=fs.readFileSync(stem+'.compiled-step.json'),q=records.get(e.frame);
  assert.equal(sha(factsBytes),q.evidenceSha256);assert.equal(sha(rawBytes),q.rawSha256);
  return {...shared,factsBytes,rawBytes,compiledStepBytes,expected:{...host.expected,...e.expected}};
 });
}
test('actual linked duplicates preserve original alias partition and add only intended clone',{skip},()=>{
 const rows=inputs();assert.deepEqual(rows.map(r=>r.expected.stepIndex),[29,55,56]);
 for(const r of rows){
  const step=r.expected.stepIndex,mesh=JSON.parse(r.meshBytes),before=mesh[1][step-1],after=mesh[1][step],src=before.at(-1),dst=after.at(-1);
  const oldNames=before.map(o=>o[4]),newByName=new Map(after.map(o=>[o[4],o]));
  for(const a of before)for(const b of before)assert.equal(newByName.get(a[4])[0]===newByName.get(b[4])[0],a[0]===b[0],'original alias partition changed');
  const sourceGroup=before.filter(o=>o[0]===src[0]).map(o=>o[4]);
  assert.deepEqual(after.filter(o=>o[0]===dst[0]).map(o=>o[4]),[...sourceGroup,dst[4]]);
  const result=mod.verifyCompiledBamsEvidence(r);assert(result.verified,result.reason);
  assert.equal(result.verified.objectName,dst[4]);assert.equal(result.verified.sourceObjectName,src[4]);
  assert.equal(result.verified.keys[0],'Alt+D');assert.equal(result.verified.level,'equivalent-derived');assert(!result.verified.keys.includes('Shift+D'));
 }
});
function mutate(req,edit){
 const m=JSON.parse(req.meshBytes),f=JSON.parse(req.factsBytes);edit(m);
 const meshBytes=Buffer.from(JSON.stringify(m));f.source.meshSha256=sha(meshBytes);const factsBytes=Buffer.from(JSON.stringify(f));
 return mod.verifyCompiledBamsEvidence({...req,meshBytes,factsBytes,expected:{...req.expected,meshSha256:sha(meshBytes),factsSha256:sha(factsBytes)}});
}
test('rehashed linked alias split or detached clone are rejected even with identical geometry',{skip},()=>{
 const rows=inputs();
 for(const r of rows){
  const i=r.expected.stepIndex;
  const out=mutate(r,([pool,snaps])=>{const o=snaps[i].at(-1),k=o[0]+'-independent';pool[k]=structuredClone(pool[o[0]]);o[0]=k;});
  assert(!out.verified,'accepted linked clone with independent mesh key step '+i);
 }
 const r=rows.find(r=>r.expected.stepIndex===56);
 const out=mutate(r,([pool,snaps])=>{const old=snaps[56].find(x=>x[4]==='下层抽屉'),k=old[0]+'-independent-spectator';pool[k]=structuredClone(pool[old[0]]);old[0]=k;});
 assert(!out.verified,'accepted detached existing alias with same geometry');
});
