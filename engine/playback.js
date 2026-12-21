const ir=geometry[2],fps=ir.fps
const clampFrame=f=>Math.max(0,Math.min(ir.length-1,f))
const frameAt=t=>clampFrame(Math.floor(t*fps+.00001))
let displayed=-1,previousPose
const drills=ir.steps.flatMap((s,n)=>s.exercise?[n]:[])
let passed=-1
if(!drills.length||!gl){
 pace.selectedIndex=1
 pace.options[3].disabled=true
 $('practiceJump').hidden=true
}
$('practiceJump').onclick=()=>{
 pace.selectedIndex=3
 go(drills.find(n=>n>i)??drills[0])
}
function cancelPractice(){
 passed=-1
 if(!exercise)return
 exercise=null
 show(i,previousPose)
 $('stateLabel').textContent='同步 3D'
}
function answerEdge(index){
 const task=exercise
 if(task.done)return
 const edge=task.edges[index]
 task.error=index<0
 if(index<0)task.message='未命中，请点击黄色边线的中段'
 else if(task.picked.has(edge))task.message='这条已选，继续点击黄色边'
 else{
  task.picked.add(edge)
  task.message='选对了，继续点击黄色边'
  if(task.picked.size===task.edges.length){
   task.done=true
   task.message='全部选对，继续播放'
   setTimeout(()=>{
    if(exercise!==task)return
    cancelPractice()
    passed=i
    playVideo()
   },650)
  }
 }
 show(i,previousPose)
}
v.addEventListener('play',()=>{if(exercise&&!v.seeking)v.pause()})
function stepFrame(delta){
 v.pause()
 const base=v.seeking?frameAt(v.currentTime):displayed
 v.currentTime=(clampFrame(base+delta)+.25)/fps
}
$('backFrame').onclick=()=>stepFrame(-1)
$('forwardFrame').onclick=()=>stepFrame(1)
document.addEventListener('keydown',e=>{
 if(!['ArrowLeft','ArrowRight'].includes(e.key)||['SELECT','VIDEO'].includes(e.target.tagName))return
 e.preventDefault();stepFrame(e.key==='ArrowRight'?1:-1)
})
function present(f){
 if(exercise&&f!==exercise.frame)cancelPractice()
 if(f===displayed)return
 displayed=f
 canvas.dataset.frame=f
 slider.value=f/fps
 $('clock').textContent=stamp(f/fps)+' / '+stamp(+slider.max)+'　·　F '+String(f).padStart(5,'0')
 const index=ir.steps.findLastIndex(s=>s.start<=f)
 const step=ir.steps[index],ending=step&&f>=step.start+step.length
 const pose=index<0||ending?null:ir.track.findLast(p=>p[0]<=f)
 const cue=step?.cues.findLast(c=>c[0]<=f-step.start)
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
   if(i>=0)a.scrollLeft=list[i].offsetLeft-a.clientWidth*.33
 }
 if(passed!==i||f<step?.exercise?.frame)passed=-1
 if(!step||v.paused)return
 if(pace.selectedIndex===3&&step.exercise&&passed!==i&&f>=step.exercise.frame&&!ending){
  v.pause()
  exercise={...step.exercise,picked:new Set(),message:'依次点击黄色轮廓边'}
  v.currentTime=(exercise.frame+.25)/fps
  if(f!==exercise.frame)present(exercise.frame)
  show(i,previousPose)
  $('stateLabel').textContent='选边练习'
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
