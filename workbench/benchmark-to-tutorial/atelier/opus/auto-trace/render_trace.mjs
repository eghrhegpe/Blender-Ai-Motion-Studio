// Rendering-only replay of already verified source-backed checkpoints.
// The caller passes final original scene and identity map from that trace run.
// Use original index buffers/drawRange; do not rebuild geometry or claim original lighting.
import * as T from '/vendor/three.module.js';
export function renderTrace({ctx,scene,trace,objectsById}, options={}) {
  if (!trace.prefix?.ok) throw Error('unverified geometry prefix; refusing visual history');
  if (!ctx || !scene || !objectsById) throw Error('missing runtime object identities');
  const events=options.events??trace.events;
  if(trace.final.objects.some(o=>o.zone==='scene'&&o.visible&&o.kind==='instanced'))throw Error('visible instanced shader transform not supported by this preview');
  const meshes=[];scene.traverse(o=>{if(o.isMesh)meshes.push(o)});
  const batches=new Map();
  for(const item of trace.final.batches??events.at(-1).batches){
    const mesh=ctx.refs[item.name];if(!mesh?.isMesh)throw Error('missing final static batch '+item.name);
    batches.set(item.id,mesh);
  }
  const staticSet=new Set(batches.values());
  const dynamics=new Map(Object.entries(objectsById instanceof Map?Object.fromEntries(objectsById):objectsById).filter(([id,o])=>o?.isMesh&&!staticSet.has(o)));
  for(const mesh of meshes) {
    const g=mesh.geometry;
    // Keep POSITION/indices unchanged; derive display-only normals, as in the
    // original 2879ae3 teaching preview. Simplify only material.
    g.deleteAttribute('normal');g.computeVertexNormals();
    const transparent=!!mesh.material?.transparent;
    mesh.material=new T.MeshStandardMaterial({vertexColors:!!g.attributes.color,color:g.attributes.color?0xffffff:(transparent?0x91c8d4:0x91abc8),side:T.DoubleSide,transparent,opacity:transparent ? .35 : 1,depthWrite:!transparent,forceSinglePass:true});
  }
  const finalVisible=new Map(meshes.map(m=>[m,m.visible]));
  const bounds=new T.Box3();
  scene.updateMatrixWorld(true);
  for(const m of meshes)if(finalVisible.get(m)&&!m.userData.castOnly)bounds.expandByObject(m);
  if(bounds.isEmpty())throw Error('empty visible native scene');
  const center=bounds.getCenter(new T.Vector3()),size=bounds.getSize(new T.Vector3());
  const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
  const W=options.width??900,H=options.height??650;
  renderer.setSize(W,H);renderer.setClearColor(0x101b2b);
  scene.add(new T.HemisphereLight(0xfffaff,0x9389a3,1.6));
  const sun=new T.DirectionalLight(0xffe3bf,2.1);sun.position.copy(center).add(new T.Vector3(4,6,3).multiplyScalar(Math.max(1,size.length()/5)));scene.add(sun);
  const d=new T.Vector3(1,.72,1.28).normalize(),dist=Math.max(size.length(),1)*2;
  const cam=new T.OrthographicCamera(-1,1,1,-1,.01,dist*4);
  cam.position.copy(center).addScaledVector(d,dist);cam.lookAt(center);cam.updateMatrixWorld(true);
  // Camera fit uses actual bounds projected into camera right/up axes.
  let xr=0,yr=0;
  for(const x of [bounds.min.x,bounds.max.x])for(const y of [bounds.min.y,bounds.max.y])for(const z of [bounds.min.z,bounds.max.z]){
    const p=new T.Vector3(x,y,z).applyMatrix4(cam.matrixWorldInverse);xr=Math.max(xr,Math.abs(p.x));yr=Math.max(yr,Math.abs(p.y));
  }
  const extent=Math.max(yr,xr*H/W)*1.12;
  cam.top=extent;cam.bottom=-extent;cam.left=-extent*W/H;cam.right=extent*W/H;cam.updateProjectionMatrix();
  const images=[];
  for(const e of events) {
    const activeB=new Map(e.batches.map(b=>[b.id,b]));
    for(const [id,m] of batches){
      const b=activeB.get(id);
      const n=b?.indices??0;
      if(!Number.isInteger(n)||n<0||n>m.geometry.index.count)throw Error('batch count out of bounds');
      m.geometry.setDrawRange(0,n);m.visible=!!n&&finalVisible.get(m)&&!m.userData?.castOnly;
    }
    const activeO=new Map(e.objects.map(o=>[o.id,o]));
    for(const [id,m] of dynamics) {
      const o=activeO.get(id);
      m.visible=!!o&&o.visible!==false&&finalVisible.get(m)&&!m.userData?.castOnly;
      // Exact world matrix if recorded cannot be silently substituted:
      // current experiment only accepts unchanged transforms at captured scope.
      if(o&&o.matrixWorld&&m.matrixWorld.elements.some((x,i)=>Math.abs(x-o.matrixWorld[i])>1e-7))throw Error('dynamic object transform changed at checkpoint '+id);
    }
    renderer.render(scene,cam);
    if(renderer.info.render.triangles!==e.renderTriangles)throw Error('actual draw count differs '+renderer.info.render.triangles+' / '+e.renderTriangles);
    images.push({data:renderer.domElement.toDataURL('image/jpeg',.90),drawnTriangles:renderer.info.render.triangles});
  }
  renderer.dispose();
  return {images,camera:{position:cam.position.toArray(),target:center.toArray(),width:W,height:H,halfHeight:extent},style:'source-geometry / simplified teaching lighting; not original final render'};
}
