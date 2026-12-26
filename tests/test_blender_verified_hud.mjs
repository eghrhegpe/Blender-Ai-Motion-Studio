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
 const overlay=()=>{called++;return Buffer.from('never');};
 const config={overlay,verifiedContext:verified,expected:good.expected,width:1200,height:800,
  observedDimensions:[.5,.5,.5],viewportRegion:[64,240,958,680],selectedPixelRect:[482,359,509,389]};
 for(const change of [{verifiedContext:{...verified}},{expected:{...good.expected,software:'Arachne'}},{expected:{...good.expected,operation:'S 0.50'}},{width:100},{observedDimensions:null},{selectedPixelRect:null}]){
  assert.throws(()=>renderVerifiedBlenderHud({...config,...change}));
 }
 assert.equal(called,0);
});
test('compose refuses missing raw proof, mismatched image or wrong expected hash before invoking overlay',async()=>{
 await assert.rejects(composeVerifiedBlenderHud({...good,evidenceFiles:{},screenshotBytes:image,v8Path:'/not/read'}),/No independently verified/);
 await assert.rejects(composeVerifiedBlenderHud({...good,screenshotBytes:Buffer.from('not source'),v8Path:'/not/read'}),/screenshot digest/);
 await assert.rejects(composeVerifiedBlenderHud({...good,expected:{...good.expected,afterSha256:'a'.repeat(64)},screenshotBytes:image,v8Path:'/not/read'}));
});
test('exact external V8 overlay receives all verified chip glyphs', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const {svg,hud}=renderVerifiedBlenderHud({overlay,verifiedContext:verified,expected:good.expected,width:1200,height:800,observedDimensions:[.5,.5,.5],viewportRegion:[64,240,958,680],selectedPixelRect:[482,359,509,389]});
 const xml=String(svg);
 for(const key of ['S','0.25','Enter']) assert(xml.includes('>'+key+'</text>'),key);
 assert(!xml.includes('>G</text>'));assert(xml.includes('>均匀缩放 · 已实测</text>'));
 assert.deepEqual(hud.header,{title:'立方体 · 缩放练习',credit:'Blender',theme:'基础变换',operation:'',status:'',keys:[],cue:'',detail:'',value:''});
 assert.deepEqual(hud.operation,{title:'均匀缩放',label:'已实测',basis:'verified GUI receipt'});
 assert.deepEqual(hud.visible.keys,[]);assert.deepEqual(hud.popups.find(p=>p.kind==='keys').keys,['S','0.25','Enter']);
 assert.equal(hud.popups.find(p=>p.kind==='dimensions').value,'尺寸 0.5 × 0.5 × 0.5 m');
 // 1x1 synthetic PNG cannot be rendered as actual GUI screenshot.
 await assert.rejects(composeVerifiedBlenderHud({...good,screenshotBytes:image,v8Path:process.env.V8_OVERLAY_TEST}),/extent is too small/);
});
