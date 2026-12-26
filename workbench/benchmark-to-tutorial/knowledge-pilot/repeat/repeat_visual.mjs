// Teaching views of captured geometry, not source shader emulation.
import * as T from '/vendor/three.module.js';
import {renderTrace} from '/render_trace.mjs';
const V=(...p)=>new T.Vector3(...p);
function fail(x,msg){if(!x)throw Error(msg)}
function ranges(before,after){
 const previous=new Map(before.batches.map(b=>[b.id,b]));
 const known=new Set(before.objects.map(o=>o.id));
 return [
  ...after.batches.filter(b=>b.visible&&b.indices>(previous.get(b.id)?.indices??0)).map(b=>({id:b.id,name:b.name,from:previous.get(b.id)?.indices??0,to:b.indices,minVertex:previous.get(b.id)?.vertices??0,maxVertex:b.vertices})),
  ...after.objects.filter(o=>o.zone==='scene'&&o.visible&&!o.castOnly&&!known.has(o.id)).map(o=>{
    fail(['indexed','non-indexed'].includes(o.kind),'not direct CPU geometry: '+o.kind);
    const from=o.drawRange.start,to=Math.min(o.indices,from+(o.drawRange.count??o.indices));
    return {id:o.id,name:null,from,to,minVertex:0,maxVertex:o.vertices,direct:true};
  })
 ];
}
function realize(r,scene,byId){
 const original=r.direct?byId.get(r.id):scene.children.find(x=>x.isMesh&&x.name===r.name);
 fail(original?.isMesh,'missing captured mesh '+r.id);
 const g=original.geometry,idx=g.index?.array,xyz=g.attributes.position,color=g.attributes.color, map=new Map(),ix=[],pv=[],rgba=[];
 fail(r.from%3===0&&r.to%3===0,'partial triangle range');
 for(let i=r.from;i<r.to;i++){
   const j=idx?idx[i]:i;
   fail(Number.isInteger(j)&&j>=r.minVertex&&j<r.maxVertex,'iteration not an independent component; refusing subset');
   if(!map.has(j)){
    const p=V(xyz.getX(j),xyz.getY(j),xyz.getZ(j)).applyMatrix4(original.matrixWorld);
    fail(p.toArray().every(Number.isFinite),'invalid coordinates');
    map.set(j,map.size);pv.push(...p.toArray());
    if(color)rgba.push(color.getX(j),color.getY(j),color.getZ(j));
   }
   ix.push(map.get(j));
 }
 const b=new T.BufferGeometry();b.setIndex(ix); b.setAttribute('position',new T.Float32BufferAttribute(pv,3));if(color)b.setAttribute('color',new T.Float32BufferAttribute(rgba,3));b.computeVertexNormals();
 const mesh=new T.Mesh(b,new T.MeshStandardMaterial({color:color?0xffffff:0xa5c8db,vertexColors:!!color,side:T.DoubleSide,roughness:.8}));
 const bounds=new T.Box3().setFromArray(pv);
 const extent=bounds.getSize(V()).toArray();
 fail(ix.length===r.to-r.from,'triangle evidence mismatch');
 const posDigest=globalThis.__hashArray(new Float64Array(pv));
 return {mesh,bounds,extent,triangles:ix.length/3,posDigest};
}
const sourceParams=(t,it)=>{
 const all=[];
 for(let i=it;i;i=i.parent===null?null:t.iterations[i.parent]){
   const meta=t.loops[i.loop];
   all.unshift(...meta.vars.map((key,j)=>[key,i.values[j]]));
 }
 return Object.fromEntries(all);
};
export function repeatVisual(runtime,t,plan){
 fail(t.prefix.ok,'trace prefix check did not pass');
 const W=850,H=535,renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
 renderer.setSize(W,H);renderer.setClearColor(0x121d2c);
 const byId=new Map();runtime.scene.traverse(o=>{const id=runtime.ids.get(o);if(id)byId.set(id,o)});
 const sizes=num=>num.map(n=>Math.round(n*1e6)/1e6);
 const records=[];
 function snap(meshParts,annotate=false){
   const scene=new T.Scene(), bounds=new T.Box3();
   for(const part of meshParts){scene.add(part.mesh);bounds.union(part.bounds);}
   fail(!bounds.isEmpty(),'missing geometry for teaching view');
   const center=bounds.getCenter(V()),ext=bounds.getSize(V()),dist=Math.max(ext.length()*2,1);
   const camera=new T.OrthographicCamera(-1,1,1,-1,.001,dist*4);
   camera.position.copy(center).addScaledVector(V(1,.75,1.28).normalize(),dist);
   camera.lookAt(center);camera.updateMatrixWorld(true);
   const [a,b]=[bounds.min,bounds.max];let hx=0,hy=0;
   for(const x of [a.x,b.x])for(const y of [a.y,b.y])for(const z of [a.z,b.z]){
     const p=V(x,y,z).applyMatrix4(camera.matrixWorldInverse);
     hx=Math.max(hx,Math.abs(p.x));hy=Math.max(hy,Math.abs(p.y));
   }
   const fit=Math.max(hy,hx*H/W)*1.20;
   camera.top=fit;camera.bottom=-fit;camera.left=-fit*W/H;camera.right=fit*W/H;camera.updateProjectionMatrix();
   scene.add(new T.HemisphereLight(0xfffaff,0x9389a3,1.6));
   const sun=new T.DirectionalLight(0xffe3bf,2.1);
   sun.position.copy(center).add(V(4,6,3).multiplyScalar(Math.max(1,ext.length()/5)));scene.add(sun);
   renderer.render(scene,camera);
   const triangles=meshParts.reduce((s,p)=>s+p.triangles,0);
   fail(renderer.info.render.triangles===triangles,'browser draw count != captured triangles');
   function project(p){const v=p.project(camera);return sizes([(v.x+1)*W/2,(1-v.y)*H/2]);}
   let dimensionLines=null;
   if(annotate){
     // Offset two endpoints from the actual bounding-box edges. The label
     // states world AABB dimensions, never a nominal source radius.
     const d=Math.max(ext.x,ext.y,ext.z)*.065;
     dimensionLines=[
      {axis:'X',size:ext.x,from:project(V(a.x,a.y-d,b.z+d)),to:project(V(b.x,a.y-d,b.z+d))},
      {axis:'Y',size:ext.y,from:project(V(b.x+d,a.y,a.z)),to:project(V(b.x+d,b.y,a.z))},
      {axis:'Z',size:ext.z,from:project(V(b.x+d,a.y-d,a.z)),to:project(V(b.x+d,a.y-d,b.z))}
     ];
   }
   return {data:renderer.domElement.toDataURL('image/jpeg',.91),triangles,size:sizes(ext.toArray()),dimensionLines};
 }
 for(const p of plan.plans){
  const items=[];
  for(const id of p.indices){
    const it=t.iterations[id],before=t.checkpoints[it.before],after=t.checkpoints[it.after];
    const diff=ranges(before,after), mesh=diff.map(x=>realize(x,runtime.scene,byId));
    if(mesh.length){
      const box=new T.Box3();for(const x of mesh)box.union(x.bounds);
      items.push({mesh,ranges:diff,id,nth:it.nth+1,params:sourceParams(t,it),operations:it.operations,
        size:sizes(box.getSize(V()).toArray()),center:sizes(box.getCenter(V()).toArray()),triangles:mesh.reduce((s,p)=>s+p.triangles,0),digests:mesh.map(m=>m.posDigest)});
    }
  }
  fail(items.length>1,'not a repeated geometric construction');
  const variants=new Map();
  for(const x of items){
    const maxAxis=x.size.indexOf(Math.max(...x.size));
    // Observed signature and dominant world envelope, not assumed isometry.
    const kind=JSON.stringify([x.operations,maxAxis]);
    if(!variants.has(kind))variants.set(kind,x);
  }
  const reps=[...variants.values()].slice(0,3).map(q=>({id:q.id,...snap(q.mesh,true)}));
  const chosen=items.flatMap(q=>q.mesh);
  const assembly=snap(chosen);
  records.push({title:p.title,site:p.site,loop:p.loop,events:p.indices.length,
     emitted:items.length,signatures:variants.size,reps,assembly,
     rows:items.map(({mesh,...r})=>r)});
  for(const x of chosen){x.mesh.geometry.dispose();x.mesh.material.dispose();}
 }
 renderer.dispose();
 const context=renderTrace({ctx:runtime.ctx,scene:runtime.scene,trace:t,objectsById:byId},{width:850,height:535,events:[t.final]});
 return {records,context:context.images[0],contextCamera:context.camera,style:context.style};
}
