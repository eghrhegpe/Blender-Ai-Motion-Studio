// Live operator HUD: mirrors the baked lesson panel (title + key rows) from the
// shared timeline cues, so the HTML UI gets the same press/echo animation as video.
let hudLastSignature=''
function hudEsc(value){
 return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
}
function hudNorm(value){
 return String(value??'').replace(/\s+/g,'').replace(/^滚轮至/,'')
  .replace(/Enter/g,'回车').replace(/单击(?:顶点|边|面)/g,'左键')
}
function hudTokens(source){
 const raw=String((source&&source.keys)??'').split('→').map(t=>t.trim()).filter(Boolean)
 const hints=(source&&Array.isArray(source.hints))?source.hints:[].map(h=>String(h??'').trim())
 const labels=raw.map(token=>{
  if(/^\d+段$/.test(token))return '滚轮至 '+token.slice(0,-1)+' 段'
  return token.replace(/Enter/g,'回车').replace(/单击(?:顶点|边|面)/g,'左键')
 })
 return {raw,hints,labels}
}
function hudCueRow(raw,cueText,cueIndex){
 const target=hudNorm(cueText)
 if(target){
  const exact=raw.findIndex(token=>hudNorm(token)===target)
  if(exact>=0)return exact
  const prefix=raw.findIndex(token=>hudNorm(token).startsWith(target)||target.startsWith(hudNorm(token)))
  if(prefix>=0)return prefix
 }
 return Math.min(Math.max(0,cueIndex),Math.max(0,raw.length-1))
}
function updateKeyHud(index,timelineStep,cue,frame,ending){
 const box=document.getElementById('keyHud')
 if(!box)return
 const meta=(typeof STEP_META!=='undefined'&&Array.isArray(STEP_META)&&STEP_META[index])||null
 const button=list[index]
 const source=meta||{title:button?button.textContent:'',keys:button?button.dataset.keys||'':'',hints:[]}
 const cueIndex=timelineStep&&timelineStep.cues?lastAtMost(timelineStep.cues,frame-timelineStep.start,c=>c[0]):-1
 const cueText=cue?String(cue[1]??''):''
 const tokens=hudTokens(source)
 const lessonTitle=(document.getElementById('lessonTitle')?.textContent||'').trim()
 const chapter=typeof source.chapter==='number'?String((typeof CHAPTERS!=='undefined'&&CHAPTERS[source.chapter])||window.MOTION_LESSON_DATA?.chapters?.[source.chapter]||''):String(source.chapter??'').trim()
 const crumb=[lessonTitle,chapter].filter(Boolean).join(' / ')
 const signature=[index,cueIndex,cueText,ending?'1':'0',source.title,source.keys,tokens.hints.join('\u001f'),crumb].join('\u001e')
 if(signature===hudLastSignature)return
 hudLastSignature=signature
 const metaEl=document.getElementById('keyHudMeta')
 const chapterEl=document.getElementById('keyHudChapter')
 const titleEl=document.getElementById('keyHudTitle')
 const rowsEl=document.getElementById('keyHudRows')
 if(!titleEl||!rowsEl)return
 if(index<0||!button){
  box.style.setProperty('--hud-progress','0%')
  if(metaEl)metaEl.textContent='00 / '+String(list.length).padStart(2,'0')
  if(chapterEl)chapterEl.textContent=lessonTitle
  titleEl.textContent='等待开始'
  rowsEl.innerHTML='<li class="hud-idle">从空场景开始后显示当前步骤按键</li>'
  box.setAttribute('aria-label','尚未开始，从空场景开始播放后显示当前步骤按键')
  return
 }
 box.style.setProperty('--hud-progress',Math.round((index+1)/Math.max(1,list.length)*100)+'%')
 if(metaEl)metaEl.textContent=String(index+1).padStart(2,'0')+' / '+String(list.length).padStart(2,'0')+(source.evidenceLevel==='equivalent-derived'?' · 等效推导':'')
 if(chapterEl)chapterEl.textContent=crumb
 const title=String(source.title??'')
 titleEl.textContent=title
 if(source.evidenceLevel==='recorded-programmatic'){
  rowsEl.innerHTML='<li class="hud-idle">程序化操作 · '+hudEsc(source.recordedCommand)+'（手动路线未验证）</li>'
  box.setAttribute('aria-label','第 '+(index+1)+' 步 '+title+'，程序化操作，手动路线未验证')
  return
 }
 let active=-1
 const isEnterStep=tokens.raw.length>0&&/^(Enter|回车)$/.test(tokens.raw[tokens.raw.length-1])
 if(ending)active=tokens.raw.length
 else if(cue&&tokens.raw.length)active=hudCueRow(tokens.raw,cueText,cueIndex)
 const rows=tokens.raw.map((token,j)=>{
  const isActive=active<tokens.raw.length&&j===active
  const past=j<active
  const next=!past&&!isActive
  let label=tokens.labels[j]
  let hint=tokens.hints[j]||''
  if(isActive&&isEnterStep&&j===tokens.raw.length-2){
   const typed=cueText==='Enter'?'回车':cueText
   if(typed)label=typed
   if(hudNorm(typed)!==hudNorm(token))hint='目标 '+token
  }
  const confirm=isActive&&isEnterStep&&j===tokens.raw.length-1
  const cls='hud-row'+(past?' past':'')+(isActive?' active':'')+(next?' next':'')+(confirm?' confirm':'')
  return '<li class="'+cls+'">'
   +'<span class="hud-check" aria-hidden="true"></span>'
   +'<span class="hud-cap">'+hudEsc(label)+'</span>'
   +'<span class="hud-label">'+hudEsc(hint)+'</span></li>'
 }).join('')
 rowsEl.innerHTML=rows||'<li class="hud-idle">本步无按键提示</li>'
 const activeLabel=active>=0&&active<tokens.raw.length?tokens.labels[active]:''
 box.setAttribute('aria-label','第 '+(index+1)+' 步 '+title+
  (activeLabel?'：当前按键 '+tokens.labels[active]+' '+ (tokens.hints[active]||''):'')+
  (ending?'，本步完成':''))
}