from pathlib import Path
import sys,json,math,re
src=Path(sys.argv[-1] if '--' in sys.argv else sys.argv[1]).resolve()
try:
 raw=src.read_text(encoding='utf-8-sig')
except OSError as exc:
 raise ValueError(f'cannot read course {src.name}: {exc}') from exc
try:
 L=json.loads(raw)
except json.JSONDecodeError as exc:
 raise ValueError(f'Invalid JSON in {src.name} at line {exc.lineno}, column {exc.colno}: {exc.msg}') from exc
if not isinstance(L,dict):
 raise ValueError('Course JSON must be an object')
R=L.get('chapters')
if not isinstance(R,list) or not R:
 raise ValueError('Course JSON needs a non-empty "chapters" list')
out=src.parent/'output'/src.stem;out.mkdir(exist_ok=True,parents=True)
S=[];starts=[];offsets=[]
L.setdefault('view',[30,22])
L.setdefault('color',[.85,.58,.35])
if 'cursor' in L:
 c=L['cursor']
 if not isinstance(c,list) or len(c)!=3 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in c):
  raise ValueError('cursor must contain three finite coordinates')
if 'colors' in L and (not isinstance(L['colors'],dict) or any(not isinstance(k,str) or not isinstance(v,list) or len(v)!=3 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not 0<=x<=1 for x in v) for k,v in L['colors'].items())):
 raise ValueError('colors must map object names to three 0-1 values')
if 'brand' in L:
 b=L['brand']
 if not isinstance(b,str) or not b.strip() or len(b)>24:raise ValueError('brand must be a non-empty string of at most 24 characters')
primitives={'ADD':'立方体','CYL':'圆柱体','TOR':'圆环','CIRC':'圆环','PLANE':'平面'}
presets={
 'APPLY':('Ctrl+A 缩放',['打开应用菜单','点击「缩放」']),
 'TAB':('Tab',['进入编辑模式']), 'EXIT':('Tab',['返回物体模式']),
 'PRE':('2 Alt+A',['切换到边选择','取消全选']),
 'VERT':('1 单击顶点',['顶点选择','点选目标顶点']),
 'EDGE':('2 单击边',['边选择','点选目标边']),
 'FACE':('3 单击面',['面选择','单击目标面']),
 'CUT':('Ctrl+R 左键 右键',['悬停在指定边上','确认黄色预览线','取消滑移，保留中线']),
 'LOOP':('Alt+左键',['按住 Alt 单击目标边']),
 'BOUNDARY':('2',['保留选中面的边']),
 'CLEAR':('Alt+A',['取消选择，检查布线']),
 'VMODE':('1',['切到顶点选择模式']),
 'ALL':('A',['全选顶点']),
 'TOP':('小键盘. 小键盘7',['聚焦圆环','切到顶视图']),
 'FRONT':('小键盘1',['切到正视图检查轮廓']),
 'CHECKER':('F3 间隔式弃选 Enter',['打开搜索框','输入 间隔式弃选','确认：隔一个选一个']),
'RAD':('F9 次半径 0.2 Enter',['调整上一步操作','点选次半径数值框','输入 0.2 米','确认']),
 'RING':('Ctrl+Alt+左键',['按住 Ctrl+Alt 单击纵向边，并排边整圈亮起']),
 'FLOOP':('Alt+左键',['按住 Alt 单击目标排的面，选中整圈']),
 'FADD':('Shift+Alt+左键',['按住 Shift+Alt 单击另一排，加选整圈']),
 'DESEL':('Alt+A 取消全选',['按 Alt+A 取消全选','顶点全部取消选中'])}
edit_ops=(set(presets)-{'APPLY','RAD','TOP','FRONT','CUT'})|{'BEVEL','I','E','PS','SPLIT','CUT','ECREASE','VCREASE','SOFT','TS','CREASE','PG','PGF','DUPE','SEP','DESEL','DEL','FILL','DELETE_FACE','BRIDGE'}
edit_ops.add('SPIN')
edit_ops.add('SUBDIVIDE')
materials=L.get('materials',[])
if len(materials)>8:raise ValueError('At most 8 materials')
for m in materials:
 if not m.get('name') or not (isinstance(m.get('color'),list) and len(m['color'])==3):raise ValueError('Each material needs a name and color[r,g,b]')
 for k in ('roughness','metallic'):
  if k in m and (isinstance(m[k],bool) or not isinstance(m[k],(int,float)) or not math.isfinite(m[k]) or not 0<=m[k]<=1):raise ValueError('Material '+k+' must be in [0,1]')
material_names={}
for idx,m in enumerate(materials):
 if m['name'] in material_names:raise ValueError('Duplicate material name: '+m['name'])
 material_names[m['name']]=idx
def material_ref(token,cmd=''):
 """Resolve a stable material name or palette index to (slot, name)."""
 text=str(token)
 if text.isdigit():
  slot=int(text)
 elif text in material_names:
  slot=material_names[text]
 else:
  raise ValueError('invalid command or arguments: '+cmd)
 if slot<0 or slot>=len(materials):raise ValueError('invalid command or arguments: '+cmd)
 return slot,materials[slot]['name']
