var prefs=null
const ir=geometry[2],fps=ir.fps
const clampFrame=f=>Math.max(0,Math.min(ir.length-1,f))
const frameAt=t=>clampFrame(Math.floor(t*fps+.00001))
let displayed=-1,previousPose
var __chunkHook=null
const sentence=text=>/[。！？.!?]$/.test(text)?text:text+'。'
// Authored spatial notes stay out of the permanent layout: expose them as hover text.
ir.steps.forEach((step,k)=>{if(step.narration&&list[k])list[k].title=step.narration})
// Last index whose key(item) <= value (same result as findLastIndex, O(log n) instead of O(n)).
function lastAtMost(items,value,key){
 let lo=0,hi=items.length
 while(lo<hi){const mid=(lo+hi)>>1;if(key(items[mid])<=value)lo=mid+1;else hi=mid}
 return lo-1
}
function stepFrame(delta){
 v.pause()
 const base=v.seeking?frameAt(v.currentTime):displayed
 v.currentTime=(clampFrame(base+delta)+.25)/fps
}
document.addEventListener('keydown',e=>{
 if(!['ArrowLeft','ArrowRight'].includes(e.key)||!courseShortcut(e))return
 e.preventDefault();stepFrame(e.key==='ArrowRight'?1:-1)
})
function present(f){
 if(typeof wbGuardPlayback==='function'&&wbGuardPlayback(f))return
 if(f===displayed)return
 displayed=f
 canvas.dataset.frame=f
 slider.value=f/fps
 $('clock').textContent='F '+String(f).padStart(5,'0')
 const index=lastAtMost(ir.steps,f,s=>s.start)
 const step=ir.steps[index],ending=step&&f>=step.start+step.length
 if(index>=0&&__chunkHook)__chunkHook.onStep(index)
 let pose=index<0||ending?null:ir.track[lastAtMost(ir.track,f,p=>p[0])]
 if(__chunkHook)pose=__chunkHook.pose(index,pose)
 const cue=step?step.cues[lastAtMost(step.cues,f-step.start,c=>c[0])]:undefined
 if(typeof updateKeyHud==='function')updateKeyHud(index,step,cue,f,ending)
 $('stateLabel').textContent=index<0?'成品预览':ending?'建模完成':'同步 3D'
 if(pose!==previousPose||!initialized||index!==i){
   show(index,pose)
   previousPose=pose
 }else if(viewport)viewport.travel(f)
 if(index!==i||!$('progress').textContent){
   i=index;locked=-1
   $('progress').textContent=String(i+1).padStart(2,'0')+' / '+list.length
   const authored=i<0?'':ir.steps[i].narration
   $('stepStatus').textContent=i<0?'尚未开始，当前显示成品预览':
      '第 '+(i+1)+' 步，共 '+list.length+' 步：'+list[i].firstChild.textContent+
      (authored?'。'+sentence(authored):'')
   list.forEach((el,k)=>el.classList.toggle('active',i===k))
   if(typeof syncMoves==='function')syncMoves()
   if(typeof labSync==='function')labSync(i,ending)
   if(typeof wbPracticeOnStep==='function')wbPracticeOnStep(i,ending)
   if(i>=0)a.scrollLeft=list[i].offsetLeft-a.clientWidth*.33
 }
 if(!step||v.paused)return
 if(prefs&&prefs.loop&&i>=0&&!ending&&f>=step.start+step.length-1){
  v.currentTime=(step.start+.25)/fps
  playVideo()
  return
 }
 const x=(f-step.start)/step.length
 if(x<.85)locked=-1
 if(pace.selectedIndex===2&&f>=Math.round(stops[cursor]*fps)){v.pause();v.currentTime=(Math.round(stops[cursor++]*fps)+.25)/fps}
 if(pace.selectedIndex===1&&locked!==i&&x>=.91&&x<1){v.pause();locked=i;v.currentTime=(f+.25)/fps}
}
function tick(_,meta){
 if(!v.seeking)present(meta?clampFrame(Math.round(meta.mediaTime*fps)):frameAt(v.currentTime))
 schedule()
}
function schedule(){
 if(v.requestVideoFrameCallback)v.requestVideoFrameCallback(tick)
 else requestAnimationFrame(tick)
}
v.addEventListener('seeked',()=>present(frameAt(v.currentTime)))
present(0)
schedule()

