import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';
if(!process.env.ARACHNE_RESOURCES)throw Error('Set ARACHNE_RESOURCES to the verified official resources directory');
const R=path.resolve(process.env.ARACHNE_RESOURCES),C=R+'/workspace/workbench/console';
const T=await import(pathToFileURL(C+'/node_modules/three/build/three.module.js'));
const {sampleObjectMatrices}=await import(pathToFileURL(C+'/public/animation-view.mjs'));
const {unpack,rows}=await import(pathToFileURL(C+'/mesh-glb.mjs'));
if(process.argv.length!==3)throw Error('Usage: node matrix-recovery.mjs RECOVERED_OUTPUT_DIRECTORY');
const dir=path.resolve(process.argv[2]),file=unpack(fs.readFileSync(path.join(dir,'archive-registration.glb')));
const animation=JSON.parse(fs.readFileSync(path.join(dir,'archive-animation-complete.json'))),data=JSON.parse(fs.readFileSync(path.join(dir,'archive-animation-sampled.json')));
const scene=new T.Group(),objects=[],bounds=new T.Box3();
for(const [i,n] of file.doc.nodes.entries()){
 const o=new T.Group();o.name=n.name;o.userData={modelingObject:i,modelingLabel:n.name};o.matrixAutoUpdate=false;
 if(n.matrix)o.matrix.fromArray(n.matrix);else{o.matrix.compose(new T.Vector3(...(n.translation??[0,0,0])),new T.Quaternion(...(n.rotation??[0,0,0,1])),new T.Vector3(...(n.scale??[1,1,1])));}
 scene.add(o);objects.push(o);
 for(const p of file.doc.meshes[n.mesh].primitives)for(const v of rows(file,p.attributes.POSITION,'VEC3'))bounds.expandByPoint(new T.Vector3(...v).applyMatrix4(o.matrix));
}
scene.updateMatrixWorld(true);
const poses=data.frames.map(f=>f.pose),out=[];
for(const track of animation.tracks.filter(t=>t.kind==='object')){
 const nodes=file.doc.nodes.map((n,id)=>({n,id})).filter(({n})=>n.name===track.target);
 if(nodes.length!==1)throw Error('ambiguous native track target '+track.target);
 const id=nodes[0].id,node=objects[id],samples=sampleObjectMatrices(scene,node,bounds,poses);
 if(samples.length!==data.frames.length)throw Error('sample count');
 out.push({id,target:track.target,restWorldMatrix:node.matrixWorld.toArray(),samples});
}
fs.writeFileSync(path.join(dir,'archive-official-matrix-samples.json'),JSON.stringify({officialSource:'fefa56c33d593cef0d112ed7af4baac38e156b97',matrixFunction:'public/animation-view.mjs sampleObjectMatrices',frameCount:poses.length,frameNumbers:data.frames.map(f=>f.frame),objects:out,bounds:[bounds.min.toArray(),bounds.max.toArray()]},null,2));
console.log('official renderer matrix samples renewed solely from archive',poses.length,out.length);
