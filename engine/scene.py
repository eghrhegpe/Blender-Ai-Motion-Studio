from pathlib import Path
import sys,json,math,re
src=Path(sys.argv[-1] if '--' in sys.argv else sys.argv[1]).resolve()
L=json.loads(src.read_text(encoding='utf-8-sig'));R=L['chapters']
out=src.parent/'output'/src.stem;out.mkdir(exist_ok=True,parents=True)
S=[];starts=[];offsets=[]
L.setdefault('view',[30,22])
L.setdefault('color',[.85,.58,.35])
primitives={'ADD':'立方体','CYL':'圆柱体','TOR':'圆环'}
presets={'PRE':'2 Alt+A','CUT':'Ctrl+R 左键 右键','LOOP':'Alt+左键','BEVEL':'Ctrl+B 3段 0.06 Enter','CLEAR':'Alt+A','TAB':'Tab','VERT':'1 单击顶点','EDGE':'2 单击边','FACE':'3 单击顶面','EXIT':'Tab','RAD':'F9 次半径 0.2 Enter'}
def compile_step(row,r):
 cmd=row['cmd']
 op,*args=cmd.split()
 hints=row.get('hints')
 if op in (*primitives,*presets) and args:raise ValueError(cmd)
 if op in ('I','E') and cmd not in ('I 0.1','E Z -1.8'):
  raise ValueError('Edit preset supports I 0.1 and E Z -1.8 only')
 if op in primitives:
  keys=['Shift+A','网格',primitives[op]]
  hints=hints or ['打开添加菜单','展开网格','选'+primitives[op]]
 elif op in presets:
  keys=presets[op].split()
 elif op in ('G','S','R','D','I','E'):
  axis=args[0] if len(args)==2 else ''
  if not (len(args)==2 and axis in ('X','Y','Z') or len(args)==1 and op in ('S','I')):
   raise ValueError(cmd)
  if not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',args[-1]):raise ValueError(cmd)
  val=float(args[-1])
  if not math.isfinite(val) or not val or (op=='S' and val<0):raise ValueError(cmd)
  keys=['Shift+D' if op=='D' else op,*args,'Enter']
  action={'D':'复制并移动','G':'移动','S':'缩放' if axis else '等比缩放','R':'旋转','I':'内插面','E':'挤出'}[op]
  if op=='S':amount=f'缩放至 {val*100:g}%'
  elif op=='R':amount=f'旋转 {val:g}°'
  elif op=='I':amount=f'宽度 {val:g} 米'
  else:amount='向'+dict(X='左右',Y='前后',Z='下上')[axis][int(val>0)]+f' {abs(val):g} 米'
  hints=hints or [action,*([('绕 ' if op=='R' else '沿 ')+axis+' 轴'] if axis else []),amount,'确认']
 else:raise ValueError(cmd)
 if not hints or len(hints)!=len(keys):raise ValueError('Check hints: '+cmd)
 return dict(keys=' → '.join(keys),title=row['title'],op=op,args=args,hints=hints,name=row.get('object',''),chapter=r,view=row.get("view"))
def duration(op):return {"CUT":3.2,"LOOP":2.6,"BEVEL":4,"CLEAR":2.4}.get(op,2)
for r,ch in enumerate(R):
 offsets.append(len(S))
 for row in ch['steps']:
  step=compile_step(row,r)
  starts.append(1.1+sum(duration(x["op"]) for x in S)+.8*r)
  S.append(step)
if not S or S[0]['op'] not in primitives:raise ValueError('Start with ADD, CYL or TOR')
if any(st['op']=='RAD' and S[i-1]['op']!='TOR' for i,st in enumerate(S)):
 raise ValueError('RAD needs TOR immediately before it')
# Editing currently supports one cylindrical profile.
ops=[st['op'] for st in S]
profile='TAB VERT EDGE FACE I E PRE CUT LOOP BEVEL CLEAR EXIT'.split()
if any(op in profile for op in ops):
 if ops[:2+len(profile)]!=['CYL','G',*profile] or S[1]['args']!=['Z','1'] or any(op in profile for op in ops[2+len(profile):]):
  raise ValueError('Unsupported edit sequence. See the cylindrical profile in courses/cup/cup.json')
end=starts[-1]+2
def ease(t):
 t=max(0,min(1,t));return t*t*(3-2*t)
