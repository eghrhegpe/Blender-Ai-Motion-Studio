#!/usr/bin/env node
/** Composite one or a batch of real BAMS GPU RGB frames with shared pinned V8 HUD.
 * Source evidence is supplied by a controlled exporter and independently bound
 * host manifest. No GUI receipt, button animation, generated alpha, geometry
 * interpolation, or source camera changes are introduced here.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {verifyCompiledBamsEvidence,prepareCompiledBamsSource} from './bams_compiled_evidence.mjs';
import {floatingHudOverlay} from './arachne_floating_hud.mjs';
import {verifyScopedGuiOperation} from './hex_cup_gui_bridge.mjs';
import {makeMeasuredHudBackdrop,HUD_SCRIM,resolveStaticHeaderPlan} from './arachne_hud_backdrop.mjs';
const require=createRequire(import.meta.url),sha=b=>createHash('sha256').update(b).digest('hex');
const gitBlob=b=>createHash('sha1').update(Buffer.from('blob '+b.length+'\0')).update(b).digest('hex');
const pin='590ad52aaef95db5e66cc5150ce9d190803174a6';
// Protect the actual source guide line, not a guessed projected rectangle.
// The native renderer emits these exact solid RGB axis colours only during
// active axis-constrained transforms; a per-row span is conservative even
// if more than one same-colour source pixel occurs on a row.
function sourceGuideOccupancy(rgb,width,height,facts){
 const step=facts.step,q=facts.actualPhase;
 const palette={X:[245,97,120],Y:[150,214,97],Z:[93,170,255]};
 const axis=step?.args?.[0],color=palette[axis];
 if(!['G','S','D','R'].includes(step?.op)||step.args.length!==2||!(q>.18&&q<1.8)||!color)return {occupied:null,pixels:0};
 const lo=new Int32Array(height).fill(width),hi=new Int32Array(height).fill(-1);let pixels=0;
 for(let y=0;y<height;y++)for(let x=0;x<width;x++){
  const k=(y*width+x)*3;
  if(rgb[k]===color[0]&&rgb[k+1]===color[1]&&rgb[k+2]===color[2]){lo[y]=Math.min(lo[y],x);hi[y]=x;pixels++;}
 }
 const occupied=p=>{const margin=7,l=Math.max(0,Math.floor(p[0])-margin),r=Math.min(width-1,Math.ceil(p[2])+margin),t=Math.max(0,Math.floor(p[1])-margin),b=Math.min(height-1,Math.ceil(p[3])+margin);
  for(let y=t;y<=b;y++)if(lo[y]<=r&&hi[y]>=l)return true;return false;};
 return {occupied:pixels?occupied:null,pixels,axis};
}
export async function composeBamsRawFrame({overlay,rawBytes,factsBytes,courseBytes,compiledBytes,compiledStepBytes,meshBytes,topologyBytes,rendererBytes,sceneBytes,lessonIrBytes,expected,sourceContext=null,headerCache=null,hexGuiInput=null,scopedGuiInput=null,previousFrameEvidence=null}){
 const result=verifyCompiledBamsEvidence({rawBytes,factsBytes,courseBytes,compiledBytes,compiledStepBytes,meshBytes,topologyBytes,rendererBytes,sceneBytes,lessonIrBytes,expected,sourceContext});
 if(!result.verified)throw Error('BAMS derived-route proof failed: '+result.reason);
 if(hexGuiInput&&scopedGuiInput)throw Error('Conflicting scoped GUI inputs');
 const guiInput=scopedGuiInput??hexGuiInput;
 const v=result.verified,hexGuiProof=guiInput?verifyScopedGuiOperation({...guiInput,rawBytes,factsBytes,courseBytes,compiledBytes,compiledStepBytes,topologyBytes,compiledContext:v}):null;
 if(guiInput&&!hexGuiProof)throw Error('Scoped real GUI proof refused');
 const facts=JSON.parse(factsBytes),sharp=require('sharp'),meta=await sharp(rawBytes).metadata();
 if(meta.format!=='png'||meta.channels!==3||meta.hasAlpha||meta.width!==v.width||meta.height!==v.height)throw Error('Expected exact camera RGB capture, not generated alpha');
 const rgb=await sharp(rawBytes).raw().toBuffer();if(sha(rgb)!==facts.source.rawPixelSha256)throw Error('RGB pixel digest mismatch');
 const W=v.width,H=v.height;
 if(!Number.isInteger(H))throw Error('Logical HUD extent must preserve capture aspect exactly');
 const timing=facts.timing;
 if(!Number.isInteger(timing.frame)||timing.frame<0||!Number.isInteger(timing.totalFrames)||timing.frame>=timing.totalFrames||!Number.isFinite(timing.fps)||timing.fps<=0)throw Error('Invalid original timeline');
 let plan={W,H,fps:timing.fps,frames:{length:timing.totalFrames},chapters:facts.course.chapters,
  visual:{title:v.courseTitle,credit:'Blender · BAMS',creditX:Math.min(320,Math.max(155,50+Array.from(v.courseTitle).length*28)),theme:'网格造形 / 建模练习'}};
 const layoutKey='layout:'+JSON.stringify([plan.visual,W,H]);
 let layout=headerCache?.get(layoutKey);
 if(!layout){layout=await resolveStaticHeaderPlan({sharp,overlay,plan});headerCache?.set(layoutKey,layout);}
 // The cached layout only supplies static visual coordinates. Keep the
 // original timeline for this frame, including chapter positions.
 plan={...plan,visual:layout.plan.visual};
 const frame={kind:'operation',index:timing.frame,phase:facts.step.chapter,confirmed:false,cueIndex:-1,active:null,op:{title:v.title,status:v.label,keys:[],cue:v.detailVisibility?.status==='suppressed'?'特写暂不可见':'',detail:'',value:''}};
 const guide=sourceGuideOccupancy(rgb,W,H,facts);
 const previous=previousFrameEvidence;
 const priorRail=previous?.sourceFrame===timing.frame-1&&previous.sourceStep===v.stepIndex&&!guiInput?
  previous.hud.popups.find(p=>p.kind==='keys'&&p.layout==='compact-horizontal-rail'):null;
 const h=floatingHudOverlay({overlay,frame,render:{grid:[],anchors:{}},plan,hudEvidence:{level:v.level},compiledContext:v,hexGuiProof,region:[24,118,W-24,H-54],occupied:guide.occupied,preferredHorizontalRail:priorRail?.rect??null});
 const svg=await sharp(h.svg).resize(v.width,v.height,{fit:'fill'}).png().toBuffer();
 const headerKey=JSON.stringify([plan.visual,W,H]);
 let measured=headerCache?.get(headerKey);
 if(!measured){measured=await makeMeasuredHudBackdrop({sharp,overlay,floating:h,render:{grid:[],anchors:{}},plan,width:v.width,height:v.height});headerCache?.set(headerKey,measured);}
 // Use actual emitted text palette (not alpha-edge colors) against the entire
 // measured glyph-box RGB, a conservative contrast floor. Apply the existing
 // content-bounded profile only if the original dark canvas needs it.
 const colors=[...String(measured.headerSvg).matchAll(/<text [^>]*fill="#([0-9a-fA-F]{6})"/g)].map(m=>m[1].match(/../g).map(c=>parseInt(c,16)));
 if(!colors.length)throw Error('Missing actual header text palette');
 const lum=a=>a.map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],0);
 const contrast=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05),lums=[...new Set(colors.map(lum))];
 let minBefore=Infinity,minIfApplied=Infinity;
 for(const [l,t,r,b] of measured.evidence.boxes)for(let y=t;y<=b;y++)for(let x=l;x<=r;x++){
  const p=(y*v.width+x),base=[...rgb.subarray(p*3,p*3+3)],alpha=measured.layer.input[p*4+3],paint=base.map((c,i)=>Math.round((HUD_SCRIM.rgb[i]*alpha+c*(255-alpha))/255));
  const lb=lum(base),lp=lum(paint);
  for(const lc of lums){minBefore=Math.min(minBefore,contrast(lb,lc));minIfApplied=Math.min(minIfApplied,contrast(lp,lc));}
 }
 const applied=minBefore<4.5;if(applied&&minIfApplied<4.5)throw Error('Measured header still below contrast floor');
 const headerBackdrop={...measured.evidence,applied,minBefore,minAfter:applied?minIfApplied:minBefore,affectedPixels:applied?measured.evidence.affectedPixels:0,maxY:applied?measured.evidence.maxY:-1,contrastBasis:'actual emitted header text palette vs original RGB within measured glyph boxes (conservative)'};
 const png=await sharp(rawBytes).composite([...(applied?[measured.layer]:[]),{input:svg}]).removeAlpha().png().toBuffer();
 const evidence={schema:'bams-shared-floating-frame-v1',visualSourceGitBlob:pin,geometrySource:'original BAMS GPU RGB with embedded detail and axes; no new geometry or camera',
  ...v.source,rawPixelSha256:sha(rgb),compositeSha256:sha(png),width:v.width,height:v.height,logicalCanvas:[W,H],sourceFrame:timing.frame,sourceFps:timing.fps,sourceStep:v.stepIndex,snapshotIndex:facts.snapshotIndex,originalCueIndex:timing.cueIndex,originalCueText:timing.cueText,
  hud:{level:hexGuiProof?.level??v.level,label:hexGuiProof?.label??v.label,basis:hexGuiProof?.basis??v.basis,...(hexGuiProof?{verifiedGuiScope:hexGuiProof}:{}),header:h.header,operation:h.operation,headerLayout:layout.evidence,headerBackdrop,popups:h.popups,compiledSequence:v.sequence,hasHistoricalKeys:false,sourceStep:v.stepIndex,objectName:v.objectName,sourceObjectName:v.sourceObjectName,objectPresent:v.objectPresent,multipleObjects:v.multipleObjects,dimensionBasis:v.dimensionBasis,...(v.recorded?{recorded:v.recorded,frameVerification:v.frameVerification,programmaticFrameSha256:v.programmaticFrameSha256}:{})},
  geometry:{modelRect:v.modelRect,realDetailRect:v.detailRect,axisRect:v.axisRect,protectedRects:v.guards,topology:v.topology,objects:v.geometryObjects,guideProtection:{sourcePixels:guide.pixels,axis:guide.axis??null,scope:'floating-popup placements only; existing fixed header and rail unchanged',marginPx:7},...(v.detailVisibility?{detailVisibility:v.detailVisibility}:{}),anchorAuthority:v.detailRect?'embedded source detail projection only; no additional model anchor or ray claim':'no model anchor or ray claim'}};
 return {png,svg:h.svg,evidence};
}
async function main(){
 const args=process.argv.slice(2);if(args.length!==4)throw Error('Usage: node blender_dsl_floating_hud.mjs trusted-host-manifest.json raw-directory lesson-visuals.mjs new-output-dir');
 const [manifestPath,rawDirectory,v8Path,out]=args;
 const host=JSON.parse(await fs.readFile(manifestPath)),v8bytes=await fs.readFile(v8Path);
 if(gitBlob(v8bytes)!==pin)throw Error('Wrong upstream pinned V8 blob');
 const {overlay}=await import(pathToFileURL(path.resolve(v8Path)));
 const read=key=>fs.readFile(path.resolve(path.dirname(manifestPath),host.files[key]));
 const shared=Object.fromEntries(await Promise.all(['courseBytes','compiledBytes','meshBytes','topologyBytes','rendererBytes','sceneBytes','lessonIrBytes'].map(async key=>[key,await read(key)])));
 const prep=prepareCompiledBamsSource(shared,host.expected);if(!prep.context)throw Error(prep.reason);const sourceContext=prep.context,headerCache=new Map();
 const results=[];
 if(!Array.isArray(host.frames)||!host.frames.length)throw Error('Missing independently selected actual source frames');
 await fs.mkdir(out,{recursive:false});
 for(const entry of host.frames){
  if(!Number.isInteger(entry.frame)||entry.frame<0)throw Error('Invalid host source frame index');
  const stem='frame-'+String(entry.frame).padStart(6,'0');
  const [factsBytes,rawBytes,compiledStepBytes]=await Promise.all(['.json','.raw.png','.compiled-step.json'].map(ext=>fs.readFile(path.join(rawDirectory,stem+ext))));
  let composed;
  try{composed=await composeBamsRawFrame({overlay,...shared,factsBytes,rawBytes,compiledStepBytes,sourceContext,headerCache,previousFrameEvidence:results.at(-1)??null,expected:{...host.expected,...entry.expected}});}
  catch(e){throw Error(stem+' shared composition failed: '+e.message,{cause:e});}
  const {png,svg,evidence}=composed;
  if(evidence.sourceFrame!==entry.frame)throw Error('Frame digest is bound to a different source time');
  await fs.writeFile(path.join(out,stem+'.png'),png,{flag:'wx'});
  await fs.writeFile(path.join(out,stem+'.svg'),svg,{flag:'wx'});
  await fs.writeFile(path.join(out,stem+'.json'),JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});results.push(evidence);
 }
 const indices=results.map(e=>e.sourceFrame);const contiguous=indices.every((f,i)=>i===0||f===indices[i-1]+1);
 const stepLevels=new Map();
 for(const row of results){const prev=stepLevels.get(row.sourceStep);if(prev&&prev!==row.hud.level)throw Error('One source step cannot mix evidence levels');stepLevels.set(row.sourceStep,row.hud.level);}
 const counts={steps:Object.fromEntries([...new Set(stepLevels.values())].map(k=>[k,[...stepLevels.values()].filter(v=>v===k).length])),frames:Object.fromEntries([...new Set(results.map(r=>r.hud.level))].map(k=>[k,results.filter(r=>r.hud.level===k).length]))};
 await fs.writeFile(path.join(out,'manifest.json'),JSON.stringify({schema:'bams-shared-floating-batch-v1',sourceFrameCount:results.length,sourceFrames:indices,sourceFps:results[0].sourceFps,contiguous,noInterpolation:true,frames:results,evidenceLevels:{counts,steps:[...stepLevels].map(([step,level])=>({step,level}))}},null,2)+'\n',{flag:'wx'});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)main().catch(e=>{console.error(e.message);process.exitCode=1;});
