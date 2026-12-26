import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {verifyArachneUiRecording,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
import {hudTrust} from '../scripts/arachne_hud.mjs';
const [pkg,host,frame,build,rust,mutants,otherPkg,otherHost]=process.argv.slice(2),read=p=>fs.readFileSync(p),sha=b=>createHash('sha256').update(b).digest('hex');
if(!otherHost)throw Error('Expected actual package, independent host, screenshot, official build/Rust tool, mutant directory and independently authorized opposite package+host');
const expected=JSON.parse(read(host)),packageBytes=read(pkg),screenshotBytes=read(frame),runtimeBuildBytes=read(build),rustToolBytes=read(rust),base={packageBytes,expected,screenshotBytes,runtimeBuildBytes,rustToolBytes};
const v=verifyArachneUiRecording(base);assert(['rotation','translation'].includes(v?.operationKind)&&isTrustedGuiVerification(v,expected));
assert(!isTrustedGuiVerification(JSON.parse(JSON.stringify(v)),expected));
assert(!isTrustedGuiVerification(v,{...expected}));
assert.equal(hudTrust({nativeSource:true,trustedVerification:v,verificationContext:expected}).level,'procedural');
assert.equal(hudTrust({trustedVerification:v,verificationContext:expected}).level,'gui-tested');
console.log('actual brand accepted, old nativeSource remains procedural; serialized/context clones rejected');
for(const [label,input] of [
 ['wrong package digest',{expected:{...expected,packageSha256:'0'.repeat(64)}}],
 ['wrong target subset',{expected:{...expected,objectIds:expected.objectIds.slice(0,1)}}],
 ['wrong input',{expected:{...expected,operation:'R Z 15 Enter'}}],
 ['wrong screenshot phase',{expected:{...expected,screenshotName:'02-keyboard-modal.png'}}],
 ['other independently authorized direction',{packageBytes:read(otherPkg),expected:JSON.parse(read(otherHost))}]
]){assert.equal(verifyArachneUiRecording({...base,...input}),null);console.log('rejected',label);}
for(const file of fs.readdirSync(mutants).filter(n=>n.endsWith('.zip')).sort()){
 const bytes=read(path.join(mutants,file));assert.equal(verifyArachneUiRecording({...base,packageBytes:bytes,expected:{...expected,packageSha256:sha(bytes)}}),null);console.log('rejected rehashed semantic mutant',file);
}
console.log('actual operation',v.operation,'nodes',v.nodeCount,'vertices',v.vertexCount,'world error',v.maxWorldErrorMeters,'normal error',v.maxNormalError,'axis error',v.axisErrorMeters,'prefix operations',v.prefixOperations,'cursor',v.userCursorMeters);
