(() => {
  const direct = new WeakMap(), loops = new WeakMap(), geom = new WeakMap(), optionSource=new WeakMap();
  const events = [];
  const arr=v=>v?.toArray ? v.toArray() : v;
  const tree=(node)=>{
    node.updateMatrixWorld(true);
    const out=[];
    node.traverse(o=>{
      if(!o.isMesh)return;
      const g=o.geometry;
      const attributes=Object.fromEntries(Object.entries(g.attributes).sort(([a],[b])=>a.localeCompare(b)).map(([k,a])=>[k,{itemSize:a.itemSize,array:Array.from(a.array),storage:a.array.constructor.name,normalized:a.normalized}]));
      out.push({type:g.type,index:g.index?Array.from(g.index.array):null,attributes,
        groups:g.groups,visible:o.visible,worldMatrix:o.matrixWorld.elements,materials:[o.material].flat().map(m=>({type:m.type,color:m.color?.getHex(),wireframe:m.wireframe,side:m.side})),instances:o.isInstancedMesh?o.count:0});
    });
    return JSON.parse(JSON.stringify(out));
  };
  // Fixed pose and original camera, renderer, materials and scene lighting. Capture exact framebuffer as PNG.
  const shot=(scene,renderer,camera)=>{
    renderer.render(scene,camera);
    return renderer.domElement.toDataURL('image/png');
  };
  const spotlight=(scene,renderer,camera,mesh)=>{
    // Frame a single mesh, not a crop from the global video. Do not alter the captured historical state.
    const restored=[];
    scene.traverse(o=>{if(o.isMesh&&o!==mesh&&o.visible){o.visible=false;restored.push(o);}});
    const original={position:camera.position.clone(),q:camera.quaternion.clone(),zoom:camera.zoom};
    const local=mesh.geometry.boundingBox??(mesh.geometry.computeBoundingBox(),mesh.geometry.boundingBox);
    const box=local.clone().applyMatrix4(mesh.matrixWorld);
    const center=box.min.clone().add(box.max).multiplyScalar(.5);
    const size=box.getSize(box.min.clone());
    const dist=Math.min(740,Math.max(45,size.length()*1.35));
    const ray=center.clone().set(.64,.38,1).normalize().multiplyScalar(dist);
    camera.position.copy(center).add(ray); camera.lookAt(center);
    camera.zoom=Math.max(.55,dist / Math.max(1,size.length()*1.22));camera.updateProjectionMatrix();
    const image=shot(scene,renderer,camera);
    camera.position.copy(original.position);camera.quaternion.copy(original.q);camera.zoom=original.zoom;camera.updateProjectionMatrix();
    restored.forEach(o=>{o.visible=true;});
    return image;
  };
  window.crossObservation={
    append(a,lines,loopLines){
      if(!Array.isArray(a))return;
      if(!loops.has(a))loops.set(a,[]);
      loops.get(a).push({lines,loopLines,value:arr(a.at(-1))});
    },
    profile(obj,coords,lines){
      direct.set(obj,{lines,points:Array.from(coords,arr),repeated:structuredClone(loops.get(coords)??[])});
    },
    options(o,lines){optionSource.set(o,lines);},
    geometry(g,profile,options,lines){
      const {extrudePath:path,...valid}=options;
      geom.set(g,{lines,optionLines:optionSource.get(options),profile:direct.get(profile),options:valid,
        path:path&&{type:path.type,closed:path.closed,curveType:path.curveType,source:direct.get(path)}});
    },
    attach(parent,mesh,lines,sceneof,renderof,cameraof){
      if(!mesh?.isMesh)return;
      const gs=geom.get(mesh.geometry);
      if(!gs)return;
      const scene=sceneof(), renderer=renderof(), camera=cameraof();
      const digestInput=tree(scene);
      mesh.geometry.computeBoundingBox();
      const b=mesh.geometry.boundingBox;
      events.push({lines,geometry:gs,triangles:(mesh.geometry.index?.count??mesh.geometry.attributes.position.count)/3,
        localBounds:[arr(b.min),arr(b.max)],sceneMeshes:digestInput.length,state:digestInput,
        image:shot(scene,renderer,camera),focus:spotlight(scene,renderer,camera,mesh)});
    },
    snapshot(){
      const {scene,renderer,camera}=window.crossOriginal;
      return {events,state:tree(scene),image:shot(scene,renderer,camera)};
    }
  };
})();
