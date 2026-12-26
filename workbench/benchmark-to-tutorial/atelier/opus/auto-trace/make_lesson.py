"""Render automatic geometry group captures into the existing offline lesson layout."""
import argparse,base64,hashlib,html,json,re
from pathlib import Path
P=argparse.ArgumentParser(description=__doc__)
for k in ('trace','groups','captures','template','license','out'):P.add_argument('--'+k,type=Path,required=True)
P.add_argument('--title',required=True);a=P.parse_args()
trace,groups=json.loads(a.trace.read_bytes()),json.loads(a.groups.read_bytes())
proof=json.loads((a.captures/'capture-proof.json').read_bytes())
assert proof['status']=='passed' and proof['browserTraceExact']
assert proof['traceSha256']==hashlib.sha256(a.trace.read_bytes()).hexdigest()
assert proof['groupsSha256']==hashlib.sha256(a.groups.read_bytes()).hexdigest()
assert len(proof['receipts'])==len(groups['groups']) and trace['source']==groups['source']
frames=[]
for g,r in zip(groups['groups'],proof['receipts']):
    assert g['index']==r['group'] and g['endEvent']==r['event'] and g['renderTriangles']==r['drawnTriangles']
    b=(a.captures/r['file']).read_bytes();assert hashlib.sha256(b).hexdigest()==r['sha256']
    ranges=g['sourceRanges'];source='\n\n'.join(f"// {x['file']} · {x['function']} · L{x['line']}–{x['endLine']}\n"+x['source'] for x in ranges)
    frames.append(dict(title=g['title'],role=g['role'],triangles=g['triangles'],visible=g['renderTriangles'],visibleDelta=g['visibleTriangleDelta'],objects=g['sceneObjects'],events=g['rawEventCount'],startEvent=g['startEvent'],endEvent=g['endEvent'],ops=g['operations'],batches=g['batches'],file=ranges[0]['file'],line=ranges[0]['line'],ranges=[{k:x[k] for k in ('file','function','line','endLine')} for x in ranges],source=source,image='data:image/jpeg;base64,'+base64.b64encode(b).decode()))
title=html.escape(a.title)
template=a.template.read_text()
template=re.sub(r'<title>.*?</title>',f'<title>{title}</title>',template,count=1)
template=re.sub(r'<header>.*?</header>',f'<header>{title}　/　自动源码导览<select aria-label="选择步骤"></select></header>',template,count=1,flags=re.S)
template=template.replace('<button id="prev">','<button id="hero">看成品</button><button id="prev">')
template=template.replace('</style>','select{min-width:0;max-width:100%;width:min(100%,36rem)}article{min-width:0;overflow-wrap:anywhere}</style>',1)
# Same layout and previous/next/hold interaction; only data rendering differs.
template=re.sub(r'<footer>.*?</footer>','<footer>原作：Claude Opus 5.6 · Wendystar / AI-All-Round-Bench（固定提交）　·　按真实源码执行归纳，简化材质与布光；非真实 GUI 录制，未还原 FX。<details><summary>MIT 许可声明</summary><pre>LICENSE_TEXT</pre></details></footer>',template,count=1,flags=re.S)
payload=json.dumps(frames,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
prefix='https://github.com/Wendystar0628/AI-All-Round-Bench/blob/'+trace['source']['sourceCommit']+'/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission/'
js='''<script>
const frames=/*FRAMES*/,prefix=/*PREFIX*/;
const $=s=>document.querySelector(s),menu=$('select');
menu.add(new Option('成品预览','hero'));frames.forEach((f,i)=>menu.add(new Option((i+1)+' · '+f.title,i)));
let pos=0,hero=false;
function show(i){
 pos=Math.max(0,Math.min(i,frames.length-1));hero=false;menu.value=String(pos);
 const f=frames[pos];$('img').src=f.image;
 $('small').textContent=(pos+1)+' / '+frames.length+'　·　真实事件 '+(f.startEvent+1)+'–'+(f.endEvent+1)+' ('+f.events+' 个)';
 $('h1').textContent=f.title;
 $('b').textContent='可见 '+f.visible.toLocaleString()+' 三角面　+'+f.visibleDelta.toLocaleString()+'　·　场景生成 '+f.triangles.toLocaleString();
 const ops=Object.entries(f.ops).filter(([k,v])=>v>0).map(([k,v])=>k.replace('Batch.','').replace('Ctx.','')+' ×'+v).join(' · ');
 const batches=f.batches.map(b=>b.name+' '+b.triangles.toLocaleString()+(b.visible?'':'（隐藏）')).join(' / ');
 $('p').textContent=(f.role==='fx'?'仅 FX 对象记录，无新增可见几何；本页不复现原光效。':f.role==='hidden'?'隐藏几何仅作为证据，不计入可见模型。':'通过实际源码执行与几何前缀对账；以下是观测到的调用次数，并非 GUI 按键。')+'　'+(ops||'直接网格赋值/场景变更')+'　'+(batches?'合批：'+batches:'');
 $('#src').textContent=f.file+' · L'+f.line+' ↗';$('#src').href=prefix+f.file+'#L'+f.line;
 $('article pre').textContent=f.source;$('article pre').scrollTop=0;
 $('#prev').disabled=$('#swap').disabled=!pos;$('#next').disabled=pos===frames.length-1;
 $('#hero').textContent='看成品';
}
function showHero(){
 hero=true;menu.value='hero';const f=frames.at(-1);$('img').src=f.image;$('small').textContent='自动源码导览 · '+frames.length+' 个教学章节';$('h1').textContent='成品预览';$('b').textContent=f.visible.toLocaleString()+' 可见三角面';$('p').textContent='每章由实际执行事件、自动源代码边界与几何前缀生成；点击开始学习。';$('#src').textContent='查看原作源码 ↗';$('#src').href=prefix+f.file;$('article pre').textContent='所有真实构建事件保留在证据清单。';$('#prev').disabled=$('#swap').disabled=true;$('#next').disabled=false;$('#hero').textContent='开始学习';
}
menu.onchange=()=>menu.value==='hero'?showHero():show(Number(menu.value));
$('#prev').onclick=()=>show(pos-1);$('#next').onclick=()=>hero?show(0):show(pos+1);$('#hero').onclick=()=>hero?show(0):showHero();
$('#swap').onpointerdown=e=>{if(pos>0){e.target.setPointerCapture(e.pointerId);$('img').src=frames[pos-1].image}};
$('#swap').onlostpointercapture=()=>{$('img').src=frames[pos].image};
onkeydown=e=>{if(e.target!==menu&&['ArrowLeft','ArrowRight'].includes(e.key)){if(hero)show(0);else show(pos+(e.key==='ArrowLeft'?-1:1));}};
showHero();
</script>'''
js=js.replace('/*FRAMES*/',payload).replace('/*PREFIX*/',json.dumps(prefix,ensure_ascii=False))
template=re.sub(r'<script>.*?</script>',lambda _:js,template,count=1,flags=re.S)
template=template.replace('LICENSE_TEXT',html.escape(a.license.read_text()))
a.out.write_text(template)
print(f'PASS {len(frames)} chapters / {a.out.stat().st_size} bytes')
