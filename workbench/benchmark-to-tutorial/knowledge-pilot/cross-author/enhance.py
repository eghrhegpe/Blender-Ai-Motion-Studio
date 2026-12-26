from pathlib import Path
p=Path('make_lesson.py');s=p.read_text()
s=s.replace("ranges.append(n['repeated'][0]['loopLines'])", "r=n['repeated'][0]['loopLines'];ranges.append((max(1,r[0]-2),r[1]))")
s=s.replace("focus=data(f'stripped-{i}-focus.png')))","focus=data(f'stripped-{i}-focus.png'),profile=e['geometry']['profile']['points']))")
s=s.replace(".replace('</','<\\/')", ".replace('</',r'<\\/')")
s=s.replace('<div class="switch"><button id="focus">', '<div class="visual-lower"><figure hidden><svg role="img" aria-label="实测截面轮廓" viewBox="-28 -28 56 56"></svg><figcaption>真实截面<br>执行采样</figcaption></figure><div class="switch"><button id="focus">')
s=s.replace('实测：加厚 12</button></div></section>','实测：加厚 12</button></div></div></section>')
s=s.replace('.switch{display:flex;', '.visual-lower{display:flex;gap:5px;align-items:center;justify-content:center;flex-wrap:wrap}.visual-lower figure{display:flex;align-items:center;gap:7px;text-align:left;margin:5px;font-size:12px;color:#a8d4dd}.visual-lower figure[hidden]{display:none}svg{width:54px;height:54px;background:#142232;border-radius:7px}.switch{display:flex;')
s=s.replace("put('h1',f.title);put('b','新增 '+f.triangles.toLocaleString()+' 三角面 · 累计 '+f.meshes+' 个网格');","put('h1',f.title);metric();\n $('figure').hidden=false;plot(f.profile);")
s=s.replace("  $('dl').replaceChildren();put('pre','');", "  $('figure').hidden=true;$('dl').replaceChildren();put('pre','');")
s=s.replace("function code(){", """function plot(points){
 const add=(tag,attrs)=>{const elem=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))elem.setAttribute(k,v);$('svg').append(elem)};
 $('svg').replaceChildren();
 add('path',{d:'M-28 0H28M0 -28V28',stroke:'#345267','stroke-width':.6});
 add('polygon',{points:points.map(([x,y])=>[x,-y].join(',')).join(' '),fill:'#da863d','fill-opacity':.27,stroke:'#ffc278','stroke-width':1.2});
 points.forEach(([x,y])=>add('circle',{cx:x,cy:-y,r:1.6,fill:'#ffd7a3'}));
}
function metric(){const f=frames[pos];put('b',variant?'实际深度 '+data.variantMeasuredDepth.join(' → ')+' · 三角面不变':'新增 '+f.triangles.toLocaleString()+' 三角面 · 累计 '+f.meshes+' 个网格')}
function code(){""")
s=s.replace("focus=!focus;variant=previous=false;pic()","focus=!focus;variant=previous=false;pic();metric()")
s=s.replace("focus=variant;previous=false;pic();put('b',variant?'实际深度 '+data.variantMeasuredDepth.join(' → ')+' · 三角面不变':'新增 '+frames[pos].triangles+' 三角面 · 累计 '+frames[pos].meshes+' 个网格')","focus=variant;previous=false;pic();metric()")
p.write_text(s)
