import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,isTrustedCompiledBamsEvidence} from '../scripts/bams_compiled_evidence.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
// Optional real-render integration: paths to separately generated real raw
// capture bundles and independently retained compiler build inputs. No test
// uses a guessed/synthetic receipt as proof of production rendering.
const B=process.env.BAMS_RAW_PROOF_ROOT;
const H=process.env.BAMS_COMPILER_PROOF_ROOT;
const source=process.env.BAMS_BLENDER_EXPORT_ROOT;
const sourceRepo=process.env.BAMS_SOURCE_REPO_ROOT;
const geometry=source?path.join(source,'output','hex-cup-v2'):null;
const skip=!(B&&H&&source&&sourceRepo)?'real Blender proof bundles not supplied (opt-in integration test)':false;
function load(folder,n){
 const stem='frame-'+String(n).padStart(6,'0'),p=path.join(B,folder),manifest=JSON.parse(fs.readFileSync(p+'/manifest.json'));
 const record=manifest.frames.find(f=>f.frame===n);assert(record);
 const files={factsBytes:fs.readFileSync(p+'/'+stem+'.json'),rawBytes:fs.readFileSync(p+'/'+stem+'.raw.png'),
  compiledStepBytes:fs.readFileSync(p+'/'+stem+'.compiled-step.json'),compiledBytes:fs.readFileSync(H+'/compiled_steps.json'),
  courseBytes:fs.readFileSync(path.join(sourceRepo,'courses','hex-cup-v2','hex-cup-v2.json')),
  meshBytes:fs.readFileSync(geometry+'/mesh.json'),topologyBytes:fs.readFileSync(geometry+'/topology.json'),
  rendererBytes:fs.readFileSync(B+'/engine/film.py'),sceneBytes:fs.readFileSync(path.join(sourceRepo,'engine','scene.py')),lessonIrBytes:fs.readFileSync(path.join(sourceRepo,'engine','lesson_ir.py'))};
 const facts=JSON.parse(files.factsBytes);const expected={software:'Blender',stepIndex:facts.actualStepIndex,...Object.fromEntries(Object.entries(files).map(([k,v])=>[k.replace('Bytes','Sha256'),sha(v)]))};
 assert.equal(expected.factsSha256,record.evidenceSha256);assert.equal(expected.rawSha256,record.rawSha256);
 assert.equal(expected.courseSha256,manifest.source.courseSha256);assert.equal(expected.meshSha256,manifest.source.meshSha256);assert.equal(expected.topologySha256,manifest.source.topologySha256);
 return {...files,expected};
}
test('actual source Blender held frames verify derived BEVEL only, never GUI tested',{skip},()=>{
 for(const n of [1081,1150,1207]){
  const a=load('hex-cup-sequence',n),r=verifyCompiledBamsEvidence(a);assert(r.verified,r.reason);
  const v=r.verified;assert.equal(v.level,'equivalent-derived');assert.equal(v.scope,'等效推导 · 未实测');assert.deepEqual(v.sequence,['Ctrl+B','2段','0.0015','Enter']);assert.deepEqual(v.keys,['Ctrl+B','0.0015','Enter']);assert.equal(v.menu,'Ctrl+B 后滚轮调至 2 段');assert(isTrustedCompiledBamsEvidence(v));assert(!isTrustedCompiledBamsEvidence({...v}));
 }
});
test('actual unsupported step and receipt mutations cannot gain derived/GUI proof',{skip},()=>{
 const other=load('hex-cup-step13',1074);assert(!verifyCompiledBamsEvidence(other).verified);
 const a=load('hex-cup-sequence',1207);
 assert(!verifyCompiledBamsEvidence({...a,expected:{...a.expected,factsSha256:'0'.repeat(64)}}).verified);
 const mutations=[
  f=>f.step.guiStatus='verified',
  f=>f.step.keys[1]='2',
  f=>f.step.args[0]='0.05',
  f=>f.snapshotIndex=13,
  f=>f.colorMode='RGBA',
  f=>f.presentation.alpha=true,
  f=>f.modelRect=[0,0,5,5],
  f=>f.selection.selectedVertices=[],
  f=>f.detail.targetScreen=[10,10]
 ];
 for(const change of mutations){
  const f=JSON.parse(a.factsBytes);change(f);const factsBytes=Buffer.from(JSON.stringify(f));
  assert(!verifyCompiledBamsEvidence({...a,factsBytes,expected:{...a.expected,factsSha256:sha(factsBytes)}}).verified);
 }
});
