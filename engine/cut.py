import hashlib, time
from lesson_ir import sample
from film import *
import perf
import theme
THEME=theme.active(course=L.get('theme'))
C=THEME['colors']
ink=C['background'];panel=C['panel'];aqua=C['primary'];dim=C['secondary'];paper=C['text'];amber=C['accent']
rule=C['rule'];cap_done=C['cap_done'];cap_next=C['cap_next'];cap_press=C['cap_press'];cap_idle=C['cap_idle']
cap_underline=C['cap_underline'];on_accent=C['on_accent'];KEY_RADIUS=THEME['shape']['key_radius']
from timeline import *
from pointer import pointer, viewtime
from op_hud import draw as draw_op_hud
labels=[step['hints'] for step in S]
_CUSTOM_FONT=any(os.environ.get('MOTION_STUDIO_FONT'+suffix) for suffix in ('','_BOLD','_INDEX'))
def draw(im,x0=0):
 d=ImageDraw.Draw(im)
 def tx(x,y,st,n=20,col=paper,anchor='lm',b=True):
  d.text((x-x0,y),st,fill=col,font=font(n,b),anchor=anchor)
 def box(x,y,w,h,col,r=0):
  d.rounded_rectangle((x-x0,y,x+w-x0,y+h),r,fill=col)
 return d,tx,box
_,_,final,_final_blobs,_final_names=data(end)
_final_pts=np.vstack(final)[:,:3] if final else np.zeros((0,3))
_final_tints=[np.array(L.get('colors',{}).get(name,L['color']),float) for name in _final_names]
_final_mats=[m['color'] for m in L.get('materials',[])]
@functools.lru_cache(maxsize=1)
def _hero_gradient():
 grad=Image.new('L',(360,810));dr=ImageDraw.Draw(grad)
 for j in range(360):dr.line((j,0,j,810),fill=round(255*(1-ease(j/360))))
 return grad

@functools.lru_cache(maxsize=512)
def _text_width(face,text):
 return face.getlength(text)

