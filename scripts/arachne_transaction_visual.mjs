#!/usr/bin/env node
/** Presentation-only adapter between hash-verified native captures and existing V8.
 * Imported external V8 visual code is never vendored. No geometry renderer, no
 * historical key claims, no changes to old lesson/movie bytes or timing.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {execFile,spawn} from 'node:child_process';
import {promisify} from 'node:util';
import {floatingHudOverlay,alphaOccupancy} from './arachne_floating_hud.mjs';
import {makeMeasuredHudBackdrop} from './arachne_hud_backdrop.mjs';
import {contextTransform,contextPoint,contextRect,detailCrop,detailPanelPosition,verifyReservedPanel,hasOccupiedAlpha} from './arachne_native_detail.mjs';
const require=createRequire(import.meta.url),sharp=require('sharp'),run=promisify(execFile);
const PIN='590ad52aaef95db5e66cc5150ce9d190803174a6';
const check=(v,e)=>{if(!v)throw Error(e)};
const sha=b=>createHash('sha256').update(b).digest('hex');
const outside=(root,p)=>{const rel=path.relative(root,p);return rel==='..'||rel.startsWith('..'+path.sep)||path.isAbsolute(rel);};
const blob=b=>createHash('sha1').update(Buffer.from('blob '+b.length+'\0')).update(b).digest('hex');
export function axisSvg(dirs,w,h){
 const colors={X:'#e77a74',Y:'#82d794',Z:'#80b6f0'},x=63,y=h-85;
 let lines='<circle cx="'+x+'" cy="'+y+'" r="3" fill="#f1e7d3"/>';
 for(const a of ['X','Y','Z']){
   if(!Array.isArray(dirs[a])||dirs[a].length!==2||dirs[a].some(k=>!Number.isFinite(k)||Math.abs(k)>1.000000001)) throw Error('invalid camera axes');
   const [dx,dy]=dirs[a],len=Math.hypot(dx,dy);
   if(len<.08) continue;
   const xx=x+dx*37,yy=y+dy*37,tx=xx+dx/len*11,ty=yy+dy/len*11;
   lines+=`<path d="M${x} ${y}L${xx} ${yy}" stroke="${colors[a]}" stroke-width="2"/><circle cx="${xx}" cy="${yy}" r="3" fill="${colors[a]}"/><text x="${tx}" y="${ty+4}" text-anchor="middle" fill="${colors[a]}" font-family="Noto Sans CJK SC,sans-serif" font-size="13" font-weight="700">${a}</text>`;
 }
 return '<g aria-label="camera-projected Z-up coordinates">'+lines+'</g>';
}

async function main(){
 const arg=Object.fromEntries(Array.from({length:Math.floor((process.argv.length-2)/2)},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
 for(const k of ['--plan','--v8-file','--out'])check(arg[k], 'missing '+k);
 const planfile=path.resolve(arg['--plan']),v8file=path.resolve(arg['--v8-file']),out=path.resolve(arg['--out']);
 const p=JSON.parse(await fs.readFile(planfile,'utf8')),v8=await fs.readFile(v8file);
 const archivePrefix=p.schema==='bams-native-archive-prefix-v1';
 const sourceLabels=archivePrefix&&p.sourceTiming?.semanticPolicy==='source-event-label-v1';
 check(sourceLabels||p.rows.every(r=>!Object.hasOwn(r,'sourceEvent')),'source event labels require verified source timing policy');
 check((archivePrefix||p.schema==='bams-native-transaction-v8-plan-v1')&&p.status==='passed'&&p.v8GitBlob===PIN&&blob(v8)===PIN,'verified plan / pinned V8 required');
 if(archivePrefix){
  check([p.sourceArchiveSha256,p.sourceGLBSha256,p.replayReportSha256,p.nativeReportSha256].every(x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x))&&p.rows.every(r=>r.sourceLine===null&&r.op.status==='工程配方复现 · 非录屏'),'archive-only source proof required');
  const checked=async(key,digest)=>{check(arg[key],`archive prefix requires ${key}`);const file=path.resolve(arg[key]);check(outside(out,file),'archive source overlaps output');const bytes=await fs.readFile(file);check(sha(bytes)===digest,'archive-only evidence digest mismatch '+key);return bytes;};
  await checked('--archive',p.sourceArchiveSha256);
  const replay=JSON.parse(await checked('--replay-report',p.replayReportSha256)),native=JSON.parse(await checked('--native-report',p.nativeReportSha256));
  check(replay.finalByteExact===true&&native.status==='passed'&&replay.sourceGLBSha256===p.sourceGLBSha256&&native.sourceGLBSha256===p.sourceGLBSha256&&replay.rows.length===native.rows.length&&native.rows.length===p.rows.length&&p.rows.at(-1).checkpointSha256===p.sourceGLBSha256,'archive prefix chain differs');
  if(p.recipeOperations!=null){check(p.recipeOperations===replay.recipeOperations&&p.storedMatrixFrames===replay.storedMatrixFrames&&p.recipeOperations+p.storedMatrixFrames===p.rows.length,'archive operation/frame counts differ');for(const [i,r] of p.rows.entries())check(r.nativeType==='matrixFrame'?r.matrixFrameAt===replay.rows[i].recipeAnchor&&r.committedMeshOperation===false:r.recipeStep===replay.rows[i].recipeStep&&r.committedMeshOperation===true,'archive operation/frame basis differs');}
  for(const [i,r] of p.rows.entries())check(r.state===replay.rows[i].index&&r.state===native.rows[i].index&&r.checkpointSha256===replay.rows[i].sha256&&r.checkpointSha256===native.rows[i].inputSha256&&r.nativeCaptureSha256===native.rows[i].nativeCaptureSha256&&r.nativeType===replay.rows[i].operation.type,'archive prefix row identity differs');
  check(Boolean(p.referencePacing)===Boolean(arg['--reference-archive']),'reference pacing requires explicit reference archive');
  check(Boolean(p.sourceTiming)===Boolean(arg['--source-course'])&&Boolean(arg['--source-course'])===Boolean(arg['--source-film'])&&! (p.sourceTiming&&p.referencePacing),'explicit source timing requires source course and original film');
  check(Boolean(p.sourceTiming?.historicalRecoveryManifestSha256)===Boolean(arg['--recovered-native-evidence']),'source timing recovery evidence explicitly required');
  if(p.sourceTiming){
   const helper=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../workbench/arachne-course/archive_prefix_plan.py');
   await run(process.env.BAMS_ARCHIVE_PYTHON||'python',[helper,path.resolve(arg['--archive']),path.resolve(arg['--replay-report']),p.title,planfile,'--source-course',path.resolve(arg['--source-course']),'--source-film',path.resolve(arg['--source-film']),'--verify-source-timing',...(arg['--recovered-native-evidence']?['--recovered-native-evidence',path.resolve(arg['--recovered-native-evidence'])]:[])]);
  }
  if(p.referencePacing){
   await checked('--reference-archive',p.referencePacing.referenceArchiveSha256);
   const helper=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../workbench/arachne-course/archive_prefix_plan.py');
   await run(process.env.BAMS_ARCHIVE_PYTHON||'python',[helper,path.resolve(arg['--archive']),path.resolve(arg['--replay-report']),p.title,planfile,
    '--reference-archive',path.resolve(arg['--reference-archive']),'--verify-reference-pacing']);
  }
  for(const [i,r] of p.rows.entries())if(r.nativeCornerDetail){const n=native.rows[i],corner=n.cornerDetail;check(corner&&n.inputSha256===r.checkpointSha256&&corner.inputSha256===r.checkpointSha256&&corner.sha256===r.nativeCornerDetail.sha256&&corner.restoredSha256===n.nativeCaptureSha256&&path.basename(corner.file)===path.basename(r.nativeCornerDetail.png),'native corner capture is not bound to archive row and restored context');}
 }
 if(!archivePrefix)check(!p.referencePacing&&!p.sourceTiming&&!arg['--reference-archive']&&!arg['--source-course']&&!arg['--source-film']&&!arg['--recovered-native-evidence'],'source/reference pacing is archive-prefix only');
 const {background,overlay,prepareNativePopover}=await import(pathToFileURL(v8file)),rows=p.rows;
 check(p.fps===24&&Number.isInteger(p.sourceFrames)&&[p.width,p.height].every(x=>Number.isInteger(x)&&x>=240&&x%2===0)&&rows.length>0,'unsupported film extent / FPS');
 let cursor=0;
 for(const [i,row] of rows.entries()){
  check(row.state===i+1&&row.eventIndex===i&&row.sourceFrame===cursor&&Number.isInteger(row.hold)&&row.hold>0,'original timing mismatch');
  check(Array.isArray(row.op.keys)&&!row.op.keys.length,'native transaction cannot present historical keys');
  if(row.nativeCornerDetail)check(archivePrefix&&p.width===960&&p.height===540&&row.committedMeshOperation!==false&&typeof prepareNativePopover==='function'&&!row.presentationCrop,'native corner requires archive source, uncropped context and existing V8 popover');
  cursor+=row.hold;
 }
 check(cursor===p.sourceFrames,'film hold coverage differs');
 for(const src of [planfile,v8file,...rows.map(r=>r.png),...rows.filter(r=>r.nativeCornerDetail).map(r=>r.nativeCornerDetail.png)]){
  check(outside(out,src),'output overlaps immutable inputs');
 }
 await fs.mkdir(out,{recursive:false});const frameDir=path.join(out,'frames');await fs.mkdir(frameDir);
 const W=p.height>p.width?Math.max(800,p.width):Math.max(1280,p.width),H=Math.round(W*p.height/p.width),sx=W/p.width,sy=H/p.height;
 const title=p.title.split(' · ').at(-1);
 const visual={title,credit:archivePrefix?'Arachne 工程复现':'Arachne 原生事务',creditX:Math.min(W-400,Math.max(155,50+Array.from(title).length*27)),theme:'建模过程 / NATIVE TRANSACTION',intro:'已验证的原生终态 · 成品独立预览',outro:'原生终态 · 不含历史按键'};
 const plan={W,H,fps:p.fps,frames:{length:p.sourceFrames},chapters:p.chapters.map(c=>({...c,start:c.sourceFrame})),visual};
 const report={schema:'bams-native-transaction-v8-composite-v1',status:'rendering',renderer:'existing exact V8 background + overlay; original native RGBA',v8GitBlob:PIN,planSha256:sha(await fs.readFile(planfile)),sourceArchiveSha256:p.sourceArchiveSha256,sourceCourseSha256:p.sourceCourseSha256,sourceEventsSha256:p.sourceEventsSha256,sourceTimelineSha256:p.sourceTimelineSha256,nativeReportSha256:p.nativeReportSha256,width:p.width,height:p.height,fps:p.fps,frames:p.sourceFrames,seconds:p.sourceFrames/p.fps,sourceEventCount:rows.length,heroSeparate:true,historicalKeys:false,holds:[]};
 if(archivePrefix){report.schema='bams-native-archive-prefix-composite-v1';report.sourceKind='archive-only-prefix';report.sourceGLBSha256=p.sourceGLBSha256;report.derivedTeachingTiming=true;report.replayReportSha256=p.replayReportSha256;report.authoringReceipts=false;report.sourceFilm=false;report.recipeOperations=p.recipeOperations??rows.length;report.storedMatrixFrames=p.storedMatrixFrames??0;report.displayStateCount=rows.length;}
 if(p.referencePacing)report.referencePacing=p.referencePacing;
 if(p.sourceTiming){report.sourceTiming=p.sourceTiming;report.derivedTeachingTiming=false;}
 const point=a=>a==null?null:[a[0]*sx,a[1]*sy];
 async function composite(row,hero=false){
  const native=await fs.readFile(row.png);
  const meta=await sharp(native).metadata();
  check(sha(native)===row.nativeCaptureSha256&&meta.hasAlpha&&meta.width===p.width&&meta.height===p.height,'native pixel identity mismatch');
  const crop=hero?null:row.presentationCrop;
  let layer=native;
  if(crop){
    check(crop.scope==='same source pixels, no new geometry detail'&&Number.isInteger(crop.left)&&Number.isInteger(crop.top)&&Number.isInteger(crop.width)&&Number.isInteger(crop.height)&&crop.left>=0&&crop.top>=0&&crop.width>0&&crop.height>0&&crop.left+crop.width<=p.width&&crop.top+crop.height<=p.height&&Math.abs(crop.width/crop.height-p.width/p.height)<1e-9&&Math.abs(crop.factor-p.width/crop.width)<1e-9&&crop.factor<=2.4,'invalid presentation crop');
    layer=await sharp(native).extract({left:crop.left,top:crop.top,width:crop.width,height:crop.height}).resize(p.width,p.height).png().toBuffer();
  }
  const adjust=(v,i)=>crop?(v-(i%2?crop.top:crop.left))*crop.factor:v;
  const adjPoint=a=>a==null?null:point(a.map(adjust));
  const r={grid:row.grid.map(g=>g.map((v,i)=>adjust(v,i)*(i%2?sy:sx))),anchors:{active:adjPoint(row.anchors.active),source:adjPoint(row.anchors.source)}};
  const sourceClear=row.anchors.source!=null&&(row.anchors.active==null||Math.abs(r.anchors.active[1]-r.anchors.source[1])>72);
  const f=hero?{kind:'intro',index:0,phase:null}:{kind:'operation',index:row.sourceFrame,phase:row.phase,confirmed:true,op:crop?{...row.op,status:row.op.status+' · 同源像素取景 ×'+crop.factor.toFixed(1)}:row.op,
   active:row.anchors.active?0:null,activeLabel:'操作对象 · '+(row.op.title.split(' · ').slice(1).join(' · ')||row.op.title),source:sourceClear?0:null,sourceLabel:'复制源 · 原生事务',extraSvg:axisSvg(row.axisDirections,W,H)};
  // A native corner capture is a separate, hash-verified full viewport of
  // the same archive prefix. Refit the original wide image, never crop it.
  const corner=hero?null:row.nativeCornerDetail;
  let detailLayout=null,targetRect=row.targetRect,groupRect=row.nativeAlphaBounds;
  if(corner){
   const validRect=q=>Array.isArray(q)&&q.length===4&&q.every(Number.isFinite)&&q[0]>=0&&q[1]>=0&&q[2]<=p.width&&q[3]<=p.height&&q[0]<q[2]&&q[1]<q[3];
   check(typeof corner.png==='string'&&typeof corner.sha256==='string'&&/^[0-9a-f]{64}$/.test(corner.sha256)&&validRect(corner.contextRect)&&validRect(corner.detailRect)&&Array.isArray(corner.contextPoint)&&corner.contextPoint.length===2&&corner.contextPoint.every(Number.isFinite)&&corner.contextPoint[0]>=Math.max(0,corner.contextRect[0]-5)&&corner.contextPoint[0]<Math.min(p.width,corner.contextRect[2]+5)&&corner.contextPoint[1]>=Math.max(0,corner.contextRect[1]-5)&&corner.contextPoint[1]<Math.min(p.height,corner.contextRect[3]+5)&&typeof corner.caption==='string'&&corner.caption.trim().length>0&&Array.from(corner.caption).length<=24,'invalid source-bound native corner window');
   const detail=await fs.readFile(corner.png),dm=await sharp(detail).metadata();
   check(sha(detail)===corner.sha256&&dm.hasAlpha&&dm.width===p.width&&dm.height===p.height,'native corner pixel identity mismatch');
   // Archive plan projects a true boundary sample up to 4px inward. Recheck
   // its actual context opacity instead of inventing a locator outside pixels.
   const anchorPixel=await sharp(native).extract({left:Math.floor(corner.contextPoint[0]),top:Math.floor(corner.contextPoint[1]),width:1,height:1}).ensureAlpha().raw().toBuffer();
   check(anchorPixel[3]>=250,'native corner locator is outside the visible context model');
   if(corner.detailPoint){
    const q=corner.detailPoint,dr=corner.detailRect;
    check(Array.isArray(q)&&q.length===2&&q.every(Number.isFinite)&&q[0]>=Math.max(0,dr[0]-5)&&q[0]<Math.min(p.width,dr[2]+5)&&q[1]>=Math.max(0,dr[1]-5)&&q[1]<Math.min(p.height,dr[3]+5),'invalid detail visibility locator');
    const pixel=await sharp(detail).extract({left:Math.floor(q[0]),top:Math.floor(q[1]),width:1,height:1}).ensureAlpha().raw().toBuffer();
    check(pixel[3]>=250,'native corner detail locator is outside the visible model');
   }
   const t=contextTransform;
   // Pinned V8 uses logical 1280x720; keep image scaling and anchor mapping
   // proportional to encoded 960x540 output, including a pixel safety halo.
   const physical={left:t.left/sx,top:t.top/sy,width:t.width/sx,height:t.height/sy};
   check(Object.values(physical).every(Number.isInteger),'corner context cannot map to exact encoded pixel bounds');
   layer=await sharp(native).resize(physical.width,physical.height,{fit:'fill'}).extend({left:physical.left,top:physical.top,right:p.width-physical.left-physical.width,bottom:p.height-physical.top-physical.height,background:{r:0,g:0,b:0,alpha:0}}).png().toBuffer();
   const logicalNative=await sharp(layer).resize(W,H,{fit:'fill'}).png().toBuffer();
   const logicalDetail=await sharp(detail).resize(W,H,{fit:'fill'}).png().toBuffer();
   const target=corner.contextPoint.map((v,k)=>v*(k%2?sy:sx)),rect=corner.contextRect.map((v,k)=>v*(k%2?sy:sx));
   const detailRect=corner.detailRect.map((v,k)=>v*(k%2?sy:sx));
   const pop=await prepareNativePopover({sharp,native:logicalNative,detail:logicalDetail,point:contextPoint(target,t),targetRect:contextRect(rect,t),detailRect,label:corner.caption,w:W,h:H});
   check(pop,'no native corner popover safety candidate');
   Object.assign(pop,detailPanelPosition);
   const qx=Math.max(pop.x,Math.min(pop.x+pop.width,pop.point[0])),qy=Math.max(pop.y,Math.min(pop.y+pop.height,pop.point[1]));
   pop.score=Math.hypot(qx-pop.point[0],qy-pop.point[1])+.18*Math.abs(pop.y+pop.height/2-pop.point[1]);
   check(verifyReservedPanel(pop,t,W,H),'unsafe native corner reserved panel');
   const halo=await sharp(logicalNative).extract({left:pop.x-8,top:pop.y-8,width:pop.width+16,height:pop.height+16}).ensureAlpha().raw().toBuffer();
   check(!hasOccupiedAlpha(halo),'corner panel safety halo overlaps native model');
   const [left,top,cw,ch]=detailCrop(corner.detailRect,p.width,p.height);
   const inset=await sharp(detail).extract({left,top,width:cw,height:ch}).resize(pop.rw,pop.rh,{fit:'fill'}).flatten({background:'#182a33'}).png().toBuffer();
   Object.assign(pop,{sourceCrop:[left,top,cw,ch],png:inset.toString('base64')});
   f.active=null;f.source=null;f.popover=pop;f.popupOpacity=1;
   // The captured-corner caption already gives the exact width and segment
   // count. Do not add a redundant semantic popup for the identical value.
   const duplicateCue=corner.caption.replace(/^圆角 · /,'').replace(' / ',' · ')===f.op.cue;
   if(duplicateCue)f.op={...f.op,cue:''};
   r.grid=r.grid.map(line=>[...contextPoint(line.slice(0,2),t),...contextPoint(line.slice(2),t)]);
   for(const name of ['active','source'])r.anchors[name]=contextPoint(r.anchors[name],t);
   const physicalRect=q=>contextRect(q.map((v,k)=>v*(k%2?sy:sx)),t).map((v,k)=>v/(k%2?sy:sx));
   targetRect=physicalRect(corner.contextRect);groupRect=physicalRect(row.nativeAlphaBounds);
   const {png,...layout}=pop;
   detailLayout={...layout,nativeSha256:corner.sha256,contextCaptureSha256:row.nativeCaptureSha256,contextPoint:corner.contextPoint,contextRect:corner.contextRect,detailRect:corner.detailRect,detailPoint:corner.detailPoint??null,contextTransform:{...t},contextTransformEncoded:physical,detailCropEncoded:[left,top,cw,ch],...(duplicateCue?{sourceCue:row.op.cue,cueDisplayedInCaption:true}:{}),modelOverlap:0,popupOpacity:1,activeCalloutSuppressed:true};
  }
  const bg=await sharp(background(f,r,W,H)).resize(p.width,p.height).png().toBuffer();
  if(archivePrefix&&!hero){
   const scaled=a=>a.map((v,k)=>v*(k%2?sy:sx));
   const floatingArgs={overlay,render:r,plan,...(sourceLabels?{sourceEventLabel:row.sourceEvent}:{}),hudEvidence:{level:'procedural',basis:'exact archived recipe prefix, not GUI input'},sourceStep:row.measuredSizeM?{params:{size:row.measuredSizeM}}:null,targetRect:scaled(targetRect),groupRect:scaled(groupRect),popoverRect:detailLayout?[detailLayout.x,detailLayout.y,detailLayout.x+detailLayout.width,detailLayout.y+detailLayout.height]:null,region:[24,H*205/720+12,W-24,H-135],occupied:alphaOccupancy(await sharp(layer).ensureAlpha().raw().toBuffer(),p.width,p.height,W,H)};
   let floating=floatingHudOverlay({...floatingArgs,frame:{...f,activeLabel:row.sourceObjectName}});
   let compactTitle=false;
   if(row.nativeType==='assignMaterial'&&floating.popups.some(p=>p.kind==='operation'&&p.mode==='suppressed-no-safe-space')){
    const retry=floatingHudOverlay({...floatingArgs,frame:{...f,activeLabel:row.sourceObjectName,op:{...f.op,title:'设置材质'}}});
    if(!retry.popups.some(p=>p.mode==='suppressed-no-safe-space')){floating=retry;compactTitle=true;}
   }
   // When a large native object consumes the old central popup band, try
   // the existing safe layout in the remaining viewport. Keep the fixed
   // header, bottom rail and left coordinate axes outside the candidate box.
   // No geometry crop, new glyph style, or fabricated key; old successful
   // layouts stay byte-identical.
   let extendedRegion=false;
   const hiddenCount=h=>h.popups.filter(p=>p.mode==='suppressed-no-safe-space').length;
   if(!detailLayout&&hiddenCount(floating)>0){
    const frame={...f,activeLabel:row.sourceObjectName,...(compactTitle?{op:{...f.op,title:'设置材质'}}:{})};
    const region=[Math.ceil(140*W/1280),Math.ceil(118*H/720),W-24,H-Math.ceil(54*H/720)];
    const retry=floatingHudOverlay({...floatingArgs,region,frame});
    if(hiddenCount(retry)<hiddenCount(floating)){floating=retry;extendedRegion=true;}
    if(row.nativeType==='assignMaterial'&&hiddenCount(floating)>0&&!compactTitle){
     const compact=floatingHudOverlay({...floatingArgs,region,frame:{...frame,op:{...f.op,title:'设置材质'}}});
     if(hiddenCount(compact)<hiddenCount(floating)){floating=compact;compactTitle=true;extendedRegion=true;}
    }
   }
   let sourceLabelFallback=false;
   if(sourceLabels&&floating.popups.some(p=>p.kind==='semantic'&&p.mode==='suppressed-no-safe-space')){
    const frame={...f,activeLabel:row.sourceObjectName,...(compactTitle?{op:{...f.op,title:'设置材质'}}:{})};
    const region=extendedRegion?[Math.ceil(140*W/1280),Math.ceil(118*H/720),W-24,H-Math.ceil(54*H/720)]:floatingArgs.region;
    const retry=floatingHudOverlay({...floatingArgs,region,frame,sourceEventLabel:null});
    if(hiddenCount(retry)<hiddenCount(floating)){floating=retry;sourceLabelFallback=true;}
   }
   check(floating.header.operation===''&&floating.header.status==='','archive popup must not bloat header');
   const measured=await makeMeasuredHudBackdrop({sharp,overlay,floating,render:r,plan,width:p.width,height:p.height});
   report.popupProof??=[];report.popupProof.push({state:row.state,operation:floating.operation,...(sourceLabels?{sourceEvent:row.sourceEvent,sourceLabelFallback}:{}),...(extendedRegion?{extendedRegionBasis:'same pinned popup layout; header, axis and rail excluded'}:{}),...(compactTitle?{sourceOperationTitle:row.op.title,compactTitleBasis:'material name preserved in source; exact action and color remain visible'}:{}),popups:floating.popups.map(p=>p.kind==='dimensions'?{...p,basis:'actual archive prefix world AABB, XYZ displayed in metres; rounded',rawMeasuredSizeM:row.measuredSizeM}:p),placement:floating.placement,header:floating.header,...(detailLayout?{nativeCornerDetail:detailLayout}:{})});
   const hud=await sharp(floating.svg).resize(p.width,p.height).png().toBuffer();
   return sharp(bg).composite([{input:layer},measured.layer,{input:hud}]).png().toBuffer();
  }
  const hud=await sharp(overlay(f,r,plan)).resize(p.width,p.height).png().toBuffer();return sharp(bg).composite([{input:layer},{input:hud}]).png().toBuffer();
 }
 for(const row of rows){
  const png=await composite(row),file=path.join(frameDir,String(row.state).padStart(4,'0')+'.png');
  await fs.writeFile(file,png);
  report.holds.push({state:row.state,eventIndex:row.eventIndex,...(archivePrefix?{recipeStep:row.recipeStep??null,matrixFrameAt:row.matrixFrameAt??null,committedMeshOperation:row.committedMeshOperation??true,matrixAnglesDegrees:row.matrixAnglesDegrees??[],matrixTranslationsMm:row.matrixTranslationsMm??[]}:{}),sourceFrame:row.sourceFrame,hold:row.hold,...(p.referencePacing?{uncompressedSourceFrame:row.uncompressedSourceFrame,uncompressedHold:row.uncompressedHold}:{}),nativeCaptureSha256:row.nativeCaptureSha256,checkpointSha256:row.checkpointSha256,frameSha256:sha(png),activeAnchor:row.anchors.active,sourceAnchor:row.anchors.source,sourceLine:row.sourceLine,presentationCrop:row.presentationCrop??null});
 }
 const hero=await composite(rows.at(-1),true); await fs.writeFile(path.join(out,'hero.png'),hero);
 report.heroSha256=sha(hero);
 // Preserve exact discrete holds rather than adding an intro to the original timing.
 // concat demuxer still input is nominally 25fps; use image2 repeated hardlinks
 // and a fixed 24fps sequence instead (one PNG per true capture, no model work).
 const sequence=path.join(out,'sequence');await fs.mkdir(sequence);
 let frame=0;
 for(const row of rows)for(let i=0;i<row.hold;i++)await fs.link(path.join(frameDir,String(row.state).padStart(4,'0')+'.png'),path.join(sequence,String(frame++).padStart(6,'0')+'.png'));
 check(frame===p.sourceFrames,'wrong encoded frame count');
 const video=path.join(out,'lesson-geometry.mp4');
 await run('ffmpeg',['-hide_banner','-loglevel','error','-n','-framerate','24','-start_number','0','-i',path.join(sequence,'%06d.png'),'-frames:v',String(frame),'-c:v','libx264','-threads','2','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-an','-movflags','+faststart',video],{timeout:120000,maxBuffer:1024*1024});
 const {stdout}=await run('ffprobe',['-v','error','-show_streams','-show_format','-of','json',video]);
 const probe=JSON.parse(stdout),s=probe.streams[0];
 check(probe.streams.length===1&&s.codec_type==='video'&&s.avg_frame_rate==='24/1'&&Number(s.nb_frames)===frame&&s.width===p.width&&s.height===p.height&&Math.abs(Number(probe.format.duration)-report.seconds)<1/24,'presentation movie differs from source frame count, duration or extent');
 report.videoSha256=sha(await fs.readFile(video));report.videoBytes=(await fs.stat(video)).size;
 // Check all first/middle holds from the actual decoded movie, not player seeks.
 const sampleW=96,sampleH=Math.round(sampleW*p.height/p.width),pix=sampleW*sampleH*3;
 const samples=new Set(rows.flatMap(r=>[r.sourceFrame,r.sourceFrame+Math.floor(r.hold/2)]));
 const decoder=spawn('ffmpeg',['-v','error','-threads','1','-i',video,'-vf','scale='+sampleW+':'+sampleH+':flags=area','-f','rawvideo','-pix_fmt','rgb24','-'],{stdio:['ignore','pipe','inherit']});
 const exit=new Promise((resolve,reject)=>{decoder.once('error',reject);decoder.once('close',resolve)});
 let pending=Buffer.alloc(0),decodedCount=0;const decoded=new Map();
 for await(const chunk of decoder.stdout){
  pending=Buffer.concat([pending,chunk]);
  while(pending.length>=pix){
   if(samples.has(decodedCount))decoded.set(decodedCount,Buffer.from(pending.subarray(0,pix)));
   pending=pending.subarray(pix);decodedCount++;
  }
 }
 check(await exit===0&&pending.length===0&&decodedCount===frame&&decoded.size===samples.size,'decoded hold sample count differs');
 let worst=0;
 for(const row of rows){
  const ref=await sharp(path.join(frameDir,String(row.state).padStart(4,'0')+'.png')).resize(sampleW,sampleH,{kernel:'cubic'}).removeAlpha().raw().toBuffer();
  for(const index of new Set([row.sourceFrame,row.sourceFrame+Math.floor(row.hold/2)])){
   let error=0;const image=decoded.get(index);for(let j=0;j<pix;j++)error+=Math.abs(ref[j]-image[j]);worst=Math.max(worst,error/pix);
  }
 }
 check(worst<8,'decoded presentation hold differs from actual composition');
 report.decodedParity={samples:samples.size,maxMeanAbsoluteRGB8Error:worst,thresholdRGB8:8};
 report.status='passed';await fs.writeFile(path.join(out,'presentation-report.json'),JSON.stringify(report,null,2)+'\n');await fs.rm(sequence,{recursive:true});
 console.log(JSON.stringify({status:report.status,frames:report.frames,seconds:report.seconds,events:rows.length,videoSha256:report.videoSha256,decodedParity:report.decodedParity}));
}
if(import.meta.url===pathToFileURL(process.argv[1]||'').href)await main();
