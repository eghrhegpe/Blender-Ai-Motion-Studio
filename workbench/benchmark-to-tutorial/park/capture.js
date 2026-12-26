import * as T from './three.module.js';
import {MATS,ACCENTS} from './shared/palette.js';
import {Model} from './gen/lib/vox.mjs';
import original from './gen/models.mjs';

// Record outer shape calls. A cylinder internally filling cells counts only once.
const logs=new WeakMap();
for(const name of ['box','fill','rod','cyl','cylX','cylZ','sphere','ellipsoid','set']) {
  const fn=Model.prototype[name];
  if(!fn) throw Error('Missing '+name);
  Model.prototype[name]=function(...args) {
    let log=logs.get(this);
    if(!log) logs.set(this,log={steps:[]});
    if(log.busy) return fn.apply(this,args);
    log.busy=true;
    const before=this.data.slice();
    const result=fn.apply(this,args);
    log.busy=false;
    let step=log.steps.at(-1);
    if(step?.name!==name) {
      step={name,count:0,add:0,clear:0,paint:0};
      log.steps.push(step);
    }
    step.count++;
    for(let i=0;i<before.length;i++) if(before[i]!==this.data[i]) {
      if(!before[i]) step.add++;
      else if(!this.data[i]) step.clear++;
      else step.paint++;
    }
    step.data=this.data.slice();
    return result;
  };
}
const {default:models}=await import('./gen/models.mjs?trace');
const variant=(await import('./gen/models.mjs?thicker')).default;
const renderer=new T.WebGLRenderer({antialias:true});
renderer.setClearColor(0x14212e);
renderer.setSize(480,375);
const scene=new T.Scene(), light=new T.DirectionalLight(0xfff3dd,2.1);
light.position.set(3,7,5);
scene.add(light,new T.HemisphereLight(0xffffff,0xacb3d8,1.65));
const cube=new T.BoxGeometry(.976,.976,.976), mat=new T.MeshStandardMaterial();
const colors=MATS.map(({name,color})=>new T.Color(name.startsWith('slot')?ACCENTS['ABC'.indexOf(name[4])]:color));
const output={};
for(const [key,{m}] of Object.entries(models)) {
  const ref=original[key].m;
  for(const field of ['data','nrm','o','d']){
    if(m[field].length!==ref[field].length || m[field].some((v,i)=>v!==ref[field][i]))throw Error('Mismatch '+key);
  }
  const [w,h]=m.d;
  const point=i=>new T.Vector3(i%w,Math.floor(i/w)%h,Math.floor(i/(w*h)));
  const box=new T.Box3();
  let occupied=0;
  m.data.forEach((v,i)=>{if(v){occupied++;box.expandByPoint(point(i));}});
  const center=box.getCenter(new T.Vector3()), r=box.getSize(new T.Vector3()).length()*.54+1;
  const cam=new T.OrthographicCamera(-r*1.28,r*1.28,r,-r,.01,12*r);
  const mesh=new T.InstancedMesh(cube,mat,m.data.length);
  scene.add(mesh);
  function draw(data,alt=false){
    let n=0;
    data.forEach((v,i)=>{
      if(!v)return;
      mesh.setMatrixAt(n,new T.Matrix4().setPosition(point(i)));
      mesh.setColorAt(n++,colors[v]);
    });
    mesh.count=n; mesh.frustumCulled=false;
    mesh.instanceMatrix.needsUpdate=true;
    if(mesh.instanceColor)mesh.instanceColor.needsUpdate=true;
    cam.position.copy(center).addScaledVector(new T.Vector3(...(alt?[-1,1.8,-.6]:[.65,.84,1.2])),3*r);
    cam.lookAt(center);
    renderer.render(scene,cam);
    return renderer.domElement.toDataURL('image/jpeg',.87);
  }
  const steps=logs.get(m).steps;
  let total=0;
  for(const step of steps){
    total+=step.add-step.clear;
    if(total!==step.data.filter(Boolean).length) throw Error('Bad step '+key);
    if(total && step!==steps.at(-1)) step.image=draw(step.data);
    step.empty=total===0;
    delete step.data;
  }
  if(total!==occupied || !occupied)throw Error('Bad total '+key);
  output[key]={steps,occupied,unit:m.vs,image:draw(m.data),alternate:draw(m.data,true)};
  if (key==='umbrella'||key==='parasol') {
    const thicker=variant[key].m;
    const pole=logs.get(thicker).steps[0];
    if(steps[0].add!==0 || !pole.add) throw Error('Unexpected pole sampling');
    const extra=thicker.data.filter(Boolean).length-occupied;
    if(extra<=0) throw Error('No visible pole change');
    output[key].experiment={extra,pole:pole.add,image:draw(thicker.data)};
  }
  scene.remove(mesh);mesh.dispose();
}
renderer.dispose();
window.result=output;
