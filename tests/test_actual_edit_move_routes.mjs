/** Actual Blender export/capture tests are opt-in; independent geometry control is always run. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyCompiledBamsEvidence,verifyEditMove} from '../scripts/bams_compiled_evidence.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const dirs=JSON.parse(process.env.BAMS_EDIT_MOVE_PROOFS??'[]');
const exports=JSON.parse(process.env.BAMS_EDIT_MOVE_EXPORTS??'[]');
const mark=flag=>flag?false:'actual Blender export/capture inputs required';
function load(dir){
 const host=JSON.parse(fs.readFileSync(path.join(dir,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(dir,p))]));
 return host.frames.map(e=>{
  const stem=path.join(dir,'raw','frame-'+String(e.frame).padStart(6,'0'));
  return {...shared,rawBytes:fs.readFileSync(stem+'.raw.png'),factsBytes:fs.readFileSync(stem+'.json'),compiledStepBytes:fs.readFileSync(stem+'.compiled-step.json'),expected:{...host.expected,...e.expected}};
 });
}
function position(rows,obj){
 // All actual nominated replay fixtures use translation-only object transforms.
 assert.deepEqual(obj[2],[0,0,0]);assert.deepEqual(obj[3],[1,1,1]);
 return rows.map(r=>r.slice(0,3).map((x,k)=>x+obj[1][k]));
}
test('edit move geometry distinguishes selection, world displacement, topology and exact surface correspondence',()=>{
 const b={mode:'VERT',v:[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],e:[[0,1],[1,2],[2,3],[3,0]],f:[[0,1,2,3]],sel:[[0,1],[0],[]]};
 const a={...structuredClone(b),origins:structuredClone(b.v),triangles:[0,1,2,0,2,3]};a.v[0][2]=.2;a.v[1][2]=.2;
 const source=a.triangles.map(i=>b.v[i]),result=a.triangles.map(i=>a.v[i]);
 assert.equal(verifyEditMove(source,result,b,a,[0,0,.2]),2);
 for(const [mut,regex] of [
  [x=>x.v[2][2]=.2,/vertex delta/],
  [x=>x.v[0][2]=.21,/vertex delta/],
  [x=>x.origins[1][2]=.3,/origin cage/],
  [x=>x.sel[0].push(3),/selection/],
  [x=>x.triangles=[0,1,3,1,2,3],/surface/]
 ]){
  const bad=structuredClone(a);mut(bad);assert.throws(()=>verifyEditMove(source,result,b,bad,[0,0,.2]),regex);
 }
 assert.throws(()=>verifyEditMove(source,result,b,a,[0,0,-.2]),/vertex delta/);
 const falseAfter=structuredClone(result);falseAfter[0][0]+=.01;
 assert.throws(()=>verifyEditMove(source,falseAfter,b,a,[0,0,.2]),/surface/);
});
test('actual exported edit G cages and surfaces agree for every nominated furniture/apparel move',{skip:mark(exports.length)},()=>{
 let count=0,partial=0,modes=new Set();
 for(const dir of exports){
  const c=path.basename(dir),doc=JSON.parse(fs.readFileSync(path.join(dir,c+'.json'))),steps=doc.chapters.flatMap(ch=>ch.steps);
  const output=path.join(dir,'output',c),[mesh,snaps]=JSON.parse(fs.readFileSync(path.join(output,'mesh.json'))),top=JSON.parse(fs.readFileSync(path.join(output,'topology.json')));
  let edit=false;
  for(const [i,st] of steps.entries()){
   const [op,axis,value]=st.cmd.split(' ');if(op==='TAB')edit=true;if(op==='EXIT')edit=false;if(op!=='G'||!edit)continue;
   const b=top[i-1],a=top[i],old=snaps[i].at(-1),now=snaps[i+1].at(-1);
   const v=[...'XYZ'].map(k=>k===axis?Number(value):0);
   assert.equal(old[4],now[4]);assert.deepEqual(old.slice(1,4),now.slice(1,4));
   assert.equal(verifyEditMove(position(mesh[old[0]],old),position(mesh[now[0]],now),b,a,v),b.sel[0].length,c+' step '+(i+1));
   count++;partial+=Number(b.sel[0].length<b.v.length);modes.add(b.mode);
  }
 }
 console.log('actual edit moves',count,'partial',partial,'selection modes',[...modes]);
 assert(count>0);
});
test('actual captured phase start, intermediate and held frames get edit move keys with non-GUI trust',{skip:mark(dirs.length)},()=>{
 for(const dir of dirs)for(const input of load(dir)){
  const {verified:v,reason}=verifyCompiledBamsEvidence(input);assert(v,reason);
  assert.equal(v.operation,'G');assert.equal(v.scope,'等效推导 · 未实测');assert.equal(v.level,'equivalent-derived');
  const c=JSON.parse(input.compiledStepBytes);
  assert(c.in_edit);assert.deepEqual(v.keys,['G',...c.args,'Enter']);assert.match(v.dimension,/mm · \d+ 顶点/);
  assert.match(v.dimensionBasis,/selected\/unselected world-coordinate vertices/);
  assert.equal(v.topology.before.vertices,v.topology.after.vertices);
  assert.deepEqual(v.topology.before.selected,v.topology.after.selected);
 }
});
function corrupt(input,source,mutate){
 const obj=JSON.parse(input[source]);mutate(obj);
 const bytes=Buffer.from(JSON.stringify(obj)),key=source==='meshBytes'?'meshSha256':'topologySha256',digest=sha(bytes);
 const facts=JSON.parse(input.factsBytes);facts.source[key]=digest;
 const factsBytes=Buffer.from(JSON.stringify(facts));
 return {...input,[source]:bytes,factsBytes,expected:{...input.expected,[key]:digest,factsSha256:sha(factsBytes)}};
}
test('rebound actual source corruptions reject selection, origins, surface, transforms and other objects',{skip:mark(dirs.length)},()=>{
 for(const dir of dirs){
  const inputs=load(dir),partial=inputs.find(i=>{const t=JSON.parse(i.topologyBytes)[i.expected.stepIndex-2];return t.sel[0].length<t.v.length;})??inputs[0];
  const idx=partial.expected.stepIndex;
  const edits=[
   ['topologyBytes',t=>{const a=t[idx-1],b=t[idx-2],j=b.sel[0][0];a.v[j][0]+=.01;},/vertex delta/],
   ['topologyBytes',t=>{const a=t[idx-1];a.sel[0].pop();},/selection/],
   ['topologyBytes',t=>{t[idx-1].origins[0][0]+=.01;},/origin cage/],
   ['meshBytes',m=>{m[0][m[1][idx].at(-1)[0]][0][0]+=.01;},/surface/],
   ['meshBytes',m=>{m[1][idx].at(-1)[1][0]+=.01;},/positive transform/]
  ];
  const t=JSON.parse(partial.topologyBytes)[idx-2];const j=t.v.findIndex((_,k)=>!t.sel[0].includes(k));
  if(j>=0)edits.push(['topologyBytes',t=>{t[idx-1].v[j][0]+=.01;},/vertex delta/]);
  if(JSON.parse(partial.meshBytes)[1][idx].length>1)edits.push(['meshBytes',m=>{m[1][idx][0][1][0]+=.01;},/bystander/]);
  for(const [source,mut,regex] of edits){
   const out=verifyCompiledBamsEvidence(corrupt(partial,source,mut));assert.equal(out.verified,null);assert.match(out.reason,regex);
  }
  const fact=JSON.parse(partial.factsBytes);fact.modelRect[0]+=.01*fact.width;
  const factsBytes=Buffer.from(JSON.stringify(fact));
  const out=verifyCompiledBamsEvidence({...partial,factsBytes,expected:{...partial.expected,factsSha256:sha(factsBytes)}});
  assert.equal(out.verified,null);assert.match(out.reason,/edit move intermediate projection/);
 }
});
