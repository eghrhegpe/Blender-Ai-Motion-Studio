import fs from 'node:fs';
import crypto from 'node:crypto';
import * as T from './submission/vendor/three.module.js';
import { Ctx } from './submission/src/core/context.js';
import { buildStarGlobe, PERIOD } from './submission/src/scene/starglobe.js';
const sha=(b)=>crypto.createHash('sha256').update(b).digest('hex');
const manifest=JSON.parse(fs.readFileSync('source-manifest.json'));
for(const [path, v] of Object.entries(manifest.files)) {
 if(sha(fs.readFileSync('submission/'+path))!==v.sha256) throw Error('bad source '+path);
}
const scene=new T.Scene(),fx=new T.Scene();
const ctx=Object.assign(Object.create(Ctx.prototype),{scene,fx,groups:new Map(),anim:[],refs:{},pipe:{fxU:{},reflectors:[]}});
const actualDyn=[];
const dyn=ctx.dyn;
ctx.dyn=function(...args){const mesh=dyn.apply(this,args);actualDyn.push(mesh);return mesh;};
buildStarGlobe(ctx);
ctx.flush();
const [r1,r2,r3,r4,...sats]=actualDyn;
const rings=[r1,r2,r3,r4];
if(rings.length!==4||sats.length!==5||rings.some(r=>r.parent!==r1.parent)) throw Error('unexpected source topology');
const geometryDigest=()=>rings.map(r=>sha(Buffer.concat([Buffer.from(r.geometry.attributes.position.array.buffer),Buffer.from(r.geometry.index.array.buffer)])));
const before=geometryDigest();
const tGrid=Array.from({length:131},(_,i)=>i);
const cases=[];
for(const offset of [21,30,39]) {
 let records=[];
 for(const t of tGrid){
  const env={alignOffset:offset,shade:()=>0.5}; // fixed CPU-only environmental condition, no render claim
  for(const anim of ctx.anim)anim(t,env);
  const normals=rings.map(r=>new T.Vector3(0,1,0).applyQuaternion(r.quaternion));
  const coplanar=normals.every(n=>Math.abs(n.y)>1-1e-10);
  records.push({t,normal:normals.map(n=>n.toArray()),ringQuaternions:rings.map(r=>r.quaternion.toArray()),satellite0:sats[0].position.toArray(),coplanar,phase:ctx.refs.globe.d});
 }
 const aligns=records.filter(r=>r.coplanar).map(r=>r.t);
 const wanted=tGrid.filter(t=>(t-offset)%PERIOD===0);
 if(JSON.stringify(aligns)!==JSON.stringify(wanted))throw Error('unexpected align periods');
 cases.push({offset,aligns,records});
}
const after=geometryDigest();
if(JSON.stringify(before)!==JSON.stringify(after))throw Error('geometry changed during animation');
const base=cases[0], variant=cases[1];
for(const t of [21,30,69,78])if(JSON.stringify(base.records[t].satellite0)!==JSON.stringify(variant.records[t].satellite0))throw Error('offset changed independent satellite orbit');
for(const row of [base.records[21],base.records[69]])if(!row.coplanar)throw Error('original failure');
const move=new T.Vector3(...base.records[21].satellite0).distanceTo(new T.Vector3(...base.records[69].satellite0));
console.log(JSON.stringify({upstream:manifest.sourceCommit,source:manifest.files['src/scene/starglobe.js'],period:PERIOD,sourceLines:[9,32,33,49,50,51,52],input:{shade:0.5},geometryStable:true,geometrySha256:before,ringMeshes:rings.map(r=>({triangles:r.geometry.index.count/3,vertices:r.geometry.attributes.position.count})),satellite21to69Distance:move,cases},null,2));
