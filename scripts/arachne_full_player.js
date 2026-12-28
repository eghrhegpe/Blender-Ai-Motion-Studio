'use strict';
const $=id=>document.getElementById(id), v=$('video'), data=globalThis.ARACHNE_FULL;
const units=data.batchNavigation?.units||[];
const hasBatches=Boolean(units.length&&$('batch')&&$('batchEnd')&&$('pauseUnit'));
const controls=['chapter','prev','next','stepInput','go','play','practice','speed','observe',...(hasBatches?['batch','batchEnd','pauseUnit']:[])].map($).filter(Boolean);
let valid=false, switching=false, pending=null, armed=null, committed=null, armedKind='part', committedKind='part', shown=-1, currentFormat=data.defaultFormat;
const total=data.totalSteps,fps=data.fps;
// The sole source is the validated manifest projection supplied by Python.
const timing=data.timing;
const rows=timing?.steps;
const timingValid=timing?.complete===true&&timing?.fps===fps&&fps===24&&
 Number.isInteger(total)&&total>0&&timing.sourceStart===1&&timing.sourceEnd===total&&timing.totalSteps===total&&
 Number.isInteger(timing.introFrameCount)&&timing.introFrameCount>=0&&
 Number.isInteger(timing.encodedFrameCount)&&Array.isArray(rows)&&rows.length===total&&
 rows.every((r,i)=>r&&typeof r==="object"&&r.step===i+1&&Number.isInteger(r.startFrame)&&Number.isInteger(r.endFrame)&&
  r.startFrame===(i?rows[i-1].endFrame:timing.introFrameCount)&&r.endFrame>r.startFrame)&&
 rows.at(-1).endFrame===timing.encodedFrameCount;
const duration=timingValid?timing.encodedFrameCount/fps:0;
const bakedTiming=timing?.sourceSchema==='arachne-native-v8-directed-merged-v1';
let shownMediaTime=null,frameGeneration=0,pendingFrame=null;
const displayTime=()=>!v.paused&&shownMediaTime!==null?shownMediaTime:v.currentTime;
const stepStart=i=>rows[i-1].startFrame/fps;
const stepEnd=i=>rows[i-1].endFrame/fps;
const midpoint=i=>(rows[i-1].startFrame+rows[i-1].endFrame)/(2*fps);
// Intro has no operation identity; binary search half-open intervals by real time.
function at(t){
 if(!timingValid||!Number.isFinite(t))return 0;
 if(t<stepStart(1)&&timing.introFrameCount>0)return 0;
 let lo=0,hi=total;
 while(lo<hi){const m=(lo+hi)>>>1;if(t<rows[m].endFrame/fps)hi=m;else lo=m+1;}
 return Math.min(total,lo+1);
}
const batchAt=i=>units.find(b=>i>b.start&&i<=b.end);
function committedMessage(){return committedKind==='native-batch'?'已暂停在原生批次完成态。播放可继续下一批。':
 committedKind==='material-annex'?'已暂停在独立材质派生终态。':'已暂停在该件完成状态。播放可继续下一件。';}
const fmt=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(Math.floor(t%60)).padStart(2,'0');
const e=(tag,text)=>{let n=document.createElement(tag);n.textContent=text??'';return n};
function status(text){$('status').textContent=text||'GUI 等效步骤未实证；不是原始键鼠录屏。'}
function disable(b){controls.forEach(x=>x.disabled=b);if(observe)observe.disabled=b||!canObserve||$('practice').checked;document.querySelectorAll('[data-format]').forEach(x=>x.disabled=b);}
function add(dl,label,value){if(value===undefined||value===null)return;
 const row=document.createElement('div');row.append(e('dt',label),e('dd',Array.isArray(value)?value.join(' × '):typeof value==='object'?JSON.stringify(value):String(value)));dl.append(row)}
