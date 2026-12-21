import overlay
from scene import *
import gpu
from PIL import Image,ImageDraw,ImageFont
from math import *
import numpy as np,functools,subprocess
meshes,snaps=json.loads((out/'mesh.json').read_text(encoding='utf8'))
meshes={k:np.asarray(v) for k,v in meshes.items()}
mats=[m['color'] for m in L.get('materials',[])]
def matrix(rot):
 x,y,z=rot
 return np.array([[cos(z),-sin(z),0],[sin(z),cos(z),0],[0,0,1]])@np.array([[cos(y),0,sin(y)],[0,1,0],[-sin(y),0,cos(y)]])@np.array([[1,0,0],[0,cos(x),-sin(x)],[0,sin(x),cos(x)]])
@functools.lru_cache(None)
def cage(i):
 # Nearest point and face normal on the previous (low-poly) surface for every vertex of snapshot i+1.
 a=meshes[snaps[i][-1][0]];A=a[:,:3].reshape(-1,3,3);N=a[:,3:6].reshape(-1,3,3)
 P=meshes[snaps[i+1][-1][0]][:,:3]
 nz=N[:,0]/np.maximum(np.linalg.norm(N[:,0],axis=1,keepdims=True),1e-9)
 best=np.full(len(P),1e9);BP=np.zeros_like(P);BN=np.zeros_like(P)
 for k in range(len(A)):
  a0,b,c=A[k];ab=b-a0;ac=c-a0;ap=P-a0
  d1=ab@ab;d2=ab@ac;d3=ac@ac;det=d1*d3-d2*d2
  r1=ap@ab;r2=ap@ac
  s=(d3*r1-d2*r2)/det;t=(d1*r2-d2*r1)/det
  q=a0+s[:,None]*ab+t[:,None]*ac
  d=np.where((s>=0)&(t>=0)&(s+t<=1),np.linalg.norm(P-q,axis=1),1e9);Q=q
  for S0,E0 in ((a0,b),(b,c),(c,a0)):
   dv=E0-S0;tt=np.clip(((P-S0)@dv)/(dv@dv),0,1);Qe=S0+tt[:,None]*dv;de=np.linalg.norm(P-Qe,axis=1)
   m=de<d;d=np.where(m,de,d);Q=np.where(m[:,None],Qe,Q)
  m=d<best;best=np.where(m,d,best);BP[m]=Q[m];BN[m]=nz[k]
 return BP,BN
def data(t):
 i=max(0,sum(t>=b for b in starts)-1);q=t-starts[i];op=S[i]['op'];q*=2/duration(op)
 u=ease((q-.47)/1.15)
 prev=snaps[i];curr=snaps[i+1]
 if op in ('ADD','CYL','TOR','SEG','CIRC') and q<.85:curr=prev
 if op=='CUT' and q<1.12 or op in ('I','E','BEVEL') and q<.48 or op=='APPLY' and q<.55:curr=prev
 if op in ('S','PS') and S[i]['in_edit'] and q<.48:
  # 编辑模式缩放：在数值确认前保持上一步姿态。只对控制笼=渲染网格（无修改器）的课程生效，
  # 保持 bow（带细分修改器）既有的 morph 时序逐字节不变。
  rec=overlay.topo[i]
  if rec and 'origins' in rec and 'triangles' in rec and len(rec['triangles'])==len(meshes[curr[-1][0]]):curr=prev
 rows=[];blobs=[];names=[]
 for j,(key,loc,rot,scale,name) in enumerate(curr):
  names.append(name)
  v=meshes[key];pos=v[:,:3].copy();n=v[:,3:6];mid=v[:,6] if v.shape[1]>6 else np.zeros(len(v))
  if j==len(curr)-1 and op not in ('ADD','CYL','TOR','CIRC','CRAD','APPLY'):
   before=prev[-1];loc,rot,scale=(1-u)*np.array(before[1:4])+u*np.array([loc,rot,scale])
   rec=overlay.topo[i] if i<len(overlay.topo) else None
   if op in ('I','E','BEVEL','G','S','R','PS') and rec and 'origins' in rec and q>=.48 and u<1:
    if len(rec['origins'])==len(rec['v']):
     origins=np.array(rec['origins'])[rec['triangles']]
     local=(origins-loc)@matrix(rot)/scale
     if len(local)==len(pos):
      pos=local*(1-u)+pos*u
     else:
      # Modified object (SUB): evaluated vertices are not cage vertices; shift them by the nearest cage vertex's motion.
      cg=np.array(rec['v']);d=cg-np.array(rec['origins'])
      idx=((pos[:,None,:]-cg[None,:,:])**2).sum(-1).argmin(1)
      pos=pos+d[idx]*(1-u)
   if op in ('SUB','SOLID') and u<1:
    bp,bn=cage(i)
    pos=bp*(1-u)+pos*u;n=bn*(1-u)+n*u
   if op=='SMOOTH':
    pk=prev[-1][0]
    if len(meshes[pk])==len(v):
     us=ease((q-.55)/1.07);n=meshes[pk][:,3:6]*(1-us)+n*us
   if op=='RAD':
    center=pos.copy();center[:,2]=0;center/=np.linalg.norm(center,axis=1)[:,None]
    pos=center+(pos-center)*(1+.25*(1-u))
   if op=='CRAD':
    # F9 改半径：从默认半径 1 m 缩到参数值
    pos=pos*(1+(1/float(S[i]['args'][0])-1)*(1-u))
  mat=matrix(rot);pts=pos*scale@mat.T+loc
  tag=np.full(len(pos),j+1.)
  rows.append(np.column_stack([pts,n/scale@mat.T,tag,mid]))
  lo=pts.min(0);hi=pts.max(0)
  if lo[2]<.04:blobs.append([*loc[:2],*((hi-lo)[:2]*.66+.05)])
 return i,q,rows,blobs,names
