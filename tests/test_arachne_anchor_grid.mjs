import test from 'node:test';import assert from 'node:assert/strict';
import {projectedAnchorGrid,verifiedProjectedGridAnchor} from '../scripts/arachne_anchor_grid.mjs';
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
 return{run,target,calls};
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
