/** Arachne object-mode UI Flow evidence, not CLI candidate-route evidence.
 * Accept only an independently host-anchored actual recording package, prove
 * captured key events, official matrix gesture, archive revisions and effective
 * world geometry from bytes. No self-reported success flags or nativeSource
 * render frame can originate this brand. The supported scope is flat-mesh global orthogonal object translation in Arachne coordinates and global Z cursor rotation (GLTF +Y), no arbitrary editing.
 */
import {createHash} from 'node:crypto';
import {inflateRawSync} from 'node:zlib';
const checked=new WeakMap(),sha=b=>createHash('sha256').update(b).digest('hex');
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b),assert=(x,m)=>{if(!x)throw Error(m)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const parse=b=>JSON.parse(Buffer.from(b).toString('utf8')),close=(a,b,e=1e-8)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<e;
const arrayClose=(a,b,e=1e-8)=>Array.isArray(a)&&a.length===b.length&&a.every((x,i)=>close(x,b[i],e));
const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
// Column-major glTF affine matrices; transformations are applied on the left
// in the native object history. Restrict to finite proper rigid transforms.
const dot=(a,b)=>a.reduce((sum,x,i)=>sum+x*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function rigid(m){
 if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite)||!arrayClose([m[3],m[7],m[11],m[15]],[0,0,0,1]))return false;
 const c=[m.slice(0,3),m.slice(4,7),m.slice(8,11)];
 return c.every((v,i)=>c.every((w,j)=>close(dot(v,w),i===j?1:0)))&&close(dot(cross(c[0],c[1]),c[2]),1);
}
const mul=(a,b)=>Array.from({length:16},(_,i)=>{const r=i%4,c=i-r;return a[r]*b[c]+a[4+r]*b[c+1]+a[8+r]*b[c+2]+a[12+r]*b[c+3]});
const vector=(m,p)=>[0,1,2].map(k=>m[k]*p[0]+m[4+k]*p[1]+m[8+k]*p[2]);
const point=(m,p)=>vector(m,p).map((v,k)=>v+m[12+k]);
const unit=p=>{const n=Math.hypot(...p);assert(n>0&&Number.isFinite(n),'invalid normal');return p.map(v=>v/n);};
function rotationYAt(angle,pivot){
 const c=Math.cos(angle*Math.PI/180),s=Math.sin(angle*Math.PI/180),m=[c,0,-s,0,0,1,0,0,s,0,c,0,0,0,0,1];
 m.splice(12,3,...pivot.map((x,k)=>x-vector(m,pivot)[k]));return m;
}
const crcTable=Uint32Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=(n&1)?(0xedb88320^(n>>>1)):n>>>1;return n>>>0;});
function crc32(b){let n=0xffffffff;for(const v of b)n=crcTable[(n^v)&255]^(n>>>8);return (n^0xffffffff)>>>0;}
/** Bounded, non-extracting ZIP reader; strict central/local path and CRC. */
function zip(bytes){
 const b=Buffer.from(bytes);assert(b.length>=22&&b.length<32*1024*1024,'zip size');
 let end=-1;for(let i=b.length-22;i>=Math.max(0,b.length-65557);i--)if(b.readUInt32LE(i)===0x06054b50&&i+22+b.readUInt16LE(i+20)===b.length){end=i;break;}
 assert(end>=0&&b.readUInt16LE(end+4)===0&&b.readUInt16LE(end+6)===0,'zip central directory');
 const n=b.readUInt16LE(end+10),total=b.readUInt32LE(end+12),pos=b.readUInt32LE(end+16);
 assert(n===b.readUInt16LE(end+8)&&n>0&&n<=256&&pos+total===end,'zip central size');
 const out=new Map();let p=pos,decoded=0;
 for(let i=0;i<n;i++){
  assert(p+46<=end&&b.readUInt32LE(p)===0x02014b50,'zip central entry');
  const flags=b.readUInt16LE(p+8),method=b.readUInt16LE(p+10),crc=b.readUInt32LE(p+16),cs=b.readUInt32LE(p+20),us=b.readUInt32LE(p+24),nl=b.readUInt16LE(p+28),xl=b.readUInt16LE(p+30),cl=b.readUInt16LE(p+32),off=b.readUInt32LE(p+42);
  assert(!(flags&1)&&[0,8].includes(method)&&p+46+nl+xl+cl<=end&&us<16*1024*1024&&off+30<=pos,'zip entry limits');
  const name=b.toString('utf8',p+46,p+46+nl);assert(name&&!name.includes('\\')&&!name.startsWith('/')&&name.split('/').every(s=>s&&s!=='.'&&s!=='..')&&!out.has(name),'zip unsafe/duplicate name');
  assert(b.readUInt32LE(off)===0x04034b50&&b.readUInt16LE(off+8)===method&&b.readUInt16LE(off+6)===flags,'zip local header mismatch');
  const ln=b.readUInt16LE(off+26),lx=b.readUInt16LE(off+28),start=off+30+ln+lx;
  assert(b.toString('utf8',off+30,off+30+ln)===name&&start+cs<=pos,'zip local name/range mismatch');
  const raw=b.subarray(start,start+cs),data=method===0?Buffer.from(raw):inflateRawSync(raw,{maxOutputLength:Math.max(1,us)});
  decoded+=data.length;assert(decoded<64*1024*1024&&data.length===us&&crc32(data)===crc,'zip CRC/size mismatch');
  out.set(name,data);p+=46+nl+xl+cl;
 }
 assert(p===end,'zip central entry count mismatch');return out;
}
const req=(m,n)=>{assert(m.has(n),'missing raw '+n);return m.get(n);};
function archive(bytes){
 const z=zip(bytes),m=parse(req(z,'editable/manifest.json')),r=parse(req(z,'project-report.json'));
 assert(r.revision===m.revision&&r.fileSha256&&typeof r.fileSha256==='object','archive project report mismatch');
 const names=[...z.keys()].filter(n=>n!=='project-report.json').sort();
 assert(eq(Object.keys(r.fileSha256).sort(),names),'archive hash manifest incomplete');
 for(const n of names)assert(digest(r.fileSha256[n])&&sha(req(z,n))===r.fileSha256[n],'ARCD member hash mismatch');
 const source=req(z,'registration/model.glb');assert(m.geometry.modelSha256===sha(source),'archive model source mismatch');
 return {m,r,source};
}
function glb(bytes){
 const b=Buffer.from(bytes);assert(b.length>28&&b.readUInt32LE(0)===0x46546c67&&b.readUInt32LE(4)===2&&b.readUInt32LE(8)===b.length,'invalid GLB');
 const n=b.readUInt32LE(12);assert(b.readUInt32LE(16)===0x4e4f534a&&n%4===0&&20+n+8<=b.length,'invalid GLB JSON');
 const j=parse(b.subarray(20,20+n)),o=20+n,s=b.readUInt32LE(o);
 assert(b.readUInt32LE(o+4)===0x004e4942&&o+8+s===b.length&&s%4===0,'invalid GLB binary');
 return {j,bin:b.subarray(o+8)};
}
function meshes(g){
 const {j,bin}=g;assert(j.buffers.length===1&&j.buffers[0].byteLength<=bin.length&&!j.buffers[0].uri&&j.scenes.length===1&&eq(j.scenes[0].nodes,j.nodes.map((_,i)=>i)),'unsupported GLB scene');
 const comp={5126:[4,'readFloatLE'],5125:[4,'readUInt32LE'],5123:[2,'readUInt16LE'],5121:[1,'readUInt8']},widths={SCALAR:1,VEC2:2,VEC3:3};
 function accessor(i){
  const a=j.accessors[i],v=j.bufferViews[a?.bufferView],c=comp[a?.componentType],w=widths[a?.type];
  assert(a&&v&&c&&w&&Number.isInteger(a.count)&&a.count>0&&a.count<1e6&&!a.sparse&&!a.normalized&&v.buffer===0,'unsupported GLB accessor');
  const [size,read]=c,start=(v.byteOffset??0)+(a.byteOffset??0),stride=v.byteStride??size*w,last=start+(a.count-1)*stride+size*w;
  assert(Number.isInteger(start)&&start>=0&&Number.isInteger(stride)&&stride>=size*w&&last<=bin.length&&last<=(v.byteOffset??0)+v.byteLength,'GLB accessor bounds');
  const rows=Array.from({length:a.count},(_,k)=>Array.from({length:w},(_,l)=>bin[read](start+k*stride+l*size)));
  assert(rows.every(r=>r.every(Number.isFinite)),'non-finite GLB attribute');return {component:a.componentType,type:a.type,rows};
 }
 return j.nodes.map((n,i)=>{
  assert(typeof n.name==='string'&&n.mesh===i&&!n.children&&!n.skin&&!n.rotation&&!n.scale&&!(n.matrix&&n.translation),'unsupported GLB node hierarchy/TRS');
  const matrix=n.matrix??(n.translation?[...identity.slice(0,12),...n.translation,1]:identity);assert(matrix.length===16&&matrix.every(Number.isFinite),'invalid GLB node matrix');
  assert(rigid(matrix),'unsupported nonrigid node matrix');
  const primitives=j.meshes[n.mesh].primitives.map(p=>{
   assert((p.mode??4)===4&&Number.isInteger(p.indices)&&p.attributes&&Object.hasOwn(p.attributes,'POSITION')&&Object.hasOwn(p.attributes,'TEXCOORD_0'),'unsupported GLB primitive');
   const a=Object.fromEntries(Object.entries(p.attributes).map(([k,v])=>[k,accessor(v)])),ind=accessor(p.indices);
   assert(a.POSITION.type==='VEC3'&&a.POSITION.component===5126&&ind.type==='SCALAR'&&[5121,5123,5125].includes(ind.component)&&ind.rows.length%3===0&&ind.rows.every(r=>r[0]<a.POSITION.rows.length)&&Object.values(a).every(v=>v.rows.length===a.POSITION.rows.length),'invalid geometry count/index');
   const world=a.POSITION.rows.map(r=>point(matrix,r));
   const normals=a.NORMAL?.rows.map(r=>unit(vector(matrix,r)))??null;
   return {a,ind,world,normals,material:p.material};
  });return {name:n.name,matrix,primitives};
 });
}
function compareGeometry(base,other,matrices){
 assert(base.length===other.length&&base.length>1&&matrices.length===base.length,'GLB node count mismatch');let max=0,maxNormal=0,vertices=0;
 for(let i=0;i<base.length;i++){
  const a=base[i],b=other[i],m=matrices[i];
  assert(a.name===b.name&&a.primitives.length===b.primitives.length&&arrayClose(b.matrix,m,1e-7),'GLB node identity/matrix mismatch');
  for(let k=0;k<a.primitives.length;k++){
   const p=a.primitives[k],q=b.primitives[k];
   assert(eq(p.a,q.a)&&eq(p.ind,q.ind)&&p.material===q.material&&p.world.length===q.world.length,'GLB local positions, UVs, normals, indices or material assignment changed');
   for(let l=0;l<p.world.length;l++){
    const expected=point(m,p.a.POSITION.rows[l]),error=Math.hypot(...q.world[l].map((x,j)=>x-expected[j]));
    assert(error<1e-7,'GLB world vertex mismatch');max=Math.max(max,error);vertices++;
    if(p.normals){const n=unit(vector(m,p.a.NORMAL.rows[l])),e=Math.hypot(...q.normals[l].map((x,j)=>x-n[j]));assert(e<1e-6,'GLB world normal mismatch');maxNormal=Math.max(maxNormal,e);}
   }
  }
 }return {maxWorldErrorMeters:max,maxNormalError:maxNormal,vertices,nodes:base.length};
}
const sortedIds=a=>{assert(Array.isArray(a)&&a.length>0&&a.every(i=>Number.isInteger(i)&&i>=0)&&new Set(a).size===a.length,'invalid target selection');return a.slice().sort((a,b)=>a-b);};
const exactTargetIds=(a,b)=>eq(sortedIds(a),sortedIds(b));
function applyHistory(base,modeling,registrationSha){
 const matrices=base.map(n=>n.matrix.slice());
 if(!modeling)return matrices;
 assert(modeling.modelSha256===registrationSha&&modeling.binding===registrationSha.slice(0,32)&&modeling.version===1&&Array.isArray(modeling.steps)&&Array.isArray(modeling.nativeSteps)&&modeling.steps.length===modeling.nativeSteps.length,'invalid stored matrix history binding');
 for(let i=0;i<modeling.steps.length;i++){
  const s=modeling.steps[i],native=modeling.nativeSteps[i],ids=sortedIds(s.targets.map(t=>t.id));
  assert(rigid(s.matrix)&&eq(s.matrix,native.matrix)&&ids.every(id=>id<base.length)&&eq(ids.map(id=>base[id].name).sort(),native.targets.map(t=>t.object).sort()),'stored native target/matrix mismatch');
  for(const id of ids)matrices[id]=mul(s.matrix,matrices[id]);
 }
 return matrices;
}
const numericCode=k=>k==='-'?'Minus':k==='.'?'Period':'Digit'+k;
const decimalText=/^-?(?:0|[1-9]\d*)(?:\.\d+)?$/;
function cursorFromSetup(source,setup,events){
 const prev=source.m.paint.sceneCursor??[0,0,0],next=setup.m.paint.sceneCursor;
 assert(arrayClose(prev,prev)&&prev.length===3&&Array.isArray(next)&&next.length===3&&next.every(Number.isFinite),'missing saved scene cursor');
 const changed=next.map((v,i)=>i).filter(i=>!close(next[i],prev[i]));
 assert(Array.isArray(events)&&events.length>0&&events.every((e,i)=>e.isTrusted===true&&Number.isFinite(e.t)&&(!i||e.t>events[i-1].t))&&events.some(e=>e.type==='pointerdown'&&e.ctrlKey===true&&e.target==='BUTTON'),'missing trusted cursor/selection setup');
 const groups=[];let current=null;
 for(const e of events){
  if(e.type==='pointerdown'&&e.target==='INPUT'){
   assert(!current&&Number.isFinite(e.clientY),'unexpected cursor input field');current={y:e.clientY,keys:[]};
  }else if(e.type==='keydown'&&e.target==='INPUT'){
   assert(current,'unbound cursor input');
   if(e.key==='Tab'){const [ctrl,a,...digits]=current.keys;assert(ctrl?.key==='Control'&&ctrl.ctrlKey===true&&a?.key==='a'&&a.ctrlKey===true&&digits.length>0&&digits.every(x=>x.code===numericCode(x.key)&&!x.ctrlKey),'invalid cursor entry');const v=digits.map(x=>x.key).join('');assert(decimalText.test(v),'invalid cursor decimal');groups.push({y:current.y,value:Number(v)});current=null;}
   else current.keys.push(e);
  }
 }
 assert(!current&&groups.length===changed.length&&groups.every((g,i)=>close(g.value,next[changed[i]])&&(!i||g.y>groups[i-1].y)),'saved cursor differs from actual input field events');
 return next;
}
const png=b=>b.length>32&&b.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))&&b.toString('ascii',12,16)==='IHDR'&&b.includes(Buffer.from('IDAT'))&&b.includes(Buffer.from('IEND'));
export function verifyArachneUiRecording({packageBytes,expected,runtimeBuildBytes,rustToolBytes,screenshotBytes}={}){
 try{
  const rotation=expected?.case==='ui-flow-cursor-rotation-z',translation=expected?.case==='ui-flow-object-translation';
  assert(expected?.software==='Arachne'&&(rotation||translation||expected.case==='ui-flow-object-translation-y')&&expected.step===1&&digest(expected.packageSha256)&&sha(packageBytes)===expected.packageSha256,'missing independently authorized package root');
  assert(digest(expected.runtimeBuildSha256)&&sha(runtimeBuildBytes)===expected.runtimeBuildSha256&&digest(expected.rustToolSha256)&&sha(rustToolBytes)===expected.rustToolSha256,'runtime identity mismatch');
  const files=zip(packageBytes),run=rotation||translation?expected.runDirectory:'run';
  assert(/^run(?:[1-9][0-9]*)?$/.test(run),'invalid recording run directory');
  const R=n=>req(files,run+'/'+n),J=n=>parse(R(n)),build=parse(runtimeBuildBytes);
  assert(req(files,'official-build-info.json').equals(runtimeBuildBytes)&&build.version==='0.4.0'&&build.sourceDirty===false&&build.sourceCommit===expected.runtimeSource,'official runtime identity mismatch');
  // Verify source manifest from actual bytes as a second integrity check, while
  // independent package digest, not this manifest, is the authorization root.
  const sums=req(files,'SHA256SUMS.txt').toString('utf8').trim().split(/\r?\n/),names=[];
  for(const entry of sums){const m=/^([a-f0-9]{64})  (.+)$/.exec(entry);assert(m&&sha(req(files,m[2]))===m[1],'package SHA manifest mismatch');names.push(m[2]);}
  assert(new Set(names).size===names.length&&eq(names.slice().sort(),[...files.keys()].filter(n=>n!=='SHA256SUMS.txt').sort()),'incomplete package SHA manifest');
  const sourceBytes=req(files,'source.arcd'),source=archive(sourceBytes),setup=rotation||translation?archive(R('setup.arcd')):source,moved=archive(R('moved.arcd')),restored=archive(R('restored.arcd')),replayed=archive(R('replayed.arcd'));
  const inputSha=sha(sourceBytes),registrationSha=sha(source.source);
  assert(inputSha===expected.sourceArchiveSha256&&source.source.equals(R('registration-base.glb'))&&[setup,moved,restored,replayed].every(a=>a.source.equals(source.source)),'source archive/registration changed');
  const start=setup.m.revision,prefix=source.m.modeling;
  assert(Number.isInteger(start)&&start>=0&&eq([moved.m.revision,restored.m.revision,replayed.m.revision],[start+1,start+2,start+3])&&eq(setup.m.modeling,prefix)&&eq(restored.m.modeling,prefix)&&eq(moved.m.modeling,replayed.m.modeling),'unexpected ARCD revision or recipe history');
  if(!rotation&&!translation)assert(source.m.revision===0&&start===0&&!prefix,'unexpected legacy translation history');
  if(translation||rotation){
   assert(eq(source.m.geometry,setup.m.geometry)&&[moved,restored,replayed].every(a=>eq(a.m.paint,setup.m.paint)),'setup cursor or paint/history changed during transaction');
   const ignoreCursor=p=>Object.fromEntries(Object.entries(p).filter(([k])=>!['sceneCursor','workingColorSpace'].includes(k)));
   assert(eq(ignoreCursor(source.m.paint),ignoreCursor(setup.m.paint))&&(source.m.paint.workingColorSpace??'srgb')===(setup.m.paint.workingColorSpace??'srgb'),'unexpected setup paint mutation');
  }
  const open=J('open.json'),queries=['before','moved','restored','replayed'].map(n=>J(n+'-query.json')),ids=sortedIds(queries[0].selection),project=open.project;
  assert((rotation||translation?exactTargetIds(ids,expected.objectIds):eq(ids,[expected.objectId]))&&open.revision===0&&typeof project==='string'&&project===expected.projectId&&queries.every((q,i)=>q.project===project&&q.revision===start+i&&exactTargetIds(q.selection,ids)&&q.workspace==='modeling'&&q.viewportReady===true&&q.controls.some(c=>c.id==='viewport.mode'&&c.value==='object'&&c.enabled===true)&&q.controls.some(c=>c.id==='viewport.transform'&&c.gesture==='drag'&&c.enabled===true)),'actual selection/revision/tool state mismatch');
  const flow=J('recorded-flow.json'),steps=flow.steps;
  assert(flow.version===1&&steps.length===3&&steps[0].op==='click'&&steps[0].target==='workspace.modeling'&&steps[1].op==='view'&&steps[2].op==='drag'&&steps[2].target==='viewport.transform'&&steps[2].writes===1,'unexpected UI Flow operations');
  const gesture=steps[2].value,path=gesture.path,endpoint=path.at(-1).slice(1);
  assert(gesture.kind==='objects'&&exactTargetIds(gesture.ids,ids)&&gesture.model===registrationSha&&path.length>=2&&arrayClose(path[0].slice(1),identity)&&path.every((r,i)=>r.length===17&&r.every(Number.isFinite)&&r[0]>=0&&(!i||r[0]>=path[i-1][0])&&rigid(r.slice(1))),'invalid recorded object matrix path');
  const events=J('trusted-key-events.json'),letter=rotation?'r':'g',axis=rotation?'z':translation?events[1]?.key:'y';
  assert(['x','y','z'].includes(axis),'unsupported actual translation axis');
  assert(Array.isArray(events)&&events.length>=4&&events.every((e,i)=>e.type==='keydown'&&e.target==='CANVAS'&&e.isTrusted===true&&!e.ctrlKey&&!e.shiftKey&&Number.isFinite(e.t)&&(!i||e.t>events[i-1].t))&&events[0].key===letter&&events[0].code==='Key'+letter.toUpperCase()&&events[1].key===axis&&events[1].code==='Key'+axis.toUpperCase()&&events.at(-1).key==='Enter'&&events.at(-1).code==='Enter','missing actual trusted object-transform input');
  const digitEvents=events.slice(2,-1),decimal=digitEvents.map(e=>e.key).join(''),number=Number(decimal);
  assert(decimalText.test(decimal)&&Number.isFinite(number)&&number!==0&&digitEvents.every(e=>e.code===numericCode(e.key))&&expected.operation===letter.toUpperCase()+' '+axis.toUpperCase()+' '+decimal+' Enter','wrong actual numeric input');
  let matrix,delta=null,cursor=null,pivot=null,axisError=null;
  if(rotation){
   assert(Math.abs(number)<=180,'unsupported rotation range');
   cursor=cursorFromSetup(source,setup,J('setup-trusted-events.json'));pivot=[cursor[0],cursor[2],-cursor[1]];
   const setupSave=J('setup-save.json');assert(setupSave.project===project&&setupSave.revision===start&&start===cursor.filter((v,i)=>!close(v,(source.m.paint.sceneCursor??[0,0,0])[i])).length,'setup revision does not match actual changed cursor fields');
   matrix=rotationYAt(number,pivot);
   assert(path.every(r=>{const m=r.slice(1),angle=Math.atan2(m[8],m[0])*180/Math.PI;return arrayClose(m,rotationYAt(angle,pivot));}),'recorded intermediate rotations do not share actual cursor axis');
   axisError=Math.max(...[-.005,0,.005].map(y=>{const p=[pivot[0],pivot[1]+y,pivot[2]];return Math.hypot(...point(endpoint,p).map((v,k)=>v-p[k]));}));assert(axisError<1e-8,'recorded cursor axis moved');
  }else{
   if(!translation)assert(number>0,'unsupported legacy translation');
   else{
    const setupSave=J('setup-save.json'),setupEvents=J('setup-trusted-events.json');
    assert(setupSave.project===project&&setupSave.revision===start&&start===0&&eq(source.m.paint.sceneCursor,setup.m.paint.sceneCursor)&&Array.isArray(setupEvents)&&setupEvents.every((e,i)=>e.isTrusted===true&&Number.isFinite(e.t)&&(!i||e.t>setupEvents[i-1].t))&&(ids.length===1||setupEvents.some(e=>e.type==='pointerdown'&&e.ctrlKey===true)),'actual translation selection/setup mismatch');
   }
   // User axes are Z-up. Convert orthogonal user displacement to glTF Y-up.
   const user=[0,0,0];user['xyz'.indexOf(axis)]=number;delta=[user[0],user[2],-user[1]];
   matrix=[...identity];matrix.splice(12,3,...delta);
   assert(path.every(r=>arrayClose(r.slice(1).map((x,k)=>k>=12&&k<=14?0:x),identity)),'translation path contains rotation');
   if(translation){const gltfAxis=delta.findIndex(v=>v!==0);assert(path.every(r=>r.slice(13,16).every((x,k)=>k===gltfAxis||close(x,0))),'recorded translation strays from actual constrained axis');}
  }
  assert(arrayClose(endpoint,matrix),'actual key route not equivalent to GLTF matrix endpoint');
  const beforeGeom=glb(source.source),base=meshes(beforeGeom),objects=ids.map(id=>base[id]?.name);
  assert(objects.every(n=>typeof n==='string')&&moved.m.modeling.modelSha256===registrationSha&&eq(moved.m.modeling.steps,[...(prefix?.steps??[]),{matrix:endpoint,targets:ids.map(id=>({id}))}])&&eq(moved.m.modeling.nativeSteps,[...(prefix?.nativeSteps??[]),{matrix:endpoint,targets:objects.map(object=>({object}))}]),'ARCD modeled operation not bound to recorded gesture/target/prefix');
  // Native prefix applies to registered origin, not the already folded effective
  // GLB. Preserve earlier transforms and append exactly the observed gesture.
  const beforeMatrices=applyHistory(base,prefix,registrationSha),endMatrices=applyHistory(base,moved.m.modeling,registrationSha);
  const expectedMatrices=beforeMatrices.map((m,id)=>ids.includes(id)?mul(matrix,m):m);
  assert(endMatrices.every((m,i)=>arrayClose(m,expectedMatrices[i])),'stored ARCD prefix application differs from expected route');
  const recStart=J('record-start.json'),recStop=J('record-stop.json'),restore=J('restore.json'),replay=J('replay-result.json');
  assert(recStart.project===project&&recStart.revision===start&&exactTargetIds(recStart.selection,ids)&&recStop.steps===3&&eq(recStop.warnings,[])&&restore.project===project&&restore.previousRevision===start+1&&restore.revision===start+2&&restore.steps===1&&replay.initial.project===project&&replay.initial.revision===start+2&&replay.final.project===project&&replay.final.revision===start+3&&exactTargetIds(replay.final.selection,ids)&&eq(replay.trace.map(t=>[t.op,t.revision]),[['click',start+2],['view',start+2],['drag',start+3]])&&J('negative-stale-revision.json').status===6,'actual replay/undo evidence mismatch');
  if(rotation||translation){const wrong=J('negative-wrong-model.json');assert(wrong.status===6&&JSON.parse(wrong.stdout).final.revision===start+3,'wrong model replay did not remain nonmutating');}
  if(translation&&files.has(run+'/negative-missing-target.json')){const rejected=J('negative-missing-target.json'),info=JSON.parse(rejected.stdout);assert(rejected.status===6&&info.final.revision===start+3&&info.failed.value.ids.some(id=>id>=base.length)&&info.passed===false,'invalid missing-target rejection');}
  const security=J('browser-security.json');
  assert(security.launcher==='official render-browser.mjs launchRenderBrowser'&&security.requestedChromiumSandbox===true&&eq(security.actualSandboxDisablingArgs,[])&&!security.commandLine.some(x=>/^--(?:no-sandbox|single-process|disable-[\w-]*sandbox)(?:=|$)/.test(x)),'unsafe or not actual official browser');
  const g=['moved','restored','replayed'].map(n=>glb(R(n+'-effective.glb'))),comparisons=g.map((x,i)=>compareGeometry(base,meshes(x),i===1?beforeMatrices:expectedMatrices));
  assert(g[0].bin.equals(g[2].bin)&&g[0].j.asset.extras.arachne.revision===start+1&&g[1].j.asset.extras.arachne.revision===start+2&&g[2].j.asset.extras.arachne.revision===start+3,'effective Rust GLB revision/geometry mismatch');
  const movedJson=structuredClone(g[0].j);movedJson.asset.extras.arachne.revision=start+3;assert(eq(movedJson,g[2].j),'moved/replayed effective GLB differs beyond revision');
    let registeredCopy=null;
  if(translation&&expected.sourceBlendSha256){
   // This origin is optional but independently anchored when advertised.
   // It says registration-copy provenance, not that any Blender authoring
   // was a verified Arachne GUI action.
   const original=glb(req(files,'export/frame-1.glb')),uvCopy=glb(req(files,'export-uv/frame-1.glb'));
   const origin=parse(req(files,'export/extraction.json')),uvOrigin=parse(req(files,'export-uv/extraction.json'));
   const hasUV=x=>x.j.meshes.every(m=>m.primitives.every(p=>Object.hasOwn(p.attributes,'TEXCOORD_0')));
   const noUV=x=>x.j.meshes.every(m=>m.primitives.every(p=>!Object.hasOwn(p.attributes,'TEXCOORD_0')));
   assert(digest(expected.sourceBlendSha256)&&sha(req(files,'headphones.blend'))===expected.sourceBlendSha256&&origin.origin===expected.blenderSourceCommit&&uvOrigin.origin===origin.origin&&uvOrigin.registrationUv==='Blender Smart UV Project on isolated evaluated copies'&&noUV(original)&&hasUV(uvCopy)&&hasUV(beforeGeom),'invalid Blender registration-copy origin');
   // Original geometry equivalence is separate offline evidence; this UI
   // verifier binds original authoring/UV-copy bytes but upgrades only move.
   registeredCopy=Object.freeze({sourceKind:'blender-registration-copy',sourceBlendSha256:expected.sourceBlendSha256,sourceCommit:origin.origin,registrationCopyUvAdded:true,originalAuthoringGuiVerified:false});
  }
  const screenshots=['01-before.png' ,'02-keyboard-modal.png','03-moved.png'];
  assert(screenshots.every(n=>png(R(n)))&&new Set(screenshots.map(n=>sha(R(n)))).size===3&&screenshots.includes(expected.screenshotName)&&png(Buffer.from(screenshotBytes))&&R(expected.screenshotName).equals(Buffer.from(screenshotBytes)),'not an actual recorded screenshot for this run');
  const keys=Object.freeze([letter.toUpperCase(),axis.toUpperCase(),decimal,'Enter']),proof=Object.freeze({kind:'gui-replayed',software:'Arachne',actualInput:true,checked:true,sameOperation:true,sameState:true,step:1,operation:expected.operation,case:expected.case,scope:'Arachne · 实测物体变换',basis:'official UI Flow + actual trusted keyboard events + ARCD and Rust GLB world mesh verified',keys,evidenceSha256:expected.packageSha256,screenshotSha256:sha(screenshotBytes),sourceArchiveSha256:inputSha,registrationSha256:registrationSha,...(rotation?{operationKind:'rotation',objectIds:Object.freeze(ids),objectNames:Object.freeze(objects),angleDegrees:number,userCursorMeters:Object.freeze(cursor),gltfPivotMeters:Object.freeze(pivot),axisGltf:Object.freeze([0,1,0]),axisErrorMeters:axisError,prefixOperations:prefix?.steps?.length??0,maxNormalError:Math.max(...comparisons.map(x=>x.maxNormalError))} :translation?{operationKind:'translation',userAxis:axis.toUpperCase(),amountMeters:number,prefixOperations:prefix?.steps?.length??0,maxNormalError:Math.max(...comparisons.map(x=>x.maxNormalError)),objectIds:Object.freeze(ids),objectNames:Object.freeze(objects),deltaMeters:Object.freeze(delta),...(registeredCopy?{registeredCopy}:{})}:{objectId:ids[0],objectName:objects[0],deltaMeters:Object.freeze(delta)}),maxWorldErrorMeters:Math.max(...comparisons.map(x=>x.maxWorldErrorMeters)),nodeCount:base.length,vertexCount:comparisons[0].vertices,hasHistoricalTiming:false,sourceKind:'recorded-ui'});
  // Exact authorized context object + contents and actual screenshot bytes.
  checked.set(proof,Object.freeze({expected,serialized:JSON.stringify(expected)}));return proof;
 }catch(e){return null;}
}
export function isTrustedArachneUiRecording(value,context){
 const binding=checked.get(value);return !!binding&&binding.expected===context&&binding.serialized===JSON.stringify(context)&&context.software==='Arachne';
}