def hero(t,ending=False):
 perf.inc('cut.hero')
 u=ease(t/(3.3 if ending else 2.65))
 start,stop,height=L.get('hero',[15,45,22])
 az=radians(start+(stop-start)*(1-u if ending else u));el=radians(height+4*(u if ending else 1-u))
 c,s=cos(az),sin(az);h,g=sin(el),cos(el)
 right,up,eye=(c,s,0),(-s*h,c*h,g),(s*g,-c*g,h)
 points=_final_pts@np.array([right,up]).T
 lo,hi=points.min(0),points.max(0)
 zoom=min(np.array([710,605])/(hi-lo))*(.95+.05*u)
 origin=np.array([520,405])-zoom*(lo+hi)*[.5,-.5]
 style=2 if L.get('material')=='glaze' else 3
 im=gpu.render(final,right,up,eye,origin,zoom,L['color'],style,0,1,_final_blobs,_final_tints,_final_mats,fabric=L.get('material')=='fabric',reuse_live=True,defer_depth=True)
 canvas=Image.new('RGB',(1440,810),ink);canvas.paste(im,(480,0))
 canvas.paste(ink,(480,0,840,810),_hero_gradient())
 d,tx,box=draw(canvas);y=round(14*(1-ease(t/.58)))
 box(82,124,42,5,aqua)
 tx(82,173,'BLENDER    /    建模练习     '+L.get('number','01'),22,aqua)
 tx(76,314+y,L['title'],min(115,540//len(L['title'])))
 tx(82,435+y,L.get('subtitle','从基础几何体开始') if not ending else L.get('closing','建模完成'),38)
 tx(84,519,'跟着亮起的按键操作' if not ending else L.get('summary','按 Tab 查看模型网格'),22,dim,b=False)
 tx(84,694,f'{len(S)} 步     ·     从空场景开始' if not ending else '材质为效果预览，工程保留白模',19,dim,b=False)
 return canvas
@functools.lru_cache(maxsize=2)
def viewport(t,view):
 return frame(t,view)

def _draw_lesson_panel(im,i,active,dy,value,x0,progress=None):
 d,tx,box=draw(im,x0)
 box(960,0,480,810,panel)
 st=S[i];op=st['op'];r=st['chapter']
 tx(1002,85,L['title']+'    /    '+R[r]['title'],19,aqua)
 tx(1396,85,f'{i+1:02}  /  {len(S)}',19,dim,'rm')
 box(1002,119,394,3,rule)
 if progress is not None:box(1002,119,progress,3,aqua)
 tx(1000,201,st['title'],39)
 keys=st['keys'].replace('Enter','回车').replace('单击顶点','左键').replace('单击边','左键').replace('单击面','左键').split(' → ')
 for j,(key,label) in enumerate(zip(keys,labels[i])):
  y=322+j*108
  if op=='BEVEL' and j==1:key='滚轮至 '+key[:-1]+' 段'
  lit=j==active;past=j<active
  offset=dy if lit else 0
  if lit and st['keys'].endswith('Enter') and j==len(keys)-2:
   key=value
   if key!=st['keys'].split(' → ')[j]:
    label='目标  '+st['keys'].split(' → ')[j]
  box(1001,y-35,151,76,cap_press if lit else cap_done,KEY_RADIUS)
  box(1001,y-36+offset,151,71,amber if lit else cap_idle,KEY_RADIUS)
  tx(1077,y+offset,key, min(34,int(131*30/_text_width(font(30),key))),on_accent if lit else aqua if past else dim,'mm')
  if lit and st['keys'].endswith('Enter') and j==len(keys)-2:
   right=1077+_text_width(font(34),key)/2
   box(right-_text_width(font(34),key[-1]),y+23+offset,_text_width(font(34),key[-1]),3,cap_underline,1)
  tx(1174,y,label,min(23,int(231*23/_text_width(font(23),label))),paper if lit else dim,b=lit)
  if past:d.line([(978-x0,y),(984-x0,y+6),(994-x0,y-6)],aqua,3)

@functools.lru_cache(maxsize=2)
def _lesson_panel(i,active,dy,value):
 # Subtitle/key layout depends on the teaching cue, not on camera or progress.
 # The caller pastes this read-only right pane before drawing dynamic overlays.
 im=Image.new('RGB',(480,810),panel)
 _draw_lesson_panel(im,i,active,dy,value,960)
 return im

def shot(t):
 perf.inc('cut.shot')
 if t<intro:return hero(t)
 if t>=last:return hero(t-last,True)
 moment=sample(round(t*FPS))
 i,f,cue,q=moment.step,moment.local,moment.cue,moment.phase
 st=S[i];op=st['op']
 active=cue.row if cue else -1
 dy=round(5*max(0,1-(f-cue.frame)/5)) if cue else 0
 im=viewport(moment.scene_time,viewtime(i,f,q)).copy()
 value=cue.text if cue else ''
 progress=round(394*(i+f/FPS/lengths[i])/len(S))
 if _CUSTOM_FONT:
  # An arbitrary font may paint past the pane edge; keep its original canvas.
  _draw_lesson_panel(im,i,active,dy,value,0,progress)
 else:
  im.paste(_lesson_panel(i,active,dy,value),(960,0))
 d,tx,box=draw(im)
 if not _CUSTOM_FONT:box(1002,119,progress,3,aqua)
 if op in primitives and active in (0,1):
  x=110 if op=='TOR' else 279
  box(x,265,193,114,'#1b1d21',9)
  tx(x+18,293,'添加',18,dim)
  box(x+6,320,180,45,'#37699d',5)
  tx(x+18,342,'网格                   ›',21)
  if active==1:
   box(x+196,314,165,57,'#1b1d21',7)
   box(x+202,320,153,45,'#37699d',4)
   tx(x+220,342,primitives[op],21)
 if op=='APPLY' and active==0:
  box(358,266,218,151,'#1b1d21',8)
  tx(380,290,'应用',18,dim)
  tx(380,323,'位置',18,paper)
  tx(380,353,'旋转',18,paper)
  box(364,370,206,39,'#37699d',5)
  tx(380,390,'缩放',20,paper)
 if op=='RAD' and 0<=active<3:
  box(30,570,289,167,'#1b1d21',9)
  tx(48,600,'添加圆环',20)
  for j,(name,value) in enumerate([('主半径','1 m'),('次半径','0.25 m' if active<2 else cue.text)]):
   y=650+50*j
   tx(48,y,name,19,dim)
   box(135,y-20,165,40,'#37699d' if j and active else '#373a41',6)
   tx(217,y,value,20,paper,'mm')
 if op=='CRAD' and 0<=active<3:
  box(30,540,289,207,'#1b1d21',9)
  tx(48,570,'添加圆环',20)
  for j,(name,value) in enumerate([('顶点数量','32'),('半径','1 m' if active<2 else cue.text),('填充类型','无')]):
   y=620+50*j
   tx(48,y,name,19,dim)
   box(135,y-20,165,40,'#37699d' if j==1 and active>=1 else '#373a41',6)
   tx(217,y,value,20,paper,'mm')
 if op=='CHECKER' and 0<=active<2:
  box(300,150,430,96 if active==0 else 170,'#1b1d21',9)
  tx(318,176,'搜索',17,dim)
  box(308,192,414,44,'#373a41',6)
  if active>=1:
   tx(322,214,cue.text,21,paper)
   box(308,242,414,44,'#37699d',5)
   tx(322,264,'间隔式弃选',21,paper)
   tx(730,264,'Checker Deselect',16,dim,'rm')
   tx(318,306,'中文版也可能显示为「间隔弃选」',15,dim)
 draw_op_hud(im,i,f,cue,st)
 pointer(im,i,f)
 return im
@functools.lru_cache(maxsize=2)
def _transition_anchor(t):
 # Blends create new images; the two anchors stay read-only within this course run.
 return shot(t)

def movie_frame(n):
 t=n/30;im=shot(t)
 if intro-.16<t<intro:im=Image.blend(im,_transition_anchor(intro),ease((t-intro+.16)/.16))
 if last-.24<t<last:im=Image.blend(im,_transition_anchor(last),ease((t-last+.24)/.24))
 return im

if __name__=='__main__':
 print(at,last,total,flush=True)
 times=sys.argv[2:]
 if times and times[0]=='--movie-frames':
  dest=Path(times[1])
  frames=[int(n) for n in times[2:]]
  if any(not 0<=n<round(total*30) for n in frames):
   raise SystemExit(f'Movie frame out of range (0–{round(total*30)-1})')
  sizes=[]
  for n in frames:
   start=time.perf_counter()
   im=movie_frame(n)
   drawn=time.perf_counter()
   name=f'frame-{n:06d}.png'
   im.save(dest/name)
   sizes.append(dict(frame=n,file=name,render_ms=round((drawn-start)*1000,3),
                     png_ms=round((time.perf_counter()-drawn)*1000,3),
                     rgb_sha256=hashlib.sha256(im.tobytes()).hexdigest()))
  (dest/'frames.json').write_text(json.dumps(dict(fps=FPS,renderer=gpu.ctx.info['GL_RENDERER'],
     output_size=[1440,810],frames=sizes),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  raise SystemExit(0)
 if times==['samples']:
  times=[1,*[at[i]+lengths[i]-.6 for i in range(len(S))],last+1]
 for j,t in enumerate(times):shot(float(t)).resize((864,486)).save(f'frame-{j:02}.png')