def camera(t):
 view=np.array(L['view'],float)
 for st,b in zip(S,starts):
  if st['view'] and t>b:view+=(np.array(st['view'])-view)*ease((t-b)/.38)
 az=radians(view[0]);el=radians(view[1])
 c,s,h,g=cos(az),sin(az),sin(el),cos(el)
 return np.array([c,s,0]),np.array([-s*h,c*h,g]),np.array([s*g,-c*g,h])
def fit(t):
 right,up,_=camera(t);rows=data(t)[2]
 if not rows:return (210,0,0)
 a=np.vstack(rows)[:,:3]@np.array([right,up]).T
 lo=a.min(0);hi=a.max(0);size=hi-lo
 if max(size)<1e-6:return (210,0,0)
 z=min(790/max(size[0],1e-6),505/max(size[1],1e-6))
 # 小尺寸物体（如 0.16 m 圆环）在声明 closeup 的课程里不再被 227 上限卡住；其余课程保持 V14 原取景
 if max(size)>=1 or not L.get('closeup'):z=min(z,227)
 return z,*((hi+lo)/2)
frames=round((end+4)*30)
track=np.array([fit(n/30) for n in range(frames)])
for j in range(3):
 track[:,j]=np.convolve(np.pad(track[:,j],(24,24),mode='edge'),np.hanning(49)/24,mode='valid')
@functools.cache
def font(n,b=True):return ImageFont.truetype('C:/Windows/Fonts/msyh'+('bd' if b else '')+'.ttc',n)
white='#f0f3f7';muted='#9faab9';orange='#ffa444';rgb=['#f56178','#96d661','#5daaff']
def layout(t,a):
 right,up,eye=camera(t);zoom,mx,my=track[min(frames-1,round(t*30))]
 if a:
  xy=np.vstack(a)[:,:3]@np.array([right,up]).T-[mx,my]
  zoom=min(zoom,422/abs(xy[:,0]).max(),281/abs(xy[:,1]).max())
 close=0.
 for step,b in zip(S,starts):
  if step['op'] in ('BOUNDARY','LOOP'):close=max(close,ease((t-b+.5)/1.2))
  if step['op']=='EXIT':close*=1-ease((t-b+.45)/1.1)
 if close and a:
  zoom=min(zoom,(422-149*close)/abs(xy[:,0]).max())
 origin=(472-zoom*mx-158*close,414+zoom*my)
 def vec(*v):return zoom*np.dot(right,v),-zoom*np.dot(up,v)
 return right,up,eye,zoom,close,origin,vec

