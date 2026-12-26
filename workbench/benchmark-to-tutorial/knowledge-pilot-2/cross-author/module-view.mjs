/* Neutral local viewing stand: original creators' Vegetation methods and shader run against our documented sample placements. */
import * as T from 'three';
import {Vegetation} from '/src/world/vegetation.js';
const scene=new T.Scene();scene.background=new T.Color(0x10251d);
const renderer=new T.WebGLRenderer({antialias:true});renderer.setSize(innerWidth,innerHeight);renderer.setPixelRatio(1);renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.28;
document.body.append(renderer.domElement);
const camera=new T.PerspectiveCamera(41,innerWidth/innerHeight,0.1,150);
scene.add(new T.HemisphereLight(0xaed6cc,0x887762,2.5));
for(const [p,c,i] of [[[4,8,6],0xffe1b5,3.1],[[-4,3,-5],0xcaf1d4,2.7]]){const l=new T.DirectionalLight(c,i);l.position.set(...p);scene.add(l);}
const earth=new T.Mesh(new T.CircleGeometry(7.5,64),new T.MeshStandardMaterial({color:0x253b2e,roughness:1}));earth.rotation.x=-Math.PI/2;earth.position.set(4,0,4);scene.add(earth);
const veg=Object.assign(Object.create(Vegetation.prototype),{renderer,root:new T.Group(),cells:[],time:0,collision:null});
veg.uniforms={uTime:{value:0},uWind:{value:.13},uWindDir:{value:new T.Vector2(.86,.51)},uSunView:{value:new T.Vector3(.4,1,.2)},uSunColor:{value:new T.Color(1,1,1)},uSkyColor:{value:new T.Color(.35,.45,.5)},uTrans:{value:4.1},uAtlasPx:{value:2048},uRibMin:{value:1.15},uProj:{value:800}};
veg.depthUniforms={...veg.uniforms,uRibMin:{value:0}};
veg._bake(renderer);
veg._buildSpecies(7717);
const rows=[
 ['broadleaf',[[1.9,2.3,1.22,0],[3.2,2.6,1.35,1],[4.8,2.2,1.5,2],[2.0,4.7,1.45,2],[3.4,4.3,1.55,0],[5.4,4.7,1.5,1],[5.2,6.0,1.64,0],[3.9,6.2,1.7,1],[2.4,6.25,1.53,2]]],
 ['fern',[[1.2,3.5,1.08,0],[2.1,3.6,.8,1],[4.1,2.45,1,1],[4.4,3.5,1.08,0],[5.5,3.6,.96,1],[6.2,5.2,1.14,0],[1.5,5.8,1.1,2],[4.6,6.9,1,0],[2.8,7,1,1]]]
];
for(const [name,poses] of rows) veg._add(name,poses.map(([x,z,s,v],i)=>({v,m:new T.Matrix4().compose(new T.Vector3(x,0,z),new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,0),i*.8),new T.Vector3(s,s,s))})));
scene.add(veg.root);
const sun=new T.Vector3(.4,1,.2).normalize();
const g={scene,camera,renderer,veg,tier:'module study',ambience:{ready:false},
 goTo(s){if(s<.5)camera.position.set(8.3,5.7,10.0);else camera.position.set(0.2,5.2,8.2); camera.lookAt(3.7,1.4,4.35);camera.updateMatrixWorld();},
 warp(sec){veg.update(sec,camera,sun,new T.Color(1,.97,.86),new T.Color(.6,.78,.71));},
 renderOnce(){renderer.render(scene,camera);},
 info(){return {calls:renderer.info.render.calls,triangles:renderer.info.render.triangles,geometries:renderer.info.memory.geometries,veg:veg.stats()};}
};
globalThis.THREE=T;globalThis.__game=g;
