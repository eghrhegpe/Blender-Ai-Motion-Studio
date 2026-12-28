/** Alternate locator search: each bounded pixel center is re-raycast against
 * the COMPLETE native visible prefix; no occluder or material changes. */
export function projectedAnchorGrid(rect,width,height,includeEdges=false){
 if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isFinite)||!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1)return [];
 const [l,t,r,b]=rect;if(l<0||t<0||r>width||b>height||l>=r||t>=b)return [];
 const offsets=Array.from({length:5},(_,i)=>(i+1)/6),pairs=[];
 for(const x of offsets)for(const y of offsets)pairs.push([x,y]);
 const centerFirst=(a,b)=>(a[0]-.5)**2+(a[1]-.5)**2-(b[0]-.5)**2-(b[1]-.5)**2;
 pairs.sort(centerFirst);
 if(includeEdges){
  // On thin book covers the only exposed strip can lie entirely outside
  // the central 5x5 grid. Keep that search first, then extend to 1% insets.
  const fine=Array.from({length:15},(_,i)=>.01+i*.07);
  pairs.push(...fine.flatMap(x=>fine.map(y=>[x,y])).sort(centerFirst));
  // A narrow oblique trim can pass between every grid sample. Keep the
  // existing hits first, then follow both diagonals of its projected box.
  const diagonal=Array.from({length:63},(_,i)=>(i+1)/64);
  pairs.push(...diagonal.flatMap(x=>[[x,x],[x,1-x]]).sort(centerFirst));
 }
 const seen=new Set(),out=[];
 for(const [u,v] of pairs){
  const x=Math.floor(l+(r-l)*u)+.5,y=Math.floor(t+(b-t)*v)+.5,k=x+','+y;
  if(x<0||x>=width||y<height*80/720||y>height*666/720||seen.has(k))continue;
  seen.add(k);out.push([x,y]);
 }
 return out;
}
export function verifiedProjectedGridAnchor(THREE,o,targets,rect,width,height,includeEdges=false){
 const wanted=new Set(targets),ray=new THREE.Raycaster();
 for(const [x,y] of projectedAnchorGrid(rect,width,height,includeEdges)){
  ray.setFromCamera(new THREE.Vector2(2*x/width-1,1-2*y/height),o.camera);
  const hit=ray.intersectObjects(o.meshes,false)[0];
  if(!hit||!wanted.has(hit.object))continue;
  const mat=Array.isArray(hit.object.material)?hit.object.material[hit.face?.materialIndex||0]:hit.object.material;
  if(!mat||mat.transparent||mat.transmission>0||mat.opacity<.999||mat.alphaTest>0)continue;
  const pt=hit.point.clone().project(o.camera);
  if(![pt.x,pt.y,pt.z].every(Number.isFinite)||pt.z<-1||pt.z>1||
    Math.abs((pt.x+1)*width/2-x)>1e-5||Math.abs((1-pt.y)*height/2-y)>1e-5)continue;
  return [x,y];
 }
 return null;
}
