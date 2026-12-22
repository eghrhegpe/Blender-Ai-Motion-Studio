var prefs=null
const ir=geometry[2],fps=ir.fps
const clampFrame=f=>Math.max(0,Math.min(ir.length-1,f))
const frameAt=t=>clampFrame(Math.floor(t*fps+.00001))
let displayed=-1,previousPose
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
$('backFrame').onclick=()=>stepFrame(-1)
$('forwardFrame').onclick=()=>stepFrame(1)
document.addEventListener('keydown',e=>{
 if(!['ArrowLeft','ArrowRight'].includes(e.key)||!courseShortcut(e))return
 e.preventDefault();stepFrame(e.key==='ArrowRight'?1:-1)
})
function present(f){
 if(f===displayed)return
 displayed=f
 canvas.dataset.frame=f
 slider.value=f/fps
 $('clock').textContent=stamp(f/fps)+' / '+stamp(+slider.max)+'　·　F '+String(f).padStart(5,'0')
 const index=lastAtMost(ir.steps,f,s=>s.start)
 const step=ir.steps[index],ending=step&&f>=step.start+step.length
 const pose=index<0||ending?null:ir.track[lastAtMost(ir.track,f,p=>p[0])]
 const cue=step?step.cues[lastAtMost(step.cues,f-step.start,c=>c[0])]:undefined
 $('stateLabel').textContent=index<0?'成品预览':ending?'建模完成':'同步 3D　·　'+(cue?.[1]||'准备')
 if(pose!==previousPose||!initialized||index!==i){
   show(index,pose)
   previousPose=pose
 }else if(viewport)viewport.travel(f)
 if(index!==i||!$('progress').textContent){
   i=index;locked=-1
   $('progress').textContent=String(i+1).padStart(2,'0')+' / '+list.length
   $('current').textContent=i<0?'从空场景开始':list[i].firstChild.textContent
   $('keys').textContent=i<0?'':list[i].lastChild.textContent
   jumpMenu.value=i
   list.forEach((el,k)=>el.classList.toggle('active',i===k))
   if(typeof syncMoves==='function')syncMoves()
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
   pace:PACES.includes(Number(raw.pace))?Number(raw.pace):DEFAULT_PREFS.pace
  }
 }catch{return {...DEFAULT_PREFS}}
}
prefs=loadPrefs()
function savePrefs(){try{localStorage.setItem(PREFS_KEY,JSON.stringify(prefs))}catch{}}
pace.onchange=()=>{prefs.pace=Number(pace.value);resetCue();savePrefs();pace.blur()}
const rateSelect=$('rate'),settingsRate=$('settingsRate')
function applyPrefs(){
 const root=document.documentElement
 root.dataset.uiSize=prefs.uiSize
 root.dataset.contrast=prefs.contrast?'high':'normal'
 root.classList.toggle('pref-no-hints',!prefs.hints)
 root.classList.toggle('pref-no-key-hud',!prefs.keyHud)
 $('optHints').checked=prefs.hints
 $('optKeyHud').checked=prefs.keyHud
 $('optContrast').checked=prefs.contrast
 $('optLoop').checked=prefs.loop
 document.querySelectorAll('[data-ui-size]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.uiSize===prefs.uiSize)))
 v.playbackRate=prefs.rate
 if(rateSelect)rateSelect.value=String(prefs.rate)
 if(settingsRate)settingsRate.value=String(prefs.rate)
 pace.value=String(prefs.pace)
}
function setRate(value){
 const next=Number(value)
 if(!RATES.includes(next))return
 prefs.rate=next
 applyPrefs()
 savePrefs()
}
if(rateSelect)rateSelect.onchange=()=>{setRate(rateSelect.value);rateSelect.blur()}
if(settingsRate)settingsRate.onchange=()=>{setRate(settingsRate.value);settingsRate.blur()}
document.querySelectorAll('[data-ui-size]').forEach(b=>b.onclick=()=>{
 prefs.uiSize=b.dataset.uiSize;applyPrefs();savePrefs();b.blur()
})
$('optHints').onchange=e=>{prefs.hints=e.target.checked;applyPrefs();savePrefs()}
$('optKeyHud').onchange=e=>{prefs.keyHud=e.target.checked;applyPrefs();savePrefs()}
$('optContrast').onchange=e=>{prefs.contrast=e.target.checked;applyPrefs();savePrefs()}
$('optLoop').onchange=e=>{prefs.loop=e.target.checked;applyPrefs();savePrefs()}
const settingsToggle=$('settingsToggle'),settingsPanel=$('playerSettings')
function toggleSettings(open){
 settingsPanel.hidden=open===undefined?!settingsPanel.hidden:!open
 settingsToggle.setAttribute('aria-expanded',String(!settingsPanel.hidden))
}
settingsToggle.onclick=()=>{toggleSettings();settingsToggle.blur()}
$('settingsClose').onclick=()=>{toggleSettings(false);settingsToggle.focus()}
document.addEventListener('click',e=>{
 if(!settingsPanel.hidden&&!settingsPanel.contains(e.target)&&e.target!==settingsToggle)toggleSettings(false)
})
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!settingsPanel.hidden)toggleSettings(false)})
applyPrefs()
