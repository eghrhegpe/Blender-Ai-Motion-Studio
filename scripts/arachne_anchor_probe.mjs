// Bounded diagnostic of a verified director camera plan, not a film or release.
// Preserve absolute camera-plan indices: no re-timing or rewritten chapter plan.
export function anchorProbeShots(plan, selector) {
 if(typeof selector!=='string'||!/^\d+(,\d+)*$/.test(selector))throw Error('Anchor probe requires comma-separated absolute source steps');
 const requested=selector.split(',').map(Number);
 if(requested.length>32||requested.some((n,i)=>!Number.isSafeInteger(n)||n<1||(i&&n<=requested[i-1])))throw Error('Anchor probe requires 1–32 unique increasing source steps');
 if(!plan||plan.sourceGroup?.kind!=='verified-native-chapter-span'||!Array.isArray(plan.frames))throw Error('Anchor probe requires independently verified chapter plan');
 return requested.map(step=>{
  const candidates=plan.frames.filter(row=>row.sourceStep===step&&row.representative&&row.mode!=='visibility-close');
  if(!candidates.length)throw Error('Anchor probe step is not a representative wide-camera frame: '+step);
  return candidates[Math.floor(candidates.length/2)];
 });
}
