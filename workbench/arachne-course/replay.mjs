/** Replay a clean official native recipe, exposing each genuine stored matrix
 * frame separately from mesh operations. No synthetic key or authored event. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {deriveCornerFeature} from './corner_feature.mjs';

const [runtime,final,out]=process.argv.slice(2);
if(!runtime||!final||!out)throw Error('usage: replay.mjs RUNTIME REGISTERED_GLB NEW_STATES_DIR');
const c=path.join(runtime,'workspace/workbench/console');
const {evaluateMesh,modelRecipe}=await import(pathToFileURL(path.join(c,'hard-surface.mjs')));
const {unpack,writer}=await import(pathToFileURL(path.join(c,'mesh-glb.mjs')));
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,e)=>{if(!v)throw Error(e)};
const src=await fs.readFile(final),rec=modelRecipe(unpack(src));
check(rec.steps.length>0,'empty recipe');
const frameMap=new Map();
for(const frame of rec.frames){
  check(Number.isInteger(frame.at)&&frame.at>=0&&frame.at<rec.steps.length&&!frameMap.has(frame.at),'unsupported terminal or duplicate frame');
  check(Array.isArray(frame.changes)&&frame.changes.length,'empty matrix frame');
  frameMap.set(frame.at,frame);
}
// Rigid column-major matrix only; do not silently turn UV/vertex edits or
// singular/sheared transforms into an object-mode rigid movement lesson.
function rigid(m){
  if(!Array.isArray(m)||m.length!==16||!m.every(Number.isFinite))return false;
  if([m[3],m[7],m[11]].some(x=>Math.abs(x)>1e-9)||Math.abs(m[15]-1)>1e-9)return false;
  const a=m.slice(0,3),b=m.slice(4,7),c=m.slice(8,11),dot=(a,b)=>a.reduce((v,x,i)=>v+x*b[i],0);
  const det=dot(a,[b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0]]);
  return [a,b,c].every(q=>Math.abs(dot(q,q)-1)<1e-8)&&Math.abs(dot(a,b))+Math.abs(dot(a,c))+Math.abs(dot(b,c))<1e-8&&Math.abs(det-1)<1e-8;
}
const start=performance.now(),rows=[];
let b=writer(rec.base.doc,rec.base.bin).finish();
await fs.mkdir(out,{recursive:false});
async function save(bytes,operation,before,meta={}){
  const index=rows.length+1,file=`state-${String(index).padStart(3,'0')}.glb`;
  await fs.writeFile(path.join(out,file),bytes,{flag:'wx'});
  const d=unpack(bytes).doc;
  rows.push({index,file,sha256:sha(bytes),before,operation,nodes:d.nodes.length,materials:d.materials.length,...meta});
}
for(const [i,s] of rec.steps.entries()){
  const op={...s};delete op.nodeName;
  if(op.type==='addPrimitive' && op.editObject!==true){
    check(op.node===unpack(b).doc.nodes.length,'new primitive node does not match append position');
    delete op.node;
  }
  let baked;
  const frame=frameMap.get(i);
  if(frame){
    const {doc,bin}=unpack(b),seen=new Set();
    for(const change of frame.changes){
      const n=change.node,m=change.matrix;
      check(Object.keys(change).every(k=>k==='node'||k==='matrix')&&Number.isInteger(n)&&n>=0&&n<doc.nodes.length&&!seen.has(n)&&rigid(m),'unsupported/non-rigid/duplicate recorded matrix edit');
      seen.add(n);
      const obj=doc.nodes[n];check(!obj.children?.length,'hierarchical transform outside pilot');
      delete obj.translation;delete obj.scale;delete obj.rotation;obj.matrix=m;
    }
    baked=writer(doc,bin).finish();
    await save(baked,{type:'matrixFrame',nodes:[...seen],nodeName:'存档对象变换',changes:frame.changes},sha(b),{kind:'stored-matrix-frame',recipeAnchor:i,committedMeshOperation:false});
  }
  const before=sha(baked??b),evaluationInputSha256=sha(b);
  const previous=baked??b;
  const r=await evaluateMesh(b,{operation:op},baked);b=r.bytes;
  const corner=op.type==='vertexBevel'?{evaluatedSelection:r.selection??null,cornerFeature:deriveCornerFeature(previous,b,s,r.selection)}:{};
  await save(b,s,before,{kind:'recipe-operation',recipeStep:i+1,committedMeshOperation:true,evaluationInputSha256,...corner});
}
check(b.equals(src),'final archive bytes do not reproduce '+sha(b)+' vs '+sha(src));
console.log(JSON.stringify({sourceGLBSha256:sha(src),rows,recipeOperations:rec.steps.length,storedMatrixFrames:rec.frames.length,wallMs:performance.now()-start,finalByteExact:true},null,2));
