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
 return {kind:'native-full-frame',step:row.step,visible:row.visible,triangles:row.triangles,
  camera:shot.camera,actualCamera:c,anchor:row.anchor,firstHitTarget:name,firstHitNode:node,
  sampleCount:p.sampleCount,inFrustumSamples:p.inFrustumSamples,targetFirstHits:p.targetFirstHits,safeFirstHits:p.safeFirstHits,
  rawAnchorPixel,rawFile,rawSha256};
}
