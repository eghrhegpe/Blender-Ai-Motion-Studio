import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve(process.argv[2]);
const src=path.join(root,'workbench','console');
const {unpack,loadPart,boundary}=await import(pathToFileURL(path.join(src,'mesh-glb.mjs')));
const {evaluateMesh,meshHistory}=await import(pathToFileURL(path.join(src,'hard-surface.mjs')));
import {createHash} from 'node:crypto';
const dir=path.resolve(process.argv[3])+path.sep,sha=b=>createHash('sha256').update(b).digest('hex'),out={};
const raw=fs.readFileSync(dir+'original.glb'),uv=fs.readFileSync(dir+'uv.glb');
const inspect=b=>{const f=unpack(b);return f.doc.nodes.flatMap((n,i)=>n.mesh==null?[]:f.doc.meshes[n.mesh].primitives.map((p,j)=>{let row={node:i,primitive:j,name:n.name,material:f.doc.materials[p.material]?.name,triangles:f.doc.accessors[p.indices].count/3};try{const m=loadPart(f,i,j);const kinds={};for(const face of m.faces.values())kinds[face.length]=(kinds[face.length]??0)+1;row={...row,editFaces:kinds,boundary:boundary([...m.faces.values()]).length}}catch(e){row.error=e.message}return row}));};
out.original=inspect(raw);out.uv=inspect(uv);const lid=out.uv.find(q=>q.name.includes('lid'));
const op={type:'autoQuad',node:lid.node,primitive:lid.primitive,targetFaces:0,curvature:0,protect:true,symmetry:false};out.op=op;
try{let t=performance.now();const r=await evaluateMesh(uv,{operation:op});out.quadMs=performance.now()-t;out.quad=inspect(r.bytes);out.history=meshHistory(r.bytes);fs.writeFileSync(dir+'arachne-quad.glb',r.bytes);out.inputUnchanged=sha(uv)===sha(fs.readFileSync(dir+'uv.glb'))}catch(e){out.quadError=e.stack}
console.log(JSON.stringify(out,null,2));fs.writeFileSync(dir+'arachne-geometry.json',JSON.stringify(out,null,2));
