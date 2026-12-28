import test from 'node:test';import assert from 'node:assert/strict';
import {projectedAnchorGrid,verifiedProjectedGridAnchor,verifiedExactPixelAnchor} from '../scripts/arachne_anchor_grid.mjs';
test('5x5 pixel centers deterministic, duplicate-free, safety bounds',()=>{
 const grid=projectedAnchorGrid([100,200,400,500],1280,720);
 assert.equal(grid.length,25);assert.deepEqual(grid[0],[250.5,350.5]);
 assert.equal(new Set(grid.map(String)).size,25);
 assert(grid.every(([x,y])=>x%1===.5&&y%1===.5&&x>=100&&x<=400&&y>=200&&y<=500));
 assert.deepEqual(projectedAnchorGrid([-1,200,400,500],1280,720),[]);
 assert.deepEqual(projectedAnchorGrid([20,0,100,79],1280,720),[]);
 assert.equal(projectedAnchorGrid([100,200,100.1,200.1],1280,720).length,1);
});
test('oblique trim extends the edge grid without changing its first candidates',()=>{
 const rect=[806.70,405.12,863.72,504.68]; // N19 cabinet trim at step 250
 const fine=projectedAnchorGrid(rect,1280,720,true);
 const index=fine.findIndex(([x,y])=>x===822.5&&y===433.5);
 assert(index>=250&&index<250+2*63);
 assert.deepEqual(fine.slice(0,25),projectedAnchorGrid(rect,1280,720));
 assert.equal(new Set(fine.map(String)).size,fine.length);
});
function fixture(behavior){
 const target={material:{opacity:1,transparent:false}},blocker={material:{opacity:1,transparent:false}};
 const camera={},meshes=[blocker,target],calls=[];
 class Vector2{constructor(x,y){this.x=x;this.y=y;}}
 const point=(x,y,z=0)=>({clone(){return this;},project(){return{x,y,z};}});
 class Raycaster{
  setFromCamera(v,c){assert.equal(c,camera);this.v=v;}
  intersectObjects(m,rec){assert.equal(m,meshes);assert.equal(rec,false);calls.push(this.v);
   return behavior({target,blocker,point,v:this.v,i:calls.length});
  }
 }
 const THREE={Vector2,Raycaster},o={camera,meshes};
 const run=(includeEdges=false)=>verifiedProjectedGridAnchor(THREE,o,[target],[100,200,400,500],1280,720,includeEdges);
 return{run,target,calls,runExact:(legacy,readAlpha)=>verifiedExactPixelAnchor(THREE,o,[target],[100,200,400,500],1280,720,legacy,readAlpha)};
}
test('fallback recovers only when actual nearest ray hits opaque target',()=>{
 const f=fixture(({target,blocker,point,v,i})=>i===1?[{object:blocker},{object:target}]:[{object:target,point:point(v.x,v.y)}]);
 assert.deepEqual(f.run(),projectedAnchorGrid([100,200,400,500],1280,720)[1]);assert.equal(f.calls.length,2);
});
test('side view extends the original grid only for exposed edge pixels',()=>{
 const rect=[100,200,400,500],coarse=projectedAnchorGrid(rect,1280,720);
 const fine=projectedAnchorGrid(rect,1280,720,true);
 assert.deepEqual(fine.slice(0,25),coarse);
 assert(fine.length>250&&fine.length<=250+2*63);
 assert.equal(new Set(fine.map(String)).size,fine.length);
 const edge=([x])=>x<110;
 const exposed=({target,blocker,point,v})=>edge([(v.x+1)*640])?[{object:target,point:point(v.x,v.y)}]:[{object:blocker}];
 assert.equal(fixture(exposed).run(),null);
 const f=fixture(exposed);
 assert.deepEqual(f.run(true),fine.find(edge));
 assert(f.calls.length>25);
 const blocked=fixture(({target,blocker})=>[{object:blocker},{object:target}]);
 assert.equal(blocked.run(true),null);
 assert.equal(blocked.calls.length,fine.length);
 assert.deepEqual(projectedAnchorGrid([20,0,100,79],1280,720,true),[]);
 assert.equal(projectedAnchorGrid([100,200,100.1,200.1],1280,720,true).length,1);
});
test('occluded, transparent, clipping, stale projected pixel all fail closed',()=>{
 for(const behavior of [
  ({target,blocker})=>[{object:blocker},{object:target}],
  ({target,point,v})=>{target.material.transparent=true;return[{object:target,point:point(v.x,v.y)}];},
  ({target,point,v})=>[{object:target,point:point(v.x,v.y,2)}],
  ({target,point,v})=>[{object:target,point:point(v.x+.1,v.y)}],
  ()=>[]
 ]){
  const f=fixture(behavior);assert.equal(f.run(),null);assert.equal(f.calls.length,25);
 }
});

