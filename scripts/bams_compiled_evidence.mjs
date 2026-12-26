/** Derived BAMS route evidence; never historical GUI input.
 * Shared source files are parsed once per trusted batch, and each frame is
 * bound to independent lesson_ir timing, its compiled recipe and actual mesh. */
import {createHash} from 'node:crypto';
const trusted=new WeakSet(), prepared=new WeakSet(), privateData=new WeakMap();
const sha=b=>createHash('sha256').update(b).digest('hex');
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const norm=v=>Math.hypot(...v),sub=(a,b)=>a.map((x,i)=>x-b[i]),add=(a,b)=>a.map((x,i)=>x+b[i]),scale=(a,k)=>a.map(x=>x*k);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>scale(a,1/norm(a)),close=(a,b,tol=3e-6)=>finite(a)&&finite(b)&&Math.abs(a-b)<=tol;
const near=(a,b,tol=3e-6)=>vec(a,b.length)&&a.every((x,i)=>close(x,b[i],tol));
const assert=(x,msg)=>{if(!x)throw Error(msg);};
const hex=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
function bytes(v){assert(Buffer.isBuffer(v)||v instanceof Uint8Array,'missing evidence bytes');return Buffer.from(v);}
function rect(v,w,h){return vec(v,4)&&v[0]>=0&&v[1]>=0&&v[2]<=w&&v[3]<=h&&v[2]>v[0]&&v[3]>v[1];}
function compareSha(k,v,e){assert(hex(e?.[k])&&sha(bytes(v))===e[k],'host binding mismatch '+k);}
function topologyState(s){
 if(s===null||s===undefined)return null;
 assert(['VERT','EDGE','FACE'].includes(s.mode)&&Array.isArray(s.v)&&s.v.length>0&&s.v.every(v=>vec(v,3)),'invalid real topology vertices');
 assert(Array.isArray(s.e)&&s.e.every(e=>Array.isArray(e)&&e.length===2&&e.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid edge topology');
 assert(Array.isArray(s.f)&&s.f.every(f=>Array.isArray(f)&&f.length>=3&&f.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid face topology');
 assert(Array.isArray(s.sel)&&s.sel.length===3&&s.sel.every((a,k)=>Array.isArray(a)&&new Set(a).size===a.length&&a.every(i=>Number.isInteger(i)&&i>=0&&i<[s.v.length,s.e.length,s.f.length][k])),'invalid selection indices');
 return {vertices:s.v.length,edges:s.e.length,faces:s.f.length,selected:s.sel.map(a=>a.length)};
}
const sourceKeys={courseSha256:'courseBytes',compiledSha256:'compiledBytes',meshSha256:'meshBytes',topologySha256:'topologyBytes',rendererSha256:'rendererBytes',sceneSha256:'sceneBytes',lessonIrSha256:'lessonIrBytes'};
export function prepareCompiledBamsSource(input,expected){
 try{
  for(const [k,v] of Object.entries(sourceKeys))compareSha(k,input[v],expected);
  const data=JSON.parse(bytes(input.meshBytes)),course=JSON.parse(bytes(input.courseBytes)),compiled=JSON.parse(bytes(input.compiledBytes)),topology=JSON.parse(bytes(input.topologyBytes));
  const original=course.chapters.flatMap(ch=>ch.steps);
  assert(Array.isArray(compiled)&&compiled.length===original.length&&Array.isArray(topology)&&topology.length===compiled.length&&Array.isArray(data)&&data.length===2&&Array.isArray(data[1])&&data[1].length===compiled.length+1,'source step/snapshot cardinality mismatch');
  const [meshes,snaps]=data;const worldCache=new Map();
  for(const s of snaps)assert(Array.isArray(s)&&s.every(o=>Array.isArray(o)&&o.length===5&&Array.isArray(meshes[o[0]])&&vec(o[1],3)&&vec(o[2],3)&&vec(o[3],3)&&typeof o[4]==='string'),'invalid mesh snapshot');
  for(const t of topology)topologyState(t);
  const tag=Object.freeze({source:Object.freeze(Object.fromEntries(Object.keys(sourceKeys).map(k=>[k,expected[k]])))});
  privateData.set(tag,{course,compiled,original,topology,meshes,snaps,worldCache,routeCache:new Map()});prepared.add(tag);
  return {context:tag,reason:null};
 }catch(e){return {context:null,reason:e.message};}
}
function rotate(p,r){const [x,y,z]=r;let [a,b,c]=p;[b,c]=[Math.cos(x)*b-Math.sin(x)*c,Math.sin(x)*b+Math.cos(x)*c];[a,c]=[Math.cos(y)*a+Math.sin(y)*c,-Math.sin(y)*a+Math.cos(y)*c];[a,b]=[Math.cos(z)*a-Math.sin(z)*b,Math.sin(z)*a+Math.cos(z)*b];return [a,b,c];}
function worldAt(d,n){
 if(!d.worldCache.has(n)){
  const pts=d.snaps[n].flatMap(o=>d.meshes[o[0]].map(row=>{
   assert(Array.isArray(row)&&row.length>=3&&row.slice(0,3).every(finite),'invalid exported mesh coordinates');
   return add(rotate(row.slice(0,3).map((x,i)=>x*o[3][i]),o[2]),o[1]);
  }));d.worldCache.set(n,pts);
 }
 return d.worldCache.get(n);
}
const canonical=pts=>[...new Set(pts.map(p=>p.map(x=>Math.round(x*1e5)).join(',')))].sort();
function samePoints(a,b){
 const x=canonical(a),y=canonical(b);if(equal(x,y))return true;
 // Avoid rounding-boundary false mismatches; all points must have a real
 // corresponding position in both sets. Cap by small known operation scope.
 return a.length<=30000&&b.length<=30000&&a.every(p=>b.some(q=>norm(sub(p,q))<=3e-6))&&b.every(p=>a.some(q=>norm(sub(p,q))<=3e-6));
}
const center=pts=>scale(pts.reduce((a,p)=>add(a,p),[0,0,0]),1/pts.length);
function selectedFace(t){assert(t&&t.sel[2].length===1,'needs one actually selected face');return t.f[t.sel[2][0]].map(i=>t.v[i]);}
function normal(pts){const o=pts[0];return unit(pts.slice(1,-1).reduce((a,p,j)=>add(a,cross(sub(p,o),sub(pts[j+2],o))),[0,0,0]));}
function axis(a){const k='XYZ'.indexOf(a);assert(k>=0&&a.length===1,'unsupported axis');return [0,1,2].map(j=>j===k?1:0);}
function direction(s){assert(/^[+-][XYZ]$/.test(s),'unsupported face direction');return scale(axis(s[1]),s[0]==='+'?1:-1);}
function insetWidth(before,after,width){
 const p=selectedFace(before),q=selectedFace(after);assert(p.length===q.length,'inset changed selected ring cardinality');
 const n=normal(p),centre=center(p);
 assert(q.every(x=>Math.abs(dot(sub(x,p[0]),n))<=4e-6),'inset left face plane');
 for(let i=0;i<p.length;i++){
  const a=p[i],b=p[(i+1)%p.length],along=unit(sub(b,a));
  let inward=unit(cross(n,along));if(dot(sub(centre,a),inward)<0)inward=scale(inward,-1);
  const dist=q.map(x=>dot(sub(x,a),inward));
  assert(dist.every(v=>v>=width-7e-6)&&close(Math.min(...dist),width,7e-6),'inset width mismatch on actual polygon side');
 }
}
function measureRoute(d,idx){
 if(d.routeCache.has(idx))return d.routeCache.get(idx);
 const c=d.compiled[idx],original=d.original[idx],seq=c.keys.split(' → '),arg=c.args,op=c.op,b=d.topology[idx-1]??null,a=d.topology[idx]??null;
 const before=worldAt(d,idx),after=worldAt(d,idx+1),sb=d.snaps[idx],sa=d.snaps[idx+1];
 const labels={CYL:'添加圆柱',S:'缩放',APPLY:'应用缩放',G:'移动',TAB:'编辑模式',FACE:'选择面',I:'内插',R:'旋转',E:'挤出',ALL:'全选',BEVEL:'倒角',EXIT:'物体模式'};
 assert(labels[op]&&original.cmd.split(' ')[0]===op,'unsupported or inconsistent operation');
 let keys=seq.slice(),menu='',dimension='',dimensionBasis='bound compiled parameters, independently checked actual mesh result',title=labels[op];
 const args=original.cmd.split(' ').slice(1),noargs=()=>assert(arg.length===0&&args.length===0,'unexpected arguments');
 const actual=()=>assert(equal(arg,args),'command arguments differ');
 const one=()=>assert(sb.length===1&&sa.length===1&&sb[0][4]===sa[0][4],'single persistent object required');
 const same=()=>assert(samePoints(before,after),'unexpected world geometry change');
 const positive=(s)=>{const v=Number(s);assert(finite(v)&&v>0,'invalid positive parameter');return v;};
 if(op==='CYL'){
  noargs();const n=original.vertices??32;
  assert(Number.isInteger(n)&&n>=3&&n<=128&&equal(seq,n===32?['Shift+A','网格','圆柱体']:['Shift+A','网格','圆柱体','F9','顶点数',String(n),'Enter']),'compiled cylinder route mismatch');
  assert(!sb.length&&sa.length===1&&after.length>0,'creation did not add sole object');
  const verts=canonical(after).map(s=>s.split(',').map(x=>Number(x)/1e5));
  assert(verts.length===2*n&&verts.every(v=>close(Math.hypot(v[0],v[1]),1,2e-5)&&close(Math.abs(v[2]),1,2e-5)),'actual cylinder sides/radius/depth mismatch');
  keys=n===32?['Shift+A']:['Shift+A','F9',String(n),'Enter'];menu=n===32?'网格 › 圆柱体':'网格 › 圆柱体；F9 顶点数 '+n;dimension=n+' 边 · 半径 1 m · 高 2 m';
 }else if(op==='S'){
  actual();one();assert(!c.in_edit&&arg.length===1&&equal(seq,['S',arg[0],'Enter']),'unsupported scale route');const v=positive(arg[0]);
  assert(near(sb[0][1],sa[0][1])&&near(sb[0][2],sa[0][2])&&near(sa[0][3],scale(sb[0][3],v)),'object scale transform differs');
  assert(samePoints(before.map(p=>add(sb[0][1],scale(sub(p,sb[0][1]),v))),after),'actual scaled geometry mismatch');dimension='等比 × '+v;
 }else if(op==='APPLY'){
  noargs();one();same();assert(equal(seq,['Ctrl+A','缩放'])&&near(sa[0][3],[1,1,1]),'apply scale mismatch');keys=['Ctrl+A'];menu='选择「缩放」';dimension='缩放归 1';
 }else if(op==='G'){
  actual();one();assert(!c.in_edit&&arg.length===2&&equal(seq,['G',...arg,'Enter']),'unsupported move route');const delta=scale(axis(arg[0]),Number(arg[1]));assert(near(sa[0][1],add(sb[0][1],delta))&&samePoints(before.map(p=>add(p,delta)),after),'actual object move mismatch');dimension=arg[0]+' '+Number(arg[1])*1000+' mm';
 }else if(op==='TAB'||op==='EXIT'){
  noargs();one();same();assert(equal(seq,['Tab'])&&(op==='TAB'?!b&&!!a:!!b&&!a),'mesh/edit-mode transition mismatch');menu=op==='TAB'?'进入编辑模式':'返回物体模式';
 }else if(op==='FACE'){
  noargs();same();assert(b&&a&&equal(seq,['3','单击面']),'face route mismatch');
  const dvec=direction(c.normal);assert(dot(normal(selectedFace(a)),dvec)>=(c.normal_tol??.999)-1e-5,'actual selected face normal mismatch');
  keys=['3'];menu='单击 '+c.normal+' 方向的面';dimension='选中 1 面';
 }else if(op==='I'){
  actual();assert(c.in_edit&&arg.length===1&&equal(seq,['I',arg[0],'Enter'])&&b&&a&&a.v.length>b.v.length&&a.f.length>b.f.length,'inset route or topology mismatch');const v=positive(arg[0]);insetWidth(b,a,v);dimension='宽度 '+v*1000+' mm';
 }else if(op==='R'){
  actual();assert(c.in_edit&&arg.length===2&&equal(seq,['R',...arg,'Enter'])&&b&&a&&equal(b.f,a.f)&&equal(b.sel,a.sel),'edit rotation route/topology mismatch');
  const aidx='XYZ'.indexOf(arg[0]);axis(arg[0]);const r=[0,0,0];r[aidx]=Number(arg[1])*Math.PI/180;
  const chosen=new Set(b.sel[0]),o=center(b.sel[0].map(i=>b.v[i]));
  assert(a.v.every((p,i)=>near(p,chosen.has(i)?add(o,rotate(sub(b.v[i],o),r)):b.v[i],6e-6)),'actual edit rotation differs');dimension=arg[0]+' '+arg[1]+'°';
 }else if(op==='E'){
  actual();assert(c.in_edit&&arg.length===2&&equal(seq,['E','Esc','G',...arg,'Enter'])&&b&&a&&a.v.length>b.v.length&&a.f.length>b.f.length,'extrusion route or topology mismatch');
  const delta=scale(axis(arg[0]),Number(arg[1]));assert(samePoints(selectedFace(b).map(p=>add(p,delta)),selectedFace(a)),'actual extrusion vector mismatch');dimension=arg[0]+' '+Number(arg[1])*1000+' mm';
 }else if(op==='ALL'){
  noargs();same();assert(b&&a&&equal(seq,['A'])&&a.sel[0].length===a.v.length&&a.sel[1].length===a.e.length&&a.sel[2].length===a.f.length,'actual select-all mismatch');dimension='选中全部 '+a.v.length+' 点';
 }else if(op==='BEVEL'){
  actual();const [w,n]=arg;positive(w);assert(c.in_edit&&arg.length===2&&/^[0-9]+$/.test(n)&&Number(n)>=1&&Number(n)<=12&&equal(seq,['Ctrl+B',n+'段',w,'Enter'])&&c.hints[1]==='移动鼠标并滚动到 '+n+' 段','bevel route mismatch');
  assert(b&&a&&b.sel[1].length>0&&a.v.length>b.v.length&&a.f.length>b.f.length,'actual selected topology does not show bevel result');
  keys=['Ctrl+B',w,'Enter'];menu='Ctrl+B 后滚轮调至 '+n+' 段';dimension='倒角 '+Number((Number(w)*1000).toFixed(4))+' mm · '+(n==='2'?'两':n)+'段';dimensionBasis='bound compiled BEVEL width/segments and observed mesh topology change; not direct geometric width measurement';
 }
 const r={title,keys,sequence:seq,menu,dimension,dimensionBasis,topology:{before:topologyState(b),after:topologyState(a)},geometryEvidence:'independently checked actual mesh endpoint change for '+op};
 d.routeCache.set(idx,r);return r;
}
function selectionAt(d,idx,q){
 const op=d.compiled[idx].op;
 if(op==='TAB'&&q<.15||op==='EXIT'&&q>.15)return null;
 const th={FACE:.55,BEVEL:.48,I:.48,E:.48,S:.48,EXIT:2,ALL:.1}[op]??0;
 const rec=d.topology[q<th?idx-1:idx];if(!rec)return null;
 let mode=rec.mode,sel=rec.sel;
 if(op==='FACE'&&.05<=q&&q<.55){mode='FACE';sel=[[],[],[]];}
 if(mode==='EDGE')sel=[sel[0],sel[1],[]];
 const count=topologyState(rec);return {mode,vertexCount:count.vertices,edgeCount:count.edges,faceCount:count.faces,selectedVertices:sel[0],selectedEdges:sel[1],selectedFaces:sel[2]};
}
function boxOf(pts,project){if(!pts.length)return null;const p=pts.map(project);return [Math.min(...p.map(v=>v[0])),Math.min(...p.map(v=>v[1])),Math.max(...p.map(v=>v[0])),Math.max(...p.map(v=>v[1]))];}
export function verifyCompiledBamsEvidence(input={}){
 const {factsBytes,rawBytes,compiledStepBytes,expected}=input;
 try{
  let context=input.sourceContext;
  if(!context){const prep=prepareCompiledBamsSource(input,expected);assert(prep.context,prep.reason);context=prep.context;}
  assert(prepared.has(context)&&Object.keys(sourceKeys).every(k=>context.source[k]===expected[k]),'untrusted source context');
  for(const [k,v] of Object.entries({factsSha256:factsBytes,rawSha256:rawBytes,compiledStepSha256:compiledStepBytes}))compareSha(k,v,expected);
  assert(expected.software==='Blender'&&Number.isInteger(expected.stepIndex)&&expected.stepIndex>=1,'invalid host course context');
  const facts=JSON.parse(bytes(factsBytes)),d=privateData.get(context),idx=expected.stepIndex-1,c=d.compiled[idx],route=measureRoute(d,idx);
  for(const k of ['rawSha256','courseSha256','meshSha256','topologySha256','rendererSha256','sceneSha256','lessonIrSha256'])assert(facts.source?.[k]===expected[k],'render binding mismatch '+k);
  const f=facts.step,q=facts.actualPhase,snapshot=facts.snapshotIndex;
  assert(f?.index===idx+1&&facts.actualStepIndex===idx+1&&finite(q),'wrong real step');
  assert(expected.timing,'independent per-frame lesson_ir timing required');
  const t=expected.timing,actual=facts.timing;
  assert(snapshot===t.snapshotIndex&&close(q,t.phase,1e-8)&&actual.frame===t.frame&&actual.local===t.local&&actual.fps===t.fps&&actual.cueIndex===t.cueIndex&&actual.cueText===t.cueText&&close(actual.sceneTime,t.sceneTime,1e-8),'raw differs from independent lesson_ir timeline');
  // Director may enrich camera views; the authoritative compiler semantics
  // remain exact. Compare all other fields and never reinterpret native keys.
  const cap=JSON.parse(bytes(compiledStepBytes));
  const withoutDirector=o=>Object.fromEntries(Object.entries(o).filter(([k])=>!['view','view_dur','view_auto'].includes(k)));
  assert(facts.source.compiledStepSha256===expected.compiledStepSha256&&equal(withoutDirector(cap),withoutDirector(c)),'raw compiled-step differs from independent compiler output');
  assert(f.op===c.op&&equal(f.args,c.args)&&f.title===c.title&&equal(f.hints,c.hints)&&f.chapter===c.chapter+1&&f.guiStatus==='candidate-not-executed'&&equal(f.keys,route.sequence),'raw lesson_ir differs from compiled step');
  assert(equal(facts.selection??null,selectionAt(d,idx,q)),'raw selection differs from actual topology state');
  const w=facts.width,h=facts.height;
  assert(facts.schema==='bams.raw-viewport.v1'&&facts.colorMode==='RGB'&&facts.presentation?.alpha===false&&facts.presentation.oldLessonPanel===false&&facts.presentation.oldTopBar===false&&facts.presentation.oldOpHud===false&&Number.isInteger(w)&&Number.isInteger(h)&&w>=640&&h>=360,'invalid raw RGB extent');
  const cam=facts.camera;
  assert(vec(cam?.right,3)&&vec(cam.up,3)&&vec(cam.eye,3)&&vec(cam.origin,2)&&finite(cam.zoom)&&cam.zoom>0&&[cam.right,cam.up,cam.eye].every(v=>Math.abs(norm(v)-1)<1e-4)&&Math.abs(dot(cam.right,cam.up))<1e-4,'invalid capture camera');
  const project=p=>[cam.origin[0]+cam.zoom*dot(cam.right,p),cam.origin[1]-cam.zoom*dot(cam.up,p)],xyxy=r=>vec(r,4)?[r[0],r[1],r[0]+r[2],r[1]+r[3]]:null,modelRect=xyxy(facts.modelRect);
  const start=worldAt(d,idx),end=worldAt(d,idx+1),current=worldAt(d,snapshot);
  // Orthographic stable endpoints can be checked exactly. During existing
  // interpolation, route proof is based on endpoints; only the source-bound
  // actual render footprint is used as a conservative placement guard.
  const stable=q>=1.8||c.op==='CYL'&&q<.85||c.op==='BEVEL'&&q<.48||['TAB','FACE','ALL','EXIT','APPLY'].includes(c.op);
  if(stable){const bound=boxOf(current,project);assert(bound?rect(modelRect,w,h)&&modelRect.every((v,i)=>Math.abs(v-bound[i])<=2):modelRect===null,'stable model projection mismatch');}
  else if(modelRect){
   assert(rect(modelRect,w,h),'invalid model projection during source interpolation');
   if(c.op!=='R'){
    const envelope=boxOf(start.concat(end),project);
    assert(envelope&&modelRect[0]>=envelope[0]-2&&modelRect[1]>=envelope[1]-2&&modelRect[2]<=envelope[2]+2&&modelRect[3]<=envelope[3]+2,'interpolated model projection exceeds actual mesh endpoint bounds');
   }else{
    // Rotation may go outside endpoint union. Bound it by the actual
    // selected vertex radius around its own pivot, plus original mesh.
    const top=d.topology[idx-1],pivot=center(top.sel[0].map(i=>top.v[i]));
    const radius=Math.max(...top.sel[0].map(i=>norm(sub(top.v[i],pivot))))*cam.zoom;
    const p=project(pivot),b=boxOf(start.concat(end),project);
    const envelope=[Math.min(b[0],p[0]-radius),Math.min(b[1],p[1]-radius),Math.max(b[2],p[0]+radius),Math.max(b[3],p[1]+radius)];
    assert(modelRect[0]>=envelope[0]-2&&modelRect[1]>=envelope[1]-2&&modelRect[2]<=envelope[2]+2&&modelRect[3]<=envelope[3]+2,'interpolated rotation exceeds actual selected-radius envelope');
   }
  }
  else assert(!start.length||!end.length,'unexpected missing model footprint');
  const guards=modelRect?[modelRect]:[],detail=facts.detail,detailRect=xyxy(detail?.panelRect);
  if(detail){
   assert(c.op==='BEVEL'&&detail.embedded===true&&detail.label==='边缘细节'&&rect(detailRect,w,h)&&detail.featureM===Number(c.args[0])&&vec(detail.targetWorld,3)&&vec(detail.targetScreen,2)&&project(detail.targetWorld).every((v,k)=>Math.abs(v-detail.targetScreen[k])<1),'bad embedded bevel detail');
   guards.push(detailRect);assert(rect(detail.labelBounds,w,h),'missing detail title bounds');guards.push(detail.labelBounds);
   const [x,y]=detail.targetScreen,endX=detailRect[0]>cam.origin[0]?detailRect[0]:detailRect[2],endY=(detailRect[1]+detailRect[3])/2;
   guards.push([Math.max(0,Math.min(x,endX)-18),Math.max(0,Math.min(y,endY)-18),Math.min(w,Math.max(x,endX)+18),Math.min(h,Math.max(y,endY)+18)]);
  }else assert(c.op!=='BEVEL','missing actual bevel detail');
  const axisRect=xyxy(facts.axisGizmoRect);assert(rect(axisRect,w,h),'missing actual axis gizmo bounds');guards.push(axisRect);
  for(const g of facts.extraProtectedRects??[]){assert(rect(g,w,h),'invalid extra protected rectangle');guards.push(g);}
  const freezeBox=x=>x?Object.freeze([...x]):null;
  const v=Object.freeze({kind:'bams-equivalent-derived',level:'equivalent-derived',label:'等效推导',scope:'等效推导 · 未实测',software:'Blender',stepIndex:idx+1,operation:c.op,title:route.title,courseTitle:d.course.title,chapterTitle:d.course.chapters[c.chapter]?.title??'',keys:Object.freeze(route.keys),sequence:Object.freeze(route.sequence),menu:route.menu,dimension:route.dimension,dimensionBasis:route.dimensionBasis,basis:'bound BAMS DSL compiler operation and '+route.geometryEvidence+'; not executed GUI keys',cueIndex:facts.timing.cueIndex,cueText:facts.timing.cueText,factsSha256:expected.factsSha256,rawSha256:expected.rawSha256,source:Object.freeze({...context.source,factsSha256:expected.factsSha256,rawSha256:expected.rawSha256,compiledStepSha256:expected.compiledStepSha256}),topology:Object.freeze(route.topology),guards:Object.freeze(guards.map(freezeBox)),width:w,height:h,modelRect:freezeBox(modelRect),detailRect:freezeBox(detailRect),axisRect:freezeBox(axisRect)});
  trusted.add(v);return {verified:v,reason:null};
 }catch(e){return {verified:null,reason:e.message};}
}
export function isTrustedCompiledBamsEvidence(v){return trusted.has(v);}
