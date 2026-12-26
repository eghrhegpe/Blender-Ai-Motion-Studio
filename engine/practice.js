// Integrated practice workbench: real key input, descriptive mistakes, before/after
// geometry diff and a visual chapter timeline, all derived from STEP_META + timeline geometry.
const wbRoot=document.documentElement
const wbEl=document.getElementById('practiceWorkbench')
let wbMaterialLab=null
function wbMaterial(){
 if(wbMaterialLab)return wbMaterialLab
 if(typeof motionMatLab==='undefined'||!motionMatLab.mount||typeof wb$!=='function')return null
 const body=wb$('wbMaterialBody');if(!body)return null
 const mats=(typeof LESSON_MATERIALS!=='undefined'&&Array.isArray(LESSON_MATERIALS))?LESSON_MATERIALS:[]
 wbMaterialLab=motionMatLab.mount(body,{materials:mats,stepCount:list.length,stepMaterial:n=>(typeof STEP_META!=='undefined'&&STEP_META[n]&&STEP_META[n].material)||null})
 const ok=!!(wbMaterialLab&&wbMaterialLab.materials&&wbMaterialLab.materials.length)
 const block=wb$('wbMaterialBlock');if(block)block.hidden=!ok
 const state=wb$('wbMaterialState');if(state)state.textContent=ok?'可调':'无材质'
 return wbMaterialLab
}
const wb$=id=>document.getElementById(id)
const STUDY_MODE_KEY='motion-studio:study-mode',PRACTICE_STEP_KEY='motion-studio:practice-step'
let practice=null,phaseItems=[],practiceBound=false,wbActivationEpoch=0
const wbFactCache=new Map()

