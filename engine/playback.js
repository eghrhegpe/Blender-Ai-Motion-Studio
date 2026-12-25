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
 // R8 deterministic contract: never commit a frame whose geometry chunk has
 // not arrived. Pause the video, label the wait explicitly, and commit the
 // frame atomically once the matching chunk is ready.
 if(__chunkHook&&!__chunkHook.ready(f)){__chunkHook.wait(f);return}
 if(f===displayed)return
 displayed=f
 canvas.dataset.frame=f
 slider.value=f/fps
 $('clock').textContent='F '+String(f).padStart(5,'0')
 const index=lastAtMost(ir.steps,f,s=>s.start)
 const step=ir.steps[index],ending=step&&f>=step.start+step.length
 let pose=index<0||ending?null:ir.track[lastAtMost(ir.track,f,p=>p[0])]
 const cue=step?step.cues[lastAtMost(step.cues,f-step.start,c=>c[0])]:undefined
 if(typeof updateKeyHud==='function')updateKeyHud(index,step,cue,f,ending)
 $('stateLabel').textContent=index<0?'成品预览':ending?'建模完成':'同步 3D'
 if(__chunkHook)__chunkHook.committed(f,index)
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
v.addEventListener('play',()=>{
 // Pressing play while a chunk is still missing: keep watching, but say the 3D
 // view is behind instead of leaving a "waiting for geometry" label beside a
 // running video.
 if(__chunkState&&__chunkState.waiting&&!__chunkState.degraded)__chunkDegrade(__chunkState.waiting)
})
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

