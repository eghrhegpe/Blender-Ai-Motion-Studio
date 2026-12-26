#!/usr/bin/env node
/** Optional one-frame Blender GUI proof. Existing pinned V8 overlay only.
 * No new renderer; no generated viewport geometry; no timed-input claim.
 * expected is an independently bound host context from the authorized runner,
 * never synthesized from the receipt, screenshot, course metadata or frame.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {compactHud} from './arachne_hud.mjs';
import {floatingHudOverlay} from './arachne_floating_hud.mjs';
import {verifyGuiEvidence,isTrustedGuiVerification} from './arachne_gui_evidence.mjs';
const require=createRequire(import.meta.url),sha=b=>createHash('sha256').update(b).digest('hex');
const pin='590ad52aaef95db5e66cc5150ce9d190803174a6';
const gitBlob=b=>createHash('sha1').update(Buffer.from('blob '+b.length+'\0')).update(b).digest('hex');

export function renderVerifiedBlenderHud({overlay,verifiedContext,expected,width,height,observedDimensions=null,viewportRegion=null,selectedPixelRect=null}){
 if(!isTrustedGuiVerification(verifiedContext,expected)||expected.software!=='Blender')throw Error('Expected verified matching Blender GUI receipt');
 if(!Number.isInteger(width)||!Number.isInteger(height)||width<640||height<360)throw Error('GUI screenshot extent is too small for complete keycaps');
 const plan={W:width,H:height,fps:24,frames:{length:2},chapters:[],visual:{title:'立方体 · 缩放练习',credit:'Blender',creditX:300,theme:'基础变换'}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,cueIndex:verifiedContext.keys.length-1,op:{title:'均匀缩放',keys:[]}};
 const compact=compactHud(frame,{trustedVerification:verifiedContext,verificationContext:expected,width,step:verifiedContext.step});
 if(compact.evidence.level!=='gui-tested'||compact.frame.op.keys.length!==verifiedContext.keys.length)throw Error('Verified sequence cannot be shown in full');
 if(!viewportRegion||!selectedPixelRect||!Array.isArray(observedDimensions)||observedDimensions.length!==3||observedDimensions.some(v=>!Number.isFinite(v)||v<=0))throw Error('Missing actual screenshot safety bounds or geometry readout');
 const dimension='尺寸 '+observedDimensions.map(v=>Number(v.toFixed(4))).join(' × ')+' m';
 const r=floatingHudOverlay({overlay,frame:compact.frame,render:{grid:[],anchors:{}},plan,hudEvidence:compact.evidence,
  dimension,dimensionBasis:'verified Blender worldVertices bounds (m)',guiProof:true,verifiedContext,verificationContext:expected,targetRect:selectedPixelRect,
  region:viewportRegion,guiHeaderOffset:{x:40,y:118,right:viewportRegion[2]-110}});
 if(!r.popups.some(p=>p.kind==='keys'&&p.mode==='floating-card')||!r.popups.some(p=>p.kind==='dimensions'&&p.mode==='floating-card'))throw Error('Actual proof has no safe popup placement');
 compact.evidence.header=r.header;compact.evidence.operation=r.operation;compact.evidence.popups=r.popups;compact.evidence.visible={...compact.evidence.visible,title:'',keys:[],cue:'',detail:''};
 return {svg:r.svg,hud:compact.evidence};
}
export async function composeVerifiedBlenderHud({receiptBytes,evidenceFiles,expected,screenshotBytes,v8Path}){
 const verifiedContext=verifyGuiEvidence({receiptBytes,evidenceFiles,expected});
 if(!verifiedContext)throw Error('No independently verified matching GUI receipt');
 const receipt=JSON.parse(Buffer.from(receiptBytes).toString('utf8')),image=receipt.steps[0].images?.after;
 if(!image||image.path!=='after.png'||typeof expected.afterSha256!=='string'||image.sha256!==expected.afterSha256||sha(screenshotBytes)!==expected.afterSha256||!Buffer.from(evidenceFiles['after.png']).equals(Buffer.from(screenshotBytes)))
  throw Error('Actual final GUI screenshot digest absent or not bound to receipt and host context');
 const v8bytes=await fs.readFile(v8Path);if(gitBlob(v8bytes)!==pin)throw Error('Wrong V8 overlay Git blob');
 const {overlay}=await import(pathToFileURL(path.resolve(v8Path)));
 const sharp=require('sharp'),meta=await sharp(screenshotBytes).metadata();
 if(meta.format!=='png')throw Error('Expected actual PNG capture');
 if(meta.width<640||meta.height<360)throw Error('GUI screenshot extent is too small for complete keycaps');
 const observed=receipt.steps[0].after,vertices=observed.objects[0].worldVertices;
 const dimensions=[0,1,2].map(k=>Math.max(...vertices.map(v=>v[k]))-Math.min(...vertices.map(v=>v[k])));
 const {width,height}=meta,center=observed.viewportCenter;
 if(!Array.isArray(center)||center.length!==2||!center.every(Number.isFinite)||observed.windowSize[0]!==width||observed.windowSize[1]!==height)throw Error('Receipt screenshot extent mismatch');
 const viewportRegion=[64,240,Math.min(width-32,Math.round(center[0]*2)-32),Math.min(height-120,Math.round(center[1]*2)-68)];
 // Orange selection pixels are a measured exclusion region, NOT a 3D anchor.
 // Only the verified case's central viewport ROI is inspected, not toolbars.
 const rgba=await sharp(screenshotBytes).ensureAlpha().raw().toBuffer();
 let x0=width,y0=height,x1=-1,y1=-1,count=0;
 for(let y=Math.max(150,Math.floor(center[1]-180));y<Math.min(viewportRegion[3],Math.ceil(center[1]+180));y++)
  for(let x=Math.max(70,Math.floor(center[0]-180));x<Math.min(viewportRegion[2],Math.ceil(center[0]+180));x++){
   const i=(y*width+x)*4,[R,G,B]=rgba.subarray(i,i+3);
   if(R>170&&G>55&&G<210&&B<130&&R>1.3*G&&R>1.6*B){x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);count++;}
  }
 if(count<12)throw Error('No measurable selected region in actual screenshot');
 const selectedPixelRect=[x0,y0,x1+1,y1+1];
 const {svg,hud}=renderVerifiedBlenderHud({overlay,verifiedContext,expected,width,height,observedDimensions:dimensions,viewportRegion,selectedPixelRect});
 hud.screenshotExclusion={basis:'orange selected pixels in receipt screenshot central viewport ROI; not model anchor',rect:selectedPixelRect,count};
 // Reuse existing V8 keycap rendering. Original after.png remains independently
 // bound to the GUI receipt. This is a proof overlay still, NOT original GUI footage.
 const layer=await sharp(svg).png().toBuffer();
 const png=await sharp(screenshotBytes).composite([{input:layer}]).png().toBuffer();
 return {png,before:Buffer.from(evidenceFiles['before.png']),evidence:{beforeSha256:sha(evidenceFiles['before.png']),schema:'blender-verified-hud-still-v1',visualSourceGitBlob:pin,receiptSha256:sha(receiptBytes),screenshotSha256:sha(screenshotBytes),overlaySha256:sha(png),width:meta.width,height:meta.height,hud,kind:'actual final GUI screenshot + pinned V8 verified keycap overlay; no historical timing claim'}};
}

async function main(){
 const args=process.argv.slice(2);if(args.length!==5)throw Error('Usage: node blender_verified_hud.mjs receipt.json independent-expected.json after.png lesson-visuals.mjs new-output-directory');
 const [receiptPath,expectedPath,screenshotPath,v8Path,out]=args;
 const output=path.resolve(out);
 const [receiptBytes,expectedBytes,screenshotBytes]=await Promise.all([fs.readFile(receiptPath),fs.readFile(expectedPath),fs.readFile(screenshotPath)]);
 const rawNames=['before.json','after.json','events.json','expected-scale.json','before.png','after.png'];
 const evidenceFiles=Object.fromEntries(await Promise.all(rawNames.map(async name=>[name,await fs.readFile(path.join(path.dirname(receiptPath),name))])));
 const {png,before,evidence}=await composeVerifiedBlenderHud({receiptBytes,evidenceFiles,expected:JSON.parse(expectedBytes),screenshotBytes,v8Path});
 await fs.mkdir(output,{recursive:false});
 await fs.writeFile(path.join(output,'before.png'),before,{flag:'wx'});
 await fs.writeFile(path.join(output,'verified-hud.png'),png,{flag:'wx'});
 await fs.writeFile(path.join(output,'evidence.json'),JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)main().catch(e=>{console.error(e.message);process.exitCode=1;});
