/** Actual desk edit-S endpoints plus trusted raw capture, not GUI input. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
const H=process.env.BAMS_DESK_HOST_MANIFEST,R=process.env.BAMS_DESK_RAW_DIRECTORY;
const skip=!(H&&R)?'actual desk independently timed host and raw capture required':false;
const mod=skip?null:await import(new URL('../scripts/bams_compiled_evidence.mjs',import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
const editSteps=[3,4,5,14,15,16,39,40,41];
function load(){
 const host=JSON.parse(fs.readFileSync(H)),raw=JSON.parse(fs.readFileSync(path.join(R,'manifest.json'))),map=new Map(raw.frames.map(x=>[x.frame,x]));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(H),v))]));
 const course=JSON.parse(shared.courseBytes),compiled=JSON.parse(shared.compiledBytes),mesh=JSON.parse(shared.meshBytes),top=JSON.parse(shared.topologyBytes);
 const orig=course.chapters.flatMap(c=>c.steps);assert.equal(orig.length,57);
 return host.frames.filter(e=>editSteps.includes(e.expected.stepIndex)).map(e=>{
  const stem=path.join(R,'frame-'+String(e.frame).padStart(6,'0')),factsBytes=fs.readFileSync(stem+'.json'),rawBytes=fs.readFileSync(stem+'.raw.png'),compiledStepBytes=fs.readFileSync(stem+'.compiled-step.json'),row=map.get(e.frame);
  assert.equal(sha(factsBytes),row.evidenceSha256);assert.equal(sha(rawBytes),row.rawSha256);
  const f=JSON.parse(factsBytes),i=e.expected.stepIndex,c=compiled[i-1],step=orig[i-1];assert(c.in_edit&&c.op==='S');
  assert.equal(step.cmd,'S '+c.args.join(' '));assert.deepEqual(f.step.keys,['S',...c.args,'Enter']);
  const pre=mesh[1][i-1].at(-1),post=mesh[1][i].at(-1);
  const t0=top[i-2],t1=top[i-1];assert.equal(t0.sel[0].length,t0.v.length);
  const k='XYZ'.indexOf(c.args[0]),factor=Number(c.args[1]),median=t0.v.reduce((s,v)=>s+v[k],0)/t0.v.length,span=Math.max(...t1.v.map(v=>v[k]))-Math.min(...t1.v.map(v=>v[k]));
  return {req:{...shared,factsBytes,rawBytes,compiledStepBytes,expected:{...host.expected,...e.expected}},f,i,k,factor,median,span,pre,post,c};
 });
}
test('all nine actual edit S routes bound to selected-vertex median endpoint geometry',{skip},()=>{
 const rows=load(),seen=new Set();
 for(const r of rows){
  const result=mod.verifyCompiledBamsEvidence(r.req);assert(result.verified,'step '+r.i+' '+result.reason);const v=result.verified;
  assert.equal(v.stepIndex,r.i);assert.equal(v.operation,'S');assert.equal(v.level,'equivalent-derived');assert.equal(v.scope,'等效推导 · 未实测');
  assert.equal(v.objectName,r.post[4]);assert.equal(v.geometryObjects.activeBefore,r.pre[4]);assert.equal(v.geometryObjects.activeAfter,r.post[4]);
  assert(v.dimension.includes(r.c.args[0]+' '+Number((r.span*1000).toFixed(4))+' mm'),'wrong endpoint dimension '+v.dimension);
  assert.deepEqual(v.keys,['S',...r.c.args,'Enter']);assert(mod.isTrustedCompiledBamsEvidence(v));assert(!mod.isTrustedCompiledBamsEvidence({...v}));
  seen.add(r.i);
 }assert.deepEqual([...seen].sort((a,b)=>a-b),editSteps);
});
function mutate(row,fn){
 const input={...row.req,expected:{...row.req.expected}},data={mesh:JSON.parse(input.meshBytes),top:JSON.parse(input.topologyBytes),facts:JSON.parse(input.factsBytes)};
 fn(data);input.meshBytes=Buffer.from(JSON.stringify(data.mesh));input.topologyBytes=Buffer.from(JSON.stringify(data.top));
 for(const k of ['mesh','topology']){
  const digest=sha(input[k+'Bytes']);input.expected[k+'Sha256']=digest;data.facts.source[k+'Sha256']=digest;
 }
 input.factsBytes=Buffer.from(JSON.stringify(data.facts));input.expected.factsSha256=sha(input.factsBytes);
 return mod.verifyCompiledBamsEvidence(input);
}
test('coherently rehashed wrong pivot, partial selection and spectator aliases fail closed',{skip},()=>{
 const rows=load(),unique=rows.filter((r,i,a)=>a.findIndex(x=>x.i===r.i)===i);
 for(const r of unique){
  const badPivot=mutate(r,d=>{
   const [pool,snaps]=d.mesh,obj=snaps[r.i].at(-1),key=obj[0]+'-wrong-pivot';pool[key]=structuredClone(pool[obj[0]]);obj[0]=key;
   const delta=(1-r.factor)*.1;
   for(const p of pool[key])p[r.k]+=delta;
   for(const p of d.top[r.i-1].v)p[r.k]+=delta;
  });assert(!badPivot.verified,'accepted coherent wrong pivot step '+r.i);
  const partial=mutate(r,d=>{d.top[r.i-2].sel[0].pop();d.top[r.i-1].sel[0].pop();});assert(!partial.verified,'accepted partial selection step '+r.i);
 }
 const r=unique.find(x=>x.i===39);assert(r);
 const badAlias=mutate(r,d=>{
  const [pool,snaps]=d.mesh,p=snaps[39].find(o=>o[4]==='左后桌腿'),key=p[0]+'-detach';pool[key]=structuredClone(pool[p[0]]);p[0]=key;
 });assert(!badAlias.verified,'accepted linked bystander detached with identical geometry');
});
