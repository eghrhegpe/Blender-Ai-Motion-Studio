// Move list ("出招表") + keyboard practice ("练"): lookup never changes pause state or pace,
// while practice masks the answer and checks real key presses against the control-table keys.
const movesDialog=$('movesDialog'),movesToggle=$('movesToggle'),movesClose=$('movesClose')
const moveRows=movesDialog?[...movesDialog.querySelectorAll('.move-row')]:[]
const practiceButtons=movesDialog?[...movesDialog.querySelectorAll('.move-practice')]:[]
const practicePanel=$('movePractice')
let drill=null
function syncMoves(){
 const current=i
 moveRows.forEach((row,k)=>{
  const active=k===current
  row.classList.toggle('active',active)
  if(active)row.setAttribute('aria-current','step');else row.removeAttribute('aria-current')
 })
}
function seekMove(j){
 if(!(j in list))return
 const wasPaused=v.paused
 locked=-1
 v.currentTime=+list[j].dataset.at+.001
 if(!wasPaused)playVideo()
}
function revealMove(row){
 if(!row)return
 const chapter=row.closest('details')
 if(chapter)chapter.open=true
 const scroller=movesDialog.querySelector('.moves-scroll')
 if(!scroller)return
 requestAnimationFrame(()=>{
  const r=row.getBoundingClientRect(),b=scroller.getBoundingClientRect()
  scroller.scrollTop+=r.top-b.top-(b.height-r.height)/2
 })
}
function drillSpec(text){
 const t=text.trim()
 if(t==='回车')return {label:t,mode:'key',match:e=>e.key==='Enter'}
 if(t==='Tab')return {label:t,mode:'key',match:e=>e.key==='Tab'}
 if(/^F([1-9]|1[0-2])$/.test(t))return {label:t,mode:'key',match:e=>e.key===t}
 const parts=t.split('+')
 const mods=['Ctrl','Control','Shift','Alt']
 if(parts.length>1&&parts.every(p=>mods.includes(p)||/^[A-Za-z0-9]$/.test(p))){
  const base=parts.filter(p=>!mods.includes(p))
  if(base.length===1){
   const key=base[0].toLowerCase()
   const needCtrl=parts.includes('Ctrl')||parts.includes('Control')
   const needShift=parts.includes('Shift')
   const needAlt=parts.includes('Alt')
   return {label:t,mode:'key',match:e=>e.ctrlKey===needCtrl&&e.shiftKey===needShift&&
    e.altKey===needAlt&&!e.metaKey&&e.key.toLowerCase()===key}
  }
 }
 if(/^[A-Za-z]$/.test(t))return {
  label:t,mode:'key',
  match:e=>!e.ctrlKey&&!e.altKey&&!e.metaKey&&e.key.toLowerCase()===t.toLowerCase()
 }
 if(/^-?\d+(\.\d+)?$/.test(t))return {label:t,mode:'chars',chars:[...t]}
 return {label:t,mode:'manual'}
}
function drillTokens(step){
 const row=moveRows[step]
 if(!row)return []
 return [...row.querySelectorAll('.move-keys kbd')].map(k=>({...drillSpec(k.textContent),done:false}))
}
function stopDrill(){
 drill=null
 if(!practicePanel)return
 movesDialog.classList.remove('drilling')
 practicePanel.hidden=true
 $('practiceRail').replaceChildren()
 $('practiceNext').hidden=true
 $('practiceManual').hidden=true
}
function exitDrill(){
 const step=drill?drill.step:i
 stopDrill()
 const row=moveRows[Math.max(step,0)]
 revealMove(row)
 if(row)row.focus()
}
function renderDrill(){
 if(!drill||!practicePanel)return
 const {tokens,pos,finished}=drill
 const rail=$('practiceRail')
 rail.replaceChildren()
 tokens.forEach((tok,idx)=>{
  const li=document.createElement('li')
  const state=finished||idx<pos?'done':idx===pos?'current':'pending'
  li.className='practice-item '+state+(idx===pos&&drill.wrong?' wrong':'')
  if(state==='done'){
   const k=document.createElement('kbd');k.textContent=tok.label;li.appendChild(k)
  }else if(state==='current'){
   li.setAttribute('aria-current','step')
   const slot=document.createElement('span');slot.className='practice-slot'
   if(tok.mode==='manual'||drill.hint){
    const k=document.createElement('kbd');k.textContent=tok.label;li.appendChild(k)
   }else{
    slot.textContent='第 '+(pos+1)+' 项';li.appendChild(slot)
    if(tok.mode==='chars'){
     const small=document.createElement('small');small.textContent=drill.char+' / '+tok.chars.length+' 字符';li.appendChild(small)
    }
   }
  }else{
   const slot=document.createElement('span');slot.className='practice-slot';slot.textContent='·';li.appendChild(slot)
  }
  rail.appendChild(li)
 })
 const prompt=$('practicePrompt'),feedback=$('practiceFeedback')
 $('practiceNext').hidden=!(finished&&drill.step+1<list.length)
 $('practiceHint').textContent=drill.hint?'隐藏提示':'提示'
 if(finished){
  prompt.textContent='这一招已完成。可以看视频对照，或继续下一招。'
  feedback.textContent='完成 ✓';feedback.className='practice-feedback ok'
  $('practiceManual').hidden=true
  return
 }
 const spec=tokens[pos]
 if(spec.mode==='manual'){
  prompt.textContent='这一步需要鼠标或菜单操作：'+spec.label+'。完成后点「完成这一项」。'
  $('practiceManual').hidden=false
 }else{
  prompt.textContent=drill.hint?'提示：按 “'+spec.label+'”':
   (spec.mode==='chars'?'请依次输入 '+spec.chars.length+' 个字符。':'请在键盘上完成第 '+(pos+1)+' 项。')
  $('practiceManual').hidden=true
 }
 feedback.className='practice-feedback'+(drill.wrong?' bad':drill.justOk?' ok':'')
 feedback.textContent=drill.wrong?'按键不对，再试一次。':drill.justOk?'正确 ✓':''
}
function practiceStart(step){
 if(!movesDialog||!practicePanel)return
 const tokens=drillTokens(step)
 if(!tokens.length)return
 const row=moveRows[step]
 drill={step,tokens,pos:0,char:0,hint:false,wrong:false,justOk:false,finished:false}
 movesDialog.classList.add('drilling')
 practicePanel.hidden=false
 $('practiceKicker').textContent='跟练 · 第 '+(step+1)+' 步 / 共 '+list.length+' 步'
 $('practiceTitle').textContent=list[step]?.firstChild?.textContent||''
 const clue=row?([...row.querySelectorAll('.move-op em')].map(e=>e.textContent).join(' → ')
  ||row.querySelector('.move-hints')?.textContent||''):''
 $('practiceClue').textContent=clue?'操作提示：'+clue:'回忆这一步的操作顺序，在键盘上依次还原。'
 renderDrill()
 $('practiceExit').focus()
}
function advanceDrill(){
 if(!drill||drill.finished)return
 drill.pos++
 drill.char=0;drill.hint=false;drill.wrong=false;drill.justOk=true
 if(drill.pos>=drill.tokens.length)drill.finished=true
 renderDrill()
}
function failDrill(){
 if(!drill)return
 drill.char=0;drill.wrong=true;drill.justOk=false
 renderDrill()
}
function drillKey(e){
 if(!drill||!movesDialog.open||e.isComposing||e.key==='Escape'||drill.finished)return
 e.preventDefault();e.stopImmediatePropagation()
 const spec=drill.tokens[drill.pos]
 if(!spec)return
 if(spec.mode==='manual'){
  if(e.key==='Enter'||e.key===' ')advanceDrill()
  return
 }
 if(spec.mode==='key'){
  if(spec.match(e))advanceDrill();else failDrill()
  return
 }
 const want=spec.chars[drill.char]
 if(e.key===want){
  drill.char++;drill.wrong=false;drill.justOk=true
  if(drill.char>=spec.chars.length)advanceDrill()
  else renderDrill()
 }else failDrill()
}
function practiceReset(){
 if(!drill)return
 drill.tokens.forEach(t=>{t.done=false})
 Object.assign(drill,{pos:0,char:0,hint:false,wrong:false,justOk:false,finished:false})
 renderDrill()
}
function openMoves(){
 if(!movesDialog||movesDialog.open)return
 if(typeof toggleSettings==='function'&&!$('playerSettings').hidden)toggleSettings(false)
 if(typeof movesDialog.showModal==='function')movesDialog.showModal()
 else movesDialog.setAttribute('open','')
 syncMoves()
 revealMove(moveRows[Math.max(i,0)])
}
if(movesDialog){
 movesToggle.onclick=()=>{openMoves();movesToggle.blur()}
 movesClose.onclick=()=>{movesDialog.close();movesToggle.focus()}
 movesDialog.addEventListener('close',stopDrill)
 movesDialog.addEventListener('cancel',e=>{if(drill){e.preventDefault();exitDrill()}})
 document.addEventListener('keydown',drillKey,true)
 practiceButtons.forEach(b=>b.onclick=e=>{
  e.stopPropagation()
  practiceStart(Number(b.dataset.practice))
 })
 $('practiceExit').onclick=exitDrill
 $('practiceHint').onclick=()=>{if(!drill||drill.finished)return;drill.hint=!drill.hint;drill.wrong=false;renderDrill()}
 $('practiceReset').onclick=practiceReset
 $('practiceManual').onclick=advanceDrill
 $('practiceNext').onclick=()=>{if(drill&&drill.step+1<list.length)practiceStart(drill.step+1)}
 $('practiceWatch').onclick=()=>{
  if(!drill)return
  const j=drill.step
  movesDialog.close()
  seekMove(j)
 }
 movesDialog.addEventListener('click',e=>{
  if(e.target===movesDialog){movesDialog.close();return}
  const row=e.target.closest?.('.move-row')
  if(!row)return
  seekMove(Number(row.dataset.step))
  movesDialog.close()
  movesToggle.blur()
 })
}
