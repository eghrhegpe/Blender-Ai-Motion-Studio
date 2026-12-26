/** Real 15-step-course gate. No synthetic receipt is counted as GUI proof.
 * Required env: ADAPTER (absolute module), HOST (trusted SHA manifest), RAW (capture directory).
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const env={...process.env,HOST:process.env.HOST??process.env.BAMS_HOST_MANIFEST,RAW:process.env.RAW??process.env.BAMS_RAW_DIRECTORY}, sha=b=>createHash('sha256').update(b).digest('hex');
const skip=!(env.HOST&&env.RAW)?'actual captured source/host manifest required (opt-in)':false;
const mod=skip?null:await import(env.ADAPTER?pathToFileURL(path.resolve(env.ADAPTER)):new URL('../scripts/bams_compiled_evidence.mjs',import.meta.url));
const contract=[
 ['CYL',[],['Shift+A','网格','圆柱体','F9','顶点数','8','Enter']],
 ['S',['0.05'],['S','0.05','Enter']],
 ['APPLY',[],['Ctrl+A','缩放']],
 ['G',['Z','0.05'],['G','Z','0.05','Enter']],
 ['TAB',[],['Tab']],
 ['FACE',[],['3','单击面']],
 ['I',['0.003'],['I','0.003','Enter']],
 ['R',['X','10'],['R','X','10','Enter']],
 ['E',['Z','-0.082'],['E','Esc','G','Z','-0.082','Enter']],
 ['FACE',[],['3','单击面']],
 ['I',['0.008'],['I','0.008','Enter']],
 ['E',['Z','0.004'],['E','Esc','G','Z','0.004','Enter']],
 ['ALL',[],['A']],
 ['BEVEL',['0.0015','2'],['Ctrl+B','2段','0.0015','Enter']],
 ['EXIT',[],['Tab']],
];
let actual=[];
function load(){
 if(actual.length)return actual;
 const rows=[];const host=JSON.parse(fs.readFileSync(env.HOST)), rawm=JSON.parse(fs.readFileSync(path.join(env.RAW,'manifest.json'))),map=new Map(rawm.frames.map(q=>[q.frame,q]));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(path.dirname(env.HOST),p))]));
 for(const entry of host.frames){
  const m=map.get(entry.frame);assert(m,'host frame not in independently captured manifest');
  const stem='frame-'+String(entry.frame).padStart(6,'0'),read=ext=>fs.readFileSync(path.join(env.RAW,stem+ext));
  const files={...shared,rawBytes:read('.raw.png'),factsBytes:read('.json'),compiledStepBytes:read('.compiled-step.json')};
  const expected={...host.expected,...entry.expected};
  for(const [k,v] of Object.entries(files)){
   const name=k.replace('Bytes','Sha256'); if(!expected[name])continue;
   assert.equal(sha(v),expected[name],name+' host mismatch');
  }
  assert.equal(sha(files.rawBytes),m.rawSha256);
  assert.equal(sha(files.factsBytes),m.evidenceSha256);
  const facts=JSON.parse(files.factsBytes),idx=facts.step.index-1;
  const comp=JSON.parse(files.compiledBytes)[idx];const orig=JSON.parse(files.courseBytes).chapters.flatMap(ch=>ch.steps)[idx];
  assert.equal(idx+1,expected.stepIndex);assert(facts.timing.frame===entry.frame);
  const [cmd,args,seq]=contract[idx];
  assert.equal(facts.step.op,cmd);assert.equal(comp.op,cmd);
  assert.deepEqual(facts.step.args,args);assert.deepEqual(comp.args,args);
  assert.deepEqual(comp.keys.split(' → '),seq);assert.deepEqual(facts.step.keys,seq);
  assert.equal(orig.cmd,[cmd,...args].join(' '));assert.equal(facts.step.guiStatus,'candidate-not-executed');
  const semantic=o=>Object.fromEntries(Object.entries(o).filter(([k])=>!['view','view_dur','view_auto'].includes(k)));
  assert.deepEqual(semantic(JSON.parse(files.compiledStepBytes)),semantic(comp));
  if(idx===0){assert.equal(orig.vertices,8);assert.equal(comp.segments,8);}
  if(idx===5||idx===9){assert.equal(orig.normal,idx===5?'+Z':'-Z');assert.equal(comp.normal,orig.normal);}
  rows.push({input:{...files,expected},idx,facts,comp,orig,seq});
 }
 actual=rows;return actual;
}
test('all 15 genuine source steps, independently-bound compiler routes, no GUI promotion',{skip},()=>{
 const rows=load(), covered=new Set();
 for(const r of rows){
  const out=mod.verifyCompiledBamsEvidence(r.input);
  assert(out.verified,'step '+(r.idx+1)+': '+out.reason);
  const v=out.verified;covered.add(r.idx+1);
  assert.equal(v.stepIndex,r.idx+1);assert.equal(v.operation,r.comp.op);
  assert.equal(v.level,'equivalent-derived');assert.equal(v.scope,'等效推导 · 未实测');
  assert.deepEqual(v.sequence,r.seq);assert(mod.isTrustedCompiledBamsEvidence(v));assert(!mod.isTrustedCompiledBamsEvidence({...v}));
  // These are menu/mouse controls, NOT physical keyboard keycaps.
  assert(!v.keys.some(x=>['网格','圆柱体','顶点数','单击面','缩放','2段'].includes(x)));
 }
 assert.deepEqual([...covered].sort((a,b)=>a-b),Array.from({length:15},(_,i)=>i+1));
});
function mutateFact(row,fn){
 const facts=structuredClone(row.facts);fn(facts);const factsBytes=Buffer.from(JSON.stringify(facts));
 const input={...row.input,factsBytes,expected:{...row.input.expected,factsSha256:sha(factsBytes)}};
 return mod.verifyCompiledBamsEvidence(input);
}
test('all 15 steps fail closed on wrong receipt, GUI claim, synthetic alpha, or wrong compiler input',{skip},()=>{
 for(const r of load()){
  const prefix='step '+(r.idx+1)+': ';
  assert(!mod.verifyCompiledBamsEvidence({...r.input,expected:{...r.input.expected,rawSha256:'0'.repeat(64)}}).verified,prefix+'unbound raw passed');
  const controls=[
    f=>f.step.guiStatus='verified',
    f=>f.step.op='UNKNOWN',
    f=>f.step.keys=['F12'],
    f=>f.step.args=['99999'],
    f=>f.actualStepIndex=f.actualStepIndex===1?2:1,
    f=>f.colorMode='RGBA',
    f=>f.presentation.alpha=true,
    f=>f.snapshotIndex=(f.snapshotIndex+1)%16,
    f=>f.timing.frame+=1,
    f=>f.timing.sceneTime+=0.125,
    f=>f.axisGizmoRect=[-1,0,5,5],
  ];
  for(const fn of controls)assert(!mutateFact(r,fn).verified,prefix+String(fn));
  if(r.facts.selection)assert(!mutateFact(r,f=>f.selection.vertexCount+=1).verified,prefix+'selection count accepted');
  if(r.facts.actualPhase>=1.8&&r.facts.modelRect)assert(!mutateFact(r,f=>f.modelRect=[0,0,5,5]).verified,prefix+'stable model bounds accepted');
 }
});
test('a coordinated but unsupported operation from course, compiler and raw is not promoted',{skip},()=>{
 const r=load().find(q=>q.idx===13);assert(r);
 const input={...r.input,expected:{...r.input.expected}};
 const mutate=(key,fn)=>{let o=JSON.parse(input[key]);fn(o);input[key]=Buffer.from(JSON.stringify(o));input.expected[key.replace('Bytes','Sha256')]=sha(input[key]);};
 mutate('courseBytes',c=>c.chapters.flatMap(q=>q.steps)[13].cmd='UNKNOWN 0.0015 2');
 mutate('compiledBytes',c=>c[13].op='UNKNOWN');
 mutate('compiledStepBytes',c=>c.op='UNKNOWN');
 mutate('factsBytes',f=>{f.step.op='UNKNOWN';f.source.courseSha256=input.expected.courseSha256;f.source.compiledStepSha256=input.expected.compiledStepSha256;});
 const out=mod.verifyCompiledBamsEvidence(input);assert(!out.verified,'unknown source operation accepted');
});

test('actual per-operation endpoint counterexamples rejected even if source hashes are re-bound',{skip},()=>{
 const rows=load();const failures=[];
 for(const idx of Array.from({length:15},(_,i)=>i)){
  const row=rows.find(q=>q.idx===idx);const input={...row.input,expected:{...row.input.expected}},f=JSON.parse(input.factsBytes);
  let key='topologyBytes',edit;
  const op=row.comp.op;
  if(['CYL','S','APPLY','G'].includes(op)){
   key='meshBytes';edit=m=>{
    const obj=m[1][idx+1][0];
    if(op==='CYL')m[0][obj[0]][0][0]+=.3;
    else if(op==='G')obj[1][2]+=.01;
    else obj[3][0]*=1.5;
   };
  }else if(op==='TAB')edit=t=>t[idx]=null;
  else if(op==='EXIT')edit=t=>t[idx]=structuredClone(t[idx-1]);
  else if(op==='FACE')edit=t=>{const r=t[idx];r.sel[2]=[];};
  else if(['I','R','E'].includes(op))edit=t=>{const r=t[idx];r.v[r.sel[0][0]][0]+=.007;};
  else if(op==='ALL')edit=t=>t[idx].sel[0].pop();
  else if(op==='BEVEL')edit=t=>t[idx]=structuredClone(t[idx-1]);
  else throw Error('Unhandled op '+op);
  const data=JSON.parse(input[key]);edit(data);input[key]=Buffer.from(JSON.stringify(data));
  const digestKey=key.replace('Bytes','Sha256');input.expected[digestKey]=sha(input[key]);f.source[digestKey]=input.expected[digestKey];
  input.factsBytes=Buffer.from(JSON.stringify(f));input.expected.factsSha256=sha(input.factsBytes);
  const result=mod.verifyCompiledBamsEvidence(input);
  if(result.verified)failures.push([idx+1,op]);
 }
 assert.deepEqual(failures,[]);
});
