// R7-C practice lab: step geometry diff, target-edge compare, parameter trial,
// chapter navigation. Purely presentational: course pieces, frames and track
// snapshots are never mutated. Trial vertices live only in a viewer override
// and are dropped on reset, step change or context loss.
;(function(){
 if(typeof geometry==='undefined'||!geometry||!Array.isArray(geometry[2]&&geometry[2].steps))return
 const ir=geometry[2]
 const pieces=geometry[0]||{},frames=geometry[1]||[]
 const meta=typeof STEP_META!=='undefined'&&Array.isArray(STEP_META)?STEP_META:[]
 const root=document.querySelector('main')
 if(!root)return
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 const data=(typeof window!=='undefined'&&window.MOTION_LESSON_DATA)||null
 const chapters=data&&Array.isArray(data.chapters)?data.chapters:[]
const stepCount=ir.steps.length
 const chapterOf=k=>{const m=meta[k]
  if(m&&Number.isInteger(m.chapter))return m.chapter
  const s=ir.steps[k];return Number.isInteger(s&&s.chapter)?s.chapter:0}
 const chapterTitle=c=>chapters[c]||('第'+(c+1)+'章')
 const groups=[]
 for(let k=0;k<stepCount;k++){const c=chapterOf(k);(groups[c]=groups[c]||[]).push(k)}

 const lab=document.createElement('section')
 lab.id='practiceLab';lab.className='lab'
 lab.setAttribute('aria-label','实践辅助面板')
 lab.innerHTML=
  '<nav class="lab-nav" aria-label="章节导航">'+
   '<div class="lab-nav-head"><span id="labCrumb" class="lab-crumb"></span>'+
   '<span class="lab-nav-actions"><button type="button" id="labPrevStep" aria-label="上一步">‹</button>'+
   '<button type="button" id="labNextStep" aria-label="下一步">›</button></span></div>'+
   '<div class="lab-progress" role="progressbar" aria-label="步骤进度" aria-valuemin="0" aria-valuemax="'+stepCount+'" aria-valuenow="0"><i id="labProgressBar"></i></div>'+
   '<div id="labChapters" class="lab-chapters"></div>'+
  '</nav>'+
  '<div class="lab-grid">'+
   '<details class="lab-card" id="labDiff" open><summary>几何差分<span class="lab-tag" id="labDiffState"></span></summary>'+
   '<div class="lab-body"><label class="lab-toggle"><input type="checkbox" id="labDiffToggle" checked> 开启前后几何对比</label>'+
   '<dl class="lab-stats" id="labDiffStats"></dl><p class="lab-note" id="labDiffNote"></p></div></details>'+
   '<details class="lab-card" id="labTarget" open><summary>目标对照<span class="lab-tag" id="labTargetState"></span></summary>'+
   '<div class="lab-body"><dl class="lab-stats" id="labTargetStats"></dl><p class="lab-note" id="labTargetNote"></p></div></details>'+
   '<details class="lab-card" id="labTrial" open><summary>参数试验<span class="lab-tag" id="labTrialState"></span></summary>'+
   '<div class="lab-body" id="labTrialBody"></div></details>'+
   '<details class="lab-card" id="labMaterial" open><summary>材质实验室<span class="lab-tag" id="labMatState"></span></summary>'+
   '<div class="lab-body" id="labMatBody"></div></details>'+
  '</div>'
 const pair=root.querySelector('.pair')
 // Keep the secondary lab below the primary watch controls (scrub/controls/aside);
 // in practice mode those are hidden so the lab follows the 3D/workbench row.
 const aside=root.querySelector('aside')
 const anchor=aside||root.querySelector('.controls')||pair
 if(anchor&&anchor.nextSibling)root.insertBefore(lab,anchor.nextSibling);else root.appendChild(lab)
 const $=id=>lab.querySelector('#'+id)
 const courseMaterials=(typeof LESSON_MATERIALS!=='undefined'&&Array.isArray(LESSON_MATERIALS))
  ?LESSON_MATERIALS:((data&&Array.isArray(data.materials))?data.materials:[])
 const materialLab=(typeof motionMatLab!=='undefined'&&motionMatLab.mount)
  ?motionMatLab.mount($('labMatBody'),{materials:courseMaterials,stepCount,stepMaterial:n=>(meta[n]&&meta[n].material)||(ir.steps[n]&&ir.steps[n].material)||null})
  :null
 const matCount=materialLab&&materialLab.materials?materialLab.materials.length:0
 $('labMatState').textContent=matCount?'可调':'无材质'
 if(!matCount){const matCard=$('labMaterial');if(matCard)matCard.hidden=true}

 // Current step is read from the shared #progress readout ("03 / 35"); empty = preview.
 function currentStep(){
  // #progress lives in <header>, outside <main> (root); query the document.
  const el=document.querySelector('#progress')
  const text=el?el.textContent.trim():''
  if(!text)return -1
  const m=text.match(/(\d+)/)
  if(!m)return -1
  const n=parseInt(m[1],10)
  return n<=0?-1:n-1
 }
 function asideButtons(){return Array.from(root.querySelectorAll('aside button'))}
 function seekStep(j){
  if(j<0||j>=stepCount)return
  const btns=asideButtons()
  if(btns[j])btns[j].click()
 }

 // ---- chapter navigation ----
 const chaptersEl=$('labChapters')
 groups.forEach((members,c)=>{
  const b=document.createElement('button')
  b.type='button';b.className='lab-chapter';b.dataset.chapter=c
  b.innerHTML='<span class="lab-chapter-name">'+esc(chapterTitle(c))+'</span><span class="lab-chapter-count">'+members.length+' 步</span>'
  b.onclick=()=>{seekStep(members[0]);b.scrollIntoView({inline:'nearest',block:'nearest'})}
  chaptersEl.appendChild(b)
 })
 $('labPrevStep').onclick=()=>seekStep(Math.max(0,currentStep()-1))
 $('labNextStep').onclick=()=>seekStep(Math.min(stepCount-1,currentStep()+1))

 // ---- geometry diff ----
 function pieceCounts(key){const p=pieces[key];return p?{v:p[0].length,e:p[1].length,f:p[2].length}:null}
 function bboxOf(key){
  const p=pieces[key];if(!p)return null
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity]
  for(const q of p[0])for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],q[k]);hi[k]=Math.max(hi[k],q[k])}
  return{lo,hi,diag:Math.hypot(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])}
 }
 function row(label,before,after,delta){
  const cls=delta>0?'up':delta<0?'down':'flat'
  return '<div class="lab-row"><dt>'+label+'</dt><dd><span class="lab-count">'+before+' → '+after+
   '</span><span class="lab-delta '+cls+'">'+(delta>0?'+':'')+delta+'</span></dd></div>'
 }
 function renderDiff(n){
  const statsEl=$('labDiffStats'),noteEl=$('labDiffNote'),stateEl=$('labDiffState'),on=$('labDiffToggle').checked
  statsEl.replaceChildren()
  if(!on){stateEl.textContent='已关闭';noteEl.textContent='对比已关闭，视口保持原样。';return}
  if(n<0){stateEl.textContent='预览';noteEl.textContent='成品预览：没有可对比的前后步骤。';return}
  const afterObj=frames[n]&&frames[n].length?frames[n].at(-1):null
  const beforeObj=n>0&&frames[n-1]&&frames[n-1].length?frames[n-1].at(-1):null
  if(!afterObj||(n>0&&!beforeObj)){
   stateEl.textContent='载入中'
   noteEl.textContent='当前步或上一步的几何分块尚未载入，预取完成后自动补齐对比。'
   return
  }
  const after=pieceCounts(afterObj[0])||{v:0,e:0,f:0},before=beforeObj?(pieceCounts(beforeObj[0])||{v:0,e:0,f:0}):{v:0,e:0,f:0}
  const dV=after.v-before.v,dE=after.e-before.e,dF=after.f-before.f
  statsEl.innerHTML=row('顶点',before.v,after.v,dV)+row('边',before.e,after.e,dE)+row('面',before.f,after.f,dF)
  const bb=afterObj?bboxOf(afterObj[0]):null,bb0=beforeObj?bboxOf(beforeObj[0]):null
  let disp=bb?'包围盒对角 '+bb.diag.toFixed(3)+' m'+(bb0?'（前 '+bb0.diag.toFixed(3)+' m）':'')+'。':''
  stateEl.textContent=(dV||dE||dF)?'有变化':'无变化'
  noteEl.textContent=n===0?'首步：从空场景建立几何。'+disp
   :(dV===0&&dE===0&&dF===0?'本步几何数量无变化（可能为视角或选择操作）。'+disp:disp)
 }
 $('labDiffToggle').addEventListener('change',()=>renderDiff(current))

 // ---- target compare ----
 function renderTarget(n){
  const statsEl=$('labTargetStats'),noteEl=$('labTargetNote'),stateEl=$('labTargetState'),card=$('labTarget')
  statsEl.replaceChildren()
  if(n<0){stateEl.textContent='预览';noteEl.textContent='成品预览：暂无操作目标。';if(card){card.open=false;card.hidden=true}return}
  const step=ir.steps[n]
  const target=step&&Array.isArray(step.focus&&step.focus.edges)?step.focus.edges:[]
  if(!target.length){stateEl.textContent='无标注';noteEl.textContent='本步未标注目标边；黄色提示由操作焦点决定。';if(card){card.open=false;card.hidden=true}return}
  if(card){card.hidden=false;card.open=true}
  stateEl.textContent='待选择'
  statsEl.innerHTML='<div class="lab-row"><dt>目标边</dt><dd><span class="lab-count">'+target.length+'</span></dd></div>'
  noteEl.textContent='本步标注 '+target.length+' 条目标边；视口黄色边线即操作目标。'
 }

 // ---- parameter trial ----
 const UNSAFE={E:'挤出',BEVEL:'倒角',FILL:'填面',APPLY:'应用变换',MIRROR:'镜像',SOLID:'实体化',SMOOTH:'平滑',
  SUB:'细分',SUBDIVIDE:'细分选边',LOOP:'环切',CUT:'切割',FACE:'选面',CIRC:'新建圆环',ADD:'新建几何体',CYL:'新建圆柱',
  PLANE:'新建平面',SEG:'新建线段',TAB:'模式切换',EXIT:'退出编辑',CLEAR:'清除选择',BOUNDARY:'边界选择',
  PRE:'预选',D:'删除几何体',ARRAY:'阵列',PS:'曲面化',SOFT:'软化',TS:'三角化',PG:'透视',
  CREASE:'折痕',VCREASE:'顶点折痕',ECREASE:'边折痕',DELETE_FACE:'删除面',BRIDGE:'桥接',MODUP:'修改器',ROUND:'倒圆'}
 const num=(x,f)=>{const v=parseFloat(x);return Number.isFinite(v)?v:f}
 function classify(step){
  const op=step&&step.operation&&step.operation.op,args=(step&&step.operation&&step.operation.args)||[]
  if(op==='G'){const axis=['X','Y','Z'].includes(args[0])?args[0]:'Z';return{kind:'move',axis,authored:num(args[1],0)}}
  if(op==='S'){const axis=['X','Y','Z','XY'].includes(args[0])?args[0]:'ALL';return{kind:'scale',axis,authored:num(args[args.length-1],1)}}
  if(op==='R'){const axis=['X','Y','Z'].includes(args[0])?args[0]:'X';return{kind:'rotate',axis,authored:num(args[1],0)}}
  return null
 }
 function activeBase(){
  const afterObj=frames[current]&&frames[current].length?frames[current].at(-1):null;if(!afterObj)return null
  const p=pieces[afterObj[0]];if(!p)return null
  return{base:p[0].map(q=>[...q])}
 }
 function transformVerts(spec,value,base){
  const out=base.map(q=>[...q])
  let cx=0,cy=0,cz=0
  for(const q of out){cx+=q[0];cy+=q[1];cz+=q[2]}
  cx/=out.length;cy/=out.length;cz/=out.length
  // base is the authored end-of-step geometry: apply only the delta from the
  // lesson value, so slider==authored is the authored result (and 0 override).
  if(spec.kind==='move'){
   const delta=value-spec.authored
   const d=spec.axis==='X'?[delta,0,0]:spec.axis==='Y'?[0,delta,0]:[0,0,delta]
   for(const q of out){q[0]+=d[0];q[1]+=d[1];q[2]+=d[2]}
  }else if(spec.kind==='scale'){
   const delta=Math.abs(spec.authored)>1e-12?value/spec.authored:value
   const ax=spec.axis
   const fx=(ax==='ALL'||ax==='X'||ax==='XY')?delta:1
   const fy=(ax==='ALL'||ax==='Y'||ax==='XY')?delta:1
   const fz=(ax==='ALL'||ax==='Z')?delta:1
   for(const q of out){
    q[0]=cx+(q[0]-cx)*fx;q[1]=cy+(q[1]-cy)*fy;q[2]=cz+(q[2]-cz)*fz
   }
  }else{
   value=value-spec.authored
   const a=value*Math.PI/180,cos=Math.cos(a),sin=Math.sin(a)
   for(const q of out){
    const x=q[0]-cx,y=q[1]-cy,z=q[2]-cz;let nx,ny,nz
    if(spec.axis==='X'){ny=y*cos-z*sin;nz=y*sin+z*cos;nx=x}else if(spec.axis==='Y'){nx=x*cos+z*sin;nz=-x*sin+z*cos;ny=y}
    else{nx=x*cos-y*sin;ny=x*sin+y*cos;nz=z}
    q[0]=cx+nx;q[1]=cy+ny;q[2]=cz+nz
   }
  }
  return out
 }
 function renderTrial(n){
  const body=$('labTrialBody'),stateEl=$('labTrialState')
  body.replaceChildren();clearTrial()
  if(n<0){stateEl.textContent='预览';body.innerHTML='<p class="lab-note">成品预览：选择一步后可试算变换参数。</p>';return}
  const step=ir.steps[n],spec=classify(step),op=step&&step.operation&&step.operation.op||'?'
  if(!spec){
   stateEl.textContent='只读'
   const why=UNSAFE[op]||'拓扑/结构变更'
   body.innerHTML='<p class="lab-note"><strong>'+esc(op)+'</strong>（'+esc(why)+'）为结构/拓扑变更，参数试验只读。</p>'
   return
  }
  const base=activeBase()
  if(!base){stateEl.textContent='不可用';body.innerHTML='<p class="lab-note">当前步骤没有可试算的活动网格。</p>';return}
  stateEl.textContent='可试算'
  const cfg=spec.kind==='move'
   ?{min:-2,max:2,step:.01,unit:' m',label:'沿 '+spec.axis+' 移动'}
   :spec.kind==='scale'
   ?{min:.1,max:2,step:.01,unit:'×',label:'缩放（'+(spec.axis==='ALL'?'等比':spec.axis)+'）'}
   :{min:-180,max:180,step:1,unit:'°',label:'绕 '+spec.axis+' 旋转'}
  body.innerHTML=
   '<div class="lab-trial-head"><span class="lab-trial-label">'+esc(cfg.label)+'</span>'+
   '<span class="lab-trial-authored">教案值 '+(spec.authored)+cfg.unit+'</span></div>'+
   '<div class="lab-trial-row"><input type="range" id="labTrialRange" min="'+cfg.min+'" max="'+cfg.max+'" step="'+cfg.step+'" value="'+spec.authored+'" aria-label="'+esc(cfg.label)+'">'+
   '<input type="number" id="labTrialNum" min="'+cfg.min+'" max="'+cfg.max+'" step="'+cfg.step+'" value="'+spec.authored+'" aria-label="'+esc(cfg.label)+' 数值"></div>'+
   '<div class="lab-trial-actions"><button type="button" id="labTrialReset">重置为教案值</button><span class="lab-trial-hint">试验只作用于临时预览，不改动课程几何。</span></div>'
  const rangeEl=$('labTrialRange'),numEl=$('labTrialNum')
  function apply(value){
   if(typeof viewport==='undefined'||!viewport||!viewport.setTrial)return
   if(Math.abs(value-spec.authored)<1e-9){viewport.setTrial(null);return}
   viewport.setTrial(transformVerts(spec,value,base.base))
  }
  rangeEl.addEventListener('input',()=>{numEl.value=rangeEl.value;apply(parseFloat(rangeEl.value))})
  numEl.addEventListener('input',()=>{if(Number.isFinite(parseFloat(numEl.value)))rangeEl.value=numEl.value;apply(parseFloat(numEl.value))})
  $('labTrialReset').onclick=()=>{
   rangeEl.value=spec.authored;numEl.value=spec.authored
   if(typeof viewport!=='undefined'&&viewport&&viewport.setTrial)viewport.setTrial(null)
  }
 }
 function clearTrial(){
  if(typeof viewport!=='undefined'&&viewport&&viewport.setTrial)viewport.setTrial(null)
  const range=$('labTrialRange'),num=$('labTrialNum')
  const step=ir.steps[current],spec=step?classify(step):null
  if(spec&&Number.isFinite(spec.authored)){
   if(range)range.value=String(spec.authored)
   if(num)num.value=String(spec.authored)
  }
 }

 // ---- sync lifecycle ----
 let current=-1
 function updateNav(){
  const crumb=$('labCrumb'),bar=$('labProgressBar'),prev=$('labPrevStep'),next=$('labNextStep')
  if(current<0){crumb.textContent='成品预览';bar.style.width='0%';bar.parentElement.setAttribute('aria-valuenow','0')}
  else{
   const c=chapterOf(current)
   crumb.textContent='第 '+(c+1)+' 章 · '+chapterTitle(c)+'　第 '+(current+1)+'/'+stepCount+' 步'
   bar.style.width=Math.round((current+1)/stepCount*100)+'%'
   bar.parentElement.setAttribute('aria-valuenow',String(current+1))
  }
  prev.disabled=current<=0;next.disabled=current>=stepCount-1
  Array.from(chaptersEl.children).forEach((b,k)=>{
   const active=current>=0&&chapterOf(current)===k
   b.classList.toggle('active',active)
   if(active)b.setAttribute('aria-current','chapter');else b.removeAttribute('aria-current')
  })
 }
 function labSync(n){
  current=Number.isInteger(n)?n:-1
  updateNav();renderDiff(current);renderTarget(current);renderTrial(current)
  if(materialLab)materialLab.sync(current)
 }
 if(typeof window!=='undefined')window.practiceLab={sync:labSync,seek:seekStep,resetTrial:clearTrial,stepCount,ir}
 globalThis.labSync=labSync
 document.addEventListener('lesson-chunk-loaded',()=>{if(current>=0)renderDiff(current)})
 // playback.present() calls labSync on every step change; this seed only covers
 // the initial frame, which is rendered before lab.js is evaluated.
 labSync(currentStep())
})()
