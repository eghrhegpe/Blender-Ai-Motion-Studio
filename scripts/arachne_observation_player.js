'use strict';
// Viewing derivative only. Full-player.js continues to own original step seeking.
(() => {
 const o=globalThis.ARACHNE_FULL?.observation;
 const $o=id=>document.getElementById(id), s=$o('observationVideo'), button=$o('openObservation');
 const full=$o('fullWorkspace'), nav=$o('fullNavigation'), section=$o('layout-observation');
 const jump=$o('observationJump'), status=$o('observationStatus'), original=$o('video');
 if(!s||!button||!full||!nav||!section||!jump||!o||typeof seekStep!=='function')return;
 const rows=o.samples;
 let selected=null,valid=false,active=false;
 const samePlan=Array.isArray(rows)&&rows.length===o.sampledCount&&rows.length>0&&o.fps===24&&
  Number.isInteger(o.frames)&&o.frames>0&&Array.isArray(o.sourceRange)&&o.sourceRange.length===2&&
  rows.every((r,i)=>Number.isInteger(r.step)&&r.step>0&&r.startFrame===(i?rows[i-1].endFrame:0)&&
     Number.isInteger(r.endFrame)&&r.endFrame>r.startFrame&&Array.isArray(r.covered)&&r.covered[1]===r.step&&
     r.covered[0]===(i?rows[i-1].step+1:o.sourceRange[0])&&
     ['representative','growth-checkpoint','unclassified-preserved'].includes(r.kind))&&
  rows[0].step===o.sourceRange[0]&&rows.at(-1).step===o.sourceRange[1]&&rows.at(-1).endFrame===o.frames;
 if(!samePlan){button.disabled=true;return;}
 function show(open){
  active=open;
  if(open){original.pause();section.hidden=false;full.hidden=true;nav.hidden=true;button.setAttribute('aria-pressed','true');}
  else{s.pause();section.hidden=true;full.hidden=false;nav.hidden=false;button.setAttribute('aria-pressed','false');}
 }
 function update(){
  if(!valid)return;
  const frame=Math.min(o.frames-1,Math.max(0,Math.floor(s.currentTime*o.fps)));
  const r=rows.find(x=>x.startFrame<=frame&&frame<x.endFrame);if(!r)return;
  selected=r.step;
  $o('observationState').textContent='原片第 '+r.step+' 步 · '+({representative:'代表状态','growth-checkpoint':'生长检查点','unclassified-preserved':'未分类状态·原速'}[r.kind]);
  $o('observationPart').textContent=globalThis.ARACHNE_FULL.parts[r.step-1]?.name||'';
  $o('observationCoverage').textContent=r.covered[0]===r.covered[1]?'本拍摄点对应一个原始状态':'本拍摄点覆盖原片第 '+r.covered[0]+'—'+r.covered[1]+' 步，未单独展示的步骤仍在完整原片。';
  jump.disabled=Boolean($o('go')?.disabled);
 }
 s.addEventListener('loadedmetadata',()=>{
  const videoData=globalThis.ARACHNE_FULL.formats[globalThis.ARACHNE_FULL.defaultFormat];
  valid=Number.isFinite(s.duration)&&Math.abs(s.duration-o.frames/o.fps)<1/o.fps+.002&&
    s.videoWidth===videoData.width&&s.videoHeight===videoData.height;
  if(!valid){button.disabled=true;status.textContent='摘要画幅或时间轴不匹配。';show(false);$o('status').textContent='布局摘要与验证不匹配；完整原片不受影响。';return;}
  update();
 });
 s.addEventListener('error',()=>{valid=false;button.disabled=true;show(false);$o('status').textContent='布局摘要无法读取；完整原片不受影响。';});
 for(const event of ['timeupdate','seeked','play','pause','ended'])s.addEventListener(event,update);
 original.addEventListener('loadedmetadata',update);
 button.onclick=()=>{if(!active){show(true);if(s.readyState===0)s.load();}else show(false);};
 $o('closeObservation').onclick=()=>show(false);
 jump.onclick=()=>{if(!valid||selected==null||$o('go').disabled)return;show(false);seekStep(selected);};
 if(location.hash==='#layout-observation')button.click();
})();
