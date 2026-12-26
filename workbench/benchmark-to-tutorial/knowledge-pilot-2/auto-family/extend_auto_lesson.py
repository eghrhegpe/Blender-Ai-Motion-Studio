"""Reuse f0dd541 view sizing, evidence-bound captures, responsive layout and dimension overlays."""
from pathlib import Path
import re

def rep(t,old,new):
    if t.count(old)!=1:raise ValueError(old)
    return t.replace(old,new)

s=Path('make_repeat_lesson.py').read_text()
s=rep(s,"'source':v['source'],'excerpt':q['excerpt']", "'source':v['source'],'excerpt':q['excerpt'],'tip':q['autoTip'],'selection':plan['selection']['countAllIterations']")
s=rep(s,"repeat_lesson.html.in","auto_lesson.html.in")
Path('make_auto_lesson.py').write_text(s)
s=Path('repeat_lesson.html.in').read_text()
s=rep(s,'<title>观星画室：从首件看懂重复构造</title>','<title>秋庭观星画室：自动发现重复构造</title>')
s=rep(s,'<h1>从首件看懂重复构造</h1>','<h1>从原始执行发现重复构造</h1>')
s=rep(s,'<p>同一套程序可能造出几十件东西。先放大一件，再对照参数与排列，不必把每件都看一遍。</p>','<p>不手设章节或源行。观察程序真实生成的几何，优先展示有变化的构造族，而不按迭代次数排名。</p>')
s=re.sub(r'const labels=\{.*?const tips=\[.*?\];\n','',s,flags=re.S)
s=rep(s,"...k.map(x=>labels[x]??x),...(i===0?['角速度 °/s']:[])",'...k')
s=rep(s,",...(i===0?[fmt(r.params.n*180/48)]:[])","")
s=rep(s,"txt('#unit',q.title);txt('#tip',tips[i]??'比较首件、参数和本循环整体布局。');","txt('#unit',q.title);txt('#tip',q.tip);")
s=rep(s,"j===0?'实际首件 #'+no:","j===0?'首个可见结果 #'+no:")
s=rep(s,"' 三角面（简化教学材质）。'","' 三角面（简化教学材质）。'+(q.source.options?.scope==='entry'?' 仅此构造函数的真实场景状态，不包含调用端后续实例化叶片。':'')")
s=rep(s,"b.textContent=r.title.split(' · ')[0];","b.textContent=(i+1)+'. '+r.title.split('的重复构造')[0];")
s=rep(s,"不是 GUI 录制，也不是原作完整美术重现。","不是 GUI 录制，也不是原作完整美术重现。构造族、章节标题与数字自动生成；观察笔记不推断作者意图。")
Path('auto_lesson.html.in').write_text(s)
