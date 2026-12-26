/** Validate editorial visibility-close rows without interpreting offline evidence as native proof. */
export const VISIBILITY_CLOSE_MODE='visibility-close';
export const VISIBILITY_CLOSE_WHY='occluded terminal part: independent view';
export const VISIBILITY_PAIR_POLICY='first-blocked-pair-v1';
export const VISIBILITY_PAIR_WHY='occluded neighboring parts: independent view';
export function visibleAutoDetailSteps(director){
 const reps=(director?.sourceGroup?.layout?.repSteps??director?.sourceGroup?.repSteps??[]).slice(0,3);
 const close=director?.visibilityClose;
 return close?.policy===VISIBILITY_PAIR_POLICY&&Array.isArray(close?.steps)?reps.filter(n=>!close.steps.includes(n)):reps;
}
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const cameraKeys=c=>JSON.stringify(Object.fromEntries(Object.entries(c||{}).sort(([a],[b])=>a.localeCompare(b))));
const sameCamera=(a,b)=>cameraKeys(a)===cameraKeys(b);
const nearCamera=(a,b)=>!!a&&!!b&&a.projection===b.projection&&Number.isFinite(a.fov)&&Math.abs(a.fov-b.fov)<=1e-6&&
 ['eye','target','up'].every(k=>Array.isArray(a[k])&&Array.isArray(b[k])&&a[k].length===3&&b[k].length===3&&
 a[k].every((x,i)=>Number.isFinite(x)&&Math.abs(x-b[k][i])<=1e-6));
const increasing=v=>Array.isArray(v)&&v.length>0&&v.every((x,i)=>Number.isInteger(x)&&x>0&&(i===0||x>v[i-1]));
export function validateVisibilityClose(director,detailSteps=[]){
 if(!director)return null;
 const rows=director.frames.filter(r=>r.mode===VISIBILITY_CLOSE_MODE);
 if(director.frames.some(r=>r.mode!==VISIBILITY_CLOSE_MODE&&[VISIBILITY_CLOSE_WHY,VISIBILITY_PAIR_WHY].includes(r.why)))throw Error('Unmarked visibility-close row');
 if(!rows.length){
  if(director.visibilityClose!==undefined)throw Error('Visibility-close declaration without rows');
  return null;
 }
 const close=director.visibilityClose,why=close?.policy===VISIBILITY_PAIR_POLICY?VISIBILITY_PAIR_WHY:VISIBILITY_CLOSE_WHY;
 if((close?.policy!==undefined&&close.policy!==VISIBILITY_PAIR_POLICY)||director.sourceGroup?.kind!=='verified-native-chapter-span'||!close||
    !increasing(close.steps)||!increasing(close.groupSteps)||close.steps.some(n=>!close.groupSteps.includes(n)||detailSteps.includes(n))||
    !close.camera||close.camera.projection!=='perspective'||close.groupSteps.some(n=>n<director.sourceStart||n>=director.sourceStart+director.sourceStepCount))throw Error('Invalid visibility-close declaration or conflicts with linked detail');
 const actualSteps=[...new Set(rows.map(r=>r.sourceStep))];
 if(!same(actualSteps,close.steps)||
    rows.some((r,i)=>r.why!==why||!r.representative||!sameCamera(r.camera,close.camera)||
                     (i>0&&r.frame!==rows[i-1].frame+1))||
    director.frames.some(r=>close.steps.includes(r.sourceStep)&&r.mode!==VISIBILITY_CLOSE_MODE))
     throw Error('Visibility-close rows must form one shared camera hold on all declared states');
 return close;
}
/** Build evidence only after actual camera/readback, native ray, and PNG capture. */
export function visibilityRevealEvidence(row,shot,name,node,rawFile,rawSha256,rawAnchorPixel,width,height){
 const p=row.visibilityProbe,c=row.actualCamera;
 if(shot.mode!==VISIBILITY_CLOSE_MODE||shot.sourceStep!==row.step||shot.frame!==row.outputIndex-1||typeof name!=='string'||!name||!row.anchor||!p||p.firstHitTarget!==name||
    !same(row.anchor,p.anchor)||!Array.isArray(row.anchor)||row.anchor.length!==2||
    !row.anchor.every(Number.isFinite)||row.anchor[0]<0||row.anchor[0]>=width||
    row.anchor[1]<height*255/720||row.anchor[1]>height*666/720||
    !Number.isInteger(p.sampleCount)||!Number.isInteger(p.inFrustumSamples)||
    !Number.isInteger(p.targetFirstHits)||!Number.isInteger(p.safeFirstHits)||
    !(p.sampleCount>=p.inFrustumSamples&&p.inFrustumSamples>=p.targetFirstHits&&p.targetFirstHits>=p.safeFirstHits&&p.safeFirstHits>=1)||
    !nearCamera(c,shot.camera)||!Number.isInteger(node)||node<0||
    row.visible!==row.step||!Number.isInteger(row.triangles)||row.triangles<1||
    !Array.isArray(rawAnchorPixel?.rgba)||rawAnchorPixel.rgba.length!==4||
    rawAnchorPixel.rgba.some(v=>!Number.isInteger(v)||v<0||v>255)||rawAnchorPixel.rgba[3]===0||
    rawAnchorPixel.x!==Math.min(width-1,Math.floor(row.anchor[0]))||
    rawAnchorPixel.y!==Math.min(height-1,Math.floor(row.anchor[1]))||
    rawFile!=='native-reveal/'+String(row.outputIndex).padStart(6,'0')+'.png'||!/^[0-9a-f]{64}$/.test(rawSha256))
  throw Error('Missing actual native visibility-close evidence '+row.step);
 const interior=p.interiorSelection;
 if(shot.why===VISIBILITY_PAIR_WHY){
  if(!interior||interior.policy!==INTERIOR_ANCHOR_POLICY||interior.radiusPixels!==INTERIOR_RADIUS||
     interior.minNeighborhoodAlpha!==255||rawAnchorPixel.rgba[3]!==255||
     row.anchor.some(v=>v-Math.floor(v)!==.5)||
     !Array.isArray(interior.seed)||interior.seed.length!==2||!interior.seed.every(Number.isFinite)||
     interior.seed[0]<0||interior.seed[0]>=width||interior.seed[1]<height*255/720||interior.seed[1]>height*666/720||
     row.anchor.some((v,i)=>Math.abs(Math.floor(v)-Math.floor(interior.seed[i]))>INTERIOR_RADIUS)||
     !Number.isInteger(interior.seedIndex)||interior.seedIndex<0||interior.seedIndex>=p.safeFirstHits||
     !Number.isInteger(interior.candidateCount)||interior.candidateCount<1||interior.candidateCount>INTERIOR_MAX_CANDIDATES||
     !Number.isInteger(interior.checked)||interior.checked<1||interior.checked>interior.candidateCount)
      throw Error('Missing strict interior native visibility-close evidence '+row.step);
 }else if(interior!==undefined)throw Error('Unexpected interior anchor policy');
 return {kind:'native-full-frame',step:row.step,visible:row.visible,triangles:row.triangles,
  camera:shot.camera,actualCamera:c,anchor:row.anchor,firstHitTarget:name,firstHitNode:node,
  sampleCount:p.sampleCount,inFrustumSamples:p.inFrustumSamples,targetFirstHits:p.targetFirstHits,safeFirstHits:p.safeFirstHits,
  rawAnchorPixel,rawFile,rawSha256,...(interior?{interiorSelection:interior}:{})};
}