function boundary(end){
 const s=ir.steps[Math.max(i,0)]
 v.pause()
 v.currentTime=(s.start+(end?s.length-1:0)+.25)/fps
}
$('before').onclick=()=>boundary(false)
$('after').onclick=()=>boundary(true)

// Viewer preferences: producer theme stays in the published video; these are viewer-only settings.
// Generated from engine/presentation.py so viewer and site preview cannot drift.
const PREFS_KEY=PRESENTATION_SPEC.storageKey
const UI_SIZES=PRESENTATION_SPEC.uiSizes
const RATES=PRESENTATION_SPEC.rates
const PACES=PRESENTATION_SPEC.paces
const VIEW_LAYOUTS=PRESENTATION_SPEC.viewLayouts
const DEFAULT_PREFS=PRESENTATION_SPEC.defaults
function loadPrefs(){
 try{
  const raw=JSON.parse(localStorage.getItem(PREFS_KEY)||'null')
  if(!raw||typeof raw!=='object')return {...DEFAULT_PREFS}
  return {
   uiSize:UI_SIZES.includes(raw.uiSize)?raw.uiSize:DEFAULT_PREFS.uiSize,
   hints:typeof raw.hints==='boolean'?raw.hints:DEFAULT_PREFS.hints,
   keyHud:typeof raw.keyHud==='boolean'?raw.keyHud:DEFAULT_PREFS.keyHud,
   contrast:typeof raw.contrast==='boolean'?raw.contrast:DEFAULT_PREFS.contrast,
   loop:typeof raw.loop==='boolean'?raw.loop:DEFAULT_PREFS.loop,
   rate:RATES.includes(Number(raw.rate))?Number(raw.rate):DEFAULT_PREFS.rate,
   pace:PACES.includes(Number(raw.pace))?Number(raw.pace):DEFAULT_PREFS.pace,
   viewLayout:VIEW_LAYOUTS.includes(raw.viewLayout)?raw.viewLayout:DEFAULT_PREFS.viewLayout
  }
 }catch{return {...DEFAULT_PREFS}}
}
prefs=loadPrefs()
function savePrefs(){try{localStorage.setItem(PREFS_KEY,JSON.stringify(prefs))}catch{}}
pace.onchange=()=>{prefs.pace=Number(pace.value);resetCue();savePrefs()}
const rateSelect=$('rate')
function applyPrefs(){
 const root=document.documentElement
 root.dataset.uiSize=prefs.uiSize
 root.dataset.contrast=prefs.contrast?'high':'normal'
 root.dataset.viewLayout=prefs.viewLayout
 root.classList.toggle('pref-no-hints',!prefs.hints)
 root.classList.toggle('pref-no-key-hud',!prefs.keyHud)
 $('optHints').checked=prefs.hints
 $('optKeyHud').checked=prefs.keyHud
 $('optContrast').checked=prefs.contrast
 $('optLoop').checked=prefs.loop
 document.querySelectorAll('button[data-ui-size]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.uiSize===prefs.uiSize)))
 document.querySelectorAll('button[data-view-layout]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.viewLayout===prefs.viewLayout)))
 v.playbackRate=prefs.rate
 if(rateSelect)rateSelect.value=String(prefs.rate)
 pace.value=String(prefs.pace)
}
function setRate(value){
 const next=Number(value)
 if(!RATES.includes(next))return
 prefs.rate=next
 applyPrefs()
 savePrefs()
}
if(rateSelect)rateSelect.onchange=()=>setRate(rateSelect.value)
document.querySelectorAll('button[data-ui-size]').forEach(b=>b.onclick=()=>{
 prefs.uiSize=b.dataset.uiSize;applyPrefs();savePrefs()
})
document.querySelectorAll('button[data-view-layout]').forEach(b=>b.onclick=()=>{
 prefs.viewLayout=b.dataset.viewLayout;applyPrefs();savePrefs()
})
$('optHints').onchange=e=>{prefs.hints=e.target.checked;applyPrefs();savePrefs()}
$('optKeyHud').onchange=e=>{prefs.keyHud=e.target.checked;applyPrefs();savePrefs()}
$('optContrast').onchange=e=>{prefs.contrast=e.target.checked;applyPrefs();savePrefs()}
$('optLoop').onchange=e=>{prefs.loop=e.target.checked;applyPrefs();savePrefs()}
const settingsToggle=$('settingsToggle'),settingsPanel=$('playerSettings'),settingsClose=$('settingsClose')
function toggleSettings(open,restoreFocus=false){
 const wasOpen=!settingsPanel.hidden
 const nextOpen=open===undefined?!wasOpen:open
 settingsPanel.hidden=!nextOpen
 settingsToggle.setAttribute('aria-expanded',String(nextOpen))
 if(nextOpen)settingsClose.focus()
 else if(restoreFocus&&wasOpen)settingsToggle.focus()
}
settingsToggle.onclick=()=>toggleSettings()
settingsClose.onclick=()=>toggleSettings(false,true)
document.addEventListener('click',e=>{
 if(!settingsPanel.hidden&&!settingsPanel.contains(e.target)&&e.target!==settingsToggle)toggleSettings(false)
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&!settingsPanel.hidden){e.preventDefault();toggleSettings(false,true)}
})
const viewMenu=$('viewMenu')
if(viewMenu){
 document.addEventListener('click',e=>{if(viewMenu.open&&!viewMenu.contains(e.target))viewMenu.open=false})
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&viewMenu.open)viewMenu.open=false})
}
applyPrefs()

