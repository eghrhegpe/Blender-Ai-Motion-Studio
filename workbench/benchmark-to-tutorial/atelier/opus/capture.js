import * as T from './vendor/three.module.js';
import {Ctx} from './src/core/context.js';
import {buildStarGlobe, PERIOD} from './src/scene/starglobe.js';
import {VIEWS} from './src/camera/views.js';

const scene = new T.Scene();
const ctx = Object.assign(Object.create(Ctx.prototype), {
  scene, groups:new Map(), anim:[], refs:{}, fx:new T.Scene(), pipe:{fxU:{}}
});
const meshes = () => {
  const list = [];
  scene.traverse(o => { if (o.isMesh) list.push(o); });
  return list;
};
const stages = [];
globalThis.__bamsStop = id => {
  const count = ctx.groups.get('inside')?.b.ni ?? 0;
  const objects = meshes(), prev = stages.at(-1) ?? {count:0, objects:[]};
  if (count < prev.count || prev.objects.some(m=>!objects.includes(m)))
    throw Error('Non-additive geometry needs snapshots');
  if (count !== prev.count || objects.length !== prev.objects.length)
    stages.push({id,count,objects});
};
buildStarGlobe(ctx);
delete globalThis.__bamsStop;
const dynamic = meshes();
if (stages.at(-1).count !== ctx.groups.get('inside').b.ni ||
    stages.at(-1).objects.length !== dynamic.length) throw Error('Uncaptured geometry');
ctx.flush();
const base = ctx.refs.inside;
const view = VIEWS.find(v => v.id === 'globe');
const cam = new T.PerspectiveCamera(view.fov, 1, .01, 100);
cam.position.fromArray(view.pos);
cam.position.lerp(new T.Vector3(...view.look), -.33);
cam.position.y -= .24;
cam.lookAt(new T.Vector3(...view.look).add(new T.Vector3(0,-.24,0)));
const renderer = new T.WebGLRenderer({antialias:true});
renderer.setSize(700,700);
renderer.setClearColor(0x101b2b);
scene.add(new T.HemisphereLight(0xfffaff,0x9389a3,1.6));
const sun = new T.DirectionalLight(0xffe3bf,2.1);
sun.position.set(4,6,3);
scene.add(sun);
for (const mesh of meshes()) {
  const g = mesh.geometry;
  // Batch packs metadata into the fourth component. Rebuild display normals.
  g.deleteAttribute('normal');
  g.computeVertexNormals();
  mesh.material = g.attributes.color
    ? new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide})
    : new T.MeshStandardMaterial({color:0x62cafa,emissive:0x164384});
}
// Frame only small static additions. Both sides of a comparison use
// the same orthographic camera and keep neighbouring geometry visible.
function detail(stage) {
  const previous = stages[stages.indexOf(stage)-1];
  if (!previous || previous.count === stage.count) return {};
  const {index,attributes} = base.geometry;
  const bounds = new T.Box3(), v = new T.Vector3();
  for (let i=previous.count;i<stage.count;i++) {
    bounds.expandByPoint(v.fromBufferAttribute(attributes.position,index.getX(i)));
  }
  const size = bounds.getSize(v).length();
  if (size >= base.geometry.boundingSphere.radius * .8) return {};
  const r = size * .58, target = bounds.getCenter(new T.Vector3());
  const close = new T.OrthographicCamera(-r,r,r,-r,.01,10);
  close.position.copy(target).add(new T.Vector3(.45,1.35,1));
  close.lookAt(target);
  function draw(count) {
    base.geometry.setDrawRange(0,count);
    renderer.render(scene,close);
    return renderer.domElement.toDataURL('image/jpeg',.9);
  }
  return {before:draw(previous.count),after:draw(stage.count)};
}
const frames = [];
function snapshot(stage,time,animation=false) {
  const {id,count,objects} = stage;
  base.geometry.setDrawRange(0,count);
  for (const m of dynamic) m.visible = objects.includes(m);
  for (const update of ctx.anim) update(time,{shade:()=>0});
  renderer.render(scene,cam);
  if (time >= 21) {
    const normals = dynamic.slice(0,4).map(m=>new T.Vector3(0,1,0).applyQuaternion(m.quaternion));
    if (normals.some(n=>Math.abs(n.y)<.999999)) throw Error("Ring plane mismatch");
  }
  const triangles = renderer.info.render.triangles;
  const expected = (count + objects.reduce((n,m)=>n+m.geometry.index.count,0))/3;
  if (triangles !== expected) throw Error('Unexpected draw count '+triangles+' / '+expected);
  frames.push({id,animation,time,triangles,objects:objects.length,
    image:renderer.domElement.toDataURL('image/jpeg',.91),
    ...(!animation && detail(stage))});
}
for (const stage of stages) snapshot(stage,9);
for (const time of [21,21+PERIOD]) snapshot(stages.at(-1),time,true);
window.framesOut = frames;