/** Pixel-center scan: only for automatic pair reveals. Input is the exact
 * decoded native RGBA capture, not scene color guesses or processed footage.
 * Candidates stay within a fixed 7×7 stencil of an already safe first-hit
 * sample. Raster opacity alone never establishes object membership; caller
 * MUST re-ray each candidate against the full native prefix before use.
 */
export const INTERIOR_ANCHOR_POLICY='opaque-interior-pixel-v1';
export const INTERIOR_RADIUS=3,INTERIOR_MAX_SEEDS=25,INTERIOR_MAX_CANDIDATES=128;
export function opaqueInteriorCandidates(rgba,width,height,seeds){
 if(!Number.isInteger(width)||width<3||!Number.isInteger(height)||height<3||
    !ArrayBuffer.isView(rgba)||rgba.BYTES_PER_ELEMENT!==1||rgba.length!==width*height*4||
    !Array.isArray(seeds)||seeds.length<1||seeds.length>INTERIOR_MAX_SEEDS||
    seeds.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||p[0]<0||p[0]>=width||
        p[1]<height*255/720||p[1]>height*666/720))throw Error('Invalid strict interior scan input');
 const candidates=[],seen=new Set();
 for(const [seedIndex,seed] of seeds.entries()){
  const sx=Math.floor(seed[0]),sy=Math.floor(seed[1]),local=[];
  for(let y=sy-INTERIOR_RADIUS;y<=sy+INTERIOR_RADIUS;y++)for(let x=sx-INTERIOR_RADIUS;x<=sx+INTERIOR_RADIUS;x++){
   if(x<1||x>=width-1||y<1||y>=height-1||y+.5<height*255/720||y+.5>height*666/720)continue;
   let opaque=true;
   for(let dy=-1;dy<=1&&opaque;dy++)for(let dx=-1;dx<=1;dx++)if(rgba[((y+dy)*width+x+dx)*4+3]!==255){opaque=false;break;}
   if(opaque)local.push({point:[x+.5,y+.5],seed:[...seed],seedIndex,dist:(x+.5-seed[0])**2+(y+.5-seed[1])**2});
  }
  local.sort((a,b)=>a.dist-b.dist||a.point[1]-b.point[1]||a.point[0]-b.point[0]);
  for(const {point,seed,seedIndex} of local){
   const key=point.join(',');if(seen.has(key))continue;seen.add(key);
   candidates.push({point,seed,seedIndex});
   if(candidates.length===INTERIOR_MAX_CANDIDATES)return candidates;
  }
 }
 return candidates;
}
