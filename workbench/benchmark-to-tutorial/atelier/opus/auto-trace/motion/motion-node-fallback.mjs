// Headless actual Three.js scene/animation observation, no screenshot/render claims.
// Same Ctx construction and buildStarGlobe call as reviewed capture.js.
// Imported modules are from the trusted, fixed local submission. No network.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve(process.argv[2]),out=path.resolve(process.argv[3]);
const local=p=>pathToFileURL(path.join(root,p)).href;
const T=await import(local('vendor/three.module.js'));
const {Ctx}=await import(local('src/core/context.js'));
const {buildStarGlobe,PERIOD}=await import(local('src/scene/starglobe.js'));
const scene=new T.Scene();
const ctx=Object.assign(Object.create(Ctx.prototype),{
 scene,groups:new Map(),anim:[],refs:{},fx:new T.Scene(),pipe:{fxU:{}}
});
const meshes=()=>{const list=[];scene.traverse(o=>{if(o.isMesh)list.push(o);});return list;};
buildStarGlobe(ctx);
const dynamic=meshes();
ctx.flush();
const base=ctx.refs.inside;
const measurements=[];
const ringMeshes=dynamic.slice(0,4),orbMesh=dynamic[4],satelliteMeshes=dynamic.slice(5,10);
if(dynamic.length!==10||ringMeshes.some(m=>m.parent!==ringMeshes[0].parent)||ringMeshes[0].parent.parent!==orbMesh.parent||satelliteMeshes.some(m=>m.parent!==orbMesh.parent))throw Error('unexpected actual globe object identity');
function observeMotion(time,caseName){
 scene.updateMatrixWorld(true);
 const rings=ringMeshes.map((m,i)=>({id:i,vertexCount:m.geometry.attributes.position.count,indexCount:m.geometry.index.count,
  localQuaternion:m.quaternion.toArray(),worldQuaternion:m.getWorldQuaternion(new T.Quaternion()).toArray(),
  worldNormal:new T.Vector3(0,1,0).transformDirection(m.matrixWorld).toArray(),
  normalFromWorldQuaternion:new T.Vector3(0,1,0).applyQuaternion(m.getWorldQuaternion(new T.Quaternion())).toArray(),
  worldPosition:m.getWorldPosition(new T.Vector3()).toArray(),parentWorldQuaternion:m.parent.getWorldQuaternion(new T.Quaternion()).toArray(),
  matrixWorld:m.matrixWorld.toArray()}));
 const satellites=satelliteMeshes.map((m,i)=>({id:i,localPosition:m.position.toArray(),worldPosition:m.getWorldPosition(new T.Vector3()).toArray(),
   worldQuaternion:m.getWorldQuaternion(new T.Quaternion()).toArray(),vertexCount:m.geometry.attributes.position.count,
   indexCount:m.geometry.index.count,matrixWorld:m.matrixWorld.toArray()}));
 measurements.push({time,case:caseName,center:orbMesh.getWorldPosition(new T.Vector3()).toArray(),rings,satellites});
}
for(const time of [9,21,21+PERIOD]){
 for(const update of ctx.anim)update(time,{shade:()=>0});
 observeMotion(time,'actual');
}
for(const time of [9,21,21+PERIOD]){
 for(const update of ctx.anim)update(time,{shade:()=>0});
 for(const m of ringMeshes)m.quaternion.identity();
 observeMotion(time,'static-rings-negative');
}
for(const time of [9,21,21+PERIOD]){
 for(const update of ctx.anim)update(time,{shade:()=>0,alignOffset:22});
 observeMotion(time,'wrong-phase-negative');
}
const triangleInventory=(base.geometry.index.count+dynamic.reduce((n,m)=>n+m.geometry.index.count,0))/3;
await fs.writeFile(out,JSON.stringify({scope:'actual local original scene geometry and animation executed in Node/Three.js; no browser render or pixel claim',period:PERIOD,triangleInventory,objectCount:dynamic.length,measurements},null,2)+'\n',{flag:'wx'});
console.log('actual scene motion observed',measurements.length,'states; indexed geometry count',triangleInventory);
