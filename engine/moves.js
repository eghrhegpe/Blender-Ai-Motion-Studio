// Move list ("出招表"): a read-only lookup over the control-table keys/hints already in the player.
// Opening or jumping from the list never changes the pause state or the selected playback pace.
const movesDialog=$('movesDialog'),movesToggle=$('movesToggle'),movesClose=$('movesClose')
const moveRows=movesDialog?[...movesDialog.querySelectorAll('.move-row')]:[]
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
 movesDialog.addEventListener('click',e=>{
  if(e.target===movesDialog){movesDialog.close();return}
  const row=e.target.closest?.('.move-row')
  if(!row)return
  seekMove(Number(row.dataset.step))
  movesDialog.close()
  movesToggle.blur()
 })
}
