/** Derived BAMS route evidence; never historical GUI input.
 * Shared source files are parsed once per trusted batch, and each frame is
 * bound to independent lesson_ir timing, its compiled recipe and actual mesh. */
import {createHash} from 'node:crypto';
import {verifyOpenBoundaryExtrude} from './bams_open_boundary_extrude.mjs';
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
 assert(['VERT','EDGE','FACE','WIRE'].includes(s.mode)&&Array.isArray(s.v)&&s.v.length>0&&s.v.every(v=>vec(v,3)),'invalid real topology vertices');
 assert(Array.isArray(s.e)&&s.e.every(e=>Array.isArray(e)&&e.length===2&&e.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid edge topology');
 assert(Array.isArray(s.f)&&s.f.every(f=>Array.isArray(f)&&f.length>=3&&f.every(i=>Number.isInteger(i)&&i>=0&&i<s.v.length)),'invalid face topology');
 assert(Array.isArray(s.sel)&&s.sel.length===3&&s.sel.every((a,k)=>Array.isArray(a)&&new Set(a).size===a.length&&a.every(i=>Number.isInteger(i)&&i>=0&&i<[s.v.length,s.e.length,s.f.length][k])),'invalid selection indices');
 // WIRE is the real object-mode, edge-only record emitted by wire_record.
 // It is geometry evidence, never an editable selection or GUI receipt.
 if(s.mode==='WIRE')assert(s.target===null&&s.f.length===0&&s.sel.every(a=>a.length===0),'invalid object-mode wire record');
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
  for(const s of snaps)assert(Array.isArray(s)&&new Set(s.map(o=>o[4])).size===s.length&&s.every(o=>Array.isArray(o)&&o.length===5&&Array.isArray(meshes[o[0]])&&vec(o[1],3)&&vec(o[2],3)&&vec(o[3],3)&&typeof o[4]==='string'),'invalid mesh snapshot');
  for(const t of topology)topologyState(t);
  const tag=Object.freeze({source:Object.freeze(Object.fromEntries(Object.keys(sourceKeys).map(k=>[k,expected[k]])))});
  privateData.set(tag,{course,compiled,original,topology,meshes,snaps,worldCache,routeCache:new Map(),multipleObjects:snaps.some(s=>s.length>1)});prepared.add(tag);
  return {context:tag,reason:null};
 }catch(e){return {context:null,reason:e.message};}
}
function rotate(p,r){const [x,y,z]=r;let [a,b,c]=p;[b,c]=[Math.cos(x)*b-Math.sin(x)*c,Math.sin(x)*b+Math.cos(x)*c];[a,c]=[Math.cos(y)*a+Math.sin(y)*c,-Math.sin(y)*a+Math.cos(y)*c];[a,b]=[Math.cos(z)*a-Math.sin(z)*b,Math.sin(z)*a+Math.cos(z)*b];return [a,b,c];}
function objectWorld(d,o){
 if(!o)return [];
 return d.meshes[o[0]].map(row=>{
  assert(Array.isArray(row)&&row.length>=3&&row.slice(0,3).every(finite),'invalid exported mesh coordinates');
  return add(rotate(row.slice(0,3).map((x,i)=>x*o[3][i]),o[2]),o[1]);
 });
}
function worldAt(d,n){
 if(!d.worldCache.has(n))d.worldCache.set(n,d.snaps[n].flatMap(o=>objectWorld(d,o)));
 return d.worldCache.get(n);
}
function unchangedObject(d,b,a){
 assert(b&&a&&b[4]===a[4]&&equal(b.slice(1,4),a.slice(1,4))&&(b[0]===a[0]||equal(d.meshes[b[0]],d.meshes[a[0]])),'bystander mesh or transform changed: '+(b?.[4]??'?'));
}
function objectScope(d,idx,creating){
 const sb=d.snaps[idx],sa=d.snaps[idx+1],old=sb.at(-1),active=sa.at(-1);
 assert(active,'missing active object');
 assert(sa.length===sb.length+Number(creating),'unexpected object count change');
 if(creating)assert(!sb.some(o=>o[4]===active[4]),'new object identity already exists');
 else assert(old&&old[4]===active[4],'active object identity changed');
 const prev=creating?sb:sb.slice(0,-1),next=sa.slice(0,-1);
 const byName=new Map(next.map(o=>[o[4],o]));
 assert(equal(prev.map(o=>o[4]),next.map(o=>o[4])),'bystander identities or creation order changed');
 for(const o of prev)unchangedObject(d,o,byName.get(o[4]));
 // A new export key can encode the same actual mesh data after a shared re-key.
 // Compare alias equivalence classes over persistent object identities instead
 // of pretending key strings are stable; splitting an identical old alias is
 // a topology/ownership change even when all evaluated positions match.
 const retainedNames=new Set(sb.map(o=>o[4]));
 const aliasNames=(rows,key)=>rows.filter(o=>o[0]===key).map(o=>o[4]).sort();
 const afterByName=new Map(sa.map(o=>[o[4],o]));
 for(const o of sb){
  const a=afterByName.get(o[4]);assert(a,'retained object missing');
  assert(equal(aliasNames(sb,o[0]),aliasNames(sa,a[0]).filter(name=>retainedNames.has(name))),'existing mesh alias ownership changed: '+o[4]);
 }
 if(creating){
  const c=d.compiled[idx],expectedAliases=c.op==='D'&&c.linked?[...aliasNames(sb,old[0]),active[4]].sort():[active[4]];
  assert(equal(aliasNames(sa,active[0]),expectedAliases),'new object alias set differs from actual duplication ownership');
 }
 return {old,active,bystanders:prev.map(o=>o[4]),added:creating?active[4]:null};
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
// Geometry-only helper: successful return establishes a unit-plane endpoint,
 // never a GUI event or even a trusted route on its own.
export function verifyPlaneSurface(after,cursor){
 assert(vec(cursor,3)&&Array.isArray(after)&&after.every(p=>vec(p,3)),'invalid plane coordinates');
  const corners=[];for(const x of [-1,1])for(const y of [-1,1])corners.push(add(cursor,[x,y,0]));
  assert(after.length===6&&samePoints(after,corners),'actual plane vertices/triangulated surface mismatch');
  const triangles=[after.slice(0,3),after.slice(3,6)];
  const ids=triangles.map(t=>t.map(p=>corners.findIndex(q=>near(p,q))));
  assert(ids.every(t=>t.every(k=>k>=0)&&new Set(t).size===3),'plane triangle has invalid or duplicate corners');
  const shared=ids[0].filter(k=>ids[1].includes(k));
  assert(shared.length===2&&Math.abs(corners[shared[0]][0]-corners[shared[1]][0])>1&&Math.abs(corners[shared[0]][1]-corners[shared[1]][1])>1,'plane triangles do not share the actual diagonal');
  assert(triangles.every(t=>near(cross(sub(t[1],t[0]),sub(t[2],t[0])),[0,0,4])),'plane triangle area or upward winding differs');
}
// Exact edit-cage translation only: modifiers or changed triangulation which
// cannot be mapped to both real surface endpoints are declined, not guessed.
export function verifyEditMove(before,after,b,a,delta){
 assert(vec(delta,3)&&norm(delta)>0,'invalid edit move vector');
 topologyState(b);topologyState(a);
 assert(b&&a&&b.mode===a.mode&&equal(b.e,a.e)&&equal(b.f,a.f)&&equal(b.sel,a.sel)&&a.v.length===b.v.length&&b.f.length>0,'edit move must preserve topology and selection');
 const chosen=new Set(b.sel[0]);
 assert(chosen.size>0,'edit move requires selected vertices');
 const selectedEdges=b.sel[1].flatMap(i=>b.e[i]),selectedFaces=b.sel[2].flatMap(i=>b.f[i]);
 assert(selectedEdges.concat(selectedFaces).every(i=>chosen.has(i)),'edit move inconsistent vertex/edge/face selection');
 const modeVertices=b.mode==='EDGE'?selectedEdges:b.mode==='FACE'?selectedFaces:null;
 if(modeVertices)assert(equal([...new Set(modeVertices)].sort((x,y)=>x-y),[...chosen].sort((x,y)=>x-y)),'edit move selected mode does not own its vertices');
 assert(a.v.every((p,i)=>near(p,chosen.has(i)?add(b.v[i],delta):b.v[i])),'edit move selected or unselected vertex delta mismatch');
 assert(Array.isArray(a.origins)&&a.origins.length===b.v.length&&a.origins.every((p,i)=>near(p,b.v[i])),'edit move origin cage differs from before');
 assert(Array.isArray(a.triangles)&&a.triangles.length===before.length&&before.length===after.length&&a.triangles.length%3===0&&a.triangles.every(i=>Number.isInteger(i)&&i>=0&&i<a.v.length)&&new Set(a.triangles).size===a.v.length,'edit move evaluated triangle correspondence unavailable');
 assert(a.triangles.every((i,j)=>near(before[j],b.v[i])&&near(after[j],a.v[i])),'edit move evaluated surface differs from source cage');
 const faces=a.f.map(f=>new Set(f)),counts=faces.map(()=>0),triKeys=new Set();
 for(let j=0;j<a.triangles.length;j+=3){
  const tri=a.triangles.slice(j,j+3),owners=faces.map((f,i)=>tri.every(v=>f.has(v))?i:-1).filter(i=>i>=0);
  const key=tri.slice().sort((x,y)=>x-y).join(',');
  assert(new Set(tri).size===3&&owners.length===1&&!triKeys.has(key),'edit move triangle not uniquely owned by valid cage face');
  counts[owners[0]]++;triKeys.add(key);
 }
 assert(counts.every((n,i)=>n===a.f[i].length-2),'edit move triangulation coverage differs from cage faces');
 return chosen.size;
}
// A selection-only operation must preserve actual cage and evaluated geometry.
export function verifyEdgeModeClear(before,after){
 topologyState(before);topologyState(after);
 assert(before&&after&&after.mode==='EDGE','edge-mode clear route mismatch');
 assert(equal(before.v,after.v)&&equal(before.e,after.e)&&equal(before.f,after.f),'edge-mode clear changed actual cage');
 assert(after.sel.every(g=>g.length===0),'edge-mode clear left selected geometry');
}
// Capability is decided solely by the authoritative compiler's operation and
// parameter shape, before any geometry receipt is examined. A geometry failure
// of a declared equivalent route must NEVER become a recorded route.
const equivalentOps=new Set(['ADD','CYL','PLANE','S','APPLY','G','D','TAB','FACE','I','R','E','ALL','BOUNDARY','CLEAR','BEVEL','EXIT','PRE']);
// DELETE_FACE switches to EDGE mode and selects the surviving ring. Only
// traverse known ring-preserving operations: explicit reselection and mode
// transitions reset this source context before examining any geometry.
const preservesOpenRing=new Set(['E','S','G','R','TS','TOP','FRONT','PIVOT']);
export function openBoundaryExtrudeContext(compiled,idx){
 const c=compiled[idx];if(c?.op!=='E'||!c.in_edit)return false;
 let j=idx-1;while(j>=0&&compiled[j].in_edit&&preservesOpenRing.has(compiled[j].op))j--;
 return j>=0&&compiled[j].in_edit&&compiled[j].op==='DELETE_FACE';
}
// The compiler carries explicit multi-target FACE selection (nested near)
// and LOOP selection. Only known selection-preserving commands may propagate
// that scope; unsupported or ambiguous intervening commands end the proof.
// This classification is independent of mesh verification outcomes.
const multiFaceTarget=c=>c?.op==='FACE'&&Array.isArray(c.near)&&c.near.length>1&&c.near.every(p=>vec(p,3));
const preservesExplicitSelection=new Set(['E','S','G','R','TS','TOP','FRONT','PIVOT']);
function explicitSelectionContext(compiled,idx){
 let j=idx-1;
 while(j>=0&&compiled[j].in_edit&&preservesExplicitSelection.has(compiled[j].op))j--;
 return j>=0&&compiled[j].in_edit?compiled[j]:null;
}
export function declaredBamsRoute(compiled,idx){
 const c=compiled[idx];assert(c&&typeof c.op==='string'&&Array.isArray(c.args),'missing compiled operation');
 const a=c.args;let reason=null;
 if(!equivalentOps.has(c.op))reason='operation-not-implemented';
 else if(c.op==='S'){
  if(a.length===2&&!/^[XYZ]$/.test(a[0]))reason='scale-axis-variant-not-implemented';
  else if(c.in_edit&&a.length!==2)reason='edit-scale-uniform-not-implemented';
  else if(c.in_edit&&compiled.slice(0,idx).filter(x=>x.op==='PIVOT').at(-1)?.args[0]==='CURSOR')reason='cursor-pivot-scale-not-implemented';
  else if(c.in_edit&&multiFaceTarget(explicitSelectionContext(compiled,idx)))reason='multi-face-edit-scale-not-implemented';
 }else if(c.op==='R'&&!c.in_edit)reason='object-rotation-not-implemented';
 else if(c.op==='D'&&(c.in_edit||a.length!==2))reason='duplicate-variant-not-implemented';
 else if(c.op==='FACE'&&!c.normal)reason='face-target-variant-not-implemented';
 else if(c.op==='FACE'&&multiFaceTarget(c))reason='multi-face-target-not-implemented';
 else if(c.op==='BEVEL'&&a.length!==2)reason='bevel-variant-not-implemented';
 else if(c.op==='CYL'&&c.segments>128)reason='cylinder-segment-variant-not-implemented';
 else if(c.op==='E'&&a.length!==2)reason='extrude-variant-not-implemented';
 else if(c.op==='E'&&c.in_edit&&!openBoundaryExtrudeContext(compiled,idx)){
  const selected=explicitSelectionContext(compiled,idx);
  if(multiFaceTarget(selected))reason='multi-face-extrude-not-implemented';
  else if(selected?.op==='LOOP')reason='edge-loop-extrude-not-implemented';
 }
 return Object.freeze({level:reason?'recorded-programmatic':'equivalent-derived',reason});
}
function recordedRoute(d,idx,capability){
 const c=d.compiled[idx],o=d.original[idx],old=d.snaps[idx].at(-1),active=d.snaps[idx+1].at(-1);
 assert(typeof o.cmd==='string'&&o.cmd.split(' ')[0]===c.op,'recorded operation differs from original course');
 assert(typeof c.title==='string'&&c.title&&c.args.every(a=>typeof a==='string'),'invalid recorded operation parameters');
 // Only compiler fields, not generated/handwritten hints. Keep the unabridged
 // parameters in evidence; the card presents the actual concise recipe.
 const keys=['axis','normal','near','where'].filter(k=>c[k]!==undefined&&c[k]!==null);
 if(c.normal)keys.push('normal_tol');
 if(c.where==='open-chains')keys.push('every');
 if(c.boundary)keys.push('boundary');
 if(c.op==='CUT')keys.push('cuts');
 if(['CYL','CIRC','CRAD','SEG'].includes(c.op))keys.push('segments');
 if(c.op==='D')keys.push('linked');
 if(c.name)keys.push('name');
 // A known source scope still must be reflected by the real topology.
 // A malformed single-face route cannot be disguised as a multi-face fallback.
 const before=d.topology[idx-1],after=d.topology[idx];
 if(capability.reason==='multi-face-target-not-implemented')
  assert(after?.mode==='FACE'&&after.sel[2].length>1,'multi-face source target lacks multiple selected faces');
 if(['multi-face-extrude-not-implemented','multi-face-edit-scale-not-implemented'].includes(capability.reason))
  assert(before?.mode==='FACE'&&before.sel[2].length>1&&after?.mode==='FACE'&&after.sel[2].length>1,'multi-face source operation lacks multiple selected faces');
 if(capability.reason==='edge-loop-extrude-not-implemented')
  assert(before?.mode==='EDGE'&&before.sel[1].length>0&&before.sel[2].length===0&&after?.mode==='EDGE'&&after.sel[1].length>0&&after.sel[2].length===0,'edge-loop source operation lacks an edge-only selection');
 const parameters=Object.fromEntries(keys.map(k=>[k,Array.isArray(c[k])?Object.freeze([...c[k]]):c[k]]));
 const command=[c.op,...c.args].join(' ');
 const axis=c.axis&&!c.args.includes(c.axis)?' · '+c.axis+'轴':'';
 const objectName=active?.[4]??old?.[4]??null;
 let dimension=command+axis+(objectName?' · '+objectName:'');
 if(c.op==='BEVEL'&&c.args.length===3&&c.args[2]==='VERT'){
  const width=Number(c.args[0]),segments=Number(c.args[1]);
  assert(finite(width)&&width>0&&Number.isInteger(segments)&&segments>0,'invalid recorded vertex bevel parameters');
  dimension='输入宽度 '+Number((width*1000).toFixed(6))+' mm · '+segments+' 段'+(objectName?' · '+objectName:'');
 }
 return {title:c.title,keys:[],sequence:[],menu:'',dimension,dimensionBasis:'original course command and bound compiler parameters; no human input or equivalent geometry rule verified',
  topology:{before:topologyState(d.topology[idx-1]),after:topologyState(d.topology[idx])},
  geometryObjects:{activeBefore:old?.[4]??null,activeAfter:objectName,bystanders:[],added:null,scope:'source identities only; no bystander equivalence claim'},
  geometryEvidence:'same-source evaluated frame projection and selection; operation equivalence not verified',
  recorded:Object.freeze({reason:capability.reason,originalCommand:o.cmd,compiledCommand:command,args:Object.freeze([...c.args]),parameters:Object.freeze(parameters),inEdit:c.in_edit,sourceBefore:Object.freeze(d.snaps[idx].map(x=>x[4])),sourceAfter:Object.freeze(d.snaps[idx+1].map(x=>x[4]))})};
}
// Object-mode edge-only records are not edit selections. A mode toggle may
// have a WIRE endpoint, but the exact cage coordinates and connectivity must
// be preserved across that endpoint as well as the existing world-mesh check.
export function verifyEditModeTransition(op,b,a){
 topologyState(b);topologyState(a);
 const inEdit=t=>Boolean(t&&t.mode!=='WIRE');
 assert(op==='TAB'&&!inEdit(b)&&inEdit(a)||op==='EXIT'&&inEdit(b)&&!inEdit(a),'mesh/edit-mode transition mismatch');
 if(b&&a)assert(equal(b.v,a.v)&&equal(b.e,a.e)&&equal(b.f,a.f),'wire mode transition changed actual cage');
}
function measureRoute(d,idx){
 if(d.routeCache.has(idx))return d.routeCache.get(idx);
 const c=d.compiled[idx],original=d.original[idx],seq=c.keys.split(' → '),arg=c.args,op=c.op,b=d.topology[idx-1]??null,a=d.topology[idx]??null;
 const sb=d.snaps[idx],sa=d.snaps[idx+1],creating=['ADD','CYL','PLANE','D'].includes(op),scope=objectScope(d,idx,creating),old=scope.old,active=scope.active;
 const before=objectWorld(d,old),after=objectWorld(d,active);
 const labels={ADD:'添加立方体',PLANE:'添加平面',D:'复制并移动',PRE:'切换边选择并清空',BOUNDARY:'选择边界',CLEAR:'取消选择',CYL:'添加圆柱',S:'缩放',APPLY:'应用缩放',G:'移动',TAB:'编辑模式',FACE:'选择面',I:'内插',R:'旋转',E:'挤出',ALL:'全选',BEVEL:'倒角',EXIT:'物体模式'};
 assert(labels[op]&&original.cmd.split(' ')[0]===op,'unsupported or inconsistent operation');
 let keys=seq.slice(),menu='',dimension='',dimensionBasis='bound compiled parameters, independently checked actual mesh result',title=labels[op];
 const args=original.cmd.split(' ').slice(1),noargs=()=>assert(arg.length===0&&args.length===0,'unexpected arguments');
 const actual=()=>assert(equal(arg,args),'command arguments differ');
 const one=()=>assert(old&&active&&old[4]===active[4],'persistent active object required');
 const same=()=>assert(samePoints(before,after),'unexpected world geometry change');
 const positive=(s)=>{const v=Number(s);assert(finite(v)&&v>0,'invalid positive parameter');return v;};
 if(op==='ADD'){
  noargs();assert(!c.in_edit&&equal(seq,['Shift+A','网格','立方体'])&&(!c.name||active[4]===c.name),'compiled cube route/identity mismatch');
  const cursor=d.course.cursor??[0,0,0];
  assert(vec(cursor,3)&&near(active[1],cursor)&&near(active[2],[0,0,0])&&near(active[3],[1,1,1]),'actual cube transform differs from cursor primitive');
  const corners=[];for(const x of [-1,1])for(const y of [-1,1])for(const z of [-1,1])corners.push(add(cursor,[x,y,z]));
  assert(after.length===36&&samePoints(after,corners),'actual cube vertices/triangulated surface mismatch');
  const planes=new Map();
  for(let i=0;i<after.length;i+=3){
   const tri=after.slice(i,i+3).map(v=>sub(v,cursor));
   const ax=[0,1,2].filter(k=>tri.every(p=>close(p[k],tri[0][k])));
   assert(ax.length===1&&close(Math.abs(tri[0][ax[0]]),1),'cube triangle not on an actual cube side');
   const k=ax[0],sign=Math.sign(tri[0][k]),n=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])),area=norm(n)/2;
   assert(area>0&&dot(n,axis('XYZ'[k]))*sign>0,'cube face winding differs');
   const key=k+':'+sign;planes.set(key,(planes.get(key)??[]).concat([area]));
  }
  assert(planes.size===6&&[...planes.values()].every(v=>v.length===2&&close(v[0]+v[1],4)),'actual cube side coverage mismatch');
  keys=['Shift+A'];menu='网格 › 立方体';dimension='2 × 2 × 2 m';
 }else if(op==='PLANE'){
  noargs();assert(!c.in_edit&&equal(seq,['Shift+A','网格','平面'])&&(!c.name||active[4]===c.name),'compiled plane route/identity mismatch');
  const cursor=d.course.cursor??[0,0,0];
  assert(vec(cursor,3)&&near(active[1],cursor)&&near(active[2],[0,0,0])&&near(active[3],[1,1,1]),'actual plane transform differs from cursor primitive');
  verifyPlaneSurface(after,cursor);
  keys=['Shift+A'];menu='网格 › 平面';dimension='2 × 2 m';
 }else if(op==='CYL'){
  noargs();const n=original.vertices??32;
  assert(Number.isInteger(n)&&n>=3&&n<=128&&equal(seq,n===32?['Shift+A','网格','圆柱体']:['Shift+A','网格','圆柱体','F9','顶点数',String(n),'Enter']),'compiled cylinder route mismatch');
  assert(after.length>0&&near(active[1],[0,0,0])&&near(active[2],[0,0,0])&&near(active[3],[1,1,1]),'cylinder creation transform differs');
  const verts=canonical(after).map(s=>s.split(',').map(x=>Number(x)/1e5));
  assert(verts.length===2*n&&verts.every(v=>close(Math.hypot(v[0],v[1]),1,2e-5)&&close(Math.abs(v[2]),1,2e-5)),'actual cylinder sides/radius/depth mismatch');
  keys=n===32?['Shift+A']:['Shift+A','F9',String(n),'Enter'];menu=n===32?'网格 › 圆柱体':'网格 › 圆柱体；F9 顶点数 '+n;dimension=n+' 边 · 半径 1 m · 高 2 m';
 }else if(op==='S'){
  actual();one();assert((arg.length===1||arg.length===2&&/^[XYZ]$/.test(arg[0]))&&equal(seq,['S',...arg,'Enter']),'unsupported scale route');
  const v=positive(arg.at(-1)), factors=arg.length===1?[v,v,v]:axis(arg[0]).map(x=>x?v:1);
  if(c.in_edit){
   // Verified route: entirely selected median-pivot cage, positive
   // axis-aligned transform and exact evaluated triangle correspondence.
   const pivotStep=d.compiled.slice(0,idx).filter(x=>x.op==='PIVOT').at(-1);
   assert(arg.length===2&&(!pivotStep||pivotStep.args[0]==='MEDIAN')&&b&&a&&b.mode==='VERT'&&a.mode===b.mode,'unsupported edit scale selection or pivot');
   assert(equal(b.e,a.e)&&equal(b.f,a.f)&&equal(b.sel,a.sel)&&a.v.length===b.v.length&&b.sel[0].length===b.v.length&&b.sel[1].length===b.e.length&&b.sel[2].length===b.f.length&&b.f.length>0,'edit scale must preserve fully selected cage topology');
   assert(equal(old.slice(1,4),active.slice(1,4))&&near(old[2],[0,0,0])&&old[3].every(x=>x>0),'edit scale must preserve positive axis-aligned object transform');
   const pivot=center(b.sel[0].map(i=>b.v[i]));
   assert(a.v.every((p,i)=>near(p,add(pivot,sub(b.v[i],pivot).map((x,k)=>x*factors[k])))),'actual edit scale differs from world-axis median pivot');
   assert(Array.isArray(a.origins)&&a.origins.length===b.v.length&&a.origins.every((p,i)=>near(p,b.v[i])),'edit scale source cage correspondence mismatch');
   // film._evaluate uses these exact triangle indices to animate the surface.
   // Reject modifier/cage approximations unless the actual evaluated rows
   // prove correspondence at both endpoints.
   assert(Array.isArray(a.triangles)&&a.triangles.length===before.length&&before.length===after.length&&a.triangles.length%3===0&&a.triangles.every(i=>Number.isInteger(i)&&i>=0&&i<a.v.length)&&new Set(a.triangles).size===a.v.length,'edit scale evaluated cage triangle correspondence unavailable');
   assert(a.triangles.every((i,j)=>near(before[j],b.v[i])&&near(after[j],a.v[i])),'edit scale evaluated surface does not match source cage');
   const faceSets=a.f.map(f=>new Set(f));
   for(let j=0;j<a.triangles.length;j+=3){const tri=a.triangles.slice(j,j+3);assert(new Set(tri).size===3&&faceSets.some(f=>tri.every(i=>f.has(i))),'edit scale triangle not on cage face');}
  }else{
   assert(arg.length===1||near(old[2],[0,0,0]),'axis-specific nonuniform scale requires axis-aligned active object');
   assert(near(old[1],active[1])&&near(old[2],active[2])&&near(active[3],old[3].map((x,i)=>x*factors[i]))&&equal(d.meshes[old[0]],d.meshes[active[0]]),'active object scale transform or local mesh differs');
   assert(samePoints(before.map(p=>add(old[1],sub(p,old[1]).map((x,i)=>x*factors[i]))),after),'actual scaled active geometry mismatch');
  }
  dimension=(arg.length===1?'等比':arg[0]+' 轴')+' × '+v;
  if(arg.length===2){
   const k='XYZ'.indexOf(arg[0]),coords=after.map(p=>p[k]),span=(Math.max(...coords)-Math.min(...coords))*1000;
   assert(finite(span)&&span>0,'actual active-object dimension unavailable');
   dimension+=' · '+arg[0]+' '+Number(span.toFixed(4))+' mm';dimensionBasis=c.in_edit?'bound edit scale parameter, selected cage median-pivot geometry and measured world-axis endpoint extent':'bound scale parameter and measured active-object endpoint extent in world axis';
  }
 }else if(op==='APPLY'){
  noargs();one();same();assert(equal(seq,['Ctrl+A','缩放'])&&near(active[3],[1,1,1])&&near(old[1],active[1])&&near(old[2],active[2]),'apply scale mismatch');keys=['Ctrl+A'];menu='选择「缩放」';dimension='缩放归 1';
 }else if(op==='G'){
  actual();one();assert(arg.length===2&&equal(seq,['G',...arg,'Enter'])&&finite(Number(arg[1])),'unsupported move route');const delta=scale(axis(arg[0]),Number(arg[1]));
  dimension=arg[0]+' '+Number(arg[1])*1000+' mm';
  if(c.in_edit){
   assert(equal(old.slice(1,4),active.slice(1,4))&&old[3].every(x=>x>0)&&sb.filter(o=>o[0]===old[0]).length===1,'edit move must preserve positive transform and exclusive mesh ownership');
   const selected=verifyEditMove(before,after,b,a,delta);
   dimension=arg[0]+' '+Number((Number(arg[1])*1000).toFixed(6))+' mm · '+selected+' 顶点';
   dimensionBasis='bound global-axis edit move; checked selected/unselected world-coordinate vertices, exact evaluated triangles and unchanged transform';
  }else{
   assert(near(active[1],add(old[1],delta))&&near(old[2],active[2])&&near(old[3],active[3])&&equal(d.meshes[old[0]],d.meshes[active[0]])&&samePoints(before.map(p=>add(p,delta)),after),'actual active object move mismatch');
  }
 }else if(op==='D'){
  actual();assert(!c.in_edit&&old&&arg.length===2&&equal(seq,[c.linked?'Alt+D':'Shift+D',...arg,'Enter'])&&(!c.name||c.name===active[4]),'duplicate recipe or identity mismatch');
  const delta=scale(axis(arg[0]),Number(arg[1]));
  const retained=sa.find(o=>o[4]===old[4]);assert(retained,'source object lost during duplicate');
  assert(Boolean(c.linked)===Boolean(original.linked)&&(c.linked?retained[0]===active[0]:retained[0]!==active[0]),'duplicate mesh ownership mismatch');
  assert(near(active[1],add(old[1],delta))&&near(active[2],old[2])&&near(active[3],old[3])&&equal(d.meshes[old[0]],d.meshes[active[0]])&&samePoints(before.map(p=>add(p,delta)),after),'actual duplicate geometry/placement mismatch');
  dimension=arg[0]+' '+Number(arg[1])*1000+' mm';menu=c.linked?'关联复制':'独立副本';title=c.linked?'关联复制':title;
 }else if(op==='TAB'||op==='EXIT'){
  noargs();one();same();assert(equal(seq,['Tab']),'mesh/edit-mode transition mismatch');verifyEditModeTransition(op,b,a);menu=op==='TAB'?'进入编辑模式':'返回物体模式';
 }else if(op==='FACE'){
  noargs();same();assert(b&&a&&equal(seq,['3','单击面'])&&near(active[2],[0,0,0])&&active[3].every(v=>v>0),'face route requires positive axis-aligned active transform');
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
  const delta=scale(axis(arg[0]),Number(arg[1]));dimension=arg[0]+' '+Number(arg[1])*1000+' mm';
  if(openBoundaryExtrudeContext(d.compiled,idx)){
   one();assert(equal(old.slice(1,4),active.slice(1,4)),'open boundary extrusion changed object transform');
   const evidence=verifyOpenBoundaryExtrude({before:b,after:a,delta,beforeWorld:before,afterWorld:after});
   title='边环挤出';dimension+=' · '+evidence.ringVertices+' 边';dimensionBasis='verified open-boundary loop, actual signed translation, retained topology and generated oriented side quads';
  }else assert(samePoints(selectedFace(b).map(p=>add(p,delta)),selectedFace(a)),'actual extrusion vector mismatch');
 }else if(op==='ALL'){
  noargs();same();assert(b&&a&&equal(seq,['A'])&&a.sel[0].length===a.v.length&&a.sel[1].length===a.e.length&&a.sel[2].length===a.f.length,'actual select-all mismatch');dimension='选中全部 '+a.v.length+' 点';
 }else if(op==='BOUNDARY'){
  noargs();same();assert(b&&a&&equal(seq,['2'])&&a.mode==='EDGE'&&equal(b.v,a.v)&&equal(b.e,a.e)&&equal(b.f,a.f),'boundary topology or mode mismatch');
  assert(b.mode==='FACE'&&b.sel[2].length===1,'boundary needs one selected source face');
  const ring=b.f[b.sel[2][0]],perimeter=new Set(ring.map((v,i)=>[v,ring[(i+1)%ring.length]].sort((u,v)=>u-v).join(',')));
  const actualEdges=new Set(a.sel[1].map(i=>a.e[i].slice().sort((u,v)=>u-v).join(',')));
  assert(actualEdges.size===perimeter.size&&[...perimeter].every(k=>actualEdges.has(k))&&equal([...a.sel[0]].sort((u,v)=>u-v),[...ring].sort((u,v)=>u-v)),'actual selected edges do not equal selected face perimeter');
  dimension='外围 '+perimeter.size+' 条边';
 }else if(op==='PRE'){
  noargs();one();same();assert(c.in_edit&&b&&a&&equal(seq,['2','Alt+A'])&&a.mode==='EDGE','edge-mode clear route mismatch');
  assert(equal(old.slice(1,4),active.slice(1,4))&&equal(d.meshes[old[0]],d.meshes[active[0]]),'edge-mode clear changed evaluated geometry');
  verifyEdgeModeClear(b,a);
  dimension='边选择 · 选区清空';
 }else if(op==='CLEAR'){
  noargs();same();assert(b&&a&&b.mode==='EDGE'&&equal(seq,['Alt+A'])&&a.mode==='EDGE'&&equal(b.v,a.v)&&equal(b.e,a.e)&&equal(b.f,a.f)&&a.sel.every(g=>g.length===0),'actual clear-selection state mismatch');
  dimension='选区清空';menu='';
 }else if(op==='BEVEL'){
  actual();const [w,n]=arg;positive(w);assert(c.in_edit&&arg.length===2&&/^[0-9]+$/.test(n)&&Number(n)>=1&&Number(n)<=12&&equal(seq,['Ctrl+B',n+'段',w,'Enter'])&&['移动鼠标并滚动到 '+n+' 段','移动鼠标后滚动'].includes(c.hints[1]),'bevel route mismatch');
  assert(b&&a&&b.sel[1].length>0&&a.v.length>b.v.length&&a.f.length>b.f.length,'actual selected topology does not show bevel result');
  keys=['Ctrl+B',w,'Enter'];menu='Ctrl+B 后滚轮调至 '+n+' 段';dimension='倒角 '+Number((Number(w)*1000).toFixed(4))+' mm · '+(n==='2'?'两':n)+'段';dimensionBasis='bound compiled BEVEL width/segments and observed mesh topology change; not direct geometric width measurement';
 }
 const r={title,keys,sequence:seq,menu,dimension,dimensionBasis,topology:{before:topologyState(b),after:topologyState(a)},geometryObjects:{activeBefore:old?.[4]??null,activeAfter:active[4],bystanders:scope.bystanders,added:scope.added},geometryEvidence:'independently checked per-object mesh endpoints and unchanged bystanders for '+op};
 d.routeCache.set(idx,r);return r;
}
function selectionAt(d,idx,q){
 const op=d.compiled[idx].op;
 if(op==='TAB'&&q<.15||op==='EXIT'&&q>.15)return null;
 const th={FACE:.55,PRE:.55,G:.48,BOUNDARY:.55,CLEAR:.25,BEVEL:.48,I:.48,E:.48,S:.48,EXIT:2,ALL:.1}[op]??0;
 const rec=d.topology[q<th?idx-1:idx];if(!rec||rec.mode==='WIRE')return null;
 let mode=rec.mode,sel=rec.sel;
 if(op==='FACE'&&.05<=q&&q<.55){mode='FACE';sel=[[],[],[]];}
 if(op==='PRE'&&.05<=q&&q<.55)mode='EDGE';
 if(mode==='EDGE')sel=[sel[0],sel[1],[]];
 const count=topologyState(rec);return {mode,vertexCount:count.vertices,edgeCount:count.edges,faceCount:count.faces,selectedVertices:sel[0],selectedEdges:sel[1],selectedFaces:sel[2]};
}
function boxOf(pts,project){if(!pts.length)return null;const p=pts.map(project);return [Math.min(...p.map(v=>v[0])),Math.min(...p.map(v=>v[1])),Math.max(...p.map(v=>v[0])),Math.max(...p.map(v=>v[1]))];}
// The trusted host independently recomputes first hits against the frozen
// source frame. A renderer flag alone never authorizes absent BEVEL detail.
// Host hashes are an execution trust boundary, not a claim of GUI input.
// A source-derived corner is not a selected edge or native topology lineage.
// Reconstruct its interpolated endpoints from the frozen compiler history.
export function verifyVertexBevelEdge(c,b,a,q,check){
 const eps=1e-6,k=check.sourceVertexIndex,ei=check.edgeIndex;
 assert(c.op==='BEVEL'&&c.args.length===3&&c.args[2]==='VERT'&&q>=.48,'invalid vertex-bevel scope');
 topologyState(b);topologyState(a);
 assert(b?.mode==='VERT'&&a?.mode==='VERT'&&a.v.length>b.v.length&&Array.isArray(a.origins)&&a.origins.length===a.v.length&&a.origins.every(v=>vec(v,3)),'invalid vertex-bevel history');
 assert(Number.isInteger(k)&&b.sel[0].includes(k)&&Number.isInteger(ei)&&ei>=0&&ei<a.e.length,'vertex bevel origin is not an old selected vertex');
 const [x,y]=a.e[ei];
 assert(x!==y&&a.f.some(f=>f.some((v,i)=>v===x&&f[(i+1)%f.length]===y||v===y&&f[(i+1)%f.length]===x))&&norm(sub(a.v[x],a.v[y]))>eps,'vertex bevel edge lacks actual face incidence');
 const old=b.v[k];
 for(const i of [x,y]){
  const dist=norm(sub(a.v[i],old));
  assert(norm(sub(a.origins[i],old))<=eps&&b.v.filter(p=>norm(sub(p,a.origins[i]))<=eps).length===1&&dist>eps&&b.v.filter(p=>norm(sub(p,a.v[i]))<=dist+eps).length===1,'vertex bevel edge lacks unique nearest selected origin');
 }
 let u=Math.max(0,Math.min(1,(q-.47)/1.15));u=u*u*(3-2*u);
 const blend=i=>add(scale(a.origins[i],1-u),scale(a.v[i],u)),p0=blend(x),p1=blend(y);
 assert(norm(sub(p0,p1))>eps&&check.samples.length===3&&check.samples.every((sample,i)=>near(sample.world,add(scale(p0,1-[.25,.5,.75][i]),scale(p1,[.25,.5,.75][i])),1e-8)),'vertex bevel samples differ from actual interpolated edge');
}
function verifySelectedDetailProof(facts,expected,op,activeName,c,b,a){
 const mode=expected.detailVisibilityMode,source=facts.source;
 if(mode===undefined&&source.detailVisibilityMode===undefined){
  assert(facts.detailVisibility===undefined,'unbound detail visibility assertion');
  return null;
 }
 assert(mode==='selected-edge-v1'&&source.detailVisibilityMode===mode,'detail mode differs from trusted host');
 for(const key of ['detailModuleSha256','directorSha256'])assert(hex(expected[key])&&source[key]===expected[key],'detail renderer source mismatch: '+key);
 assert(hex(expected.detailVerifierSha256),'missing trusted detail verifier source identity');
 const track=expected.cameraTrackSha256;
 assert((track===undefined||hex(track))&&source.cameraTrackSha256===track,'detail camera track source differs');
 if(!['BEVEL','BOUNDARY','CLEAR','LOOP'].includes(op)){
  assert(facts.detailVisibility===undefined&&!expected.detailProofText&&facts.detail===null,'unexpected detail on non-magnifier operation');
  return null;
 }
 assert(typeof expected.detailProofText==='string'&&hex(expected.detailProofSha256)&&sha(Buffer.from(expected.detailProofText,'utf8'))===expected.detailProofSha256,'missing or invalid independent detail proof');
 const p=JSON.parse(expected.detailProofText),r=p.outcome,actual=facts.detailVisibility;
 assert(p.schema==='bams-selected-detail-source-proof-v1'&&p.frame===facts.timing.frame&&p.stepIndex===facts.actualStepIndex&&p.op===op&&p.snapshotIndex===facts.snapshotIndex&&p.factsSha256===expected.factsSha256&&p.rawSha256===expected.rawSha256,'detail proof references different frame bytes or step');
 for(const key of ['courseSha256','meshSha256','topologySha256','rendererSha256','sceneSha256','lessonIrSha256','wireSha256','timelineSha256','directorSha256','detailModuleSha256'])
  assert(hex(source[key])&&p.source?.[key]===source[key],'detail proof references different source: '+key);
 assert(p.source.detailVisibilityMode===mode&&p.source.detailVerifierSha256===expected.detailVerifierSha256,'detail proof verifier binding mismatch');
 assert(p.source.cameraTrackSha256===track,'detail proof references different checked camera track');
 const active=facts.objectNames.length-1;
 assert(active>=0&&facts.objectNames[active]===activeName&&p.activeOwner===active&&Array.isArray(p.geometryRowsSha256)&&p.geometryRowsSha256.length===facts.objectNames.length&&p.geometryRowsSha256.every(hex),'detail proof active ownership differs');
 assert(actual&&r&&['visible','suppressed'].includes(r.status)&&actual.status===r.status&&Number.isInteger(r.candidateCount)&&r.candidateCount>=0&&Number.isInteger(r.testedEdges)&&r.testedEdges>=0&&r.testedEdges<=Math.min(32,r.candidateCount)&&actual.candidateCount===r.candidateCount&&actual.testedEdges===r.testedEdges&&Array.isArray(p.checks)&&p.checks.length===r.testedEdges,'invalid independent detail outcome');
 const generated=r.selectionSource==='vertex-bevel-origin'||r.reason==='no-source-backed-bevel-edge'||r.reason==='no-verified-visible-bevel-edge'||p.checks.some(check=>check.sourceVertexIndex!==undefined);
 if(generated)assert(c.op==='BEVEL'&&c.args.length===3&&c.args[2]==='VERT'&&facts.actualPhase>=.48,'invalid vertex-bevel scope');
 const ids=new Set();
 const proven=p.checks.map(check=>{
  assert(Number.isInteger(check.edgeIndex)&&check.edgeIndex>=0&&!ids.has(check.edgeIndex)&&facts.selection&&check.edgeIndex<facts.selection.edgeCount&&Array.isArray(check.samples)&&check.samples.length===3,'invalid tested detail edge');
  ids.add(check.edgeIndex);
  const yes=check.samples.map((s,i)=>{
   assert(s.fraction===[.25,.5,.75][i]&&vec(s.world,3)&&Array.isArray(s.owners)&&new Set(s.owners).size===s.owners.length&&s.owners.every(o=>Number.isInteger(o)&&o>=0&&o<=active)&&['visible','wrong-first-surface','miss'].includes(s.status),'invalid independent detail sample');
   if(s.status==='miss')assert(s.owners.length===0&&s.depthResidualM===null,'miss claims a surface');
   else assert(s.owners.length>0&&finite(s.depthResidualM),'hit lacks first-surface depth');
   const hit=equal(s.owners,[active])&&finite(s.depthResidualM)&&Math.abs(s.depthResidualM)<=1e-6;
   assert((s.status==='visible')===hit,'independent detail first-hit contradiction');
   return hit;
  }).every(Boolean);
  // The three samples must describe one straight evaluated edge.
  assert(near(scale(add(check.samples[0].world,check.samples[2].world),.5),check.samples[1].world,1e-8),'detail proof samples are off the selected edge');
  if(generated)verifyVertexBevelEdge(c,b,a,facts.actualPhase,check);
  else assert(check.sourceVertexIndex===undefined,'unexpected vertex-bevel origin');
  return yes;
 });
 if(r.status==='visible'){
  assert(proven.length>0&&proven.at(-1)&&!proven.slice(0,-1).some(Boolean)&&r.edgeIndex===p.checks.at(-1).edgeIndex&&actual.edgeIndex===r.edgeIndex&&['current','previous-clear','vertex-bevel-origin'].includes(r.selectionSource)&&actual.selectionSource===r.selectionSource&&facts.detail&&near(r.targetWorld,p.checks.at(-1).samples[1].world,1e-8)&&near(actual.targetWorld,r.targetWorld,1e-8)&&near(facts.detail.targetWorld,r.targetWorld,1e-8),'visible detail proof does not bind the selected target');
  if(r.selectionSource==='current')assert(facts.selection.selectedEdges.includes(r.edgeIndex),'claimed detail edge is not selected');
  else if(r.selectionSource==='vertex-bevel-origin')assert(generated&&Number.isInteger(r.sourceVertexIndex)&&r.sourceVertexIndex===p.checks.at(-1).sourceVertexIndex&&actual.sourceVertexIndex===r.sourceVertexIndex,'vertex bevel origin differs from independent evidence');
  else assert(op==='CLEAR','previous selection detail is only valid for CLEAR');
  if(r.selectionSource!=='vertex-bevel-origin')assert(!generated&&r.sourceVertexIndex===undefined&&actual.sourceVertexIndex===undefined,'unexpected generated vertex-bevel claim');
 }else{
  assert(!proven.some(Boolean)&&['no-recorded-target','no-current-edit-surface','no-selected-edges','invalid-render-triangles','no-verified-visible-selected-edge','no-source-backed-bevel-edge','no-verified-visible-bevel-edge'].includes(r.reason)&&actual.reason===r.reason&&facts.detail===null&&actual.targetWorld===undefined&&actual.edgeIndex===undefined&&actual.samples===undefined&&actual.sourceVertexIndex===undefined,'suppression lacks honest negative detail proof');
  if(['no-verified-visible-selected-edge','no-verified-visible-bevel-edge'].includes(r.reason))assert(r.candidateCount>0,'suppression has no candidate evidence');
 }
 return Object.freeze({status:r.status,reason:r.reason??null,candidateCount:r.candidateCount,testedEdges:r.testedEdges,proofSha256:expected.detailProofSha256,basis:'independent source-bound current-scene first-surface query; not GUI input',...(r.selectionSource==='vertex-bevel-origin'?{selectionSource:r.selectionSource,sourceVertexIndex:r.sourceVertexIndex}:{})});
}

