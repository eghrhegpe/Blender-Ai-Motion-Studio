#!/usr/bin/env node
/** Real Arachne GUI screenshots ONLY. No native CLI/compiled route and no fake
 * timing or model geometry. Existing exact pinned V8 floating HUD consumes a
 * branded actual UI recording proof. Original screenshot is preserved.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {compactHud,hudTrust} from './arachne_hud.mjs';
import {floatingHudOverlay} from './arachne_floating_hud.mjs';
import {verifyArachneUiRecording,isTrustedGuiVerification} from './arachne_gui_evidence.mjs';
const req=createRequire(import.meta.url),sha=b=>createHash('sha256').update(b).digest('hex');
const pin='590ad52aaef95db5e66cc5150ce9d190803174a6';
const gitBlob=b=>createHash('sha1').update(Buffer.from('blob '+b.length+'\0')).update(b).digest('hex');
export async function composeArachneRecordedUi({packageBytes,expected,runtimeBuildBytes,rustToolBytes,screenshotBytes,v8Path}){
 const v=verifyArachneUiRecording({packageBytes,expected,runtimeBuildBytes,rustToolBytes,screenshotBytes});
 if(!v||!isTrustedGuiVerification(v,expected))throw Error('Expected independently verified native UI recording');
 const visuals=await fs.readFile(v8Path);if(gitBlob(visuals)!==pin)throw Error('Wrong pinned V8 overlay');
 const {overlay}=await import(pathToFileURL(path.resolve(v8Path)));
 const sharp=req('sharp'),meta=await sharp(screenshotBytes).metadata();
 if(meta.format!=='png'||meta.width!==1500||meta.height!==900)throw Error('Only the exact recorded UI screenshot extent is supported');
 // Screenshot-specific conservative exclusion region of the entire visible
 // cardcase, manually measured against both real screenshots (no 3D leader
 // or guessed model anchor); other app viewport toolbars remain unobscured.
 const rotation=v.operationKind==='rotation',translation=v.operationKind==='translation',imported=translation&&!!v.registeredCopy;
 // Rotation capture retains the native N-panel (cursor values): reserve its
 // entire right side as well as the conservative common eyewear model box.
 const targetRect=rotation?[285,315,899,617]:translation?[440,94,736,679]:[250,237,970,634],viewportRegion=rotation?[60,124,840,676]:[60,124,1132,676];
 const plan={W:meta.width,H:meta.height,fps:1,frames:{length:2},chapters:[],visual:{title:rotation||translation?String(expected.displayTitle??'物体变换 · 实测').slice(0,35):'海风卡包 · 实测',credit:imported?'Blender 注册副本':'Arachne',creditX:imported?245:300,theme:imported?'':'实际物体变换'}};
 const stage=expected.screenshotName==='03-moved.png'?'操作完成':expected.screenshotName==='02-keyboard-modal.png'?'确认前态':'操作前态';
 const frame={kind:'operation',index:0,phase:1,confirmed:stage==='操作完成',cueIndex:-1,op:{title:rotation?'绕 3D 游标 Z 旋转':translation?'沿 '+v.userAxis+' 移动':'沿 Y 移动',keys:[]}};
 const compact=compactHud(frame,{nativeSource:false,trustedVerification:v,verificationContext:expected,width:meta.width,step:v.step});
 if(compact.evidence.level!=='gui-tested'||compact.frame.op.keys.length!==v.keys.length)throw Error('Actual recording keys not displayed in full');
 // Same HUD helper as Blender GUI proof. Scope must remain recorded-ui,
 // never the nativeSource path or a generic CLI operation.
 const h=floatingHudOverlay({overlay,frame:compact.frame,render:{grid:[],anchors:{}},plan,hudEvidence:compact.evidence,
  dimension:rotation?'Z '+(v.angleDegrees>0?'+':'')+String(v.angleDegrees)+'° · '+v.objectIds.length+' 件':translation?v.userAxis+' '+(v.amountMeters>0?'+':'')+Number((v.amountMeters*1000).toFixed(3))+' mm · '+v.objectIds.length+' 件':'Y +'+String(Number((-v.deltaMeters[2]*1000).toFixed(3)))+' mm',
  dimensionBasis:rotation?'actual global Z cursor rotation, GLTF +Y fixed axis; exact targets and world mesh verified':translation?'actual Arachne world '+v.userAxis+' rigid translation; exact targets and GLTF world mesh verified':'actual Arachne world Y translation, GLTF -Z world mesh delta verified',
  guiProof:true,verifiedContext:v,verificationContext:expected,recordedUiScreenshotSha256:sha(screenshotBytes),targetRect,groupRect:[50,98,250,140],
  region:viewportRegion,guiHeaderOffset:imported?{x:60,y:146,right:420}:{x:320,y:72,right:rotation?800:1110}});
 if(!h.popups.some(p=>p.kind==='keys'&&p.mode==='floating-card')||!h.popups.some(p=>p.kind==='dimensions'&&p.mode==='floating-card'))throw Error('No safe visible recorded UI popup placement '+JSON.stringify(h.popups));
 const layer=await sharp(h.svg).png().toBuffer(),png=await sharp(screenshotBytes).composite([{input:layer}]).png().toBuffer();
 const control=hudTrust({nativeSource:true,trustedVerification:v,verificationContext:expected});
 if(control.level!=='procedural'||control.keys.length)throw Error('Native CLI source may not consume recorded UI brand');
 const evidence={schema:'bams-arachne-recorded-ui-hud-v1',sourceKind:'recorded-ui',software:'Arachne',screenshotStage:stage,
  actualFrameSha256:sha(screenshotBytes),compositeSha256:sha(png),visualSourceGitBlob:pin,sourceArchiveSha256:v.sourceArchiveSha256,
  evidencePackageSha256:v.evidenceSha256,verifiedOperation:v,hasHistoricalTiming:false,
  operation:h.operation,popups:h.popups,targetExclusion:{basis:'conservative manually inspected screenshot model bounding rectangle; not a 3D anchor',rect:targetRect},header:h.header,
  ...(imported?{sourceViewportLimitation:'original GUI viewport already clips lower subassembly; HUD does not crop or alter it',originalAuthoring:'Blender only; registration UV added on isolated copy; actual verification covers one Arachne move'}:{}),width:meta.width,height:meta.height,nativeCliControl:control.level,kind:'actual Arachne GUI screenshot + authentic V8 verified floating cards; no interpolated video'};
 return {png,svg:h.svg,evidence};
}
async function main(){
 const args=process.argv.slice(2);if(args.length!==7)throw Error('usage: node arachne_verified_ui_hud.mjs <authorized package.zip> <independent host.json> <actual source screenshot.png> <official build-info.json> <official Rust tool binary> <pinned visuals.mjs> <new output dir>');
 const [pkg,host,screenshot,build,rust,v8Path,out]=args;
 const [packageBytes,hostBytes,screenshotBytes,runtimeBuildBytes,rustToolBytes]=await Promise.all([pkg,host,screenshot,build,rust].map(p=>fs.readFile(p)));
 const expected=JSON.parse(hostBytes),v=await composeArachneRecordedUi({packageBytes,expected,runtimeBuildBytes,rustToolBytes,screenshotBytes,v8Path});
 await fs.mkdir(out);await fs.writeFile(path.join(out,'recorded-ui-original.png'),screenshotBytes,{flag:'wx'});await fs.writeFile(path.join(out,'verified-ui.png'),v.png,{flag:'wx'});await fs.writeFile(path.join(out,'verified-ui.svg'),v.svg,{flag:'wx'});await fs.writeFile(path.join(out,'evidence.json'),JSON.stringify(v.evidence,null,2)+'\n',{flag:'wx'});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)main().catch(e=>{console.error(e.message);process.exitCode=1;});
