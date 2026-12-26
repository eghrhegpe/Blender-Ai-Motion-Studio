import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {verifyGuiEvidence} from '../scripts/arachne_gui_evidence.mjs';
import {renderVerifiedBlenderHud,composeVerifiedBlenderHud} from '../scripts/blender_verified_hud.mjs';
import {fixture,pack} from './gui_fixture.mjs';
const {receipt,context,image}=fixture(),good=pack(receipt,context,image),verified=verifyGuiEvidence(good);
assert(verified,'synthetic contract fixture verification');
test('actual HUD entrypoint receives only branded exact input; fixture tests are not real GUI proof',()=>{
 let called=0;
 const overlay=(frame,render,plan)=>{
  called++;assert.deepEqual(frame.op.keys,['S','0.25','Enter']);assert.equal(frame.op.status,'已实测');assert.equal(frame.cueIndex,2);
  return Buffer.from('fixture-only');
 };
 const config={overlay,verifiedContext:verified,expected:good.expected,width:1200,height:800};
 const r=renderVerifiedBlenderHud(config);assert.equal(r.hud.verificationSha256,good.expected.receiptSha256);
 assert.equal(called,1);
 for(const change of [{verifiedContext:{...verified}},{expected:{...good.expected,software:'Arachne'}},{expected:{...good.expected,operation:'S 0.50'}},{width:100}]){
  assert.throws(()=>renderVerifiedBlenderHud({...config,...change}));
 }
 assert.equal(called,1);
});
test('compose refuses missing raw proof, mismatched image or wrong expected hash before invoking overlay',async()=>{
 await assert.rejects(composeVerifiedBlenderHud({...good,evidenceFiles:{},screenshotBytes:image,v8Path:'/not/read'}),/No independently verified/);
 await assert.rejects(composeVerifiedBlenderHud({...good,screenshotBytes:Buffer.from('not source'),v8Path:'/not/read'}),/screenshot digest/);
 await assert.rejects(composeVerifiedBlenderHud({...good,expected:{...good.expected,afterSha256:'a'.repeat(64)},screenshotBytes:image,v8Path:'/not/read'}));
});
test('exact external V8 overlay receives all verified chip glyphs', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const {svg,hud}=renderVerifiedBlenderHud({overlay,verifiedContext:verified,expected:good.expected,width:1200,height:800});
 const xml=String(svg);
 for(const key of ['S','0.25','Enter']) assert(xml.includes('>'+key+'</text>'),key);
 assert(!xml.includes('>G</text>'));assert(xml.includes('>已实测</text>'));
 assert.deepEqual(hud.visible.keys,['S','0.25','Enter']);
 // 1x1 synthetic PNG cannot be rendered as actual GUI screenshot.
 await assert.rejects(composeVerifiedBlenderHud({...good,screenshotBytes:image,v8Path:process.env.V8_OVERLAY_TEST}),/extent is too small/);
});