// R7-A 渐进加载：按步骤分块按需拉取几何（清单为空时整段不生效，离线 monolithic 不受影响）。
const __chunks=(typeof data!=='undefined'&&Array.isArray(data.chunks))?data.chunks:[]
const __chunkState=__chunks.length?{
  loaded:new Set(),cache:new Map(),pending:new Map(),retry:new Map(),
  cap:(data.chunk_policy&&data.chunk_policy.cache_cap)||4,
  stats:{loads:0,hits:0,misses:0,evictions:0,prefetch:0,errors:0}
}:null
if(__chunkState)__chunks.forEach(c=>{if(c.embedded)__chunkState.loaded.add(c.index)})
function __chunkForStep(j){
  if(!__chunks.length)return -1
  for(const c of __chunks)if(j>=c.steps[0]&&j<c.steps[1])return c.index
  return __chunks.length-1
}
function __mergeChunk(index,decoded){
  const cp=geometry[0],cf=geometry[1],ir=geometry[2]
  const [cPieces,cFrames,cIr]=decoded
  const chunk=__chunks[index]||{}
  for(const [k,row] of Object.entries(cPieces||{}))if(!(k in cp))cp[k]=row
  // Keep global frame indexes stable: a chunk covers [s0,s1) and its frames
  // must land at those exact positions so pose[2]-1 works after random seeks.
  const f0=Array.isArray(chunk.frames)?chunk.frames[0]:cf.length
  ;(cFrames||[]).forEach((r,k)=>{cf[f0+k]=r})
  const incoming=(cIr&&Array.isArray(cIr.track))?cIr.track:[]
  if(incoming.length){
    const byFrame=new Map()
    for(const pose of ir.track||[])if(Array.isArray(pose))byFrame.set(pose[0],pose)
    for(const pose of incoming)if(Array.isArray(pose))byFrame.set(pose[0],pose)
    ir.track=[...byFrame.values()].sort((a,b)=>a[0]-b[0])
  }
}
function __loadChunk(i,prefetch){
  if(!__chunkState)return Promise.resolve()
  if(__chunkState.loaded.has(i)){__chunkState.stats.hits++;return Promise.resolve()}
  if(__chunkState.pending.has(i))return __chunkState.pending.get(i)
  __chunkState.stats.misses++
  const c=__chunks[i]
  const promise=new Promise((resolve,reject)=>{
    const s=document.createElement('script');s.src=c.file
    let done=false
    const fail=m=>{if(done)return;done=true;__chunkState.stats.errors++;__chunkState.pending.delete(i);__chunkState.retry.set(i,Date.now());if(s.parentNode)s.parentNode.removeChild(s);reject(new Error(m))}
    s.onload=()=>{
      if(done)return
      const payload=window.MOTION_LESSON_CHUNKS&&window.MOTION_LESSON_CHUNKS[i]
      if(!payload){fail(__chunkRange(i)+'几何数据缺失，请刷新页面重试。');return}
      let decoded
      try{decoded=restoreGeometry(payload)}catch(e){fail(__chunkRange(i)+'几何损坏，请刷新页面重试。');return}
      __mergeChunk(i,decoded)
      __chunkState.loaded.add(i);__chunkState.stats.loads++
      if(prefetch)__chunkState.stats.prefetch++
      __chunkState.cache.set(i,decoded)
      while(__chunkState.cache.size>__chunkState.cap){
        const old=__chunkState.cache.keys().next().value
        __chunkState.cache.delete(old);__chunkState.stats.evictions++
      }
      __chunkState.pending.delete(i);__chunkState.retry.delete(i)
      try{if(typeof document!=='undefined')document.dispatchEvent(new CustomEvent('lesson-chunk-loaded',{detail:{index:i}}))}catch{}
      resolve()
    }
    s.onerror=()=>fail(__chunkRange(i)+'几何加载失败，请检查网络后重试。')
    document.head.appendChild(s)
  })
  __chunkState.pending.set(i,promise)
  return promise
}
function __ensureStep(j){
  if(!__chunkState)return Promise.resolve()
  const i=__chunkForStep(j)
  if(i<0||__chunkState.loaded.has(i))return Promise.resolve()
  return __loadChunk(i,false).then(()=>{
    [i-1,i+1].forEach(n=>{if(n>=0&&n<__chunks.length&&!__chunkState.loaded.has(n))
      __loadChunk(n,true).catch(()=>{})})
  }).catch(err=>{
    const help=$('help'),st=$('stepStatus')
    if(help)help.textContent=err.message
    if(st)st.textContent=err.message
    throw err
  })
}
// Playback-driven loading: continuous playback, native timeline scrubbing and
// keyboard frame stepping all update the step from the full metadata table, so
// they must request the matching geometry chunk too. Without this the synced 3D
// stays frozen on the embedded first chunk while camera/cues move on.
const __HELP_DEFAULT=($('help')&&$('help').textContent)||''
let __chunkNotice=false
function __chunkRange(i){
 const c=__chunks[i]||{},s=c.steps||[]
 if(s.length!==2)return '第 '+(i+1)+' 块'
 return s[0]+1===s[1]?'第 '+(s[0]+1)+' 步':'第 '+(s[0]+1)+'–'+s[1]+' 步'
}
function __chunkLoaded(j){
 const ci=__chunkState?__chunkForStep(j):-1
 return ci<0||!__chunkState||__chunkState.loaded.has(ci)
}
function __chunkRefresh(){
 previousPose=undefined;displayed=-1
 present(frameAt(v.currentTime))
}
function __chunkOnStep(j){
 if(j<0||!__chunkState)return
 const ci=__chunkForStep(j),help=$('help')
 if(ci<0||__chunkState.loaded.has(ci)){
  if(__chunkNotice&&help){help.textContent=__HELP_DEFAULT;__chunkNotice=false}
  return
 }
 if(__chunkState.pending.has(ci))return
 if(Date.now()-(__chunkState.retry.get(ci)||0)<1500)return
 if(help){help.textContent='正在载入'+__chunkRange(ci)+'几何…';__chunkNotice=true}
 __ensureStep(j).then(()=>{
  if(!__chunkState.loaded.has(ci))return
  if(__chunkNotice&&help){help.textContent=__HELP_DEFAULT;__chunkNotice=false}
  __chunkRefresh()
 }).catch(()=>{
  __chunkNotice=true
  setTimeout(()=>{if(lastAtMost(ir.steps,displayed,s=>s.start)===j)__chunkOnStep(j)},1600)
 })
}
__chunkHook={pose:(j,pose)=>__chunkLoaded(j)?pose:null,onStep:__chunkOnStep}
if(displayed>=0)__chunkOnStep(lastAtMost(ir.steps,displayed,s=>s.start))
const __go=go
go=async j=>{try{await __ensureStep(j)}catch(e){return}__go(j)}
const __seek=seekMove
seekMove=async j=>{try{await __ensureStep(j)}catch(e){return}__seek(j)}
if(typeof initPracticeWorkbench==="function")initPracticeWorkbench()
