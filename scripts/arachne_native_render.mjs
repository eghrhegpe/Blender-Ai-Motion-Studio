#!/usr/bin/env node
/** Execute the packaged Arachne native viewport once per preserved ARCD, using exact
 * external V8 visual source. This adapter owns only factual metadata/geometry inputs.
 * No upstream GPL visual code is copied into BAMS; no keyboard events are invented. */
import fs from 'node:fs/promises';
import {anchorProbeShots} from './arachne_anchor_probe.mjs';
import {registeredIntroRuntimeAllowed} from './arachne_native_intro_runtime.mjs';
import {VISIBILITY_CLOSE_MODE,validateVisibilityClose,visibilityRevealEvidence,visibleAutoDetailSteps,opaqueInteriorCandidates,INTERIOR_ANCHOR_POLICY,INTERIOR_RADIUS,VISIBILITY_PAIR_POLICY} from './arachne_visibility_reveal.mjs';
import {floatingHudOverlay,nativeDimensionText,alphaOccupancy,measuredNativePopupRegion} from './arachne_floating_hud.mjs';
import {MEASURED_HUD_SCRIM,makeMeasuredHudBackdrop,resolveStaticHeaderPlan} from './arachne_hud_backdrop.mjs';
import {chapterHeading,archivedCandidate,layoutCue,directorReason,compactHud,nativeReadableName} from './arachne_hud.mjs';
import {deriveNativeDetailCamera,deriveNativeDetailCandidates,retreatClippedDetailCamera,deriveNativeFullframeCandidates,fullframeTeachingPolicy,fullframeDetailPhaseForHold,fullframeDetailWideCameras,nativeFullframeMagnificationFromRect,nativeDetailMagnificationFromRect,contextPoint,contextRect,detailCrop,tightDetailPanel,tallDetailPanel,tallNativeDetail,buildDetailTransitionMap,detailPanelPosition,verifyReservedPanel,hasOccupiedAlpha,denseHudContext,denseHudRail,denseHudCoverage,fitContextGrid,usesDenseChapterHud} from './arachne_native_detail.mjs';
import path from 'node:path';
import net from 'node:net';
import {spawn,execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createHash} from 'node:crypto';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
const run=promisify(execFile),require=createRequire(import.meta.url);
const allowed=new Set(['--mode','--input','--archive','--runtime','--runtime-descriptor','--runtime-json','--v8-dir','--out','--start','--end','--width','--height','--seconds-per-part','--camera-plan','--detail-steps','--native-placement','--material-annex-proof','--chapter-index','--anchor-probe','--hold-ab-probe','--capture-hold','--capture-cost-probe']);
const argv=process.argv.slice(2),arg={};
if(argv.length%2)throw Error('Expected flag/value pairs');
for(let i=0;i<argv.length;i+=2){
 const key=argv[i],value=argv[i+1];
 if(!allowed.has(key)||Object.hasOwn(arg,key)||!value||value.startsWith('--'))throw Error('Unknown, duplicate or empty argument '+key);
 arg[key]=value;
}
if(!['legacy-fixed','directed-proof'].includes(arg['--mode']))throw Error('Explicit --mode legacy-fixed or directed-proof required (no fallback)');
if(arg['--mode']==='directed-proof'&&(!arg['--camera-plan']||arg['--seconds-per-part']))throw Error('Directed proof requires --camera-plan and never uses a fixed seconds-per-part override');
if(arg['--mode']==='legacy-fixed'&&['--camera-plan','--detail-steps','--native-placement'].some(k=>Object.hasOwn(arg,k)))throw Error('Legacy fixed rendering does not accept directed arguments');
if(arg['--anchor-probe']&&arg['--mode']!=='directed-proof')throw Error('Anchor probe is directed proof only');
if(arg['--hold-ab-probe']&&(arg['--mode']!=='directed-proof'||arg['--anchor-probe']||arg['--chapter-index']||arg['--detail-steps']||arg['--native-placement']))throw Error('Hold A/B is isolated directed probe only');
const captureScaleEnabled=arg['--capture-cost-probe']==='scale';
const captureCostEnabled=arg['--capture-cost-probe']==='1'||captureScaleEnabled;
if(Object.hasOwn(arg,'--capture-cost-probe')&&(!captureCostEnabled||!arg['--hold-ab-probe']))throw Error('Capture cost probe requires explicit isolated hold A/B mode');
const captureHoldEnabled=arg['--capture-hold']==='1';
if(Object.hasOwn(arg,'--capture-hold')&&(!captureHoldEnabled||arg['--mode']!=='directed-proof'||arg['--anchor-probe']||arg['--hold-ab-probe']))
 throw Error('Capture hold requires explicit isolated directed proof');
const annexProof=arg['--material-annex-proof']==='1';
if(Object.hasOwn(arg,'--material-annex-proof')&&(!annexProof||arg['--mode']!=='legacy-fixed'||arg['--seconds-per-part']!=='1'||!arg['--start']||arg['--end']!==arg['--start']))throw Error('Material annex proof requires explicit singleton legacy-fixed range and one-second duration');
if(arg['--runtime-descriptor']&&arg['--runtime-json'])throw Error('Specify only one runtime descriptor');
for(const k of ['--input','--archive','--runtime','--v8-dir','--out'])if(!arg[k])throw Error('Missing '+k);
const sharp=require('sharp');
const input=path.resolve(arg['--input']),archive=path.resolve(arg['--archive']),runtime=path.resolve(arg['--runtime']),out=path.resolve(arg['--out']),v8file=path.join(path.resolve(arg['--v8-dir']),'lesson-visuals.mjs');
const start=Number(arg['--start']||1),seconds=Number(arg['--seconds-per-part']||1),width=Number(arg['--width']||1280),height=Number(arg['--height']||720),fps=24;
if(!Number.isInteger(start)||start<1||!Number.isFinite(seconds)||seconds<=0||!Number.isInteger(seconds*fps)||![width,height].every(x=>Number.isInteger(x)&&x>=240&&x%2===0))throw Error('Invalid start, dimensions, or per-part duration');
const inside=(a,b)=>b===a||b.startsWith(a+path.sep);
for(const a of [input,archive,runtime,path.dirname(v8file)])if(inside(a,out)||inside(out,a))throw Error('Output must not overlap input/runtime');
const sha=b=>createHash('sha256').update(b).digest('hex'),gitBlob=b=>createHash('sha1').update(Buffer.from('blob '+b.length+'\0')).update(b).digest('hex');
const pin='590ad52aaef95db5e66cc5150ce9d190803174a6',v8bytes=await fs.readFile(v8file);
if(gitBlob(v8bytes)!==pin)throw Error('External V8 visual Git blob mismatch: expected '+pin);
const {background,overlay,prepareNativePopover}=await import(pathToFileURL(v8file));
const sb=await fs.readFile(path.join(input,'steps.json')),gb=await fs.readFile(path.join(input,'model.glb')),ab=await fs.readFile(archive),spec=JSON.parse(sb),proof=JSON.parse(await fs.readFile(path.join(input,'proof.json'),'utf8'));
if(!Array.isArray(spec.steps)||!spec.steps.length||proof.stepsSha256!==sha(sb)||proof.glbSha256!==sha(gb)||proof.catalogInputs?.['scene.arcd']?.sha256!==sha(ab)||!proof.allOriginalNodeMappingsVerified)throw Error('Verified derivation and original archive/GLB hashes do not match');
const names=spec.steps.map(s=>s.name);if(new Set(names).size!==names.length)throw Error('Duplicate native object names');
const total=names.length+(spec.glassAnnex?1:0),end=Number(arg['--end']||0)||total;
if(!Number.isInteger(end)||end<start||end>total)throw Error('Invalid inclusive range');
if(annexProof&&(!spec.glassAnnex||spec.glassAnnex.kind!=='material-transform-not-native-part-add'||start!==end||end!==total||end!==names.length+1))throw Error('Material annex proof must be exact final verified material state');
const proofEncoding=annexProof||arg['--mode']==='directed-proof';
const glassNodes=spec.glassAnnex?.nodeIndices??[];
const glassNames=glassNodes.map(i=>spec.steps.find(s=>s.node===i)?.name);
if(spec.glassAnnex&&(!glassNodes.length||new Set(glassNames).size!==glassNodes.length||glassNames.some(x=>!x)||!spec.glassAnnex.opaqueMaterialPbrLinear||!spec.glassAnnex.derivedMaterial))throw Error('Invalid derived glass node/material evidence');
const count=end-start+1;
const directorBytes=arg['--camera-plan']?await fs.readFile(path.resolve(arg['--camera-plan'])):null;
const director=directorBytes?JSON.parse(directorBytes):null;
const chapterSpan=director?.sourceGroup?.kind==='verified-native-chapter-span';
const layoutPrefix=director?.layoutPrefix==='verified-first-chapter-layout-v1';
if(director&&!chapterSpan&&!layoutPrefix)throw Error('Master directed entry requires verified chapter span or exact first chapter layout prefix');
if(layoutPrefix&&(chapterSpan||director.glbSha256!==sha(gb)||director.sourceStart!==1||director.prebuiltContextCount!==0||director.sourceGroup?.end!==end))throw Error('Invalid verified layout prefix binding');
if(director){
 // Both legacy exact prefix and independently derived full-chapter spans must
 // be recomputed before opening the native runtime. No self-issued plan claim.
 const planner=path.join(path.dirname(fileURLToPath(import.meta.url)),'arachne_director_plan.py');
 await run(process.platform==='win32'?'python':'python3',[planner,path.join(input,'steps.json'),path.resolve(arg['--camera-plan']),'--verify-existing']);
}
if(director){
 const sourceStart=chapterSpan?director.sourceStart:1;
 const validVector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
 if(director.stepsSha256!==sha(sb)||!Number.isInteger(director.fps)||director.fps<1||24%director.fps!==0||
    !Array.isArray(director.frames)||!director.frames.length||start!==sourceStart||end!==sourceStart+director.sourceStepCount-1||
    (chapterSpan&&(director.glbSha256!==sha(gb)||director.prebuiltContextCount!==start-1||director.sourceGroup.start!==start||director.sourceGroup.end!==end))||
    end>names.length||width*9!==height*16||JSON.stringify(director.sourceCamera)!==JSON.stringify(spec.renderCamera))throw Error('Invalid derived camera preview source/range/format');
 let prior=start-1;
 for(const [i,row] of director.frames.entries()){
  const c=row.camera;
  if(row.frame!==i||!Number.isInteger(row.sourceStep)||row.sourceStep<start||row.sourceStep>end||row.sourceStep<prior||
     row.sourceStep>prior+1||typeof row.representative!=='boolean'||!c||!validVector(c.eye)||!validVector(c.target)||!validVector(c.up)||
     Math.hypot(...c.up)<1e-6||Math.hypot(...c.eye.map((x,k)=>x-c.target[k]))<1e-6||
     c.projection!==spec.renderCamera.projection||!Number.isFinite(c.fov)||c.fov<=5||c.fov>=120||!Number.isFinite(c.orthoHeight)||c.orthoHeight<=0)throw Error('Invalid derived preview camera row '+i);
  prior=row.sourceStep;
 }
 if(prior!==end||director.frames[0].sourceStep!==start)throw Error('Derived preview must retain all source states');
}
const probeShots=arg['--anchor-probe']?anchorProbeShots(director,arg['--anchor-probe']):null;
let holdAB=null;
if(arg['--hold-ab-probe']){
 if(spec.glassAnnex||width!==1280||height!==720)throw Error('Hold A/B requires standard 720p viewport and no material annex');
 const side=path.resolve(arg['--hold-ab-probe']),sourcePlan=path.resolve(arg['--camera-plan']);
 if([side,sourcePlan].some(p=>inside(out,p)))throw Error('Hold A/B output overlaps source plans');
 const helper=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../workbench/director-capture-hold/arachne_capture_hold_ab.py');
 const {stdout}=await run(process.platform==='win32'?'python':'python3',[helper,'select',sourcePlan,side],{maxBuffer:1024*1024});
 holdAB=JSON.parse(stdout);
 if(holdAB.policy!=='bounded-native-hold-ab-v1'||holdAB.sourcePlanSha256!==sha(directorBytes)||holdAB.sourceHoldSha256!==sha(await fs.readFile(side))||
    holdAB.publicReleaseEligible!==false||holdAB.nativeProof!==false||holdAB.selectedRows.length>24)throw Error('Invalid independent hold A/B selection');
}
const captures=director?director.frames.length:count;
let presentationClock=null, chapterRail=null;
if(arg['--chapter-index']){
 if(!proofEncoding)throw Error('Whole-course presentation clock is proof-only');
 const indexPath=path.resolve(arg['--chapter-index']);
 if(path.basename(indexPath)!=='chapter-index.json'||path.dirname(indexPath)!==path.join(input,'chapter-plans'))throw Error('Chapter index must be the verified input chapter-plans index');
 const planner=path.join(path.dirname(fileURLToPath(import.meta.url)),'arachne_director_plan.py');
 await run(process.platform==='win32'?'python':'python3',[planner,path.join(input,'steps.json'),path.dirname(indexPath),'--verify-existing']);
 const bytes=await fs.readFile(indexPath),index=JSON.parse(bytes);
 if(index.schema!=='arachne-native-chapter-index-v1'||index.sourceStepsSha256!==sha(sb)||index.glbSha256!==sha(gb)||index.sourceTotalSteps!==total)throw Error('Whole-course clock source mismatch');
 chapterRail=[];let pos=0,next=1,selected=null;
 for(const entry of index.entries){
  if(entry.start!==next||!Number.isInteger(entry.end)||entry.end<entry.start||!Number.isInteger(entry.encodedFrameCount)||entry.encodedFrameCount<1)throw Error('Invalid whole-course chapter clock');
  const phase=entry.kind==='fixed-native-material-annex'?spec.glassAnnex?.chapter:spec.steps[entry.start-1]?.chapter;
  if(!Number.isInteger(phase))throw Error('Unknown whole-course chapter phase');
  chapterRail.push({phase,start:pos,label:String(phase).padStart(2,'0')});
  if(entry.start===start&&entry.end===end)selected={entry,offset:pos};
  pos+=entry.encodedFrameCount;next=entry.end+1;
 }
 if(!selected||next!==total+1||selected.entry.encodedFrameCount!==(director?captures*fps/director.fps:count*seconds*fps)||
    (director?(selected.entry.kind!=='director'||selected.entry.planSha256!==sha(directorBytes)):selected.entry.kind!=='fixed-native-material-annex'))
  throw Error('Selected render not bound to full chapter clock');
 presentationClock={kind:'verified-chapter-index-v1',chapterIndexSha256:sha(bytes),startFrame:selected.offset,endFrame:selected.offset+selected.entry.encodedFrameCount,totalFrames:pos};
}
const semanticPolicy=['verified-chapter-semantic-v1','verified-chapter-semantic-v2','verified-chapter-semantic-v3'].includes(director?.semanticPolicy);
const exactAnchorPolicy=director?.anchorPolicy==='exact-pixel-v1';
if(director&&Object.hasOwn(director,'anchorPolicy')&&(!exactAnchorPolicy||director.semanticPolicy!=='verified-chapter-semantic-v3'||!chapterSpan||director.visibilityClose||layoutPrefix))throw Error('Unsupported exact-pixel anchor policy scope');
// Full-chapter proof defaults to the same detail and placement as a chapter pilot;
// no manual override is allowed to silently omit planned evidence.
if((semanticPolicy||layoutPrefix)&&arg['--detail-steps']&&arg['--detail-steps']!=='auto')throw Error('Semantic chapter requires automatically derived detail scope');
if((semanticPolicy||layoutPrefix)&&arg['--native-placement']&&arg['--native-placement']!=='1')throw Error('Semantic chapter requires native placement');
const nativePlacement=!!director&&(semanticPolicy||layoutPrefix||arg['--native-placement']==='1');
const detailMode=(probeShots||holdAB)?null:semanticPolicy||layoutPrefix?'auto':arg['--detail-steps'];
const detailSteps=detailMode==='auto'?visibleAutoDetailSteps(director):detailMode?detailMode.split(',').map(Number):[];
if(!semanticPolicy&&detailMode==='auto'&&!detailSteps.length)throw Error('No proven representative states for auto detail');
if(detailSteps.length&&(!director||width!==1280||height!==720||typeof prepareNativePopover!=='function'||new Set(detailSteps).size!==detailSteps.length||detailSteps.some(n=>!Number.isInteger(n)||!director.frames.some(f=>f.sourceStep===n&&f.representative))))throw Error('Detail steps require distinct directed representative states and 1280x720 native capture');
const visibilityClose=(probeShots||holdAB)?null:validateVisibilityClose(director,detailSteps);
const teachingLayoutCue=step=>director?layoutCue((semanticPolicy?director.sourceGroup.layoutGroups?.find(g=>step>=g.start&&step<=g.end):null)??director.sourceGroup,step):'';
const autoDetailLayout=semanticPolicy||director?.visibilityClose?.policy==='first-blocked-pair-v1';
const detailCache=new Map();let detailTransitions=detailSteps.length?buildDetailTransitionMap(director.frames,detailSteps,autoDetailLayout):new Map();
const descriptorFile=arg['--runtime-descriptor']||arg['--runtime-json'];
const desc=descriptorFile?JSON.parse(await fs.readFile(descriptorFile,'utf8')):null;
const expectedPlatforms=process.platform==='win32'?['windows-x64','win32-x64']:['linux-x64'];
if(desc&&(path.resolve(desc.resources)!==runtime||desc.version!=='0.4.0'||!expectedPlatforms.includes(String(desc.platform).toLowerCase())))throw Error('Runtime descriptor must identify the same pinned 0.4.0 resource directory');
if(!desc&&process.platform==='win32')throw Error('Windows requires --runtime-descriptor produced by scripts/arachne_runtime.py (official package has no bundled Node)');
const c=desc?path.resolve(desc.console):path.join(runtime,'workspace/workbench/console'),node=desc?path.resolve(desc.node):path.join(runtime,'runtime/node/bin/node'),nativeCLI=desc?path.resolve(desc.cli):path.join(c,'arachne'),chrome=desc?path.resolve(desc.browser):path.join(runtime,'runtime/browser/chrome-headless-shell');
if(!inside(runtime,c)||!inside(runtime,nativeCLI)||!inside(runtime,chrome))throw Error('Runtime descriptor executable paths escape the native resource directory');
const build=JSON.parse(await fs.readFile(path.join(runtime,'build-info.json'),'utf8'));
if(build.version!=='0.4.0'||(desc&&desc.sourceCommit!==build.sourceCommit))throw Error('Pinned native Arachne 0.4.0 runtime required; descriptor source commit must match build-info');
let holdABRuntime=null;
if(captureHoldEnabled&&(!['verified-chapter-semantic-v2','verified-chapter-semantic-v3'].includes(director?.semanticPolicy)||!chapterSpan||spec.glassAnnex||width!==1280||height!==720))
 throw Error('Capture hold requires 720p verified V2 opaque chapter');