const observe=$('observe'), hud=$('teachingHUD'), observeInfo=$('observeInfo');
const rates=data.observationRates;
const canObserve=!bakedTiming&&Array.isArray(rates)&&rates.length===total&&rates.every(r=>r===1||r===4)&&rates.includes(4);
// Watch defaults to the proven observation pace. Explicit practice and manual
// speed changes still opt out; never re-enable it on a seek or format switch.
if(observe)observe.checked=Boolean(canObserve&&!$('practice').checked);
const smart=()=>Boolean(canObserve&&observe?.checked&&!$('practice').checked);
// The legacy video and its source states stay unchanged. At 4× a normal
// timeupdate interval (up to ~250 ms) can consume a whole representative
// state before the browser reports the transition. Slow on the tail of the
// repeated run instead. The frame callback path has a shorter guard; the
// coarse fallback gives up one repeated-state second for safety.
// Browser suspension can still drop displayed frames; this is viewing
// cadence, not a claim of frame-exact presentation or input verification.
const frameCadence=typeof v.requestVideoFrameCallback==='function';
const slowdownLead=frameCadence?6/fps:1;
function observationCadence(t){
 if(document.hidden)return {rate:1,reason:'后台保守速度'};
 const i=at(t)-1;
 if(i<0)return {rate:1,reason:'片头原速'};
 if(rates[i]===1)return {rate:1,reason:'代表件或变化'};
 const last=at(t+slowdownLead)-1;
 for(let j=i+1;j<=last;j++)if(rates[j]===1)return {rate:1,reason:'接近代表件，提前减速'};
 return {rate:4,reason:'参数族重复件'};
}
const nums=value=>Array.isArray(value)?value.map(n=>typeof n==='number'?String(Number(n.toPrecision(6))):String(n)).join(' / '):String(value);
function renderHUD(s,i){
 if(!hud)return;
 const a=s.params,g=s.gui||{};
 if(s.annex){hud.replaceChildren(e('strong','独立材质派生'),e('span','影响 '+a.affectedPanels+' 块面板 · 非新增部件'));return;}
 const semantic=globalThis.ARACHNE_NATIVE_ROUTE;
 const label='新增 '+(semantic?.nativeShapeLabel?.(s)||'原生 '+(a.shape||'形状'));
 const spans=[e('strong',label)];
 const field=(name,value,unit='')=>{if(value!==undefined&&value!==null)spans.push(e('span',name+' '+nums(value)+unit));};
 const dimension=semantic?.nativeDimensionText(s);
 const showRoute=v.paused||!smart()||rates?.[i-1]!==4;
 const scoped=showRoute?semantic?.equivalentNativeRoute(s):null;
 const withArchivedNotes={...s,gui:{...g,notes:(s.guiNoteIds||[]).map(i=>(data.guiNotes||[])[i])}};
 const placement=scoped?semantic?.nativePlacementText(withArchivedNotes):null;
 if(dimension){const card=e('div',placement?'候选尺寸 · Z-up '+placement.dimensions:dimension);card.className='semantic-dimension';spans.push(card);}
 else field('原生尺寸 XYZ',a.size,' m');
 const mapped=scoped;
 if(mapped){const card=e('div');card.className='semantic-route';
  card.append(e('span','形体入口 · 未实测'), e('kbd',g.menu[1]), e('span',g.menu.slice(2).join(' › ')));
  spans.push(card);}
 const candidate=Boolean(g.menu?.length&&g.dimensionsXYZ_Zup_m&&g.positionXYZ_Zup_m);
 if(placement){
  const card=e('div');card.className='semantic-placement';
  card.append(e('span','候选面板 · 未实测'),e('kbd',placement.transformPanel.key),e('span',placement.transformPanel.menu+'（仅未打开时）'));
  spans.push(card);
  const pos=e('div','候选位置 · Z-up '+placement.position);pos.className='semantic-dimension';spans.push(pos);
 }else field('原生位置 XYZ',a.position,' m');
 if(a.rotation?.some(x=>x!==0))field('原生旋转 XYZ',a.rotation,'°');
 if(!dimension&&a.bevel>0)field('圆角',a.bevel,' m');
 if(!dimension&&a.radius!==undefined&&a.radius!==null)field(semantic?.nativeRadiusLabel?.(s)||'半径',a.radius,' m');
 if(a.material){const chip=e('span',(a.material.name||'')+' '+(a.material.color||''));chip.className='material-chip';spans.push(chip);}
 spans.push(e('span',placement?'候选 Z-up · 绝对尺寸/位置 · 非实际按键；原生 Y-up 参数见详情':
 '原生 Y-up；'+(mapped?'形体入口仅为等效候选，非实际按键':candidate?'候选界面参数见详情（未核验）':'无已证明等价界面映射')));
 hud.replaceChildren(...spans);
}
function cadence(reset=false,frameTime=v.currentTime){
 if(!valid||switching||v.seeking)return;
 const active=smart();let pace=active?observationCadence(v.currentTime):null;
 // The current seek position is authoritative; a delayed callback can only
 // request more conservative speed, never accelerate a representative.
 if(pace?.rate===4&&Number.isFinite(frameTime)&&frameTime>v.currentTime&&frameTime-v.currentTime<=slowdownLead){
  const upcoming=observationCadence(frameTime);if(upcoming.rate===1)pace=upcoming;
 }
 const desired=pace?pace.rate:(reset?Number($('speed').value||1):v.playbackRate);
 if(v.playbackRate!==desired){try{v.playbackRate=desired;}catch{if(observe)observe.checked=false;status('浏览器不支持该观摩速度，已恢复手动速度。');try{v.playbackRate=Number($('speed').value||1);}catch{}}}
 if(observeInfo){
  const i=at(displayTime());
  // A directed film already encodes the rhythm. Show its verified hold, not
  // another name-based rate or a fabricated representative classification.
  const baked=bakedTiming&&timingValid?(i?'导演节奏已编码 · '+(data.parts[i-1].annex?'材质派生态 ':'本件 ')+(rows[i-1].endFrame-rows[i-1].startFrame)+' 帧 / '+fps+' fps（'+((rows[i-1].endFrame-rows[i-1].startFrame)/fps).toFixed(3)+' 秒）':
   '导演节奏已编码 · 片头不计入建模步骤'):'';
  const msg=baked|| (smart()?'智能观摩：'+desired+'× · '+pace.reason+'；原片及步骤不变':'');
  if(observeInfo.textContent!==msg)observeInfo.textContent=msg;
 }
}
function renderDetail(s,c,b){
 const p=$('params');p.replaceChildren();p.append(e('p',c.cue));
 if(b?.kind==='native-batch'){
  p.append(e('p','原始 CLI 第 '+b.index+' 批 · 第 '+(b.start+1)+'–'+b.end+' 件 · '+b.count+' 件 · 提交修订 '+b.revision+'。该批是真实历史记录，批内逐件画面由原生几何顺序派生。'));
  if(b.repetitions.length){
   const list=document.createElement('ul');list.className='candidate-notes';
   for(const r of b.repetitions)list.append(e('li','第 '+(r.start+1)+'–'+r.end+' 件：同参位置规律，原生 '+r.axis+' 轴间距 '+r.spacingM+' m，'+r.count+' 件；最大位置残差 '+r.maxResidualM+' m（观察容差 0.00001 m；非复制/阵列记录）。'));
   p.append(list);
  }
 }
 const dl=document.createElement('dl');
 if(s.annex){
  add(dl,'原件数量',s.params.affectedPanels);add(dl,'原始材质',s.params.opaqueMaterial);add(dl,'派生材质',s.params.derivedMaterial);p.append(dl);
  p.append(e('p','独立材质派生与原生导入，不是新增部件。GUI 操作未验证。'));return;
 }
 const a=s.params;
 if(s.locatorEvidence==='pixel-first-hit-confirmed')add(dl,'定位证据','该代表步骤存在经过独立核验的定位像素');
 else if(s.locatorEvidence==='representative-no-confirmed-locator')add(dl,'定位证据','该代表步骤没有可确认的定位点');
 add(dl,'原生基元',a.shape);add(dl,'原生尺寸（Y-up m）',a.size);add(dl,'原生位置（Y-up m）',a.position);add(dl,'原生旋转（Y-up 世界XYZ °）',a.rotation);
 add(dl,'圆角半径（m）',a.bevel);add(dl,(globalThis.ARACHNE_NATIVE_ROUTE?.nativeRadiusLabel?.(s)||'半径')+'（m）',a.radius);
 if(a.material){add(dl,'原生材质',a.material.name);add(dl,'颜色',a.material.color);add(dl,'粗糙度',a.material.roughness);add(dl,'金属度',a.material.metallic);}
 p.append(dl);
 const gui=s.gui||{},gu=document.createElement('dl');p.append(e('p','界面候选（未核验；数值相同≠几何/UV等价）'));
 if(gui.menu)add(gu,'候选菜单',gui.menu.join(' › '));
 else add(gu,'界面映射','无同源基元操作证明');
 add(gu,'候选尺寸（Z-up m）',gui.dimensionsXYZ_Zup_m);add(gu,'候选位置（Z-up m）',gui.positionXYZ_Zup_m);add(gu,'候选旋转（Z-up °）',gui.rotationXYZ_Zup_deg);p.append(gu);
 if(s.guiNoteIds?.length){const notes=document.createElement('ul');notes.className='candidate-notes';
 for(const id of s.guiNoteIds)notes.append(e('li',data.guiNotes[id]));p.append(notes);}
 p.append(e('p',data.perPartReplayVerified?'已验证逐件 CLI（需先按离线包顺序准备工程与前序步骤）：':'真实逐件 CLI 配方，未逐件执行验证：'),e('code',s.cli));
}
function refreshHUD(){if(valid&&!switching&&!v.seeking){const i=at(displayTime());if(i>0)renderHUD(data.parts[i-1],i);}}
function update(){if(!valid||switching||v.seeking)return;
 const shownTime=displayTime(),i=at(shownTime);
 $('counter').textContent=(i?i+'/'+total:'片头')+' · '+fmt(shownTime)+' / '+fmt(duration);
 $('play').textContent=v.paused?'播放':'暂停';$('prev').disabled=i<=1;$('next').disabled=i>=total;
 if(hasBatches)$('batchEnd').disabled=i===0;
 if(i===0){
  if(shown!==0){shown=0;$('partName').textContent='片头 · 尚未开始建模';$('evidence').textContent='成品预览 · 非操作步骤';
   hud?.replaceChildren();$('params').replaceChildren(e('p','片头没有对应建模操作。'));$('stepInput').value=1;
   $('chapter').value='';if(hasBatches)$('batch').value='';}
  cadence();return;
 }
 const s=data.parts[i-1],c=data.chapters.find(x=>x.index===s.chapter);
 if(shown!==i){shown=i;renderHUD(s,i);$('partName').textContent=s.name;if(document.activeElement!==$('stepInput'))$('stepInput').value=i;
 const fact=s.teachingFact;
 // The validated fact is authoritative about *original* history, separate
 // from micro-CLI replay status and the scoped UI-candidate cards.
 $('evidence').textContent=fact?.granularity==='derived-batch-part'?
  ('批内派生状态 · '+(data.perPartReplayVerified?'逐件 CLI 已验证':'逐件 CLI 配方')+' · GUI 未核验'):
  (s.annex?'独立材质派生 · GUI 未核验':(data.perPartReplayVerified?'逐件 CLI 已验证':'逐件 CLI 配方')+' · GUI 未核验');
 $('chapter').value=String(c.index);const b=hasBatches?batchAt(i):null;if(b){$('batch').value=String(b.index);$('batchEnd').textContent=b.kind==='material-annex'?'派生终态':'批次完成态';}renderDetail(s,c,b);} cadence();
}
function finishSwitch(){const q=pending;if(!q)return;pending=null;switching=false;disable(false);
 v.playbackRate=q.rate;for(const b of document.querySelectorAll('[data-format]'))b.setAttribute('aria-pressed',String(b.dataset.format===currentFormat));
 $('fullDownload').href=data.formats[currentFormat].download;update();
 status(q.failed?'另一画幅无法读取，已恢复原画幅。':'');
 if(!q.paused)v.play().catch(()=>status('请手动继续播放。'));}
