import * as T from './vendor/three.module.js';
import {Ctx} from './src/core/context.js';
import {Batch} from './src/core/geo.js';
import * as Entry from /* ENTRY */;
const sites=/* SITES */, entryExport=/* EXPORT */;
const scene=new T.Scene(), fx=new T.Scene();
const ctx=Object.assign(Object.create(Ctx.prototype),{scene,fx,groups:new Map(),anim:[],refs:{},pipe:{fxU:{},reflectors:[]}});
const ids=new WeakMap(), stack=[], events=[], warnings=[], ops={};
let nextId=0, outer=0, previousKey='';
const hash=globalThis.__hashArray;
const typed=(a,n)=>a.subarray(0,n);
const batchFields={position:['pos',3],normal:['nor',4],color:['col',4],aux:['aux',4],uv:['uv',2],sway:['swy',4]};
function objectId(o,zone){if(!ids.has(o))ids.set(o,zone+':'+(++nextId));return ids.get(o);}
function batches(){
 return [...ctx.groups].filter(([,x])=>x.b.ni>0).map(([name,{b,o}])=>{
  const attributes={};for(const [key,[field,size]] of Object.entries(batchFields))attributes[key]=hash(typed(b[field],b.n*size));
  return {id:'batch:'+name,name,vertices:b.n,indices:b.ni,positionSha256:attributes.position,indexSha256:hash(typed(b.idx,b.ni)),attributes,visible:!o.castOnly,castOnly:!!o.castOnly,hasSway:b.hasSway};
 });
}
function objects(){
 const out=[];
 for(const [zone,root] of [['scene',scene],['fx',fx]]){
 root.updateMatrixWorld(true);
 const visit=(o,p,visible)=>{
  const localVisible=visible&&o.visible;
  if(o.isMesh){
   const g=o.geometry,index=g.index,position=g.attributes.position;
   const attributes={};for(const [k,a] of Object.entries(g.attributes))attributes[k]=hash(a.array);
   const kind=g.isInstancedBufferGeometry?'instanced':index?'indexed':'non-indexed', n=position?.count||0;
   out.push({id:objectId(o,zone),zone,path:p,kind,vertices:n,indices:index?.count??n,indexSha256:index?hash(Uint32Array.from(index.array)):null,positionSha256:attributes.position,attributes,matrixWorld:o.matrixWorld.elements.slice(),visible:localVisible,castOnly:!!o.userData.castOnly,instanceCount:g.isInstancedBufferGeometry?g.instanceCount:1,drawRange:{start:g.drawRange.start,count:Number.isFinite(g.drawRange.count)?g.drawRange.count:null}});
  }
  o.children.forEach((c,i)=>visit(c,p.concat(i),localVisible));
 };visit(root,[],true);
 }
 return out;
}
function state(){
 const b=batches(),o=objects();
 const count=(x)=>x.indices/3*(x.instanceCount||1);
 return {batches:b,objects:o,triangles:b.reduce((s,x)=>s+count(x),0)+o.filter(x=>x.zone==='scene').reduce((s,x)=>s+count(x),0),renderTriangles:b.filter(x=>x.visible).reduce((s,x)=>s+count(x),0)+o.filter(x=>x.zone==='scene'&&x.visible).reduce((s,x)=>s+count(x),0),fxObjects:o.filter(x=>x.zone==='fx').length};
}
for(const name of Object.getOwnPropertyNames(Batch.prototype)){
 if(['constructor','geo','v','t','q','growV','begin','pt'].includes(name))continue;
 const fn=Batch.prototype[name];
 if(typeof fn!=='function')continue;
 Batch.prototype[name]=function(...args){
  const top=outer++===0,n=this.n,ni=this.ni;
  try{return fn.apply(this,args);}finally{outer--;if(top&&(n!==this.n||ni!==this.ni))ops['Batch.'+name]=(ops['Batch.'+name]||0)+1;}
 };
}
for(const name of ['batch','dyn','group','many','dynGeo']){
 const fn=ctx[name];ctx[name]=function(...args){const val=fn.apply(this,args);ops['Ctx.'+name]=(ops['Ctx.'+name]||0)+1;return val;};
}
globalThis.__traceBefore=id=>{stack.push(id);};
globalThis.__traceAfter=id=>{
 if(stack.at(-1)!==id)throw Error('unbalanced source span');
 const suppressed=stack.slice(0,-1).some(j=>/^(For|While|DoWhile)/.test(sites[j].kind));
 const callStack=stack.map(j=>sites[j]);
 stack.pop();
 if(suppressed)return;
 const s=state(), key=JSON.stringify([s.batches,s.objects]);
 if(key===previousKey)return;
 previousKey=key;
 if(!s.batches.length&&!s.objects.length)return;
 events.push({source:sites[id],callStack,operations:{...ops},...s});
 for(const k in ops)delete ops[k];
};
if(typeof Entry[entryExport]!=='function')throw Error('export not a function');
Entry[entryExport](ctx);
if(stack.length)throw Error('unfinished instrumented span');
const final=state(), failures=[];
const finalB=new Map(final.batches.map(b=>[b.id,b])),finalO=new Map(final.objects.map(o=>[o.id,o]));
function fail(event,id,reason){failures.push({event,id,reason});}
for(let i=0;i<events.length;i++){
 const e=events[i];
 for(const b of e.batches){
  const f=finalB.get(b.id),cur=ctx.groups.get(b.name)?.b;
  if(!f||!cur||f.vertices<b.vertices||f.indices<b.indices){fail(i,b.id,'missing or shrunk batch');continue;}
  if(hash(typed(cur.idx,b.indices))!==b.indexSha256)fail(i,b.id,'index prefix rewritten');
  for(const [key,[field,size]] of Object.entries(batchFields))if(hash(typed(cur[field],b.vertices*size))!==b.attributes[key])fail(i,b.id,key+' prefix rewritten');
  if(!!f.visible!==!!b.visible)fail(i,b.id,'visibility changed');
 }
 for(const o of e.objects){
  if(o.zone==='fx')continue;
  const f=finalO.get(o.id);
  if(!f){fail(i,o.id,'mesh deleted');continue;}
  for(const k of ['kind','vertices','indices','indexSha256','positionSha256','visible','instanceCount','attributes','matrixWorld','drawRange'])if(JSON.stringify(f[k])!==JSON.stringify(o[k]))fail(i,o.id,'mesh '+k+' changed');
 }
}
for(const b of final.batches){
 const raw=ctx.groups.get(b.name).b;
 for(let j=0;j<b.indices;j++)if(raw.idx[j]>=b.vertices){fail(-1,b.id,'out of range index');break;}
}
for(const e of events)for(const b of e.batches){
 const raw=ctx.groups.get(b.name)?.b;if(!raw)continue;
 for(let j=0;j<b.indices;j++)if(raw.idx[j]>=b.vertices){fail(-1,b.id,'old draw range references future vertex');break;}
}
ctx.flush();
const flushed=[];
for(const b of final.batches){
 const mesh=ctx.refs[b.name],g=mesh?.geometry;
 if(!g){fail(-1,b.id,'missing flushed object');continue;}
 const indices=hash(Uint32Array.from(g.index.array)),pos=hash(g.attributes.position.array);
 if(indices!==b.indexSha256||pos!==b.positionSha256)fail(-1,b.id,'flush geometry digest changed');
 const attributes={};for(const [k,a] of Object.entries(g.attributes)){attributes[k]=hash(a.array);if(b.attributes[k]!==attributes[k])fail(-1,b.id,'flush '+k+' changed');}
 flushed.push({id:b.id,path:[scene.children.indexOf(mesh)],indexSha256:indices,positionSha256:pos,attributes});
}
if(final.fxObjects)warnings.push('FX scene observed but not validated for construction playback; shader/particles not proof of original cinematic rendering.');
if(final.objects.some(o=>o.kind==='instanced'&&o.zone==='scene'))warnings.push('Instanced geometry observed; shader transforms not reproduced by construction drawRange.');
for(const e of events){e.operations=Object.fromEntries(Object.entries(e.operations).filter(([k,v])=>v>0));}
export const runtimeVisualState={scene,ctx,events,final,flushed,ids};
export const result=JSON.stringify({events,final,flushed,prefix:{ok:!failures.length,failures},warnings,animationCallbacks:ctx.anim.length});
