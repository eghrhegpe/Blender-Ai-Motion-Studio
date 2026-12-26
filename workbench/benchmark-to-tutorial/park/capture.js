import * as T from './three.module.js';
import {MATS,ACCENTS} from './shared/palette.js';
import {Model} from './gen/lib/vox.mjs';
import original from './gen/models.mjs';

import {observe} from './audit.mjs';
const logs=observe(Model);
const {default:models}=await import('./gen/models.mjs?trace');
logs.variant=true;
const variant=(await import('./gen/models.mjs?thicker')).default;
const renderer=new T.WebGLRenderer({antialias:true});
renderer.setClearColor(0x14212e);
renderer.setSize(480,375);
const scene=new T.Scene(), light=new T.DirectionalLight(0xfff3dd,2.1);
light.position.set(3,7,5);
scene.add(light,new T.HemisphereLight(0xffffff,0xacb3d8,1.65));
const cube=new T.BoxGeometry(.976,.976,.976), mat=new T.MeshStandardMaterial();
const colors=MATS.map(({name,color})=>new T.Color(/^slot[ABC]/.test(name)?ACCENTS['ABC'.indexOf(name[4])]:color));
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
  variant[key].m.data.forEach((v,i)=>{if(v)box.expandByPoint(point(i));});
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
  const changes=steps.flatMap(s=>s.gaps??[]);
  const thicker=variant[key].m;
  const different=thicker.data.some((v,i)=>v!==m.data[i]);
  if (changes.length) {
    const extra=thicker.data.filter(Boolean).length-occupied;
    const recovered=steps.reduce((n,s,i)=>n+s.miss-logs.get(thicker).steps[i].miss,0);
    output[key].experiment={extra,recovered,image:draw(thicker.data)};
  } else if(different) throw Error('Unexpected variant '+key);
  scene.remove(mesh);mesh.dispose();
}
renderer.dispose();
window.result=output;
