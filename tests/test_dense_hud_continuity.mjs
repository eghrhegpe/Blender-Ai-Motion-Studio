/** Real adjacent-frame preference is never geometry authority. */
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {composeBamsRawFrame} from '../scripts/blender_dsl_floating_hud.mjs';
const root=process.env.BAMS_CONTINUOUS_PROOF,visuals=process.env.BAMS_V8_VISUALS;
const skip=!(root&&visuals);
test('adjacent preference holds fixed safe rail, rejects covered prior rectangle and stale frames',{skip},async()=>{
 const host=JSON.parse(fs.readFileSync(path.join(root,'trusted-host-manifest.json')));
 const shared=Object.fromEntries(Object.entries(host.files).map(([k,p])=>[k,fs.readFileSync(path.resolve(root,p))]));
 const {overlay}=await import(pathToFileURL(path.resolve(visuals)));
 const frame=2906,entry=host.frames.find(e=>e.frame===frame),stem=n=>'frame-'+String(n).padStart(6,'0'),raw=path.join(root,'raw',stem(frame));
 const input={overlay,...shared,factsBytes:fs.readFileSync(raw+'.json'),rawBytes:fs.readFileSync(raw+'.raw.png'),compiledStepBytes:fs.readFileSync(raw+'.compiled-step.json'),expected:{...host.expected,...entry.expected}};
 const last=JSON.parse(fs.readFileSync(path.join(root,'shared-stable',stem(frame-1)+'.json')));
 const panel=e=>e.hud.popups.find(p=>p.kind==='keys');
 const actual=await composeBamsRawFrame({...input,previousFrameEvidence:last});
 assert.equal(panel(actual.evidence).layout,'compact-horizontal-rail');
 assert.deepEqual(panel(actual.evidence).rect,panel(last).rect);
 const fake=structuredClone(last);
 panel(fake).rect=[100,350,610,388]; // exactly same dimensions, but inside true projected model
 const safe=await composeBamsRawFrame({...input,previousFrameEvidence:fake});
 assert.notDeepEqual(panel(safe.evidence).rect,panel(fake).rect);
 assert.deepEqual(panel(safe.evidence).rect,panel(last).rect);
 const stale=structuredClone(last);stale.sourceFrame-=1;
 const independent=await composeBamsRawFrame(input);
 const notAdjacent=await composeBamsRawFrame({...input,previousFrameEvidence:stale});
 assert.equal(panel(independent.evidence).layout,'compact-side-rail');
 assert.deepEqual(notAdjacent.png,independent.png);
});
