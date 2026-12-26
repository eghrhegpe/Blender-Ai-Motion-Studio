"""Adapt BAMS 2879ae3's existing offline lesson layout to real Three.js captures."""
from pathlib import Path
import re, json, html, base64, math
P=Path(__file__).resolve().parent; C=P/'capture'
proof=json.loads((C/'proof.json').read_text())
events=json.loads((C/'stripped-events.json').read_text())
src=P/'source/examples/webgl_geometry_extrude_shapes.html'
states=[src.read_text().splitlines(),(C/'original-no-comments.html').read_text().splitlines()]
origin='https://github.com/mrdoob/three.js/blob/'+proof['commit']+'/examples/webgl_geometry_extrude_shapes.html'
def data(f):
 return 'data:image/png;base64,'+base64.b64encode((C/f).read_bytes()).decode()
def excerpt(e,lines):
 g=e['geometry']; p=g['profile']; path=(g.get('path') or {}).get('source') or {}
 ranges=[g['lines'],g['optionLines'],e['lines'],p['lines']]
 if path:ranges.append(path['lines'])
 for n in [p,path]:
  if n.get('repeated'):
   r=n['repeated'][0]['loopLines'];ranges.append((max(1,r[0]-2),r[1]))
 return '\n\n'.join('\n'.join(f'{i:03d}  '+lines[i-1].strip('\t') for i in range(a,b+1)) for a,b in sorted(set(map(tuple,ranges))))
def teaching(e):
 g=e['geometry'];p=g['profile']; points=p['points'];opt=g['options'];path=g.get('path')
 radii=[round(math.hypot(*v),5) for v in points]
 radii_text='、'.join(map(lambda r:f'{r:g}',sorted(set(radii))))
 title=('闭合路径扫掠' if path['closed'] else '开放路径扫掠') if path else ('沿深度挤出并倒角' if opt['bevelEnabled'] else '沿深度挤出')
 n=len(points)
 facts=[['截面轮廓',f'{n} 个点'],['距原点半径',radii_text+' 场景单位']]
 if path:
  npath=len(path['source']['points'])
  facts+= [['行进路线',f'{npath} 个控制点 · '+('闭合' if path['closed'] else '开放')],['沿途采样',f'{opt["steps"]} 段']]
  predict=f'这里每个截面有 {n} 条边，侧面约 {n} × {opt["steps"]} × 2 个三角面，余下来自端面。把路线采样翻倍会增加侧面细分，截面的点数不会变。'
  if len(set(radii))==2: predict+=' 内外两个半径交替，形成星形截面。'
 else:
  thickness=e['localBounds'][1][2]-e['localBounds'][0][2]
  facts+= [['挤出 / 各端倒角',f'{opt["depth"]:g} / {opt["bevelThickness"]:g} 场景单位'],['实测本地 Z 尺寸',f'{thickness:g} 场景单位']]
  predict='同一个截面不一定要沿曲线扫掠。试把 depth 改大 12，形状会更厚，截面和三角面数量不变。下方可切换独立实测。'
 return title,facts,predict
fr=[]
for i,e in enumerate(events):
 title,facts,tip=teaching(e)
 fr.append(dict(title=title,facts=facts,tip=tip,triangles=e['triangles'],meshes=e['sceneMeshes'],line=e['geometry']['lines'][0],
    src=[excerpt(e,lines) for lines in states],full=data(f'stripped-{i}-image.png'),focus=data(f'stripped-{i}-focus.png'),profile=e['geometry']['profile']['points']))
payload=json.dumps(dict(frames=fr,source=origin,hero=data('stripped-full.png'),allSource=['\n'.join(lines) for lines in states],variant=data('variant-2-focus.png'),
 variantOriginalDepth=proof['variantDepth'],variantMeasuredDepth=proof['variantMeasuredDepth']),ensure_ascii=False).replace('</',r'<\/')
