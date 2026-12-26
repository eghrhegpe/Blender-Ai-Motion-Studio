/** Actual capture-backed negative cases: edit S geometry morph contracts. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence} from '../scripts/bams_compiled_evidence.mjs';
const H=process.env.BAMS_DESK_HOST_MANIFEST,R=process.env.BAMS_DESK_RAW_DIRECTORY;
const sha=b=>createHash('sha256').update(b).digest('hex');
const skip=!(H&&R)?'actual desk compiler host and capture required':false;
function load(){
 const host=JSON.parse(fs.readFileSync(H));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(H),v))]));
 const rows=host.frames.filter(e=>e.expected.stepIndex===39).map(e=>{
   const stem=path.join(R,'frame-'+String(e.frame).padStart(6,'0'));
   return {...shared,factsBytes:fs.readFileSync(stem+'.json'),rawBytes:fs.readFileSync(stem+'.raw.png'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...e.expected}};
 });
 const row=rows.find(x=>{const q=JSON.parse(x.factsBytes).actualPhase;return q>.48&&q<1.62;});
 assert(row,'need actual nonendpoint edit-scale frame');return row;
}
function change(req,mutate){
 const facts=JSON.parse(req.factsBytes),top=JSON.parse(req.topologyBytes),mesh=JSON.parse(req.meshBytes);
 mutate(facts,top,mesh);const expected={...req.expected};
 const topologyBytes=Buffer.from(JSON.stringify(top)),meshBytes=Buffer.from(JSON.stringify(mesh));
 for (const [k,v] of Object.entries({topologySha256:topologyBytes,meshSha256:meshBytes})){expected[k]=sha(v);facts.source[k]=expected[k];}
 const factsBytes=Buffer.from(JSON.stringify(facts));expected.factsSha256=sha(factsBytes);
 return verifyCompiledBamsEvidence({...req,expected,topologyBytes,meshBytes,factsBytes});
}
test('actual interpolating edit S frame is accepted but false footprint, origins and triangle order are rejected',{skip},()=>{
 const req=load();assert(verifyCompiledBamsEvidence(req).verified);
 const cases=[
 ['shrunken global footprint',(f)=>{f.modelRect[0]+=5;f.modelRect[2]-=10;},/intermediate projection/],
 ['wrong cage origin',(_f,t)=>{t[38].origins[0][0]+=.08;},/correspondence mismatch/],
 ['unordered evaluated surface',(_f,t)=>{[t[38].triangles[0],t[38].triangles[1]]=[t[38].triangles[1],t[38].triangles[0]];},/surface does not match/],
 ['changed before surface',(_f,_t,m)=>{const key=m[1][38].at(-1)[0];m[0][key][0][0]+=.04;},/surface does not match/],
 ];
 for(const [name,mut,reason] of cases){const r=change(req,mut);assert(!r.verified,name);assert.match(r.reason,reason,name);}
});
