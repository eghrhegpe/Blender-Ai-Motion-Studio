/** Fully source-bound actual raw frames, prepared immutable context once. */
import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import {createHash} from 'node:crypto';
const [adapter,hostFile,raw,compilerTimeline,sharedDirectory]=process.argv.slice(2);
if(!adapter||!hostFile||!raw||!compilerTimeline)throw Error('Usage: adapter host raw independent-timeline');
const m=await import(pathToFileURL(path.resolve(adapter)));
const host=JSON.parse(fs.readFileSync(hostFile)),rawm=JSON.parse(fs.readFileSync(path.join(raw,'manifest.json'))),sourceByFrame=new Map(rawm.frames.map(x=>[x.frame,x]));
const ir=JSON.parse(fs.readFileSync(compilerTimeline)),compilerByFrame=new Map(ir.samples.map(x=>[x.frame,x]));
if(!Array.isArray(ir.starts)||!Array.isArray(ir.counts)||ir.starts.length!==ir.counts.length||ir.counts.some(n=>!Number.isInteger(n)||n<1))throw Error('invalid independent full course timing');
const expectedFrames=ir.starts.flatMap((first,i)=>Array.from({length:ir.counts[i]},(_,j)=>first+j));
const equal=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
if(compilerByFrame.size!==expectedFrames.length||!equal([...compilerByFrame.keys()],expectedFrames)||!equal(host.frames.map(q=>q.frame),expectedFrames)||!equal(rawm.frames.map(q=>q.frame),expectedFrames))throw Error('host/raw/independent compiler timeline must cover the complete course');
const shared=Object.fromEntries(Object.entries(host.files).map(([k,v])=>[k,fs.readFileSync(path.resolve(path.dirname(hostFile),v))]));
const prepared=m.prepareCompiledBamsSource(shared,host.expected);if(!prepared.context)throw Error(prepared.reason);
const sha=b=>createHash('sha256').update(b).digest('hex');let count=0;const steps=new Set();const errors=[];
for(const entry of host.frames){
 const q=sourceByFrame.get(entry.frame),comp=compilerByFrame.get(entry.frame);
 if(!q||!comp||JSON.stringify(comp)!==JSON.stringify(entry.expected.timing))throw Error('independent timeline mismatch '+entry.frame);
 const stem=path.join(raw,'frame-'+String(entry.frame).padStart(6,'0')),factsBytes=fs.readFileSync(stem+'.json'),rawBytes=fs.readFileSync(stem+'.raw.png'),compiledStepBytes=fs.readFileSync(stem+'.compiled-step.json');
 if(sha(rawBytes)!==q.rawSha256||sha(factsBytes)!==q.evidenceSha256)throw Error('independent raw manifest SHA mismatch '+entry.frame);
 const out=m.verifyCompiledBamsEvidence({sourceContext:prepared.context,factsBytes,rawBytes,compiledStepBytes,expected:{...host.expected,...entry.expected}});
 if(!out.verified||out.verified.level!=='equivalent-derived'){errors.push([entry.frame,out.reason]);continue;}
 const v=out.verified;
 if(sharedDirectory){
  const f=JSON.parse(fs.readFileSync(path.join(sharedDirectory,'frame-'+String(entry.frame).padStart(6,'0')+'.json')));
  const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  const h=f.hud,p=h.popups.find(x=>x.kind==='keys'),dim=h.popups.find(x=>x.kind==='dimensions');
  if(!eq(h.compiledSequence,v.sequence)||h.level!==v.level||h.objectName!==v.objectName||h.sourceObjectName!==v.sourceObjectName||h.objectPresent!==v.objectPresent||!eq(f.geometry.objects,v.geometryObjects)||!eq(f.geometry.protectedRects,v.guards)||!eq(p.keys,v.keys)||p.scope!==v.scope||p.operation.title!==v.title||(v.dimension&&dim?.sourceValue!==v.dimension))throw Error('current verifier visible field differs from composed frame '+entry.frame);
 }
 count++;steps.add(out.verified.stepIndex);
}
const result={verified:count,frames:host.frames.length,steps:[...steps].sort((a,b)=>a-b),errors};console.log(JSON.stringify(result,null,2));
if(errors.length||count!==host.frames.length||steps.size!==ir.counts.length)process.exitCode=1;
