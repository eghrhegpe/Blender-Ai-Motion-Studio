import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [consoleDir,filename,node]=process.argv.slice(2);
const {unpack,loadPart}=await import(pathToFileURL(path.join(consoleDir,'mesh-glb.mjs')));
const file=unpack(await fs.readFile(filename));
const mesh=loadPart(file,Number(node),0,true,true);const used=new Map();
for (const face of mesh.faces.values()) for(const c of face) {
 const xyz=c.p.toArray(); if(used.has(c.id)&&JSON.stringify(used.get(c.id))!==JSON.stringify(xyz))throw Error('conflicting positions');used.set(c.id,xyz);
}
const selected=[],seen=new Set();for(const [i,id] of mesh.renderIds.entries())if(used.has(id)&&!seen.has(id)){selected.push([i,used.get(id)]);seen.add(id);}
if(seen.size!==used.size)throw Error('native render rows incomplete');
console.log(JSON.stringify({selected,count:mesh.renderIds.length,logicalCount:used.size,faces:mesh.faces.size}));


