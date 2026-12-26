/** Trusted receipt adapter, deliberately limited to an actual Blender object-scale
 * proof. SHA-256 alone is not origin authentication; the caller must obtain the
 * receipt digest and runner/source identity independently from its authorized
 * run (not from the receipt, course, renderer frame or a user-supplied flag).
 * Nothing here upgrades a Blender receipt to Arachne-native GUI equivalence. */
import {createHash} from 'node:crypto';
import {verifyArachneUiRecording,isTrustedArachneUiRecording} from './arachne_ui_recording_evidence.mjs';
export {verifyArachneUiRecording};
// Bind the unforgeable brand to the exact authorized run, not only a demo case.
const checked = new WeakMap();
const sourceManifest=o=>o&&typeof o==="object"&&!Array.isArray(o)&&eq(Object.keys(o).sort(),["observer.py","reference.py","run_gui_proof.py"])&&Object.values(o).every(digest);
const sourceEqual=(a,b)=>sourceManifest(a)&&sourceManifest(b)&&eq(Object.entries(a).sort(),Object.entries(b).sort());
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const sha=b=>createHash('sha256').update(b).digest('hex');
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const f=x=>typeof x==='number'&&Number.isFinite(x);
const close=(a,b,eps=2e-6)=>f(a)&&f(b)&&Math.abs(a-b)<=eps;
const allClose=(a,b)=>Array.isArray(a)&&a.length===b.length&&a.every((v,i)=>close(v,b[i]));
const assert=(cond,msg)=>{if(!cond)throw new Error(msg);};
const vectors=(a,n)=>Array.isArray(a)&&a.every(v=>Array.isArray(v)&&v.length===n&&v.every(f));
const ints=a=>Array.isArray(a)&&a.every(x=>Number.isInteger(x)&&x>=0)&&new Set(a).size===a.length;
const matrix=(a,s)=>vectors(a,4)&&a.length===4&&a.every((r,i)=>allClose(r,Array.from({length:4},(_,j)=>i===j?(i===3?1:s):0)));
const key=v=>v.map(x=>Math.round(x*1e6)).join(',');
function sideCube(state,scale){
 assert(state?.mode==='OBJECT','object mode required');
 assert(vectors(state.localVertices,3)&&state.localVertices.length===8,'cube vertices missing');
 const corners=[];for(const x of [-1,1])for(const y of [-1,1])for(const z of [-1,1])corners.push(key([x,y,z]));
 assert(eq(state.localVertices.map(key).sort(),corners.sort()),'local cube geometry differs');
 assert(matrix(state.matrixWorld,scale),'unexpected transform');
 assert(vectors(state.worldVertices,3)&&state.worldVertices.length===8&&state.worldVertices.every((v,i)=>allClose(v,state.localVertices[i].map(x=>x*scale))),'world geometry differs');
 assert(Array.isArray(state.faces)&&state.faces.length===6&&state.faces.every(face=>ints(face)&&face.length===4&&face.every(i=>i<8)),'invalid cube face loops');
 const planes=new Set(),edges=new Map();for(const face of state.faces){
   const pts=face.map(i=>state.localVertices[i]);
   const ax=[0,1,2].filter(a=>pts.every(p=>close(p[a],pts[0][a])));
   assert(ax.length===1,'not planar cube side');
   const plane=[ax[0],Math.round(pts[0][ax[0]])].join(':'); assert(!planes.has(plane),'duplicate face');planes.add(plane);
   for(let i=0;i<4;i++){const a=face[i],b=face[(i+1)%4];let k=[a,b].sort((a,b)=>a-b).join(',');const d=state.localVertices[a].map((x,j)=>Math.abs(x-state.localVertices[b][j]));assert(d.filter(v=>close(v,2)).length===1&&d.filter(v=>close(v,0)).length===2,'diagonal or degenerate edge');edges.set(k,(edges.get(k)||0)+(a<b?1:-1));}
 }
 assert(planes.size===6&&edges.size===12&&[...edges.values()].every(v=>v===0),'closed oriented cube topology differs');
 if(state.edges)assert(eq(state.edges.map(e=>e.slice().sort((a,b)=>a-b).join(',')).sort(),[...edges.keys()].sort()),'edge list not equal to face boundary edges');
 assert(typeof state.activeObject==='string'&&state.activeObject!==''&&eq(state.selectedObjects,[state.activeObject]),'active object absent or multi-selected');
 assert(ints(state.selectedVertices)&&state.selectedVertices.every(i=>i<8)&&ints(state.selectedEdges)&&state.selectedEdges.every(i=>i<12)&&ints(state.selectedFaces)&&state.selectedFaces.every(i=>i<6),'selection indices invalid');
 return true;
}
/** Returns null when unsupported or unverifiable. 'expected' is trusted host
 * context, never a field of the receipt. Digest independently obtained from
 * the controlled run artifact is required. */
