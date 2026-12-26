/** Independently bound BAMS compiler + real mesh snapshot evidence.
 * This adapter validates a *derived* operation route, not actual GUI input.
 * Host expected digests come from the controlled Blender/export/render run.
 * Scope: BEVEL (edge bevel) only, until other operation contracts are proven.
 */
import {createHash} from 'node:crypto';
const trusted=new WeakSet();
const sha=b=>createHash('sha256').update(b).digest('hex');
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const assert=(x,msg)=>{if(!x)throw Error(msg);};
const hex=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
function bytes(v){assert(Buffer.isBuffer(v)||v instanceof Uint8Array,'missing evidence bytes');return Buffer.from(v);}
function rect(v,w,h){return vec(v,4)&&v[0]>=0&&v[1]>=0&&v[2]<=w&&v[3]<=h&&v[2]>v[0]&&v[3]>v[1];}
const norm=v=>Math.sqrt(dot(v,v));
function topologyState(s){
 assert(s&&['VERT','EDGE','FACE'].includes(s.mode)&&Array.isArray(s.v)&&s.v.length>0&&s.v.every(v=>vec(v,3)),'invalid real topology vertices');
 assert(Array.isArray(s.e)&&s.e.every(e=>Array.isArray(e)&&e.length===2&&e.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid edge topology');
 assert(Array.isArray(s.f)&&s.f.every(f=>Array.isArray(f)&&f.length>=3&&f.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid face topology');
 assert(Array.isArray(s.sel)&&s.sel.length===3&&s.sel.every((a,k)=>Array.isArray(a)&&new Set(a).size===a.length&&a.every(i=>Number.isInteger(i)&&i>=0&&i<[s.v.length,s.e.length,s.f.length][k])),'invalid selection indices');
 return {vertices:s.v.length,edges:s.e.length,faces:s.f.length,selected:s.sel.map(a=>a.length)};
}
export function verifyCompiledBamsEvidence({factsBytes,rawBytes,courseBytes,compiledBytes,compiledStepBytes,meshBytes,topologyBytes,rendererBytes,sceneBytes,lessonIrBytes,expected}={}){
 try{
  const inputs={factsSha256:factsBytes,rawSha256:rawBytes,courseSha256:courseBytes,compiledSha256:compiledBytes,compiledStepSha256:compiledStepBytes,meshSha256:meshBytes,topologySha256:topologyBytes,rendererSha256:rendererBytes,sceneSha256:sceneBytes,lessonIrSha256:lessonIrBytes};
  for(const [k,v] of Object.entries(inputs))assert(hex(expected?.[k])&&sha(bytes(v))===expected[k],'host binding mismatch '+k);
  assert(expected.software==='Blender'&&Number.isInteger(expected.stepIndex)&&expected.stepIndex>=1,'invalid host course context');
  const facts=JSON.parse(bytes(factsBytes)),course=JSON.parse(bytes(courseBytes)),compiled=JSON.parse(bytes(compiledBytes)),mesh=JSON.parse(bytes(meshBytes)),topology=JSON.parse(bytes(topologyBytes));
  for(const k of ['rawSha256','courseSha256','meshSha256','topologySha256','rendererSha256'])assert(facts.source?.[k]===expected[k],'render binding mismatch '+k);
  assert(facts.source?.sceneSha256===expected.sceneSha256&&facts.source?.lessonIrSha256===expected.lessonIrSha256,'compiler runtime source mismatch');
  const f=facts.step,idx=expected.stepIndex-1,c=compiled[idx],original=course.chapters.flatMap(ch=>ch.steps)[idx];
  const snapshot=facts.snapshotIndex,afterPhase=facts.actualPhase>=.48;
  assert(f?.index===idx+1&&facts.actualStepIndex===idx+1&&snapshot===idx+Number(afterPhase)&&c&&original,'wrong real step/snapshot');
  assert(facts.source.compiledStepSha256===expected.compiledStepSha256&&equal(JSON.parse(bytes(compiledStepBytes)),c),'raw compiled-step file differs from independent compiler output');
  assert(f.op===c.op&&equal(f.args,c.args)&&f.title===c.title&&equal(f.hints,c.hints)&&f.chapter===c.chapter+1&&f.guiStatus==='candidate-not-executed','raw lesson_ir differs from compiled step');
  const seq=typeof c.keys==='string'?c.keys.split(' → '):c.keys;
  assert(equal(typeof f.keys==='string'?f.keys.split(' → '):f.keys,seq),'raw key sequence differs from compiler');
  assert(c.op==='BEVEL'&&c.in_edit===true&&c.args?.length===2&&original.cmd==='BEVEL '+c.args.join(' '),'unsupported or inconsistent operation');
  const [width,segments]=c.args;
  assert(/^[0-9]+(?:\.[0-9]+)?$/.test(width)&&finite(Number(width))&&Number(width)>0&&/^[0-9]+$/.test(segments)&&Number(segments)>=1&&Number(segments)<=12,'invalid actual bevel arguments');
  assert(equal(seq,['Ctrl+B',segments+'段',width,'Enter'])&&c.hints[1]==='移动鼠标并滚动到 '+segments+' 段','compiled input route mismatch');
  const before=topologyState(topology[idx-1]),after=topologyState(topology[idx]);
  assert(before.selected[1]>0&&after.vertices>before.vertices&&after.faces>before.faces,'actual selected topology does not show bevel result');
  assert(Array.isArray(mesh)&&mesh.length===2&&Array.isArray(mesh[1]?.[idx+1])&&mesh[1][idx+1].length>0&&mesh[1][idx+1].every(s=>Array.isArray(mesh[0]?.[s[0]])&&mesh[0][s[0]].length>0),'missing actual mesh snapshot');
  const current=topology[snapshot-1],counts=topologyState(current),sel=facts.selection;
  assert(sel?.mode===current.mode&&sel.vertexCount===counts.vertices&&sel.edgeCount===counts.edges&&sel.faceCount===counts.faces&&
    equal(sel.selectedVertices,current.sel[0])&&equal(sel.selectedEdges,current.sel[1])&&equal(sel.selectedFaces,current.sel[2]),'raw capture selection differs from actual topology snapshot');
  const size=facts.canvas??facts.size??[facts.width,facts.height],w=size[0],h=size[1];
  assert(facts.schema==='bams.raw-viewport.v1'&&facts.colorMode==='RGB'&&facts.presentation?.alpha===false&&facts.presentation.oldLessonPanel===false&&facts.presentation.oldTopBar===false&&facts.presentation.oldOpHud===false&&Number.isInteger(w)&&Number.isInteger(h)&&w>=640&&h>=360,'invalid raw RGB extent');
  const cam=facts.camera;
  assert(vec(cam?.right,3)&&vec(cam.up,3)&&vec(cam.eye,3)&&vec(cam.origin,2)&&finite(cam.zoom)&&cam.zoom>0&&[cam.right,cam.up,cam.eye].every(v=>Math.abs(norm(v)-1)<1e-4)&&Math.abs(dot(cam.right,cam.up))<1e-4,'invalid capture camera');
  const project=p=>[cam.origin[0]+cam.zoom*dot(cam.right,p),cam.origin[1]-cam.zoom*dot(cam.up,p)];
  const projected=current.v.map(project),bounds=[Math.min(...projected.map(v=>v[0])),Math.min(...projected.map(v=>v[1])),Math.max(...projected.map(v=>v[0])),Math.max(...projected.map(v=>v[1]))];
  const xyxy=r=>vec(r,4)?[r[0],r[1],r[0]+r[2],r[1]+r[3]]:null;
  const modelRect=xyxy(facts.modelRect);
  assert(rect(modelRect,w,h)&&bounds[0]>=modelRect[0]-2&&bounds[1]>=modelRect[1]-2&&bounds[2]<=modelRect[2]+2&&bounds[3]<=modelRect[3]+2,'reported capture geometry does not enclose actual snapshot projection');
  // The original BAMS renderer interpolates actual topology during the bevel
  // animation. At stable endpoints require the exact snapshot projection;
  // in the transition require the observed projection stay inside the union
  // of genuine before/after snapshot geometry (not an arbitrary giant box).
  const both=topology[idx-1].v.concat(topology[idx].v).map(project),union=[Math.min(...both.map(v=>v[0])),Math.min(...both.map(v=>v[1])),Math.max(...both.map(v=>v[0])),Math.max(...both.map(v=>v[1]))];
  if(facts.actualPhase<.48||facts.actualPhase>=1.8)assert(modelRect.every((v,i)=>Math.abs(v-bounds[i])<=2),'stable projection mismatch');
  else assert(modelRect[0]>=union[0]-2&&modelRect[1]>=union[1]-2&&modelRect[2]<=union[2]+2&&modelRect[3]<=union[3]+2,'interpolated projection exceeds actual endpoint bounds');
  const d=facts.detail;
  const detailRect=xyxy(d?.panelRect);
  assert(d?.embedded===true&&d.label==='边缘细节'&&rect(detailRect,w,h)&&d.featureM===Number(width)&&vec(d.targetWorld,3)&&vec(d.targetScreen,2)&&project(d.targetWorld).every((v,k)=>Math.abs(v-d.targetScreen[k])<1),'missing actual embedded bevel detail');
  const guards=[modelRect,detailRect];
  const axis=xyxy(facts.axisGizmoRect);
  assert(rect(axis,w,h),'missing actual axis gizmo bounds');guards.push(axis);
  assert(rect(d.labelBounds,w,h),'missing detail title bounds');guards.push(d.labelBounds);
  // Existing embedded locator, not a new pointer. Protect its line/ring.
  const x=d.targetScreen[0],y=d.targetScreen[1],endX=detailRect[0]>cam.origin[0]?detailRect[0]:detailRect[2],endY=(detailRect[1]+detailRect[3])/2;
  guards.push([Math.max(0,Math.min(x,endX)-18),Math.max(0,Math.min(y,endY)-18),Math.min(w,Math.max(x,endX)+18),Math.min(h,Math.max(y,endY)+18)]);
  for(const q of (facts.extraProtectedRects??[])){assert(rect(q,w,h),'invalid extra protected rectangle');guards.push(q);}
  const v=Object.freeze({kind:'bams-equivalent-derived',level:'equivalent-derived',label:'等效推导',scope:'等效推导 · 未实测',software:'Blender',stepIndex:idx+1,operation:c.op,title:'倒角',courseTitle:course.title,chapterTitle:course.chapters[c.chapter]?.title??'',keys:Object.freeze(['Ctrl+B',width,'Enter']),sequence:Object.freeze([...seq]),menu:'Ctrl+B 后滚轮调至 '+segments+' 段',dimension:'倒角 '+Number((Number(width)*1000).toFixed(4))+' mm · '+(segments==='2'?'两':segments)+'段',dimensionBasis:'bound compiled BEVEL width/segments and observed mesh topology change; not direct geometric width measurement',basis:'bound BAMS DSL compiler operation on actual Blender mesh snapshot; not executed GUI keys',factsSha256:expected.factsSha256,rawSha256:expected.rawSha256,source:Object.freeze(Object.fromEntries(Object.keys(inputs).map(k=>[k,expected[k]]))),topology:Object.freeze({before,after}),guards:Object.freeze(guards.map(q=>Object.freeze([...q]))),width:w,height:h,modelRect:Object.freeze([...modelRect]),detailRect:Object.freeze([...detailRect]),axisRect:Object.freeze([...axis])});
  trusted.add(v);return {verified:v,reason:null};
 }catch(e){return {verified:null,reason:e.message};}
}
export function isTrustedCompiledBamsEvidence(v){return trusted.has(v);}
