import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyOpenBoundaryExtrude} from '../scripts/bams_open_boundary_extrude.mjs';

function cage(vertices,faces,selected,origins){
 const edges=[],edgeRows=new Map();
 const edge=(u,v)=>[u,v].sort((a,b)=>a-b).join(':');
 for(const f of faces)for(let i=0;i<f.length;i++){
  const u=f[i],v=f[(i+1)%f.length],k=edge(u,v);
  if(!edgeRows.has(k)){edgeRows.set(k,edges.length);edges.push([u,v]);}
 }
 const vset=new Set(selected),selEdges=edges.map(([u,v],i)=>vset.has(u)&&vset.has(v)?i:-1).filter(i=>i>=0);
 const triangles=faces.flatMap(f=>Array.from({length:f.length-2},(_,i)=>[f[0],f[i+1],f[i+2]]).flat());
 const out={mode:'EDGE',v:vertices,e:edges,f:faces,sel:[selected,selEdges,[]],triangles};
 if(origins)out.origins=origins;
 return out;
}
function fixture(){
 const v=[[0,0,0],[.1,0,0],[.1,.1,0],[0,.1,0]],delta=[0,0,-.045],va=v.concat(v.map(([x,y,z])=>[x,y,z+delta[2]]));
 const f=[[0,1,2,3]],fa=f.concat(f[0].map((u,i)=>{const w=f[0][(i+1)%4];return [w,u,u+4,w+4];}));
 const before=cage(v,f,[0,1,2,3]),after=cage(va,fa,[4,5,6,7],v.concat(v));delete before.triangles;
 const world=t=>t.f.flatMap(f=>Array.from({length:f.length-2},(_,i)=>[t.v[f[0]],t.v[f[i+1]],t.v[f[i+2]]]).flat());
 return {before,after,delta,beforeWorld:world(before),afterWorld:world(after)};
}
test('valid open boundary extrusion, actual evaluated before triangles need no stored correspondence',()=>{
 const input=fixture(),p=verifyOpenBoundaryExtrude(input);
 assert.equal(p.ringVertices,4);assert.equal(p.generatedQuads,4);assert.equal(p.beforeTriangles,2);assert.equal(p.afterTriangles,10);assert.ok(p.maxTranslationError<1e-12);
});
test('retained vertices may be independently renumbered: no reliance on edge/vertex IDs',()=>{
 const input=fixture(),a=input.after,order=[7,3,5,1,6,2,4,0],lookup=i=>order.indexOf(i);
 input.after=cage(order.map(i=>a.v[i]),a.f.map(f=>f.map(lookup)),a.sel[0].map(lookup),order.map(i=>a.origins[i]));
 assert.equal(verifyOpenBoundaryExtrude(input).ringVertices,4);
});
test('fake selection, changed retained geometry, extra face and incorrect delta all fail',()=>{
 const mutants=[
  x=>{x.after.sel[0][0]=0;},
  x=>{x.after.v[0][0]+=.0001;},
  x=>{x.after.f.push([0,1,4]);},
  x=>{x.delta[2]=-.04;},
  x=>{x.afterWorld[0]=[.01,0,0];},
  x=>{x.after.origins[7]=[0,0,0];},
  x=>{x.before.sel[2]=[0];},
  x=>{x.afterWorld.splice(0,3,...x.afterWorld.slice(3,6));},
  x=>{x.afterWorld=[x.afterWorld[1],x.afterWorld[0],...x.afterWorld.slice(2)];},
 ];
 for(const mutate of mutants){const x=fixture();mutate(x);assert.throws(()=>verifyOpenBoundaryExtrude(x),/open boundary extrusion/);}
});
