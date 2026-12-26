import fs from 'node:fs/promises';
import path from 'node:path';
import {composeBamsRawFrame} from './blender_dsl_floating_hud.mjs';
import {prepareCompiledBamsSource,verifyCompiledBamsEvidence} from './bams_compiled_evidence.mjs';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {isTrustedScopedGuiOperation,verifyScopedGuiOperation} from './hex_cup_gui_bridge.mjs';
const [expectedHostSha256,root,capture,out,v8Path,binaryPath]=process.argv.slice(2);
if(!binaryPath)throw Error('usage: node local_scoped_gui_experiment.mjs <host sha256> <gui proof dir> <capture dir> <new output dir> <pinned visuals.mjs> <actual Blender binary>');
const v8=await fs.readFile(v8Path);
if(createHash('sha1').update(Buffer.from('blob '+v8.length+'\0')).update(v8).digest('hex')!=='590ad52aaef95db5e66cc5150ce9d190803174a6')throw Error('Wrong V8 visual source');
const {overlay}=await import(pathToFileURL(path.resolve(v8Path)));
const read=p=>fs.readFile(p);
async function loadGuiInput(root,expectedHostSha256){
 const hostBytes=await read(path.join(root,'trusted-host.json')),guiHost=JSON.parse(hostBytes);
 const receiptBytes=await read(path.join(root,'gui-proof.json'));
 const sourceFiles=Object.fromEntries(await Promise.all(Object.keys(guiHost.sourceSha256).map(async k=>[k,await read(path.join(root,'source',k))])));
 const legacy=guiHost.schema==='bams.experimental.hex-cup-gui-host.v1',positiveDir=legacy?'positive3':'positive',negativeDir=legacy?'negative3':'negative',frozen=legacy?'step8.blend':'before.blend';
 const evidenceNames=[...Object.keys(guiHost.runnerSha256),...Object.keys(guiHost.referenceSha256),frozen,...[positiveDir,negativeDir].flatMap(d=>['before.json','after.json','events.json','before.png','after.png'].map(f=>d+'/'+f))];
 const evidenceFiles=Object.fromEntries(await Promise.all(evidenceNames.map(async k=>[k,await read(path.join(root,k))])));
 return {guiHost,positiveDir,negativeDir,frozen,guiInput:{hostBytes,expectedHostSha256,receiptBytes,sourceFiles,evidenceFiles,binaryBytes:await read(binaryPath)}};
}
const {guiHost,positiveDir,negativeDir,frozen,guiInput:hexGuiInput}=await loadGuiInput(root,expectedHostSha256);
const {hostBytes,receiptBytes,evidenceFiles,sourceFiles,binaryBytes}=hexGuiInput;
const [otherGuiRoot,otherHostSha]=process.argv.slice(8);
const other=otherGuiRoot&&otherHostSha?await loadGuiInput(otherGuiRoot,otherHostSha):null;
const host=JSON.parse(await read(capture+'/trusted-host-manifest.json'));
const shared=Object.fromEntries(await Promise.all(Object.entries(host.files).map(async ([key,p])=>[key,await read(p).catch(()=>read(path.join(capture,'inputs',path.basename(p))))])));
const prep=prepareCompiledBamsSource(shared,host.expected);if(!prep.context)throw Error(prep.reason);
await fs.mkdir(out,{recursive:false});const manifest=[];
for(const entry of host.frames){
 const n='frame-'+String(entry.frame).padStart(6,'0');
 const [factsBytes,rawBytes,compiledStepBytes]=await Promise.all(['.json','.raw.png','.compiled-step.json'].map(s=>read(capture+'/raw/'+n+s)));
 const base={overlay,...shared,factsBytes,rawBytes,compiledStepBytes,sourceContext:prep.context,expected:{...host.expected,...entry.expected}};
 const v=await composeBamsRawFrame({...base,scopedGuiInput:hexGuiInput});
 if(v.evidence.hud.label!=='已实测'||!v.evidence.hud.popups.some(p=>p.kind==='keys'&&p.mode==='floating-card'&&p.displayLabel.includes('已实测')))throw Error('GUI proof not visible');
 await fs.writeFile(out+'/'+n+'.png',v.png);await fs.writeFile(out+'/'+n+'.svg',v.svg);await fs.writeFile(out+'/'+n+'.json',JSON.stringify(v.evidence,null,2));
 manifest.push(v.evidence);
 if(entry===host.frames[0]){
  const compiled=verifyCompiledBamsEvidence(base).verified;
  const exact=verifyScopedGuiOperation({...hexGuiInput,...base,compiledContext:compiled});
  const second=verifyCompiledBamsEvidence(base).verified;
  if(!exact||!second||second===compiled||!isTrustedScopedGuiOperation(exact,compiled)||isTrustedScopedGuiOperation(JSON.parse(JSON.stringify(exact)),compiled)||isTrustedScopedGuiOperation(exact,{...compiled})||isTrustedScopedGuiOperation(exact,second))throw Error('brand is not correctly scoped');
  console.log('actual brand accepted; JSON roundtrip, copied and independently reverified frame contexts rejected');
  // A rehashed receipt and host anchor cannot bless the wrong actual XTEST
  // sequence: deliberately replace positive UI events with the genuine wrong
  // parameter/route events and rehash all enclosing control bytes.
  const sha=b=>createHash('sha256').update(b).digest('hex');
  const actualEvents=JSON.parse(evidenceFiles[positiveDir+'/events.json']),wrongEvents=JSON.parse(evidenceFiles[negativeDir+'/events.json']);
  const forgedEvents=Buffer.from(JSON.stringify(wrongEvents.map((e,i)=>({...e,monoNs:actualEvents[i].monoNs,completedNs:actualEvents[i].completedNs})))),forgedReceipt=JSON.parse(receiptBytes),forgedHost=JSON.parse(hostBytes);
  forgedReceipt.positive.evidenceSha256['events.json']=sha(forgedEvents);
  const forgedReceiptBytes=Buffer.from(JSON.stringify(forgedReceipt));
  forgedHost.receiptSha256=sha(forgedReceiptBytes);
  const forgedHostBytes=Buffer.from(JSON.stringify(forgedHost));
  const wrong=verifyScopedGuiOperation({...hexGuiInput,...base,compiledContext:compiled,expectedHostSha256:sha(forgedHostBytes),hostBytes:forgedHostBytes,receiptBytes:forgedReceiptBytes,evidenceFiles:{...evidenceFiles,[positiveDir+'/events.json']:forgedEvents}});
  if(wrong)throw Error('rehash of wrong actual event accepted');console.log('wrong-route keysyms from actual negative run rejected after timestamp normalization and digest updates');
  if(other){
   const rejected=verifyScopedGuiOperation({...other.guiInput,...base,compiledContext:compiled});
   if(rejected)throw Error('independently anchored other-course GUI proof accepted');
   console.log('independently anchored other-course GUI proof rejected');
  }
  const baseline=await composeBamsRawFrame(base);
  if(baseline.evidence.hud.label!=='等效推导'||baseline.evidence.hud.verifiedGuiScope)throw Error('absent GUI input upgraded trust');
  console.log('same actual frame without GUI input remains 等效推导');
  for(const [name,mut] of [['wrong host digest',{expectedHostSha256:'0'.repeat(64)}],['wrong binary digest',{binaryBytes:Buffer.from('wrong')}],['mutated event',{evidenceFiles:{...evidenceFiles,[positiveDir+'/events.json']:Buffer.from('[]')}}],['wrong frozen input',{evidenceFiles:{...evidenceFiles,[frozen]:Buffer.from('fake')}}],['wrong source',{sourceFiles:{...sourceFiles,'engine/export.py':Buffer.from('fake')}}],['wrong reference',{evidenceFiles:{...evidenceFiles,['reference-'+guiHost.step+'.json']:Buffer.from('{}')}}],['serialized proof',{receiptBytes:Buffer.from(JSON.stringify({result:'pass',actualInput:true}))}]]) {
   let rejected=false;try{await composeBamsRawFrame({...base,scopedGuiInput:{...hexGuiInput,...mut}});}catch{rejected=true;}if(!rejected)throw Error('negative accepted '+name);console.log('negative rejected:',name);
  }
 }
 console.log(n,v.evidence.hud.label,v.evidence.hud.verifiedGuiScope.maximumVertexErrorM,v.evidence.hud.popups.map(p=>[p.kind,p.mode,p.displayLabel]));
}
await fs.writeFile(out+'/manifest.json',JSON.stringify(manifest,null,2));
