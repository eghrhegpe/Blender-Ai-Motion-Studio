from cut import *
from html import escape
rows=''
for i,s in enumerate(S):
 if i in offsets:rows+=f"<h3>0{s['chapter']+1}　{escape(R[s['chapter']]['title'])}</h3>"
 rows+=f"""<button data-at="{at[i]}" data-d="{lengths[i]}"><span>{escape(s['title'])}</span><small>{s['keys'].replace("Enter","回车")}</small></button>"""
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__NAME__ · Blender 跟练</title>
<style>
*{box-sizing:border-box}body{background:#0c1419;color:#edf5f4;font:16px "Microsoft YaHei",sans-serif;margin:3vw}header{color:#79e3d1;letter-spacing:2px}h1{font-size:30px;letter-spacing:0;color:white}main{display:grid;grid-template-columns:minmax(0,1fr) 365px;gap:24px}video{width:100%;background:#121d23;border-radius:10px}aside{position:relative;max-height:78vh;overflow:auto;padding:10px 12px 26px;background:#121d23;border-radius:12px}h3{margin:18px 10px 10px;color:#79e3d1;font-size:16px}button,select{background:#1d313a;border:0;color:white;padding:12px;border-radius:6px;cursor:pointer;font:inherit}button:hover,button.active{background:#79e3d1;color:#0c1419}aside button{display:flex;width:100%;justify-content:space-between;margin:4px 0;font-size:14px;align-items:center;gap:5px}small{font-size:12px;opacity:.87}label{margin:0 12px}input{accent-color:#79e3d1}p{line-height:1.8;color:#b6cace}nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:12px}@media(max-width:1000px){main{display:block}aside{margin-top:20px}}</style>
<header>BLENDER　 /　 建模练习　__NUM__<h1>__NAME__</h1></header>
<main><section><video id="v" controls playsinline preload="metadata" poster="cover.jpg" src="lesson.mp4"></video>
<nav><button id="replay">重播本步</button><button id="nextstep">下一步</button><select id="pace" aria-label="暂停方式"><option>连续播放</option><option selected>每步暂停</option><option>逐键暂停</option></select><select id="rate" aria-label="速度"><option value=".5">0.5 ×</option><option value=".75">0.75 ×</option><option selected value="1">1 ×</option></select></nav>
<p>按空格继续或暂停。组合键同时按，负号、小数点和数字逐键输入。<br>从空场景开始，保持默认单位和原点游标。把鼠标放进 3D 视图。视频末尾的材质仅作效果预览。</p></section>
<aside>"""+rows+"""</aside></main>
<script>
const list=[...document.querySelectorAll('aside button')],a=document.querySelector('aside'),v=document.querySelector('video')
const stops="""+json.dumps(stops)+"""
const pace=document.querySelector('#pace')
let i=-1,locked=-1,cursor=0
function resetCue(){cursor=stops.findIndex(x=>x>v.currentTime+.04);if(cursor<0)cursor=stops.length}
v.addEventListener('seeked',resetCue)
pace.onchange=()=>{resetCue();pace.blur()}
document.addEventListener('keydown',e=>{
 if(e.code==='Space'&&e.target.tagName!=='SELECT'){e.preventDefault();if(!e.repeat)v.paused?v.play():v.pause()}
})
function go(j){locked=-1;v.currentTime=+list[j].dataset.at+.001;v.play()}
list.forEach((el,j)=>el.onclick=()=>go(j))
replay.onclick=()=>go(Math.max(0,i))
nextstep.onclick=()=>i+1<list.length?go(i+1):v.play()
rate.onchange=()=>v.playbackRate=+rate.value
function tick(){
if(!v.seeking){
let j=list.findLastIndex(el=>+el.dataset.at<=v.currentTime)
if(j!==i){i=j;locked=-1;list.forEach((el,k)=>el.classList.toggle('active',i===k))
if(i>=0){let b=list[i];if(b.offsetTop<a.scrollTop||b.offsetTop+b.offsetHeight>a.scrollTop+a.clientHeight)a.scrollTop=b.offsetTop-a.clientHeight*.35}}
if(i>=0){let el=list[i],x=(v.currentTime-el.dataset.at)/el.dataset.d
if(x<.85)locked=-1
if(pace.selectedIndex===2&&!v.paused&&v.currentTime>=stops[cursor]){cursor++;v.pause()}
if(pace.selectedIndex===1&&!v.paused&&locked!==i&&x>=.91&&x<1){v.pause();locked=i}}
}
requestAnimationFrame(tick)}
tick()</script></html>"""
html=html.replace('__NAME__',escape(L['title'])).replace('__NUM__',escape(L.get('number','01')))
(out/'index.html').write_text(html,encoding='utf8')
hero(1).save(out/'cover.jpg',quality=97)
for idx,s in enumerate(S):
 im=shot(at[idx]+lengths[idx]*.72)
 assert im.size==(1440,810)
subprocess.run(['node','--check'],input=html.split('<script>')[1].split('</script>')[0].encode(),check=True)
print(len(S),'steps')
