import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,isTrustedCompiledBamsEvidence,prepareCompiledBamsSource,verifyEditModeTransition} from '../scripts/bams_compiled_evidence.mjs';
import {composeBamsRawFrame} from '../scripts/blender_dsl_floating_hud.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const enabled=!!(process.env.BAMS_HOST_MANIFEST&&process.env.BAMS_RAW_DIRECTORY&&process.env.V8_OVERLAY_TEST);
async function actual(i){
 const file=process.env.BAMS_HOST_MANIFEST,host=JSON.parse(await fs.readFile(file)),entries=host.frames.filter(q=>q.expected.stepIndex===14),entry=entries[i===0?0:entries.length-1];assert(entry,'actual BEVEL host required');
 const req=Object.fromEntries(await Promise.all(Object.entries(host.files).map(async([k,v])=>[k,await fs.readFile(path.resolve(path.dirname(file),v))])));
 const stem=path.join(process.env.BAMS_RAW_DIRECTORY,'frame-'+String(entry.frame).padStart(6,'0'));
 return {...req,factsBytes:await fs.readFile(stem+'.json'),rawBytes:await fs.readFile(stem+'.raw.png'),compiledStepBytes:await fs.readFile(stem+'.compiled-step.json'),expected:{...host.expected,...entry.expected}};
}
test('no source proof cannot be branded, serialized flags not trusted',()=>{
 assert.equal(verifyCompiledBamsEvidence({}).verified,null);
 assert.equal(isTrustedCompiledBamsEvidence({kind:'bams-equivalent-derived',keys:['Ctrl+B','G'],level:'equivalent-derived'}),false);
});
test('actual compiled before/after input verifies and current keyboard focus follows source cue without false confirmed GUI appearance', {skip:!enabled}, async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 let staticHeader=null;
 for(const i of [0,2]){
  const req=await actual(i),v=verifyCompiledBamsEvidence(req);assert.ok(v.verified,v.reason);
  assert.equal(isTrustedCompiledBamsEvidence(v.verified),true);
  assert(!isTrustedCompiledBamsEvidence({...v.verified}));
  assert.deepEqual(v.verified.keys,['Ctrl+B','0.0015','Enter']);
  assert.deepEqual(v.verified.sequence,['Ctrl+B','2段','0.0015','Enter']);
  assert.equal(v.verified.dimension,'倒角 1.5 mm · 两段');
  assert.deepEqual(v.verified.topology.before,{vertices:48,edges:88,faces:42,selected:[48,88,42]});
  assert.deepEqual(v.verified.topology.after,{vertices:400,edges:792,faces:394,selected:[400,792,394]});
  const {svg,evidence}=await composeBamsRawFrame({overlay,...req});const xml=String(svg);
  assert.equal(evidence.width,960);assert.equal(evidence.height,810);assert.deepEqual(evidence.logicalCanvas,[960,810]);
  assert.equal(evidence.hud.level,'equivalent-derived');assert.equal(evidence.hud.hasHistoricalKeys,false);
  assert.deepEqual(evidence.hud.header,{title:'八角笔筒',credit:'Blender · BAMS',theme:'网格造形 / 建模练习',operation:'',status:'',keys:[],cue:'',detail:'',value:''});
  const prefix=xml.slice(0,xml.indexOf('<rect width="960" height="44" x="0" y="766"'));
  if(staticHeader!==null)assert.equal(prefix,staticHeader);else staticHeader=prefix;
  assert(!prefix.includes('倒角')&&!prefix.includes('等效推导'));
  assert(xml.includes('倒角 · 等效推导'));assert(xml.includes('Ctrl+B 后滚轮调至 2 段'));assert(xml.includes('宽度 1.5 mm · 两段'));
  assert.equal(evidence.hud.popups.length,2);assert(evidence.hud.popups.every(x=>x.anchor===null&&x.mode==='floating-card'));
  for(const key of ['Ctrl+B','0.0015','Enter'])assert(xml.includes('>'+key+'</text>'),key);
  assert(!xml.includes('>2段</text>'));assert(!xml.includes('>已实测</text>'));const key=evidence.hud.popups.find(x=>x.kind==='keys'),cue=JSON.parse(req.factsBytes).timing.cueIndex;
  const focus=[0,2,3].indexOf(cue);assert.equal(key.focusIndex,focus);
  assert.equal((xml.match(/fill="#99f0dc"/g)||[]).length,focus>=0?1:0);
  assert(!xml.includes('fill="#78dcc5"'));
  assert(evidence.hud.headerBackdrop.minAfter>=4.5&&evidence.hud.headerBackdrop.maxY<=70&&evidence.hud.headerBackdrop.glyphMaxY<=42);
 }
});
test('actual source negative controls reject even rehashed conflicting facts', {skip:!enabled}, async()=>{
 const req=await actual(2);
 for(const mutate of [
  f=>f.step.args[0]='0.02', f=>f.step.keys[0]='G', f=>f.step.hints[1]='按2键',
  f=>f.step.guiStatus='executed',f=>f.step.index=13,f=>f.snapshotIndex=13,
  f=>f.selection.selectedVertices.pop(), f=>f.selection.faceCount=1,
  f=>f.presentation.alpha=true, f=>f.colorMode='RGBA',f=>f.presentation.oldLessonPanel=true,
  f=>f.camera.zoom*=2,f=>f.modelRect=[0,0,959,809],f=>f.axisGizmoRect=null,
  f=>f.detail.label='倒角 1.5 mm',f=>f.detail.targetScreen[1]+=20
 ]){
  const facts=JSON.parse(req.factsBytes);mutate(facts);
  const changed=Buffer.from(JSON.stringify(facts)),result=verifyCompiledBamsEvidence({...req,factsBytes:changed,expected:{...req.expected,factsSha256:sha(changed)}});
  assert.equal(result.verified,null,mutate.toString());
 }
 for(const key of ['rawBytes','courseBytes','compiledBytes','compiledStepBytes','meshBytes','topologyBytes','rendererBytes','sceneBytes','lessonIrBytes'])
  assert.equal(verifyCompiledBamsEvidence({...req,[key]:Buffer.from('wrong')}).verified,null,key);
});

