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
const hostPath=process.env.BAMS_HOST_MANIFEST;
const rawDir=process.env.BAMS_RAW_DIRECTORY;
const skip=!(hostPath&&rawDir)?'independently timed real Blender host/raw bundle required (opt-in)':false;
function load(step,position){
 const host=JSON.parse(fs.readFileSync(hostPath)),entries=host.frames.filter(row=>row.expected.stepIndex===step),entry=entries[position==='tail'?entries.length-1:0];
 assert(entry,'actual independent step host required');
 const m=JSON.parse(fs.readFileSync(path.join(rawDir,'manifest.json'))),rec=m.frames.find(r=>r.frame===entry.frame);
 assert(rec,'host frame missing from source manifest');
 const stem=path.join(rawDir,'frame-'+String(entry.frame).padStart(6,'0'));
 const files={...Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(hostPath),v))])),
  factsBytes:fs.readFileSync(stem+'.json'),rawBytes:fs.readFileSync(stem+'.raw.png'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json')};
 const expected={...host.expected,...entry.expected};
 assert.equal(expected.factsSha256,rec.evidenceSha256);assert.equal(expected.rawSha256,rec.rawSha256);
 assert(expected.timing,'independent compiler timing missing');
 return {...files,expected};
}
test('actual source Blender held frames verify derived BEVEL using independent timeline, never GUI tested',{skip},()=>{
 for(const position of ['head','tail']){
  const a=load(14,position),r=verifyCompiledBamsEvidence(a);assert(r.verified,r.reason);
  const v=r.verified;assert.equal(v.level,'equivalent-derived');assert.equal(v.scope,'等效推导 · 未实测');assert.deepEqual(v.sequence,['Ctrl+B','2段','0.0015','Enter']);assert.deepEqual(v.keys,['Ctrl+B','0.0015','Enter']);assert.equal(v.menu,'Ctrl+B 后滚轮调至 2 段');assert(isTrustedCompiledBamsEvidence(v));assert(!isTrustedCompiledBamsEvidence({...v}));
 }
});
test('actual other operation is allowed only with independent timing; mutations cannot gain GUI proof',{skip},()=>{
 const other=load(13,'tail');assert(verifyCompiledBamsEvidence(other).verified);
 const oldOther={...other,expected:{...other.expected}};delete oldOther.expected.timing;assert(!verifyCompiledBamsEvidence(oldOther).verified);
 const a=load(14,'tail');
 const oldBevel={...a,expected:{...a.expected}};delete oldBevel.expected.timing;assert(!verifyCompiledBamsEvidence(oldBevel).verified);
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