function mediaError(message){armed=null;valid=false;resetFrameCursor();
 if(pending&&!pending.failed){pending.failed=true;pending.seeking=false;currentFormat=pending.from;
  status('正在恢复原画幅…');v.poster=data.formats[currentFormat].poster||"";v.src=data.formats[currentFormat].src;v.load();return;}
 pending=null;switching=false;disable(true);status(message);}
function metadata(){const f=data.formats[currentFormat];
 valid=timingValid&&Number.isFinite(v.duration)&&Math.abs(v.duration-duration)<=1/fps+.002
 &&v.videoWidth===f.width&&v.videoHeight===f.height;
 if(!valid){mediaError('视频与验证的逐件时间轴或画幅不匹配；仅能原生回放。');return}
 if(pending){pending.seeking=true;v.currentTime=Math.min(pending.time,v.duration);if(!v.seeking&&pending)finishSwitch();return}
 disable(false);status();update();}
function seekStep(i){if(!valid||switching)return;v.pause();armed=null;committed=null;v.currentTime=midpoint(Math.max(1,Math.min(total,i)));update();}
function arm(){if(!valid||switching||!$('practice').checked||v.paused||v.seeking)return;
 if(hasBatches&&$('pauseUnit').value==='batch'){
  let b=at(v.currentTime)===0?units[0]:batchAt(at(v.currentTime));
  if(b&&v.currentTime>=midpoint(b.end)-.005)b=units[units.indexOf(b)+1];
  armed=b?midpoint(b.end):null;armedKind=b?.kind||'part';return;
 }
 const now=at(v.currentTime),i=now===0?1:now+(v.currentTime>=midpoint(now)-.005?1:0);
 armed=i<=total?midpoint(i):null;armedKind=data.parts[i-1]?.annex?'material-annex':'part';}
