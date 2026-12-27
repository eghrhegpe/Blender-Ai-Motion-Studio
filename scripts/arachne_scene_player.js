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

// 归档播放器是竖屏优先：player.html 的视频源写死 portrait.mp4，player.js 里 format='portrait'，
// 而这套文件同时打进 tutorial.zip，动它就要改离线包和 SHA-256。宽容器里竖屏只是中间一条画面，
// 所以这里按容器宽度选一次画幅；之后用户点「竖屏 / 横屏」仍以归档播放器自己的 switchFormat 为准。
(() => {
 const landscapeButton=document.getElementById('l'), video=document.getElementById('video');
 if(!landscapeButton||!video)return;
 if(typeof format==='undefined'||format!=='portrait')return;
 if(!matchMedia('(min-width:900px)').matches)return;
 landscapeButton.click();
})();
