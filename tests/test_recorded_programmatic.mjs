/** Capability unit tests always run. Actual proof tests use real compose output. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {declaredBamsRoute,openBoundaryExtrudeContext,verifyCompiledBamsEvidence,isTrustedCompiledBamsEvidence} from '../scripts/bams_compiled_evidence.mjs';
import {composeBamsRawFrame} from '../scripts/blender_dsl_floating_hud.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const proofDir=process.env.BAMS_RECORDED_PROOF;
const skip=proofDir?false:'actual chair proof required';
const step=(op,args=[],in_edit=false,extra={})=>({op,args,in_edit,...extra});
test('decide capability from compiled syntax only, never geometry failures',()=>{
 assert.equal(declaredBamsRoute([step('CUT',['1'],true)],0).level,'recorded-programmatic');
 assert.equal(declaredBamsRoute([step('S',['.02'],true)],0).level,'recorded-programmatic');
 assert.equal(declaredBamsRoute([step('S',['X','.02'],true)],0).level,'equivalent-derived');
 assert.equal(declaredBamsRoute([step('PIVOT',['CURSOR']),step('S',['X','.02'],true)],1).level,'recorded-programmatic');
 assert.equal(declaredBamsRoute([step('G',['Z','.2'],true)],0).level,'equivalent-derived');
 assert.equal(declaredBamsRoute([step('G',['Z','.2'],false)],0).level,'equivalent-derived');
 assert.equal(declaredBamsRoute([step('R',['Z','15'],false)],0).level,'recorded-programmatic');
 assert.equal(declaredBamsRoute([step('BEVEL',['.001','2'])],0).level,'equivalent-derived');
 assert.equal(declaredBamsRoute([step('BEVEL',['.001','2','VERT'])],0).level,'recorded-programmatic');
});
test('open boundary is selected by declared compiler context; reselection preserves face route',()=>{
 const E=step('E',['Z','-0.045'],true),cut=step('DELETE_FACE',[],true),face=step('FACE',[],true,{normal:'+Z'});
 const history=[cut,E,step('S',['XY','0.929'],true),step('TS',['0.20'],true),E];
 for(const i of [1,4]){assert.equal(openBoundaryExtrudeContext(history,i),true);assert.deepEqual(declaredBamsRoute(history,i),{level:'equivalent-derived',reason:null});}
 for(const h of [[face,E],[...history,face,E],[...history,face,step('I',['0.01'],true),E],[...history,step('EXIT',[],true),step('TAB',[],true),E],[...history,step('ALL',[],true),E]])assert.equal(openBoundaryExtrudeContext(h,h.length-1),false);
});
test('explicit multi-face and edge-loop scopes are declared before verification, and reset by selection',()=>{
 const single=step('FACE',[],true,{normal:'+X',near:[1,2,3]});
 const multi=step('FACE',[],true,{normal:'+X',near:[[1,2,3],[1,4,3]]});
 const edge=step('LOOP',[],true,{near:[1,2,3]});
 const E=step('E',['X','.045'],true),S=step('S',['Y','.82'],true),G=step('G',['Z','.01'],true);
 assert.equal(declaredBamsRoute([multi],0).reason,'multi-face-target-not-implemented');
 for(const h of [[multi,E],[multi,E,G,E]])assert.equal(declaredBamsRoute(h,h.length-1).reason,'multi-face-extrude-not-implemented');
 assert.equal(declaredBamsRoute([multi,E,G,S],3).reason,'multi-face-edit-scale-not-implemented');
 assert.equal(declaredBamsRoute([edge,G,E],2).reason,'edge-loop-extrude-not-implemented');
 // A fresh single-face/vertex selection cannot inherit a stale multi-scope.
 for(const h of [[multi,single,E],[multi,step('VERT',[],true),S],[edge,single,E],[multi,step('TAB',[],true),E]])
  assert.equal(declaredBamsRoute(h,h.length-1).level,'equivalent-derived');
 // Invalid or absent nested target shape is not an escape from verification.
 for(const near of [[[1,2,3]],[[1,2,3],[1,2]],[[1,2,3],[1,NaN,3]],null])
  assert.equal(declaredBamsRoute([step('FACE',[],true,{normal:'+X',near}),E],1).level,'equivalent-derived');
 // Actual extrusion from an explicitly deleted-face boundary remains equivalent.
 const boundary=[step('DELETE_FACE',[],true),E,G,E];
 assert.equal(declaredBamsRoute(boundary,3).level,'equivalent-derived');
});
function load(){
 const host=JSON.parse(fs.readFileSync(path.join(proofDir,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(proofDir,p))]));
 return host.frames.map(e=>{
  const stem=path.join(proofDir,'raw','frame-'+String(e.frame).padStart(6,'0'));
  return {...shared,rawBytes:fs.readFileSync(stem+'.raw.png'),factsBytes:fs.readFileSync(stem+'.json'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...e.expected}};
 });
}
function alterFacts(input,mutate){
 const facts=JSON.parse(input.factsBytes);mutate(facts);
 const factsBytes=Buffer.from(JSON.stringify(facts));
 return {...input,factsBytes,expected:{...input.expected,factsSha256:sha(factsBytes)}};
}
function sourceCorruption(input,key,mutate){
 const values=JSON.parse(input[key]);mutate(values);
 const b=Buffer.from(JSON.stringify(values)),field=key==='meshBytes'?'meshSha256':'topologySha256',digest=sha(b);
 const copy=alterFacts(input,f=>{f.source[field]=digest;});
 return {...copy,[key]:b,expected:{...copy.expected,[field]:digest}};
}
function rejects(input,reason){const r=verifyCompiledBamsEvidence(input);assert.equal(r.verified,null);assert.match(r.reason,reason);}
test('actual CUT and uniform S show bound operation parameters, while G retains equivalent keys',{skip},()=>{
 const inputs=load(),m=JSON.parse(fs.readFileSync(path.join(proofDir,'shared','manifest.json')));
 for(const [i,input] of inputs.entries()){
  const v=verifyCompiledBamsEvidence(input).verified;assert(v);assert(isTrustedCompiledBamsEvidence(v));assert(!isTrustedCompiledBamsEvidence({...v}));
  const f=m.frames[i];assert.equal(f.sourceStep,v.stepIndex);
  if(v.stepIndex===19){
   assert.equal(v.level,'equivalent-derived');assert.deepEqual(v.sequence,['G','Z','0.2','Enter']);assert(!v.recorded);
   continue;
  }
  assert([9,17].includes(v.stepIndex));assert.equal(v.level,'recorded-programmatic');assert.equal(v.label,'程序化操作');assert.deepEqual(v.keys,[]);assert.deepEqual(v.sequence,[]);
  assert.equal(v.recorded.compiledCommand,v.stepIndex===9?'CUT 1':'S 0.02');
  assert(v.dimension.includes(v.objectName));assert.equal(f.hud.hasHistoricalKeys,false);assert.deepEqual(f.hud.compiledSequence,[]);
  assert(!f.hud.popups.some(p=>p.kind==='keys'));assert(f.hud.recorded&&f.hud.programmaticFrameSha256);
 }
 assert.deepEqual(m.evidenceLevels.counts.steps,{'recorded-programmatic':2,'equivalent-derived':1});
});
test('all contradictory recorded source and raw facts reject despite re-bound fact digests',{skip},()=>{
 const input=load().find(x=>x.expected.stepIndex===9);
 for(const [mut,reason] of [
  [f=>{f.step.op='G';},/raw lesson_ir/],
  [f=>{f.step.args=['999'];},/raw lesson_ir/],
  [f=>{f.step.title='forged';},/raw lesson_ir/],
  [f=>{f.step.keys=['Fake'];},/raw lesson_ir/],
  [f=>{f.step.index++;},/wrong real step/],
  [f=>{f.snapshotIndex++;},/independent lesson_ir timeline/],
  [f=>{f.objectNames[0]='forged';},/object identities/],
  [f=>{f.selection.vertexCount++;},/recorded selection/],
  [f=>{f.camera.zoom*=1.01;},/recorded camera/],
  [f=>{f.modelRect[0]+=10;},/recorded model projection/],
  [f=>{f.source.courseSha256='0'.repeat(64);},/render binding mismatch/]
 ])rejects(alterFacts(input,mut),reason);
 const badRaw=Buffer.from(input.rawBytes);badRaw[20]^=1;rejects({...input,rawBytes:badRaw},/host binding mismatch rawSha256/);
 const missing={...input.expected};delete missing.programmaticFrameText;rejects({...input,expected:missing},/programmatic frame receipt/);
 const rec=JSON.parse(input.expected.programmaticFrameText);rec.selection.vertexCount++;
 const text=JSON.stringify(rec);
 rejects({...input,expected:{...input.expected,programmaticFrameText:text}},/programmatic frame receipt/);
 rejects({...input,expected:{...input.expected,programmaticFrameText:text,programmaticFrameSha256:sha(Buffer.from(text))}},/recorded selection/);
});
test('declared G contradiction is never downgraded even when a recorded frame receipt is supplied',{skip},()=>{
 const inputs=load(),g=inputs.find(x=>x.expected.stepIndex===19),cut=inputs.find(x=>x.expected.stepIndex===9);
 const bad=sourceCorruption(g,'topologyBytes',t=>{t[g.expected.stepIndex-1].v[0][0]+=.01;});
 rejects({...bad,expected:{...bad.expected,programmaticFrameText:cut.expected.programmaticFrameText,programmaticFrameSha256:cut.expected.programmaticFrameSha256}},/edit move selected or unselected vertex delta mismatch/);
 const bystander=sourceCorruption(g,'meshBytes',m=>{m[1][g.expected.stepIndex][0][1][0]+=.01;});rejects(bystander,/bystander/);
});
test('actual compositor checks decoded RGB digest before placing a programmatic HUD',{skip:skip||!process.env.BAMS_V8_VISUALS},async()=>{
 const input=load().find(x=>x.expected.stepIndex===9);
 const {overlay}=await import(pathToFileURL(path.resolve(process.env.BAMS_V8_VISUALS)));
 const bad=alterFacts(input,f=>{f.source.rawPixelSha256='0'.repeat(64);});
 await assert.rejects(composeBamsRawFrame({overlay,...bad}),/RGB pixel digest mismatch/);
});

const migrationProofs=JSON.parse(process.env.BAMS_MIGRATION_PROOFS??'{}');
test('actual multi-face/edge-loop scope preserves source-only evidence and rejects narrowed selections',
 {skip:!migrationProofs['tshirt-d']?'actual tshirt-d composed frames required':false},()=>{
 const dir=migrationProofs['tshirt-d'];
 const host=JSON.parse(fs.readFileSync(path.join(dir,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(dir,p))]));
 const scopes=new Map([[27,'edge-loop-extrude-not-implemented'],[34,'multi-face-target-not-implemented'],
   [35,'multi-face-extrude-not-implemented'],[37,'multi-face-extrude-not-implemented'],
   [39,'multi-face-edit-scale-not-implemented'],[40,'multi-face-edit-scale-not-implemented'],[41,'multi-face-extrude-not-implemented']]);
 const found=new Set();
 for(const row of host.frames){
  const stem=path.join(dir,'raw','frame-'+String(row.frame).padStart(6,'0'));
  const input={...shared,rawBytes:fs.readFileSync(stem+'.raw.png'),factsBytes:fs.readFileSync(stem+'.json'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...row.expected}};
  const n=input.expected.stepIndex;
  if(!scopes.has(n))continue;
  found.add(n);
  const out=verifyCompiledBamsEvidence(input);
  assert(out.verified,'step '+n+': '+out.reason);
  assert.equal(out.verified.level,'recorded-programmatic');
  assert.equal(out.verified.recorded.reason,scopes.get(n));
  assert.deepEqual(out.verified.keys,[]);
  const corrupted=sourceCorruption(input,'topologyBytes',values=>{
   const t=values[n===34?n-1:n-2];
   if(n===27)t.sel[1]=[];else t.sel[2]=t.sel[2].slice(0,1);
  });
  rejects(corrupted,/source (operation|target) lacks/);
 }
 assert.deepEqual(found,new Set(scopes.keys()));
});

test('actual cup legacy bevel hint is accepted only with canonical sequence and source geometry',
 {skip:!migrationProofs.cup?'actual cup composed frame required':false},()=>{
 const dir=migrationProofs.cup;
 const host=JSON.parse(fs.readFileSync(path.join(dir,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(dir,p))]));
 const row=host.frames.find(r=>r.expected.stepIndex===12);assert(row);
 const stem=path.join(dir,'raw','frame-'+String(row.frame).padStart(6,'0'));
 const input={...shared,rawBytes:fs.readFileSync(stem+'.raw.png'),factsBytes:fs.readFileSync(stem+'.json'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...row.expected}};
 const out=verifyCompiledBamsEvidence(input);
 assert(out.verified,out.reason);
 assert.equal(out.verified.level,'equivalent-derived');
 assert.deepEqual(out.verified.sequence,['Ctrl+B','3段','0.06','Enter']);
 assert.equal(out.verified.dimension,'倒角 60 mm · 3段');
 // Rebound source with a conflicting sequence must fail rather than being
 // downgraded because the old lesson has a less specific hint.
 const rows=JSON.parse(input.compiledBytes);rows[11].keys='Ctrl+B → 2段 → 0.06 → Enter';
 const compiledBytes=Buffer.from(JSON.stringify(rows));
 rejects({...input,compiledBytes,expected:{...input.expected,compiledSha256:sha(compiledBytes)}},/bevel route mismatch/);
});