function wbEsc(value){
 return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
}
function wbPad(n){return String(n).padStart(2,'0')}
function wbChapterNames(){
 if(typeof CHAPTERS!=='undefined'&&Array.isArray(CHAPTERS))return CHAPTERS
 if(window.MOTION_LESSON_DATA&&Array.isArray(window.MOTION_LESSON_DATA.chapters))return window.MOTION_LESSON_DATA.chapters
 return []
}
function wbChapterIndex(meta){
 if(!meta)return 0
 if(typeof meta.chapter==='number')return meta.chapter
 const names=wbChapterNames(),at=names.indexOf(String(meta.chapter??''))
 return at>=0?at:0
}
function wbChapterName(meta){
 if(!meta)return ''
 if(typeof meta.chapter==='number')return wbChapterNames()[meta.chapter]||('第 '+(meta.chapter+1)+' 章')
 return String(meta.chapter??'')
}
function wbInfo(step){
 const meta=(typeof STEP_META!=='undefined'&&STEP_META[step])||{}
 const authored=(typeof ir!=='undefined'&&ir.steps&&ir.steps[step])||{}
 const title=String(meta.title||authored.title||list[step]?.firstChild?.textContent||'')
 const narration=String(meta.narration||authored.narration||'').trim()
 return {
  meta,title,narration,chapterIndex:wbChapterIndex(meta),
  chapter:wbChapterName(meta),
  keys:String(meta.evidenceLevel==='recorded-programmatic'?'':meta.keys||authored.keys||'').replace(/Enter/g,'回车'),
  hints:Array.isArray(meta.hints)?meta.hints:(authored.hints||[]),
  op:authored.operation?.op||'',
 }
}
function wbTokenSpec(text){
 const t=String(text||'').trim()
 if(t==='回车'||t==='Enter')return {label:'回车',mode:'key',match:e=>e.key==='Enter'}
 if(t==='Tab')return {label:t,mode:'key',match:e=>e.key==='Tab'}
 if(t==='空格')return {label:t,mode:'key',match:e=>e.key===' '}
 if(/^F([1-9]|1[0-2])$/.test(t))return {label:t,mode:'key',match:e=>e.key===t}
 const parts=t.split('+'),mods=['Ctrl','Control','Shift','Alt']
 if(parts.length>1&&parts.every(p=>mods.includes(p)||/^[A-Za-z0-9]$/.test(p))){
  const base=parts.filter(p=>!mods.includes(p))
  if(base.length===1){
   const key=base[0].toLowerCase(),needCtrl=parts.includes('Ctrl')||parts.includes('Control')
   const needShift=parts.includes('Shift'),needAlt=parts.includes('Alt')
   return {label:t,mode:'key',match:e=>e.ctrlKey===needCtrl&&e.shiftKey===needShift&&
    e.altKey===needAlt&&!e.metaKey&&e.key.toLowerCase()===key}
  }
 }
 if(/^[A-Za-z]$/.test(t))return {label:t,mode:'key',match:e=>!e.ctrlKey&&!e.altKey&&!e.metaKey&&e.key.toLowerCase()===t.toLowerCase()}
 if(/^-?\d+(\.\d+)?$/.test(t))return {label:t,mode:'chars',chars:[...t]}
 return {label:t,mode:'manual'}
}
function wbTokens(step){
 const info=wbInfo(step)
 if(info.meta.evidenceLevel==='recorded-programmatic')return [{label:'查看结果',mode:'review',hint:info.meta.recordedCommand}]
 const raw=info.keys.split('→').map(t=>t.trim().replace(/Enter/g,'回车')).filter(Boolean)
 if(!raw.length)return [{...wbTokenSpec('完成本步'),hint:''}]
 return raw.map((token,index)=>({...wbTokenSpec(token),hint:String(info.hints[index]??'')}))
}
function wbNum(value,digits=3){
 if(!Number.isFinite(value))return '0'
 return value.toFixed(digits).replace(/\.?0+$/,'')||'0'
}
function wbDeltaText(value,digits=3){
 const text=wbNum(Math.abs(value),digits)
 return (value>0?'+':value<0?'−':'')+text
}
// Track rows may carry per-frame vertex overrides for the active object (older builds
// keep one snapshot per step and animate the last object in between). Read the same
// pose the 3D viewport renders instead of assuming every step has its own snapshot.
function wbPose(step,end){
 const s=ir.steps[step]
 if(!s)return {frame:0,override:null,key:''}
 const frame=Math.max(0,Math.min(ir.length-1,end?s.start+s.length-1:s.start))
 const row=ir.track[lastAtMost(ir.track,frame,p=>p[0])]
 const frameIndex=row&&row[2]?row[2]:0
 const snap=frameIndex?(geometry[1][frameIndex-1]||[]):[]
 return {frame:frameIndex,override:row&&row[3]?row[3]:null,
  key:snap.length?snap.at(-1)[0]:'',name:snap.length?snap.at(-1)[1]:'',
  selections:row&&row[4]?row[4]:0}
}
function wbFrame(step,end){return wbPose(step,end).frame}
function wbStats(pose){
 const empty={verts:0,tris:0,edges:0,lo:[0,0,0],hi:[0,0,0],size:[0,0,0],center:[0,0,0],objects:[]}
 const frameIndex=typeof pose==='number'?pose:(pose?.frame||0)
 const override=typeof pose==='number'?null:pose?.override
 const overrideKey=typeof pose==='number'?'':pose?.key
 if(!frameIndex)return empty
 const snap=geometry[1][frameIndex-1]||[]
 if(!snap.length)return empty
 let verts=0,tris=0,edges=0,lo=[Infinity,Infinity,Infinity],hi=lo.map(()=>-Infinity)
 const objects=[]
 for(const [key,name] of snap){
  const row=geometry[0][key]
  if(!row)continue
  const base=override&&key===overrideKey?override:row[0],es=row[1],ts=row[2]
  verts+=base.length;edges+=es.length;tris+=ts.length
  if(name&&!objects.includes(name))objects.push(name)
  for(const p of base)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
 }
 if(!verts)return empty
 return {verts,tris,edges,lo,hi,size:hi.map((v,k)=>v-lo[k]),center:lo.map((v,k)=>(v+hi[k])/2),objects}
}
function wbFacts(step){
 if(wbFactCache.has(step))return wbFactCache.get(step)
 const bp=wbPose(step,false),ap=wbPose(step,true)
 const before=wbStats(bp),after=wbStats(ap)
 const dv=after.verts-before.verts,df=after.tris-before.tris,de=after.edges-before.edges
 let localMax=0
 if(bp.name&&bp.name===ap.name){
  const bv=wbObjectVerts(bp,bp.key),av=wbObjectVerts(ap,ap.key)
  if(bv&&av&&bv.length===av.length){
   for(let i=0;i<bv.length;i++){
    const dx=av[i][0]-bv[i][0],dy=av[i][1]-bv[i][1],dz=av[i][2]-bv[i][2]
    const d=Math.sqrt(dx*dx+dy*dy+dz*dz)
    if(d>localMax)localMax=d
   }
  }
 }
 const chips=[],parts=[]
 if(!before.verts&&after.verts){
  parts.push('从空场景生成几何体')
  chips.push({text:'顶点 +'+after.verts,add:true})
  if(after.edges)chips.push({text:'边 +'+after.edges,add:true})
  if(after.tris)chips.push({text:'面 +'+after.tris,add:true})
  parts.push('顶点增加到 '+after.verts+' 个')
 }else if(before.verts&&after.verts){
  if(dv){chips.push({text:'顶点 '+wbDeltaText(dv),add:dv>0});parts.push('顶点'+(dv>0?'增加 ':'减少 ')+Math.abs(dv)+' 个')}
  if(df){chips.push({text:'面 '+wbDeltaText(df),add:df>0});parts.push('面数'+(df>0?'增加 ':'减少 ')+Math.abs(df)+' 个')}
  if(de){chips.push({text:'边 '+wbDeltaText(de),add:de>0})}
  const dz=after.size[2]-before.size[2],dx=after.size[0]-before.size[0],dy=after.size[1]-before.size[1]
  if(Math.abs(dz)>.001){
   chips.push({text:'高度 '+wbNum(before.size[2])+' → '+wbNum(after.size[2])+' m',add:dz>0})
   parts.push('高度从 '+wbNum(before.size[2])+' m 变为 '+wbNum(after.size[2])+' m')
  }
  if(Math.abs(dx)>.001||Math.abs(dy)>.001){
   chips.push({text:'宽度 '+wbNum(before.size[0])+' → '+wbNum(after.size[0])+' m',add:dx>0})
   parts.push('宽度从 '+wbNum(before.size[0])+' m 变为 '+wbNum(after.size[0])+' m')
  }
  const dcz=after.center[2]-before.center[2]
  if(Math.abs(dcz)>.001&&Math.abs(dz)<=.001){
   chips.push({text:'整体'+(dcz>0?'上移 ':'下移 ')+wbNum(Math.abs(dcz))+' m',add:false})
   parts.push('模型整体'+(dcz>0?'上移 ':'下移 ')+wbNum(Math.abs(dcz))+' m')
  }
  if(localMax>.001&&!dv&&!df&&!de&&Math.abs(dz)<=.001&&Math.abs(dx)<=.001&&Math.abs(dy)<=.001&&Math.abs(dcz)<=.001){
   chips.push({text:'局部形状变化 · 最大位移 '+wbNum(localMax)+' m',add:true})
   parts.push('顶点数不变，但局部形状发生变化（最大位移 '+wbNum(localMax)+' m）')
  }
 }
 if(before.objects.join('|')!==after.objects.join('|')&&after.objects.length)
  parts.unshift('对象：'+(after.objects.join('、')||'无'))
 if(!chips.length)chips.push({text:'几何不变 · 选区/操作状态变化',neutral:true})
 const result=parts.length?'完成后：'+parts.join('；')+'。':'这一步不改变几何体，只调整选区或操作状态，为下一步操作做准备。'
 const facts={result,chips}
 wbFactCache.set(step,facts)
 return facts
}
function wbRenderDelta(chips){
 const listEl=wb$('wbDelta')
 if(!listEl)return
 listEl.replaceChildren()
 for(const chip of chips){
  const li=document.createElement('li')
  li.textContent=chip.text
  if(chip.add)li.className='add'
  else if(chip.neutral)li.className='neutral'
  listEl.appendChild(li)
 }
}
function wbFindStep(el,selector){return el?.closest?el.closest(selector):null}
function wbActiveChapter(){
 return practice?wbInfo(practice.step).chapterIndex:Math.max(0,wbInfo(Math.max(0,i)).chapterIndex)
}
function wbSyncPhase(){
 const active=wbActiveChapter()
 for(const item of phaseItems){
  item.button.classList.toggle('active',item.chapter===active)
  item.button.classList.toggle('past',item.chapter<active)
  if(item.chapter===active)item.button.setAttribute('aria-current','step');else item.button.removeAttribute('aria-current')
 }
}
function wbDrawPhaseThumb(canvas,step){
 const ctx=canvas.getContext('2d')
 if(!ctx)return
 const w=canvas.width,h=canvas.height
 ctx.clearRect(0,0,w,h)
 const frameIndex=wbFrame(step,true)||geometry[1].length
 const snap=geometry[1][frameIndex-1]||[]
 if(!snap.length)return
 const az=32*Math.PI/180,el=26*Math.PI/180,s=Math.sin(az),c=Math.cos(az),g=Math.cos(el),t=Math.sin(el)
 const project=p=>[p[0]*c+p[1]*s,-p[0]*s*t+p[1]*c*t+p[2]*g]
 const lines=[];let lo=[Infinity,Infinity],hi=[-Infinity,-Infinity],count=0,total=0
 for(const [key] of snap){
  const row=geometry[0][key]
  if(!row)continue
  total+=row[1].length
 }
 const stride=Math.max(1,Math.ceil(total/520))
 for(const [key] of snap){
  const row=geometry[0][key]
  if(!row)continue
  const base=row[0]
  for(const [a,b] of row[1]){
   if(count++%stride)continue
   const pa=project(base[a]),pb=project(base[b]),line=[pa,pb]
   lines.push(line)
   for(const p of line)for(let k=0;k<2;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
  }
 }
 if(!lines.length)return
 const bw=Math.max(1e-6,hi[0]-lo[0]),bh=Math.max(1e-6,hi[1]-lo[1])
 const scale=Math.min((w-10)/bw,(h-10)/bh),cx=(lo[0]+hi[0])/2,cy=(lo[1]+hi[1])/2
 ctx.strokeStyle='rgba(125,255,230,.72)';ctx.lineWidth=1
 ctx.beginPath()
 for(const [pa,pb] of lines){
  ctx.moveTo(w/2+(pa[0]-cx)*scale,h/2-(pa[1]-cy)*scale)
  ctx.lineTo(w/2+(pb[0]-cx)*scale,h/2-(pb[1]-cy)*scale)
 }
 ctx.stroke()
}
function wbBuildPhaseRail(){
 const rail=wb$('phaseRail')
 if(!rail)return
 rail.replaceChildren();phaseItems=[]
 const names=wbChapterNames(),groups=new Map()
 STEP_META.forEach((meta,index)=>{
  const ch=wbChapterIndex(meta)
  if(!groups.has(ch))groups.set(ch,[])
  groups.get(ch).push(index)
 })
 for(const [ch,steps] of [...groups.entries()].sort((a,b)=>a[0]-b[0])){
  const first=steps[0],last=steps.at(-1)
  const button=document.createElement('button')
  button.type='button';button.className='phase-card';button.dataset.phase=String(ch);button.dataset.step=String(first)
  button.setAttribute('aria-label','跳到第 '+(ch+1)+' 章 '+wbChapterName({chapter:ch})+' 第 '+(first+1)+' 步')
  const canvas=document.createElement('canvas')
  canvas.width=148;canvas.height=116
  button.appendChild(canvas)
  const no=document.createElement('span');no.className='phase-no';no.textContent=wbPad(ch+1);button.appendChild(no)
  const title=document.createElement('strong');title.textContent=wbChapterName({chapter:ch})||names[ch]||('第 '+(ch+1)+' 章');button.appendChild(title)
  const range=document.createElement('small');range.textContent='第 '+wbPad(first+1)+'–'+wbPad(last+1)+' 步';button.appendChild(range)
  wbDrawPhaseThumb(canvas,last)
  button.onclick=()=>{document.activeElement?.blur?.();startPracticeStep(first)}
  rail.appendChild(button)
  phaseItems.push({button,chapter:ch})
 }
}
function wbObjectVerts(pose,key){
 const frameIndex=typeof pose==='number'?pose:(pose?.frame||0)
 if(!frameIndex)return null
 const row=geometry[0][key]
 if(!row)return null
 if(typeof pose!=='number'&&pose?.override&&pose.key===key)return pose.override
 return row[0]
}
function wbNamedVerts(pose,name){
 const frameIndex=typeof pose==='number'?pose:(pose?.frame||0)
 if(!frameIndex)return null
 const snap=geometry[1][frameIndex-1]||[]
 const hit=snap.filter(([,n])=>n===name).at(-1)
 return hit?wbObjectVerts(pose,hit[0]):null
}
function wbContractFor(step){
 const contract=typeof EXPECT_CONTRACT!=='undefined'?EXPECT_CONTRACT:null
 if(!contract||!Array.isArray(contract.chapters))return null
 // Chapter names are presentation text and need not be unique.
 return contract.chapters.find(c=>Number.isInteger(c.firstStep)&&Number.isInteger(c.lastStep)&&step>=c.firstStep&&step<=c.lastStep)||null
}
function wbBounds(verts){
 const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity]
 for(const p of verts)for(let k=0;k<3;k++){if(p[k]<lo[k])lo[k]=p[k];if(p[k]>hi[k])hi[k]=p[k]}
 return {lo,hi,size:hi.map((v,k)=>v-lo[k]),center:lo.map((v,k)=>(v+hi[k])/2)}
}
function wbMirrorError(verts,axis,about){
 const n=verts.length
 // Never let a skipped vertex certify symmetry. Keep UI work bounded.
 if(n>700||!n)return null
 let worst=0
 for(let i=0;i<n;i++){
  const p=verts[i],qx=axis===0?2*about-p[0]:p[0],qy=axis===1?2*about-p[1]:p[1],qz=axis===2?2*about-p[2]:p[2]
  let best=Infinity
  for(let j=0;j<n;j++){
   const q=verts[j],dx=qx-q[0],dy=qy-q[1],dz=qz-q[2],d=dx*dx+dy*dy+dz*dz
   if(d<best)best=d
  }
  if(best>worst)worst=best
 }
 return Math.sqrt(worst)
}
// World-space snapshots are rounded to 7 decimal places at export. The
// resulting size/center and mirrored-distance uncertainty is <= 2e-7 m;
// defer the narrow ambiguous band instead of relaxing Blender's tolerance.
function wbToleranceState(error,tol){
 if(!Number.isFinite(error)||!Number.isFinite(tol)||tol<=0)return 'build'
 const margin=2e-7
 if(error<tol-margin)return 'ok'
 if(error>tol+margin)return 'bad'
 return 'build'
}
function wbCheckContract(contract,pose){
 const results=[]
 const delegated=(check,reason='前端未复刻')=>({state:'build',text:check.label+'：需 Blender 端校验（'+reason+'）'})
 const validTriple=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite)
 for(const target of contract.targets||[]){
  const verts=wbNamedVerts(pose,target.object)
  for(const check of target.checks||[]){
   if(check.support!=='browser'){
    results.push(delegated(check))
    continue
   }
   if(!verts||!verts.length){
    results.push({state:'bad',text:check.label+'：未找到对象 “'+target.object+'”'})
    continue
   }
   if(!verts.every(validTriple)){
    results.push(delegated(check,'几何数据不完整'))
    continue
   }
   if(check.type==='size'||check.type==='center'){
    const b=wbBounds(verts),got=check.type==='size'?b.size:b.center
    const want=check.expected,tol=check.tol??0.01
    if(!validTriple(want)){results.push(delegated(check,'目标数据不完整'));continue}
    const state=wbToleranceState(Math.max(...got.map((v,k)=>Math.abs(v-want[k]))),tol)
    if(state==='build'){results.push(delegated(check,'接近容差边界或容差无效'));continue}
    const label=check.type==='size'?'尺寸':'中心'
    const fmt=arr=>arr.map(v=>wbNum(v)).join(' × ')
    results.push({state,text:state==='ok'?(label+' ✓ '+fmt(got)+' m'):(label+' ✗ 当前 '+fmt(got)+' m，目标 '+fmt(want)+' m（容差 '+wbNum(tol,tol<.001?5:3)+'）')})
   }else if(check.type==='symmetric'){
    if(verts.length>700){results.push(delegated(check,'超过 700 顶点，禁止抽样判通过'));continue}
    const axes=check.axes,about=check.about??[0,0,0]
    if(!Array.isArray(axes)||!axes.length||!validTriple(about)||axes.some(a=>!['X','Y','Z'].includes(a))){
     results.push(delegated(check,'对称目标数据不完整'));continue
    }
    let worst=0
    for(const axis of axes){
     const k='XYZ'.indexOf(axis)
     worst=Math.max(worst,wbMirrorError(verts,k,about[k]))
    }
    const tol=check.tol??0.005,state=wbToleranceState(worst,tol)
    if(state==='build'){results.push(delegated(check,'接近容差边界或容差无效'));continue}
    results.push({state,text:state==='ok'?(check.label+' ✓ '+axes.join('/')+' 轴最大偏差 '+wbNum(worst,4)+' m'):
      (check.label+' ✗ '+axes.join('/')+' 轴最大镜像偏差 '+wbNum(worst,4)+' m（上限 '+wbNum(tol)+' m）')})
   }else{
    results.push(delegated(check))
   }
  }
 }
 for(const relation of contract.relations||[]){
  results.push(delegated(relation))
 }
 return results
}
function wbClearContract(){
 const list=wb$('wbContractList'),state=wb$('wbContractState'),note=wb$('wbContractNote'),btn=wb$('wbVerifyChapter')
 if(list)list.replaceChildren()
 const contract=practice&&wbContractFor(practice.step)
 if(practice?.loading){
  if(btn)btn.textContent='对照章末造型'
  if(state)state.textContent=practice.loadFailed?'课程几何未载入':'正在加载课程几何'
  if(note)note.textContent=practice.loadFailed?'加载失败；请刷新页面重试，或选择其他步骤。':'等待当前步及操作前几何分块；旧画面暂留，不对照。'
  return
 }
 const lab=!!wbLabPose
 const ready=contract&&practice.finished&&practice.step===contract.lastStep
 if(btn)btn.textContent=lab?'试调对照章末目标':'对照章末造型'
 if(!contract){
  if(state)state.textContent='暂无验收项'
  if(note)note.textContent='本章没有可用的 expect 目标；可对照本步几何变化。'
 }else if(lab){
  if(state)state.textContent='参数实验 · 非验收'
  if(note)note.textContent='与章末目标作试调对照；当前变体未经过 Blender 校验。'
 }else if(ready){
  if(state)state.textContent='章末快照待对照'
  if(note)note.textContent='浏览器仅对照课程快照的可验项；不代表你的 Blender 模型已验收。'
 }else{
  if(state)state.textContent='尚未完成章末'
  if(note)note.textContent='完成本章最后一步后才对照章末目标；中间步骤不是成品。'
 }
}
let wbLabPose=null
function wbCurrentPose(){
 if(wbLabPose)return wbLabPose
 return practice?wbPose(practice.step,practice.finished):null
}
function wbRestoreStandardPose(step){
 const pose=wbPose(step,true)
 if(typeof show==='function')show(step+1,[0,step,pose.frame,pose.override,pose.selections||0])
}
// R8: the R7 #practiceLab is the single parameter trial (G/S/R + safe
// read-only fallback). The older upstream #wbLab stays in the markup for
// compatibility but is always disabled so two sliders can never disagree.
function wbDisableLab(){
 const el=wb$('wbLab');if(el)el.hidden=true
 if(practice)practice.lab=null
 wbLabPose=null
 const range=wb$('wbLabRange');if(range)range.value='1'
 const value=wb$('wbLabValue');if(value)value.textContent='标准值 100%'
}
function wbSetupLab(){wbDisableLab();return false}
function wbClearTrialOverride(){
 wbLabPose=null
 if(practice)practice.lab=null
 if(typeof viewport!=='undefined'&&viewport&&viewport.setTrial)viewport.setTrial(null)
}
function wbApplyLab(value){
 if(!practice||!practice.lab)return
 const t=Math.max(.5,Math.min(1.5,Number(value)||1))
 practice.lab.t=t
 const range=wb$('wbLabRange');if(range&&Number(range.value)!==t)range.value=String(t)
 const valueEl=wb$('wbLabValue')
 if(valueEl)valueEl.textContent=Math.abs(t-1)<1e-6?'标准值 100%':'参数 ×'+t.toFixed(2)
 const after=practice.lab.after
 if(Math.abs(t-1)<1e-6){
  wbLabPose=null
  wbClearContract()
  wbRestoreStandardPose(practice.step)
  return
 }
 const {bv,av}=practice.lab
 const verts=bv.map((p,i)=>p.map((x,k)=>x+(av[i][k]-x)*t))
 wbLabPose={frame:after.frame,override:verts,key:after.key}
 wbClearContract()
 if(typeof show==='function')show(practice.step+1,[0,practice.step,after.frame,verts,after.selections||0])
}
function wbVerifyCurrent(){
 if(!practice)return
 const list=wb$('wbContractList'),state=wb$('wbContractState'),note=wb$('wbContractNote')
 const contract=wbContractFor(practice.step),lab=!!wbLabPose
 wbClearContract()
 if(practice.loading||!contract)return
 const targetCount=(contract.targets||[]).length,relationCount=(contract.relations||[]).length
 if(!targetCount&&!relationCount)return
 // A regular step is not eligible merely because its geometry happens to
 // resemble the chapter end. Parameter experiments are explicitly diagnostic.
 if(!lab&&(!practice.finished||practice.step!==contract.lastStep))return
 const pose=wbCurrentPose()
 if(!pose?.frame||(!lab&&(pose.frame!==contract.lastStep+1||pose.override))){
  if(state)state.textContent='章末快照未确认'
  if(note)note.textContent='当前回放不是可确认的章末求值快照；需 Blender 端校验。'
  return
 }
 const results=wbCheckContract(contract,pose)
 const failed=results.filter(r=>r.state==='bad').length,passed=results.filter(r=>r.state==='ok').length,delegated=results.filter(r=>r.state==='build').length
 if(list){
  list.replaceChildren()
  for(const item of results.filter(r=>r.state!=='build')){
   const li=document.createElement('li');li.className=lab?'build':item.state;li.textContent=lab?item.text.replace(' ✓ ',' 当前符合 ').replace(' ✗ ',' 当前偏差 '):item.text;list.appendChild(li)
  }
  const buildItems=results.filter(r=>r.state==='build')
  if(buildItems.length){
   const li=document.createElement('li');li.className='build'
   if(buildItems.length===1)li.textContent=buildItems[0].text
   else{
    const names=buildItems.slice(0,3).map(x=>x.text.split('：')[0]).join('、')
    li.textContent='另有 '+buildItems.length+' 项需 Blender 端校验：'+names+(buildItems.length>3?' 等':'')
   }
   list.appendChild(li)
  }
 }
 const parts=[]
 if(passed)parts.push(passed+(lab?' 项当前符合':' 项浏览器通过'))
 if(failed)parts.push(failed+(lab?' 项当前有偏差':' 项未达标'))
 if(delegated)parts.push(delegated+' 项需 Blender 端校验')
 if(state)state.textContent=(lab?'试调对照 · ':'')+(parts.join(' · ')||'暂无可验项')
 if(note){
  if(lab)note.textContent='参数实验不是正式验收；当前变体未经过 Blender 校验。'
  else if(!passed&&!failed)note.textContent='没有可由浏览器判定的项目，需要 Blender 端校验。'
  else note.textContent=(failed?'课程章末快照有偏差。':'课程章末快照通过前端可验项。')+
   (delegated?'其余 '+delegated+' 项需 Blender 端校验。':'')+'不代表你的 Blender 模型已验收。'
 }
}
// While the next practice step is waiting for its chunk we ignore stale
// video callbacks. Otherwise a player step change is adopted as the single
// source of truth (see wbPracticeOnStep), never silently dropping practice.
function wbGuardPlayback(f){
 return !!(practice&&practice.loading)
}
// Called by playback.present() whenever the shared step index changes.
// Adopting the new step here keeps #progress, the workbench and #practiceLab
// consistent for #jump, the chapter arrows, keyboard frame steps and aside clicks.
function wbPracticeOnStep(index){
 if(!wbRoot||wbRoot.dataset.studyMode!=='practice')return
 if(!practice||practice.loading)return
 if(!(index>=0&&index<list.length))return
 if(practice.step===index)return
 activatePracticeStep(index,{fromPlayer:true})
}
function wbApplyGhost(){
 if(!viewport)return
 const show=!!(practice&&wb$('wbGhostToggle')?.checked)
 const pose=show&&practice?wbPose(practice.step,false):null
 viewport.setGhost(pose?{frame:pose.frame,verts:pose.override,key:pose.key}:null)
}
function wbRenderRail(tokens,pos,finished){
 const rail=wb$('practiceRail')
 if(!rail)return
 rail.replaceChildren()
 tokens.forEach((tok,idx)=>{
  const li=document.createElement('li')
  const state=finished&&tok.mode==='review'?'reviewed':finished||idx<pos?'done':idx===pos?'current':'pending'
  li.className='practice-item '+state+(idx===pos&&practice.wrong?' wrong':'')
  if(state==='current')li.setAttribute('aria-current','step')
  const k=document.createElement(tok.mode==='review'?'span':'kbd')
  if(state==='current'&&tok.mode==='chars'&&practice.char>0){
   k.textContent=tok.chars.slice(0,practice.char).join('')+'…'
  }else k.textContent=tok.label
  li.appendChild(k)
  const small=document.createElement('small')
  if(state==='current'&&tok.mode==='chars')small.textContent=practice.char+' / '+tok.chars.length+' 字符'
  else small.textContent=tok.hint||(tok.mode==='manual'?'鼠标 / 菜单':'按键')
  li.appendChild(small)
  rail.appendChild(li)
 })
}
function renderPractice(){
 if(!wbEl||!practice)return
 const {tokens,pos,finished}=practice
 const info=wbInfo(practice.step),facts=wbFacts(practice.step)
 const total=list.length
 const set=(id,text)=>{const el=wb$(id);if(el)el.textContent=text}
 set('wbChapter','当前任务 · '+(info.chapter||('第 '+(info.chapterIndex+1)+' 章')))
 const recorded=info.meta.evidenceLevel==='recorded-programmatic'
 set('wbMeta',wbPad(practice.step+1)+' / '+wbPad(total)+' 步'+(recorded?' · 程序化操作':info.meta.evidenceLevel==='equivalent-derived'?' · 等效推导':''))
 set('wbTitle',info.title)
 set('wbNarration',info.narration||('本步操作：'+(info.keys||info.title)))
 set('wbResult',facts.result)
 set('practiceActionCount',recorded?'复盘实际结果':(finished?tokens.length:Math.min(pos+1,tokens.length))+' / '+tokens.length+' 个动作')
 wbRenderDelta(facts.chips)
 wbRenderRail(tokens,pos,finished)
 const prompt=wb$('practicePrompt'),feedback=wb$('practiceFeedback')
 const next=wb$('practiceNext'),manual=wb$('practiceManual'),hintBtn=wb$('practiceHint'),prev=wb$('practicePrev')
 if(prev)prev.disabled=practice.step<=0
 if(next)next.hidden=!(finished&&practice.step+1<total)
 if(hintBtn)hintBtn.textContent=practice.hint?'隐藏提示':'提示'
 if(prompt){
  if(recorded)prompt.textContent=finished?'已查看实际结果（未验证手动操作）。':'程序化操作：'+info.meta.recordedCommand+'。没有经过验证的手动操作路线，请查看实际结果。'
  else if(finished)prompt.textContent='操作完成。对照 3D 里的浅色操作前轮廓，看看新增或移动的部分。'
  else{
   const spec=tokens[pos]
   if(spec.mode==='manual'){
    prompt.textContent='这一步需要在 Blender 里用鼠标或菜单完成：“'+spec.label+'”。完成后点「完成这一项」。'
   }else{
    prompt.textContent='第 '+(pos+1)+' / '+tokens.length+' 个动作：按 “'+spec.label+'”'+
     (practice.hint&&spec.hint?'——'+spec.hint:'')+
     (spec.mode==='chars'?'（已输入 '+(practice.char?spec.chars.slice(0,practice.char).join(''):'0')+' / '+spec.chars.length+' 个字符）':'')
   }
  }
 }
 if(manual){manual.hidden=finished||!tokens[pos]||!['manual','review'].includes(tokens[pos].mode);manual.textContent=recorded?'查看结果':'完成这一项'}
 if(feedback){
  feedback.className='practice-feedback'+(practice.wrong?' bad':practice.justOk?' ok':'')
  feedback.textContent=recorded?'未验证手动操作路线':practice.wrong||(practice.justOk?'正确 ✓':'')
 }
 wbEl.classList.toggle('done',!!finished&&!recorded)
 wbDisableLab()
 const ml=wbMaterial();if(ml)ml.sync(practice.step)
 wbSyncPhase()
}
function wbResetForStep(step){
 const tokens=wbTokens(step)
 wbDisableLab()
 if(typeof viewport!=='undefined'&&viewport&&viewport.setTrial)viewport.setTrial(null)
 practice={step,tokens,pos:0,char:0,hint:false,wrong:'',justOk:false,finished:false,lab:null,loading:false}
 wbClearContract()
}
function wbSeekStepStart(step){
 const s=ir.steps[step]
 if(!s)return
 v.pause()
 const f=Math.max(0,Math.min(ir.length-1,s.start))
 v.currentTime=(f+.25)/fps
 if(typeof present==='function')present(f)
}
function activatePracticeStep(step,opts){
 if(!(step>=0&&step<list.length))return
 const fromPlayer=!!(opts&&opts.fromPlayer)
 const epoch=++wbActivationEpoch
 wbResetForStep(step)
 const start=seek=>{
  if(epoch!==wbActivationEpoch||!practice||practice.step!==step)return
  practice.loading=false
  wbClearContract()
  if(seek)wbSeekStepStart(step);else v.pause()
  wbApplyGhost()
  renderPractice()
 }
 // R7 split playback may only have chunk 0 and the final preview loaded.
 // Reuse its loader; a prior frame and the current frame are both needed
 // for a meaningful before/after comparison and parameter experiment.
 const steps=step>0?[step-1,step]:[step]
 const needs=typeof __chunkState!=='undefined'&&__chunkState&&
  steps.some(j=>!__chunkState.loaded.has(__chunkForStep(j)))
 if(!needs){start(!fromPlayer);return}
 practice.loading=true
 v.pause()
 wbDisableLab()
 if(viewport){viewport.setGhost(null);if(viewport.setTrial)viewport.setTrial(null)}
 for(const id of ['wbDelta','practiceRail','wbContractList'])wb$(id)?.replaceChildren()
 const lab=wb$('wbLab');if(lab)lab.hidden=true
 const manual=wb$('practiceManual'),next=wb$('practiceNext')
 if(manual)manual.hidden=true
 if(next)next.hidden=true
 const meta=wb$('wbMeta'),title=wb$('wbTitle'),prompt=wb$('practicePrompt')
 if(meta)meta.textContent=wbPad(step+1)+' / '+wbPad(list.length)+' 步'
 if(title)title.textContent=wbInfo(step).title
 if(prompt)prompt.textContent='正在加载当前步及操作前几何…'
 for(const id of ['wbResult','wbNarration','practiceActionCount','practiceFeedback']){const el=wb$(id);if(el)el.textContent=''}
 wbClearContract()
 Promise.all(steps.map(j=>__ensureStep(j))).then(()=>start(true)).catch(()=>{
  if(epoch!==wbActivationEpoch||!practice||practice.step!==step)return
  practice.loadFailed=true
  if(prompt)prompt.textContent='几何加载失败，请刷新页面重试，或选择其他步骤。'
  wbClearContract()
 })
}
function startPracticeStep(step){
 if(!(step>=0&&step<list.length))return
 applyPracticeModeUi('practice')
 try{localStorage.setItem(PRACTICE_STEP_KEY,String(step))}catch{}
 activatePracticeStep(step)
}
function applyPracticeModeUi(mode){
 const next=mode==='practice'?'practice':'watch'
 const changed=wbRoot.dataset.studyMode!==next
 wbRoot.dataset.studyMode=next
 wbDisableLab()
 // Step/mode changes must drop both the lab and legacy workbench trial state.
 if(changed){
  if(viewport?.setTrial)viewport.setTrial(null)
  if(typeof window!=='undefined'&&window.practiceLab&&window.practiceLab.resetTrial)window.practiceLab.resetTrial()
  if(typeof labSync==='function')labSync(i)
 }
 document.querySelectorAll('button[data-study-mode]').forEach(b=>
  b.setAttribute('aria-pressed',String(b.dataset.studyMode===next)))
 if(wbEl)wbEl.hidden=next!=='practice'
 try{localStorage.setItem(STUDY_MODE_KEY,next)}catch{}
}
function exitPractice(){
 ++wbActivationEpoch
 const step=practice?.step
 wbDisableLab()
 if(viewport?.setTrial)viewport.setTrial(null)
 applyPracticeModeUi('watch')
 practice=null;wbLabPose=null
 if(wbEl)wbEl.hidden=true
 if(viewport)viewport.setGhost(null)
 wbSyncPhase()
}
function finishPractice(){
 if(!practice||practice.loading)return
 practice.finished=true;practice.wrong='';practice.justOk=wbInfo(practice.step).meta.evidenceLevel!=='recorded-programmatic'
 wbDisableLab()
 wbClearContract()
 const s=ir.steps[practice.step]
 v.pause()
 const f=Math.max(0,Math.min(ir.length-1,s.start+s.length-1))
 v.currentTime=(f+.25)/fps
 if(typeof present==='function')present(f)
 renderPractice()
}
function advancePractice(){
 if(!practice||practice.loading||practice.finished)return
 practice.pos++;practice.char=0;practice.hint=false;practice.wrong='';practice.justOk=wbInfo(practice.step).meta.evidenceLevel!=='recorded-programmatic'
 if(practice.pos>=practice.tokens.length)finishPractice()
 else renderPractice()
}
function failPractice(reason){
 if(!practice)return
 practice.wrong=reason||'按键不对，再试一次。';practice.justOk=false;practice.char=0
 renderPractice()
}
function practiceMismatch(spec,e){
 const got=e.key===' '?'空格':e.key.length===1?e.key.toUpperCase():e.key
 if(spec.mode==='key'){
  const label=spec.label
  if(['Shift','Control','Alt','Meta'].includes(e.key))return '还要再按下一个键：组合键是 “'+label+'”。'
  if(/Shift\+/i.test(label)&&!e.shiftKey)return '这里要按住 Shift 再按 '+(label.split('+').at(-1))+'：'+(spec.hint||'这一步需要组合键')+'。'
  if(/Ctrl\+/i.test(label)&&!e.ctrlKey)return '这里要按住 Ctrl 再按 '+(label.split('+').at(-1))+'：'+(spec.hint||'这一步需要组合键')+'。'
  if(/Alt\+/i.test(label)&&!e.altKey)return '这里要按住 Alt 再按 '+(label.split('+').at(-1))+'：'+(spec.hint||'这一步需要组合键')+'。'
  if(label==='回车'&&e.key!=='Enter')return '输入完参数后，按 Enter（回车）确认。'
  return '现在应该按 “'+label+'”'+(spec.hint?'（'+spec.hint+'）':'')+'，你按的是 “'+got+'”。'
 }
 if(spec.mode==='chars'){
  const want=spec.chars[practice.char]||''
  if(/[0-9]/.test(want))return '这里在输入数字，下一位应是 “'+want+'”'+(spec.hint?'（在输入'+spec.hint+'）':'')+'，不是 “'+got+'”。'
  return '下一位应是 “'+want+'”，不是 “'+got+'”。'
 }
 return '请先完成当前动作，再继续。'
}
function practiceKey(e){
 if(wbRoot.dataset.studyMode!=='practice'||!practice||e.isComposing||e.key==='Escape'||practice.loading||practice.finished)return
 if(document.querySelector('dialog[open]'))return
 const target=e.target
 if(target&&target.closest&&target.closest('input,select,textarea,[contenteditable="true"]'))return
 const spec=practice.tokens[practice.pos]
 if(!spec||spec.mode==='review')return
 if(e.key==='Tab'&&spec.label!=='Tab')return
 if((e.ctrlKey||e.metaKey)&&!(/Ctrl/i.test(spec.label)&&!e.metaKey))return
 if(spec.mode==='manual'){
  if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopImmediatePropagation();advancePractice()}
  return
 }
 e.preventDefault();e.stopImmediatePropagation()
 if(spec.mode==='key'){
  if(spec.match(e)){practice.justOk=true;advancePractice()}else failPractice(practiceMismatch(spec,e))
  return
 }
 const want=spec.chars[practice.char]
 if(e.key===want){
  practice.char++;practice.wrong='';practice.justOk=true
  if(practice.char>=spec.chars.length)advancePractice();else renderPractice()
 }else failPractice(practiceMismatch(spec,e))
}
function initPracticeWorkbench(){
 if(!wbEl||practiceBound)return
 practiceBound=true
 wbBuildPhaseRail()
 document.addEventListener('keydown',practiceKey,true)
 document.querySelectorAll('button[data-study-mode]').forEach(button=>{
  button.onclick=()=>{
   document.activeElement?.blur?.()
   if(button.dataset.studyMode==='practice')startPracticeStep(Math.max(0,practice?practice.step:i))
   else exitPractice()
  }
 })
 const bind=(id,fn)=>{const el=wb$(id);if(el)el.onclick=()=>{document.activeElement?.blur?.();fn()}}
 bind('practicePrev',()=>{if(practice&&practice.step>0)activatePracticeStep(practice.step-1)})
 bind('practiceNext',()=>{if(practice&&practice.step+1<list.length)activatePracticeStep(practice.step+1)})
 bind('practiceHint',()=>{if(!practice||practice.finished)return;practice.hint=!practice.hint;practice.wrong='';practice.justOk=false;renderPractice()})
 bind('practiceReset',()=>{if(practice)activatePracticeStep(practice.step)})
 bind('practiceManual',()=>advancePractice())
 bind('wbVerifyChapter',()=>wbVerifyCurrent())
 bind('wbLabReset',()=>wbApplyLab(1))
 const labRange=wb$('wbLabRange')
 if(labRange)labRange.oninput=()=>wbApplyLab(labRange.value)
 bind('practiceWatch',()=>{
  if(!practice)return
  const step=practice.step
  exitPractice()
  if(typeof seekMove==='function')seekMove(step)
  if(typeof playVideo==='function')playVideo()
 })
 const ghost=wb$('wbGhostToggle')
 if(ghost)ghost.onchange=wbApplyGhost
 let saved='watch',savedStep=0
 try{saved=localStorage.getItem(STUDY_MODE_KEY)||'watch';savedStep=Number(localStorage.getItem(PRACTICE_STEP_KEY))||0}catch{}
 if(saved==='practice')startPracticeStep(Math.max(0,Math.min(list.length-1,savedStep)))
}
