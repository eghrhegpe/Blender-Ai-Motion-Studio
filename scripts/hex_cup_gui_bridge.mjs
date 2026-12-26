/** Local opt-in bridge for the one actual hex-cup step9 XTEST proof.
 * Independent host trust anchor is supplied by the controlled run; no course
 * or receipt field may elevate itself. No Arachne or generic GUI certification.
 */
import {createHash} from 'node:crypto';
import {isTrustedCompiledBamsEvidence} from './bams_compiled_evidence.mjs';
const trusted=new WeakMap(),sha=b=>createHash('sha256').update(b).digest('hex'),eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const assert=(x,msg)=>{if(!x)throw Error(msg)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const parse=b=>JSON.parse(Buffer.from(b).toString('utf8'));
const bytes=b=>Buffer.isBuffer(b)||b instanceof Uint8Array;
const keys=['e','Escape','g','z','minus','0','period','0','7','5','Return'];
const oldKeys=['e','z','minus','0','period','0','7','5','Return'];
const displayKeys=Object.freeze(['E','Esc','G','Z','-0.075','Enter']);
const sourceNames=['engine/export.py','engine/scene.py','engine/mesh_ops.py','engine/snapshot_rows.py','engine/geometry_math.py','engine/assembly_contract.py','courses/hex-cup/hex-cup.json'];
const runnerNames=['freeze.py','observer.py','drive3.py','verify.py','xorg.conf'];
const hashMap=(obj,names)=>obj&&eq(Object.keys(obj).sort(),names.slice().sort())&&Object.values(obj).every(digest);
const canonicalEdge=e=>e.slice().sort((a,b)=>a-b).join(',');
function canonicalFace(f){return f.map((_,i)=>f.slice(i).concat(f.slice(0,i)).join(',')).sort()[0]}
function checkMesh(a,r){
 assert(a&&r&&['v','e','f','sel'].every(k=>Array.isArray(a[k])&&Array.isArray(r[k])&&a[k].length===r[k].length),'geometry count mismatch');
 const coords=x=>Array.isArray(x)&&x.length===3&&x.every(Number.isFinite);
 assert(a.v.every(coords)&&r.v.every(coords),'invalid vertex');
 const mapping=[],errors=[];
 for(const x of a.v){const ds=r.v.map(y=>Math.hypot(...x.map((v,j)=>v-y[j]))),m=Math.min(...ds);mapping.push(ds.indexOf(m));errors.push(m);}
 assert(new Set(mapping).size===mapping.length&&Math.max(...errors)<1e-6,'world vertices not bijective/equal');
 const edges=(x,map)=>x.e.map(e=>{assert(e.length===2&&new Set(e).size===2&&e.every(i=>Number.isInteger(i)&&i>=0&&i<x.v.length),'invalid edge');return canonicalEdge(e.map(map))});
 const faces=(x,map)=>x.f.map(f=>{assert(f.length>=3&&new Set(f).size===f.length&&f.every(i=>Number.isInteger(i)&&i>=0&&i<x.v.length),'invalid oriented face');return canonicalFace(f.map(map))});
 const ae=edges(a,i=>mapping[i]),re=edges(r,i=>i),af=faces(a,i=>mapping[i]),rf=faces(r,i=>i);
 assert(eq(ae.slice().sort(),re.slice().sort())&&eq(af.slice().sort(),rf.slice().sort()),'oriented faces/edges differ');
 const selection=(x,v,e,f)=>x.sel.map((s,k)=>{const t=[v,e,f][k];assert(Array.isArray(s)&&new Set(s).size===s.length&&s.every(i=>Number.isInteger(i)&&i>=0&&i<t.length),'invalid selected indices');return s.map(i=>t[i]).sort()});
 assert(eq(selection(a,mapping,ae,af),selection(r,r.v.map((_,i)=>i),re,rf)),'selection differs');
 return Math.max(...errors);
}
export function verifyHexCupGuiStep9({hostBytes,expectedHostSha256,receiptBytes,evidenceFiles,sourceFiles,binaryBytes,courseBytes,compiledBytes,compiledStepBytes,rawBytes,factsBytes,topologyBytes,compiledContext}={}){
 try{
  const requireBytes=(b,h,msg)=>assert(bytes(b)&&digest(h)&&sha(b)===h,msg);
  assert(isTrustedCompiledBamsEvidence(compiledContext)&&compiledContext.stepIndex===9&&compiledContext.operation==='E','actual trusted compiled frame required');
  requireBytes(hostBytes,expectedHostSha256,'missing independent host receipt anchor');
  const host=parse(hostBytes);requireBytes(receiptBytes,host.receiptSha256,'receipt hash mismatch');const r=parse(receiptBytes);
  assert(host.schema==='bams.experimental.hex-cup-gui-host.v1'&&r.schema==='bams.experimental.hex-cup-gui-proof.v1'&&host.software==='Blender'&&host.case==='hex-cup-extrude'&&host.step===9&&r.sourceStep===9&&host.sourceCommit===r.sourceCommit&&host.sourceOperation==='E Z -0.075'&&r.sourceCommand===host.sourceOperation&&host.actualOperation==='E Esc G Z -0.075 Enter'&&r.actualGuiOperation===host.actualOperation&&host.inputTransport==='XTEST-libXtst','unsupported GUI case');
  requireBytes(binaryBytes,host.blenderBinarySha256,'Blender binary hash mismatch');
  assert(hashMap(host.sourceSha256,sourceNames)&&eq(host.sourceSha256,r.sourceSha256),'source manifest mismatch');
  for(const p of sourceNames)requireBytes(sourceFiles[p],host.sourceSha256[p],'source bytes mismatch: '+p);
  requireBytes(courseBytes,host.sourceSha256[sourceNames.at(-1)],'course input mismatch');
  assert(hashMap(host.runnerSha256,runnerNames)&&eq(host.runnerSha256,r.runnerSha256),'runner manifest mismatch');
  for(const p of runnerNames)requireBytes(evidenceFiles[p],host.runnerSha256[p],'runner mismatch '+p);
  requireBytes(evidenceFiles['step8.blend'],host.frozenInputSha256,'frozen input mismatch');
  assert(host.frozenInputSha256===r.frozenInputSha256&&hashMap(host.referenceSha256,['reference-8.json','reference-9.json'])&&eq(host.referenceSha256,r.referenceSha256),'frozen reference manifest mismatch');
  const ref=[8,9].map(i=>{const p='reference-'+i+'.json';requireBytes(evidenceFiles[p],host.referenceSha256[p],'reference mismatch');return parse(evidenceFiles[p]);});
  for(const [b,k] of [[courseBytes,'courseSha256'],[compiledBytes,'compiledSha256'],[topologyBytes,'topologySha256'],[compiledStepBytes,'compiledStepSha256'],[factsBytes,'factsSha256'],[rawBytes,'rawSha256']])requireBytes(b,compiledContext.source[k],'compiled raw binding mismatch '+k);
  const step=parse(compiledStepBytes),all=parse(compiledBytes),facts=parse(factsBytes),top=parse(topologyBytes),course=parse(courseBytes);
  const semantic=x=>Object.fromEntries(Object.entries(x).filter(([k])=>!['view','view_auto','view_dur'].includes(k)));
  assert(course.title==='六棱笔筒'&&course.chapters.flatMap(c=>c.steps)[8].cmd===host.sourceOperation&&step.op==='E'&&eq(step.args,['Z','-0.075'])&&eq(step.keys.split(' → '),displayKeys)&&eq(semantic(step),semantic(all[8]))&&facts.actualStepIndex===9&&[8,9].includes(facts.snapshotIndex),'wrong source operation/snapshot or key text');
  assert(eq(top[7],ref[0])&&eq(top[8],ref[1]),'frozen reference not identical to actual compiled topology');
  assert(compiledContext.geometryObjects.activeBefore==='笔筒'&&compiledContext.geometryObjects.activeAfter==='笔筒'&&compiledContext.geometryObjects.bystanders.length===0,'wrong active or bystander scope');
  const png=b=>bytes(b)&&Buffer.from(b).subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))&&Buffer.from(b).includes(Buffer.from('IDAT'))&&Buffer.from(b).includes(Buffer.from('IEND'));
  function verifyRun(kind,available,wanted,requireMatch){
   const p=r[kind],names=['before.json','after.json','events.json','before.png','after.png'];assert(hashMap(p.evidenceSha256,names),'run evidence hash mismatch');
   const read=n=>{let b=evidenceFiles[available+'/'+n];requireBytes(b,p.evidenceSha256[n],'run raw mismatch '+n);return b};
   const before=parse(read('before.json')),after=parse(read('after.json')),events=parse(read('events.json'));
   for(const s of [before,after])assert(s.background===false&&s.version===host.blenderVersion&&s.buildHash===host.buildHash&&s.nonce===p.sessionNonce&&Number.isSafeInteger(s.monoNs)&&s.active==='笔筒'&&eq(s.mode,[false,false,true])&&s.objects.length===1&&s.objects[0].source==='edit_bmesh'&&s.objects[0].mode==='EDIT'&&s.objects[0].name==='笔筒','actual GUI environment/state mismatch');
   assert(typeof p.sessionNonce==='string'&&p.sessionNonce.length===64&&eq(before.objects[0].matrix,after.objects[0].matrix),'session or object transform mismatch');
   assert(eq(events.map(e=>e.keysym),wanted)&&events.every((e,i)=>e.transport==='XTEST-libXtst'&&Number.isInteger(e.keycode)&&e.keycode>0&&Number.isSafeInteger(e.monoNs)&&Number.isSafeInteger(e.completedNs)&&e.monoNs<e.completedNs&&(!i||events[i-1].completedNs<e.monoNs))&&before.monoNs<events[0].monoNs&&events.at(-1).completedNs<after.monoNs,'actual XTEST key chronology mismatch');
   const b=read('before.png'),a=read('after.png');assert(png(b)&&png(a)&&sha(b)!==sha(a),'actual screenshots invalid');
   const bErr=checkMesh(before.objects[0],ref[0]);
   let aErr=null;try{aErr=checkMesh(after.objects[0],ref[1]);}catch(e){if(requireMatch)throw e;}
   assert((aErr!==null)===requireMatch,'old route unexpectedly equal');
   return {beforeSha256:sha(b),afterSha256:sha(a),nonce:p.sessionNonce,bErr,aErr};
  }
  const actual=verifyRun('positive','positive3',keys,true),negative=verifyRun('negative','negative3',oldKeys,false);
  assert(actual.nonce===host.sessionNonce&&actual.nonce!==negative.nonce&&actual.beforeSha256===negative.beforeSha256&&actual.beforeSha256===host.beforeSha256&&actual.afterSha256===host.afterSha256,'positive/negative same input or host capture mismatch');
  const proof=Object.freeze({kind:'hex-cup-step9-gui-verified',level:'gui-replayed',label:'已实测',scope:'Blender · 单步等效操作实测',keys:displayKeys,basis:'真实XTEST单步输入，原生课程有向面环/边/选区/世界坐标一致；成片是几何回放，非GUI录屏',sourceStep:9,actualInput:true,hasHistoricalKeys:false,binarySha256:host.blenderBinarySha256,receiptSha256:host.receiptSha256,hostSha256:expectedHostSha256,maximumVertexErrorM:Math.max(actual.bErr,actual.aErr),rawSha256:compiledContext.rawSha256});
  trusted.set(proof,compiledContext);return proof;
 }catch(e){return null;}
}
export function isTrustedHexCupGuiStep9(proof,compiledContext){return trusted.get(proof)===compiledContext&&isTrustedCompiledBamsEvidence(compiledContext)}
