import os
import hashlib, time
from lesson_ir import sample
import director
director.apply()
from film import *
import perf
import theme
import render_plan
THEME=theme.active(course=L.get('theme'))
C=THEME['colors']
ink=C['background'];panel=C['panel'];aqua=C['primary'];dim=C['secondary'];paper=C['text'];amber=C['accent']
rule=C['rule'];cap_done=C['cap_done'];cap_next=C['cap_next'];cap_press=C['cap_press'];cap_idle=C['cap_idle']
cap_underline=C['cap_underline'];on_accent=C['on_accent'];KEY_RADIUS=THEME['shape']['key_radius']
from timeline import *
from pointer import pointer, viewtime
from op_hud import draw as draw_op_hud
labels=[step['hints'] for step in S]
PLAN=render_plan.master_shell_plan()
def _measure(text,size,bold=True):
 return _text_width(font(size,bold),text)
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
 im=gpu.render_terminal(final,right,up,eye,origin,zoom,L['color'],style,0,1,_final_blobs,_final_tints,_final_mats,fabric=L.get('material')=='fabric')
 layout=render_plan.hero_layout(title=L['title'],number=L.get('number','01'),
   subtitle=render_plan.opening_subtitle(S[0] if S else None,primitives,L.get('subtitle')),closing=L.get('closing'),summary=L.get('summary'),
   step_count=len(S),title_offset=round(14*(1-ease(t/.58))),ending=ending,plan=PLAN,
   intro_hint=os.environ.get("MOTION_STUDIO_SHARED_INTRO_HINT"))
 canvas=Image.new('RGB',(int(layout.plan.width),int(layout.plan.height)),ink)
 canvas.paste(im,(int(layout.model_origin[0]),int(layout.model_origin[1])))
 gx,gy,gw,gh=layout.gradient_rect
 canvas.paste(ink,(int(gx),int(gy),int(gx+gw),int(gy+gh)),_hero_gradient())
 d,tx,box=draw(canvas)
 mr=layout.mark_rect;box(mr[0],mr[1],mr[2],mr[3],aqua)
 for slot,col in ((layout.meta,aqua),(layout.title,paper),(layout.subtitle,paper),
                  (layout.hint,dim),(layout.footer,dim)):
  tx(slot.x,slot.y,slot.text,slot.font_size,col,slot.anchor,slot.bold)
 return canvas
@functools.lru_cache(maxsize=2)
def viewport(t,view):
 return frame(t,view)