const bytes=x=>Buffer.from(JSON.stringify(x));
const sourceKeys={courseSha256:'courseBytes',compiledSha256:'compiledBytes',meshSha256:'meshBytes',topologySha256:'topologyBytes',rendererSha256:'rendererBytes',sceneSha256:'sceneBytes',lessonIrSha256:'lessonIrBytes'};
const wire=()=>({mode:'WIRE',target:null,v:[[0,0,0],[1,0,0],[0,1,0]],e:[[0,1],[1,2],[2,0]],f:[],sel:[[],[],[]]});
function input(record){
 const c={op:'CIRC',args:[]};
 const data={courseBytes:bytes({chapters:[{steps:[{cmd:'CIRC'}]}]}),compiledBytes:bytes([c]),meshBytes:bytes([{},[[],[]]]),topologyBytes:bytes([record]),rendererBytes:bytes('renderer'),sceneBytes:bytes('scene'),lessonIrBytes:bytes('ir')};
 const expected=Object.fromEntries(Object.entries(sourceKeys).map(([k,v])=>[k,sha(data[v])]));
 return {data,expected};
}
test('source admits genuine edge-only WIRE history emitted by the exporter',()=>{
 const {data,expected}=input(wire());assert(prepareCompiledBamsSource(data,expected).context);
});
test('WIRE is never a face selection or selected edit-mode record, even rehashed',()=>{
 for(const mutate of [w=>w.f.push([0,1,2]),w=>w.sel[0].push(0),w=>w.sel[1].push(1),w=>w.target=[1,0,0],w=>w.e.push([0,999]),w=>w.v[0][1]='NaN',w=>w.mode='ARBITRARY']){
  const w=wire();mutate(w);const {data,expected}=input(w);assert.equal(prepareCompiledBamsSource(data,expected).context,null);
 }
});

test('wire mode toggles preserve cage coordinates and connectivity',()=>{
 const w=wire(),a={...wire(),mode:'VERT',sel:[[0,1,2],[0,1,2],[]]};
 assert.doesNotThrow(()=>verifyEditModeTransition('TAB',w,a));
 assert.doesNotThrow(()=>verifyEditModeTransition('EXIT',a,w));
 for(const mutate of [t=>t.v[0][0]=.01,t=>t.e[0]=[0,2],t=>t.mode='WIRE']){
  const b=structuredClone(a);mutate(b);assert.throws(()=>verifyEditModeTransition('TAB',w,b));
 }
});
