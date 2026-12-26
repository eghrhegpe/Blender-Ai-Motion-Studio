// Isolate each additive step using its real index interval and new mesh identities.
import * as T from './vendor/three.module.js';

export function illustrate(ctx, stages) {
  ctx.scene.updateMatrixWorld(true);
  const renderer = new T.WebGLRenderer({antialias:true});
  renderer.setSize(512,400);
  renderer.setClearColor(0x14212e);
  const mat = new T.MeshStandardMaterial({side:T.DoubleSide,vertexColors:true});
  const light = new T.DirectionalLight(0xffecd8,2);
  light.position.set(4,6,3);
  const thumb = document.createElement('canvas');
  thumb.width=96; thumb.height=75;
  const pixels = thumb.getContext('2d',{willReadFrequently:true});
  const directions = [[.42,.87,1],[-1,.5,.45],[1,.52,-.6],[-.35,.5,-1],[.1,1,.15]];
  let last = 0;
  for (const stage of stages) {
    const scene = new T.Scene(), box = new T.Box3(), v = new T.Vector3();
    scene.add(light,new T.HemisphereLight(0xfffaff,0xaeb6c0,1.65));
    function part(mesh,start=0,end) {
      const g = mesh.geometry;
      end ??= g.index?.count ?? g.attributes.position.count;
      if (end===start) return;
      if (!g.attributes.normal || g.attributes.normal.itemSize!==3) {
        g.deleteAttribute('normal');
        g.computeVertexNormals();
      }
      g.setDrawRange(start,end-start);
      const item = new T.Mesh(g,mat);
      item.matrixAutoUpdate=false;
      item.matrix.copy(mesh.matrixWorld);
      item.frustumCulled=false;
      scene.add(item);
      for (let i=start;i<end;i++) {
        v.fromBufferAttribute(g.attributes.position,g.index ? g.index.getX(i) : i);
        box.expandByPoint(v.applyMatrix4(mesh.matrixWorld));
      }
    }
    for (const [name,from,to] of stage.ranges) part(ctx.refs[name],from,to);
    for (const mesh of stage.added) part(mesh);
    const center = box.getCenter(new T.Vector3()), r = box.getSize(v).length()*.55;
    const cam = new T.OrthographicCamera(-r*1.28,r*1.28,r,-r,.001,10*r);
    function draw(direction) {
      cam.position.copy(center).addScaledVector(new T.Vector3(...direction),3*r);
      cam.lookAt(center);
      renderer.render(scene,cam);
    }
    let best = -1, chosen;
    for (const direction of directions) {
      draw(direction);
      pixels.drawImage(renderer.domElement,0,0,96,75);
      const rgba=pixels.getImageData(0,0,96,75).data;
      // Coverage alone favours a blank back panel. Reward internal edges
      // without counting high-contrast silhouettes a second time.
      let area=0, edges=0;
      const foreground = i=>Math.abs(rgba[i]-20)+Math.abs(rgba[i+1]-33)+Math.abs(rgba[i+2]-46)>24;
      for (let i=0;i<rgba.length;i+=4) {
        if (!foreground(i)) continue;
        area++;
        for (const j of [i-4,i-96*4]) {
          if (j<0 || !foreground(j)) continue;
          const contrast = Math.abs(rgba[i]-rgba[j])+Math.abs(rgba[i+1]-rgba[j+1])+Math.abs(rgba[i+2]-rgba[j+2]);
          edges+=Math.min(1,contrast/120);
        }
      }
      const score=area+edges*2;
      if (score>best) {best=score; chosen=direction;}
    }
    if (!best) throw Error('Empty view '+stage.id);
    const alternate = chosen===directions[0] ? directions[3] : directions[0];
    draw(alternate);
    stage.alternate=renderer.domElement.toDataURL('image/jpeg',.85);
    draw(chosen);
    if (renderer.info.render.triangles!==stage.triangles-last) throw Error('Delta mismatch '+stage.id);
    last=stage.triangles;
    stage.image=renderer.domElement.toDataURL('image/jpeg',.88);
    // Keep the chosen view and show selected construction sites in context.
    if (stage.methods.some(m=>m.count>=6 && m.name==='bb') &&
        stage.methods.some(m=>m.count>=10 && m.name==='box')) {
      const base=ctx.refs.inside.geometry;
      const tint = new T.MeshBasicMaterial({color:0xff8b28,side:T.DoubleSide,
        polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
      const dim = new T.MeshBasicMaterial({color:0x435367,side:T.DoubleSide,transparent:true,opacity:.18,depthWrite:false});
      tint.transparent=true;
      scene.traverse(m=>{if(m.isMesh)m.material=dim;});
      for (const site of stage.methods) {
        if (!site.ranges.length) continue;
        const indices=[];
        for (const [from,to] of site.ranges)
          for (let i=from;i<to;i++) indices.push(base.index.getX(i));
        const g=new T.BufferGeometry();
        g.setAttribute('position',base.attributes.position);
        g.setIndex(indices);
        const highlight=new T.Mesh(g,tint);
        highlight.renderOrder=1;
        scene.add(highlight);
        draw(chosen);
        site.image=renderer.domElement.toDataURL('image/jpeg',.85);
        scene.remove(highlight);
        g.dispose();
      }
      tint.dispose();
      dim.dispose();
    }
    for (const m of stage.methods) delete m.ranges;
    delete stage.added;
    delete stage.ranges;
  }
  renderer.dispose();
}
