import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [runtime,first,second,out]=process.argv.slice(2);
const c=path.join(runtime,'workspace/workbench/console');
const {unpack,loadPart}=await import(pathToFileURL(path.join(c,'mesh-glb.mjs')));
const {loftMesh}=await import(pathToFileURL(path.join(c,'mesh-loft.mjs')));
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,m)=>{if(!v)throw Error(m)};
const oldBytes=await fs.readFile(path.join(first,'final.glb')),newBytes=await fs.readFile(path.join(second,'final.glb')),old=unpack(oldBytes),now=unpack(newBytes);
const op=JSON.parse(await fs.readFile(path.join(first,'authoring/op-013.json'),'utf8')).operation;
const ref=loftMesh(op),ps=new Map();
for(const f of ref.faces.values())for(const p of f)ps.set(p.id,p.p.toArray());
const rings=new Map();for(const [id,p] of ps){const k=Math.floor(id/op.segments);if(!rings.has(k))rings.set(k,[]);rings.get(k).push(p);}
const centroid=pts=>[0,1,2].map(i=>pts.reduce((s,p)=>s+p[i],0)/pts.length);
const centers=new Map([...rings].map(([k,p])=>[k,centroid(p)]));
const pow=t=>Math.abs(t)<1e-8?0:Math.sign(t)*Math.pow(Math.abs(t),.26);
const targets=new Map();
for(const [id,p] of ps){const ctr=centers.get(Math.floor(id/op.segments)),ang=2*Math.PI*(id%op.segments)/op.segments,cs=Math.cos(ang),sn=Math.sin(ang),ratio=Math.abs(sn)>1e-7?pow(sn)/sn:1;targets.set(id,[ctr[0]+op.sections[0][3]/1000*pow(cs),ctr[1]+(p[1]-ctr[1])*ratio,ctr[2]+(p[2]-ctr[2])*ratio]);}
function actual(file,node){
 const mesh=loadPart(file,node,0,true,true),m=new Map();for(const f of mesh.faces.values())for(const p of f)m.set(p.id,p.p.toArray());return [...m.values()];
}
const before=actual(old,1),after=actual(now,1),used1=new Set(),used2=new Set();
const near=(pts,p,used)=>{let d=Infinity,at=-1;pts.forEach((q,i)=>{let e=Math.hypot(...p.map((v,j)=>v-q[j]));if(e<d){d=e;at=i;}});check(d<1e-7&&!used.has(at),'point not mapped bijectively '+d);used.add(at);return pts[at];};
const adjustment=JSON.parse(await fs.readFile(path.join(second,'tail-adjustment.json'),'utf8')), [z0,z1]=adjustment.unchangedCentralRangeM;
const adjust=p=>[p[0],p[1],p[2]<z0?z0+(p[2]-z0)*adjustment.leftScale:p[2]>z1?z1+(p[2]-z1)*adjustment.rightScale:p[2]];
const r1=new Map(),r2=new Map();let centerPoints=0,maxCenterDelta=0;
for(const [id,p] of targets){
 const q=near(before,p,used1),r=near(after,adjust(q),used2),k=Math.floor(id/op.segments);
 if(!r1.has(k)){r1.set(k,[]);r2.set(k,[]);}r1.get(k).push(q);r2.get(k).push(r);
 if(q[2]>=z0&&q[2]<=z1){maxCenterDelta=Math.max(maxCenterDelta,Math.hypot(...q.map((x,j)=>x-r[j])));centerPoints++;}
}
check(used1.size===before.length&&used2.size===after.length&&maxCenterDelta===0,'central geometry or mapping mismatch');
const ringCentroids=m=>[...m.entries()].sort((a,b)=>a[0]-b[0]).map(([,p])=>centroid(p)),cent1=ringCentroids(r1),cent2=ringCentroids(r2);
const length=pts=>pts.slice(1).reduce((s,p,i)=>s+Math.hypot(...p.map((v,j)=>v-pts[i][j])),0);
const lengths=[length(cent1),length(cent2)],ends=[cent1[0],cent1.at(-1),cent2[0],cent2.at(-1)];
check(Math.abs(lengths[0]-lengths[1])<1e-7&&Math.abs((ends[2][2]-ends[0][2])-.010)<1e-7&&Math.abs((ends[3][2]-ends[1][2])-.010)<1e-7,'length exchange mismatch');
function geometrySignature(file,node){
 const nd=file.doc.nodes[node],prims=file.doc.meshes[nd.mesh].primitives;
 return prims.map((p,j)=>{const m=loadPart(file,node,j,true,true);const faces=[...m.faces.values()].map(row=>{const pts=row.map(p=>p.p.toArray().join(','));let i=pts.indexOf(pts.slice().sort()[0]);return [...pts.slice(i),...pts.slice(0,i)].join(';');}).sort();return {material:file.doc.materials[p.material],faces};});
}
const buckle=JSON.stringify(geometrySignature(old,0))===JSON.stringify(geometrySignature(now,0)),anchor=JSON.stringify(geometrySignature(old,2))===JSON.stringify(geometrySignature(now,2));check(buckle&&anchor,'bystander buckle or anchor changed');
await fs.writeFile(out,JSON.stringify({status:'pass',basis:'all actual first/second native ring vertices uniquely matched, centers recomputed from actual geometry; source correspondence not GUI',sourceSHA256:sha(oldBytes),adjustedSHA256:sha(newBytes),rings:cent1.length,ringVertices:before.length,centerVerticesUnchanged:centerPoints,maxCenterDeltaM:maxCenterDelta,centerlineLengthMm:lengths.map(x=>x*1000),lengthDifferenceMm:(lengths[1]-lengths[0])*1000,leftEndShiftMm:(ends[2][2]-ends[0][2])*1000,rightEndShiftMm:(ends[3][2]-ends[1][2])*1000,buckleUnchanged:buckle,anchorUnchanged:anchor,scope:'two static positions; no continuous sliding, lock, sewing, load or friction simulation'},null,2)+'\n',{flag:'wx'});
console.log('PASS',lengths.map(x=>x*1000),'center points unchanged',centerPoints);
