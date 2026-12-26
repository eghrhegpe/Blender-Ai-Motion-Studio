import {recordMethods} from './methods.js';
import {illustrate} from './details.js';
// Compare original vs instrumented construction in fresh scene contexts.
import * as T from './vendor/three.module.js';
import {Ctx} from './src/core/context.js';
import {Atlas} from './src/core/textures.js';
import {buildPictures} from './src/scene/pictures.js';

for (const [file,entry] of [['starglobe','buildStarGlobe'],['interior','buildInterior']]) {
  const stages = [];
  function run(build, trace) {
    const ctx = Object.assign(Object.create(Ctx.prototype), {
      scene:new T.Scene(),groups:new Map(),anim:[],refs:{},fx:new T.Scene(),pipe:{fxU:{}}
    });
    if (file==='interior') {
      ctx.atlas = new Atlas(4096);
      buildPictures(ctx.atlas);
    }
    const drain=recordMethods(ctx);
    const offsets = new Map(), seen = new Set();
    globalThis.__bamsStop = id => {
      const methods=drain();
      const ranges = [], added = [];
      for (const [name,{b}] of ctx.groups) {
        ranges.push([name,offsets.get(name) ?? 0,b.ni]);
        offsets.set(name,b.ni);
      }
      let triangles = 0;
      for (const {b} of ctx.groups.values()) triangles += b.ni/3;
      ctx.scene.traverse(m=>{
        if (m.isMesh && !seen.has(m)) {added.push(m);seen.add(m);}
        if (m.isMesh) triangles += (m.geometry.index?.count ?? m.geometry.attributes.position.count)/3;
      });
      if (trace && triangles !== (stages.at(-1)?.triangles ?? 0))
        stages.push(file==='interior'?{id,triangles,ranges,added,methods}:{id,triangles});
    };
    build(ctx);
    delete globalThis.__bamsStop;
    delete globalThis.__bamsReceiver;
    ctx.flush();
    const buffers = [];
    ctx.scene.traverse(m=>{
      if (m.isMesh) buffers.push(m.geometry.attributes.position.array,m.geometry.index?.array ?? []);
    });
    if (trace && file==='interior') illustrate(ctx,stages);
    return buffers;
  }
  const path = './src/scene/'+file+'.js';
  const original = run((await import(path+'?original'))[entry],false);
  const actual = run((await import(path))[entry],true);
  if (original.length!==actual.length || original.some((a,i)=>
    a.length!==actual[i].length || a.some((x,j)=>x!==actual[i][j])))
    throw Error(file+' geometry changed');
  window.results ??= {};
  window.results[file]={meshes:actual.length/2,stages};
}
window.done=true;
