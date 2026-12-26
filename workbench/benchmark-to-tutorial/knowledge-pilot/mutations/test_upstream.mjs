// Run the original six 37797c4 test bodies against the pinned Opus Batch and Ctx.
// Scope: geometry and pose only; original light, material, shader uniforms not captured.
import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import {parse} from 'acorn';import * as T from 'three';import {createHash} from 'node:crypto';
import {snapshot,restore,apply,diff} from './history.mjs';
const [rootArg,manifestArg]=process.argv.slice(2);if(!rootArg||!manifestArg)throw Error('usage: node test_upstream.mjs PINNED_SUBMISSION_ROOT source-manifest.json');const root=fs.realpathSync(rootArg),man=JSON.parse(fs.readFileSync(manifestArg));if(man.sourceCommit!=='c083134787cb132a1cf887357833838cd430ae6f')throw Error('source commit');
const bytes=p=>fs.readFileSync(p),digest=b=>createHash('sha256').update(b).digest('hex'),canon=o=>Array.isArray(o)?o.map(canon):o&&typeof o==='object'?Object.fromEntries(Object.keys(o).sort().map(k=>[k,canon(o[k])])):o,hash=o=>digest(JSON.stringify(canon(o)));
const officialManifest=JSON.parse(fs.readFileSync(new URL('./pinned-inputs.json',import.meta.url)));
for(let [k,v] of Object.entries(officialManifest)){if(man.files[k]?.sha256!==v||digest(bytes(path.join(root,k)))!==v)throw Error('source mismatch: '+k)}
const relative=p=>pathToFileURL(path.join(root,p)).href;
const {Ctx}=await import(relative('src/core/context.js'));const {THREE}=await import(relative('src/core/materials.js'));
const control=bytes(new URL('./control-upstream.js',import.meta.url)),blob=createHash('sha1').update('blob '+control.length+'\0').update(control).digest('hex');if(blob!=='679aaf185c9fca1142b9060decc1590378f9487f')throw Error('control digest');
const source=control.toString(),tree=parse(source,{ecmaVersion:'latest',sourceType:'module'});const results=[];
function ctx(){return Object.assign(Object.create(Ctx.prototype),{scene:new THREE.Scene(),fx:new THREE.Scene(),groups:new Map(),anim:[],refs:{},pipe:{fxU:{},reflectors:[]}})}
function flatten(c){let s=new T.Scene();for(let [name,{b}] of c.groups){if(b.ni===0)continue;let m=new T.Mesh(b.geo(),new T.MeshBasicMaterial({vertexColors:true}));m.name='batch:'+name;s.add(m)}
 c.scene.updateMatrixWorld(true);let ix=0;for(let original of c.scene.children){let m=new T.Mesh(original.geometry,new T.MeshBasicMaterial({vertexColors:true}));m.name='direct:'+ ++ix;m.matrixAutoUpdate=false;m.matrix.copy(original.matrixWorld);s.add(m)}return s}
for(let ex of tree.body.filter(x=>x.type==='ExportNamedDeclaration')){
 let f=ex.declaration,stmts=f.body.body.map(s=>source.slice(s.start,s.end)),seq=[],c=ctx();
 // Capture every original statement; the RHS code is the pinned synthetic control, not user input.
 const run=new Function('ctx','snap',stmts.map((t,i)=>t+';snap('+i+');').join('\n'));
 run(c,i=>seq.push(snapshot(flatten(c))));let last={},changed=0;
 for(let i=0;i<seq.length;i++){let baseline=ctx();new Function('ctx',stmts.slice(0,i+1).join('\n'))(baseline);
 let real=snapshot(flatten(baseline)),ops=diff(last,seq[i]),decoded=apply(last,ops);
 if(hash(real)!==hash(seq[i])||hash(real)!==hash(snapshot(restore(decoded))))throw Error(f.id.name+':'+i);
 if(ops.length)changed++;last=decoded}
 results.push({originalFixture:f.id.name,observedAfterStatements:seq.length,changedStates:changed,allStateDigestsMatched:true,finalStateSha256:hash(seq.at(-1))});
}
const report={originalControlBlob:blob,sourceCommit:man.sourceCommit,inputs:officialManifest,materialScope:'Preview only; geometry attributes and world matrices preserved. Stable names apply to these fixture contexts only.',cases:results};fs.writeFileSync('upstream-control-proof.json',JSON.stringify(report,null,2));console.log(results)
