// Narrow experimental contract: flat named triangle meshes, supported typed arrays,
// MeshBasicMaterial. Material, transform, visibility, topology and attribute bytes matter.
import * as T from 'three';
const types={Int8Array,Int16Array,Float32Array,Uint32Array,Uint16Array,Uint8Array};
const enc=arr=>{let s='';for(let x of arr)s+=String.fromCharCode(x);return btoa(s)};
const dec=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const copy=o=>structuredClone(o);
function attribute(a){
 if(a.isInterleavedBufferAttribute||!types[a.array.constructor.name])throw Error('unsupported attribute');
 return {type:a.array.constructor.name,itemSize:a.itemSize,normalized:a.normalized,raw:enc(new Uint8Array(a.array.buffer,a.array.byteOffset,a.array.byteLength))}
}
export function snapshot(scene){scene.updateMatrixWorld(true);let rows={};for(let m of [...scene.children].sort((a,b)=>a.name.localeCompare(b.name))){
 if(!m.name||m.name in rows||!m.isMesh||m.children.length||m.isInstancedMesh||m.isSkinnedMesh||!m.material.isMeshBasicMaterial||m.material.map||m.material.transparent||m.geometry.morphAttributes.position)throw Error('outside probe scope');
 const a={};for(let k of Object.keys(m.geometry.attributes).sort())a[k]=attribute(m.geometry.attributes[k]);if(m.geometry.index)a['@index']=attribute(m.geometry.index);
 rows[m.name]={matrix:m.matrixWorld.toArray(),visible:m.visible,color:m.material.color.toArray(),vertexColors:m.material.vertexColors,side:m.material.side,draw:[m.geometry.drawRange.start,Number.isFinite(m.geometry.drawRange.count)?m.geometry.drawRange.count:null],attrs:a};
 }return rows}
function objmeta(o){const {attrs,...rest}=o;return rest}
function attrmeta(o){const {raw,...rest}=o;return rest}
export function diff(a,b){let ops=[];for(let id of Object.keys(a))if(!(id in b))ops.push(['remove',id]);
 for(let id of Object.keys(b)){if(!(id in a)){ops.push(['add',id,b[id]]);continue}
 const x=a[id],y=b[id];if(!eq(objmeta(x),objmeta(y)))ops.push(['meta',id,objmeta(y)]);
 for(let k in x.attrs)if(!(k in y.attrs))ops.push(['delAttr',id,k]);
 for(let [k,at] of Object.entries(y.attrs)){let old=x.attrs[k];if(!old||!eq(attrmeta(old),attrmeta(at))){ops.push(['setAttr',id,k,at]);continue}
 if(old.raw===at.raw)continue;let xx=dec(old.raw),yy=dec(at.raw),runs=[];
 for(let i=0;i<yy.length;){if(i<xx.length&&xx[i]===yy[i]){i++;continue}let j=i++;while(i<yy.length&&(i>=xx.length||xx[i]!==yy[i]))i++;runs.push([j,enc(yy.subarray(j,i))])}
 const sparse=['bytes',id,k,yy.length,runs],replace=['setAttr',id,k,at];ops.push(JSON.stringify(sparse).length<JSON.stringify(replace).length?sparse:replace);
 }}return ops}
export function apply(s,ops){let r=copy(s);for(let [op,id,k,n,runs] of ops){switch(op){
 case 'remove':delete r[id];break;case 'add':r[id]=copy(k);break;
 case 'meta':r[id]={...copy(k),attrs:r[id].attrs};break;case 'delAttr':delete r[id].attrs[k];break;
 case 'setAttr':r[id].attrs[k]=copy(n);break;
 case 'bytes':{let at=r[id].attrs[k],z=new Uint8Array(n);z.set(dec(at.raw).subarray(0,n));for(let [start,b] of runs)z.set(dec(b),start);at.raw=enc(z);break}
 default:throw Error(op)}}return r}
export function restore(state){const scene=new T.Scene();for(let [id,v] of Object.entries(state)){let g=new T.BufferGeometry();for(let [k,a] of Object.entries(v.attrs)){
 let u=dec(a.raw),t=new types[a.type](u.buffer),at=new T.BufferAttribute(t,a.itemSize,a.normalized);if(k==='@index')g.setIndex(at);else g.setAttribute(k,at)}
 g.setDrawRange(v.draw[0],v.draw[1]??Infinity);let mat=new T.MeshBasicMaterial({vertexColors:v.vertexColors,side:v.side});mat.color.fromArray(v.color);
 let m=new T.Mesh(g,mat);m.name=id;m.visible=v.visible;m.matrixAutoUpdate=false;m.matrix.fromArray(v.matrix);scene.add(m)
 }scene.updateMatrixWorld(true);return scene}
export function replay(h,n){let k=n;while(k>=0&&!h[k].full)k--;if(k<0)throw Error('missing checkpoint');let state=h[k].full;for(k++;k<=n;k++)state=apply(state,h[k].ops);return state}