def frame(t,view=None):
 i,q,a,blobs,objects=data(t);op=S[i]['op'];r=S[i]['chapter'];done=t>=end
 right,up,eye,zoom,close,origin,vec=layout(t if view is None else view,a)
 finish=ease((t-end)/1.55);base=(1-finish)*np.array([.87,.91,.963])+finish*np.array(L['color'])
 info=overlay.editstate(i,q)
 edit=info is not None
 selected=0 if done or edit or op=='WIRE' else len(a)
 im=gpu.render(a,right,up,eye,origin,zoom,base,finish,selected,1,blobs,mats)
 if edit:overlay.paint(im,info,i,q,origin,vec)
 else:
  rec=overlay.topo[i]
  if op=='TAB' and rec:
   # 编辑模式亮起的瞬间：物体模式下的线框（全部边高亮=已选中）
   gpu.overlay(im,np.array(rec['v']),np.array(rec['e']),rec['f'],[[],list(range(len(rec['e']))),[]],'EDGE')
  elif rec and rec.get('mode')=='WIRE' and not (op=='CIRC' and q<.85):
   gpu.overlay(im,np.array(rec['v']),np.array(rec['e']),rec['f'],[[],list(range(len(rec['e']))) if not done else [],[]],'EDGE')
  elif op=='WIRE' and rec:
   # 布线检查：在实体表面叠加全部边线
   gpu.overlay(im,np.array(rec['v']),np.array(rec['e']),[],[],'WIRE')
 if op in ('LOOP','BOUNDARY','BEVEL','CLEAR') and overlay.topo[i]['target']:
  target=np.array(overlay.topo[i]['target'])
  off=np.array(vec(*target));scale=6
  detail=gpu.render(a,right,up,eye,np.array([480,405])-scale*off,zoom*scale,base,0,0,0,[],mats)
  mode,pts,edges,faces,sel=info
  gpu.overlay(detail,pts,edges,faces,sel,mode)
  d=ImageDraw.Draw(im);x,y=np.array(origin)+off
  d.ellipse((x-17,y-17,x+17,y+17),outline='#ffb54e',width=2)
  d.line((x+17,y,626,383),'#ffb54e',2)
  im.paste(detail.crop((330,270,630,540)),(626,248))
  d.rectangle((625,247,926,518),outline='#ffb54e',width=2)
  d.text((626,219),'边缘细节     × 6',font=font(19),fill='#ffd193',anchor='lm')
 d=ImageDraw.Draw(im,'RGBA')
 if op in ('G','S','D','R') and len(S[i]['args'])==2 and .18<q<1.8:
  k='XYZ'.index(S[i]['args'][0]);v=np.eye(3)[k];center=(a[-1][:,:3].min(0)+a[-1][:,:3].max(0))/2
  def project(pt):return tuple(np.array(origin)+vec(*pt))
  d.line([project(center-9*v),project(center+9*v)],rgb[k]+'88',2)
  x,y=project(center);d.ellipse((x-4,y-4,x+4,y+4),orange,'#292323')
  if op=='R' and k==0:
   angle=radians(float(S[i]['args'][1]))*ease((q-.47)/1.15)
   pts=[project(center+.8*np.array([0,-sin(b),cos(b)])) for b in np.linspace(0,angle,48)]
   if angle:d.line(pts,orange,4)
 canvas=Image.new('RGB',(1440,810),'#21242a');canvas.paste(im);d=ImageDraw.Draw(canvas)
 def txt(x,y,l,n=20,col=white,anchor='lm',b=True):d.text((x,y),l,font=font(n,b),fill=col,anchor=anchor)
 def rect(x,y,w,l,fill,r=0):d.rounded_rectangle((x,y,x+w,y+l),r,fill)
 if op=='PS' and overlay.topo[i] is not None and overlay.topo[i].get('target') and .1<q<1.9:
  # 比例编辑的影响半径圆环（Blender 按 O 后在视口里显示的圆）
  rec=overlay.topo[i]
  cx,cy=np.array(origin)+np.array(vec(*rec['target']));R=zoom*float(S[i]['args'][1])
  ring=[(cx+R*np.cos(b),cy+R*np.sin(b)) for b in np.linspace(0,6.283185,72)]
  d.line(ring+[ring[0]],'#9ed4ff',2)
  d.ellipse((cx-4,cy-4,cx+4,cy+4),fill='#9ed4ff')
  txt(min(max(cx,120),840),max(76,cy-R-16),'影响半径 '+S[i]['args'][1]+' m',17,'#bfdcf7','mm',b=False)
 if op=='WIRE' and overlay.topo[i]:
  rec=overlay.topo[i];quads=sum(len(f)==4 for f in rec['f'])
  rect(26,636,392,140,'#181a1f',10)
  txt(48,672,'布线统计',19,orange)
  txt(48,710,f'{len(rec["v"])} 顶点   {len(rec["e"])} 边   {len(rec["f"])} 面',20,white)
  txt(48,746,f'四边面 {quads} / {len(rec["f"])}    可直接用于角色绑定',18,muted,b=False)
 rect(0,0,1440,53,'#181a1f');txt(23,26,'Blender',22);txt(148,26,('编辑模式' if edit else '物体模式')+'',17,'#ced3dc',b=False)
 txt(1410,26,'建模基础     /     '+L['title'],18,muted,'rm')
 d.polygon([(226,24),(236,24),(231,30)],muted)
 #txt(24,83,'用户正交视图',16,white,b=False);txt(24,110,(f'({len(a)})  '+objects[-1] if a else '空场景'),16,muted,b=False)
 if edit:overlay.hud(d,txt,rect,info,close)
 for k in [1,0,2]:
  x,y=vec(*[int(z==k) for z in range(3)]);x=883+x/zoom*50;y=129+y/zoom*50
  d.line((883,129,x,y),rgb[k],3);d.ellipse((x-12,y-12,x+12,y+12),rgb[k]);txt(x,y,'XYZ'[k],15,'#18202a','mm')
 return canvas