// R8 deterministic playback contract: geometry chunks are requested from the
// playhead, and a frame is committed only when its chunk is loaded and valid.
// While a chunk is missing the video pauses, the 3D view keeps its last valid
// frame and an explicit overlay explains the wait or failure. (Offline
// monolithic viewers have no chunk manifest and stay on the original path.)
const __chunks=(typeof data!=='undefined'&&Array.isArray(data.chunks))?data.chunks:[]
const __chunkPolicy=((typeof data!=='undefined'&&data.chunk_policy)||{})
const __chunkState=__chunks.length?{
  loaded:new Set(),pending:new Map(),retry:new Map(),failures:new Map(),tries:new Map(),
  owners:new Map(),pieceRefs:new Map(),lru:[],
  cap:Math.max(1,+__chunkPolicy.cache_cap||4),
  timeout:Math.max(1000,+__chunkPolicy.timeout_ms||8000),
  retryDelay:Math.max(300,+__chunkPolicy.retry_ms||1500),
  stats:{loads:0,hits:0,misses:0,prefetch:0,errors:0,timeouts:0,evictions:0,waits:0,wait_ms:0,retries:0},
  waiting:null,desiredFrame:-1,desiredStep:-1,resumeOnReady:false,degraded:false,waitStarted:0,
  policyId:String(__chunkPolicy.id||'')
}:null
if(__chunkState){
  __chunks.forEach(c=>{if(c.embedded)__chunkState.loaded.add(c.index)})
  // Pieces present at boot (embedded opening chunk + final preview snapshot) are
  // base references and are never unloaded.
  for(const k of Object.keys(geometry[0]||{}))__chunkState.pieceRefs.set(k,1)
  window.__MOTION_CHUNK_DIAG__=()=>({
    policy:{...__chunkPolicy},
    loaded:[...__chunkState.loaded].sort((a,b)=>a-b),
    pending:[...__chunkState.pending.keys()],
    owners:Object.fromEntries([...__chunkState.owners].map(([i,o])=>[i,{steps:o.steps,frames:o.frames,pieces:o.pieces.length}])),
    waiting:__chunkState.waiting?{f:__chunkState.waiting.f,j:__chunkState.waiting.j,ci:__chunkState.waiting.ci,kind:__chunkState.waiting.kind,tries:__chunkState.waiting.tries,fails:__chunkState.waiting.fails}:null,
    desiredFrame:__chunkState.desiredFrame,desiredStep:__chunkState.desiredStep,
    resumeOnReady:__chunkState.resumeOnReady,degraded:__chunkState.degraded,
    stats:{...__chunkState.stats},
    residentPieces:Object.keys(geometry[0]||{}).length,
    residentFrames:(geometry[1]||[]).reduce((n,r)=>n+(r?1:0),0),
    residentTrack:(geometry[2].track||[]).length,
    viewer:(typeof viewport!=='undefined'&&viewport&&viewport.stats)?{...viewport.stats}:null
  })
}
function __chunkForStep(j){
  if(!__chunks.length)return -1
  for(const c of __chunks)if(j>=c.steps[0]&&j<c.steps[1])return c.index
  return __chunks.length-1
}
function __chunkStepOfFrame(f){return lastAtMost(ir.steps,f,s=>s.start)}
function __chunkRange(i){
  const c=__chunks[i]||{},s=c.steps||[]
  if(s.length!==2)return '第 '+(i+1)+' 块'
  return s[0]+1===s[1]?'第 '+(s[0]+1)+' 步':'第 '+(s[0]+1)+'–'+s[1]+' 步'
}
function __chunkReadyForFrame(f){
  if(!__chunkState)return true
  const j=__chunkStepOfFrame(f)
  if(j<0)return true
  const ci=__chunkForStep(j)
  return ci<0||__chunkState.loaded.has(ci)
}
function __mergeChunk(index,decoded){
  if(!Array.isArray(decoded)||decoded.length<3)throw new Error('chunk payload shape')
  const [cPieces,cFrames,cIr]=decoded
  if(!cPieces||typeof cPieces!=='object'||!Array.isArray(cFrames)||!cIr||typeof cIr!=='object')throw new Error('chunk payload shape')
  const cp=geometry[0],cf=geometry[1],irg=geometry[2]
  const chunk=__chunks[index]||{}
  const expectFrames=Array.isArray(chunk.frames)?chunk.frames[1]-chunk.frames[0]:cFrames.length
  if(cFrames.length!==expectFrames)throw new Error(__chunkRange(index)+'几何损坏，请刷新页面重试。')
  const incoming=(Array.isArray(cIr.track))?cIr.track:[]
  const s0=Array.isArray(chunk.steps)?chunk.steps[0]:-1
  const s1=Array.isArray(chunk.steps)?chunk.steps[1]:-1
  if(s0>=0&&incoming.some(p=>!Array.isArray(p)||!(p[1]>=s0&&p[1]<s1)))
    throw new Error(__chunkRange(index)+'几何损坏，请刷新页面重试。')
  for(const [k,row] of Object.entries(cPieces))if(!(k in cp))cp[k]=row
  // Keep global frame indexes stable: a chunk covers [s0,s1) and its frames
  // must land at those exact positions so pose[2]-1 works after random seeks.
  const f0=Array.isArray(chunk.frames)?chunk.frames[0]:cf.length
  cFrames.forEach((r,k)=>{cf[f0+k]=r})
  if(incoming.length){
    const byFrame=new Map()
    for(const pose of irg.track||[])if(Array.isArray(pose))byFrame.set(pose[0],pose)
    for(const pose of incoming)if(Array.isArray(pose))byFrame.set(pose[0],pose)
    irg.track=[...byFrame.values()].sort((a,b)=>a[0]-b[0])
  }
  return Object.keys(cPieces)
}
function __decodeChunk(i,payload){
  const dataPayload=(payload&&typeof payload==='object'&&!Array.isArray(payload)&&'payload'in payload)?payload.payload:payload
  if(payload&&typeof payload==='object'&&!Array.isArray(payload)&&payload.id&&__chunkState.policyId&&payload.id!==__chunkState.policyId)
    throw Object.assign(new Error(__chunkRange(i)+'几何版本不匹配，请刷新页面重试。'),{kind:'version'})
  if(!dataPayload)throw Object.assign(new Error(__chunkRange(i)+'几何数据缺失，请刷新页面重试。'),{kind:'missing'})
  try{return restoreGeometry(dataPayload)}
  catch(e){throw Object.assign(new Error(__chunkRange(i)+'几何损坏，请刷新页面重试。'),{kind:'corrupt'})}
}
function __chunkUnload(i){
  const st=__chunkState,owner=st&&st.owners.get(i)
  if(!owner)return
  const cf=geometry[1],last=cf.length-1
  for(let k=owner.frames[0];k<owner.frames[1];k++)if(k!==last)cf[k]=undefined
  const s0=owner.steps[0],s1=owner.steps[1]
  geometry[2].track=(geometry[2].track||[]).filter(p=>!(Array.isArray(p)&&p[1]>=s0&&p[1]<s1))
  for(const name of owner.pieces){
    const n=(st.pieceRefs.get(name)||0)-1
    if(n<=0){st.pieceRefs.delete(name);delete geometry[0][name]}
    else st.pieceRefs.set(name,n)
  }
  st.loaded.delete(i);st.owners.delete(i);st.lru=st.lru.filter(x=>x!==i)
  st.stats.evictions++
  try{if(typeof window.__viewerDropGeometryCache==='function')window.__viewerDropGeometryCache()}catch(e){}
}
function __chunkProtected(){
  const p=new Set()
  const add=ci=>{if(ci>=0&&ci<__chunks.length){p.add(ci);if(ci-1>=0)p.add(ci-1);if(ci+1<__chunks.length)p.add(ci+1)}}
  if(__chunkState.waiting)add(__chunkState.waiting.ci)
  const f=displayed>=0?displayed:frameAt(v.currentTime)
  const j=__chunkStepOfFrame(f)
  if(j>=0)add(__chunkForStep(j))
  // The final frame row holds the boot preview snapshot; keep its chunk resident.
  if(ir.steps.length)add(__chunkForStep(ir.steps.length-1))
  return p
}
function __chunkEvict(){
  const st=__chunkState
  if(!st)return
  // Practice/lab read arbitrary frame rows synchronously; keep every loaded
  // chunk resident while the workbench is active.
  if((document.documentElement.dataset.studyMode||'')==='practice')return
  const embedded=__chunks.reduce((n,c)=>n+(c.embedded?1:0),0)
  if(st.loaded.size-embedded<=st.cap)return
  const prot=__chunkProtected()
  for(const i of [...st.lru]){
    if(st.loaded.size-embedded<=st.cap)break
    if(__chunks[i].embedded||prot.has(i)||!st.loaded.has(i))continue
    __chunkUnload(i)
  }
}
function __loadChunk(i,prefetch){
  const st=__chunkState
  if(!st)return Promise.resolve()
  if(st.loaded.has(i)){st.stats.hits++;return Promise.resolve()}
  if(st.pending.has(i))return st.pending.get(i)
  st.stats.misses++
  const c=__chunks[i]
  const promise=new Promise((resolve,reject)=>{
    let done=false,timer=null,s=null
    const cleanup=()=>{if(timer){clearTimeout(timer);timer=null}if(s&&s.parentNode)s.parentNode.removeChild(s);s=null}
    const finishFail=(message,kind)=>{
      if(done)return
      done=true;cleanup()
      st.stats.errors++;if(kind==='timeout')st.stats.timeouts++
      // A failed/damaged payload must never poison later retries: drop it so
      // the next attempt fetches and executes a fresh script.
      try{delete window.MOTION_LESSON_CHUNKS[i]}catch(e){}
      st.pending.delete(i);st.retry.set(i,Date.now())
      st.failures.set(i,{message,kind,at:Date.now()})
      reject(Object.assign(new Error(message),{kind}))
    }
    const finishOk=()=>{
      if(done)return
      const payload=window.MOTION_LESSON_CHUNKS&&window.MOTION_LESSON_CHUNKS[i]
      let pieces
      try{
        const decoded=__decodeChunk(i,payload)
        pieces=__mergeChunk(i,decoded)
      }catch(e){
        finishFail(e&&e.message?e.message:__chunkRange(i)+'几何损坏，请刷新页面重试。',e&&e.kind||'corrupt')
        return
      }
      done=true;cleanup()
      // Release the raw global payload after merging: keeping window.MOTION_LESSON_CHUNKS
      // alive would double resident memory for every loaded chunk.
      try{delete window.MOTION_LESSON_CHUNKS[i]}catch(e){}
      st.loaded.add(i)
      st.owners.set(i,{steps:(c.steps||[]).slice(),frames:(c.frames||[]).slice(),pieces})
      for(const k of pieces)st.pieceRefs.set(k,(st.pieceRefs.get(k)||0)+1)
      st.stats.loads++;if(prefetch)st.stats.prefetch++
      st.pending.delete(i);st.retry.delete(i);st.failures.delete(i)
      st.lru=st.lru.filter(x=>x!==i);st.lru.push(i)
      try{__chunkEvict()}catch(e){}
      try{if(typeof document!=='undefined')document.dispatchEvent(new CustomEvent('lesson-chunk-loaded',{detail:{index:i}}))}catch(e){}
      resolve()
    }
    // A timed-out script may still arrive late; consume the delivered payload.
    if(window.MOTION_LESSON_CHUNKS&&window.MOTION_LESSON_CHUNKS[i]){Promise.resolve().then(finishOk);return}
    s=document.createElement('script');s.async=true
    const tries=st.tries.get(i)||0
    if(tries>0)st.stats.retries++
    st.tries.set(i,tries+1)
    const baseSrc=String(c.file||'')
    s.src=baseSrc+(tries>0?(baseSrc.includes('?')?'&':'?')+'retry='+tries:'')
    s.onload=finishOk
    s.onerror=()=>finishFail(__chunkRange(i)+'几何加载失败，请检查网络后重试。','network')
    timer=setTimeout(()=>finishFail(__chunkRange(i)+'几何加载超时，请检查网络后重试。','timeout'),st.timeout)
    document.head.appendChild(s)
  })
  st.pending.set(i,promise)
  return promise
}
function __prefetchNeighbors(ci){
  const st=__chunkState
  if(!st)return
  for(const n of [ci+1,ci-1]){
    if(n<0||n>=__chunks.length||__chunks[n].embedded)continue
    if(st.loaded.has(n)||st.pending.has(n))continue
    // Prefetch runs on every committed step. Without this guard a chunk that is
    // failing gets re-requested ~30 times a second (once per presented frame),
    // which turns a blip into a request storm; wait out the retry delay instead.
    if(st.failures.has(n)&&Date.now()-(st.retry.get(n)||0)<st.retryDelay)continue
    __loadChunk(n,true).catch(()=>{})
  }
}
function __ensureStep(j){
  const st=__chunkState
  if(!st)return Promise.resolve()
  const i=__chunkForStep(j)
  if(i<0||st.loaded.has(i))return Promise.resolve()
  const p=st.pending.get(i)||__loadChunk(i,false)
  return p.then(()=>{__prefetchNeighbors(i)})
}
// ---- explicit wait/error overlay (never pretend the 3D view is in sync) ----
let __waitEl=null,__waitTitle=null,__waitDetail=null,__waitRetry=null
function __chunkUiInit(){
  const stage=document.querySelector('.stage')
  if(!stage)return null
  const el=document.createElement('div')
  el.id='chunkWait'
  el.setAttribute('role','status')
  el.setAttribute('aria-live','polite')
  el.style.cssText='position:absolute;inset:0;display:none;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:24px;background:rgba(8,16,20,.82);color:#e8f4f5;font:14px/1.6 system-ui,-apple-system,sans-serif;text-align:center;z-index:6'
  const title=document.createElement('strong')
  title.style.cssText='font-size:15px;font-weight:600'
  const detail=document.createElement('span')
  detail.style.cssText='font-size:12px;color:#a8c6cc;max-width:32em'
  const retry=document.createElement('button')
  retry.type='button';retry.id='chunkRetry';retry.textContent='重试'
  retry.style.cssText='display:none;padding:6px 16px;border:1px solid #4fd1c5;border-radius:8px;background:#12313a;color:#e8f4f5;cursor:pointer;font:inherit'
  retry.onclick=()=>__chunkRetryClick()
  el.append(title,detail,retry)
  stage.appendChild(el)
  __waitEl=el;__waitTitle=title;__waitDetail=detail;__waitRetry=retry
  return el
}
function __waitShow(kind,title,detail,showRetry){
  const el=__waitEl||__chunkUiInit()
  if(el){el.style.display='flex';el.dataset.kind=kind;__waitTitle.textContent=title;__waitDetail.textContent=detail||'';__waitRetry.style.display=showRetry?'inline-block':'none'}
  const label=$('stateLabel')
  if(label){label.textContent=kind==='loading'?'等待几何':(kind==='degraded'?'3D 未同步':'几何加载失败');label.dataset.chunkWait='1'}
}
function __waitHide(){
  if(__waitEl)__waitEl.style.display='none'
  const label=$('stateLabel')
  if(label&&label.dataset.chunkWait){delete label.dataset.chunkWait;label.textContent='同步 3D'}
}
function __scheduleChunkRetry(w){
  if(!__chunkState||w._timer)return
  // A CDN edge that just answered 503 usually answers the next attempt from a
  // healthy edge; the policy's 1.5s + 3s kept the video paused ~4.6s for two
  // blips. Retry the first attempts quickly, then back off.
  const delays=[Math.min(600,__chunkState.retryDelay),1200,2500,5000]
  const tries=w.tries||0
  const delay=delays[Math.min(tries,delays.length-1)]
  w.tries=tries+1
  w._timer=setTimeout(()=>{
    w._timer=null
    if(!__chunkState||__chunkState.waiting!==w)return
    __chunkState.retry.delete(w.ci)
    __chunkRequestCurrent()
  },delay)
}
function __chunkRequestCurrent(){
  const st=__chunkState,w=st&&st.waiting
  if(!w)return
  const ci=w.ci
  if(st.loaded.has(ci)){__onChunkReady(ci);return}
  if(st.pending.has(ci)){
    st.pending.get(ci).then(()=>__onChunkReady(ci),err=>__onChunkFailed(ci,err))
    return
  }
  if(st.failures.has(ci)&&Date.now()-(st.retry.get(ci)||0)<st.retryDelay){
    __scheduleChunkRetry(w);return
  }
  __loadChunk(ci,false).then(()=>__onChunkReady(ci),err=>__onChunkFailed(ci,err))
}
function __onChunkFailed(ci,err){
  const st=__chunkState,w=st&&st.waiting
  if(!w||w.ci!==ci)return
  w.fails=(w.fails||0)+1
  if(w.fails>=__CHUNK_DEGRADE_AFTER){__chunkDegrade(w);__scheduleChunkRetry(w);return}
  w.kind='error'
  const retryInfo=w.tries?'自动重试 '+w.tries+' 次后仍失败，继续重试中…':'即将自动重试…'
  __waitShow('error',err&&err.message?err.message:__chunkRange(ci)+'几何加载失败，请检查网络后重试。',retryInfo+'（也可点击重试或刷新页面）',true)
  __scheduleChunkRetry(w)
}
// After three failed attempts (0.6s + 1.2s of backoff) the block is more likely
// a CDN problem than a blip. Keeping the video paused turns the whole lesson into a frozen page, so
// let playback continue, keep the 3D view on its last verified frame and say so
// explicitly. The frame-commit contract is unchanged: no unverified frame is
// ever presented.
const __CHUNK_DEGRADE_AFTER=3
function __chunkDegrade(w){
  const st=__chunkState
  if(!st)return
  if(!st.degraded){
    st.degraded=true
    if(st.resumeOnReady&&v.paused&&typeof playVideo==='function'){
      st.resumeOnReady=false;delete v.dataset.r8AutoPaused;playVideo()
    }
  }
  // Later failures keep the same wording so the label does not flip between
  // "load failed" and "not synced" while the video runs on.
  __waitShow('degraded','3D 未同步：'+__chunkRange(w.ci)+'几何仍在重试…','视频继续播放，几何到达后自动对齐',true)
}
function __chunkRetryClick(){
  const st=__chunkState,w=st&&st.waiting
  if(!w)return
  if(w._timer){clearTimeout(w._timer);w._timer=null}
  st.retry.delete(w.ci);w.kind='loading'
  __waitShow('loading','正在载入'+__chunkRange(w.ci)+'几何…','',false)
  __chunkRequestCurrent()
}
function __chunkRefresh(){
  previousPose=undefined;displayed=-1
  present(frameAt(v.currentTime))
}
function __onChunkReady(ci){
  const st=__chunkState
  if(!st)return
  const w=st.waiting
  if(w&&w.ci===ci){
    if(w._timer)clearTimeout(w._timer)
    st.waiting=null
    st.degraded=false
    st.stats.wait_ms+=(Date.now()-st.waitStarted)
    __waitHide()
    __chunkRefresh()
    if(st.resumeOnReady&&!st.waiting&&v.paused&&typeof playVideo==='function'){
      st.resumeOnReady=false;delete v.dataset.r8AutoPaused;playVideo()
    }
    return
  }
  // A prefetched chunk finished while the user sits paused on a frame that
  // needed it: commit that frame now (pending completion always refreshes).
  if(!w&&displayed>=0){
    const f=frameAt(v.currentTime)
    if(__chunkReadyForFrame(f)&&__chunkStepOfFrame(f)!==__chunkStepOfFrame(displayed))__chunkRefresh()
  }
}
function __chunkWait(f){
  const st=__chunkState
  if(!st)return
  const j=__chunkStepOfFrame(f)
  if(j<0)return
  const ci=__chunkForStep(j)
  st.desiredFrame=f;st.desiredStep=j
  const w=st.waiting
  if(w&&w.ci===ci){
    w.f=f;w.j=j
    return
  }
  if(w&&w._timer)clearTimeout(w._timer)
  const wasWaiting=!!w
  st.waiting={f,j,ci,since:Date.now(),kind:'loading',tries:0,fails:0,_timer:null}
  if(!wasWaiting){st.stats.waits++;st.waitStarted=Date.now()}
  if(st.degraded){
    // The video keeps running, so this runs once per presented frame: only ask
    // for the chunk when no attempt is in flight and no backoff timer is armed.
    __waitShow('degraded','3D 未同步：'+__chunkRange(ci)+'几何仍在重试…','视频继续播放，几何到达后自动对齐',true)
    const ww=st.waiting
    if(!ww._timer&&!st.pending.has(ci))__chunkRequestCurrent()
    return
  }
  if(!v.paused){st.resumeOnReady=true;v.dataset.r8AutoPaused='1';v.pause()}
  const follow=st.resumeOnReady?'视频已暂停，载入完成后自动继续':'载入完成后显示同步 3D'
  __waitShow('loading','正在载入'+__chunkRange(ci)+'几何…',follow,false)
  __chunkRequestCurrent()
}
function __chunkCommitted(f,index){
  const st=__chunkState
  if(!st)return
  st.desiredFrame=f;st.desiredStep=index
  if(st.waiting){
    if(st.waiting._timer)clearTimeout(st.waiting._timer)
    st.waiting=null;st.resumeOnReady=false;st.degraded=false;delete v.dataset.r8AutoPaused
    st.stats.wait_ms+=(Date.now()-st.waitStarted)
    __waitHide()
  }
  if(index>=0){
    const ci=__chunkForStep(index)
    if(ci>=0&&st.loaded.has(ci))__prefetchNeighbors(ci)
  }
}
if(__chunkState){
  __chunkHook={
    ready:f=>__chunkReadyForFrame(f),
    wait:f=>__chunkWait(f),
    committed:(f,index)=>__chunkCommitted(f,index)
  }
  // Boot frame (already rendered from the embedded chunk) starts neighbor prefetch.
  if(displayed>=0)__chunkCommitted(displayed,__chunkStepOfFrame(displayed))
}
if(typeof initPracticeWorkbench==="function")initPracticeWorkbench()
