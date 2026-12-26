/** Actual independently compiled source + Blender snapshots, using current
 * trusted host (not synthetic GUI). 31-step shelf regression.
 */
import test from 'node:test';import assert from 'node:assert/strict';
import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import {createHash} from 'node:crypto';
const H=process.env.BAMS_SHELF_HOST_MANIFEST,R=process.env.BAMS_SHELF_RAW_DIRECTORY,A=process.env.ADAPTER;
const skip=!(H&&R)?'actual independently timed shelf host/raw bundle required':false;
const mod=skip?null:await import(A?pathToFileURL(path.resolve(A)):new URL('../scripts/bams_compiled_evidence.mjs',import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
const cmds='ADD|S X 0.01|S Y 0.15|S Z 0.6|APPLY|G Z 0.6|G X -0.39|D X 0.78|ADD|S X 0.38|S Y 0.14|S Z 0.01|APPLY|G Z 0.11|TAB|FACE|BOUNDARY|BEVEL 0.004 2|CLEAR|EXIT|D Z 0.49|D Z 0.49|ADD|G X 1.3|S X 0.38|S Y 0.005|S Z 0.6|APPLY|G Z 0.6|G X -1.3|G Y 0.145'.split('|');
const keysFor=(cmd,args)=>({ADD:['Shift+A','网格','立方体'],APPLY:['Ctrl+A','缩放'],TAB:['Tab'],FACE:['3','单击面'],BOUNDARY:['2'],CLEAR:['Alt+A'],EXIT:['Tab'],BEVEL:['Ctrl+B',args[1]+'段',args[0],'Enter'],D:['Shift+D',...args,'Enter'],S:['S',...args,'Enter'],G:['G',...args,'Enter']}[cmd]);
let rowsCache;
function readActual(){
 if(rowsCache)return rowsCache;
 const host=JSON.parse(fs.readFileSync(H)),raw=JSON.parse(fs.readFileSync(path.join(R,'manifest.json'))),lookup=new Map(raw.frames.map(r=>[r.frame,r]));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(H),v))]));
 const course=JSON.parse(shared.courseBytes),compiled=JSON.parse(shared.compiledBytes),mesh=JSON.parse(shared.meshBytes),orig=course.chapters.flatMap(c=>c.steps);assert.deepEqual(orig.map(x=>x.cmd),cmds);
 const semantics=x=>Object.fromEntries(Object.entries(x).filter(([k])=>!['view','view_dur','view_auto'].includes(k)));
 rowsCache=host.frames.map(entry=>{
  const stem=path.join(R,'frame-'+String(entry.frame).padStart(6,'0')),m=lookup.get(entry.frame);
  const req={...shared,factsBytes:fs.readFileSync(stem+'.json'),rawBytes:fs.readFileSync(stem+'.raw.png'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...entry.expected}};
  const f=JSON.parse(req.factsBytes),i=f.step.index-1,c=compiled[i],o=orig[i],[op,...args]=cmds[i].split(' '),seq=keysFor(op,args);
  for(const [k,v] of Object.entries(req))if(k.endsWith('Bytes')&&req.expected[k.replace('Bytes','Sha256')])assert.equal(sha(v),req.expected[k.replace('Bytes','Sha256')]);
  assert.equal(sha(req.rawBytes),m.rawSha256);assert.equal(sha(req.factsBytes),m.evidenceSha256);
  assert.deepEqual(semantics(c),semantics(JSON.parse(req.compiledStepBytes)));
  assert.equal(c.op,op);assert.deepEqual(c.args,args);assert.deepEqual(c.keys.split(' → '),seq);assert.deepEqual(f.step.keys,seq);
  assert.equal(f.step.guiStatus,'candidate-not-executed');assert.equal(f.actualStepIndex,i+1);
  const before=mesh[1][i],after=mesh[1][i+1],old=before.at(-1)?.[4]??null,active=after.at(-1)[4];
  const bystanders=before.filter(x=>op==='D'||x[4]!==active).map(x=>x[4]);
  return {req,f,i,op,c,o,seq,before,after,old,active,bystanders,pool:mesh[0]};
 });return rowsCache;
}
test('all real shelf source steps verify derived routes, stable target and spectator identities',{skip},()=>{
 const rows=readActual(),seen=new Set();for(const r of rows){
  const q=mod.verifyCompiledBamsEvidence(r.req);assert(q.verified,'step '+(r.i+1)+' '+q.reason);const v=q.verified;
  assert.equal(v.stepIndex,r.i+1);assert.equal(v.operation,r.op);assert.equal(v.level,'equivalent-derived');
  assert.deepEqual(v.sequence,r.seq);assert.equal(v.scope,'等效推导 · 未实测');assert(!v.keys.some(k=>['网格','立方体','缩放','单击面','2段'].includes(k)));
  assert(mod.isTrustedCompiledBamsEvidence(v));assert(!mod.isTrustedCompiledBamsEvidence({...v}));
  // The route must expose independently known actual IDs, not aggregate named meshes.
  const ids=v.geometryObjects;assert(ids,'missing per-object proof details');assert.equal(ids.activeAfter,r.active);
  assert.equal(ids.activeBefore,r.old);assert.deepEqual([...ids.bystanders].sort(),r.bystanders.sort());
  assert.equal(v.objectName,r.active);assert.equal(v.objectPresent,r.f.objectNames.includes(r.active));assert.equal(v.multipleObjects,true);
  assert.equal(v.sourceObjectName,r.op==='D'?r.old:null);
  if(r.op==='S'){
   const axis='XYZ'.indexOf(r.c.args[0]),a=r.after.at(-1);
   assert(a[2].every(v=>v===0),'reference not axis aligned');
   const vals=r.pool[a[0]].map(row=>row[axis]*a[3][axis]+a[1][axis]);
   const span=(Math.max(...vals)-Math.min(...vals))*1000;
   const n=Number(span.toFixed(4));const text=r.c.args[0]+' 轴 × '+Number(r.c.args[1])+' · '+r.c.args[0]+' '+n+' mm';
   assert.equal(v.dimension,text,'computed actual endpoint dimension differs');
   assert(v.dimensionBasis.includes('measured active-object endpoint extent'));
  }
  seen.add(r.i+1);
 }assert.deepEqual([...seen].sort((a,b)=>a-b),Array.from({length:31},(_,i)=>i+1));
});
function mutate(row,key,fn){
 const req={...row.req,expected:{...row.req.expected}},f=JSON.parse(req.factsBytes),o=JSON.parse(req[key]);fn(o);
 req[key]=Buffer.from(JSON.stringify(o));const k=key.replace('Bytes','Sha256');req.expected[k]=sha(req[key]);f.source[k]=req.expected[k];
 req.factsBytes=Buffer.from(JSON.stringify(f));req.expected.factsSha256=sha(req.factsBytes);return mod.verifyCompiledBamsEvidence(req);
}
test('all real shelf operations with spectators reject rehashed bystander transform and mesh changes',{skip},()=>{
 const rows=readActual().filter((r,i,a)=>a.findIndex(q=>q.i===r.i)===i);let n=0;
 for(const r of rows)if(r.bystanders.length){
  for(const variant of ['transform','mesh']){
   const res=mutate(r,'meshBytes',m=>{const obj=m[1][r.i+1].find(x=>x[4]===r.bystanders[0]);assert(obj);
     if(variant==='transform')obj[1][0]+=.001;
     else{let k='negative-'+r.i;m[0][k]=structuredClone(m[0][obj[0]]);obj[0]=k;m[0][k][0][0]+=.001;}});
   assert(!res.verified,'step '+(r.i+1)+' accepted mutated spectator '+variant);n++;
  }
 }assert(n>=48);
});
test('edge selection, clear, clone identity and independent timing controls reject',{skip},()=>{
 const rows=readActual();const step=i=>rows.find(r=>r.i===i-1);
 for(const [i,key,change] of [
  [8,'meshBytes',m=>{const a=m[1][8];[a[0][4],a[1][4]]=[a[1][4],a[0][4]];}],
  [8,'meshBytes',m=>m[1][8].at(-1)[1][0]+=.01],
  [8,'meshBytes',m=>m[1][8].at(-1)[0]=m[1][8][0][0]], // independent D must not silently be linked
  [17,'topologyBytes',t=>{const r=t[16],s=r.sel[1];s[0]=r.e.findIndex((_,i)=>!s.includes(i));}],
  [19,'topologyBytes',t=>t[18].sel[0].push(0)],
  [19,'topologyBytes',t=>t[18].mode='FACE'],
 ]){
  const q=mutate(step(i),key,change);assert(!q.verified,'accepted deliberate source mutation step '+i);
 }
 const r=step(18),req={...r.req,expected:{...r.req.expected}};delete req.expected.timing;assert(!mod.verifyCompiledBamsEvidence(req).verified);
});
test('raw identities, timing source and derived/GUI boundary fail closed even after rehash',{skip},()=>{
 const rows=readActual(),unique=rows.filter((r,i,a)=>a.findIndex(q=>q.i===r.i)===i);
 for(const r of unique){
  for(const fn of [
   f=>f.objectNames.push('伪物体'),
   f=>f.step.guiStatus='executed',
   f=>f.step.keys=['F12'],
   f=>f.step.op='UNKNOWN',
   f=>f.snapshotIndex=(f.snapshotIndex+1)%32,
   f=>f.timing.cueIndex=99
  ]){
   const f=structuredClone(r.f);fn(f);const factsBytes=Buffer.from(JSON.stringify(f));
   const out=mod.verifyCompiledBamsEvidence({...r.req,factsBytes,expected:{...r.req.expected,factsSha256:sha(factsBytes)}});
   assert(!out.verified,'source step '+(r.i+1)+' accepted raw mutation '+fn.toString());
  }
 }
});
