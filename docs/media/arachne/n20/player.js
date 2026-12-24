
'use strict';
const $=id=>document.getElementById(id),v=$('video'),seek=$('seek'),clock=$('clock'),play=$('play'),stageName=$('stageName');
let lesson=null,mode='quick',armed=null,autoStopped=null,format='portrait',switching=false,shownStep=undefined;
const finiteInteger=n=>Number.isInteger(n)&&n>=0;
function validateLesson(x){
 if(!x||!Number.isFinite(x.fps)||x.fps<=0||!finiteInteger(x.frames)||x.frames<=0||
    !finiteInteger(x.introEndFrame)||!finiteInteger(x.outroStartFrame)||
    !Array.isArray(x.steps)||!x.steps.length)throw Error('invalid native lesson timing');
 let cursor=x.introEndFrame;
 const ids=new Set();
 for(const s of x.steps){
  if(!finiteInteger(s.index)||ids.has(s.index)||!finiteInteger(s.startFrame)||s.startFrame!==cursor||
     !finiteInteger(s.commitFrame)||s.commitFrame<s.startFrame||
     !finiteInteger(s.endFrameExclusive)||s.endFrameExclusive<=s.commitFrame)
   throw Error('invalid native step frame boundary');
  ids.add(s.index);cursor=s.endFrameExclusive;
 }
 if(cursor!==x.outroStartFrame||x.outroStartFrame>x.frames)throw Error('native timing not contiguous');
 return x;
}
const fmt=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(Math.floor(t%60)).padStart(2,'0');
const startTime=s=>(s.startFrame+.5)/lesson.fps;
// Hold only a few frames into the already committed stage so its native
// detail popup fade-in can finish. Never cross the next recorded stage.
const pauseFrame=s=>Math.min(s.commitFrame+6,s.endFrameExclusive-1);
const commitTime=s=>(pauseFrame(s)+.5)/lesson.fps;
const timeFrame=t=>Math.floor(t*lesson.fps+.00001);
const stepAt=t=>{
 if(!lesson)return -1;
 const f=timeFrame(t);
 if(f<lesson.introEndFrame)return -1;
 if(f>=lesson.outroStartFrame)return lesson.steps.length;
 return lesson.steps.findIndex(s=>f>=s.startFrame&&f<s.endFrameExclusive);
};
function message(t=''){$('statusMsg').textContent=t}
function setMode(m){
 if(m==='practice'&&!lesson)return;
 mode=m;$('practice').setAttribute('aria-pressed',String(m==='practice'));$('quick').setAttribute('aria-pressed',String(m==='quick'));
 armed=null;autoStopped=null;
 if(m==='practice'&&!v.paused)armNextCommit(v.currentTime);
 update();
}
try{lesson=validateLesson(globalThis.LESSON_STEPS);setMode('practice')}
catch{message('仅快速回放：没有通过验证的原生阶段时间标记。')}
function mediaValid(){
 if(lesson&&Number.isFinite(v.duration)&&Math.abs(v.duration-lesson.frames/lesson.fps)>1/lesson.fps+.002){
  lesson=null;setMode('quick');message('成片与原生时间标记不匹配，已关闭自动停顿。')
 }
 $('practice').disabled=!lesson;
}
function node(type,t,cls){const n=document.createElement(type);if(t!=null)n.textContent=String(t);if(cls)n.className=cls;return n}
function description(p){
 if(p.text!=null&&String(p.text).length)return String(p.text);
 if(typeof p.value==='string')return p.value;
 if(Array.isArray(p.value))return p.value.map(x=>typeof x==='object'?JSON.stringify(x):String(x)).join(' × ');
 return p.value===undefined?'':JSON.stringify(p.value);
}
function addParameters(parent,parameters){
 if(!Array.isArray(parameters)||!parameters.length)return false;
 const dl=node('dl');for(const p of parameters){
  if(!p||typeof p!=='object'||p.label==null)continue;
  const row=node('div',null,'datum'),val=node('dd',description(p));
  row.append(node('dt',p.label),val);
  if(p.text&&p.value!==undefined&&typeof p.value!=='string')row.append(node('dd','原值：'+JSON.stringify(p.value)));
  if(p.basis)row.append(node('div',p.basis,'basis'));
  if(p.guiCandidate&&typeof p.guiCandidate==='object'){
   const g=p.guiCandidate;const value=g.value===undefined?'':Array.isArray(g.value)?(g.value.length===3?g.value.map((n,i)=>'XYZ'[i]+' '+n).join(' · '):g.value.join(', ')):JSON.stringify(g.value);
   const menu=Array.isArray(g.menu)?g.menu.join(' › '):g.menu||'';
   row.append(node('dd','界面候选：'+value+(g.unit?' '+g.unit:'')+(menu?' · '+menu:'')),node('div',g.basis||'界面候选（未核验）','basis'));
  }
  dl.append(row);
 }
 if(!dl.children.length)return false;
 parent.append(dl);return true;
}
function appendObjects(container,objects){
 if(!Array.isArray(objects)||!objects.length)return;
 const activeCount=objects.filter(o=>o?.role==='active').length,referenceCount=objects.filter(o=>o?.role==='reference'||o?.role==='source').length;
 container.append(node('h3','本次记录 · '+activeCount+' 个当前部件'+(referenceCount?' / '+referenceCount+' 个来源或参考':'')));
 if(activeCount>1)container.append(node('p','真实批次原生提交中的多个部件，可分别查询参数、通过下载的完整CLI课复现；不是原始键盘录屏。','basis'));
 let chosen=false;
 for(const ob of objects){
  if(!ob||typeof ob!=='object')continue;
  const d=node('details');
  if(!chosen&&ob.role==='active'){d.open=true;chosen=true;}
  const name=ob.name||ob.id||'原生部件';
  const role=ob.role==='reference'?' · 参考':ob.role==='source'?' · 来源':ob.role==='active'?' · 本阶段新增':'';
  d.append(node('summary',name+role+(ob.shape?' · '+ob.shape:'')));
  if(!addParameters(d,ob.parameters))d.append(node('p','无额外数值记录'));
  if(Array.isArray(ob.gaps)&&ob.gaps.length)d.append(node('p','未复验：'+ob.gaps.join('；'),'basis'));
  container.append(d);
 }
}
function renderSemantic(idx){
 if(shownStep===idx)return;shownStep=idx;
 const container=$('semanticContent');container.replaceChildren();
 if(!lesson||idx<0||idx>=lesson.steps.length){
  $('detailTitle').textContent=lesson&&idx<0?'成品预览 · 参数':lesson&&idx===lesson.steps.length?'作品展示 · 参数':'当前阶段参数';
  container.append(node('p','当前没有建模事务。开始播放以按章跟练。'));return;
 }
 const s=lesson.steps[idx];$('detailTitle').textContent=(idx+1)+'/'+lesson.steps.length+' · '+(s.title||('原生阶段'))+' · 参数';
 if(s.statusLabel||s.status)container.append(node('p',s.statusLabel||s.status,'basis'));
 if(s.caveat)container.append(node('p',s.caveat,'basis'));
 if(Array.isArray(s.menuCandidate)&&s.menuCandidate.length){
  container.append(node('p','界面候选：'+s.menuCandidate.join(' › ')));
 }
 if(Array.isArray(s.keys)&&s.keys.length&&['verified','equivalent'].includes(s.status))container.append(node('p',(s.status==='verified'?'真实记录键序：':'等效按键（非原始按键记录）：')+s.keys.join(' → ')));
 const ownsParameters=Array.isArray(s.objects)&&s.objects.some(o=>o?.role==='active'&&Array.isArray(o.parameters)&&o.parameters.length);
 const values=!ownsParameters&&addParameters(container,s.parameters);appendObjects(container,s.objects);
 if(!values&&!(Array.isArray(s.objects)&&s.objects.length))container.append(node('p','没有经来源确认的额外参数。'));
}
function update(){
 const t=v.currentTime,idx=stepAt(t);
 seek.value=t;clock.textContent=fmt(t)+' / '+fmt(v.duration||((lesson?.frames||1169)/(lesson?.fps||24)));
 if(!lesson){stageName.textContent='连续回放';$('phase').textContent=''}
 else if(idx===-1){stageName.textContent='成品预览';$('phase').textContent=''}
 else if(idx===lesson.steps.length){stageName.textContent='作品展示';$('phase').textContent=''}
 else{
  const s=lesson.steps[idx];stageName.textContent=(idx+1)+'/'+lesson.steps.length+' · '+(s.title||'原生阶段');
  $('phase').textContent=autoStopped===idx?'提交后已暂停':timeFrame(t)>=s.commitFrame?'提交后':'操作预备';
 }
 $('prev').disabled=!lesson||idx<0;$('next').disabled=!lesson||idx===lesson.steps.length;
 $('replay').disabled=!lesson||idx<0||idx>=lesson.steps.length;
 renderSemantic(idx);
 if(v.paused)play.textContent=autoStopped===idx&&mode==='practice'?'继续下一步':'播放';
 else play.textContent='暂停';
}
function resetStop(){armed=null;autoStopped=null}
function armNextCommit(t){
 if(!lesson)return;
 const f=timeFrame(t);
 const i=lesson.steps.findIndex(s=>pauseFrame(s)>f);
 armed=i<0?null:{idx:i,frame:pauseFrame(lesson.steps[i]),once:false};
}
function safePlay(){v.play().catch(()=>message('无法自动播放，请手动点击播放。'))}
function jump(dir){
 if(!lesson||switching)return;
 const idx=stepAt(v.currentTime),target=idx+dir;
 v.pause();resetStop();message('');
 if(target<0)v.currentTime=0;
 else if(target>=lesson.steps.length)v.currentTime=lesson.outroStartFrame/lesson.fps;
 else v.currentTime=startTime(lesson.steps[target]);
 update();
}
function replayCurrent(){
 if(!lesson||switching)return;
 const idx=stepAt(v.currentTime);if(idx<0||idx>=lesson.steps.length)return;
 v.pause();resetStop();message('');
 const s=lesson.steps[idx];v.currentTime=startTime(s);
 armed={idx,frame:pauseFrame(s),once:true};safePlay();update();
}
function maybeStop(frame){
 if(switching||!armed||!lesson||v.paused||frame<armed.frame)return;
 const idx=armed.idx,s=lesson.steps[idx];resetStop();
 v.pause();v.currentTime=commitTime(s);autoStopped=idx;
 message('');update();
}
if(typeof v.requestVideoFrameCallback==='function'){
 const tick=(_now,meta)=>{maybeStop(Math.floor(meta.mediaTime*(lesson?.fps||24)+.00001));v.requestVideoFrameCallback(tick)};
 v.requestVideoFrameCallback(tick);
}
v.addEventListener('timeupdate',()=>{if(lesson)maybeStop(timeFrame(v.currentTime));update()});
v.addEventListener('seeked',update);
v.addEventListener('loadedmetadata',()=>{mediaValid();seek.max=v.duration;update()});
v.addEventListener('play',update);v.addEventListener('pause',update);
v.addEventListener('ended',()=>{resetStop();update()});
seek.addEventListener('input',()=>{resetStop();v.currentTime=Number(seek.value);if(!v.paused&&mode==='practice')armNextCommit(v.currentTime);update()});
play.onclick=()=>{
 if(switching)return;
 if(!v.paused){v.pause();return}
 if(v.ended)v.currentTime=0;
 if(mode==='practice'&&lesson){
  const idx=stepAt(v.currentTime);
  if(autoStopped===idx&&idx>=0&&idx<lesson.steps.length){
   resetStop();
   v.currentTime=idx+1<lesson.steps.length?startTime(lesson.steps[idx+1]):lesson.outroStartFrame/lesson.fps;
  }
  armNextCommit(v.currentTime);
 }else resetStop();
 autoStopped=null;message('');safePlay();update();
};
function switchFormat(next){
 if(switching||next===format)return;
 const previousTime=v.currentTime,rate=v.playbackRate,wasPaused=v.paused;
 switching=true;$('p').disabled=$('l').disabled=true;v.pause();
 format=next;v.src=next+'.mp4';
 const unlock=()=>{switching=false;$('p').disabled=$('l').disabled=false;update()};
 v.addEventListener('loadedmetadata',()=>{
  const finish=()=>{v.playbackRate=rate;unlock();if(!wasPaused)safePlay()};
  v.currentTime=Math.min(previousTime,v.duration);
  if(v.seeking)v.addEventListener('seeked',finish,{once:true});else finish();
 },{once:true});
 v.addEventListener('error',()=>{unlock();message('此画幅成片无法读取。')},{once:true});
 $('p').setAttribute('aria-pressed',String(next==='portrait'));$('l').setAttribute('aria-pressed',String(next==='landscape'));
}
$('prev').onclick=()=>jump(-1);$('next').onclick=()=>jump(1);$('replay').onclick=replayCurrent;
$('rate').onchange=e=>v.playbackRate=Number(e.target.value);
$('p').onclick=()=>switchFormat('portrait');$('l').onclick=()=>switchFormat('landscape');
$('practice').onclick=()=>setMode('practice');$('quick').onclick=()=>setMode('quick');
$('fontSize').onchange=e=>$('detailBody').style.setProperty('--param-size',e.target.value+'px');
update();