export function verifyCompiledBamsEvidence(input={}){
 const {factsBytes,rawBytes,compiledStepBytes,expected}=input;
 try{
  let context=input.sourceContext;
  if(!context){const prep=prepareCompiledBamsSource(input,expected);assert(prep.context,prep.reason);context=prep.context;}
  assert(prepared.has(context)&&Object.keys(sourceKeys).every(k=>context.source[k]===expected[k]),'untrusted source context');
  for(const [k,v] of Object.entries({factsSha256:factsBytes,rawSha256:rawBytes,compiledStepSha256:compiledStepBytes}))compareSha(k,v,expected);
  assert(expected.software==='Blender'&&Number.isInteger(expected.stepIndex)&&expected.stepIndex>=1,'invalid host course context');
  const facts=JSON.parse(bytes(factsBytes)),d=privateData.get(context),idx=expected.stepIndex-1,c=d.compiled[idx];
  const capability=declaredBamsRoute(d.compiled,idx),programmatic=capability.level==='recorded-programmatic';
  // Never catch a failed declared equivalent route and downgrade its evidence.
  const route=programmatic?recordedRoute(d,idx,capability):measureRoute(d,idx);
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
  assert(f.op===c.op&&equal(f.args,c.args)&&f.title===c.title&&equal(f.hints,c.hints)&&f.chapter===c.chapter+1&&f.guiStatus==='candidate-not-executed'&&equal(f.keys,programmatic?c.keys.split(' → '):route.sequence),'raw lesson_ir differs from compiled step');
  let programmaticFrame=null;
  if(programmatic){
   assert(typeof expected.programmaticFrameText==='string'&&hex(expected.programmaticFrameSha256)&&sha(Buffer.from(expected.programmaticFrameText,'utf8'))===expected.programmaticFrameSha256,'missing or invalid same-source programmatic frame receipt');
   const rec=programmaticFrame=JSON.parse(expected.programmaticFrameText);
   assert(rec&&rec.frame===t.frame&&rec.stepIndex===idx+1&&rec.snapshotIndex===snapshot&&close(rec.phase,q,1e-8),'missing or contradictory same-source programmatic frame check');
   assert(equal(facts.selection??null,rec.selection??null),'recorded selection differs from independently evaluated frame');
   assert(equal(facts.objectNames,rec.objectNames),'recorded object identities differ from independently evaluated frame');
  }else assert(equal(facts.selection??null,selectionAt(d,idx,q)),'raw selection differs from actual topology state');
  assert(equal(facts.objectNames,d.snaps[snapshot].map(o=>o[4])),'raw object identities differ from actual snapshot');
  const w=facts.width,h=facts.height;
  assert(facts.schema==='bams.raw-viewport.v1'&&facts.colorMode==='RGB'&&facts.presentation?.alpha===false&&facts.presentation.oldLessonPanel===false&&facts.presentation.oldTopBar===false&&facts.presentation.oldOpHud===false&&Number.isInteger(w)&&Number.isInteger(h)&&w>=640&&h>=360,'invalid raw RGB extent');
  const cam=facts.camera;
  assert(vec(cam?.right,3)&&vec(cam.up,3)&&vec(cam.eye,3)&&vec(cam.origin,2)&&finite(cam.zoom)&&cam.zoom>0&&[cam.right,cam.up,cam.eye].every(v=>Math.abs(norm(v)-1)<1e-4)&&Math.abs(dot(cam.right,cam.up))<1e-4,'invalid capture camera');
  const project=p=>[cam.origin[0]+cam.zoom*dot(cam.right,p),cam.origin[1]-cam.zoom*dot(cam.up,p)],xyxy=r=>vec(r,4)?[r[0],r[1],r[0]+r[2],r[1]+r[3]]:null,modelRect=xyxy(facts.modelRect);
  const start=worldAt(d,idx),end=worldAt(d,idx+1),current=worldAt(d,snapshot);
  // Orthographic stable endpoints can be checked exactly. During existing
  // interpolation, route proof is based on endpoints; only the source-bound
  // actual render footprint is used as a conservative placement guard.
  const stable=q>=1.8||['CYL','ADD','PLANE'].includes(c.op)&&q<.85||c.op==='BEVEL'&&q<.48||['TAB','FACE','ALL','EXIT','APPLY','BOUNDARY','CLEAR','PRE'].includes(c.op);
  if(programmatic){
   // An isolated host process re-evaluates the real film source without
   // rasterizing it. This is a same-source consistency check, NOT a new
   // independent geometric algorithm or keyboard-equivalence verification.
   const rec=programmaticFrame;
   for(const k of ['right','up','eye','origin'])assert(near(cam[k],rec.camera?.[k],1e-8),'recorded camera differs: '+k);
   assert(close(cam.zoom,rec.camera?.zoom,1e-8),'recorded camera zoom differs');
   const bound=xyxy(rec.modelRect);
   assert(bound?rect(modelRect,w,h)&&modelRect.every((v,i)=>Math.abs(v-bound[i])<=2):modelRect===null,'recorded model projection differs from independently evaluated source frame');
   if(q>=1.8){
    const endpoint=boxOf(current,project);
    assert(endpoint?rect(modelRect,w,h)&&modelRect.every((v,i)=>Math.abs(v-endpoint[i])<=2):modelRect===null,'recorded stable endpoint differs from frozen mesh');
   }
  }else if(['S','G'].includes(c.op)&&c.in_edit){
   // Source commits at .48, then smoothstep (q-.47)/1.15. Endpoint
   // correspondence was independently proven; check the actual projected
   // interpolation, including unchanged bystanders, not just its envelope.
   const pre=d.topology[idx-1],post=d.topology[idx],u0=Math.max(0,Math.min(1,(q-.47)/1.15)),u=q<.48?0:u0*u0*(3-2*u0);
   const blend=post.triangles.map(i=>add(scale(pre.v[i],1-u),scale(post.v[i],u)));
   const bystanders=d.snaps[idx].slice(0,-1).flatMap(o=>objectWorld(d,o));
   const bound=boxOf(bystanders.concat(blend),project);
   assert(bound&&rect(modelRect,w,h)&&modelRect.every((v,i)=>Math.abs(v-bound[i])<=2),'edit '+(c.op==='G'?'move':'scale')+' intermediate projection differs from verified cage morph');
  }else if(stable){const bound=boxOf(current,project);assert(bound?rect(modelRect,w,h)&&modelRect.every((v,i)=>Math.abs(v-bound[i])<=2):modelRect===null,'stable model projection mismatch');}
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
  const detailVisibility=verifySelectedDetailProof(facts,expected,c.op,route.geometryObjects.activeAfter,c,d.topology[idx-1],d.topology[idx]);
  const guards=modelRect?[modelRect]:[],detail=facts.detail,detailRect=xyxy(detail?.panelRect);
  if(detail){
   assert((['BEVEL','BOUNDARY','CLEAR'].includes(c.op)||programmatic&&c.op==='LOOP')&&detail.embedded===true&&detail.label===(detailVisibility?.selectionSource==='vertex-bevel-origin'?'倒角角点':'边缘细节')&&rect(detailRect,w,h)&&detail.featureM===(c.op==='BEVEL'?Number(c.args[0]):null)&&vec(detail.targetWorld,3)&&vec(detail.targetScreen,2)&&project(detail.targetWorld).every((v,k)=>Math.abs(v-detail.targetScreen[k])<1),'bad embedded bevel detail');
   guards.push(detailRect);assert(rect(detail.labelBounds,w,h),'missing detail title bounds');guards.push(detail.labelBounds);
   const [x,y]=detail.targetScreen,endX=detailRect[0]>cam.origin[0]?detailRect[0]:detailRect[2],endY=(detailRect[1]+detailRect[3])/2;
   guards.push([Math.max(0,Math.min(x,endX)-18),Math.max(0,Math.min(y,endY)-18),Math.min(w,Math.max(x,endX)+18),Math.min(h,Math.max(y,endY)+18)]);
  }else assert(c.op!=='BEVEL'||detailVisibility?.status==='suppressed','missing actual bevel detail');
  const axisRect=xyxy(facts.axisGizmoRect);assert(rect(axisRect,w,h),'missing actual axis gizmo bounds');guards.push(axisRect);
  for(const g of facts.extraProtectedRects??[]){assert(rect(g,w,h),'invalid extra protected rectangle');guards.push(g);}
  const freezeBox=x=>x?Object.freeze([...x]):null;
  const v=Object.freeze({kind:programmatic?'bams-recorded-programmatic':'bams-equivalent-derived',level:capability.level,label:programmatic?'程序化操作':'等效推导',scope:programmatic?'程序化操作 · 未验证等效':'等效推导 · 未实测',software:'Blender',stepIndex:idx+1,operation:c.op,title:route.title,objectName:route.geometryObjects.activeAfter,sourceObjectName:c.op==='D'?route.geometryObjects.activeBefore:null,objectPresent:facts.objectNames.includes(route.geometryObjects.activeAfter),multipleObjects:d.multipleObjects,courseTitle:d.course.title,chapterTitle:d.course.chapters[c.chapter]?.title??'',keys:Object.freeze(route.keys),sequence:Object.freeze(route.sequence),menu:route.menu,dimension:route.dimension,dimensionBasis:route.dimensionBasis,basis:'bound BAMS DSL compiler operation and '+route.geometryEvidence+'; not executed GUI keys',cueIndex:facts.timing.cueIndex,cueText:facts.timing.cueText,factsSha256:expected.factsSha256,rawSha256:expected.rawSha256,source:Object.freeze({...context.source,factsSha256:expected.factsSha256,rawSha256:expected.rawSha256,compiledStepSha256:expected.compiledStepSha256}),topology:Object.freeze(route.topology),geometryObjects:Object.freeze({...route.geometryObjects,bystanders:Object.freeze([...route.geometryObjects.bystanders])}),guards:Object.freeze(guards.map(freezeBox)),width:w,height:h,modelRect:freezeBox(modelRect),detailRect:freezeBox(detailRect),axisRect:freezeBox(axisRect),detailVisibility,...(programmatic?{recorded:route.recorded,frameVerification:'same-source independent process projection and selection; no equivalence claim',programmaticFrameSha256:expected.programmaticFrameSha256}:{})});
  trusted.add(v);return {verified:v,reason:null};
 }catch(e){return {verified:null,reason:e.message};}
}
export function isTrustedCompiledBamsEvidence(v){return trusted.has(v);}
