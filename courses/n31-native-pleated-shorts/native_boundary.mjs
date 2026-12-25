import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [consoleDir,filename,node]=process.argv.slice(2);
const {unpack,loadPart}=await import(pathToFileURL(path.join(consoleDir,'mesh-glb.mjs')));
const mesh=loadPart(unpack(await fs.readFile(filename)),Number(node),0,true,true);
const edges=new Map(),points=new Map(),rep=new Map();
mesh.renderIds.forEach((id,i)=>{if(!rep.has(id))rep.set(id,i);});
for(const face of mesh.faces.values())for(let i=0;i<face.length;i++){
 const a=face[i],b=face[(i+1)%face.length];points.set(a.id,a.p.toArray());points.set(b.id,b.p.toArray());
 const key=a.id<b.id?a.id+':'+b.id:b.id+':'+a.id;
 if(!edges.has(key))edges.set(key,[]);
 edges.get(key).push([a.id,b.id]);
}
const boundary=[...edges.values()].filter(arr=>arr.length===1).map(a=>a[0]);
const adj=new Map();
for(const [a,b] of boundary){if(!adj.has(a))adj.set(a,[]);if(!adj.has(b))adj.set(b,[]);adj.get(a).push(b);adj.get(b).push(a);}
if([...adj.values()].some(a=>a.length!==2))throw Error('non-cycle boundary');
const loops=[],visited=new Set();
for(const start of adj.keys()){
 if(visited.has(start))continue;
 const loop=[];let pre=null,v=start;
 do{loop.push(v);visited.add(v);const nxt=adj.get(v).find(x=>x!==pre);pre=v;v=nxt;}while(v!==start);
 loops.push(loop.map(id=>({id,row:rep.get(id),p:points.get(id)})));
}
console.log(JSON.stringify({loops,boundaryEdges:boundary.map(([a,b])=>({rows:[rep.get(a),rep.get(b)],p:[points.get(a),points.get(b)]})),faces:mesh.faces.size,vertices:points.size,edges:edges.size,nonManifoldEdges:[...edges.values()].filter(a=>a.length>2).length,sameDirectionEdges:[...edges.values()].filter(a=>a.length===2&&a[0][0]===a[1][0]).length}));
