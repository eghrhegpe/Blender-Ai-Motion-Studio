/** Scoped GUI equivalence for native Blender E/I edit operations, opt-in only.
 * Independent host trust anchor is supplied by the controlled run. The trusted
 * course, operation, object, selection and native snapshots are derived from
 * current compiled bytes; a serialized receipt never elevates itself.
 * The old hex-cup v1 envelope remains readable, but v2 has no course allowlist.
 */
import {createHash} from 'node:crypto';
import {isTrustedCompiledBamsEvidence} from './bams_compiled_evidence.mjs';
const trusted=new WeakMap(),sha=b=>createHash('sha256').update(b).digest('hex'),eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const assert=(x,msg)=>{if(!x)throw Error(msg)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const parse=b=>JSON.parse(Buffer.from(b).toString('utf8'));
const bytes=b=>Buffer.isBuffer(b)||b instanceof Uint8Array;
const nativeSources=['engine/export.py','engine/scene.py','engine/mesh_ops.py','engine/snapshot_rows.py','engine/geometry_math.py','engine/assembly_contract.py'];
const routeNumber=/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/;
function numericKeys(s){assert(typeof s==='string'&&routeNumber.test(s)&&Number.isFinite(Number(s))&&Number(s)!==0,'unsupported exact decimal');return Array.from(s).map(c=>c==='-'?'minus':c==='.'?'period':c);}
function twiceDecimal(s){
 assert(/^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(s)&&Number(s)>0,'positive inset required');
 const [whole,frac='']=s.split('.'),n=(BigInt(whole+frac)*2n).toString().padStart(frac.length+1,'0');
 return frac.length?n.slice(0,-frac.length)+'.'+n.slice(-frac.length):n;
}
function operationRoute(step){
 const a=step?.args;
 assert(step?.in_edit===true&&Array.isArray(a),'edit operation required');
 if(step.op==='E'){
  assert(a.length===2&&['X','Y','Z'].includes(a[0]),'unsupported extrusion route');
  const [axis,value]=a,key=axis.toLowerCase(),nums=numericKeys(value);
  return {display:['E','Esc','G',axis,value,'Enter'],positive:['e','Escape','g',key,...nums,'Return'],negative:['e',key,...nums,'Return']};
 }
 if(step.op==='I'){
  assert(a.length===1&&Number(a[0])>0,'unsupported inset route');
  const value=a[0],negative=twiceDecimal(value);
  return {display:['I',value,'Enter'],positive:['i',...numericKeys(value),'Return'],negative:['i',...numericKeys(negative),'Return']};
 }
 throw Error('Unsupported GUI operation; no evidence upgrade');
}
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
export function verifyScopedGuiOperation({hostBytes,expectedHostSha256,receiptBytes,evidenceFiles,sourceFiles,binaryBytes,courseBytes,compiledBytes,compiledStepBytes,rawBytes,factsBytes,topologyBytes,compiledContext}={}){
 try{
  const requireBytes=(b,h,msg)=>assert(bytes(b)&&digest(h)&&sha(b)===h,msg);
  assert(isTrustedCompiledBamsEvidence(compiledContext)&&Number.isInteger(compiledContext.stepIndex)&&compiledContext.stepIndex>=2,'actual trusted compiled frame required');
  requireBytes(hostBytes,expectedHostSha256,'missing independent host receipt anchor');
  const host=parse(hostBytes);requireBytes(receiptBytes,host.receiptSha256,'receipt hash mismatch');const r=parse(receiptBytes);
  const legacy=host.schema==='bams.experimental.hex-cup-gui-host.v1'&&r.schema==='bams.experimental.hex-cup-gui-proof.v1';
  const generic=host.schema==='bams.scoped-gui-host.v2'&&r.schema==='bams.scoped-gui-proof.v2';
  const index=compiledContext.stepIndex,courseId=legacy?'hex-cup':host.courseId;
  assert((legacy||generic)&&/^[a-z0-9][a-z0-9-]*$/.test(courseId)&&host.software==='Blender'&&host.step===index&&r.sourceStep===index&&/^[a-f0-9]{40}$/.test(host.sourceCommit)&&host.sourceCommit===r.sourceCommit&&r.sourceCommand===host.sourceOperation&&r.actualGuiOperation===host.actualOperation&&host.inputTransport==='XTEST-libXtst','unsupported GUI envelope');
  // Old envelopes are kept compatible, not extended; generic v2 authorization
  // derives case/course/operation from host-bound source and compiled bytes.
  if(legacy)assert(host.case==='hex-cup-extrude'&&index===9,'legacy receipt case mismatch');
  else assert(r.courseId===courseId&&host.case==='compiled-edit-operation','generic receipt course mismatch');
  requireBytes(binaryBytes,host.blenderBinarySha256,'Blender binary hash mismatch');
  const sourceNames=[...nativeSources,'courses/'+courseId+'/'+courseId+'.json'];
  assert(hashMap(host.sourceSha256,sourceNames)&&eq(host.sourceSha256,r.sourceSha256),'source manifest mismatch');
  for(const p of sourceNames)requireBytes(sourceFiles[p],host.sourceSha256[p],'source bytes mismatch: '+p);
  requireBytes(courseBytes,host.sourceSha256[sourceNames.at(-1)],'course input mismatch');
  const runnerNames=['freeze.py','observer.py',legacy?'drive3.py':'drive.py','verify.py','xorg.conf'];
  assert(hashMap(host.runnerSha256,runnerNames)&&eq(host.runnerSha256,r.runnerSha256),'runner manifest mismatch');
  for(const p of runnerNames)requireBytes(evidenceFiles[p],host.runnerSha256[p],'runner mismatch '+p);
  requireBytes(evidenceFiles[legacy?'step8.blend':'before.blend'],host.frozenInputSha256,'frozen input mismatch');
  const refs=[index-1,index].map(i=>'reference-'+i+'.json');
  assert(host.frozenInputSha256===r.frozenInputSha256&&hashMap(host.referenceSha256,refs)&&eq(host.referenceSha256,r.referenceSha256),'frozen reference manifest mismatch');
  const ref=refs.map(p=>{requireBytes(evidenceFiles[p],host.referenceSha256[p],'reference mismatch');return parse(evidenceFiles[p]);});
  for(const [b,k] of [[courseBytes,'courseSha256'],[compiledBytes,'compiledSha256'],[topologyBytes,'topologySha256'],[compiledStepBytes,'compiledStepSha256'],[factsBytes,'factsSha256'],[rawBytes,'rawSha256']])requireBytes(b,compiledContext.source[k],'compiled raw binding mismatch '+k);
  const step=parse(compiledStepBytes),all=parse(compiledBytes),facts=parse(factsBytes),top=parse(topologyBytes),course=parse(courseBytes);
  const semantic=x=>Object.fromEntries(Object.entries(x).filter(([k])=>!['view','view_auto','view_dur'].includes(k)));
  const route=operationRoute(step),displayKeys=Object.freeze(route.display);
  assert(course.chapters.flatMap(c=>c.steps)[index-1].cmd===host.sourceOperation&&step.op===compiledContext.operation&&[step.op,...step.args].join(' ')===host.sourceOperation&&displayKeys.join(' ')===host.actualOperation&&eq(step.keys.split(' → '),displayKeys)&&eq(semantic(step),semantic(all[index-1]))&&facts.actualStepIndex===index&&[index-1,index].includes(facts.snapshotIndex),'wrong source operation/snapshot or key text');
  assert(eq(top[index-2],ref[0])&&eq(top[index-1],ref[1]),'frozen reference not identical to actual compiled topology');
  const object=compiledContext.geometryObjects.activeBefore;
  assert(typeof object==='string'&&object.length>0&&compiledContext.geometryObjects.activeAfter===object&&compiledContext.geometryObjects.bystanders.length===0,'wrong active or bystander scope');
  const png=b=>bytes(b)&&Buffer.from(b).subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))&&Buffer.from(b).includes(Buffer.from('IDAT'))&&Buffer.from(b).includes(Buffer.from('IEND'));
  function verifyRun(kind,available,wanted,requireMatch){
   const p=r[kind],names=['before.json','after.json','events.json','before.png','after.png'];assert(hashMap(p.evidenceSha256,names),'run evidence hash mismatch');
   const read=n=>{let b=evidenceFiles[available+'/'+n];requireBytes(b,p.evidenceSha256[n],'run raw mismatch '+n);return b};
   const before=parse(read('before.json')),after=parse(read('after.json')),events=parse(read('events.json'));
   for(const s of [before,after])assert(s.background===false&&s.version===host.blenderVersion&&s.buildHash===host.buildHash&&s.nonce===p.sessionNonce&&Number.isSafeInteger(s.monoNs)&&s.active===object&&eq(s.mode,[false,false,true])&&s.objects.length===1&&s.objects[0].source==='edit_bmesh'&&s.objects[0].mode==='EDIT'&&s.objects[0].name===object,'actual GUI environment/state mismatch');
   assert(typeof p.sessionNonce==='string'&&p.sessionNonce.length===64&&eq(before.objects[0].matrix,after.objects[0].matrix),'session or object transform mismatch');
   assert(eq(events.map(e=>e.keysym),wanted)&&events.every((e,i)=>e.transport==='XTEST-libXtst'&&Number.isInteger(e.keycode)&&e.keycode>0&&Number.isSafeInteger(e.monoNs)&&Number.isSafeInteger(e.completedNs)&&e.monoNs<e.completedNs&&(!i||events[i-1].completedNs<e.monoNs))&&before.monoNs<events[0].monoNs&&events.at(-1).completedNs<after.monoNs,'actual XTEST key chronology mismatch');
   const b=read('before.png'),a=read('after.png');assert(png(b)&&png(a)&&sha(b)!==sha(a),'actual screenshots invalid');
   const bErr=checkMesh(before.objects[0],ref[0]);
   let aErr=null;try{aErr=checkMesh(after.objects[0],ref[1]);}catch(e){if(requireMatch)throw e;}
   assert((aErr!==null)===requireMatch,'old route unexpectedly equal');
   return {beforeSha256:sha(b),afterSha256:sha(a),nonce:p.sessionNonce,bErr,aErr};
  }
  const actual=verifyRun('positive',legacy?'positive3':'positive',route.positive,true),negative=verifyRun('negative',legacy?'negative3':'negative',route.negative,false);
  assert(actual.nonce===host.sessionNonce&&actual.nonce!==negative.nonce&&actual.beforeSha256===negative.beforeSha256&&actual.beforeSha256===host.beforeSha256&&actual.afterSha256===host.afterSha256,'positive/negative same input or host capture mismatch');
  const proof=Object.freeze({kind:legacy?'hex-cup-step9-gui-verified':'scoped-blender-edit-gui-verified',level:'gui-replayed',label:'已实测',scope:'Blender · 单步等效操作实测',keys:displayKeys,basis:'真实XTEST单步输入，原生课程有向面环/边/选区/世界坐标一致；成片是几何回放，非GUI录屏',sourceStep:index,...(!legacy?{courseId,sourceOperation:host.sourceOperation,actualOperation:host.actualOperation}:{}),actualInput:true,hasHistoricalKeys:false,binarySha256:host.blenderBinarySha256,receiptSha256:host.receiptSha256,hostSha256:expectedHostSha256,maximumVertexErrorM:Math.max(actual.bErr,actual.aErr),rawSha256:compiledContext.rawSha256});
  trusted.set(proof,compiledContext);return proof;
 }catch(e){return null;}
}
export function isTrustedScopedGuiOperation(proof,compiledContext){return trusted.get(proof)===compiledContext&&isTrustedCompiledBamsEvidence(compiledContext)}

// Compatibility exports: original schema and production opt-in callers remain valid.
export const verifyHexCupGuiStep9=verifyScopedGuiOperation;
export const isTrustedHexCupGuiStep9=isTrustedScopedGuiOperation;
