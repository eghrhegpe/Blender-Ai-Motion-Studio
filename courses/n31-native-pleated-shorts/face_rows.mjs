import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const [consoleDir,filename,node]=process.argv.slice(2);
const {unpack,loadPart}=await import(pathToFileURL(path.join(consoleDir,'mesh-glb.mjs')));
const mesh=loadPart(unpack(await fs.readFile(filename)),Number(node),0,true,true);
const tris=new Map();mesh.triFaces.forEach((id,j)=>{if(!tris.has(id))tris.set(id,[]);tris.get(id).push(j);});
console.log(JSON.stringify([...mesh.faces.entries()].map(([id,f])=>({id,points:f.map(c=>c.p.toArray()),triangles:tris.get(id)}))));