function maybeStop(t){if(armed===null||v.paused||v.seeking||switching||t<armed-.001)return;
 const target=armed;armed=null;committed=target;committedKind=armedKind;v.pause();v.currentTime=target;status(committedMessage());}
function play(){if(!valid||switching)return;if(!v.paused){v.pause();return}
 if(v.ended)v.currentTime=0;committed=null;v.play().catch(()=>status('自动播放被浏览器阻止，可使用视频自身播放按钮。'));}
// Source chapter indexes stay unchanged. A fractional boundary is printed with
// its actual seconds, not a synthetic state count.
const boundary=t=>fmt(t)+(Math.abs(t-Math.floor(t))>1e-8?'.'+(t-Math.floor(t)).toFixed(3).slice(2):'');
if(timingValid)for(const c of data.chapters){const opt=e('option',c.title+' · '+boundary(stepStart(c.start+1))+'–'+boundary(stepEnd(c.end)));opt.value=c.index;$('chapter').append(opt);}
if(hasBatches){
 for(const b of units){
  const c=data.chapters.find(x=>x.index===b.chapter);
  const label=b.kind==='native-batch'?'第 '+b.index+' 批 · '+b.count+' 件 · '+(b.start+1)+'–'+b.end+' · '+c.title:
   '材质派生 · 第 '+b.end+' 态（非添加批次）';
  const opt=e('option',label);opt.value=b.index;$('batch').append(opt);
 }
 $('batch').onchange=()=>{const b=units.find(b=>String(b.index)===$('batch').value);if(b)seekStep(b.start+1);};
 $('batchEnd').onclick=()=>{const b=batchAt(at(displayTime()));if(b)seekStep(b.end);};
 $('pauseUnit').onchange=()=>{armed=null;arm();};
}
$('chapter').onchange=()=>{const c=data.chapters.find(c=>String(c.index)===$('chapter').value);if(c)seekStep(c.start+1);};
$('prev').onclick=()=>seekStep(at(displayTime())-1);$('next').onclick=()=>seekStep(at(displayTime())+1);
$('go').onclick=()=>{const i=Number($('stepInput').value);if(Number.isInteger(i)&&i>=1&&i<=total)seekStep(i);else status('请输入 1–'+total+' 的整数步。');};
$('stepInput').onkeydown=ev=>{if(ev.key==='Enter')$('go').click();};$('play').onclick=play;
$('practice').onchange=()=>{armed=null;if(observe){if($('practice').checked)observe.checked=false;observe.disabled=!canObserve||$('practice').checked;}cadence(true);refreshHUD();arm();};$('speed').onchange=()=>{if(observe)observe.checked=false;cadence(true);refreshHUD();};
if(observe)observe.onchange=()=>{cadence(true);refreshHUD();};
v.addEventListener('loadedmetadata',()=>{resetFrameCursor();metadata();queueFrame();});v.addEventListener('error',()=>mediaError('完整视频无法加载，请使用下载入口。'));
v.addEventListener('timeupdate',()=>{maybeStop(v.currentTime);update();});
v.addEventListener('play',()=>{committed=null;resetFrameCursor();status();arm();update();refreshHUD();queueFrame();});v.addEventListener('pause',()=>{armed=null;resetFrameCursor();update();refreshHUD();queueFrame();});
v.addEventListener('seeking',()=>{armed=null;resetFrameCursor();if(committed!==null&&Math.abs(v.currentTime-committed)>.03)committed=null;if(valid)status('定位到真实帧…');});v.addEventListener('seeked',()=>{queueFrame();if(pending?.seeking&&valid){finishSwitch();return}arm();update();if(valid)status(committed!==null?committedMessage():'');});
v.addEventListener('ended',()=>{armed=null;resetFrameCursor();update();queueFrame();});
// A shortest director state may occupy fewer frames than one timeupdate
// interval. For directed films read presented CFR frame PTS, then keep all
// HUD/counter/next/prev navigation anchored to that same half-open interval.
// Invalidate callbacks on seek/format/play events; ignore distant stale PTS.
function resetFrameCursor(){
 shownMediaTime=null;
 if(!bakedTiming||!frameCadence)return;
 frameGeneration++;
 if(pendingFrame!==null&&typeof v.cancelVideoFrameCallback==='function')v.cancelVideoFrameCallback(pendingFrame);
 pendingFrame=null;
}
function queueFrame(){
 if(!bakedTiming||!frameCadence||pendingFrame!==null||v.seeking)return;
 const generation=frameGeneration;
 pendingFrame=v.requestVideoFrameCallback((_now,meta)=>{
  if(generation!==frameGeneration)return;
  pendingFrame=null;
  const pts=meta.mediaTime,frame=Math.round(pts*fps);
  if(valid&&!switching&&!v.seeking&&!v.paused&&Number.isFinite(pts)&&frame>=0&&frame<timing.encodedFrameCount&&
     Math.abs(pts*fps-frame)<.001&&Math.abs(pts-v.currentTime)<=.25*Math.max(1,Math.abs(v.playbackRate))+1/fps&&
     (shownMediaTime===null||frame/fps>=shownMediaTime)){
   // Media timestamps can round down by microseconds at exact frame boundaries.
   // The nearest integer frame here is justified by verified 24 fps CFR.
   shownMediaTime=frame/fps;maybeStop(shownMediaTime);update();
  }
  if(generation===frameGeneration)queueFrame();
 });
}
if(bakedTiming)queueFrame();
else if(frameCadence){const tick=(_now,meta)=>{maybeStop(meta.mediaTime);if(smart())cadence(false,meta.mediaTime);v.requestVideoFrameCallback(tick)};v.requestVideoFrameCallback(tick);}
document.addEventListener?.('visibilitychange',()=>{if(bakedTiming){resetFrameCursor();queueFrame();update();}else if(smart())cadence();});
for(const b of document.querySelectorAll('[data-format]'))b.onclick=()=>{
 const f=b.dataset.format;if(!valid||switching||f===currentFormat||!data.formats[f])return;
 pending={from:currentFormat,time:v.currentTime,paused:v.paused,rate:v.playbackRate,failed:false,seeking:false};
 armed=null;committed=null;v.pause();switching=true;disable(true);currentFormat=f;v.poster=data.formats[f].poster||"";v.src=data.formats[f].src;v.load();
};
if(!timingValid){disable(true);status('完整影片时间轴与发布清单不一致；仅能原生回放。');}else if(v.readyState>=1)metadata();