if(holdAB||captureHoldEnabled){
 const cliSha256=sha(await fs.readFile(nativeCLI));
 if(!registeredIntroRuntimeAllowed(build,cliSha256,desc,process.platform))throw Error('Capture sampling requires actual pinned clean native runtime');
 holdABRuntime={platform:process.platform,version:build.version,sourceCommit:build.sourceCommit,sourceDirty:build.sourceDirty,cliSha256,
  ...(process.platform==='win32'?{archiveSha256:desc.archiveSha256,manifestSha256:desc.manifestSha256}:{})};
}
await fs.mkdir(out,{recursive:!holdAB&&!captureHoldEnabled});
let captureHold=null, holdKeyFrames=null;
if(captureHoldEnabled){
 const helper=path.join(path.dirname(fileURLToPath(import.meta.url)),'arachne_capture_hold.py');
 const side=path.join(out,'hold-schedule.json');
 await run(process.platform==='win32'?'python':'python3',[helper,path.resolve(arg['--camera-plan']),side,...detailSteps.flatMap(n=>['--protect-step',String(n)])]);
 const bytes=await fs.readFile(side);
 captureHold=JSON.parse(bytes);
 if(captureHold.sourcePlanSha256!==sha(directorBytes)||captureHold.planFrames!==captures||captureHold.heldPlanFrames<1)throw Error('No eligible capture holds in verified chapter');
 holdKeyFrames=new Set(captureHold.rows.filter(row=>row.disposition==='hold').map(row=>row.nativeCapturePlanFrame));
 await fs.mkdir(path.join(out,'native-hold'));
}
await fs.mkdir(path.join(out,'frames'));await fs.mkdir(path.join(out,'native-data'));
// A fixed chapter view can reuse a native RGBA across many output frames.
// Keep the first copy of each distinct raster, including existing hold keys.
const chapterView=(!probeShots&&!holdAB)?director?.chapterView:null,chapterRasters=new Map();
const exactAnchorEvidence=!probeShots&&!holdAB&&exactAnchorPolicy;
if(chapterView||exactAnchorEvidence)await fs.mkdir(path.join(out,'native-chapter'));
if(detailSteps.length){await fs.mkdir(path.join(out,'native-detail'));await fs.mkdir(path.join(out,'native-wide'));await fs.mkdir(path.join(out,'layout-wide'));await fs.mkdir(path.join(out,'fade-proof'));}
if(visibilityClose)await fs.mkdir(path.join(out,'native-reveal'));
const log=await fs.open(path.join(out,'native-service.log'),'w');
const servicePort=await new Promise((ok,err)=>{const s=net.createServer();s.on('error',err);s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>ok(p));});});
const base='http://127.0.0.1:'+servicePort;
const env={...process.env,ARACHNE_DATA_DIR:path.join(out,'native-data'),ARACHNE_ALLOW_EXTERNAL_DATA:'1',ARACHNE_BROWSER:chrome,ARACHNE_LINUX_BROWSER_FALLBACK:process.env.ARACHNE_LINUX_BROWSER_FALLBACK||'chromium',NO_PROXY:'127.0.0.1,localhost',no_proxy:'127.0.0.1,localhost'};
const service=spawn(node,[path.join(c,'server.mjs'),'--port',String(servicePort)],{env,stdio:['ignore',log.fd,log.fd]});
let browser;const began=performance.now();
const portrait=height>width,W=portrait?Math.max(800,width):Math.max(1280,width),H=Math.round(W*height/width),scaleX=W/width,scaleY=H/height;
const phases=[];for(const [i,s] of spec.steps.entries())if(i===0||spec.steps[i-1].chapter!==s.chapter)phases.push({phase:s.chapter,start:i*seconds*fps,label:String(s.chapter).padStart(2,'0')});
if(spec.glassAnnex)phases.push({phase:spec.glassAnnex.chapter??spec.chapters.length,start:names.length*seconds*fps,label:'玻璃'});
const title=String(spec.title).split(' · ')[0],themeMap={n19:'室内设计 / RAINY BOOKSHOP',n20:'室内设计 / MIDNIGHT HOROLOGY',n21:'室内设计 / GLASSHOUSE'};
const plan={W,H,fps,frames:{length:total*seconds*fps},chapters:phases,visual:{title,credit:'DOT · Arachne 原生建模',creditX:Math.min(320,Math.max(155,50+Array.from(title).length*28)),theme:themeMap[spec.scene]||'原生空间设计'}};
const manifest={schema:'arachne-fixed-part-render-v1',renderer:'arachne-native-v8',status:'rendering',title,source:{stepsSha256:sha(sb),glbSha256:sha(gb),archiveSha256:sha(ab),v8GitBlob:pin},provenance:{teachingEnvironment:{environment:'soft',environmentStrength:.65,lightStrength:1,ground:false,grid:false,background:'transparent',exposure:0,basis:'archived stage capture_stage_views.mjs teaching override; not final hero radiance'},sourceLighting:spec.renderLighting??null,runtimeVersion:build.version,runtimeSourceCommit:build.sourceCommit,v8Commit:'853a9a6f6cd2e38b01aee0f79e3d8037efdcc359',viewport:'Arachne native createViewport, setExcludedObjects, capture',visual:'exact external V8 background/overlay',geometry:'verified original native GLB prefix: no reconstruction or claimed historical individual GUI event'},totalParts:names.length,totalSteps:total,range:{start,end},renderedSteps:count,complete:start===1&&end===total,width,height,fps,secondsPerPart:seconds,frameCount:0,renderedDistinctStates:0,encodedFrameCount:count*seconds*fps,durationSeconds:count*seconds,glassDerivedStep:spec.glassAnnex?total:null,glassObjects:glassNodes.length,visualType:'original native Arachne alpha + exact V8 visual; verified recipe-order reconstruction, not historical GUI recording',frames:[]};
if(director){
 manifest.schema='arachne-directed-preview-v1';manifest.complete=false;manifest.cameraSource='derived-from-registered';manifest.cameraPlanStepsSHA256=director.stepsSha256;manifest.cameraPlanSHA256=sha(directorBytes);
 manifest.encodedFrameCount=captures*fps/director.fps;manifest.durationSeconds=captures/director.fps;manifest.captureFps=director.fps;
 if(semanticPolicy)manifest.semanticPolicy=director.semanticPolicy;
 if(exactAnchorPolicy)manifest.anchorPolicy=director.anchorPolicy;
 if(chapterSpan||layoutPrefix){manifest.hudBackdrop=MEASURED_HUD_SCRIM;manifest.prebuiltContextCount=director.prebuiltContextCount;manifest.cameraSource='derived-chapter-frame-from-original-GLB';}
 manifest.secondsPerPart=null;manifest.visualType='derived teaching camera preview over original verified part states; not historical footage';
 plan.frames={length:manifest.encodedFrameCount};plan.chapters=[];
 for(const row of director.frames){const chapter=spec.steps[row.sourceStep-1].chapter;
  if(!plan.chapters.length||plan.chapters.at(-1).phase!==chapter)plan.chapters.push({phase:chapter,start:row.frame*fps/director.fps,label:String(chapter).padStart(2,'0')});
 }
}
if(presentationClock){plan.frames={length:presentationClock.totalFrames};plan.chapters=chapterRail;manifest.presentationClock=presentationClock;}
if(director)manifest.hudPresentation='static-floating-hud-v1';
let staticHeaderLayout=null,staticHeaderMeasured=null,staticHeaderProof=null,denseHudProfile=null,denseHudKey=null,lastBackground=null;
const hostTiming={frameCallbacks:0,frameCallbackMs:0,fitMs:0,fitCount:0,occupancyMs:0,occupancyBuilds:0,occupancyHits:0,
 headerMs:0,headerRasters:0,headerHits:0,backgroundMs:0,backgroundRasters:0,backgroundHits:0,
 evidenceWriteMs:0,evidenceWrites:0,evidenceBytes:0,rawAliases:0,rawAliasBytes:0,composeMs:0,compositeWrites:0,compositeWriteMs:0};
