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
 const run=()=>verifiedProjectedGridAnchor(THREE,o,[target],[100,200,400,500],1280,720);
 return{run,target,calls};
}
test('fallback recovers only when actual nearest ray hits opaque target',()=>{
 const f=fixture(({target,blocker,point,v,i})=>i===1?[{object:blocker},{object:target}]:[{object:target,point:point(v.x,v.y)}]);
 assert.deepEqual(f.run(),projectedAnchorGrid([100,200,400,500],1280,720)[1]);assert.equal(f.calls.length,2);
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
