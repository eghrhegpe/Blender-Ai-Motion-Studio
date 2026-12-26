/** Opt-in actual source package verification. No fixtures may claim real GUI. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {verifyArachneUiRecording,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
import {hudTrust} from '../scripts/arachne_hud.mjs';
const [pkg,host,frame,build,rust,mutants]=process.argv.slice(2),read=p=>fs.readFileSync(p),sha=b=>createHash('sha256').update(b).digest('hex');
if(!mutants)throw Error('Expected actual recording package, independent host, screenshot, official build info, actual Rust tool and mutant directory');
const expected=JSON.parse(read(host)),packageBytes=read(pkg),screenshotBytes=read(frame),runtimeBuildBytes=read(build),rustToolBytes=read(rust),base={packageBytes,expected,screenshotBytes,runtimeBuildBytes,rustToolBytes};
const v=verifyArachneUiRecording(base);assert(v&&isTrustedGuiVerification(v,expected));
assert(!isTrustedGuiVerification(JSON.parse(JSON.stringify(v)),expected));
assert(!isTrustedGuiVerification(v,{...expected}));
assert.equal(hudTrust({nativeSource:true,trustedVerification:v,verificationContext:expected}).level,'procedural');
assert.equal(hudTrust({trustedVerification:v,verificationContext:expected}).level,'gui-tested');
console.log('actual branded package accepted; JSON/context clones and native CLI upgrade rejected');
const variants=[
 ['wrong package digest',{expected:{...expected,packageSha256:'0'.repeat(64)}}],
 ['wrong runtime bytes',{runtimeBuildBytes:Buffer.from('{}')}],
 ['wrong Rust executable',{rustToolBytes:Buffer.from('fake')}],
 ['wrong source archive',{expected:{...expected,sourceArchiveSha256:'0'.repeat(64)}}],
 ['wrong target object',{expected:{...expected,objectId:6}}],
 ['wrong actual input',{expected:{...expected,operation:'G Y 0.05 Enter'}}],
 ['wrong screenshot stage',{expected:{...expected,screenshotName:'02-keyboard-modal.png'}}]
];
for(const [label,input] of variants){assert.equal(verifyArachneUiRecording({...base,...input}),null);console.log('rejected',label);}
for(const file of fs.readdirSync(mutants).filter(n=>n.endsWith('.zip')).sort()){
 const bytes=read(path.join(mutants,file));
 // Negative control intentionally supplies a freshly rehashed independent host
 // context; semantic and geometry checks must still reject.
 assert.equal(verifyArachneUiRecording({...base,packageBytes:bytes,expected:{...expected,packageSha256:sha(bytes)}}),null);
 console.log('rejected rehashed semantic mutant',file);
}
console.log('nodes',v.nodeCount,'vertices',v.vertexCount,'world error',v.maxWorldErrorMeters,'keys',v.keys.join(' '));
