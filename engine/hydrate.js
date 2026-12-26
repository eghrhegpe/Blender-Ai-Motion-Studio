// Split viewers keep step data only in lesson.data.js; build the step navigation
// (aside timeline + moves dialog rows) from that single payload at boot.
function hydrateLessonUi(data){
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 const keysHtml=(k,hints)=>{
  const labels=(hints||[]).map(h=>String(h).trim())
  return String(k??'').split('→').map(t=>t.trim().replace(/Enter/g,'回车')).filter(Boolean)
   .map((t,i)=>'<span class="move-op"><kbd>'+esc(t)+'</kbd>'
    +(labels[i]?'<em>'+esc(labels[i])+'</em>':'')+'</span>').join('<i>→</i>')
 }
 const chapterTitle=(chapters,index)=>{
  const item=chapters[index]
  return item&&typeof item==='object'?(item.title||''):String(item??'')
 }
 const steps=data.steps,chapters=data.chapters
 const aside=document.querySelector('aside')
 if(aside){
  let out=''
  steps.forEach((step,i)=>{
   if(i===0||step.chapter!==steps[i-1].chapter)
    out+='<h2>0'+(step.chapter+1)+'　'+esc(chapterTitle(chapters,step.chapter))+'</h2>'
   const title=String(step.title??'')
   out+='<button data-at="'+esc(step.at)+'" data-d="'+esc(step.d)+'" data-keys="'
    +esc(String(step.keys??'').replace(/Enter/g,'回车'))+'" title="'+esc(title)+'">'
    +'<span class="sr-only">'+esc(title)+'</span></button>'
  })
  aside.innerHTML=out
 }
 const scroller=document.querySelector('#movesDialog .moves-scroll')
 if(scroller){
  const groups=chapters.map(()=>[])
  steps.forEach((step,index)=>{
   if(Number.isInteger(step.chapter)&&step.chapter>=0&&step.chapter<groups.length)groups[step.chapter].push([index,step])
  })
  let out=''
  groups.forEach((members,chapter)=>{
   const rows=members.map(([index,step])=>{
    const hints=(step.hints||[]).map(h=>String(h).trim())
    const title=String(step.title??'')
    const no=String(index+1).padStart(2,'0')
    return '<li class="move-item"><button type="button" class="move-row" data-step="'+index+'">'
     +'<span class="move-no">'+no+'</span>'
     +'<span class="move-copy"><strong>'+esc(title)+'</strong>'
     +'<span class="move-keys">'+(step.evidenceLevel==='recorded-programmatic'?esc('程序化操作 · '+step.recordedCommand+'（手动路线未验证）'):keysHtml(step.keys,hints))+'</span></span></button>'
     +'<button type="button" class="move-practice" data-practice="'+index+'" '
     +'aria-label="跟练第 '+(index+1)+' 步：'+esc(title)+'">练</button></li>'
   }).join('')
   out+='<details class="moves-chapter" data-chapter="'+chapter+'"'+(chapter===0?' open':'')+'>'
    +'<summary><span class="moves-chapter-name">第'+(chapter+1)+'章　'+esc(chapterTitle(chapters,chapter))+'</span>'
    +'<small>'+members.length+' 步</small></summary>'
    +'<ol class="moves-list">'+rows+'</ol></details>'
  })
  scroller.insertAdjacentHTML('beforeend',out)
  const kicker=document.getElementById('movesKicker')
  if(kicker)kicker.textContent='按键速查 · '+chapters.length+' 章 · '+steps.length+' 步'
 }
}
function hydrateViewerChrome(data){
 const header=document.querySelector('header'),main=document.querySelector('main')
 if(!header||!main||header.children.length||main.children.length)return
 const tpl=document.createElement('template')
 tpl.innerHTML=VIEWER_CHROME
 const nextHeader=tpl.content.querySelector('header'),nextMain=tpl.content.querySelector('main')
 if(nextHeader)header.replaceWith(nextHeader)
 if(nextMain)main.replaceWith(nextMain)
 const heading=document.getElementById('lessonTitle')
 if(heading)heading.textContent=String(data.title??'')
 const hint=document.getElementById('startHint')
 if(hint)hint.textContent=typeof data.start_hint==='string'&&data.start_hint.trim()?data.start_hint:'从空场景和原点游标开始'
}
hydrateViewerChrome(data)
hydrateLessonUi(data)
