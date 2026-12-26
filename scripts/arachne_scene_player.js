'use strict';
// Use the archival player as the authoritative timestamp/state resolver.
(() => {
 const select=document.getElementById('sceneChapter'), v=document.getElementById('video'), progress=document.getElementById('seek');
 if(!select||!v||!progress||typeof stepAt!=='function'||typeof startTime!=='function'||!lesson)return;
 for(const [i,s] of lesson.steps.entries()){
   const option=document.createElement('option');option.value=String(i);
   option.textContent=(i+1)+' · '+(s.title||'原生阶段');select.append(option);
 }
 function sync(){
   if(!lesson){select.disabled=true;return;}
   select.disabled=false;
   const i=stepAt(v.currentTime);
   select.value=i>=0&&i<lesson.steps.length?String(i):'';
 }
 select.addEventListener('change',()=>{
   if(!lesson||v.seeking||switching)return;
   const s=lesson.steps[Number(select.value)];if(!s)return;
   v.pause();progress.value=String(startTime(s));
   progress.dispatchEvent(new Event('input',{bubbles:true}));
 });
 for(const event of ['loadedmetadata','timeupdate','seeked']) v.addEventListener(event,sync);
 sync();
})();
