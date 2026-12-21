from film import *
ink='#0c1419';panel='#121d23';aqua='#79e3d1';dim='#9bafb6';paper='#f4f7f5';amber='#ffb460'
from timeline import *
from pointer import pointer, viewtime
labels=[
['打开添加菜单','展开网格','选圆柱体'],
['移动','沿竖直方向','向上 1 米','确认'],
['进入编辑模式'],
['主键盘 · 点选择','点杯口的一个顶点'],
['主键盘 · 边选择','点两点间的短边'],
['主键盘 · 面选择','点顶面中央'],
['内插面','宽度 0.1 米','确认'],
['挤出','沿竖直方向','向下 1.8 米','确认'],
['切换到边选择','取消全选'],
['悬停在外壁竖边上','确认黄色预览线','让切线留在正中'],
['按住 Alt 点外沿横边'],
['启动倒角','移动鼠标后滚动','宽度 0.06 米','确认'],
['取消选择，看三排面'],
['退出编辑模式'],
['打开添加菜单','展开网格','选圆环'],
['调整上一步操作','点选数值框','输入 0.2 米','确认'],
['移动','沿 X 轴','向右 2.3 米','确认'],
['旋转','绕 X 轴','旋转 90°','确认'],
['等比缩放','缩到原来的 55%','确认'],
['移动','沿竖直方向','向上 1 米','确认'],
['移动','沿 X 轴','向左 0.82 米','确认']]
def draw(im):
 d=ImageDraw.Draw(im)
 def tx(x,y,st,n=20,col=paper,anchor='lm',b=True):
  d.text((x,y),st,fill=col,font=font(n,b),anchor=anchor)
 def box(x,y,w,h,col,r=0):
  d.rounded_rectangle((x,y,x+w,y+h),r,fill=col)
 return d,tx,box
final=data(end)[2]
def hero(t,ending=False):
 u=ease(t/(3.3 if ending else 2.65))
 az=radians(28-27*u if ending else -8+26*u);el=radians(19+9*u if ending else 28-7*u)
 c,s=cos(az),sin(az);h,g=sin(el),cos(el)
 zoom=221-11*u if ending else 206+16*u
 im=gpu.render(final,(c,s,0),(-s*h,c*h,g),(s*g,-c*g,h),(400,394+zoom*g),zoom,(.2,.6,.6),2,0,1,[])
 canvas=Image.new('RGB',(1440,810),ink);canvas.paste(im,(480,0))
 grad=Image.new('L',(360,810));dr=ImageDraw.Draw(grad)
 for j in range(360):dr.line((j,0,j,810),fill=round(255*(1-ease(j/360))))
 canvas.paste(ink,(480,0,840,810),grad)
 d,tx,box=draw(canvas);y=round(14*(1-ease(t/.58)))
 box(82,124,42,5,aqua)
 tx(82,173,'BLENDER    /    建模练习     01',22,aqua)
 tx(76,314+y,'陶瓷杯',115)
 tx(82,435+y,'从圆柱开始建模' if not ending else '杯口与杯把完成',38)
 tx(84,519,'跟着亮起的按键操作' if not ending else '杯身与杯把为两个独立物体',22,dim,b=False)
 tx(84,694,'21 步     ·     从空场景开始' if not ending else '釉色为效果预览，工程保留白模',19,dim,b=False)
 return canvas
@functools.lru_cache(maxsize=2)
def viewport(t,view):
 return frame(t,view)

def shot(t):
 if t<intro:return hero(t)
 if t>=last:return hero(t-last,True)
 i=max(j for j,b in enumerate(starts12) if b<=round(t*FPS))
 st=S[i];op=st['op'];r=st['chapter']
 f=round(t*FPS)-starts12[i]
 elapsed=f/FPS
 cue,q=state(i,f)
 im=viewport(starts[i]+q*duration(op)/2,viewtime(i,f,q)).copy();d,tx,box=draw(im)
 box(960,0,480,810,panel)
 tx(1002,85,'陶瓷杯    /    '+R[r]['title'],19,aqua)
 tx(1396,85,f'{i+1:02}  /  21',19,dim,'rm')
 box(1002,119,394,3,'#32424a')
 box(1002,119,round(394*(i+elapsed/lengths[i])/21),3,aqua)
 tx(1000,201,st['title'],39)
 keys=st['keys'].replace('Enter','回车').replace('3段','滚轮至 3 段').replace('单击顶点','左键').replace('单击边','左键').replace('单击顶面','左键').split(' → ')
 active=cue.row if cue else -1
 for j,(key,label) in enumerate(zip(keys,labels[i])):
  y=322+j*108
  lit=j==active;past=j<active
  dy=round(5*max(0,1-(f-cue.frame)/5)) if lit else 0
  if lit and st['keys'].endswith('Enter') and j==len(keys)-2:
   key=cue.text
   if key!=st['keys'].split(' → ')[j]:
    label='目标  '+st['keys'].split(' → ')[j]
  box(1001,y-35,151,76,'#865b33' if lit else '#19272e',12)
  box(1001,y-36+dy,151,71,amber if lit else '#24343c',12)
  tx(1077,y+dy,key, min(34,int(131*30/font(30).getlength(key))),ink if lit else aqua if past else dim,'mm')
  if lit and st['keys'].endswith('Enter') and j==len(keys)-2:
   right=1077+font(34).getlength(key)/2
   box(right-font(34).getlength(key[-1]),y+23+dy,font(34).getlength(key[-1]),3,'#79451e',1)
  tx(1174,y,label,min(23,int(231*23/font(23).getlength(label))),paper if lit else dim,b=lit)
  if past:d.line([(978,y),(984,y+6),(994,y-6)],aqua,3)
 if op in ('CYL','TOR') and active in (0,1):
  x=110 if op=='TOR' else 279
  box(x,265,193,114,'#1b1d21',9)
  tx(x+18,293,'添加',18,dim)
  box(x+6,320,180,45,'#37699d',5)
  tx(x+18,342,'网格                   ›',21)
  if active==1:
   box(x+196,314,165,57,'#1b1d21',7)
   box(x+202,320,153,45,'#37699d',4)
   tx(x+220,342,'圆柱体' if op=='CYL' else '圆环',21)
 if op=='RAD' and 0<=active<3:
  box(30,570,289,167,'#1b1d21',9)
  tx(48,600,'添加圆环',20)
  for j,(name,value) in enumerate([('主半径','1 m'),('次半径','0.25 m' if active<2 else cue.text)]):
   y=650+50*j
   tx(48,y,name,19,dim)
   box(135,y-20,165,40,'#37699d' if j and active else '#373a41',6)
   tx(217,y,value,20,paper,'mm')
 pointer(im,i,f)
 return im
if __name__=='__main__':
 print(at,last,total,flush=True)
 for t in sys.argv[2:]:shot(float(t)).resize((864,486)).save(t+'.png')

