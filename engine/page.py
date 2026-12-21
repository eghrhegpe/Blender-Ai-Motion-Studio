from cut import *
from html import escape
rows=''
for i,s in enumerate(S):
 if i in offsets:rows+=f"<h3>0{s['chapter']+1}　{escape(R[s['chapter']]['title'])}</h3>"
 rows+=f"""<button data-at="{at[i]}" data-d="{lengths[i]}"><span>{escape(s['title'])}</span><small>{s['keys'].replace("Enter","回车")}</small></button>"""
# Snapshot keys already include the transform step. Bake world coordinates once.
wire=json.loads((out/'wire.json').read_text(encoding='utf8'))
pieces={}
frames=[]
for n,objects in enumerate(snaps[1:]):
 frame=[]
 for k,loc,rot,scale,name in objects:
  frame.append([k,name])
  if k not in pieces:
   verts,edges,tris=wire[k]
   world=(np.array(verts)*scale)@matrix(rot).T+loc
   rec=overlay.topo[n] if k==objects[-1][0] else None
   pieces[k]=[world.round(7).tolist(),edges,tris,rec['sel'] if rec else [[],[],[]]]
 frames.append(frame)
payload=json.dumps([pieces,frames],separators=(',',':')).replace('<',r'\u003c')
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__NAME__ · Blender 跟练</title>
<style>"""+Path(__file__).with_name('viewer.css').read_text(encoding='utf8')+"""</style>
<header><b>MOTION STUDIO　 /　 BLENDER</b><h1>__NAME__</h1><select id="jump" aria-label="跳转步骤"></select><span id="progress"></span></header>
<main><div class="pair">
<section><div class="bar"><strong>操作演示</strong><span id="clock"></span></div>
<video id="v" controls playsinline preload="metadata" poster="cover.jpg" src="lesson.mp4"></video></section>
<section><div class="bar"><strong id="stateLabel">成品预览</strong>
<button id="isolate" aria-pressed="false">单独看</button><button id="wire" aria-pressed="false">线框</button><button id="home">复位</button></div>
<div class="stage"><canvas id="model" aria-label="三维模型，拖动旋转，滚轮缩放"></canvas>
<span id="object"></span><span id="help">拖动旋转 · 滚轮缩放 · 右键平移</span></div></section></div>
<input type="range" id="scrub" min="0" step=".001" value="0" aria-label="共享时间轴">
<div class="controls"><button id="prev">上一步</button><button id="replay">重播本步</button><button id="nextstep">下一步</button><select id="pace" aria-label="暂停方式"><option>连续播放</option><option selected>每步暂停</option><option>逐键暂停</option></select><select id="rate" aria-label="速度"><option value=".5">0.5 ×</option><option value=".75">0.75 ×</option><option selected value="1">1 ×</option></select>
<strong id="current"></strong><code id="keys"></code></div>
<aside>"""+rows+"""</aside>
<footer>空格播放或暂停　·　从空场景和原点游标开始　·　右侧显示每步完成后的网格，橙色为编辑选区　·　视频为操作模拟，片尾材质仅供预览</footer></main>
<script>
const geometry="""+payload+"""
"""+Path(__file__).with_name('viewer.js').read_text(encoding='utf8')+"""
const list=[...document.querySelectorAll('aside button')],a=document.querySelector('aside'),v=document.querySelector('video')
const stops="""+json.dumps(stops)+"""
const pace=document.querySelector('#pace')
let i=-1,locked=-1,cursor=0
function resetCue(){cursor=stops.findIndex(x=>x>v.currentTime+.04);if(cursor<0)cursor=stops.length}
v.addEventListener('seeked',resetCue)
pace.onchange=()=>{resetCue();pace.blur()}
document.addEventListener('keydown',e=>{
 if(e.code==='Space'&&!['SELECT','VIDEO'].includes(e.target.tagName)){e.preventDefault();if(!e.repeat)v.paused?v.play():v.pause()}
})
function playVideo(){v.play().catch(e=>{if(e.name!=='AbortError')throw e})}
function go(j){locked=-1;v.currentTime=+list[j].dataset.at+.001;playVideo()}
list.forEach((el,j)=>el.onclick=()=>go(j))
replay.onclick=()=>go(Math.max(0,i))
nextstep.onclick=()=>i+1<list.length?go(i+1):v.play()
rate.onchange=()=>v.playbackRate=+rate.value
const $=id=>document.getElementById(id)
$('prev').onclick=()=>go(Math.max(0,i-1))
const jumpMenu=$('jump')
jumpMenu.add(new Option('步骤目录',-1))
list.forEach((b,k)=>jumpMenu.add(new Option(String(k+1).padStart(2,'0')+'　'+b.firstChild.textContent,k)))
jumpMenu.onchange=()=>{if(+jumpMenu.value<0){v.pause();v.currentTime=0}else go(+jumpMenu.value);jumpMenu.blur()}
a.onwheel=e=>{if(Math.abs(e.deltaY)>Math.abs(e.deltaX)){e.preventDefault();a.scrollLeft+=e.deltaY}}
const slider=$('scrub')
slider.max="""+str(total)+"""
slider.oninput=()=>{v.pause();v.currentTime=+slider.value}
function stamp(t){return Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')}
function tick(){
if(!v.seeking){
 slider.value=v.currentTime
 $('clock').textContent=stamp(v.currentTime)+' / '+stamp(+slider.max)
 const index=list.findLastIndex(el=>+el.dataset.at<=v.currentTime)
 const mode=index<0?'成品预览':v.currentTime>= +list.at(-1).dataset.at + +list.at(-1).dataset.d?'建模完成':'本步结果'
 if(index!==i || $('stateLabel').textContent!==mode || !initialized){
   $('stateLabel').textContent=mode
   $('progress').textContent=String(index+1).padStart(2,'0')+' / '+list.length
   $('current').textContent=index<0?'从空场景开始':list[index].firstChild.textContent
   $('keys').textContent=index<0?'':list[index].lastChild.textContent
   jumpMenu.value=index
   show(index)
 }
let j=index
if(j!==i){i=j;locked=-1;list.forEach((el,k)=>el.classList.toggle('active',i===k))
if(i>=0){let b=list[i];a.scrollLeft=b.offsetLeft-a.clientWidth*.33}}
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
