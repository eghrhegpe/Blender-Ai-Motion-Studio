/** test-suite: unit
 * Actual proof integration and negative controls. Supply explicit local
 * candidate root containing the two real one-frame wrapper outputs.
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,verifyVertexBevelEdge} from '../scripts/bams_compiled_evidence.mjs';
const root=process.env.BAMS_DETAIL_CONTRACT_ROOT;
const sha=b=>createHash('sha256').update(b).digest('hex');
const encode=x=>Buffer.from(JSON.stringify(x));
async function actual(name){
 const p=path.join(root,name==='visible'?'visible':'hidden');const host=JSON.parse(await fs.readFile(path.join(p,'trusted-host-manifest.json')));
 const entry=host.frames[0],stem='frame-'+String(entry.frame).padStart(6,'0'),raw=path.join(p,'raw');
 const source=path.join(root,(name==='visible'?'visible':'hidden')+'-input'),course=name==='visible'?'shelf':'hidden';
 const portable={courseBytes:path.join(source,course+'.json'),compiledBytes:path.join(p,'compiled_steps.json'),meshBytes:path.join(source,'output',course,'mesh.json'),topologyBytes:path.join(source,'output',course,'topology.json'),rendererBytes:new URL('../engine/film.py',import.meta.url),sceneBytes:new URL('../engine/scene.py',import.meta.url),lessonIrBytes:new URL('../engine/lesson_ir.py',import.meta.url)};
 const shared=Object.fromEntries(await Promise.all(Object.keys(host.files).map(async k=>[k,await fs.readFile(portable[k])])));
 return {...shared,factsBytes:await fs.readFile(path.join(raw,stem+'.json')),rawBytes:await fs.readFile(path.join(raw,stem+'.raw.png')),compiledStepBytes:await fs.readFile(path.join(raw,stem+'.compiled-step.json')),expected:{...host.expected,...entry.expected}};
}
function withFacts(input,mutate){const f=JSON.parse(input.factsBytes);mutate(f);const factsBytes=encode(f);return {...input,factsBytes,expected:{...input.expected,factsSha256:sha(factsBytes)}};}
function withProof(input,mutate){const e={...input.expected};const p=JSON.parse(e.detailProofText);mutate(p);e.detailProofText=JSON.stringify(p);e.detailProofSha256=sha(Buffer.from(e.detailProofText,'utf8'));return {...input,expected:e};}
function reject(input,reason){const r=verifyCompiledBamsEvidence(input);assert.equal(r.verified,null,r.reason);assert.match(r.reason,reason);}
test('no raw evidence or arbitrary bare status is accepted',()=>{assert.equal(verifyCompiledBamsEvidence({expected:{detailVisibilityMode:'selected-edge-v1'}}).verified,null);});
test('real visible edge and actual Blender full-occlusion suppression both pass', {skip:!root}, async()=>{
 const a=verifyCompiledBamsEvidence(await actual('visible')),b=verifyCompiledBamsEvidence(await actual('suppressed'));
 assert.ok(a.verified,a.reason);assert.ok(b.verified,b.reason);assert.equal(a.verified.detailVisibility.status,'visible');assert.ok(a.verified.detailRect);
 assert.equal(b.verified.detailVisibility.status,'suppressed');assert.equal(b.verified.detailVisibility.testedEdges,32);assert.equal(b.verified.detailRect,null);
});
test('real proof tamper controls reject even when forged JSON is rehashed', {skip:!root},async()=>{
 const a=await actual('visible'),b=await actual('suppressed');
 const removed={...b,expected:{...b.expected}};delete removed.expected.detailProofText;delete removed.expected.detailProofSha256;
 reject(removed,/missing or invalid independent detail proof/);
 reject(withFacts(a,f=>{f.detail=null;f.detailVisibility={status:'suppressed',reason:'no-verified-visible-selected-edge',candidateCount:20,testedEdges:1};}),/detail proof references different frame bytes/);
 reject(withFacts(b,f=>{delete f.detailVisibility;}),/detail proof references different frame bytes/);
 reject(withProof(b,p=>{p.frame++;}),/different frame bytes/);
 reject(withProof(b,p=>{p.source.detailModuleSha256='0'.repeat(64);}),/different source/);
 reject(withProof(b,p=>{p.checks[0].samples[1].status='visible';}),/first-hit contradiction/);
 reject(withProof(b,p=>{p.checks[0].samples.length=1;}),/invalid tested detail edge/);
 reject(withProof(b,p=>{p.checks[0].samples[2].world[0]+=.1;}),/samples are off/);
 reject(withProof(b,p=>{p.checks=[];}),/invalid independent detail outcome/);
 // Removing the opt-in mode and forging an old bare null is still rejected.
 const legacy=withFacts(b,f=>{delete f.source.detailVisibilityMode;delete f.detailVisibility;});
 delete legacy.expected.detailVisibilityMode;delete legacy.expected.detailProofText;delete legacy.expected.detailProofSha256;
 reject(legacy,/missing actual bevel detail/);
});

// The actual source-backed vertex-bevel rule is independently checked from
// pre/post cage coordinates, not a claimed edge selection.
const vbBefore={mode:'VERT',v:[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],e:[[0,1],[1,2],[2,3],[3,0]],f:[[0,1,2,3]],sel:[[0],[],[]]};
const vbAfter={mode:'VERT',v:[[.2,0,0],[1,0,0],[1,1,0],[0,1,0],[0,.2,0]],origins:[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,0]],e:[[0,1],[1,2],[2,3],[3,4],[4,0]],f:[[0,1,2,3,4]],sel:[[],[],[]]};
const vbCmd={op:'BEVEL',args:['.2','1','VERT']};
const vbCheck={edgeIndex:4,sourceVertexIndex:0,samples:[.25,.5,.75].map(f=>({world:[.2*f,.2*(1-f),0]}))};
test('vertex-bevel proof requires an actual post edge mapped to a unique old selected vertex',()=>{
 assert.doesNotThrow(()=>verifyVertexBevelEdge(vbCmd,vbBefore,vbAfter,1.8,vbCheck));
 for(const change of [
  (c,b,a,p)=>p.sourceVertexIndex=1,(c,b,a,p)=>p.edgeIndex=1,
  (c,b,a,p)=>p.samples.forEach(s=>s.world[0]+=.01),
  (c,b,a,p)=>b.sel[0]=[],(c,b,a,p)=>b.v.push([0,0,0]),
  (c,b,a,p)=>a.origins[4]=[0,1,0],(c,b,a,p)=>a.f=[],(c,b,a,p)=>c.args.pop()
 ]){const [c,b,a,p]=structuredClone([vbCmd,vbBefore,vbAfter,vbCheck]);change(c,b,a,p);assert.throws(()=>verifyVertexBevelEdge(c,b,a,1.8,p));}
 assert.throws(()=>verifyVertexBevelEdge(vbCmd,vbBefore,vbAfter,.4,vbCheck));
});
const vertexRoot=process.env.BAMS_VERTEX_DETAIL_PROOF;
test('actual sink final vertex-bevel frame stays programmatic and rehashed false origins reject',{skip:!vertexRoot},async()=>{
 const host=JSON.parse(await fs.readFile(path.join(vertexRoot,'trusted-host-manifest.json'))),entry=host.frames.at(-1);
 const shared=Object.fromEntries(await Promise.all(Object.entries(host.files).map(async([k,p])=>[k,await fs.readFile(path.resolve(vertexRoot,p))])));
 const stem=path.join(vertexRoot,'raw','frame-'+String(entry.frame).padStart(6,'0'));
 const req={...shared,factsBytes:await fs.readFile(stem+'.json'),rawBytes:await fs.readFile(stem+'.raw.png'),compiledStepBytes:await fs.readFile(stem+'.compiled-step.json'),expected:{...host.expected,...entry.expected}};
 const v=verifyCompiledBamsEvidence(req);assert.ok(v.verified,v.reason);assert.equal(v.verified.level,'recorded-programmatic');assert.equal(v.verified.detailVisibility.selectionSource,'vertex-bevel-origin');assert.deepEqual(v.verified.keys,[]);assert.equal(v.verified.dimension,'输入宽度 25 mm · 3 段 · 水槽');assert.equal(v.verified.recorded.compiledCommand,'BEVEL 0.025 3 VERT');assert.deepEqual(JSON.parse(req.factsBytes).selection.selectedEdges,[]);
 for(const change of [p=>p.checks.at(-1).sourceVertexIndex=(p.outcome.sourceVertexIndex+1)%4,p=>p.checks.at(-1).edgeIndex=(p.outcome.edgeIndex+1)%16,p=>p.checks.at(-1).samples.forEach(s=>s.world[0]+=.001)])reject(withProof(req,change),/vertex bevel/);
});