test('exact legacy seed is quantized and opaque fallback searches remaining candidates once',async()=>{
 const rect=[100,200,400,500],legacy=[233.12,344.96],grid=projectedAnchorGrid(rect,1280,720,true);
 const f=fixture(({target,blocker,point,v,i})=>i===1?[{object:blocker,distance:1}]:[{object:target,distance:1,point:point(v.x,v.y)}]);
 let calls=0;
 const result=await f.runExact(legacy,points=>{calls++;assert.deepEqual(points[0],[233.5,344.5]);return points.map((_,i)=>i===1?249:255);});
 assert.deepEqual(result,{anchor:grid[1],alpha:255});assert.equal(calls,1);assert.equal(f.calls.length,2);
 const good=fixture(({target,point,v})=>[{object:target,distance:1,point:point(v.x,v.y)}]);
 assert.deepEqual(await good.runExact(legacy,points=>points.map(()=>250)),{anchor:[233.5,344.5],alpha:250});
 assert.equal(good.calls.length,1);
});

test('exact native pixel refuses nonopaque, ambiguous, clipped and alpha-only targets',async()=>{
 const legacy=[233.12,344.96];
 const behaviors=[
  ({target,blocker})=>[{object:blocker,distance:1},{object:target,distance:2}],
  ({target,blocker,point,v})=>[{object:target,distance:1,point:point(v.x,v.y)},{object:blocker,distance:1+1e-8}],
  ({target,point,v})=>[{object:target,distance:1,point:point(v.x,v.y,2)}],
  ({target,point,v})=>[{object:target,distance:1,point:point(v.x+.1,v.y)}],
  ...[{opacity:.998},{transparent:true},{transmission:.1},{alphaTest:.01},{opacity:undefined}].map(mat=>
    ({target,point,v})=>{Object.assign(target.material,mat);return [{object:target,distance:1,point:point(v.x,v.y)}];})
 ];
 for(const behavior of behaviors)assert.equal(await fixture(behavior).runExact(legacy,points=>points.map(()=>255)),null);
 const absent=fixture(()=>{throw Error('alpha must be checked before ray');});
 assert.equal(await absent.runExact(legacy,points=>points.map(()=>249)),null);
 await assert.rejects(absent.runExact(legacy,()=>[]),/Invalid exact native alpha response/);
});

test('shared first hit retains archived ambiguity behavior and rejects ambiguity on exact proof',async()=>{
 const tie=fixture(({target,blocker,point,v})=>[{object:target,distance:1,point:point(v.x,v.y)},{object:blocker,distance:1+1e-8}]);
 assert(tie.run());
 assert.equal(await tie.runExact([200.5,300.5],p=>p.map(()=>255)),null);
 const same=fixture(({target,point,v})=>[{object:target,distance:1,point:point(v.x,v.y)},{object:target,distance:1,point:point(v.x,v.y)}]);
 assert.deepEqual(await same.runExact([200.5,300.5],p=>p.map(()=>255)),{anchor:[200.5,300.5],alpha:255});
});
