const ir=geometry[2],fps=ir.fps
const clampFrame=f=>Math.max(0,Math.min(ir.length-1,f))
const frameAt=t=>clampFrame(Math.floor(t*fps+.00001))
let displayed=-1,previousPose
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
 if(!step||v.paused)return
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