function snapshot(state,expected){
 assert(state?.background===false&&state.version===expected.blenderVersion&&state.buildHash===expected.buildHash&&state.nonce===expected.sessionNonce&&Number.isSafeInteger(state.monoNs)&&state.monoNs>0,'snapshot environment/run mismatch');
 assert(Array.isArray(state.objects)&&state.objects.length===1,'expected one mesh object');
 const o=state.objects[0];
 assert(o.source==='object_mesh'&&o.selected===true&&state.active===o.name,'invalid object observation');
 assert(Array.isArray(o.edges)&&o.edges.length===12&&o.edges.every(e=>ints(e)&&e.length===2&&e.every(v=>v<8)),'invalid observed edge list');
 return {mode:o.mode,activeObject:o.name,selectedObjects:[o.name],localVertices:o.vertices,worldVertices:o.worldVertices,faces:o.faces,matrixWorld:o.matrix,selectedVertices:o.selectedVertices,selectedEdges:o.selectedEdges,selectedFaces:o.selectedFaces,edges:o.edges};
}
export function verifyGuiEvidence({receiptBytes,evidenceFiles,expected}={}){
 try{
   assert(Buffer.isBuffer(receiptBytes)||receiptBytes instanceof Uint8Array,'raw receipt required');
   assert(expected&&digest(expected.receiptSha256)&&sha(receiptBytes)===expected.receiptSha256,'receipt digest mismatch/missing trust anchor');
   assert(expected.software==='Blender'&&expected.case==='cube-scale'&&expected.step===1&&expected.operation==='S 0.25','unsupported host context');
   assert(typeof expected.blenderVersion==='string'&&expected.blenderVersion&&sourceManifest(expected.sourceSha256)&&typeof expected.buildHash==='string'&&expected.buildHash.length>=7&&typeof expected.sessionNonce==='string'&&expected.sessionNonce.length>=16,'unbound host source/environment/run');
   const r=JSON.parse(Buffer.from(receiptBytes).toString('utf8'));
   assert(r.result==='pass'&&r.schema==='bams.gui.evidence.v1'&&r.case===expected.case&&r.sessionNonce===expected.sessionNonce&&r.blenderVersion===expected.blenderVersion&&r.buildHash===expected.buildHash&&sourceEqual(r.sourceSha256,expected.sourceSha256),'wrong receipt case/version/source/run');
   assert(Array.isArray(r.steps)&&r.steps.length===1&&r.steps[0].id===expected.step,'wrong step');
   const s=r.steps[0];assert(s.command===expected.operation,'wrong command');
   assert(Array.isArray(s.inputEvents)&&s.inputEvents.length===3,'missing actual input events');
   const wanted=[['xdotool','key','s'],['xdotool','type','--delay','70','0.25'],['xdotool','key','Return']];
   for(let i=0;i<3;i++){const e=s.inputEvents[i];assert(e.command==='xdotool'&&eq(e.argv,wanted[i])&&e.exitCode===0&&Number.isSafeInteger(e.monotonicNs)&&e.monotonicNs>0&&Number.isSafeInteger(e.completedNs)&&e.completedNs>=e.monotonicNs&&(i===0||e.monotonicNs>s.inputEvents[i-1].completedNs),'wrong actual input sequence');}
   const before=snapshot(s.before,expected),after=snapshot(s.after,expected);
   assert(s.before.monoNs<s.inputEvents[0].monotonicNs&&s.inputEvents[2].completedNs<s.after.monoNs,'snapshot/event order mismatch');
   const raw=name=>{const b=evidenceFiles?.[name];assert(Buffer.isBuffer(b)||b instanceof Uint8Array,'missing raw '+name);return Buffer.from(b);};
   const parse=name=>JSON.parse(raw(name).toString('utf8'));
   for(const [name,data] of [['before.json',s.before],['after.json',s.after],['events.json',s.inputEvents],['expected-scale.json',s.expected]])assert(eq(parse(name),data),'raw evidence differs: '+name);
   const pngHeader=Buffer.from([137,80,78,71,13,10,26,10]);
   for(const frame of ['before','after']){const path=frame+'.png',im=s.images?.[frame];const b=raw(path);assert(im?.path===path&&digest(im.sha256)&&sha(b)===im.sha256&&im.sha256===expected[frame+'Sha256']&&b.length>32&&b.subarray(0,8).equals(pngHeader)&&b.toString('ascii',12,16)==='IHDR'&&b.readUInt32BE(16)>0&&b.readUInt32BE(20)>0&&b.includes(Buffer.from('IDAT'))&&b.includes(Buffer.from('IEND')),'bad GUI screenshot: '+path);}
   const ref=s.expected;assert(ref.background===true&&ref.version===expected.blenderVersion&&ref.buildHash===expected.buildHash&&Array.isArray(ref.objects)&&ref.objects.length===1,'headless reference binding mismatch');
   const o=ref.objects[0];sideCube({mode:o.mode,activeObject:o.name,selectedObjects:[o.name],localVertices:o.vertices,worldVertices:o.worldVertices,faces:o.faces,matrixWorld:o.matrix,selectedVertices:o.selectedVertices,selectedEdges:o.selectedEdges,selectedFaces:o.selectedFaces,edges:o.edges},.25);
   sideCube(before,1);sideCube(after,.25);
   assert(eq(before.faces,after.faces)&&eq(before.edges,after.edges)&&eq(before.localVertices,after.localVertices),'unexpected local mesh mutation');
   for(const k of ['activeObject','selectedObjects','selectedVertices','selectedEdges','selectedFaces'])assert(eq(before[k],after[k]),'selection changed: '+k);
   const v=Object.freeze({kind:'gui-replayed',checked:true,sameOperation:true,sameState:true,actualInput:true,software:'Blender',blenderVersion:r.blenderVersion,buildHash:r.buildHash,case:r.case,step:s.id,operation:s.command,evidenceSha256:sha(receiptBytes),beforeFrameSha256:s.images.before.sha256,afterFrameSha256:s.images.after.sha256,keys:Object.freeze(['S','0.25','Enter'])});
   checked.set(v,Object.freeze({
    sessionNonce:r.sessionNonce,
    receiptSha256:v.evidenceSha256,
    beforeSha256:v.beforeFrameSha256,
    afterSha256:v.afterFrameSha256,
    sourceSha256:Object.freeze({...r.sourceSha256}),
   }));return v;
 }catch{return null;}
}
/** Receipt claims and serialized copies never carry the verifier brand.
 * A verified Blender proof is only accepted on its matching Blender route. */
export function isTrustedGuiVerification(value,context){
 if(context?.software==='Arachne')return isTrustedArachneUiRecording(value,context);
 const binding=checked.get(value);
 return !!binding&&context?.software==='Blender'&&context.blenderVersion===value.blenderVersion&&context.buildHash===value.buildHash&&context.case===value.case&&context.step===value.step&&context.operation===value.operation&&
  context.sessionNonce===binding.sessionNonce&&context.receiptSha256===binding.receiptSha256&&context.beforeSha256===binding.beforeSha256&&context.afterSha256===binding.afterSha256&&!!sourceEqual(context.sourceSha256,binding.sourceSha256);
}
