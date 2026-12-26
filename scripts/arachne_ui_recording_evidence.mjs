/** Arachne object-mode UI Flow evidence, not CLI candidate-route evidence.
 * Accept only an independently host-anchored actual recording package, prove
 * captured key events, official matrix gesture, archive revisions and effective
 * world geometry from bytes. No self-reported success flags or nativeSource
 * render frame can originate this brand. The current scope is one flat-mesh
 * object translation along Arachne Y (GLTF -Z), no arbitrary edit operations.
 */
import {createHash} from 'node:crypto';
import {inflateRawSync} from 'node:zlib';
const checked=new WeakMap(),sha=b=>createHash('sha256').update(b).digest('hex');
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b),assert=(x,m)=>{if(!x)throw Error(m)};
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const parse=b=>JSON.parse(Buffer.from(b).toString('utf8')),close=(a,b,e=1e-8)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<e;
const arrayClose=(a,b,e=1e-8)=>Array.isArray(a)&&a.length===b.length&&a.every((x,i)=>close(x,b[i],e));
const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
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
  assert(typeof n.name==='string'&&n.mesh===i&&!n.children&&!n.skin&&!n.rotation&&!n.scale&&!n.translation,'unsupported GLB node hierarchy/TRS');
  const matrix=n.matrix??identity;assert(matrix.length===16&&matrix.every(Number.isFinite),'invalid GLB node matrix');
  // This slice only supports pure translation in all five native snapshots.
  assert(arrayClose(matrix.map((v,k)=>k>=12&&k<=14?0:v),identity),'unsupported nontranslation node matrix');
  const primitives=j.meshes[n.mesh].primitives.map(p=>{
   assert((p.mode??4)===4&&Number.isInteger(p.indices)&&p.attributes&&Object.hasOwn(p.attributes,'POSITION')&&Object.hasOwn(p.attributes,'TEXCOORD_0'),'unsupported GLB primitive');
   const a=Object.fromEntries(Object.entries(p.attributes).map(([k,v])=>[k,accessor(v)])),ind=accessor(p.indices);
   assert(a.POSITION.type==='VEC3'&&a.POSITION.component===5126&&ind.type==='SCALAR'&&[5121,5123,5125].includes(ind.component)&&ind.rows.length%3===0&&ind.rows.every(r=>r[0]<a.POSITION.rows.length)&&Object.values(a).every(v=>v.rows.length===a.POSITION.rows.length),'invalid geometry count/index');
   const world=a.POSITION.rows.map(r=>r.map((x,k)=>x+matrix[12+k]));
   return {a,ind,world,material:p.material};
  });return {name:n.name,matrix,primitives};
 });
}
function compareGeometry(base,other,selected,delta){
 assert(base.length===other.length&&base.length>1,'GLB node count mismatch');let max=0,vertices=0;
 for(let i=0;i<base.length;i++){
  const a=base[i],b=other[i],d=i===selected?delta:[0,0,0];
  assert(a.name===b.name&&a.primitives.length===b.primitives.length&&arrayClose(b.matrix.slice(12,15).map((x,k)=>x-a.matrix[12+k]),d,1e-7),'GLB node identity/translation mismatch');
  for(let k=0;k<a.primitives.length;k++){
   const p=a.primitives[k],q=b.primitives[k];
   assert(eq(p.a,q.a)&&eq(p.ind,q.ind)&&p.material===q.material&&p.world.length===q.world.length,'GLB local positions, UVs, normals, indices or material assignment changed');
   for(let l=0;l<p.world.length;l++){
    const error=Math.hypot(...q.world[l].map((x,m)=>x-p.world[l][m]-d[m]));
    assert(error<1e-7,'GLB world vertex mismatch');max=Math.max(max,error);vertices++;
   }
  }
 }return {maxWorldErrorMeters:max,vertices,nodes:base.length};
}
const png=b=>b.length>32&&b.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))&&b.toString('ascii',12,16)==='IHDR'&&b.includes(Buffer.from('IDAT'))&&b.includes(Buffer.from('IEND'));
export function verifyArachneUiRecording({packageBytes,expected,runtimeBuildBytes,rustToolBytes,screenshotBytes}={}){
 try{
  assert(expected?.software==='Arachne'&&expected.case==='ui-flow-object-translation-y'&&expected.step===1&&digest(expected.packageSha256)&&sha(packageBytes)===expected.packageSha256,'missing independently authorized package root');
  assert(digest(expected.runtimeBuildSha256)&&sha(runtimeBuildBytes)===expected.runtimeBuildSha256&&digest(expected.rustToolSha256)&&sha(rustToolBytes)===expected.rustToolSha256,'runtime identity mismatch');
  const files=zip(packageBytes),R=n=>req(files,'run/'+n),J=n=>parse(R(n)),build=parse(runtimeBuildBytes);
  assert(req(files,'official-build-info.json').equals(runtimeBuildBytes)&&build.version==='0.4.0'&&build.sourceDirty===false&&build.sourceCommit===expected.runtimeSource,'official runtime identity mismatch');
  // Verify source manifest from actual bytes as a second integrity check, while
  // independent package digest, not this manifest, is the authorization root.
  const sums=req(files,'SHA256SUMS.txt').toString('utf8').trim().split(/\r?\n/),names=[];
  for(const entry of sums){const m=/^([a-f0-9]{64})  (.+)$/.exec(entry);assert(m&&sha(req(files,m[2]))===m[1],'package SHA manifest mismatch');names.push(m[2]);}
  assert(new Set(names).size===names.length&&eq(names.slice().sort(),[...files.keys()].filter(n=>n!=='SHA256SUMS.txt').sort()),'incomplete package SHA manifest');
  const sourceBytes=req(files,'source.arcd'),source=archive(sourceBytes),moved=archive(R('moved.arcd')),restored=archive(R('restored.arcd')),replayed=archive(R('replayed.arcd'));
  const inputSha=sha(sourceBytes),registrationSha=sha(source.source);
  assert(inputSha===expected.sourceArchiveSha256&&source.source.equals(R('registration-base.glb'))&&[moved,restored,replayed].every(a=>a.source.equals(source.source)),'source archive/registration changed');
  assert(eq([source.m.revision,moved.m.revision,restored.m.revision,replayed.m.revision],[0,1,2,3])&&!source.m.modeling&&!restored.m.modeling&&eq(moved.m.modeling,replayed.m.modeling),'unexpected ARCD revision or recipe history');
  const open=J('open.json'),queries=['before','moved','restored','replayed'].map(n=>J(n+'-query.json')),id=queries[0].selection?.[0],project=open.project;
  assert(Number.isInteger(id)&&id>=0&&id===expected.objectId&&open.revision===0&&typeof project==='string'&&project===expected.projectId&&queries.every((q,i)=>q.project===project&&q.revision===i&&eq(q.selection,[id])&&q.workspace==='modeling'&&q.viewportReady===true&&q.controls.some(c=>c.id==='viewport.mode'&&c.value==='object'&&c.enabled===true)&&q.controls.some(c=>c.id==='viewport.transform'&&c.gesture==='drag'&&c.enabled===true)),'actual selection/revision/tool state mismatch');
  const flow=J('recorded-flow.json'),steps=flow.steps;
  assert(flow.version===1&&steps.length===3&&steps[0].op==='click'&&steps[0].target==='workspace.modeling'&&steps[1].op==='view'&&steps[2].op==='drag'&&steps[2].target==='viewport.transform'&&steps[2].writes===1,'unexpected UI Flow operations');
  const gesture=steps[2].value,path=gesture.path,endpoint=path.at(-1).slice(1);
  assert(gesture.kind==='objects'&&eq(gesture.ids,[id])&&gesture.model===registrationSha&&path.length>=2&&arrayClose(path[0].slice(1),identity)&&path.every((r,i)=>r.length===17&&r.every(Number.isFinite)&&r[0]>=0&&(!i||r[0]>=path[i-1][0])&&arrayClose(r.slice(1).map((x,k)=>k>=12&&k<=14?0:x),identity)),'invalid recorded object matrix path');
  const events=J('trusted-key-events.json');
  assert(Array.isArray(events)&&events.length>=4&&events.every((e,i)=>e.type==='keydown'&&e.target==='CANVAS'&&e.isTrusted===true&&Number.isFinite(e.t)&&(!i||e.t>events[i-1].t))&&events[0].key==='g'&&events[0].code==='KeyG'&&events[1].key==='y'&&events[1].code==='KeyY'&&events.at(-1).key==='Enter'&&events.at(-1).code==='Enter','missing actual trusted object-move input');
  const digitEvents=events.slice(2,-1),decimal=digitEvents.map(e=>e.key).join('');
  assert(/^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(decimal)&&Number(decimal)>0&&digitEvents.every(e=>e.code===(e.key==='.'?'Period':'Digit'+e.key))&&expected.operation==='G Y '+decimal+' Enter','wrong actual numeric input');
  const delta=[0,0,-Number(decimal)],matrix=[...identity];matrix.splice(12,3,...delta);
  assert(arrayClose(endpoint,matrix),'actual Y movement not equivalent to GLTF -Z endpoint');
  const beforeGeom=glb(source.source),base=meshes(beforeGeom),object=base[id]?.name;
  assert(typeof object==='string'&&moved.m.modeling.modelSha256===registrationSha&&eq(moved.m.modeling.steps,[{matrix:endpoint,targets:[{id}]}])&&eq(moved.m.modeling.nativeSteps,[{matrix:endpoint,targets:[{object}]}]),'ARCD modeled operation not bound to recorded gesture/target');
  const recStart=J('record-start.json'),recStop=J('record-stop.json'),restore=J('restore.json'),replay=J('replay-result.json');
  assert(recStart.project===project&&recStart.revision===0&&eq(recStart.selection,[id])&&recStop.steps===3&&eq(recStop.warnings,[])&&restore.project===project&&restore.previousRevision===1&&restore.revision===2&&restore.steps===1&&replay.initial.project===project&&replay.initial.revision===2&&replay.final.project===project&&replay.final.revision===3&&eq(replay.final.selection,[id])&&eq(replay.trace.map(t=>[t.op,t.revision]),[['click',2],['view',2],['drag',3]])&&J('negative-stale-revision.json').status===6,'actual replay/undo evidence mismatch');
  const security=J('browser-security.json');
  assert(security.launcher==='official render-browser.mjs launchRenderBrowser'&&security.requestedChromiumSandbox===true&&eq(security.actualSandboxDisablingArgs,[])&&!security.commandLine.some(x=>/^--(?:no-sandbox|single-process|disable-[\w-]*sandbox)(?:=|$)/.test(x)),'unsafe or not actual official browser');
  const g=['moved','restored','replayed'].map(n=>glb(R(n+'-effective.glb'))),comparisons=g.map((x,i)=>compareGeometry(base,meshes(x),id,i===1?[0,0,0]:delta));
  assert(g[0].bin.equals(g[2].bin)&&g[0].j.asset.extras.arachne.revision===1&&g[1].j.asset.extras.arachne.revision===2&&g[2].j.asset.extras.arachne.revision===3,'effective Rust GLB revision/geometry mismatch');
  const movedJson=structuredClone(g[0].j);movedJson.asset.extras.arachne.revision=3;assert(eq(movedJson,g[2].j),'moved/replayed effective GLB differs beyond revision');
  const screenshots=['01-before.png','02-keyboard-modal.png','03-moved.png'];
  assert(screenshots.every(n=>png(R(n)))&&new Set(screenshots.map(n=>sha(R(n)))).size===3&&screenshots.includes(expected.screenshotName)&&png(Buffer.from(screenshotBytes))&&R(expected.screenshotName).equals(Buffer.from(screenshotBytes)),'not an actual recorded screenshot for this run');
  const keys=Object.freeze(['G','Y',decimal,'Enter']),proof=Object.freeze({kind:'gui-replayed',software:'Arachne',actualInput:true,checked:true,sameOperation:true,sameState:true,step:1,operation:expected.operation,case:expected.case,scope:'Arachne · 实测物体变换',basis:'official UI Flow + actual trusted keyboard events + ARCD and Rust GLB world mesh verified',keys,evidenceSha256:expected.packageSha256,screenshotSha256:sha(screenshotBytes),sourceArchiveSha256:inputSha,registrationSha256:registrationSha,objectId:id,objectName:object,deltaMeters:Object.freeze(delta),maxWorldErrorMeters:Math.max(...comparisons.map(x=>x.maxWorldErrorMeters)),nodeCount:base.length,vertexCount:comparisons[0].vertices,hasHistoricalTiming:false,sourceKind:'recorded-ui'});
  // Exact authorized context object + contents and actual screenshot bytes.
  checked.set(proof,Object.freeze({expected,serialized:JSON.stringify(expected)}));return proof;
 }catch(e){return null;}
}
export function isTrustedArachneUiRecording(value,context){
 const binding=checked.get(value);return !!binding&&binding.expected===context&&binding.serialized===JSON.stringify(context)&&context.software==='Arachne';
}