t=(P/'template.html').read_text()
t=re.sub(r'<title>.*?</title>','<title>从截面到实体 · 三种挤出</title>',t,count=1)
t=re.sub(r'<header>.*?</header>','<header><div><strong>从截面到实体 · 三种挤出</strong><br><span class="kicker">Three.js 原始生成 · 无注释对照</span></div><select aria-label="选择步骤"></select></header>',t,count=1)
t=t.replace('<main><img alt="观星球分阶段几何"><article>','<main><section class="visual"><div class="mark">原始执行 / 实际画面</div><img alt="原始造型结果"><div class="visual-lower"><figure hidden><svg role="img" aria-label="实测截面轮廓" viewBox="-28 -28 56 56"></svg><figcaption>真实截面<br>执行采样</figcaption></figure><div class="switch"><button id="focus">看局部特写</button><button id="variant">实测：加厚 12</button></div></div></section><article>')
t=t.replace('<b></b><p></p>','<b></b><p></p><dl></dl><label id="ablate-label"><input type="checkbox" id="ablate" checked> 隐去源码注释</label>')
t=t.replace('<article>','<article>',1)
t=t.replace('<a id="src" target="_blank" rel="noopener"></a><pre></pre>','<a id="src" target="_blank" rel="noopener"></a><pre></pre><details id="all-code"><summary>完整源码</summary><pre></pre></details>')
t=t.replace('<button id="prev">','<button id="hero">成品</button><button id="prev">')
t=t.replace('按住看上一步','对照上一步')
t=re.sub(r'<footer>.*?</footer>','<footer>原作：three.js authors（MIT） · 固定 r180 提交。成品保留原镜头、材质和布光；特写另设机位。没有实例化或自定义着色器，未验证它们。不是 GUI 跟练。<details><summary>原始许可证</summary><pre>LICENSE_TEXT</pre></details></footer>',t,count=1,flags=re.S)
t=t.replace('</style>','''
header{padding-bottom:15px;border-bottom:1px solid #31465e;margin-bottom:14px}
header strong{font-size:25px;color:#edf7f7}.kicker{font-size:13px}#all-code{margin:8px 0;font-size:14px}
main{grid-template-columns:minmax(0,56fr) minmax(0,44fr);gap:15px;align-items:start}
.visual,article{min-width:0}.visual{text-align:center;background:#192637;border:1px solid #30435b;border-radius:16px;overflow:hidden}
.mark{color:#a8d4dd;font-size:13px;text-align:left;padding:10px 14px;letter-spacing:.08em}
img{display:block;aspect-ratio:16/9;object-fit:contain;background:#222}
.visual-lower{display:flex;gap:5px;align-items:center;justify-content:center;flex-wrap:wrap}.visual-lower figure{display:flex;align-items:center;gap:7px;text-align:left;margin:5px;font-size:12px;color:#a8d4dd}.visual-lower figure[hidden]{display:none}svg{width:54px;height:54px;background:#142232;border-radius:7px}.switch{display:flex;justify-content:center;padding:9px;gap:9px;flex-wrap:wrap}
select{max-width:100%;min-width:0}
dl{margin:.5em 0;display:grid;grid-template-columns:max-content 1fr;gap:.2em .75em;font-size:14px}
dt{color:#a6c9cf}dd{margin:0}
#src,#ablate-label,nav button{font-size:14px}#ablate-label{display:block;margin:12px 0 2px}
label[hidden]{display:none!important}
@media(max-width:760px){.visual{margin-bottom:12px}body{padding:12px}header{align-items:flex-start}header strong{font-size:22px}dl{grid-template-columns:minmax(0,max-content) minmax(0,1fr)}}
</style>''',1)
js='''<script>
const data=/*DATA*/, frames=data.frames;
const $=s=>document.querySelector(s),menu=$('select');
menu.add(new Option('成品预览','hero'));
frames.forEach((f,i)=>menu.add(new Option((i+1)+' · '+f.title,i)));
let pos=-1, focus=false, variant=false, previous=false;
const put=(k,v)=>$(k).textContent=v;
function pic(){
 const f=frames[pos];$('img').src=pos<0?data.hero:previous?frames[pos-1].full:variant?data.variant:focus?f.focus:f.full;
 put('.mark',pos<0?'原始构图 / 最终状态':previous?'原始构图 / 上一步':variant?'独立验证 / 改大深度后的真实结果':focus?'局部特写 / 独立相机':'原始构图 / 当前状态');
 put('#focus',focus?'返回整体':'看局部特写');
 put('#variant',variant?'复原原始参数':'实测：加厚 12');
}
function show(i){
 pos=Math.max(-1,Math.min(i,frames.length-1));focus=variant=previous=false;
 pic();menu.value=pos<0?'hero':String(pos);
 $('#focus').hidden=pos<0;$('#variant').hidden=pos!==frames.length-1;
 $('#swap').disabled=pos<1;$('#prev').disabled=pos<0;$('#next').disabled=pos===frames.length-1;
 $('#ablate-label').hidden=pos<0;$('#all-code').hidden=pos<0;put('#hero',pos<0?'开始学习':'成品');
 if(pos<0){
  put('small','源码导览 · 3 章');put('h1','成品预览');
  put('b',frames.reduce((s,f)=>s+f.triangles,0).toLocaleString()+' 三角面 · '+frames.length+' 个网格');
  put('p','用三次真实构造对照截面、路径和倒角。章节由新增网格、构造参数及循环数组自动生成，不靠注释。');
  $('figure').hidden=true;$('dl').replaceChildren();put('pre','');$('#src').href=data.source;put('#src','查看原作源码 ↗');return;
 }
 const f=frames[pos];put('small',(pos+1)+' / '+frames.length+' · Three.js ExtrudeGeometry');
 put('h1',f.title);metric();
 $('figure').hidden=false;plot(f.profile);
 put('p',f.tip);
 $('dl').replaceChildren(...f.facts.flatMap(([k,v])=>{const a=document.createElement('dt'),b=document.createElement('dd');a.textContent=k;b.textContent=v;return[a,b]}));
 $('#src').href=data.source+'#L'+f.line;put('#src','原始源码 L'+f.line+' ↗');
 code();
}
function plot(points){
 const add=(tag,attrs)=>{const elem=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))elem.setAttribute(k,v);$('svg').append(elem)};
 $('svg').replaceChildren();
 add('path',{d:'M-28 0H28M0 -28V28',stroke:'#345267','stroke-width':.6});
 add('polygon',{points:points.map(([x,y])=>[x,-y].join(',')).join(' '),fill:'#da863d','fill-opacity':.27,stroke:'#ffc278','stroke-width':1.2});
 points.forEach(([x,y])=>add('circle',{cx:x,cy:-y,r:1.6,fill:'#ffd7a3'}));
}
function metric(){const f=frames[pos];put('b',variant?'实际深度 '+data.variantMeasuredDepth.join(' → ')+' · 三角面不变':'新增 '+f.triangles.toLocaleString()+' 三角面 · 累计 '+f.meshes+' 个网格')}
function code(){if(pos>=0){const i=$('#ablate').checked?1:0;$('article pre').textContent=frames[pos].src[i];$('#all-code pre').textContent=data.allSource[i];$('article pre').scrollTop=0}}
menu.onchange=()=>show(menu.value==='hero'?-1:Number(menu.value));
$('#ablate').onchange=code;
$('#prev').onclick=()=>show(pos-1);$('#next').onclick=()=>show(pos+1);$('#hero').onclick=()=>show(pos<0?0:-1);
$('#swap').onpointerdown=e=>{if(pos>0){previous=true;e.target.setPointerCapture(e.pointerId);pic()}};
$('#swap').onlostpointercapture=()=>{previous=false;pic()};
$('#swap').onclick=e=>{if(e.detail===0&&pos>0){previous=!previous;pic()}};
$('#focus').onclick=()=>{focus=!focus;variant=previous=false;pic();metric()};
$('#variant').onclick=()=>{variant=!variant;focus=variant;previous=false;pic();metric();};
onkeydown=e=>{if(e.target!==menu&&['ArrowLeft','ArrowRight'].includes(e.key))show(pos+(e.key==='ArrowLeft'?-1:1));};
show(-1);
</script>'''
t=re.sub(r'<script>.*?</script>',lambda _:js.replace('/*DATA*/',payload),t,count=1,flags=re.S)
t=t.replace('LICENSE_TEXT',html.escape((P/'source/LICENSE').read_text()))
(P/'three-extrusion-cross-author.html').write_text(t)