def compile_step(row,r):
 if not isinstance(row,dict):
  raise ValueError('each step must be an object')
 cmd=row.get('cmd')
 if not isinstance(cmd,str) or not cmd.strip():
  raise ValueError('each step needs a non-empty string "cmd"')
 title=row.get('title')
 if not isinstance(title,str) or not title.strip():
  raise ValueError('each step needs a non-empty string "title"')
 op,*args=cmd.split()
 material_meta=None
 linked=row.get('linked',False)
 if 'linked' in row and (op!='D' or type(linked) is not bool):raise ValueError('linked is only valid on D')
 hints=row.get('hints')
 narration=row.get('narration','')
 if not isinstance(narration,str) or ('narration' in row and not narration.strip()):
  raise ValueError('narration must be a non-empty string when present')
 narration=narration.strip()
 if 'near' in row:
  near=row['near']
  pts=near if near and isinstance(near[0],list) else [near]
  if (len(pts)!=1 and op not in ('VERT','EDGE','FACE')) or any(len(p)!=3 or any(not -1<=x<=1 for x in p) for p in pts):
   raise ValueError('near must contain three normalized coordinates')
 if 'cuts' in row and (op!='CUT' or isinstance(row['cuts'],bool) or not isinstance(row['cuts'],int) or not 1<=row['cuts']<=5):
  raise ValueError('cuts requires CUT and 1..5')
 expect=row.get('expect',{})
 if not isinstance(expect,dict):raise ValueError('expect must be an object')
 allowed={'CUT':{'edges','radius','height'},'LOOP':{'edges'},'RING':{'edges'},'FLOOP':{'faces'},'FADD':{'faces'},'VERT':{'verts'},'EDGE':{'edges'},'CHECKER':{'verts'},'S':{'selection_world_span_ratio'}}
 if expect:
  if op not in allowed:raise ValueError('expect requires CUT, LOOP, RING, FLOOP, FADD, VERT, EDGE or edit-mode S (CHECKER accepts verts)')
  bad=set(expect)-allowed[op]
  if bad:raise ValueError('Unsupported expect field '+', '.join(sorted(bad))+' for '+op)
  if op=='S':
   span=expect['selection_world_span_ratio']
   if (not isinstance(span,dict) or not span or any(a not in ('X','Y','Z') or isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for a,v in span.items())):
    raise ValueError('selection_world_span_ratio must map X, Y or Z to positive numbers')
  for k in ('edges','verts','faces'):
   if k in expect and (isinstance(expect[k],bool) or not isinstance(expect[k],int) or expect[k]<=0):
    raise ValueError('expect.'+k+' must be a positive integer')
  for k in ('radius','height'):
   if k in expect and (isinstance(expect[k],bool) or not isinstance(expect[k],(int,float)) or not math.isfinite(expect[k])):
    raise ValueError('expect.'+k+' must be a number')
 if 'axis' in row and (op not in ('CUT','EDGE','LOOP','RING','BOUNDARY','BEVEL') or row['axis'] not in ('X','Y','Z')):
  raise ValueError('axis requires an edge selector and X, Y or Z')
 if 'normal' in row and (op!='FACE' or row['normal'] not in ('+X','-X','+Y','-Y','+Z','-Z')):
  raise ValueError('normal requires FACE and a signed local axis')
 if 'normal_tol' in row and (op!='FACE' or isinstance(row['normal_tol'],bool) or not isinstance(row['normal_tol'],(int,float)) or not math.isfinite(row['normal_tol']) or not 0<row['normal_tol']<=1):
  raise ValueError('normal_tol requires FACE and a number in (0,1]')
 if row.get('boundary') and op!='LOOP':
  raise ValueError('boundary is only valid on LOOP')
 if 'where' in row:
  if op not in ('EDGE','LOOP') or row['where'] not in ('boundary-top','boundary-bottom','boundary-all','open-chains'):
   raise ValueError('where requires EDGE or LOOP and boundary-top, boundary-bottom, boundary-all or open-chains')
  if 'near' in row:raise ValueError('where cannot be combined with near')
 if 'every' in row:
  ev=row['every']
  if row.get('where')!='open-chains' or type(ev) is not int or not 2<=ev<=16:
   raise ValueError('every requires where open-chains and an integer in 2..16')
 if 'vertices' in row:
  v=row['vertices']
  if op not in ('CYL','CIRC','CRAD') or type(v) is not int or not 3<=v<=256:
   raise ValueError('vertices requires CYL, CIRC or CRAD and an integer in 3..256')
 if op in (*primitives,*(k for k in presets if k not in ('CUT','RAD','CHECKER'))) and args:raise ValueError('invalid command or arguments: '+cmd)
 if op=='CUT':
  explicit=bool(args)
  n=args[0] if args else str(row.get('cuts',1))
  if len(args)>1 or not n.isdigit() or not 1<=int(n)<=6:raise ValueError('invalid command or arguments: '+cmd)
  if 'cuts' in row and int(n)!=row['cuts']:raise ValueError('CUT count mismatch')
  args=[str(int(n))]
  if not explicit:
   keys=presets['CUT'][0].split();hints=hints or presets['CUT'][1]
  elif args[0]=='1':
   keys=presets['CUT'][0].split();hints=hints or presets['CUT'][1]
  else:
   keys=['Ctrl+R','滚轮×'+args[0]+' 左键','右键']
   hints=hints or ['悬停在指定边上','滚轮加到 '+args[0]+' 条环切线，左键确认','右键居中，保留环线']
 elif op in primitives:
  keys=['Shift+A','网格',primitives[op]]
  hints=hints or ['打开添加菜单','展开网格','选'+primitives[op]]
  sides=row.get('vertices')
  if op in ('CYL','CIRC') and sides is not None and int(sides)!=32:
   keys=keys+['F9','顶点数',str(int(sides)),'Enter']
   hints=hints+['调整上一步操作','点「顶点数」输入框','输入 '+str(int(sides))+' 边','确认']
 elif op=='CHECKER' and args:
  if len(args)!=1 or not args[0].isdigit() or not 2<=int(args[0])<=32:raise ValueError('invalid command or arguments: '+cmd)
  stride=int(args[0]);args=[str(stride)]
  keys=['F3','间隔式弃选','Enter','F9',f'选1 弃{stride-1} 偏{stride-1}']
  hints=hints or ['整圈选中，对齐活动点','输入 间隔式弃选','确认操作','调整上一步操作','核对等角选区与起点']
 elif op in ('EDGE','LOOP') and row.get('where'):
  label={'boundary-top':'最高边界环','boundary-bottom':'最低边界环','boundary-all':'全部开放边界','open-chains':('每 '+str(row['every'])+' 条取 1 条开放边环链' if 'every' in row else '全部开放边环链')}[row['where']]
  if op=='EDGE':
   keys=['拓扑选择',label];hints=hints or ['按拓扑结构选择',label+'（不依赖 near 坐标）']
  else:
   keys=['拓扑：'+label];hints=hints or ['按拓扑结构选择'+label+'（不依赖 near 坐标）']
 elif op=='RAD':
  radius=args[0] if args else '0.2'
  if len(args)>1 or not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',radius) or float(radius)<=0:raise ValueError('invalid command or arguments: '+cmd)
  args=[radius]
  keys=['F9','次半径',radius,'Enter']
  hints=hints or ['调整上一步操作','点选次半径数值框','输入 '+radius+' 米','确认']
 elif op=='CHECKER' and args:
  if len(args)!=1 or not args[0].isdigit() or not 2<=int(args[0])<=32:raise ValueError('invalid command or arguments: '+cmd)
  stride=int(args[0]);args=[str(stride)]
  keys=['F3','间隔式弃选','Enter','F9',f'选1 弃{stride-1} 偏{stride-1}']
  hints=hints or ['整圈选中，对齐活动点','输入 间隔式弃选','确认操作','调整上一步操作','核对等角选区与起点']
 elif op=='FACE':
  keys=['3','单击面']
  faces={'+Z':'朝上的顶面（+Z）','-Z':'朝下的底面（-Z）',
         '+X':'朝 +X 的侧面','-X':'朝 -X 的侧面',
         '+Y':'朝 +Y 的侧面','-Y':'朝 -Y 的侧面'}
  if row.get('normal'):target=faces[row['normal']]
  elif 'near' in row:target='near 坐标所指的面'
  else:target='目标面'
  hints=hints or ['面选择','单击'+target]
 elif op in presets:
  keys=presets[op][0].split()
  hints=hints or presets[op][1]
 elif op=='BEVEL':
  vertex=len(args)==3 and args[2]=='VERT'
  if vertex and 'axis' in row:raise ValueError('axis is not valid for BEVEL VERT')
  if len(args) not in (0,2) and not vertex:raise ValueError('invalid command or arguments: '+cmd)
  width,n=(args[:2] if args else ['0.06','3'])
  if not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',width) or not math.isfinite(float(width)) or float(width)<=0 or not n.isdigit() or not 1<=int(n)<=12:raise ValueError('invalid command or arguments: '+cmd)
  args=[width,n]+(['VERT'] if vertex else [])
  keys=['Ctrl+Shift+B' if vertex else 'Ctrl+B',n+'段',width,'Enter']
  hints=hints or ['启动顶点倒角' if vertex else '启动倒角','移动鼠标并滚动到 '+n+' 段','宽度 '+width+' 米','确认']
 elif op=='SUBDIVIDE':
  if len(args)!=1 or not args[0].isdigit() or not 1<=int(args[0])<=32:raise ValueError('invalid command or arguments: '+cmd)
  n=args[0]
  keys=['右键','细分','F9','切割 '+n+' 次']
  hints=hints or ['当前选择目标边','选细分（Subdivide）','打开调整上一步操作','Number of Cuts = '+n]
 elif op=='SUB':
  n=args[0] if args else '2'
  if len(args)>1 or n not in ('1','2','3'):raise ValueError('invalid command or arguments: '+cmd)
  args=[n]
  keys=['Ctrl+'+n]
  hints=hints or ['添加'+{'1':'一级','2':'二级','3':'三级'}[n]+'细分曲面']
 elif op=='SMOOTH':
  keys=['右键','平滑着色']
  hints=hints or ['在模型上点右键','选「平滑着色」']
 elif op=='MIRROR':
  # Retain both old forms; an explicit axis set uses the same native modifier.
  explicit=bool(args and args[0] in ('X','Y','Z','XY','XZ','YZ','XYZ'))
  axes=args[0] if explicit else 'X'
  merge=args[1:] if explicit else args
  if len(merge)>1 or (merge and (not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',merge[0])
      or not math.isfinite(float(merge[0])) or float(merge[0])<=0)):raise ValueError('invalid command or arguments: '+cmd)
  keys=['扳手','添加修改器','镜像']
  if explicit:
   detail='勾选 '+' / '.join(axes)+' 轴；'+('合并 '+merge[0]+' 米' if merge else '关闭合并（默认开）')
  else:
   detail='选镜像，只开 X 轴；'+('开启合并 '+merge[0]+' 米' if merge else '关闭合并（默认开）')
  hints=hints or ['打开修改器面板','点击「添加修改器」',detail]
  args=[axes,*merge]
 elif op=='ARRAY':
  # Fixed-count array: linear constant offset, radial rotation or spiral rotation+rise.
  def dec(x):return bool(re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',x)) and math.isfinite(float(x))
  def cnt(x):return x.isascii() and x.isdigit() and 2<=int(x)<=128
  linear=len(args)==3 and args[0] in ('X','Y','Z') and cnt(args[1]) and dec(args[2]) and float(args[2])!=0
  radial=len(args)==4 and args[0]=='RADIAL' and args[1] in ('X','Y','Z') and cnt(args[2]) and dec(args[3]) and float(args[3])!=0 and abs(float(args[3]))<=360
  spiral=len(args)==5 and args[0]=='SPIRAL' and args[1] in ('X','Y','Z') and cnt(args[2]) and dec(args[3]) and dec(args[4]) and float(args[3])!=0 and abs(float(args[3]))<=360 and float(args[4])!=0
  if not (linear or radial or spiral):
   raise ValueError('invalid command or arguments: '+cmd)
  if linear:
   keys=['扳手','添加修改器','阵列','固定数量','相对偏移','恒定偏移']
   hints=hints or ['打开修改器面板','点击「添加修改器」','选择阵列',
                   '数量 '+args[1]+'（含源件）','取消相对偏移',
                   '开；仅 '+args[0]+' '+args[2]+' 米；关合并']
  elif radial:
   keys=['扳手','添加修改器','阵列','数量 '+args[2],'物体偏移','空物体 '+args[1]+' '+args[3]+'°']
   hints=hints or ['打开修改器面板','点击「添加修改器」','选择阵列，数量 '+args[2]+'（含源件），关相对/恒定偏移',
                   '数量 '+args[2]+'（含源件）','勾选物体偏移并选「阵列轴心」',
                   '新建空物体轴心并绕 '+args[1]+' 轴旋转 '+args[3]+'°']
  else:
   keys=['扳手','添加修改器','阵列','数量 '+args[2],'物体偏移','空物体 '+args[1]+' '+args[3]+'°+'+args[4]+'m']
   hints=hints or ['打开修改器面板','点击「添加修改器」','选择阵列，数量 '+args[2]+'（含源件），关相对/恒定偏移',
                   '数量 '+args[2]+'（含源件）','勾选物体偏移并选「螺旋轴心」',
                   '新建空物体轴心：绕 '+args[1]+' 轴转 '+args[3]+'°，沿 '+args[1]+' 轴升 '+args[4]+' m']
 elif op=='SOLIDIFY':
  t=args[0] if args else '0.025'
  if len(args)>1 or not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',t) or float(t)<=0:raise ValueError('invalid command or arguments: '+cmd)
  args=[t]
  keys=['扳手','添加修改器','实体化']
  hints=hints or ['打开修改器面板','点击「添加修改器」','选实体化，厚度 '+t+' 米，偏移 0，勾选封边']
 elif op=='ROUND':
  w,n=args or ['0.08','4']
  if not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',w) or float(w)<=0 or not 1<=int(n)<=8:raise ValueError('invalid command or arguments: '+cmd)
  args=[w,n]
  keys=['扳手','添加修改器','倒角']
  hints=hints or ['打开修改器面板','点击「添加修改器」','倒角 '+w+' 米 '+n+' 段']
 elif op=='MODUP':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['拖动','细分曲面上移']
  hints=hints or ['抓住修改器右侧拖柄','拖到实体化上方']
 elif op in ('ECREASE','VCREASE'):
  v=args[0] if args else '1'
  if len(args)>1 or not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',v) or not 0<float(v)<=1:raise ValueError('invalid command or arguments: '+cmd)
  args=[v]
  if op=='ECREASE':
   keys=['Shift+E',v,'Enter']; hints=hints or ['边折痕','权重 '+v,'确认']
  else:
   keys=['F3','顶点折痕',v,'Enter']; hints=hints or ['打开搜索','输入 顶点折痕','权重 '+v,'确认']
 elif op=='SOFT':
  if len(args)!=4 or args[0]!='S' or args[1] not in ('X','Y','Z') or not all(re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',x) for x in args[2:]) or float(args[2])<=0 or float(args[3])<=0:raise ValueError('invalid command or arguments: '+cmd)
  keys=['O','S',args[1],args[2],'Enter']
  hints=hints or ['开启比例编辑（Smooth）','缩放','沿 '+args[1]+' 轴',f'缩放至 {float(args[2])*100:g}%，滚轮调半径 {args[3]} 米','确认']
 elif op=='CRAD':
  if len(args)!=1 or not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',args[0]) or float(args[0])<=0:raise ValueError('invalid command or arguments: '+cmd)
  keys=['F9','半径',args[0],'Enter']
  hints=hints or ['调整上一步操作','点选半径数值框','输入 '+args[0]+' 米','确认']
 elif op=='PIVOT':
  if len(args)!=1 or args[0] not in ('CURSOR','MEDIAN'):raise ValueError('invalid command or arguments: '+cmd)
  keys=['.',{'CURSOR':'3D 游标','MEDIAN':'中点'}[args[0]]]
  hints=hints or ['按句号打开变换轴心点菜单','选择「'+{'CURSOR':'3D 游标','MEDIAN':'中点'}[args[0]]+'」']
 elif op=='BEND':
  if len(args)!=2 or args[0] not in ('X','Y','Z') or not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',args[1]) or not -360<=float(args[1])<=360 or float(args[1])==0:raise ValueError('invalid command or arguments: '+cmd)
  keys=['扳手','添加修改器','简易变形','角度 '+args[1]]
  hints=hints or ['打开修改器面板','点击「添加修改器」','选简易变形，模式选弯曲','变形轴 '+args[0]+'，角度 '+args[1]+'°']
 elif op=='SPIN':
  number_re=r'-?[0-9]+(?:[.][0-9]+)?'
  if (len(args)!=6 or not re.fullmatch(number_re,args[0]) or not -360<=float(args[0])<=360 or float(args[0])==0
      or not args[1].isascii() or not args[1].isdigit() or not 1<=int(args[1])<=128
      or any(not re.fullmatch(number_re,x) or not math.isfinite(float(x)) for x in args[2:5])
      or args[5] not in ('X','Y','Z')):
   raise ValueError('invalid command or arguments: '+cmd)
  args=[args[0],str(int(args[1])),*args[2:]]
  center='('+', '.join(args[2:5])+')'
  keys=['F3','Spin','F9','Angle '+args[0]+'°','Steps '+args[1],
        'Center '+center,'Axis '+args[5],'关闭 Use Duplicates','Enter']
  hints=hints or ['打开搜索框','输入 Spin','设置上一步操作参数','角度 '+args[0]+'°',
                  '分段数 '+args[1],'中心 '+center,'旋转轴 '+args[5],
                  '关闭 Use Duplicates，生成连续四边面','确认旋转挤出']
 elif op=='MODAPPLY':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['Ctrl+A','应用修改器']
  hints=hints or ['鼠标悬停在刚添加的修改器上','按 Ctrl+A 应用，把变形落到网格']
 elif op in ('G','S','R','D','I','E'):
  axis=args[0] if len(args)==2 else ''
  if op=='I' and len(args)!=1:raise ValueError('invalid command or arguments: '+cmd)
  ok=len(args)==2 and (axis in ('X','Y','Z') or (op=='S' and axis in ('XY','XZ','YZ'))) or len(args)==1 and op in ('S','I')
  if not ok:raise ValueError('invalid command or arguments: '+cmd)
  if not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',args[-1]):raise ValueError('invalid command or arguments: '+cmd)
  val=float(args[-1])
  if not math.isfinite(val) or not val or (op=='S' and val<0):raise ValueError('invalid command or arguments: '+cmd)
  exclude=('X'+'Y'+'Z').replace(axis[0],'').replace(axis[-1],'') if axis in ('XY','XZ','YZ') else ''
  dup_key=('Alt+D' if linked else 'Shift+D') if op=='D' else op
  # 挤出是唯一「自带约束」的变换：E 之后模态已经锁在面法线上，再按轴键是解除而不是加约束
  # （真机实测 E, Z, -0.075 得到 -X 75 mm；E, Z, Z 或 E, Esc, G, Z 才得到 -Z 75 mm）。
  if op=='E':
   keys=['E','Esc','G',axis,args[-1],'Enter']
  else:
   keys=[dup_key,('Shift+'+exclude if exclude else axis),args[-1],'Enter'] if axis else [dup_key,*args,'Enter']
  action={'D':'关联复制并移动' if linked else '复制并移动','G':'移动','S':'缩放' if axis else '等比缩放','R':'旋转','I':'内插面','E':'挤出'}[op]
  if op=='S':amount=f'缩放至 {val*100:g}%'
  elif op=='R':amount=f'旋转 {val:g}°'
  elif op=='I':amount=f'宽度 {val:g} 米'
  else:amount='向'+dict(X='左右',Y='前后',Z='下上')[axis][int(val>0)]+f' {abs(val):g} 米'
  if op=='E' and not hints:
   hints=[action,'挤出后先取消默认的法线位移','移动','沿 '+axis+' 轴',amount,'确认']
  elif exclude:hints=hints or [action,'排除 '+exclude+' 轴，仅缩放 '+axis,amount,'确认']
  else:hints=hints or [action,*([('绕 ' if op=='R' else '沿 ')+axis+' 轴'] if axis else []),amount,'确认']
 elif op=='PS':
  if len(args)!=2 or any(not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',a) or float(a)<=0 for a in args):raise ValueError('invalid command or arguments: '+cmd)
  keys=['O','S',args[0],'Enter']
  hints=hints or ['开启比例编辑（Smooth）','等比缩放',f'缩放至 {float(args[0])*100:g}%，滚轮调半径 {args[1]} 米','确认']
 elif op=='SPLIT':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['P','分离','选中项']
  hints=hints or ['打开分离菜单','选「分离」','选「选中项」']
 elif op=='DEL':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['X','F']
  hints=hints or ['按 X 打开删除菜单','按 F 选「面」删除选中面']
 elif op=='FILL':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['F']
  hints=hints or ['按 F，把选中的闭合边界环填成一个面']
 elif op=='DELETE_FACE':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['X','仅面']
  hints=hints or ['按 X 打开删除菜单','选「仅面」，只删面、保留边环']
 elif op=='BRIDGE':
  if args:raise ValueError(cmd)
  keys=['Ctrl+E','桥接循环边']
  hints=hints or ['按 Ctrl+E 打开边菜单','选「桥接循环边」，把两组边界环连成连续拓扑']
 elif op=='MAT':
  if len(args)!=1:raise ValueError('invalid command or arguments: '+cmd)
  slot,name=material_ref(args[0],cmd);args=[str(slot)]
  material_meta={'name':name,'palette':slot,'slot':slot}
  keys=['材质属性',name,'指定']
  hints=hints or ['材质「'+name+'」（槽 '+str(slot)+'）·打开材质属性','选「'+name+'」材质槽','点「指定」']
 elif op in ('MATNEW','MATCOLOR','MATPROP'):
  if len(args)!=1:raise ValueError('invalid command or arguments: '+cmd)
  slot,name=material_ref(args[0],cmd);args=[str(slot)]
  material_meta={'name':name,'palette':slot,'slot':slot}
  if op=='MATPROP':
   m=materials[slot]
   if 'roughness' not in m or 'metallic' not in m:raise ValueError('MATPROP needs materials[slot].roughness and metallic')
   rough=f'{float(m["roughness"]):g}';metal=f'{float(m["metallic"]):g}'
   keys=['粗糙度',rough,'金属度',metal,'确认']
   hints=hints or ['材质「'+name+'」（槽 '+str(slot)+'）·点「粗糙度」数值框','输入 '+rough,'点「金属度」数值框','输入 '+metal,'确认']
  elif op=='MATNEW':
   keys=['材质属性','新建',name]
   hints=hints or ['打开材质属性（槽 '+str(slot)+'）','点「新建」','把材质命名为「'+name+'」']
  else:
   hexcode='#%02X%02X%02X'%tuple(round(max(0,min(1,c))*255) for c in materials[slot]['color'])
   keys=['基础色',hexcode,'确认']
   hints=hints or ['材质「'+name+'」（槽 '+str(slot)+'）·点「基础色」色块','十六进制输入 '+hexcode,'确认']
 elif op=='PICK':
  if len(args)!=1:raise ValueError('invalid command or arguments: '+cmd)
  keys=['选择',args[0]]
  hints=hints or ['在视口中点选物体',args[0]+' 成为活动物体']
 elif op=='WIRE':
  if args:raise ValueError('invalid command or arguments: '+cmd)
  keys=['Shift+Alt+Z']
  hints=hints or ['叠加线框检查布线']
 elif op in ('SOLID','BEVMOD','SUBLEVEL','LINKMAT','TS','CREASE','RING','FLOOP','FADD','DUPE','SEP','PG','PGF'):
  if op=='SOLID':
   if not 1<=len(args)<=2 or not all(re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',a) for a in args) or float(args[0])<=0:raise ValueError('invalid command or arguments: '+cmd)
   args=[args[0],args[1] if len(args)>1 else '-1']
   keys=['添加修改器','生成','实体化']
   hints=hints or ['打开修改器菜单','展开「生成」','实体化：厚度 '+args[0]+' 米，偏移 '+args[1]+'，勾选封边']
  elif op=='BEVMOD':
   if len(args)!=3 or any(not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',a) for a in args) or float(args[0])<=0 or not 1<=int(args[1])<=12 or not 0<float(args[2])<=90:raise ValueError('invalid command or arguments: '+cmd)
   keys=['添加修改器','生成','倒角']
   hints=hints or ['打开修改器菜单','展开「生成」','倒角：宽度 '+args[0]+' 米，段数 '+args[1]+'，角度 '+args[2]+'°']
  elif op=='SUBLEVEL':
   if len(args)!=1 or args[0] not in ('1','2','3'):raise ValueError('invalid command or arguments: '+cmd)
   keys=['视图层级',args[0]]
   hints=hints or ['找到细分曲面修改器','视图层级调到 '+args[0]]
  elif op=='LINKMAT':
   if len(args)>1:raise ValueError('invalid command or arguments: '+cmd)
   if args:
    slot,name=material_ref(args[0],cmd)
   else:
    if len(materials)<2:raise ValueError('invalid command or arguments: '+cmd)
    slot,name=1,materials[1]['name']
   args=[str(slot)]
   material_meta={'name':name,'palette':slot,'slot':slot}
   keys=['Ctrl+L','关联材质']
   hints=hints or ['先选目标物体，再 Shift 加选源物体','把源物体的「'+name+'」（槽 '+str(slot)+'）共享给目标物体']
  elif op in ('TS','CREASE'):
   if len(args)!=1 or not re.fullmatch(r'[0-9]+(?:[.][0-9]+)?',args[0]) or not 0<=float(args[0])<=1:raise ValueError('invalid command or arguments: '+cmd)
   keys=['Shift+Alt+S' if op=='TS' else 'Shift+E',args[0],'Enter']
   hints=hints or [('启动球形化' if op=='TS' else '启动边折痕'),('球形化系数 ' if op=='TS' else '折痕权重 ')+args[0],'确认']
  elif op in ('RING','FLOOP','FADD'):
   if args:raise ValueError('invalid command or arguments: '+cmd)
   keys=presets[op][0].split();hints=hints or presets[op][1]
  elif op=='DUPE':
   if args:raise ValueError('invalid command or arguments: '+cmd)
   keys=['Shift+D','右键取消移动']
   hints=hints or ['启动复制并移动','右键取消位移，保留副本']
  elif op=='SEP':
   if args:raise ValueError('invalid command or arguments: '+cmd)
   keys=['P','分离','选中项']
   hints=hints or ['打开分离菜单','选「分离」','选「选中项」']
  elif op=='PG':
   if len(args)!=3 or args[0] not in ('X','Y','Z') or any(not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',a) for a in args[1:]) or not float(args[1]) or float(args[2])<=0:raise ValueError('invalid command or arguments: '+cmd)
   keys=['O','G',args[0],args[1],'Enter']
   move={'X':('左移 ','右移 '),'Y':('前移 ','后移 '),'Z':('下移 ','上移 ')}[args[0]][int(float(args[1])>0)]
   hints=hints or ['开启比例编辑（Smooth）','移动选中顶点','沿 '+args[0]+' 轴，滚轮调半径 '+args[2]+' 米',move+str(abs(float(args[1])))+' 米','确认']
  elif op=='PGF':
   if len(args)!=2 or any(not re.fullmatch(r'-?[0-9]+(?:[.][0-9]+)?',a) for a in args) or not float(args[0]) or float(args[1])<=0:raise ValueError('invalid command or arguments: '+cmd)
   keys=['O','Alt+S',args[0],'Enter']
   dirn='外推' if float(args[0])>0 else '内收'
   hints=hints or ['开启比例编辑（Smooth）','沿法向推挤选中顶点',dirn+' '+str(abs(float(args[0])))+' 米，滚轮调半径 '+args[1]+' 米','确认']
 else:raise ValueError('invalid command or arguments: '+cmd)
 if not hints or len(hints)!=len(keys):raise ValueError('Check hints: '+cmd)
 view=row.get('view')
 if view is None and op in ('TOP','FRONT'):view=[0,90] if op=='TOP' else [0,0]
 out=dict(expect=expect,near=row.get('near'),axis=row.get('axis'),normal=row.get('normal'),normal_tol=row.get('normal_tol',0.999),boundary=bool(row.get('boundary',False)),where=row.get('where'),every=row.get('every',1),segments=row.get('vertices',32),vertices_given='vertices' in row,cuts=int(args[0]) if op=='CUT' else row.get('cuts',1),keys=' → '.join(keys),title=title,op=op,args=args,hints=hints,narration=narration,linked=linked,name=row.get('object',''),chapter=r,view=view)
 if material_meta is not None:out['material']=material_meta
 return out
def duration(op):return {"CUT":3.2,"LOOP":2.6,"BEVEL":4,"CLEAR":2.4,"SUB":2.6,"SMOOTH":2.6,
 "ARRAY":3.2,"PS":3.2,"SPLIT":3.8,"SOLID":3.2,"MAT":2.8,"MATPROP":3.2,"PICK":2.4,"WIRE":3.2,
 "TS":2.8,"CREASE":2.8,"PG":3.4,"PGF":3.4,"RING":2.6,"FLOOP":2.6,"FADD":2.6,"DUPE":2.8,"SEP":3.8,
 "SUBLEVEL":2.4,"BEVMOD":3.2,"LINKMAT":2.6,"DEL":2.6,"FILL":2.8,"DELETE_FACE":2.8,"BRIDGE":2.8,"PIVOT":2.4,"BEND":3.0,"SPIN":4.4,"MODAPPLY":2.8}.get(op,2)
def number(v):return not isinstance(v,bool) and isinstance(v,(int,float)) and math.isfinite(v)
def vector3(v):return isinstance(v,list) and len(v)==3 and all(number(x) for x in v)
def axis(v):return isinstance(v,str) and v in ('X','Y','Z')
# 章节级几何结果检查：在章节最后一步之后，用 Blender 求值后网格（世界坐标）验证包围盒、对称性、收腰比例与燕尾缺口。
for c,ch in enumerate(R):
 exp=ch.get('expect')
 if exp is None:continue
 try:
  if not isinstance(exp,dict) or not exp:raise ValueError('must map object names to checks')
  for name,spec in exp.items():
   if not isinstance(name,str) or not name or not isinstance(spec,dict) or not spec:raise ValueError('each object needs a non-empty check')
   unknown=set(spec)-{'size','center','tol','about','symmetric','waist','notch','topology','modifiers','rays','form','frame'}
   if unknown:raise ValueError('unsupported field '+', '.join(sorted(unknown)))
   if 'frame' in spec:
    fr=spec['frame']
    if not isinstance(fr,dict) or set(fr)!={'origin','axes'}:raise ValueError('frame needs origin and axes')
    if not vector3(fr['origin']):raise ValueError('frame.origin must be three numbers')
    axes=fr['axes']
    if not isinstance(axes,list) or len(axes)!=3 or any(not vector3(a) for a in axes):raise ValueError('frame.axes must contain three 3-vectors')
    for i in range(3):
     if abs(sum(x*x for x in axes[i])-1)>1e-3:raise ValueError('frame.axes must be unit vectors')
     for j in range(i+1,3):
      if abs(sum(a*b for a,b in zip(axes[i],axes[j])))>1e-3:raise ValueError('frame.axes must be orthogonal')
   if 'size' in spec and (not vector3(spec['size']) or any(x<0 for x in spec['size']) or not any(x>0 for x in spec['size'])):raise ValueError('size must be three non-negative numbers with at least one positive extent')
   if 'center' in spec and not vector3(spec['center']):raise ValueError('center must be three numbers')
   if 'about' in spec and not vector3(spec['about']):raise ValueError('about must be three numbers')
   if 'tol' in spec and (not number(spec['tol']) or spec['tol']<=0):raise ValueError('tol must be a positive number')
   if 'symmetric' in spec and (not isinstance(spec['symmetric'],list) or not spec['symmetric'] or any(not axis(a) for a in spec['symmetric'])):raise ValueError('symmetric must list X, Y or Z')
   if 'topology' in spec:
    topo=spec['topology']
    if not isinstance(topo,dict) or not topo:raise ValueError('topology must be a non-empty object')
    unknown_t=set(topo)-{'components','boundaries','euler','nonmanifold_edges','degenerate_faces','self_intersections','orientation_conflicts'}
    if unknown_t:raise ValueError('unsupported topology field '+', '.join(sorted(unknown_t)))
    for key,value in topo.items():
     if isinstance(value,bool) or not isinstance(value,int):raise ValueError('topology.'+key+' must be an integer')
     if key=='components' and value<1:raise ValueError('topology.components must be at least 1')
     if key in ('boundaries','nonmanifold_edges','degenerate_faces','self_intersections','orientation_conflicts') and value<0:raise ValueError('topology.'+key+' must be non-negative')
   if 'modifiers' in spec:
    mods=spec['modifiers']
    if not isinstance(mods,list) or any(not isinstance(m,str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*',m) for m in mods):raise ValueError('modifiers must list modifier type names')
   if 'rays' in spec:
    rays=spec['rays']
    if not isinstance(rays,list) or not rays:raise ValueError('rays must be a non-empty list')
    for ray in rays:
     if not isinstance(ray,dict) or not {'from','dir','hits'}<=set(ray) or set(ray)-{'name','from','dir','hits','tol'}:raise ValueError('ray needs from, dir, hits and optional name, tol')
     if 'name' in ray and (not isinstance(ray['name'],str) or not ray['name']):raise ValueError('ray name must be non-empty text')
     if not vector3(ray['from']) or not vector3(ray['dir']) or sum(x*x for x in ray['dir'])<=0:raise ValueError('ray from/dir must be three numbers and dir non-zero')
     if not isinstance(ray['hits'],list) or any(not number(d) or d<0 for d in ray['hits']):raise ValueError('ray hits must list non-negative distances')
     if 'tol' in ray and (not number(ray['tol']) or ray['tol']<=0):raise ValueError('ray tol must be positive')
   if 'form' in spec:
    form=spec['form']
    if not isinstance(form,dict) or not form or set(form)-{'roundness','smooth'}:raise ValueError('form must contain roundness and/or smooth')
    if 'roundness' in form:
     items=form['roundness']
     if not isinstance(items,list) or not items:raise ValueError('form.roundness must be a non-empty list')
     for item in items:
      if not isinstance(item,dict) or not {'axis','at','max'}<=set(item) or set(item)-{'axis','at','max','name'}:raise ValueError('form.roundness needs axis, at, max and optional name')
      if not axis(item['axis']) or not number(item['at']) or not number(item['max']) or item['max']<=0:raise ValueError('form.roundness needs axis X/Y/Z, at number, positive max')
      if 'name' in item and (not isinstance(item['name'],str) or not item['name']):raise ValueError('form.roundness name must be non-empty text')
    if 'smooth' in form:
     items=form['smooth']
     if not isinstance(items,list) or not items:raise ValueError('form.smooth must be a non-empty list')
     for item in items:
      if not isinstance(item,dict) or not {'box','max_dihedral'}<=set(item) or set(item)-{'box','max_dihedral','name'}:raise ValueError('form.smooth needs box, max_dihedral and optional name')
      box=item['box']
      if not isinstance(box,list) or len(box)!=6 or any(not number(v) for v in box) or any(box[i]>=box[i+3] for i in range(3)):raise ValueError('form.smooth box must be [xmin,ymin,zmin,xmax,ymax,zmax] with min < max')
      if not number(item['max_dihedral']) or not 0<item['max_dihedral']<=180:raise ValueError('form.smooth max_dihedral must be in (0, 180]')
      if 'name' in item and (not isinstance(item['name'],str) or not item['name']):raise ValueError('form.smooth name must be non-empty text')
   for key in ('waist','notch'):
    if key in spec:
     sub=spec[key]
     allowed={'across','along','ratio' if key=='waist' else 'depth','tol'}|({'center'} if key=='notch' else set())|({'at'} if key=='waist' else set())
     if not isinstance(sub,dict) or set(sub)-allowed:raise ValueError(key+' has invalid fields')
     if not axis(sub.get('across')) or not axis(sub.get('along')) or sub.get('across')==sub.get('along'):raise ValueError(key+' needs two different axes')
     value=sub.get('ratio' if key=='waist' else 'depth')
     if not number(value) or value<=0:raise ValueError(key+' needs a positive '+( 'ratio' if key=='waist' else 'depth'))
     if 'tol' in sub and (not number(sub['tol']) or sub['tol']<=0):raise ValueError(key+'.tol must be positive')
     if 'center' in sub and not number(sub['center']):raise ValueError('notch.center must be a number')
     if 'at' in sub and not number(sub['at']):raise ValueError('waist.at must be a number')
 except ValueError as exc:
  raise ValueError(f'Invalid chapter {c+1} expect: {exc}') from exc
for c,ch in enumerate(R):
 if isinstance(ch,dict) and 'relations' in ch:
  from assembly_contract import validate_relations
  try:
   validate_relations(ch.get('relations'))
  except ValueError as exc:
   raise ValueError(f'Invalid chapter {c+1} relations: {exc}') from exc
for r,ch in enumerate(R):
 if not isinstance(ch,dict):
  raise ValueError(f'Invalid chapter {r+1}: each chapter must be an object')
 steps=ch.get('steps')
 if not isinstance(steps,list):
  raise ValueError(f'Invalid chapter {r+1}: "steps" must be a list')
 offsets.append(len(S))
 for row in steps:
  try:
   step=compile_step(row,r)
  except (ValueError, KeyError, TypeError) as exc:
   raise ValueError(f'Invalid step {len(S)+1} (chapter {r+1}): {exc}') from exc
  starts.append(1.1+sum(duration(x["op"]) for x in S)+.8*r)
  S.append(step)
if not S or S[0]['op'] not in primitives:
 raise ValueError('Start with ADD, CYL, TOR or CIRC' + (f" (step 1: {S[0]['title']})" if S else ''))
for i,st in enumerate(S):
 if st['op']=='RAD' and (i==0 or S[i-1]['op']!='TOR'):
  raise ValueError(f"RAD needs TOR immediately before it (step {i+1}: {st['title']})")
 if st['op']=='CRAD' and (i==0 or S[i-1]['op']!='CIRC'):
  raise ValueError(f"CRAD needs CIRC immediately before it (step {i+1}: {st['title']})")
 if st['op']=='CRAD' and not st.get('vertices_given') and i and S[i-1]['op']=='CIRC':
  st['segments']=S[i-1]['segments']  # CRAD rebuilds the circle in F9; keep the CIRC vertex count unless overridden
editing=False
free=('G','S','R','TOP','FRONT','MAT','MATNEW','MATCOLOR','MATPROP','PICK','WIRE','SOLID','SUBLEVEL','BEVMOD','LINKMAT','PIVOT','BEND','MODAPPLY')
for i,step in enumerate(S):
 op=step['op']
 # TAB..EXIT 成对；G/S/R 两种模式都可用（裙课的编辑模式子集缩放）；TOP/FRONT 只切视角
 step['in_edit']=editing or op=='TAB'
 if (op in edit_ops and op!='TAB')!=editing and op not in free:
  raise ValueError(f'Check edit mode before {op} (step {i+1}: {step["title"]})')
 if op in ('PICK','WIRE','SOLID','SUB','SMOOTH','SUBLEVEL','BEVMOD','LINKMAT','APPLY','BEND','MODAPPLY') and editing:
  raise ValueError(f'{op} needs Object Mode (step {i+1}: {step["title"]})')
 if op=='TAB':editing=True
 if op in ('EXIT','SPLIT'):editing=False
if editing:raise ValueError(f'Finish with EXIT (step {len(S)}: {S[-1]["title"]} is still in edit mode)')
end=starts[-1]+2
def ease(t):
 t=max(0,min(1,t));return t*t*(3-2*t)
