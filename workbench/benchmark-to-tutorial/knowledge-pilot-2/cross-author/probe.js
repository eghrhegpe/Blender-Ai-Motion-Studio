/* Non-production instrumentation, attached from a local capture harness. */
globalThis.trailEvidence = (() => {
 const sha = async a => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', a)), x => x.toString(16).padStart(2,'0')).join('');
 const attr = async a => a ? {type:a.array.constructor.name,length:a.array.length,itemSize:a.itemSize,count:a.count,normalized:a.normalized,byteLength:a.array.byteLength,sha256:await sha(a.array)} : null;
 const effectiveVisible = o => {for(let q=o;q;q=q.parent) if (!q.visible) return false;return true;};
 const entries = g => {
  const all=[];g.scene.traverse(o=>{if(o.isInstancedMesh)all.push(o)});
  return all;
 };
 function opts(g){
  const gl=g.renderer.getContext(), d=gl.getExtension('WEBGL_debug_renderer_info');
  return {renderer:d&&gl.getParameter(d.UNMASKED_RENDERER_WEBGL),vendor:d&&gl.getParameter(d.UNMASKED_VENDOR_WEBGL),revision:THREE.REVISION,tier:g.tier,rendererSize:[gl.drawingBufferWidth,gl.drawingBufferHeight],errors:gl.getError(),ambienceOpened:g.ambience.ready};
 }
 async function snapshot(g){
  const all=entries(g), ids=new Map(all.map((o,i)=>[o,i])), geos=[], geoIds=new Map();
  for(const o of all){
   const mesh=o.geometry;
   if (!geoIds.has(mesh)){
    geoIds.set(mesh,geos.length);
    const attributes=Object.fromEntries(await Promise.all(Object.keys(mesh.attributes).sort().map(async k=>[k,await attr(mesh.attributes[k])])));
    geos.push({index:await attr(mesh.index),attributes,groups:mesh.groups,drawRange:[mesh.drawRange.start,Number.isFinite(mesh.drawRange.count)?mesh.drawRange.count:null],
      nominalTriangles:(mesh.index?.count??mesh.getAttribute('position').count)/3});
   }
  }
  const mat=new THREE.Matrix4(),col=new THREE.Color(),p=new THREE.Vector3(),q=new THREE.Quaternion(),s=new THREE.Vector3();
  const records=await Promise.all(all.map(async (o,id)=>{
    const example=o.count>0?[0,Math.floor(o.count/2),o.count-1].filter((v,i,a)=>a.indexOf(v)===i).map(i=>{
     o.getMatrixAt(i,mat);mat.decompose(p,q,s);
     if(o.instanceColor)o.getColorAt(i,col);
     return {i,position:p.toArray(),scale:s.toArray(),rotation:q.toArray(),color:o.instanceColor?col.toArray():null};
    }):[];
    return {id,geometry:geoIds.get(o.geometry),count:o.count,visible:effectiveVisible(o),matrixWorld:o.matrixWorld.elements.slice(),material:{type:o.material.type,name:o.material.name,vertexColors:o.material.vertexColors,alphaTest:o.material.alphaTest},
            instanceMatrix:await attr(o.instanceMatrix),instanceColor:await attr(o.instanceColor),example};
  }));
  const cells=g.veg.cells.map((x,i)=>({i,x:x.x,z:x.z,cull:x.cull,near:x.near,visible:effectiveVisible(x.group),hi:x.hi.children.filter(o=>o.isInstancedMesh).map(o=>ids.get(o)),lo:x.lo?.children.filter(o=>o.isInstancedMesh).map(o=>ids.get(o))??[]}));
  const paired=cells.flatMap(c=>{
     const a=records[c.hi[0]],b=records[c.lo[0]];
     return a && b?[{cell:c.i,hi:a.id,lo:b.id,instances:a.count,matrixEqual:a.instanceMatrix.sha256===b.instanceMatrix.sha256,colorEqual:a.instanceColor?.sha256===b.instanceColor?.sha256,
       hiTriangles:geos[a.geometry].nominalTriangles,loTriangles:geos[b.geometry].nominalTriangles}]:[];
  });
  return {instances:records,geometries:geos,cells,paired};
 }
 function frame(g){
  g.renderOnce();
  const dataURL=g.renderer.domElement.toDataURL('image/png'), o=opts(g);
  if(o.errors||o.ambienceOpened) throw Error('GL error or unapproved audio activation '+JSON.stringify(o));
  return {png:dataURL.split(',')[1],opts:o,info:g.info(),view:g.camera.matrixWorld.elements.slice(),wind:g.veg.uniforms.uTime.value};
 }
 async function capture(g, stop, takeVariants){
  g.goTo(stop);
  g.warp(1.0,1/30);
  const captured={base:frame(g)};
  if(takeVariants){
   const wind=g.veg.uniforms.uTime, old=wind.value;
   const staticBefore=JSON.stringify(await snapshot(g));
   wind.value=old+2.0;
   captured.wind=frame(g);
   if (staticBefore!==JSON.stringify(await snapshot(g))) throw Error('wind changed instance buffers or object transforms');
   captured.wind.instanceStateExact=true;
   wind.value=old;
   captured.restored=frame(g);
   if(g.tier==='module study'){
    const visible=g.veg.cells.filter(c=>c.lo).map(c=>[c,c.hi.visible,c.lo.visible]);
    for(const [c] of visible){c.hi.visible=false;c.lo.visible=true;}
    captured.coarse=frame(g);
    for(const [c,h,l] of visible){c.hi.visible=h;c.lo.visible=l;}
    captured.coarseRestored=frame(g);
    if (staticBefore!==JSON.stringify(await snapshot(g))) throw Error('LOD change failed to restore state');
   }

  }
  return captured;
 }
 return {snapshot,frame,capture,opts};
})();
