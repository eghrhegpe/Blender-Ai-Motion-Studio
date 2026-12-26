from pathlib import Path
import re,sys
base=Path(sys.argv[1]).read_text()
section=Path(sys.argv[2]).read_text()
# The base page already embeds the same original VIEWS[14] hero; keep one image/source.
section,n=re.subn(r'<figure>.*?</figure>','<p class="ml-sub">成品原作见本课顶部。下方示意只用于理解真实的局部旋转关系。</p>',section,count=1,flags=re.S)
assert n==1
base=base.replace('秋庭观星画室｜原作基座建模练习','秋庭观星画室｜原作构造与运动实练',1)
base=base.replace('旋转基座</h1>','构造与运动</h1>',1)
base=base.replace('<nav id=nav class=nav></nav>','<nav aria-label="学习路径" class="nav"><a href="#nav">01 · 真实建造</a><a href="#motion-lab">02 · 运动参数实练</a></nav><nav id=nav class=nav></nav>',1)
assert base.count('<footer>')==1
base=base.replace('<footer>',section+'\n<footer>',1)
# Preserve MIT notices with the compiled author-derived source.
up=Path('originals/LICENSE.upstream').read_text()
three=Path('node_modules/three/LICENSE').read_text()
import html
base=base.replace('</footer>','<details><summary>源码许可与使用边界</summary><pre>'+html.escape(up+'\n\n'+three)+'</pre><p>课程的参数练习与教学机位是独立教学改动；原完整作品与运行时来自上述固定提交。本页面不是正式课程发布。</p></details></footer>',1)
Path(sys.argv[3]).write_text(base)