def _draw_lesson_panel(im,i,active,dy,value,x0,progress=None):
 d,tx,box=draw(im,x0)
 st=S[i];r=st['chapter']
 layout=render_plan.lesson_panel_layout(lesson_title=L['title'],chapter_title=R[r]['title'],
   step=st,index=i,total=len(S),active=active,value=value,progress=progress,measure=_measure,plan=PLAN)
 pr=layout.panel_rect;box(pr[0],pr[1],pr[2],pr[3],panel)
 hl=layout.header_left;tx(hl.x,hl.y,hl.text,hl.font_size,aqua,hl.anchor,hl.bold)
 hr=layout.header_right;tx(hr.x,hr.y,hr.text,hr.font_size,dim,hr.anchor,hr.bold)
 rr=layout.rule_rect;box(rr[0],rr[1],rr[2],rr[3],rule)
 if layout.progress_fill_rect is not None:
  pf=layout.progress_fill_rect;box(pf[0],pf[1],pf[2],pf[3],aqua)
 stitle=layout.step_title
 tx(stitle.x,stitle.y,stitle.text,stitle.font_size,paper,stitle.anchor,stitle.bold)
 for row in layout.rows:
  offset=dy if row.active else 0
  b=row.block_rect;box(b[0],b[1],b[2],b[3],cap_press if row.active else cap_done,KEY_RADIUS)
  c=row.cap_rect;box(c[0],c[1]+offset,c[2],c[3],amber if row.active else cap_idle,KEY_RADIUS)
  tx(row.key_center[0],row.key_center[1]+offset,row.key,row.key_font_size,
     on_accent if row.active else aqua if row.past else dim,'mm')
  if row.underline_rect is not None:
   u=row.underline_rect;box(u[0],u[1]+offset,u[2],u[3],cap_underline,1)
  tx(row.label_pos[0],row.label_pos[1],row.label,row.label_font_size,
     paper if row.active else dim,'lm',row.active)
  if row.past:
   d.line([(p[0]-x0,p[1]) for p in row.check_points],aqua,3)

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
  px,py,_,_=PLAN.region('lesson_panel').rect
  im.paste(_lesson_panel(i,active,dy,value),(int(px),int(py)))
 d,tx,box=draw(im)
 if not _CUSTOM_FONT:
  rr=PLAN.region('progress_rule').rect
  box(rr[0],rr[1],progress,rr[3],aqua)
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
 if op in ('MATNEW','MATCOLOR') and 0<=active<3:
  k=int(st['args'][0]);m=L['materials'][k]
  rgb=tuple(round(max(0,min(1,c))*255) for c in m['color'])
  hexcode='#%02X%02X%02X'%rgb
  if op=='MATNEW':
   box(30,540,330,214,'#1b1d21',9)
   tx(48,570,'材质属性',20)
   box(42,592,306,44,'#37699d' if active==1 else '#373a41',6)
   tx(58,614,'新建材质  +',20,paper)
   box(42,648,306,44,'#37699d' if active==2 else '#373a41',6)
   tx(58,670,'名称  '+m['name'],19,paper)
   box(42,704,306,36,'#2b2e34',5)
   tx(58,722,'基础色  '+hexcode,18,dim)
  else:
   box(30,532,346,224,'#1b1d21',9)
   tx(48,564,'材质 · '+m['name'],19)
   tx(48,608,'基础色',18,dim)
   box(116,590,54,36,tuple(rgb),6)
   box(182,590,176,36,'#37699d' if active==1 else '#373a41',6)
   tx(194,608,hexcode if active>=1 else '#......',20,paper)
   box(42,656,322,44,'#37699d' if active==2 else '#373a41',6)
   tx(58,678,'确认  '+hexcode,20,paper)
 if op=='MATPROP' and 0<=active<5:
  k=int(st['args'][0]);m=L['materials'][k]
  rough=f'{float(m["roughness"]):g}';metal=f'{float(m["metallic"]):g}'
  box(30,532,346,230,'#1b1d21',9)
  tx(48,564,'材质 · '+m['name'],19)
  for j,(label,value) in enumerate([('粗糙度',rough),('金属度',metal)]):
   y=594+54*j
   tx(48,y+19,label,18,dim)
   box(150,y,170,38,'#37699d' if active in (2*j,2*j+1) else '#373a41',6)
   tx(164,y+19,value,20,paper)
  box(42,702,322,44,'#37699d' if active==4 else '#373a41',6)
  tx(58,724,'确认  粗糙度 '+rough+' / 金属度 '+metal,18,paper)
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
 if op=='CHECKER' and st['args'] and active>=3:
  stride=int(st['args'][0])
  box(550,150,400,202,'#1b1d21',9)
  tx(568,176,'调整上一步操作 · 间隔式弃选',17,paper)
  for j,(label,value) in enumerate([('选中数量','1'),('弃选数量',str(stride-1)),('偏移',str(stride-1))]):
   y=192+48*j
   box(558,y,384,40,'#37699d' if active==4 else '#373a41',5)
   tx(572,y+20,label,19,paper);tx(922,y+20,value,20,paper,'rm')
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
  times=[1,*[at[i]+(max(lengths[i]-.6,.5) if S[i].get('view') else lengths[i]-.6) for i in range(len(S))],last+1]
 for j,t in enumerate(times):shot(float(t)).resize((864,486)).save(f'frame-{j:02}.png')
