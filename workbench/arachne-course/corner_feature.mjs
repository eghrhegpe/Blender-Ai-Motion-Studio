/** Geometric evidence from this replay, not a historical GUI or author receipt.
 * Strict bounded pilot: one selected corner in one flat, indexed polygon.
 * Unsupported geometry keeps its ordinary replay and receives no detail claim.
 */
import {createHash} from 'node:crypto';
const sha=b=>createHash('sha256').update(b).digest('hex');
const require=(v,e)=>{if(!v)throw Error(e)};
const key=p=>p.join(',');
const edgeKey=(a,b)=>a<b?a+':'+b:b+':'+a;
const pointEdge=(a,b)=>JSON.stringify([key(a),key(b)].sort());
const sub=(a,b)=>a.map((x,i)=>x-b[i]),add=(a,b)=>a.map((x,i)=>x+b[i]),scale=(a,n)=>a.map(x=>x*n),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const distance=(a,b)=>Math.hypot(...sub(a,b));
const unit=a=>scale(a,1/Math.hypot(...a));
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const vec=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
function geometry(bytes,nodeId,primitiveId){
 require(Buffer.isBuffer(bytes)&&bytes.length>=28&&bytes.toString('ascii',0,4)==='glTF'&&bytes.readUInt32LE(4)===2&&bytes.readUInt32LE(8)===bytes.length,'invalid-glb');
 const n=bytes.readUInt32LE(12);require(20+n+8<=bytes.length&&bytes.readUInt32LE(16)===0x4e4f534a,'invalid-glb-json');
 const d=JSON.parse(bytes.toString('utf8',20,20+n)),size=bytes.readUInt32LE(20+n),bin=bytes.subarray(28+n);
 require(bytes.readUInt32LE(24+n)===0x004e4942&&bin.length===size,'invalid-glb-bin');
 const nd=d.nodes?.[nodeId],roots=d.scenes?.[d.scene??0]?.nodes;
 require(nd&&Array.isArray(roots)&&roots.includes(nodeId)&&!nd.children?.length&&nd.skin===undefined,'not-flat-root');
 const primitives=d.meshes?.[nd.mesh]?.primitives;require(primitives?.length===1&&primitiveId===0,'not-single-primitive');
 const p=primitives[primitiveId];require((p.mode??4)===4&&!p.targets&&Number.isInteger(p.indices),'not-indexed-triangles');
 let m=nd.matrix;
 if(m===undefined){
   require(nd.rotation===undefined&&nd.scale===undefined&&(nd.translation===undefined||vec(nd.translation)),'nonrigid-root');
   const t=nd.translation??[0,0,0];m=[1,0,0,0,0,1,0,0,0,0,1,0,...t,1];
 } else require(nd.rotation===undefined&&nd.scale===undefined&&nd.translation===undefined,'mixed-root-transform');
 require(Array.isArray(m)&&m.length===16&&m.every(Number.isFinite)&&[3,7,11].every(i=>Math.abs(m[i])<1e-9)&&Math.abs(m[15]-1)<1e-9,'invalid-root-transform');
 const axes=[m.slice(0,3),m.slice(4,7),m.slice(8,11)];
 require(axes.every(a=>Math.abs(dot(a,a)-1)<1e-8)&&Math.abs(dot(axes[0],axes[1]))<1e-8&&Math.abs(dot(axes[0],axes[2]))<1e-8&&Math.abs(dot(axes[1],axes[2]))<1e-8&&Math.abs(dot(axes[0],cross(axes[1],axes[2]))-1)<1e-8,'nonrigid-root-transform');
 const world=q=>[0,1,2].map(k=>m[k]*q[0]+m[4+k]*q[1]+m[8+k]*q[2]+m[12+k]);
 function read(i,position){
   const a=d.accessors?.[i],v=d.bufferViews?.[a?.bufferView],kind=position?'VEC3':'SCALAR';require(a&&v&&!a.sparse&&!a.normalized&&(v.buffer??0)===0&&a.type===kind,'unsupported-accessor');
   const type=a.componentType,method={5126:'readFloatLE',5125:'readUInt32LE',5123:'readUInt16LE',5121:'readUInt8'}[type],width={5126:4,5125:4,5123:2,5121:1}[type];
   require(method&&(position?type===5126:type!==5126)&&Number.isInteger(a.count)&&a.count>0&&a.count<300000,'unsupported-accessor-component');
   const k=position?3:1,off=(v.byteOffset??0)+(a.byteOffset??0),stride=v.byteStride??width*k;
   require(Number.isInteger(off)&&off>=0&&Number.isInteger(stride)&&stride>=width*k&&off+(a.count-1)*stride+width*k<=bin.length&&off+(a.count-1)*stride+width*k<=(v.byteOffset??0)+v.byteLength,'invalid-accessor-span');
   const rows=Array.from({length:a.count},(_,j)=>Array.from({length:k},(_,l)=>bin[method](off+j*stride+l*width)));
   require(rows.flat().every(Number.isFinite),'nonfinite-accessor');return position?rows:rows.flat();
 }
 const positions=read(p.attributes.POSITION,true),indices=read(p.indices,false),groups=p.extras?.arachneFaceGroups,vg=d.accessors[p.attributes.POSITION].extras?.arachneVertexGroups;
 require(indices.length%3===0&&indices.every(i=>i>=0&&i<positions.length)&&Array.isArray(groups)&&groups.length===indices.length/3&&new Set(groups).size===1,'not-single-authored-polygon');
 require(Array.isArray(vg)&&vg.length===positions.length&&new Set(vg).size===positions.length&&new Set(positions.map(key)).size===positions.length,'split-or-ambiguous-vertices');
 const edges=new Map(),triangles=new Set();
 for(let i=0;i<indices.length;i+=3){
   const r=indices.slice(i,i+3),k=r.slice().sort((a,b)=>a-b).join(':');
   require(new Set(r).size===3&&!triangles.has(k),'invalid-or-duplicate-triangle');triangles.add(k);
   for(const [a,b] of [[r[0],r[1]],[r[1],r[2]],[r[2],r[0]]]){
     const k=edgeKey(a,b),entry=edges.get(k)??{a,b,n:0};entry.n++;require(entry.n<=2,'nonmanifold-edge');edges.set(k,entry);
   }
 }
 const boundary=[...edges.values()].filter(e=>e.n===1).map(e=>[e.a,e.b]);
 const adj=new Map();for(const [a,b] of boundary){for(const [i,j] of [[a,b],[b,a]]){if(!adj.has(i))adj.set(i,new Set());adj.get(i).add(j);}}
 require(adj.size===positions.length&&[...adj.values()].every(v=>v.size===2)&&indices.length/3===positions.length-2,'not-simple-polygon-boundary');
 const seen=new Set(),queue=[0];while(queue.length){const i=queue.pop();if(seen.has(i))continue;seen.add(i);queue.push(...adj.get(i));}
 require(seen.size===positions.length,'disconnected-boundary');
 return {positions,world,m,boundary,adj};
}
export function deriveCornerFeature(before,after,op,selection){
 const provenance={basis:'exact native replay selection and independently checked GLB boundary; not historical input',node:op?.node,primitive:op?.primitive??0,beforeSha256:sha(before),afterSha256:sha(after)};
 try{
  const node=op.node,primitive=op.primitive??0;
  require(op.type==='vertexBevel'&&Number.isInteger(node)&&Number.isInteger(primitive)&&Array.isArray(op.vertices)&&op.vertices.length===1,'not-single-selected-corner');
  const widthMm=op.mm,segmentCount=op.roundCorners===true?(op.segments??1):1;
  require(Number.isFinite(widthMm)&&widthMm>0&&Number.isInteger(segmentCount)&&segmentCount>=1&&segmentCount<=32,'invalid-bevel-width-or-segments');
  const a=geometry(before,node,primitive),b=geometry(after,node,primitive);
  require(a.m.every((x,i)=>x===b.m[i]),'changed-root-transform');
  const sourceVertexRow=op.vertices[0],source=a.positions[sourceVertexRow];
  require(Number.isInteger(sourceVertexRow)&&source,'invalid-source-row');
  require(selection?.node===node&&selection.primitive===primitive&&Array.isArray(selection.vertices)&&selection.vertices.length===segmentCount+1&&new Set(selection.vertices).size===selection.vertices.length&&selection.vertices.every(i=>Number.isInteger(i)&&i>=0&&i<b.positions.length),'invalid-native-replay-selection');
  const oldKeys=new Set(a.positions.map(key)),newKeys=new Set(b.positions.map(key)),lost=a.positions.filter(p=>!newKeys.has(key(p))),added=b.positions.filter(p=>!oldKeys.has(key(p)));
  require(lost.length===1&&key(lost[0])===key(source)&&added.length===segmentCount+1&&selection.vertices.every(i=>!oldKeys.has(key(b.positions[i]))),'selection-does-not-match-geometry-diff');
  const selected=new Set(selection.vertices),arcEdges=b.boundary.filter(([x,y])=>selected.has(x)&&selected.has(y));
  require(arcEdges.length===segmentCount,'not-exact-segment-count');
  const degree=new Map(selection.vertices.map(i=>[i,0])),arcAdj=new Map(selection.vertices.map(i=>[i,[]]));
  for(const [x,y] of arcEdges){degree.set(x,degree.get(x)+1);degree.set(y,degree.get(y)+1);arcAdj.get(x).push(y);arcAdj.get(y).push(x);}
  const ends=[...degree].filter(([,d])=>d===1).map(([i])=>i);
  require(ends.length===2&&[...degree.values()].every(d=>d===1||d===2),'not-open-arc-chain');
  const ordered=[ends[0]];while(ordered.length<=selection.vertices.length){const prev=ordered.at(-2),next=arcAdj.get(ordered.at(-1)).find(x=>x!==prev);if(next===undefined)break;require(!ordered.includes(next),'cyclic-arc');ordered.push(next);}
  require(ordered.length===selection.vertices.length&&ordered.at(-1)===ends[1],'disconnected-arc');
  const oldEdges=new Set(a.boundary.map(([i,j])=>pointEdge(a.positions[i],a.positions[j]))),postEdges=new Set(b.boundary.map(([i,j])=>pointEdge(b.positions[i],b.positions[j])));
  require(a.boundary.filter(e=>!e.includes(sourceVertexRow)).every(([i,j])=>postEdges.has(pointEdge(a.positions[i],a.positions[j])))&&[...oldEdges].filter(k=>!postEdges.has(k)).length===2&&[...postEdges].filter(k=>!oldEdges.has(k)).length===segmentCount+2,'non-corner-boundary-changed');
  const neighborRows=[...a.adj.get(sourceVertexRow)],dirs=neighborRows.map(i=>unit(sub(a.positions[i],source)));
  require(Math.abs(dot(...dirs))<1e-6,'not-right-angle-corner');
  const normal=unit(cross(...dirs)),width=widthMm/1000,tol=Math.max(1e-8,width*1e-5);
  require([...a.positions,...b.positions].every(p=>Math.abs(dot(sub(p,source),normal))<tol),'nonplanar-corner');
  const widths=ends.map(i=>distance(source,b.positions[i])),off=ends.map(i=>sub(b.positions[i],source));
  require(widths.every(w=>Math.abs(w-width)<tol)&&((distance(off[0],scale(dirs[0],width))<tol&&distance(off[1],scale(dirs[1],width))<tol)||(distance(off[1],scale(dirs[0],width))<tol&&distance(off[0],scale(dirs[1],width))<tol)),'trim-width-or-neighbor-mismatch');
  const center=add(source,scale(add(...dirs),width)),radiusErrors=ordered.map(i=>Math.abs(distance(center,b.positions[i])-width));
  require(radiusErrors.every(e=>e<tol),'not-verified-round-profile');
  const generatedWorld=ordered.map(i=>b.world(b.positions[i])),arcWorldEdges=generatedWorld.slice(1).map((p,i)=>[generatedWorld[i],p]);
  const worldBounds=[0,1].map(j=>[0,1,2].map(k=>Math[j?'max':'min'](...generatedWorld.map(p=>p[k]))));
  return {...provenance,status:'verified',sourceVertexRow,sourceWorld:a.world(source),generatedRows:ordered,generatedWorld,arcEdges:ordered.slice(1).map((x,i)=>[ordered[i],x]),arcWorldEdges,worldBounds,segmentCount,widthMm,trimWidthsMm:widths.map(w=>w*1000),maxRadiusErrorMm:Math.max(...radiusErrors)*1000,retainedVertices:a.positions.length-1,retainedBoundaryEdges:a.boundary.length-2};
 }catch(e){return {...provenance,status:'unsupported',reason:e.message};}
}
