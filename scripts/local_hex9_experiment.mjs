import fs from 'node:fs/promises';
import path from 'node:path';
import {composeBamsRawFrame} from './blender_dsl_floating_hud.mjs';
import {prepareCompiledBamsSource,verifyCompiledBamsEvidence} from './bams_compiled_evidence.mjs';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {isTrustedHexCupGuiStep9,verifyHexCupGuiStep9} from './hex_cup_gui_bridge.mjs';
const [expectedHostSha256,root,capture,out,v8Path,binaryPath]=process.argv.slice(2);
if(!binaryPath)throw Error('usage: node local_hex9_experiment.mjs <host sha256> <gui proof dir> <capture dir> <new output dir> <pinned visuals.mjs> <actual Blender binary>');
const v8=await fs.readFile(v8Path);
if(createHash('sha1').update(Buffer.from('blob '+v8.length+'\0')).update(v8).digest('hex')!=='590ad52aaef95db5e66cc5150ce9d190803174a6')throw Error('Wrong V8 visual source');
const {overlay}=await import(pathToFileURL(path.resolve(v8Path)));
const read=p=>fs.readFile(p);
const hostBytes=await read(root+'/trusted-host.json'),guiHost=JSON.parse(hostBytes);
if(!expectedHostSha256)throw Error('provide independent trusted host digest');
const receiptBytes=await read(root+'/gui-proof.json');
const sourceFiles=Object.fromEntries(await Promise.all(Object.keys(guiHost.sourceSha256).map(async k=>[k,await read(path.join(root,'source',k))])));
const evidenceNames=[...Object.keys(guiHost.runnerSha256),...Object.keys(guiHost.referenceSha256),'step8.blend',...['positive3','negative3'].flatMap(d=>['before.json','after.json','events.json','before.png','after.png'].map(f=>d+'/'+f))];
const evidenceFiles=Object.fromEntries(await Promise.all(evidenceNames.map(async k=>[k,await read(path.join(root,k))])));
const binaryBytes=await read(binaryPath);
const hexGuiInput={hostBytes,expectedHostSha256,receiptBytes,sourceFiles,evidenceFiles,binaryBytes};
const host=JSON.parse(await read(capture+'/trusted-host-manifest.json'));
const shared=Object.fromEntries(await Promise.all(Object.entries(host.files).map(async ([key,p])=>[key,await read(p).catch(()=>read(path.join(capture,'inputs',path.basename(p))))])));
const prep=prepareCompiledBamsSource(shared,host.expected);if(!prep.context)throw Error(prep.reason);
await fs.mkdir(out,{recursive:false});const manifest=[];
for(const entry of host.frames){
 const n='frame-'+String(entry.frame).padStart(6,'0');
 const [factsBytes,rawBytes,compiledStepBytes]=await Promise.all(['.json','.raw.png','.compiled-step.json'].map(s=>read(capture+'/raw/'+n+s)));
 const base={overlay,...shared,factsBytes,rawBytes,compiledStepBytes,sourceContext:prep.context,expected:{...host.expected,...entry.expected}};
 const v=await composeBamsRawFrame({...base,hexGuiInput});
 if(v.evidence.hud.label!=='已实测'||!v.evidence.hud.popups.some(p=>p.kind==='keys'&&p.mode==='floating-card'&&p.displayLabel.includes('已实测')))throw Error('GUI proof not visible');
 await fs.writeFile(out+'/'+n+'.png',v.png);await fs.writeFile(out+'/'+n+'.svg',v.svg);await fs.writeFile(out+'/'+n+'.json',JSON.stringify(v.evidence,null,2));
 manifest.push(v.evidence);
 if(entry===host.frames[0]){
  const compiled=verifyCompiledBamsEvidence(base).verified;
  const exact=verifyHexCupGuiStep9({...hexGuiInput,...base,compiledContext:compiled});
  const second=verifyCompiledBamsEvidence(base).verified;
  if(!exact||!second||second===compiled||!isTrustedHexCupGuiStep9(exact,compiled)||isTrustedHexCupGuiStep9(JSON.parse(JSON.stringify(exact)),compiled)||isTrustedHexCupGuiStep9(exact,{...compiled})||isTrustedHexCupGuiStep9(exact,second))throw Error('brand is not correctly scoped');
  console.log('actual brand accepted; JSON roundtrip, copied and independently reverified frame contexts rejected');
  for(const [name,mut] of [['wrong host digest',{expectedHostSha256:'0'.repeat(64)}],['wrong binary digest',{binaryBytes:Buffer.from('wrong')}],['mutated event',{evidenceFiles:{...evidenceFiles,'positive3/events.json':Buffer.from('[]')}}],['wrong frozen input',{evidenceFiles:{...evidenceFiles,'step8.blend':Buffer.from('fake')}}],['wrong source',{sourceFiles:{...sourceFiles,'engine/export.py':Buffer.from('fake')}}],['wrong reference',{evidenceFiles:{...evidenceFiles,'reference-9.json':Buffer.from('{}')}}],['serialized proof',{receiptBytes:Buffer.from(JSON.stringify({result:'pass',actualInput:true}))}]]) {
   let rejected=false;try{await composeBamsRawFrame({...base,hexGuiInput:{...hexGuiInput,...mut}});}catch{rejected=true;}if(!rejected)throw Error('negative accepted '+name);console.log('negative rejected:',name);
  }
 }
 console.log(n,v.evidence.hud.label,v.evidence.hud.verifiedGuiScope.maximumVertexErrorM,v.evidence.hud.popups.map(p=>[p.kind,p.mode,p.displayLabel]));
}
await fs.writeFile(out+'/manifest.json',JSON.stringify(manifest,null,2));
