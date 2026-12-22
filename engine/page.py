from cut import *
import sys
import os
import perf
import theme
from web_track import compile_track
from html import escape
from geometry_pool import choose_geometry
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
   pieces[k]=[world.round(7).tolist(),edges,tris]
 frames.append(frame)
from focus import guide_steps, plan_camera
ir=compile_track(pieces,frames)
guide_steps(ir["steps"],overlay.topo,pieces,frames)
plan_camera(ir,pieces,frames)
(out/'lesson.ir.json').write_text(json.dumps(ir),encoding='utf8')
# Compact step metadata for share derivatives (engine/share.py); keeps them free of GL/Blender imports.
meta=dict(title=L['title'],number=L.get('number','01'),subtitle=L.get('subtitle',''),closing=L.get('closing',''),
          summary=L.get('summary',''),color=L['color'],fps=FPS,chapters=[r['title'] for r in R],theme=THEME,
          steps=[dict(index=i,chapter=st['chapter'],title=st['title'],op=st['op'],keys=st['keys'],hints=st['hints'],
                      start=ir['steps'][i]['start'],length=ir['steps'][i]['length'],
                      cues=[[c.frame,c.row,c.text] for c in events[i]]) for i,st in enumerate(S)])
(out/'lesson.meta.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
geometry_data,geometry_binding=choose_geometry(pieces,frames,ir)
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>"""+escape(L['title'])+""" · Blender 跟练</title>
<style>"""+theme.css_text(THEME)+"""</style><style>"""+Path(__file__).with_name('viewer.css').read_text(encoding='utf8')+"""</style>
<header><b>MOTION STUDIO　 /　 BLENDER</b><h1>"""+escape(L['title'])+"""</h1><button id="settingsToggle" class="settings-toggle" aria-expanded="false" aria-controls="playerSettings">播放设置</button><select id="jump" aria-label="跳转步骤"></select><span id="progress"></span></header>
<main><div class="pair">
<section><div class="bar"><strong>操作演示</strong><span id="clock"></span></div>
<div class="demo"><video id="v" controls playsinline preload="metadata" poster="cover.jpg" src="lesson.mp4"></video><div id="coach" hidden>
<small id="phase"></small><h2 id="challenge"></h2><div id="prompt"></div>
<div id="meter"></div><span id="score"></span></div></div></section>
<section><div class="bar"><strong id="stateLabel">成品预览</strong>
<button id="focusMode" aria-pressed="true">自动聚焦</button><button id="before">操作前</button><button id="after">操作后</button><button id="isolate" aria-pressed="false">单独看</button><button id="wire" aria-pressed="false">线框</button><button id="home">复位</button></div>
<div class="stage"><canvas id="model" aria-label="三维模型，拖动旋转，滚轮缩放"></canvas>
<span id="object"></span><span id="help" role="status">拖动旋转 · 滚轮缩放 · 双击复位</span></div></section></div>
<input type="range" id="scrub" min="0" step=".001" value="0" aria-label="共享时间轴">
<div class="controls"><button id="backFrame" title="上一帧（←）">−1 帧</button><button id="forwardFrame" title="下一帧（→）">+1 帧</button><button id="prev">上一步</button><button id="replay">重播本步</button><button id="nextstep">下一步</button><select id="pace" aria-label="暂停方式"><option>连续播放</option><option>每步暂停</option><option>逐键暂停</option><option selected>选边练习</option></select><button id="practiceJump">下一处练习</button><select id="rate" aria-label="速度"><option value=".5">0.5 ×</option><option value=".75">0.75 ×</option><option selected value="1">1 ×</option><option value="1.25">1.25 ×</option></select>
<strong id="current"></strong><code id="keys"></code></div>
<div id="playerSettings" class="settings" role="dialog" aria-label="播放器设置" hidden>
 <div class="settings-head"><strong>播放设置</strong><button type="button" id="settingsClose" aria-label="关闭设置">关闭</button></div>
 <fieldset><legend>显示字号</legend><div class="seg" role="radiogroup" aria-label="显示字号">
  <button type="button" data-ui-size="small" aria-pressed="false">小</button><button type="button" data-ui-size="standard" aria-pressed="true">标准</button><button type="button" data-ui-size="large" aria-pressed="false">大</button>
 </div></fieldset>
 <label><input type="checkbox" id="optHints" checked> 显示操作提示</label>
 <label><input type="checkbox" id="optKeyHud" checked> 显示快捷键列表</label>
 <label><input type="checkbox" id="optContrast"> 高对比模式</label>
 <label><input type="checkbox" id="optLoop"> 单步循环</label>
 <label>播放速度 <select id="settingsRate" aria-label="设置面板速度"><option value=".5">0.5 ×</option><option value=".75">0.75 ×</option><option selected value="1">1 ×</option><option value="1.25">1.25 ×</option></select></label>
 <p class="settings-note">设置只保存在本机浏览器，不会修改已发布的课程视频。</p>
</div>
<aside>"""+rows+"""</aside>
<footer>空格播放或暂停　·　从空场景和原点游标开始　·　左右方向键逐帧查看，黄色提示目标边，橙色为当前选区　·　视频为操作模拟，片尾材质仅供预览</footer></main>
"""+geometry_data+"""<script>
let exercise=null
"""+geometry_binding+"""
"""+Path(__file__).with_name('camera.js').read_text(encoding='utf8')+'\n'+Path(__file__).with_name('assist.js').read_text(encoding='utf8')+'\n'+Path(__file__).with_name('viewer.js').read_text(encoding='utf8')+"""
const list=[...document.querySelectorAll('aside button')],a=document.querySelector('aside'),v=document.querySelector('video')
const stops="""+json.dumps(stops)+"""
const pace=document.querySelector('#pace')
let i=-1,locked=-1,cursor=0
function resetCue(){cursor=stops.findIndex(x=>x>v.currentTime+.04);if(cursor<0)cursor=stops.length}
v.addEventListener('seeked',resetCue)
pace.onchange=()=>{cancelPractice();resetCue();pace.blur()}
function courseShortcut(e){
 return !e.defaultPrevented&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&
  !document.querySelector('#exam[open]')&&
  !e.target?.closest?.('button,input,select,textarea,a[href],video,audio,summary,[contenteditable]:not([contenteditable="false"])')
}
document.addEventListener('keydown',e=>{
 if(e.code==='Space'&&courseShortcut(e)){e.preventDefault();if(!e.repeat)v.paused?v.play():v.pause()}
})
function playVideo(){v.play().catch(e=>{if(e.name!=='AbortError')throw e})}
function go(j){cancelPractice();locked=-1;v.currentTime=+list[j].dataset.at+.001;playVideo()}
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
"""+Path(__file__).with_name('playback.js').read_text(encoding='utf8')+"""
</script>"""
html+='</html>'
if len(sys.argv)==4 and sys.argv[2]=="--transfer":
 from transfer import render
 test=render(out,Path(sys.argv[3]))
 html=html.replace('<button id="practiceJump">','<button id="transfer">迁移测试</button><button id="practiceJump">')
 html+=f"""<dialog id="exam" style="background:#0c1419;width:96vw;height:94vh;border:1px solid #37515b;border-radius:16px;padding:0">
 <button id="returnCourse" style="position:absolute;right:12px;top:10px">返回课程</button>
 <iframe title="独立选边" style="width:100%;height:100%;border:0" srcdoc="{escape(test)}"></iframe></dialog>
 <script>
 $('transfer').disabled=!gl
 $('transfer').onclick=()=>{{v.pause();$('exam').showModal()}}
 $('returnCourse').onclick=()=>$('exam').close()
 </script>"""
(out/'index.html').write_text(html,encoding='utf8')
hero(1).save(out/'cover.jpg',quality=97)
if os.environ.get('MOTION_STUDIO_VERIFY_SHOTS')=='1':
 for idx,s in enumerate(S):
  perf.inc('page.verify_shot')
  im=shot(at[idx]+lengths[idx]*.72)
  assert im.size==(1440,810)
subprocess.run(['node','--check'],input=html.split('<script>')[1].split('</script>')[0].encode(),check=True)
print(len(S),'steps')