async function timedHost(kind,fn){const t=performance.now();try{return await fn();}finally{hostTiming[kind]+=performance.now()-t;}}
async function writeEvidence(file,bytes){
 hostTiming.evidenceWrites++;hostTiming.evidenceBytes+=bytes.length;
 return timedHost('evidenceWriteMs',()=>fs.writeFile(path.join(out,file),bytes));
}
async function measuredHeader(options){
 const prior=staticHeaderMeasured;
 staticHeaderMeasured=await timedHost('headerMs',()=>makeMeasuredHudBackdrop({...options,previous:prior}));
 if(prior)hostTiming.headerHits++;else hostTiming.headerRasters++;
 return staticHeaderMeasured;
}
async function rasterBackground(f,r){
 const svg=Buffer.from(background(f,r,W,H));
 if(lastBackground?.svg.equals(svg)){hostTiming.backgroundHits++;return lastBackground.png;}
 const png=await timedHost('backgroundMs',()=>sharp(svg).resize(width,height).png().toBuffer());
 hostTiming.backgroundRasters++;lastBackground={svg,png};return png;
}
async function fitFullNative(native,t){
 if(t.left===0&&t.top===0&&t.width===width&&t.height===height)return native;
 hostTiming.fitCount++;return timedHost('fitMs',()=>sharp(native).resize(t.width,t.height,{fit:'fill'}).extend({left:t.left,top:t.top,right:width-t.left-t.width,bottom:height-t.top-t.height,background:{r:0,g:0,b:0,alpha:0}}).png().toBuffer());
}
if(visibilityClose)manifest.visibilityClose=visibilityClose;
if(probeShots){
 manifest.schema='arachne-native-anchor-probe-v1';manifest.complete=false;manifest.publicReleaseEligible=false;
 manifest.renderedSteps=probeShots.length;manifest.encodedFrameCount=0;manifest.durationSeconds=null;
 manifest.probeFrames=probeShots.map(r=>r.frame);manifest.probeScope='independently verified original camera plan, selected representative wide frames only; no film';
}
if(detailSteps.length){manifest.detailSteps=detailSteps;manifest.detailCaptures=[];manifest.detailPresentation='whole-source context ease + fixed independent native closeview fade; unchanged native camera';if(autoDetailLayout)manifest.detailLayoutPolicy='adaptive-native-v2';}
if(captureHold){
 manifest.captureSampling={policy:captureHold.policy,scheduleSha256:sha(await fs.readFile(path.join(out,'hold-schedule.json'))),
  logicalFrames:captures,nativeCaptures:0,heldFrames:0,publicReleaseEligible:false};
 manifest.provenance.captureSamplingRuntime=holdABRuntime;
 manifest.publicReleaseEligible=false;
}
if(holdAB){
 manifest.schema='arachne-native-hold-ab-probe-v1';manifest.complete=false;manifest.publicReleaseEligible=false;manifest.nativeProof=false;
 manifest.holdABSelection=holdAB;manifest.renderedSteps=new Set(holdAB.selectedRows.map(r=>r.sourceStep)).size;manifest.renderedDistinctStates=manifest.renderedSteps;manifest.encodedFrameCount=0;manifest.durationSeconds=null;
 manifest.probeScope='actual native source camera A/B subset, no film and no claimed observation for held rows';
 if(captureScaleEnabled){manifest.schema='arachne-native-capture-scale-probe-v1'; delete manifest.holdABSelection; manifest.probeScope='same native camera and live view, actual framebuffer resolution only; no holds or film';}
 manifest.provenance.holdABRuntime=holdABRuntime;manifest.provenance.visual='raw native RGBA only; no V8 compositing';
}
const write=()=>fs.writeFile(path.join(out,captureScaleEnabled?'capture-scale-report.json':holdAB?'hold-ab-report.json':'frame-manifest.json'),JSON.stringify(manifest,null,2)+'\n');
const labels={cube:'立方体',cylinder:'圆柱体',sphere:'球体',cone:'圆锥体',ring:'圆环件',torus:'圆环体',plane:'平面',knob:'旋钮轮廓',cyclorama:'弧面背景'};
const fmt=a=>a.map(x=>Number(Number(x).toFixed(4))).join(' × ');
// Deterministic vocabulary for common authored architectural labels. Only
// translate recognized terms, and preserve the exact source suffix otherwise.
async function compositeFixedNative(row){
 const i=row.step-1,derived=i>=names.length;
 const s=derived?null:spec.steps[i],p=s?.params,shape=p?(p.bevel?'圆角':'')+(labels[p.shape]||p.shape):'';
 const {human,source}=s?nativeReadableName(s):{human:null,source:'玻璃透射材质导入'};
 const menu=s?.gui?.menu??s?.teaching?.gui?.menu;
 const candidate=!derived&&Array.isArray(menu)&&!p.bevel&&!p.radius&&s.gui?.status!=='unsupported';
 const chapterStart=i===0||(!derived&&spec.steps[i-1].chapter!==s.chapter);
 const dim=p?'尺寸 '+fmt(p.size)+' m'+(p.bevel?' · 圆角 '+p.bevel+' m':''):'';
 const anchor=row.anchor?row.anchor.map((v,k)=>v*(k?scaleY:scaleX)):null;
 const cue=chapterStart&&!derived?String(s.chapterCue||s.chapterTitle).split('；')[0]:candidate?menu.join(' › '):'';
 const f=derived?{kind:'operation',index:(i+1)*seconds*fps-1,phase:spec.glassAnnex.chapter??spec.chapters.length,confirmed:true,op:{title:'玻璃透射材质导入',status:'独立材质派生 · 最终原生工程状态',keys:[],detail:glassNodes.length+' 块采光板 · KHR_materials_transmission'}}:{kind:'operation',index:(i+1)*seconds*fps-1,phase:s.chapter,active:anchor?i:null,activeLabel:'当前新增 · '+(human||source),confirmed:true,op:{title:'添加'+shape+(human?' · '+human:''),status:(spec.perPartReplayVerified?'逐件 CLI 已验证':'原生 CLI 配方')+(candidate?' · 界面候选未核验':' · GUI 等价步骤未核验'),keys:[],cue,detail:anchor?'':dim,annotation:dim}};
 if(presentationClock)f.index=presentationClock.startFrame+(i+1-start+1)*seconds*fps-1;
 const r={grid:row.grid.map(a=>a.map((v,k)=>v*(k%2?scaleY:scaleX))),anchors:{active:anchor}};
 const native=Buffer.from(row.data.split(',')[1],'base64'),meta=await sharp(native).metadata();if(meta.width!==width||meta.height!==height||!meta.hasAlpha)throw Error('Native capture did not return expected RGBA extent');
 const bg=await sharp(background(f,r,W,H)).resize(width,height).png().toBuffer(),hud=await sharp(overlay(f,r,plan)).resize(width,height).png().toBuffer();
 const png=await sharp(bg).composite([{input:native},{input:hud}]).png().toBuffer(),file='frames/'+String(i+1).padStart(6,'0')+'.png',hash=sha(png);
 if(manifest.frames.some(x=>x.sha256===hash))throw Error('Duplicate final image '+(i+1));
 await fs.writeFile(path.join(out,file),png);
 manifest.frames.push({step:i+1,file,sha256:hash,nativeCaptureSha256:sha(native),visible:row.visible,node:s?.node??null,name:s?.name??'玻璃透射材质导入',totalParts:names.length,glassObjects:glassNodes.length,glassApplied:derived,mainTriangles:row.triangles,insetTriangles:0,screenAnchor:row.anchor?.map((v,k)=>v/(k?height:width))??null,nativeMs:row.ms,glassMaterial:row.glassMaterial??null,guiCandidate:candidate,hasHistoricalKeys:false});
 manifest.frameCount=manifest.frames.length;manifest.renderedDistinctStates=manifest.frameCount;
 if(manifest.frameCount%25===0){await write();console.log('capture',manifest.frameCount,'/',count);}
}
async function compositeNative(row){
 if(!director)return compositeFixedNative(row);
 const i=row.step-1,derived=i>=names.length;
 const s=derived?null:spec.steps[i],p=s?.params,shape=p?(p.bevel?'圆角':'')+(labels[p.shape]||p.shape):'';
 const {human,source,partAlias}=s?nativeReadableName(s,{directed:true}):{human:null,source:'玻璃透射材质导入'};
 const candidateText=archivedCandidate(s),candidate=candidateText!==null;
 const chapterStart=i===0||(!derived&&spec.steps[i-1].chapter!==s.chapter);
 const dim=nativeDimensionText(s);
 const anchor=row.anchor?row.anchor.map((v,k)=>v*(k?scaleY:scaleX)):null;
 const chapterCue=!derived&&chapterStart?String(s.chapterCue||s.chapterTitle).split('；')[0]:'';
 const cue=chapterCue||candidateText||'';
 let f=derived?{kind:'operation',index:(i+1)*seconds*fps-1,phase:spec.glassAnnex.chapter??spec.chapters.length,confirmed:true,op:{title:'玻璃透射材质导入',status:'独立材质派生 · 最终原生工程状态',keys:[],detail:glassNodes.length+' 块采光板 · KHR_materials_transmission'}}:{kind:'operation',index:(i+1)*seconds*fps-1,phase:s.chapter,active:anchor?i:null,activeLabel:'当前新增 · '+(human||source),confirmed:true,op:{title:'添加'+shape+(human?' · '+human:''),status:(spec.perPartReplayVerified?'逐件 CLI 配方已验证':'原生 CLI 配方')+' · GUI 未核验',keys:[],cue,detail:anchor?'':dim,annotation:dim}};
 // Whole-course theme is fixed; chapter remains encoded in plan.chapters rail.
 if(!staticHeaderLayout){const fitted=await resolveStaticHeaderPlan({sharp,overlay,plan});plan.visual.creditX=fitted.plan.visual.creditX;staticHeaderLayout=fitted.evidence;}
 if(!derived&&chapterCue&&candidate)f.op.value=candidateText;
 if(director){
  const shot=director.frames[row.outputIndex-1],layout=teachingLayoutCue(i+1);
  f.index=(presentationClock?.startFrame??0)+shot.frame*fps/director.fps;
  f.op.title=(layout&&!shot.representative&&shot.mode==='growth'?'连续新增 · ':'新增 ')+shape;
  const why=(shot.mode===VISIBILITY_CLOSE_MODE?'低机位实拍 · 原生首交核验':directorReason(shot.why))+(shot.why==='first material variant'&&p.material?.color?' '+p.material.color:'');
  f.op.cue=shot.representative?[why,layout].filter(Boolean).join(' · '):layout||'原生步骤 '+(i+1);
  f.op.detail=anchor?'':dim;
  f.op.value=shot.representative&&candidate?candidateText:'';
  f.activeLabel='当前新增 · '+(human||source);
  if(chapterSpan){
   // Real operation arguments only, with no fabricated GUI events. Entire prior
   // prefix is preserved in the native viewport; this is an assembly-range film.
   const rot=(p.rotation??[]).map((v,k)=>Math.abs(v)>1e-6?'XYZ'[k]+':'+Number(v.toFixed(2))+'°':null).filter(Boolean);
   f.op.cue=[human||source,why,semanticPolicy?layout:'',rot.length?'旋转 '+rot.join(' / '):'',p.material?.color?'材质 '+p.material.color:''].filter(Boolean).join(' · ');
   f.op.status='原生 CLI 配方 · GUI 未核验 · 已有 '+director.prebuiltContextCount+' 件';
   if(i+1===director.sourceStart)f.op.cue='本章开始 · '+f.op.cue;
  }
 }
 const r={grid:row.grid.map(a=>a.map((v,k)=>v*(k%2?scaleY:scaleX))),anchors:{active:anchor}};
 const native=row.nativePng??Buffer.from(row.data.split(',')[1],'base64');
 if(!row.nativeMeta){row.nativeMeta=await sharp(native).metadata();}
 const meta=row.nativeMeta;if(meta.format!=='png'||meta.width!==width||meta.height!==height||!meta.hasAlpha)throw Error('Native capture did not return expected RGBA extent');
 row.nativePng=native;row.nativeSha256??=sha(native);const nativeHash=row.nativeSha256;
 let detailPopover=null,detailSuppressed=null,detailWideFile=null,detailTransition=null,detailFullFrame=null,displayNative=native,visibilityReveal=null,hudFit=null;
 // A single real initial native capture selects the chapter layout, not
 // per-frame popup failures. This avoids jumps between wide/growth/held rows.
 // Keep this proof-only until a full actual chapter passes independent checks.
 if((captureHold||usesDenseChapterHud(chapterView,i+1))&&row.outputIndex===1&&!visibilityClose){
  const coverageRegion=['n19-window-rail-v1','n19-rug-plant-stool-v1','n19-checkout-v1'].includes(chapterView?.policy)?denseHudRail:undefined;
  const coverage=denseHudCoverage(await sharp(native).ensureAlpha().raw().toBuffer(),width,height,coverageRegion);
  if(coverage>=.95){
   denseHudProfile={policy:'dense-native-hud-fit-v1',sourceFrame:0,sourceFile:detailSteps.includes(i+1)?'native-wide/000001.png':row.rawHoldFile??'hud-fit-raw/000001.png',sourceSha256:nativeHash,rawStorage:'reuse-held-native-v1',
    ...(coverageRegion?{coverageRegion}:{}),alphaCoverage:coverage,threshold:.95,contextTransform:denseHudContext,railRegion:denseHudRail};
   manifest.nativeHudFit=denseHudProfile;
   // This is the first actual key; its canonical PNG is written by the
   // existing detail/ordinary branch below, not duplicated as an origin PNG.
   await fs.mkdir(path.join(out,'hud-fit-raw'));await fs.mkdir(path.join(out,'hud-fit-layout'));
   const fitted=buildDetailTransitionMap(director.frames,detailSteps,autoDetailLayout,denseHudContext);
   for(const [index,tr] of fitted)detailTransitions.set(index,tr);
  }
 }
 const shot=director?.frames[row.outputIndex-1];
 if(shot?.mode===VISIBILITY_CLOSE_MODE){
  // A genuine alternate camera uses the full native prefix and the same
  // V8 HUD. Preserve its unmodified RGBA capture, never a crop.
  const rawFile='native-reveal/'+String(row.outputIndex).padStart(6,'0')+'.png';
  if(!row.anchor)throw Error('Visibility-close native anchor missing '+row.step);
  const x=Math.min(width-1,Math.floor(row.anchor[0])),y=Math.min(height-1,Math.floor(row.anchor[1]));
  const rgba=Array.from(await sharp(native).extract({left:x,top:y,width:1,height:1}).ensureAlpha().raw().toBuffer());
  visibilityReveal=visibilityRevealEvidence(row,shot,s.name,s.node,rawFile,sha(native),{x,y,rgba},width,height);
  await writeEvidence(rawFile,native);
 }
 if(detailSteps.includes(i+1)){
  // Keep raw native detail distinct from wide capture. Cache one second-camera
  // sample per requested held source state, never use pixels from wide as input.
  if(row.detailCapture){
   const {data,restoredData,...facts}=row.detailCapture,
         detail=Buffer.from(data.split(',')[1],'base64'),
         restored=Buffer.from(restoredData.split(',')[1],'base64'),
         dm=await sharp(detail).metadata();
   if(dm.width!==width||dm.height!==height||!dm.hasAlpha||sha(restored)!==sha(native)||sha(detail)===sha(native))throw Error('Invalid native detail or wide restoration '+row.step);
   const file='native-detail/detail-'+String(row.step).padStart(6,'0')+'.png',nativeSha256=sha(detail);
   await writeEvidence(file,detail);
   const capture={...facts,file,nativeSha256,restoredWideSha256:sha(restored)};
   manifest.detailCaptures.push(capture);detailCache.set(row.step,{capture,detail});
   if(capture.mode==='full-frame'){
    manifest.detailPresentation='whole-source inset ease or wide teaching rail followed by bounded full-frame native cut; original wide and independently captured current-prefix camera';
    manifest.detailFullFrameTeachingPolicy=fullframeTeachingPolicy;
   }
  }
  const cached=detailCache.get(row.step);
  if(!cached)throw Error('Native detail missing from selected source state '+row.step);
  // V8 checks the entire panel plus 8px padding against the original wide alpha.
  // A failed layout stays truthful and retains only the concise factual HUD.
  // Preserve complete wide evidence before fitting the composition into the
  // left context region. This is whole-frame resampling, not a clipped crop.
  detailWideFile='native-wide/'+String(row.outputIndex).padStart(6,'0')+'.png';
  await writeEvidence(detailWideFile,native);
  const tr=detailTransitions.get(row.outputIndex-1);
  if(!tr)throw Error('Native detail transition missing from selected state '+row.step);
  if(cached.capture.mode==='full-frame'){
   // All wide PNGs are retained, including those not shown during close.
   // Keep both original wide endpoints and the previous number of unscaled
   // close samples. The intervening six WIDE frames form a teaching beat,
   // using the existing dense rail and the entire wide source, never a crop.
   const phase=fullframeDetailPhaseForHold(tr.holdIndex,tr.holdCount),close=phase==='close';
   const facts=cached.capture;
   if(close){displayNative=cached.detail;r.grid=facts.grid;r.anchors.active=facts.anchor.map((v,k)=>v*(k?scaleY:scaleX));f.active=i;f.op.title='局部实拍 · '+f.op.title;}
   const currentAnchor=close?facts.anchor:row.anchor;
   detailFullFrame={holdIndex:tr.holdIndex,holdCount:tr.holdCount,phase,
    nativeSha256:close?facts.nativeSha256:nativeHash,rect:close?facts.rect:row.targetRect,anchor:currentAnchor,grid:r.grid};
   if(phase==='teaching'){
    const t=denseHudContext,layoutWideFile='layout-wide/'+String(row.outputIndex).padStart(6,'0')+'.png';
    displayNative=await fitFullNative(native,t);await writeEvidence(layoutWideFile,displayNative);
    r.grid=fitContextGrid(r.grid,t);r.anchors.active=contextPoint(anchor,t);
    detailFullFrame.grid=r.grid;
    detailFullFrame.teachingFit={contextTransform:t,railRegion:denseHudRail,layoutWideFile,layoutWideSha256:sha(displayNative),
     displayAnchor:r.anchors.active,displayTargetRect:contextRect(row.targetRect,t)};
   }
   f.op.detail=currentAnchor?'':dim;
  }else{
  const t=tr.contextTransform;
  // Endpoints intentionally use the original PNG, preserving the complete wide
  // image byte-for-byte. Every intermediate is full-frame resampling, never a crop.
  const layoutNative=await fitFullNative(native,t);
  displayNative=layoutNative;
  r.grid=denseHudProfile?fitContextGrid(r.grid,t):r.grid.map(line=>[...contextPoint(line.slice(0,2),t),...contextPoint(line.slice(2),t)]);
  r.anchors.active=contextPoint(anchor,t);
  const layoutWideFile='layout-wide/'+String(row.outputIndex).padStart(6,'0')+'.png';
  await writeEvidence(layoutWideFile,layoutNative);
  detailTransition={...tr,layoutWideFile,layoutWideSha256:sha(layoutNative)};
  f.active=null;f.op.detail=dim;
  if(!tr.popupOpacity)detailSuppressed='transition-only';
  else{
   const pop=await prepareNativePopover({sharp,native:layoutNative,detail:cached.detail,point:contextPoint(row.anchor,t),targetRect:contextRect(row.targetRect,t),detailRect:cached.capture.rect,label:'局部实拍 · '+(human||source),w:width,h:height});
   if(pop){
    // A deterministic card position in reserved space eliminates frame-to-frame
    // V8 nearest-position jitter. Retain exact V8 size, locator and overlay.
    const tall=autoDetailLayout&&tallNativeDetail(cached.capture.rect);
    Object.assign(pop,detailPanelPosition,autoDetailLayout?(tall?tallDetailPanel:tightDetailPanel):{});
    const qx=Math.max(pop.x,Math.min(pop.x+pop.width,pop.point[0])),qy=Math.max(pop.y,Math.min(pop.y+pop.height,pop.point[1]));
    pop.score=Math.hypot(qx-pop.point[0],qy-pop.point[1])+.18*Math.abs(pop.y+pop.height/2-pop.point[1]);
    if(!verifyReservedPanel(pop,t,width,height))throw Error('Unsafe reserved detail placement');
    const halo=await sharp(layoutNative).extract({left:pop.x-8,top:pop.y-8,width:pop.width+16,height:pop.height+16}).ensureAlpha().raw().toBuffer();
    if(hasOccupiedAlpha(halo))throw Error('Detail card safety halo contains model alpha');
    if(!cached.tightCrop){
     const [left,top,cropWidth,cropHeight]=detailCrop(cached.capture.rect,width,height,autoDetailLayout,autoDetailLayout,tall);
     const png=await sharp(cached.detail).extract({left,top,width:cropWidth,height:cropHeight}).resize(pop.rw,pop.rh).flatten({background:"#182a33"}).png().toBuffer();
     cached.tightCrop={sourceCrop:[left,top,cropWidth,cropHeight],png:png.toString("base64")};
    }
    Object.assign(pop,cached.tightCrop);
    f.popover=pop;f.popupOpacity=tr.popupOpacity;
    const {png,...layout}=pop;
    detailPopover={...layout,detailRect:cached.capture.rect,nativeSha256:cached.capture.nativeSha256,wideFile:detailWideFile,layoutWideFile,layoutWideSha256:sha(layoutNative),contextTransform:{...t},activeCalloutSuppressed:true,popupOpacity:tr.popupOpacity};
   }else detailSuppressed=row.anchor&&row.targetRect?'no-safe-placement':'missing-wide-anchor';
  }
  }
 }else if(probeShots&&usesDenseChapterHud(director.chapterView,i+1)){
  // A sparse probe may begin at any source step, without the chapter opening.
  const t=denseHudContext;
  displayNative=await fitFullNative(native,t);
  hudFit={contextTransform:t,railRegion:denseHudRail,displayAnchor:contextPoint(anchor,t),displayTargetRect:contextRect(row.targetRect,t)};
  r.grid=fitContextGrid(r.grid,t);
  r.anchors.active=hudFit.displayAnchor;
 }else if(denseHudProfile){
  // Native key image and presentation-only fit are kept separate. Held rows
  // reference the exact same raw/fit PNG but still recomposite HUD and clock.
  const t=denseHudContext,key=captureHold?row.captureRef:row.outputIndex-1;
  if(row.captureKind==='hold'){
   if(!denseHudKey||denseHudKey.key!==key||denseHudKey.rawSha256!==nativeHash)throw Error('Missing dense HUD key fit');
  }else{
   const no=String(key+1).padStart(6,'0'),rawFile=row.rawHoldFile??'hud-fit-raw/'+no+'.png',layoutFile='hud-fit-layout/'+no+'.png';
   const fitted=await fitFullNative(native,t);
   if(row.rawHoldFile){hostTiming.rawAliases++;hostTiming.rawAliasBytes+=native.length;}else await writeEvidence(rawFile,native);
   await writeEvidence(layoutFile,fitted);
   denseHudKey={key,rawFile,layoutFile,rawSha256:nativeHash,layoutSha256:sha(fitted),fitted};
  }
  const {fitted,occupancy:cachedOccupancy,...evidence}=denseHudKey;displayNative=fitted;
  hudFit={...evidence,contextTransform:t,railRegion:denseHudRail,displayAnchor:contextPoint(anchor,t),displayTargetRect:contextRect(row.targetRect,t)};
  r.grid=denseHudProfile?fitContextGrid(r.grid,t):r.grid.map(line=>[...contextPoint(line.slice(0,2),t),...contextPoint(line.slice(2),t)]);
  r.anchors.active=hudFit.displayAnchor;
 }
 const bg=await rasterBackground(f,r);
 if((layoutPrefix||semanticPolicy)&&(detailTransition||detailFullFrame)){const rel='header-background/'+String(row.outputIndex).padStart(6,'0')+'.png';await fs.mkdir(path.join(out,'header-background'),{recursive:true});await writeEvidence(rel,bg);Object.assign(detailTransition??detailFullFrame,{headerBackgroundFile:rel,headerBackgroundSha256:sha(bg),headerBackgroundGrid:r.grid});}
 // V9 compacts the surface only after existing detail and callout data are
 // prepared. Unexecuted GUI candidates and full previous captions remain in
 // the frame manifest; native geometry, camera, raw RGBA and popover unchanged.
 const layout=teachingLayoutCue(i+1);
 const uniqueCue=layout?layout.replace(/^布局观察 · /,''):
   shot?.why==='first material variant'&&p?.material?.color?'材质 '+p.material.color:'';
 const fullEvidenceFrame=f;
 const compactOpts={nativeSource:true,width:W,part:human||source,
  usePartInTitle:!derived&&f.active==null&&!f.popover,semanticCue:uniqueCue,
  sourceStep:s,step:i+1};
 if(detailFullFrame?.phase==='close')compactOpts.semanticCue=['局部实拍',uniqueCue].filter(Boolean).join(' · ');
 let compact=compactHud(f,compactOpts);
 f=compact.frame;
 const overlayRect=rect=>rect?.map((v,k)=>v*(k%2?scaleY:scaleX))??null;
 const teachingFit=detailFullFrame?.teachingFit,reservedRail=!!hudFit||!!teachingFit;
 const mappedTarget=teachingFit?teachingFit.displayTargetRect:detailFullFrame?detailFullFrame.rect:detailTransition?contextRect(row.targetRect,detailTransition.contextTransform):hudFit?hudFit.displayTargetRect:row.targetRect;
 const popupRect=detailPopover?[detailPopover.x,detailPopover.y,detailPopover.x+detailPopover.width,detailPopover.y+detailPopover.height]:null;
 // An anchorless or detail-transition card is permitted only in genuinely
 // empty native pixels; projected target guards remain additional evidence.
 const strictNativeOccupancy=nativePlacement;
 const occupancyNeeded=strictNativeOccupancy||!f.active&&f.active!==0||!!detailTransition||!!detailFullFrame||!mappedTarget;
 let occupancy=null;
 if(occupancyNeeded){
  if(hudFit&&denseHudKey?.occupancy){occupancy=denseHudKey.occupancy;hostTiming.occupancyHits++;}
  else{
   occupancy=await timedHost('occupancyMs',async()=>alphaOccupancy(await sharp(displayNative).ensureAlpha().raw().toBuffer(),width,height,W,H));
   hostTiming.occupancyBuilds++;if(hudFit&&denseHudKey)denseHudKey.occupancy=occupancy;
  }
 }
 const enclosed=director?.chapterView?.policy==='n19-reading-corner-v1'&&director.chapterView.enclosed?.step===i+1?
  '咖啡液面 · 杯内遮挡':director?.chapterView?.enclosedParts?.find(p=>p.step===i+1)?.label??null;
 const floatingArgs={overlay,render:r,plan,hudEvidence:compact.evidence,sourceStep:s,dimension:dim,
  enclosedPartLabel:enclosed,
  dimensionBasis:dim?'archived native params.size (m), optional bevel/radius':null,targetRect:overlayRect(mappedTarget),
  groupRect:overlayRect(hudFit?contextRect(row.visibilityGroupRect,hudFit.contextTransform):row.visibilityGroupRect),popoverRect:overlayRect(popupRect),occupied:occupancy,visibilityClose:!!visibilityReveal,
  // Semantic full chapter defaults to native placement, older proofs retain their chosen route.
  // Pixel-verified chapter shots display the archived axes, even for parts
  // that also have a candidate Z-up placement recipe.
  nativePlacementEnabled:!teachingFit&&!enclosed&&nativePlacement&&!!shot?.representative&&row.anchorMethod!=='chapter-view-pixel-first-hit-v1',
  nativeEntryEnabled:!teachingFit&&(!nativePlacement||!!director.frames[row.outputIndex-1]?.representative),
  nativeDimensionEnabled:!reservedRail||!!shot.representative,nativeReservedRail:reservedRail};
 if(strictNativeOccupancy){
  // The preliminary overlay is used solely to isolate the actual pinned header raster.
  // Its cards are never saved or shown. Later frames reuse the independently checked mask.
  const headerMaxY=manifest.staticHeader?.maxY??(await measuredHeader({sharp,overlay,
   floating:floatingHudOverlay({...floatingArgs,frame:f}),render:r,plan,width,height})).evidence.maxY;
  floatingArgs.region=measuredNativePopupRegion(plan,height,headerMaxY);
  floatingArgs.strictNativeOccupancy=true;
  const proof={policy:'measured-header-native-popup-region-v1',region:floatingArgs.region,
   headerMaskMaxY:headerMaxY,sourceHeight:height,padding:12,rawAlphaGuard:true};
  if(manifest.nativePlacementRegion&&JSON.stringify(manifest.nativePlacementRegion)!==JSON.stringify(proof))throw Error('Native popup region changes across frames');
  manifest.nativePlacementRegion=proof;
  if(reservedRail)floatingArgs.region=denseHudRail;
 }
 let floating=floatingHudOverlay({...floatingArgs,frame:f});
 if(floating.placement?.mode==='anchor-only'){
  compact=compactHud(fullEvidenceFrame,{...compactOpts,usePartInTitle:true});
  f=compact.frame;
  floating=floatingHudOverlay({...floatingArgs,hudEvidence:compact.evidence,frame:f});
 }
 if(reservedRail&&shot.representative&&dim&&!floating.popups.some(p=>p.kind==='dimensions'&&p.rect))throw Error('Representative dimensions unavailable in reserved rail '+row.step);
 if(teachingFit&&(!dim||!floating.popups.some(p=>p.kind==='dimensions'&&p.rect&&p.operation?.title&&p.operation.label==='程序化操作')))throw Error('Full-frame teaching rail lacks source operation and dimensions '+row.step);
 if(visibilityReveal)visibilityReveal.calloutPlacement=floating.placement;
 if(strictNativeOccupancy){
  const q=manifest.nativePlacementRegion.region;
  const safe=rect=>Array.isArray(rect)&&rect.length===4&&rect[0]>=q[0]&&rect[1]>=q[1]&&rect[2]<=q[2]&&rect[3]<=q[3]&&!occupancy(rect);
  if(floating.popups.some(p=>p.rect&&!safe(p.rect)))throw Error('Native popup crosses measured header or real model alpha');
  compact.evidence.nativePopupRegion=manifest.nativePlacementRegion;
 }
 if(teachingFit&&compact.evidence.scopedRoute)compact.evidence.nativeCandidateDisplay='not-shown-in-teaching-rail';
 if(partAlias)compact.evidence.partAlias=partAlias;
 compact.evidence.header=floating.header;
 compact.evidence.operation=floating.operation;
 compact.evidence.popups=floating.popups;
 compact.evidence.visible={title:'',keys:[],cue:'',detail:''};
 const hudSource=floating.svg;
 const hud=await sharp(hudSource).resize(width,height).png().toBuffer();
 if(floating.header.operation!==''||floating.header.status!==''||floating.frame.op.title!==''||floating.frame.op.status!=='')throw Error('Directed static header unexpectedly includes operation');
 const measured=await measuredHeader({sharp,overlay,floating,render:r,plan,width,height});
 if(!staticHeaderProof){
  const [headerRaster,headerMask]=await timedHost('headerMs',()=>Promise.all([
   sharp(measured.headerSvg).resize(width,height).png().toBuffer(),
   sharp(measured.layer.input,{raw:measured.layer.raw}).png().toBuffer()]));
  staticHeaderProof={...measured.evidence,layout:staticHeaderLayout,header:floating.header,svgSha256:sha(measured.headerSvg),rasterSha256:sha(headerRaster),maskSha256:sha(headerMask)};
  if(staticHeaderProof.maxY>=170)throw Error('Static header scrim enters protected model context');
  manifest.staticHeader=staticHeaderProof;
  await writeEvidence('static-header.svg',measured.headerSvg);
  await writeEvidence('static-header.png',headerRaster);
  await writeEvidence('static-header-mask.png',headerMask);
 }else if(JSON.stringify(staticHeaderProof.header)!==JSON.stringify(floating.header)||JSON.stringify(staticHeaderProof.layout)!==JSON.stringify(staticHeaderLayout))
  throw Error('Static header changes during chapter span');
 const layers=overlayLayer=>[{input:displayNative},measured.layer,{input:overlayLayer}];
 const png=await timedHost('composeMs',()=>sharp(bg).composite(layers(hud)).png().toBuffer()),file='frames/'+String(director?row.outputIndex:i+1).padStart(6,'0')+'.png',hash=sha(png);
 if(detailPopover?.popupOpacity===.5){
  // The independent verifier compares this pre-encode fade against the two
  // same-frame endpoint composites; no extra native capture or camera move.
  const frameNo=String(row.outputIndex).padStart(6,'0');
  const makeReference=async opacity=>{
   const h=await sharp(floatingHudOverlay({...floatingArgs,hudEvidence:compact.evidence,frame:{...f,popupOpacity:opacity}}).svg).resize(width,height).png().toBuffer();
   return sharp(bg).composite(layers(h)).png().toBuffer();
  };
  const base=await makeReference(0),opaque=await makeReference(1),baseFile='fade-proof/base-'+frameNo+'.png',opaqueFile='fade-proof/opaque-'+frameNo+'.png';
  await writeEvidence(baseFile,base);await writeEvidence(opaqueFile,opaque);
  detailTransition.fadeReference={baseFile,baseSha256:sha(base),opaqueFile,opaqueSha256:sha(opaque)};
 }
 if(!director&&manifest.frames.some(x=>x.sha256===hash))throw Error('Duplicate final image '+(i+1));
 hostTiming.compositeWrites++;await timedHost('compositeWriteMs',()=>fs.writeFile(path.join(out,file),png));
 manifest.frames.push({step:i+1,file,sha256:hash,nativeCaptureSha256:nativeHash,visible:row.visible,node:s?.node??null,name:s?.name??'玻璃透射材质导入',totalParts:names.length,glassObjects:glassNodes.length,glassApplied:derived,mainTriangles:row.triangles,insetTriangles:0,screenAnchor:row.anchor?.map((v,k)=>v/(k?height:width))??null,nativeMs:row.ms,glassMaterial:row.glassMaterial??null,guiCandidate:candidate,hasHistoricalKeys:false,hud:compact.evidence});
 if(director){const entry=manifest.frames.at(-1);if(visibilityReveal)entry.visibilityReveal=visibilityReveal;entry.outputFrame=row.outputIndex-1;entry.startFrame=(row.outputIndex-1)*fps/director.fps;entry.endFrame=row.outputIndex*fps/director.fps;entry.actualCamera=row.captureKind==='hold'?null:row.actualCamera;
 if(captureHold){Object.assign(entry,{captureKind:row.captureKind,captureRef:row.captureRef,effectiveCamera:row.actualCamera,
  ...(row.rawHoldFile?{rawHoldFile:row.rawHoldFile}:{})});}
 if(exactAnchorEvidence)entry.anchorMethod=row.anchorMethod??null;
 if((chapterView&&entry.step>=chapterView.start&&entry.step<=chapterView.end&&
    (!chapterView.ranges||chapterView.ranges.some(([a,b])=>a<=entry.step&&entry.step<=b))&&director.frames[entry.outputFrame].representative&&
    (!exactAnchorEvidence||chapterView.policy==='n20-clock-case-v1'||!chapterView.enclosedParts?.some(p=>p.step===entry.step)))||(exactAnchorEvidence&&row.anchorMethod==='exact-pixel-first-hit-v1')){
  if(!chapterRasters.has(nativeHash)){
   const rawFile=row.rawHoldFile??'native-chapter/'+String(row.outputIndex).padStart(6,'0')+'.png';
   if(!row.rawHoldFile)await writeEvidence(rawFile,native);
   chapterRasters.set(nativeHash,rawFile);
  }
  entry.chapterNativeFile=chapterRasters.get(nativeHash);
 }
 if(hudFit)entry.hudFit=hudFit;
 if(detailSteps.includes(i+1)){entry.detailPopover=detailPopover;entry.detailSuppressed=detailSuppressed;entry.detailWideFile=detailWideFile;entry.detailTransition=detailTransition;if(detailFullFrame)entry.detailFullFrame=detailFullFrame;}}
 manifest.frameCount=manifest.frames.length;manifest.renderedDistinctStates=director?new Set(manifest.frames.map(x=>x.step)).size:manifest.frameCount;
 if(manifest.frameCount%25===0){await write();console.log('capture',manifest.frameCount,'/',captures);}
}
try{
 await write();
 let ok=false;for(let i=0;i<120;i++){if(service.exitCode!==null)throw Error('Native service exited '+service.exitCode);try{if((await fetch(base+'/')).ok){ok=true;break;}}catch{}await new Promise(r=>setTimeout(r,250));}if(!ok)throw Error('Native service timeout');
 const {stdout}=await run(nativeCLI,['--json','project','open',archive],{env,maxBuffer:1024*1024,timeout:120000});const receipt=JSON.parse(stdout);if(!receipt.opened||!receipt.project)throw Error('Original project native open failed');
 manifest.provenance.projectOpen=receipt;
 const {launchRenderBrowser,hardwareRenderArgs}=await import(pathToFileURL(path.join(c,'render-browser.mjs')));
 process.env.ARACHNE_LINUX_BROWSER_FALLBACK ||= 'chromium';
 const browserArgs=['--disable-background-networking',...hardwareRenderArgs()];
 if(typeof launchRenderBrowser==='function')browser=await launchRenderBrowser({executablePath:chrome,args:browserArgs});
 else{const rr=createRequire(path.join(c,'package.json'));const {chromium}=rr('playwright-core');browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:chrome,args:browserArgs});}
 const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1,serviceWorkers:'block'});
 let captureCostSource=null,cdpGPU=null;
 if(captureCostEnabled){
  captureCostSource=await fs.readFile(new URL('../workbench/director-capture-hold/capture-cost.mjs',import.meta.url),'utf8');
  const session=await browser.newBrowserCDPSession();
  try{const info=await session.send('SystemInfo.getInfo');cdpGPU={gpu:info.gpu,modelName:info.modelName,modelVersion:info.modelVersion};}
  finally{await session.detach();}
  manifest.captureCostRows=[];await fs.mkdir(path.join(out,'capture-cost'));
  await page.exposeFunction('saveCaptureCost',async row=>{
   const [rw,rh]=captureScaleEnabled?row.extent:[width,height];
   if(captureScaleEnabled&&![[1280,720],[960,540],[640,360]].some(([w,h])=>rw===w&&rh===h))throw Error('Unexpected native scale');
   const prefix='capture-cost/'+(captureScaleEnabled?rw+'x'+rh+'/':'')+String(row.planFrame).padStart(6,'0')+'-'+row.variant;
   if(captureScaleEnabled)await fs.mkdir(path.join(out,'capture-cost',rw+'x'+rh),{recursive:true});
   const png=Buffer.from(row.data.split(',')[1],'base64');
   const meta=await sharp(png).metadata();
   if(meta.format!=='png'||!meta.hasAlpha||meta.width!==rw||meta.height!==rh)throw Error('Capture cost PNG extent mismatch');
   const pngFile=prefix+'.png';await fs.writeFile(path.join(out,pngFile),png);
   const evidence={pngFile,pngSha256:sha(png)};
   if(row.variant==='C'){
    const raw=Buffer.from(row.raw,'base64'),fixed=Buffer.from(row.fixedPng.split(',')[1],'base64');
    if(raw.length!==rw*rh*4)throw Error('Capture cost raw extent mismatch');
    const rawFile=prefix+'.rgba',fixedFile=prefix+'-fixed.png';
    await fs.writeFile(path.join(out,rawFile),raw);await fs.writeFile(path.join(out,fixedFile),fixed);
    Object.assign(evidence,{rawFile,rawSha256:sha(raw),fixedFile,fixedSha256:sha(fixed)});
   }
   delete row.data;delete row.raw;delete row.fixedPng;manifest.captureCostRows.push({...row,...evidence});
  });
 }
 const html=await fs.readFile(path.join(c,'public/paint.html'),'utf8'),map=html.match(/<script type="importmap">.*?<\/script>/s)?.[0];if(!map)throw Error('Missing native importmap');
 const anchorGridSource=await fs.readFile(new URL('./arachne_anchor_grid.mjs',import.meta.url),'utf8');
 await page.route('**/*',route=>{const u=new URL(route.request().url());if(u.origin!==base)return route.abort();if(captureCostSource&&u.pathname==='/capture-cost.mjs')return route.fulfill({contentType:'text/javascript',body:captureCostSource});if(u.pathname==='/anchor-grid.mjs')return route.fulfill({contentType:'text/javascript',body:anchorGridSource});if(u.pathname==='/native-capture')return route.fulfill({contentType:'text/html',body:map+'<style>html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#24343c}</style><body></body>'});return route.continue();});
 if(holdAB)await page.exposeFunction('saveHoldABCapture',async row=>{
  const expected=[...holdAB.selectedRows.map(r=>['A',r]),...holdAB.selectedRows.filter(r=>r.disposition==='native-capture').map(r=>['B',r])][manifest.frames.length];
  if(!expected||row.pass!==expected[0]||row.planFrame!==expected[1].planFrame||row.step!==expected[1].sourceStep)throw Error('Hold A/B actual capture order mismatch');
  const png=Buffer.from(row.data.split(',')[1],'base64'),meta=await sharp(png).metadata();
  if(meta.format!=='png'||!meta.hasAlpha||meta.width!==width||meta.height!==height)throw Error('Invalid hold A/B native RGBA');
  const file='frames/hold-'+row.pass.toLowerCase()+'-'+String(row.planFrame).padStart(6,'0')+'.png';
  await fs.writeFile(path.join(out,file),png);
  delete row.data;manifest.frames.push({...row,file,sha256:sha(png),disposition:'native-capture'});manifest.frameCount=manifest.frames.length;
 });
 let lastNativeRow=null;
 await page.exposeFunction('writeNativeFrame',async row=>{
 const callbackStart=performance.now();try{
  if(captureHold){
   const i=manifest.frames.length, expected=captureHold.rows[i];
   if(!expected||row.outputIndex!==i+1||row.step!==expected.sourceStep||row.captureKind!==expected.disposition||row.captureRef!==expected.nativeCapturePlanFrame)throw Error('Capture hold output/reference mismatch');
   if(expected.disposition==='hold'){
    if(!lastNativeRow||lastNativeRow.outputIndex!==expected.nativeCapturePlanFrame+1||lastNativeRow.step!==row.step||lastNativeRow.detailCapture||lastNativeRow.visibilityProbe||!lastNativeRow.rawHoldFile)throw Error('Held output has no eligible actual native key');
    row={...lastNativeRow,...row,ms:0};
    manifest.captureSampling.heldFrames++;
   }else{
    if(!row.data||!row.actualCamera||row.captureRef!==i)throw Error('Missing real keyframe capture');
    if(holdKeyFrames.has(i)){
     const png=Buffer.from(row.data.split(',')[1],'base64'),meta=await sharp(png).metadata();
     if(meta.format!=='png'||!meta.hasAlpha||meta.width!==width||meta.height!==height)throw Error('Invalid hold key RGBA');
     row.rawHoldFile='native-hold/'+String(i+1).padStart(6,'0')+'.png';
     row.nativePng=png;row.nativeMeta=meta;row.nativeSha256=sha(png);
     await writeEvidence(row.rawHoldFile,png);
    }
    lastNativeRow=row;
    manifest.captureSampling.nativeCaptures++;
   }
  }

  if(probeShots){
   const expected=probeShots[manifest.frames.length];
   if(!expected||row.outputIndex!==expected.frame+1||row.step!==expected.sourceStep)throw Error('Anchor probe frame identity mismatch');
   const png=Buffer.from(row.data.split(',')[1],'base64'),meta=await sharp(png).metadata();
   if(meta.format!=='png'||!meta.hasAlpha||meta.width!==width||meta.height!==height)throw Error('Invalid anchor-probe native RGBA');
   const raw='frames/probe-native-'+String(row.outputIndex).padStart(6,'0')+'.png';
   await fs.writeFile(path.join(out,raw),png);
   await compositeNative(row);
   Object.assign(manifest.frames.at(-1),{probeNativeFile:raw,legacyAnchor:row.legacyAnchor??null,anchorMethod:row.anchorMethod});
  }else await compositeNative(row);
 }finally{hostTiming.frameCallbacks++;hostTiming.frameCallbackMs+=performance.now()-callbackStart;}
 });await page.exposeFunction('deriveDetailCandidates',(camera,bounds,w,h,wide,searchAlternates=false)=>autoDetailLayout?deriveNativeDetailCandidates(camera,bounds,w,h,wide,{searchAlternates,allowEmpty:true}):[deriveNativeDetailCamera(camera,bounds,w,h)]);
 await page.exposeFunction('fullframeDetailWideCameras',fullframeDetailWideCameras);
 await page.exposeFunction('retreatDetailCandidate',(camera,bounds,near,wide)=>
  autoDetailLayout?retreatClippedDetailCamera(camera,bounds,near,wide):null);
 await page.exposeFunction('deriveFullframeDetailCandidates',(camera,bounds,w,h,wide)=>semanticPolicy?deriveNativeFullframeCandidates(camera,bounds,w,h,wide):[]);
 await page.exposeFunction('checkDetailProjection',(rect,bounds,w,h,wide,mode)=>{
  if(!autoDetailLayout)return true;
  const ratio=mode==='full-frame'?nativeFullframeMagnificationFromRect(rect,bounds,w,h,wide):nativeDetailMagnificationFromRect(rect,bounds,w,h,wide);
  return Number.isFinite(ratio)&&ratio>=1.25;
 });
 await page.exposeFunction('anchorPixelAlpha',async(data,point)=>{
  const {data:rgba,info}=await sharp(Buffer.from(data.split(',')[1],'base64')).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  if(info.width!==width||info.height!==height||info.channels!==4)throw Error('Anchor native RGBA extent mismatch');
  const x=Math.floor(point[0]),y=Math.floor(point[1]);
  return x>=0&&x<width&&y>=0&&y<height?rgba[(y*width+x)*4+3]:0;
 });
 await page.exposeFunction('anchorOpaquePixels',async(data,points)=>{
  if(typeof data!=='string'||!data.startsWith('data:image/png;base64,')||!Array.isArray(points)||points.length>377||
     points.some(p=>!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isFinite(v)||Math.abs(v-Math.floor(v)-.5)>1e-8)||p[0]<0||p[0]>=width||p[1]<0||p[1]>=height))throw Error('Invalid exact native pixel candidates');
  const png=Buffer.from(data.split(',')[1],'base64'),meta=await sharp(png).metadata();
  if(meta.format!=='png'||!meta.hasAlpha||meta.width!==width||meta.height!==height)throw Error('Exact pixel scan requires native RGBA extent');
  const {data:rgba,info}=await sharp(png).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  if(info.width!==width||info.height!==height||info.channels!==4)throw Error('Exact pixel scan decode extent mismatch');
  return points.map(([x,y])=>rgba[(Math.floor(y)*width+Math.floor(x))*4+3]);
 });
 await page.exposeFunction('revealOpaqueCenters',async(data,seeds)=>{
  if(typeof data!=='string'||!data.startsWith('data:image/png;base64,'))throw Error('Expected exact PNG for strict interior scan');
  const png=Buffer.from(data.split(',')[1],'base64'),meta=await sharp(png).metadata();
  if(meta.format!=='png'||!meta.hasAlpha||meta.width!==width||meta.height!==height)throw Error('Strict interior scan requires raw native RGBA extent');
  const {data:rgba,info}=await sharp(png).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  if(info.width!==width||info.height!==height||info.channels!==4)throw Error('Strict interior decode extent mismatch');
  return opaqueInteriorCandidates(rgba,width,height,seeds);
 });
 await page.goto(base+'/native-capture');
 const t=performance.now();
 const result=await page.evaluate(async({project,names,glassNames,glassAnnex,width,height,start,end,director,detailSteps,interiorPolicy,probeShots,holdAB,captureHold,captureCostEnabled,captureScaleEnabled,cdpGPU})=>{
  const {verifiedProjectedGridAnchor,verifiedExactPixelAnchor}=await import('/anchor-grid.mjs');
  const [{createViewport},{packCamera},paint,THREE]=await Promise.all([import('/viewport3d.mjs'),import('/animation-view.mjs'),import('/sequence-paint.mjs'),import('three')]);
  const doc=await(await fetch('/api/projects/'+encodeURIComponent(project))).json();
  const host=document.createElement('div');host.style.cssText='position:fixed;inset:0';document.body.append(host);
  const messages=[],view=createViewport({host,localUI:true,onStatus(m,k){messages.push([m,k]);}});
  try{
   const init=performance.now();await view.loadProject(doc);if(host.dataset.state!=='ready')throw Error('native stage not ready '+messages);
   if(!doc.paint.renderCamera)throw Error('archive has no registered render camera');
   view.setDisplay('material',false,false);view.setOverlays(false);
   await paint.prepareSequencePaint(view,doc,paint.sequenceResolution(doc,width,height));
   view.setEnvironment({environment:'soft',environmentStrength:.65,lightStrength:1,ground:false,grid:false,background:'transparent',backgroundColor:'#E5E9DF',exposure:0});
   const clip={start:1,end:2,fps:12,tracks:[]};view.animationFrame([{kind:'camera',target:'view',values:packCamera(doc.paint.renderCamera)}],false,clip,1);
   const refs=new Set(names);
   function observed(){const {root,camera,visible}=view.udimSurface();root.updateMatrixWorld(true);camera.updateMatrixWorld(true);const byName=new Map(),meshes=[];root.traverse(o=>{if(!o.isMesh||!visible(o))return;for(let x=o;x&&x!==root;x=x.parent){const n=x.userData?.modelingLabel||x.name;if(refs.has(n)){if(!byName.has(n))byName.set(n,[]);byName.get(n).push(o);meshes.push(o);break;}}});return{byName,meshes,camera};}
   const all=observed();if(all.byName.size!==names.length)throw Error('not all native objects map '+all.byName.size+'/'+names.length);
   // Fit the same registered camera orientation for a narrow portrait viewport.
   // This is explicitly a derived framing, not a recorded historical camera path.
   let portraitFit=null;
   if(height>width){
    const shot=structuredClone(doc.paint.renderCamera),eye=new THREE.Vector3(...shot.eye),target=new THREE.Vector3(...shot.target),bound=new THREE.Box3();for(const m of all.meshes)bound.expandByObject(m);
    if(!bound.isEmpty()&&all.camera.isPerspectiveCamera){
     const corners=[];for(const x of [bound.min.x,bound.max.x])for(const y of [bound.min.y,bound.max.y])for(const z of [bound.min.z,bound.max.z])corners.push(new THREE.Vector3(x,y,z));
     const test=all.camera.clone();test.near=.001;test.far=Math.max(1000,test.far);test.updateProjectionMatrix();let factor=1;for(;factor<=8;factor*=1.12){test.position.copy(target).add(eye.clone().sub(target).multiplyScalar(factor));test.lookAt(target);test.updateMatrixWorld(true);if(corners.every(p=>{const q=p.clone().project(test);return Math.abs(q.x)<=.86&&Math.abs(q.y)<=.78&&q.z>-1&&q.z<1;}))break;}
     if(factor>8)throw Error('Cannot fit native archive in portrait viewport');
     if(factor>1){shot.eye=test.position.toArray();view.animationFrame([{kind:'camera',target:'view',values:packCamera(shot)}],false,clip,1);portraitFit={dollyFactor:factor,sourceEye:eye.toArray(),renderEye:shot.eye};}
    }
   }
   // N21 original archive stores finished transmission. The archived pre-annex
   // opaque PBR is restored only on the native viewport's isolated material
   // objects, with exact membership, no nonglass sharing and per-capture guards.
   // No source bytes, archive revision, geometry, or persisted scene are altered.
   let glassState=null,glassOpaque=false,performedOpaque=false;const glassSet=new Set(glassNames);
   const prop=m=>({name:m.name,source:m.userData?.sourceMaterial,transmission:m.transmission,roughness:m.roughness,metalness:m.metalness,ior:m.ior,color:m.color?.toArray(),opacity:m.opacity,transparent:m.transparent});
   if(glassAnnex){
    const gm=glassNames.flatMap(n=>all.byName.get(n)||[]),mats=[...new Set(gm.flatMap(o=>[o.material].flat()))],other=new Set();
    for(const [name,items] of all.byName)if(!glassSet.has(name))for(const o of items)for(const m of [o.material].flat())other.add(m);
    const {root}=view.udimSurface();root.traverse(o=>{if(o.isMesh&&!gm.includes(o))for(const m of [o.material].flat())other.add(m);});
    if(gm.length!==glassNames.length||mats.length!==1||mats.some(m=>other.has(m)))throw Error('Native glass slot membership or sharing differs from verified proof');
    const d=glassAnnex.derivedMaterial,op=glassAnnex.opaqueMaterialPbrLinear,before=mats.map(prop);
    function equal(a,b){return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<1e-8;}
    function colorEqual(a,b){return Array.isArray(a)&&Array.isArray(b)&&a.length===3&&a.every((v,i)=>equal(v,b[i]));}
    for(const m of before){const p=d.pbrMetallicRoughness;if(!equal(m.transmission,d.extensions?.KHR_materials_transmission?.transmissionFactor)||!equal(m.ior,d.extensions?.KHR_materials_ior?.ior)||!equal(m.roughness,p.roughnessFactor)||!equal(m.metalness,p.metallicFactor)||!colorEqual(m.color,p.baseColorFactor.slice(0,3))||!equal(m.opacity,p.baseColorFactor[3])||m.transparent!==false)throw Error('Native final glass numeric factors differ from evidence: '+JSON.stringify(m));}
    const snaps=mats.map(m=>({m,color:m.color.clone(),transmission:m.transmission,roughness:m.roughness,metalness:m.metalness,ior:m.ior,opacity:m.opacity,transparent:m.transparent}));
    const verify=(opaque)=>{const got=mats.map(prop);if(!opaque){if(JSON.stringify(got)!==JSON.stringify(before))throw Error('Native glass final restoration differs');}
     else for(const v of got)if(v.transmission!==0||!equal(v.roughness,op.roughnessFactor)||!equal(v.metalness,op.metallicFactor)||!equal(v.opacity,op.baseColorFactor[3])||!colorEqual(v.color,op.baseColorFactor.slice(0,3))||v.transparent!==false)throw Error('Native renderer reset opaque material override');return got;};
    const restore=()=>{for(const x of snaps){const {m,...v}=x;m.color.copy(v.color);for(const k of ['transmission','roughness','metalness','ior','opacity','transparent'])m[k]=v[k];m.needsUpdate=true;}glassOpaque=false;return verify(false);};
    const opaque=()=>{for(const {m} of snaps){m.color.setRGB(...op.baseColorFactor.slice(0,3));m.transmission=0;m.roughness=op.roughnessFactor;m.metalness=op.metallicFactor;m.opacity=op.baseColorFactor[3];m.transparent=false;m.needsUpdate=true;}glassOpaque=true;performedOpaque=true;return verify(true);};
    glassState={before,meshCount:gm.length,materialCount:mats.length,verify,opaque,restore};
   }
   const loadMs=performance.now()-init;
   function grid(camera){const mat=new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse),lines=[];
    function segment(a,b){let p=new THREE.Vector4(...a,1).applyMatrix4(mat),q=new THREE.Vector4(...b,1).applyMatrix4(mat);for(const fn of [x=>x.w+x.x,x=>x.w-x.x,x=>x.w+x.y,x=>x.w-x.y,x=>x.w+x.z,x=>x.w-x.z]){let u=fn(p),v=fn(q);if(u<0&&v<0)return;if(u<0)p=p.clone().lerp(q,u/(u-v));else if(v<0)q=q.clone().lerp(p,v/(v-u));}const xy=p=>[(p.x/p.w+1)*width/2,(1-p.y/p.w)*height/2];lines.push([...xy(p),...xy(q)]);}
    for(let i=-16;i<=16;i++){segment([i*.5,0,-8],[i*.5,0,8]);segment([-8,0,i*.5],[8,0,i*.5]);}return lines;}
   function verifiedAnchor(o,name){const targets=o.byName.get(name);if(!targets?.length)return null;
    const target=new Set(targets),box=new THREE.Box3();for(const mesh of targets)box.expandByObject(mesh);if(box.isEmpty())return null;
    const samples=[box.getCenter(new THREE.Vector3())];for(const mesh of targets.slice(0,4)){const p=mesh.geometry?.attributes?.position;if(!p)continue;for(let i=0;i<Math.min(6,p.count);i++){const k=Math.round(i*(p.count-1)/Math.max(1,Math.min(6,p.count)-1));samples.push(new THREE.Vector3().fromBufferAttribute(p,k).applyMatrix4(mesh.matrixWorld));}}
    for(const s of samples){const v=s.clone().project(o.camera);if(v.x<-1||v.x>1||v.y<-1||v.y>1||v.z<-1||v.z>1)continue;const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2(v.x,v.y),o.camera);const hit=ray.intersectObjects(o.meshes,false)[0];if(!hit||!target.has(hit.object))continue;const mat=Array.isArray(hit.object.material)?hit.object.material[hit.face?.materialIndex||0]:hit.object.material;if(!mat||mat.transparent||mat.transmission>0||mat.opacity<.999||mat.alphaTest>0)continue;const pt=hit.point.project(o.camera);return [(pt.x+1)*width/2,(1-pt.y)*height/2];}return null;}
   async function verifiedVisibilityReveal(o,name,data){
    const targets=o.byName.get(name);if(!targets?.length)return null;
    const target=new Set(targets),box=new THREE.Box3();for(const mesh of targets)box.expandByObject(mesh,true);if(box.isEmpty())return null;
    const samples=[box.getCenter(new THREE.Vector3())];
    for(const mesh of targets.slice(0,4)){const p=mesh.geometry?.attributes?.position;if(!p)continue;for(let i=0;i<Math.min(6,p.count);i++){const k=Math.round(i*(p.count-1)/Math.max(1,Math.min(6,p.count)-1));samples.push(new THREE.Vector3().fromBufferAttribute(p,k).applyMatrix4(mesh.matrixWorld));}}
    // Keep the first-hit locator below the entire fixed V6 HUD+50px callout
    // lead-in, and above the progress rail. All other visible prefix meshes
    // participate in each ray; no object is hidden to force visibility.
    let inFrustumSamples=0,targetFirstHits=0,safeFirstHits=0,anchor=null;const safeSeeds=[];
    for(const s of samples){
     const v=s.clone().project(o.camera);if(v.x<-1||v.x>1||v.y<-1||v.y>1||v.z<-1||v.z>1)continue;
     inFrustumSamples++;
     const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2(v.x,v.y),o.camera);
     const hit=ray.intersectObjects(o.meshes,false)[0];if(!hit||!target.has(hit.object))continue;
     const mat=Array.isArray(hit.object.material)?hit.object.material[hit.face?.materialIndex||0]:hit.object.material;
     if(!mat||mat.transparent||mat.transmission>0||mat.opacity<.999||mat.alphaTest>0)continue;
     const pt=hit.point.project(o.camera),pixel=[(pt.x+1)*width/2,(1-pt.y)*height/2];
     if(pt.z<-1||pt.z>1||pixel[0]<0||pixel[0]>=width||pixel[1]<0||pixel[1]>=height)continue;
     targetFirstHits++;
     if(pixel[1]<height*255/720||pixel[1]>height*666/720)continue;
     safeFirstHits++;anchor??=pixel;safeSeeds.push(pixel);
    }
    if(!anchor)return null;
    const evidence={firstHitTarget:name,anchor,sampleCount:samples.length,inFrustumSamples,targetFirstHits,safeFirstHits};
    if(!interiorPolicy)return evidence;
    // The host tests exact PNG alpha. Then cast each shortlisted PIXEL CENTER
    // back through the complete native prefix, never move to opacity alone.
    const candidates=await window.revealOpaqueCenters(data,safeSeeds);
    for(const [i,c] of candidates.entries()){
     const [x,y]=c.point,ray=new THREE.Raycaster();
     ray.setFromCamera(new THREE.Vector2(2*x/width-1,1-2*y/height),o.camera);
     const hit=ray.intersectObjects(o.meshes,false)[0];if(!hit||!target.has(hit.object))continue;
     const mat=Array.isArray(hit.object.material)?hit.object.material[hit.face?.materialIndex||0]:hit.object.material;
     if(!mat||mat.transparent||mat.transmission>0||mat.opacity<.999||mat.alphaTest>0)continue;
     const pt=hit.point.project(o.camera),px=(pt.x+1)*width/2,py=(1-pt.y)*height/2;
     if(pt.z<-1||pt.z>1||Math.abs(px-x)>1e-5||Math.abs(py-y)>1e-5)continue;
     return {...evidence,anchor:c.point,interiorSelection:{policy:interiorPolicy.name,radiusPixels:interiorPolicy.radius,
        minNeighborhoodAlpha:255,seed:c.seed,seedIndex:c.seedIndex,candidateCount:candidates.length,checked:i+1}};
    }
    return null;
   }
   function nativeBounds(o,name){const box=new THREE.Box3();for(const m of o.byName.get(name)||[])box.expandByObject(m,director?.sourceGroup?.kind==='verified-native-chapter-span');if(box.isEmpty())throw Error('Missing native detail mesh '+name);return box;}
   async function directedAnchor(o,shot,data,checkLegacyAlpha=false){
    const n=shot.sourceStep,name=names[n-1],cut=director.chapterView;
    if(!shot.representative||!name||cut?.enclosedParts?.some(p=>p.step===n))return {anchor:null,legacyAnchor:null,anchorMethod:null};
    const pixelView=['n19-side-bookcase-v1','n19-side-bookcase-v2','n19-original-pixels-v1','n19-checkout-v1','n19-rug-plant-stool-v1','n19-reading-corner-v1','n19-window-rail-v1','n19-trial-table-v1','n19-dense-teaching-v1','n20-clock-case-v1','n20-clock-dial-weights-v1','n20-lamp-underside-v1'].includes(cut?.policy)&&cut.start<=n&&n<=cut.end&&
     (!cut.ranges||cut.ranges.some(([a,b])=>a<=n&&n<=b));
    // A vertex hit can land on the upright once rounded to a display pixel.
    // In the side view raycast the exact pixel center, including for legacy hits.
    const legacyAnchor=(!pixelView||probeShots)?verifiedAnchor(o,name):null;
    if(!pixelView&&director.anchorPolicy==='exact-pixel-v1'){
     if(cut?.enclosed?.step===n)return {anchor:null,legacyAnchor:null,anchorMethod:null};
     const result=await verifiedExactPixelAnchor(THREE,o,o.byName.get(name)||[],projectedRect(nativeBounds(o,name),o.camera),width,height,legacyAnchor,points=>window.anchorOpaquePixels(data,points));
     return {anchor:result?.anchor??null,legacyAnchor,anchorMethod:result?'exact-pixel-first-hit-v1':null};
    }
    if(!pixelView&&legacyAnchor){
     const visible=!checkLegacyAlpha||await window.anchorPixelAlpha(data,legacyAnchor);
     return {anchor:visible?legacyAnchor:null,legacyAnchor,anchorMethod:'legacy-first-hit'};
    }
    let anchor=null;
    if(['verified-chapter-semantic-v2','verified-chapter-semantic-v3'].includes(director.semanticPolicy)){
     const rect=projectedRect(nativeBounds(o,name),o.camera);
     anchor=verifiedProjectedGridAnchor(THREE,o,o.byName.get(name)||[],rect,width,height,pixelView);
     if(anchor&&(await window.anchorPixelAlpha(data,anchor))<(pixelView?250:1))anchor=null;
    }
    if(pixelView&&!anchor)throw Error('Missing native chapter-view pixel hit at step '+n);
    const anchorMethod=!anchor?null:pixelView?'chapter-view-pixel-first-hit-v1':'projected-grid-native-first-hit-v1';
    return {anchor,legacyAnchor,anchorMethod};
   }
   function projectedRect(box,camera){const pts=[];for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){const p=new THREE.Vector3(x,y,z).project(camera);if(p.z<-1||p.z>1)return null;pts.push([(p.x+1)*width/2,(1-p.y)*height/2]);}const r=[Math.min(...pts.map(v=>v[0])),Math.min(...pts.map(v=>v[1])),Math.max(...pts.map(v=>v[0])),Math.max(...pts.map(v=>v[1]))];return r.every(Number.isFinite)&&r[0]>=0&&r[1]>=0&&r[2]<=width&&r[3]<=height?r:null;}
   const triangleCount=o=>o.meshes.reduce((sum,m)=>sum+Math.floor((m.geometry?.index?.count??m.geometry?.attributes?.position?.count??0)/3),0);
   const detailDone=new Set();
   let totalNativeMs=0,phaseTiming=null;
   function checkCamera(read,c,index){
    if(read.projection!==c.projection||read.eye.some((x,k)=>Math.abs(x-c.eye[k])>1e-6)||read.target.some((x,k)=>Math.abs(x-c.target[k])>1e-6)||read.up.some((x,k)=>Math.abs(x-c.up[k])>1e-6)||Math.abs(read.fov-c.fov)>1e-6||(c.projection==='orthographic'&&Math.abs(read.orthoHeight-c.orthoHeight)>1e-6))throw Error('Derived camera readback mismatch '+index);
   }
   if(director)checkCamera(doc.paint.renderCamera,director.sourceCamera,'archive');
   if(holdAB){
    // Same archive, renderer, geometry membership and camera readback as the
    // production path. No composed frame: all pixel receipts are native RGBA.
    const outputs=[],passes=[];let previousStep=null;
    function prepare(i){
     const shot=director.frames[i],n=shot.sourceStep;
     view.animationFrame([{kind:'camera',target:'view',values:packCamera(shot.camera)}],false,clip,1);checkCamera(view.readCamera(),shot.camera,'hold-ab pre '+i);
     if(previousStep!==n){view.setExcludedObjects(names.slice(n));previousStep=n;}
     const before=observed();
     if(before.byName.size!==n||names.slice(0,n).some(v=>!before.byName.has(v)))throw Error('Hold A/B native prefix mismatch '+n);
     return before;
    }
    function checkAfter(i,before){
     const shot=director.frames[i],after=observed(),actualCamera=view.readCamera();
     checkCamera(actualCamera,shot.camera,'hold-ab post '+i);
     if(after.byName.size!==shot.sourceStep||names.slice(0,shot.sourceStep).some(v=>!after.byName.has(v))||triangleCount(before)!==triangleCount(after))throw Error('Hold A/B native prefix changed during capture '+i);
     return {after,actualCamera};
    }
    if(captureScaleEnabled){
     if(window.devicePixelRatio!==1)throw Error('Scale probe requires fixed DPR 1');
     const {selectScaleFrames,SCALE_SIZES,SCALE_ORDERS,viewportContext,measureNativeCapture}=await import('/capture-cost.mjs');
     const selectedFrames=selectScaleFrames(director.frames),cells=[],hostCss=host.style.cssText;
     let backend=null,originalCanvas=null,originalGL=null;
     const snapshot=({after,actualCamera})=>({actualCamera,projection:after.camera.projectionMatrix.toArray(),clip:[after.camera.near,after.camera.far],triangles:triangleCount(after)});
     const same=(a,b)=>a.length===b.length&&a.every((x,k)=>Math.abs(x-b[k])<=1e-8);
     for(const [index,i] of selectedFrames.entries()){
      const pending=[],nativeStart=view.getState().frames;
      let expectedProjection=null,expectedClip=null;
      for(const sizeIndex of SCALE_ORDERS[index]){
       const [w,h]=SCALE_SIZES[sizeIndex];
       host.style.cssText='position:fixed;left:0;top:0;width:'+w+'px;height:'+h+'px';
       if(host.clientWidth!==w||host.clientHeight!==h)throw Error('Actual host CSS extent differs');
       const before=prepare(i),warmStart=performance.now();view.capture();
       const warmMs=performance.now()-warmStart,warmed=checkAfter(i,before),projection=snapshot(warmed);
       const {canvas,gl,backend:actualBackend}=viewportContext(host,w,h);
       if(!backend){backend=actualBackend;originalCanvas=canvas;originalGL=gl;}
       if(canvas!==originalCanvas||gl!==originalGL||JSON.stringify(backend)!==JSON.stringify(actualBackend))throw Error('Render backend/context changed');
       expectedProjection??=projection.projection;expectedClip??=projection.clip;
       if(!same(expectedProjection,projection.projection)||!same(expectedClip,projection.clip))throw Error('Projection/clip changed between same-aspect resolution samples');
       const cellStart=view.getState().frames;
       for(const variant of ['A','B','C','A2']){
        const r=measureNativeCapture(view,canvas,gl,variant==='A2'?'A':variant,w,h),checked=checkAfter(i,before),state=snapshot(checked),n=director.frames[i].sourceStep;
        if(!same(expectedProjection,state.projection)||!same(expectedClip,state.clip))throw Error('Projection/clip changed during resolution cell');
        let rawBase64=null;if(r.raw){let binary='';for(let p=0;p<r.raw.length;p+=32768)binary+=String.fromCharCode(...r.raw.subarray(p,p+32768));rawBase64=btoa(binary);}
        pending.push({planFrame:i,variant,step:n,extent:[w,h],drawingBuffer:[gl.drawingBufferWidth,gl.drawingBufferHeight],...state,
         visibleNames:names.slice(0,n).filter(v=>checked.after.byName.has(v)),data:r.data,raw:rawBase64,fixedPng:r.fixedPng,metrics:r.metrics,repeatEqual:r.repeatEqual,pack:r.pack,hookCount:r.hookCount});
       }
       const cellEnd=view.getState().frames;if(cellEnd!==cellStart)throw Error('Unexpected interactive render inside synchronous scale cell');
       cells.push({planFrame:i,extent:[w,h],warmMs,interactiveFrames:cellEnd-cellStart,projection:expectedProjection,clip:expectedClip});
      }
      // Restore the original host geometry before yielding to resize observers
      // or the host evidence writer; material preparation remains fixed at 720p.
      host.style.cssText=hostCss;const restore=prepare(i);view.capture();checkAfter(i,restore);viewportContext(host,width,height);
      if(view.getState().frames!==nativeStart)throw Error('Unexpected interactive draw during scale sample');
      for(const row of pending)await window.saveCaptureCost(row);
     }
     return {loadMs,projectRevision:doc.revision,captureCost:{selectedFrames,backend,cdpGPU,cells,
      scaleSizes:SCALE_SIZES,scaleOrders:SCALE_ORDERS,materialPreparationExtent:[width,height],devicePixelRatio:window.devicePixelRatio,
      scope:'same context; synchronous native capture; fixed material preparation; 4 original wide cameras x 3 sizes x 4 variants, no holds or movie'}};
    }
    for(const pass of ['A','B']){
     // One explicit unreported-output warmup per pass; do not use it as B's
     // actual keyframe. Separate the warmup from measured A/B traversal.
     const warmStart=performance.now(),i=holdAB.selectedRows[0].planFrame;
     const before=prepare(i);view.capture();checkAfter(i,before);
     const warmupMs=performance.now()-warmStart,passStart=performance.now();
     let key=null;
     for(const row of holdAB.selectedRows){
      const i=row.planFrame,shot=director.frames[i],n=shot.sourceStep;
      if(pass==='B'&&row.disposition==='hold'){
       if(key!==row.nativeCapturePlanFrame||director.frames[key].sourceStep!==n)throw Error('Hold A/B cannot reference a missing or different source capture');
       // No camera change, no capture, no new claimed screen anchor.
       checkCamera(view.readCamera(),director.frames[key].camera,'hold-ab reference '+i);
       outputs.push({planFrame:i,step:n,disposition:'hold',nativeCapturePlanFrame:key});continue;
      }
      const now=performance.now(),ob=prepare(i),captureStart=performance.now(),data=view.capture(),captureMs=performance.now()-captureStart;
      const {after,actualCamera}=checkAfter(i,ob);
      const {anchor}=await directedAnchor(after,shot,data,true);
      const nativeMs=performance.now()-now;
      await window.saveHoldABCapture({pass,planFrame:i,step:n,data,actualCamera,
       visibleNames:names.slice(0,n).filter(v=>after.byName.has(v)),triangles:triangleCount(after),screenAnchor:anchor,nativeMs,captureMs});
      key=i;
      if(pass==='B')outputs.push({planFrame:i,step:n,disposition:'native-capture',nativeCapturePlanFrame:i});
     }
     passes.push({pass,warmupCaptures:1,warmupMs,wallMs:performance.now()-passStart});
    }
    let captureCost=null;
    if(captureCostEnabled){
     const {selectCostFrames,viewportContext,measureNativeCapture}=await import('/capture-cost.mjs');
     const selectedFrames=selectCostFrames(director.frames),{canvas,gl,backend}=viewportContext(host,width,height);
     // Warm one actual sample; then interleave unmodified serialization and
     // fenced / readback controls at each exact original camera.
     const warm=prepare(selectedFrames[0]);view.capture();checkAfter(selectedFrames[0],warm);
     for(const i of selectedFrames){
      for(const variant of ['A','B','C','A2']){
       const before=prepare(i),r=measureNativeCapture(view,canvas,gl,variant==='A2'?'A':variant,width,height);
       const {after,actualCamera}=checkAfter(i,before),n=director.frames[i].sourceStep;
       let rawBase64=null;if(r.raw){let binary='';for(let p=0;p<r.raw.length;p+=32768)binary+=String.fromCharCode(...r.raw.subarray(p,p+32768));rawBase64=btoa(binary);}
       await window.saveCaptureCost({planFrame:i,variant,step:n,actualCamera,visibleNames:names.slice(0,n).filter(v=>after.byName.has(v)),triangles:triangleCount(after),
        data:r.data,raw:rawBase64,fixedPng:r.fixedPng,metrics:r.metrics,repeatEqual:r.repeatEqual,pack:r.pack,hookCount:r.hookCount});
      }
     }
     captureCost={selectedFrames,backend,cdpGPU,scope:'actual original wide cameras only; no detail camera or publication claim'};
    }
    return {loadMs,projectRevision:doc.revision,holdABOutputs:outputs,holdABPasses:passes,...(captureCostEnabled?{captureCost}:{}),
            scope:'actual A and B independent native captures; held B outputs refer to earlier true captures only; no video'};
   }
   const schedule=probeShots??(director?director.frames:Array.from({length:end-start+1},(_,i)=>({sourceStep:start+i})));
   if(!director){

   for(let n=start;n<=end;n++){
    const now=performance.now();if(glassState){const needsOpaque=n<=names.length;if(needsOpaque&&!glassOpaque)glassState.opaque();if(!needsOpaque&&glassOpaque)glassState.restore();}
    view.setExcludedObjects(names.slice(n));const ob=observed();if(ob.byName.size!==Math.min(n,names.length)||names.slice(0,n).some(v=>!ob.byName.has(v)))throw Error('native visibility mismatch '+n+'/'+ob.byName.size);
    const data=view.capture(),anchor=n<=names.length?verifiedAnchor(ob,names[n-1]):null,ms=performance.now()-now;totalNativeMs+=ms;
    const glassMaterial=glassState?.verify(n<=names.length)??null;
    const triangles=ob.meshes.reduce((sum,m)=>sum+Math.floor((m.geometry?.index?.count??m.geometry?.attributes?.position?.count??0)/3),0);
    await window.writeNativeFrame({step:n,visible:ob.byName.size,triangles,anchor,grid:grid(ob.camera),ms,data,glassMaterial});
   }
   }else{
   let previousStep=null;
   // Non-invasive observation only: no change to viewport scheduling, exact
   // capture count, camera plan, ray checks or host write order.
   const phases={};
   const record=(kind,ms)=>{(phases[kind]??=[]).push(ms);};
   const interactiveCount=()=>{const n=view.getState?.()?.frames;return Number.isInteger(n)&&n>=0?n:null;};
   const interactiveStart=interactiveCount();let interactiveDuringHostWait=0,interactiveMeasuredWaits=0;
   async function writeTimedFrame(row){
    const before=interactiveCount(),t=performance.now();
    await window.writeNativeFrame(row);
    record('hostWaitMs',performance.now()-t);
    const after=interactiveCount();
    if(before!==null&&after!==null&&after>=before){interactiveDuringHostWait+=after-before;interactiveMeasuredWaits++;}
   }
   for(const [sequenceIndex,shot] of schedule.entries()){
    const outputIndex=probeShots?shot.frame:sequenceIndex;
    const n=shot.sourceStep;
    const sample=captureHold?.rows[sequenceIndex];
    const cameraStart=performance.now();
    if(sample?.disposition==='hold'){
     if(previousStep!==n||detailSteps.includes(n)||shot.mode==='visibility-close')throw Error('Held output crosses protected state');
     checkCamera(view.readCamera(),director.frames[sample.nativeCapturePlanFrame].camera,'held effective camera '+outputIndex);
     record('heldCameraCheckMs',performance.now()-cameraStart);
     await writeTimedFrame({step:n,outputIndex:outputIndex+1,captureKind:'hold',captureRef:sample.nativeCapturePlanFrame});
     continue;
    }
    if(director){
     view.animationFrame([{kind:'camera',target:'view',values:packCamera(shot.camera)}],false,clip,1);
     checkCamera(view.readCamera(),shot.camera,outputIndex);
    }
    record('cameraSetMs',performance.now()-cameraStart);
    const now=performance.now();if(glassState){const needsOpaque=n<=names.length;if(needsOpaque&&!glassOpaque)glassState.opaque();if(!needsOpaque&&glassOpaque)glassState.restore();}
    if(previousStep!==n){view.setExcludedObjects(names.slice(n));previousStep=n;}const ob=observed();if(ob.byName.size!==Math.min(n,names.length)||names.slice(0,n).some(v=>!ob.byName.has(v)))throw Error('native visibility mismatch '+n+'/'+ob.byName.size);
    record('prefixObserveMs',performance.now()-now);
    let phaseStart=performance.now();const data=view.capture();
    record('wideCaptureSyncMs',performance.now()-phaseStart);
    phaseStart=performance.now();const drawn=director?observed():ob;
    const actual=director?view.readCamera():null;if(director)checkCamera(actual,shot.camera,outputIndex);
    record('postObserveCameraMs',performance.now()-phaseStart);phaseStart=performance.now();
    const visibilityReveal=shot.mode==='visibility-close';
    const visibilityProbe=visibilityReveal?await verifiedVisibilityReveal(drawn,names[n-1],data):null;
    const {anchor,legacyAnchor,anchorMethod}=visibilityReveal?{anchor:visibilityProbe?.anchor??null}:await directedAnchor(drawn,shot,data);
    record('anchorRayAndAlphaMs',performance.now()-phaseStart);phaseStart=performance.now();
    const triangles=triangleCount(ob),wideGrid=grid(drawn.camera);
    if(visibilityReveal&&(!visibilityProbe||drawn.byName.size!==n||names.slice(0,n).some(v=>!drawn.byName.has(v))||triangleCount(drawn)!==triangles))
      throw Error('Visibility-close native first-hit or full-prefix readback failed '+n);
    let detailCapture=null,targetRect=n<=names.length?projectedRect(nativeBounds(drawn,names[n-1]),drawn.camera):null,visibilityGroupRect=null;
    if(visibilityReveal){
     // Use actual current native meshes only (no future, excluded geometry).
     targetRect=projectedRect(nativeBounds(drawn,names[n-1]),drawn.camera);
     const groupBox=new THREE.Box3();
     for(const st of director.visibilityClose.groupSteps)if(st<=n)groupBox.union(nativeBounds(drawn,names[st-1]));
     visibilityGroupRect=groupBox.isEmpty()?null:projectedRect(groupBox,drawn.camera);
    }
    record('boundsGridMs',performance.now()-phaseStart);phaseStart=performance.now();
    if(detailSteps.includes(n)){
     const name=names[n-1],box=nativeBounds(drawn,name);targetRect=projectedRect(box,drawn.camera);
     if(!detailDone.has(n)){
      const worldBounds=[box.min.toArray(),box.max.toArray()];
      // The fixed portrait/landscape card is shown only after four enter
      // frames and before four exit frames. Compare against EVERY shown
      // planned wide camera, whose live readback is independently verified.
      const heldFrames=director.frames.filter(f=>f.sourceStep===n),wideCameras=heldFrames.slice(4,-4).map(f=>f.camera);
      const candidates=await window.deriveDetailCandidates(shot.camera,worldBounds,width,height,wideCameras,false);
      // Charge every move, including retries, against the corresponding
      // generator's limit. Even an exhausted inset search can try full frame.
      const maxViewsPerMode=48;
      let captured,normalAttempts=0,fullframeAttempts=0;
      const tried=new Set(),rejected={projection:0,firstHit:0,magnification:0,postCapture:0};
      function prefixOK(o){return o.byName.size===n&&names.slice(0,n).every(v=>o.byName.has(v))&&triangleCount(o)===triangles;}
      // A rounded vertex on the checkout lamp can land on a different mesh.
      const pixelInset=director?.chapterView?.policy==='n19-checkout-v1';
      const pixelExact=director?.anchorPolicy==='exact-pixel-v1';
      async function anchorFor(o,rect,fullframe=false,data=null){
       // Prefer exact pixel-center first hit for the full-frame capture.
       // Keep proven older detail path unchanged, but when a sparse vertex
       // sample misses the exposed patch try the actual projected grid.
       const exact=()=>verifiedProjectedGridAnchor(THREE,o,o.byName.get(name)||[],rect,width,height,true);
       if(pixelExact)return verifiedExactPixelAnchor(THREE,o,o.byName.get(name)||[],rect,width,height,fullframe||pixelInset?null:verifiedAnchor(o,name),data?points=>window.anchorOpaquePixels(data,points):null);
       const anchor=fullframe||pixelInset?exact():verifiedAnchor(o,name)||exact();
       return anchor?{anchor,alpha:null}:null;
      }
      async function tryCandidates(list,mode,comparisonWide=wideCameras){
       const fullframe=mode==='full-frame';
       const attempts=list.map(camera=>({camera,retreats:0}));
       for(const {camera,retreats} of attempts){
        if((fullframe?fullframeAttempts:normalAttempts)>=maxViewsPerMode)break;
        const key=mode+JSON.stringify(camera);if(tried.has(key))continue;tried.add(key);
        if(fullframe)fullframeAttempts++;else normalAttempts++;
        view.animationFrame([{kind:'camera',target:'view',values:packCamera(camera)}],false,clip,1);
        checkCamera(view.readCamera(),camera,'detail pre '+n);
        const previewOb=observed(),previewRect=projectedRect(box,previewOb.camera);
        if(!prefixOK(previewOb))throw Error('Native detail prefix differs '+n);
        // A camera move can leave the previous view's near plane in the
        // preview. Use the actual capture to confirm clipping before retreating.
        if(previewRect){
         if(!(await anchorFor(previewOb,previewRect,fullframe))?.anchor){rejected.firstHit++;continue;}
         if(!await window.checkDetailProjection(previewRect,worldBounds,width,height,comparisonWide,mode)){rejected.magnification++;continue;}
        }
        const detailStart=performance.now(),detailData=view.capture(),detailMs=performance.now()-detailStart;
        const detailOb=observed(),actualCamera=view.readCamera();
        checkCamera(actualCamera,camera,'detail post '+n);
        if(!prefixOK(detailOb))throw Error('Native detail prefix differs after capture '+n);
        const rect=projectedRect(box,detailOb.camera);
        if(!rect){
         rejected.projection++;record('discardedDetailCaptureSyncMs',detailMs);
         if(!fullframe&&retreats<2&&attempts.length<maxViewsPerMode){
          const retry=await window.retreatDetailCandidate(camera,worldBounds,detailOb.camera.near,shot.camera);
          if(retry)attempts.push({camera:retry,retreats:retreats+1});
         }
         continue;
        }
        if(!await window.checkDetailProjection(rect,worldBounds,width,height,comparisonWide,mode)){rejected.postCapture++;record('discardedDetailCaptureSyncMs',detailMs);continue;}
        const result=await anchorFor(detailOb,rect,fullframe,detailData);
        let detailAnchor=result?.anchor??null;
        let anchorAlpha=result?.alpha??(detailAnchor?await window.anchorPixelAlpha(detailData,detailAnchor):0);
        if(!pixelExact&&!fullframe&&!pixelInset&&(!detailAnchor||!anchorAlpha)){
         detailAnchor=verifiedProjectedGridAnchor(THREE,detailOb,detailOb.byName.get(name)||[],rect,width,height,true);
         anchorAlpha=detailAnchor?await window.anchorPixelAlpha(detailData,detailAnchor):0;
        }
        // A post-capture first hit can differ from the pre-capture preview.
        // Retry other candidates rather than mistaking this for a prefix failure.
        if(!detailAnchor||anchorAlpha<(pixelExact||fullframe?250:1)){rejected.postCapture++;record('discardedDetailCaptureSyncMs',detailMs);continue;}
        record('detailCaptureSyncMs',detailMs);
        captured={step:n,data:detailData,visible:detailOb.byName.size,triangles,camera,actualCamera,anchor:detailAnchor,rect,worldBounds};
        if(pixelExact)captured.anchorAlpha=anchorAlpha;
        if(fullframe)Object.assign(captured,{mode,grid:grid(detailOb.camera),anchorAlpha,normalAttempts,fullframeAttempts,fallbackReason:normalAttempts?'native-inset-first-hit-unavailable':'inset-projection-infeasible'});
        return;
       }
      }
      try{
       await tryCandidates(candidates,'inset');
       // Avoid spending angular fitting time on successful original views.
       // An initially adequate projection can still fail a real native hit.
       if(!captured&&candidates.length===1){
        await tryCandidates(await window.deriveDetailCandidates(shot.camera,worldBounds,width,height,wideCameras,true),'inset');
       }
       if(!captured){
        const fullframeWide=await window.fullframeDetailWideCameras(heldFrames);
        const fullframe=await window.deriveFullframeDetailCandidates(shot.camera,worldBounds,width,height,fullframeWide);
        await tryCandidates(fullframe,'full-frame',fullframeWide);
       }
       if(!captured)throw Error('No native detail camera has verified projection and target first hit '+n+'; rejected views '+JSON.stringify(rejected));
      }finally{
       view.animationFrame([{kind:'camera',target:'view',values:packCamera(shot.camera)}],false,clip,1);
       checkCamera(view.readCamera(),shot.camera,'wide restore '+n);
      }
      const restoreStart=performance.now(),restoredData=view.capture();record('restoreCaptureSyncMs',performance.now()-restoreStart);
      const restored=observed();
      checkCamera(view.readCamera(),shot.camera,'wide restored capture '+n);
      if(restored.byName.size!==n||triangleCount(restored)!==triangles||names.slice(0,n).some(v=>!restored.byName.has(v)))throw Error('Restored native prefix differs '+n);
      detailCapture={...captured,restoredData};detailDone.add(n);
     }
    }
    record('detailBranchMs',performance.now()-phaseStart);
    const ms=performance.now()-now;totalNativeMs+=ms;
    const glassMaterial=glassState?.verify(n<=names.length)??null;
await writeTimedFrame({step:n,visible:ob.byName.size,triangles,anchor,grid:wideGrid,ms,data,glassMaterial,outputIndex:outputIndex+1,actualCamera:actual,targetRect,detailCapture,visibilityProbe,visibilityGroupRect,legacyAnchor,anchorMethod,...(sample?{captureKind:'native-capture',captureRef:sample.nativeCapturePlanFrame}:{})});
   }
   // These are per-phase observations; detail/restore capture times are
   // subsets of detailBranchMs. hostWait includes the host callback and IPC.
   const interactiveEnd=interactiveCount();
   phaseTiming={policy:'native-directed-phase-timing-v1',buckets:Object.fromEntries(Object.entries(phases).map(([kind,values])=>{
    const sorted=values.slice().sort((a,b)=>a-b),q=p=>sorted[Math.min(sorted.length-1,Math.ceil(sorted.length*p)-1)];
    return [kind,{count:values.length,sumMs:values.reduce((a,b)=>a+b,0),p50Ms:q(.5),p95Ms:q(.95)}];
   })),interactiveFramesTotal:interactiveStart===null||interactiveEnd===null?null:interactiveEnd-interactiveStart,
    interactiveFramesDuringHostWait:interactiveMeasuredWaits?interactiveDuringHostWait:null,interactiveMeasuredWaits};
   }
   const glassProof=glassState?{displayOnlyOpaqueRestorationVerified:performedOpaque,meshCount:glassState.meshCount,materialCount:glassState.materialCount,before:glassState.before,restored:glassState.restore(),limits:'viewport-only original archived opaque PBR; not byte-identical opaque ARCD regeneration'}:null;
   return{loadMs,totalNativeMs,camera:view.readCamera(),portraitFit,projectRevision:doc.revision,glassProof,phaseTiming};
  }finally{view.dispose();host.remove();}
 },{project:receipt.project,names,glassNames,glassAnnex:spec.glassAnnex,width,height,start,end,director,detailSteps,probeShots,holdAB,captureHold,captureCostEnabled,captureScaleEnabled,cdpGPU,interiorPolicy:director?.visibilityClose?.policy===VISIBILITY_PAIR_POLICY?{name:INTERIOR_ANCHOR_POLICY,radius:INTERIOR_RADIUS}:null});
 if(captureScaleEnabled){
  if(manifest.captureCostRows.length!==48||manifest.frames.length!==0)throw Error('Scale diagnostic measured capture count mismatch');
  manifest.frameCount=48;manifest.renderedSteps=4;manifest.renderedDistinctStates=4;
 }else if(manifest.frames.length!==(holdAB?holdAB.expectedA+holdAB.expectedB:probeShots?.length??captures))throw Error('Missing logical frame outputs');
 if(captureHold&&(manifest.captureSampling.nativeCaptures!==captureHold.plannedNativeCaptures||manifest.captureSampling.heldFrames!==captureHold.heldPlanFrames))throw Error('Native capture/held counts differ from plan');
 manifest.provenance.native=result;manifest.hostTiming=hostTiming;manifest.renderSeconds=(performance.now()-t)/1000;manifest.captureSecondsPerState=manifest.renderSeconds/(holdAB?manifest.renderedSteps:probeShots?.length??count);if(director)manifest.captureSecondsPerFrame=manifest.renderSeconds/(captureScaleEnabled?manifest.captureCostRows.length:holdAB?manifest.frames.length:probeShots?.length??captures);
 if(captureHold)manifest.nativeSecondsPerActualCapture=result.totalNativeMs/1000/manifest.captureSampling.nativeCaptures;await write();await browser.close();browser=null;
 if(holdAB){
  manifest.status='passed';manifest.wallSeconds=(performance.now()-began)/1000;
  await write();console.log(JSON.stringify({schema:manifest.schema,status:manifest.status,actualCaptures:manifest.frameCount,expectedHeld:captureScaleEnabled?0:holdAB.expectedHeld,passes:result.holdABPasses}));
 }else if(probeShots){
  manifest.status='passed';manifest.probeResults={requested:probeShots.length,anchored:manifest.frames.filter(f=>f.screenAnchor!==null).length};
  await write();
  console.log(JSON.stringify({schema:manifest.schema,status:manifest.status,...manifest.probeResults,renderSeconds:manifest.renderSeconds}));
 }else{
 const video=path.join(out,'lesson.mp4'),enc=performance.now();
 if(proofEncoding){manifest.encodingPolicy='proof-cfr-no-b-v1';manifest.publicReleaseEligible=false;}
 await run('ffmpeg',['-hide_banner','-loglevel','error','-y','-framerate',String(director?director.fps:1/seconds),'-start_number',String(director?1:start),'-i',path.join(out,'frames','%06d.png'),'-vf','fps=24','-c:v','libx264','-preset','veryfast',...(proofEncoding?['-bf','0']:[]),'-crf','20','-pix_fmt','yuv420p','-an','-movflags','+faststart','-frames:v',String(manifest.encodedFrameCount),video],{timeout:600000,maxBuffer:1024*1024});
 manifest.encodeSeconds=(performance.now()-enc)/1000;manifest.wallSeconds=(performance.now()-began)/1000;manifest.video={file:'lesson.mp4',sha256:sha(await fs.readFile(video)),bytes:(await fs.stat(video)).size};manifest.status='passed';await write();console.log(JSON.stringify({status:'passed',range:manifest.range,frameCount:manifest.frameCount,wallSeconds:manifest.wallSeconds,captureSecondsPerState:manifest.captureSecondsPerState,video:manifest.video}));
}
}catch(e){manifest.status='failed';manifest.error=String(e);await write();throw e;}finally{if(browser)await browser.close();service.kill();await log.close();}



