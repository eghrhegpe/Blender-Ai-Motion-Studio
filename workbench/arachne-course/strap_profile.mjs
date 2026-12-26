import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [c,file,opFile,nodeId]=process.argv.slice(2);
const {unpack,loadPart}=await import(pathToFileURL(path.join(c,'mesh-glb.mjs')));
const {loftMesh}=await import(pathToFileURL(path.join(c,'mesh-loft.mjs')));
const op=JSON.parse(await fs.readFile(opFile,'utf8')).operation;
const reference=loftMesh(op),native=loadPart(unpack(await fs.readFile(file)),Number(nodeId),0,true,true);
const points=new Map();for(const face of reference.faces.values())for(const a of face)points.set(a.id,a.p.toArray());
const rings=new Map();for(const [id,p] of points){const k=Math.floor(id/op.segments);if(!rings.has(k))rings.set(k,[]);rings.get(k).push(p);}
const means=new Map([...rings].map(([k,pts])=>[k,[0,1,2].map(i=>pts.reduce((s,p)=>s+p[i],0)/pts.length)]));
const targets=new Map();for(const [id,p] of points){
 const center=means.get(Math.floor(id/op.segments)),ang=2*Math.PI*(id%op.segments)/op.segments,cs=Math.cos(ang),sn=Math.sin(ang),radius=op.sections[0][3]/1000,exponent=.26;
 const signPow=t=>Math.abs(t)<1e-8?0:Math.sign(t)*Math.pow(Math.abs(t),exponent);
 const ratio=Math.abs(sn)>1e-7?signPow(sn)/sn:1;
 const r=[center[0]+radius*signPow(cs),center[1]+(p[1]-center[1])*ratio,center[2]+(p[2]-center[2])*ratio];
 targets.set(id,r);
}
const logical=new Map();for(const face of native.faces.values())for(const a of face){const p=a.p.toArray();if(logical.has(a.id)&&JSON.stringify(logical.get(a.id))!==JSON.stringify(p))throw Error('split logical coordinate');logical.set(a.id,p);}
const mapped=new Set(),moves=[],rowsSeen=new Set();let maxError=0;
for(const [row,id] of native.renderIds.entries()){
 if(rowsSeen.has(id)||!logical.has(id))continue;rowsSeen.add(id);
 const p=logical.get(id);let near=null,min=Infinity;for(const [j,q] of points){const d=Math.hypot(...p.map((v,k)=>v-q[k]));if(d<min){near=j;min=d;}}
 if(min>1e-7||mapped.has(near))throw Error('loft ring does not map uniquely '+min);mapped.add(near);maxError=Math.max(maxError,min);moves.push([row,targets.get(near)]);
}
if(mapped.size!==points.size)throw Error('native rows did not cover reference loft mesh');
console.log(JSON.stringify({basis:'native loft result matched to all native render rows; superellipse section profile, same centers and guide',maxErrorM:maxError,referenceVertices:points.size,moves},null,2));
