from pathlib import Path
import sys,json,math
src=Path(sys.argv[-1] if '--' in sys.argv else sys.argv[1]).resolve()
L=json.loads(src.read_text(encoding='utf-8-sig'));R=L['chapters']
out=src.parent/'output'/src.stem;out.mkdir(exist_ok=True,parents=True)
S=[];starts=[];offsets=[]
special={'PRE':('2 Alt+A','切换到边选择，取消全选'),'CUT':('Ctrl+R 左键 右键','左键确认切线，右键取消滑移'),'LOOP':('Alt+左键','按住 Alt，单击外沿的一条横边'),'BEVEL':('Ctrl+B 3段 0.06 Enter','移动鼠标，滚轮调至 3 段，再输入宽度'),'CLEAR':('Alt+A','取消选择，检查三排新面'),'TAB':('Tab','进入网格编辑模式'),'VERT':('1 单击顶点','单击杯口的一个顶点'),'EDGE':('2 单击边','单击相邻两点之间的边'),'SEG':('F9 顶点 96 Enter','把顶点数设为 96'),'ADD':('Shift+A 网格 立方体','在原点添加'),'CYL':('Shift+A 网格 圆柱','32 个顶点，默认尺寸'),'FACE':('3 单击顶面','使用主键盘数字 3'),'EXIT':('Tab','退出编辑模式'),'TOR':('Shift+A 网格 圆环','保持默认分段数'),'RAD':('F9 次半径 0.2 Enter','主半径保持 1 m')}
def duration(op):return {"CUT":3.2,"LOOP":2.6,"BEVEL":4,"CLEAR":2.4}.get(op,2)
for r,ch in enumerate(R):
 offsets.append(len(S))
 for row in ch['steps']:
  cmd,title,*obj=row;op,*args=cmd.split()
  if op in special:keys,note=special[op]
  else:
   keys=cmd.replace('D ','Shift+D ')+' Enter'
   note=(args[0]+' 轴   ' if len(args)>1 else '')+dict(S='缩放 × ',R='旋转 ',D='复制并移动 ',G='移动 ',I='内插 ',E='挤出 ')[op]+args[-1]+('°' if op=='R' else '' if op=='S' else ' m')
  starts.append(1.1+sum(duration(x["op"]) for x in S)+.8*r)
  S.append(dict(keys=' → '.join(keys.split()),title=title,op=op,args=args,note=note,name=obj[0] if obj else '',chapter=r))
end=starts[-1]+2
def ease(t):
 t=max(0,min(1,t));return t*t*(3-2*t)
