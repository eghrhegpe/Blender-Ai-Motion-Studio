import overlay
from scene import *
import gpu
from PIL import Image,ImageDraw,ImageFont
from math import *
import numpy as np,functools,subprocess
meshes,snaps=json.loads((out/'mesh.json').read_text(encoding='utf8'))
meshes={k:np.asarray(v) for k,v in meshes.items()}
def matrix(rot):
 x,y,z=rot
 return np.array([[cos(z),-sin(z),0],[sin(z),cos(z),0],[0,0,1]])@np.array([[cos(y),0,sin(y)],[0,1,0],[-sin(y),0,cos(y)]])@np.array([[1,0,0],[0,cos(x),-sin(x)],[0,sin(x),cos(x)]])
def data(t):
 i=max(0,sum(t>=b for b in starts)-1);q=t-starts[i];op=S[i]['op'];q*=2/duration(op)
 u=ease((q-.47)/1.15)
 prev=snaps[i];curr=snaps[i+1]
 if op in ('ADD','CYL','TOR','SEG') and q<.85:curr=prev
 if op=='CUT' and q<1.12 or op=='BEVEL' and q<.48:curr=prev
 rows=[];blobs=[];names=[]
 for j,(key,loc,rot,scale,name) in enumerate(curr):
  names.append(name)
  v=meshes[key];pos=v[:,:3].copy();n=v[:,3:]
  if j==len(curr)-1 and op not in ('ADD','CYL','TOR'):
   before=prev[-1];loc,rot,scale=(1-u)*np.array(before[1:4])+u*np.array([loc,rot,scale])
   if op=='I':
    rad=np.linalg.norm(pos[:,:2],axis=1);mask=rad<.98
    pos[mask,:2]*=u+(1-u)/rad[mask,None]
   if op=='E':
    mask=(pos[:,2]>-.95)&(pos[:,2]<.9);pos[mask,2]=1+(pos[mask,2]-1)*u
   if op=='BEVEL' and q>=.48:
    rad=np.linalg.norm(pos[:,:2],axis=1);mask=(rad>.925)&(pos[:,2]>.93)
    pos[mask,:2]*=u+(1-u)/rad[mask,None];pos[mask,2]=u*pos[mask,2]+1-u
   if op=='RAD':
    center=pos.copy();center[:,2]=0;center/=np.linalg.norm(center,axis=1)[:,None]
    pos=center+(pos-center)*(1+.25*(1-u))
  mat=matrix(rot);pts=pos*scale@mat.T+loc
  tag=np.full(len(pos),j+1.)
  rows.append(np.column_stack([pts,n/scale@mat.T,tag]))
  lo=pts.min(0);hi=pts.max(0)
  if lo[2]<.04:blobs.append([*loc[:2],*((hi-lo)[:2]*.66+.05)])
 return i,q,rows,blobs,names
def camera(t):
 orbit=ease((t-end)/3.55)
 top=next((b for st,b in zip(S,starts) if st['op']=='VERT'),1e5)
 bottom=next((b for st,b in zip(S,starts) if st['op']=='EXIT'),1e5)
 focus=ease((t-top+1)/1.6)*(1-ease((t-bottom)/2))
 cut=next((b for st,b in zip(S,starts) if st['op']=='PRE'),1e5)
 loop=next((b for st,b in zip(S,starts) if st['op']=='LOOP'),1e5)
 focus*=1-ease((t-cut+.55)/1.55)
 focus+=.43*ease((t-loop+.5)/1.25)*(1-ease((t-bottom)/1.3))
 view=np.array(L['view'],float)
 for st,b in zip(S,starts):
  if st['view'] and t>b:view+=(np.array(st['view'])-view)*ease((t-b)/.38)
 az=radians(view[0]);el=radians(view[1]+38*focus)
 c,s,h,g=cos(az),sin(az),sin(el),cos(el)
 return np.array([c,s,0]),np.array([-s*h,c*h,g]),np.array([s*g,-c*g,h])
def fit(t):
 right,up,_=camera(t);rows=data(t)[2]
 if not rows:return (210,0,0)
 a=np.vstack(rows)[:,:3]@np.array([right,up]).T
 lo=a.min(0);hi=a.max(0);size=hi-lo
 return min(227,790/size[0],505/size[1]),*((hi+lo)/2)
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
  if step['op']=='LOOP':close+=ease((t-b+.5)/1.2)
  if step['op']=='EXIT':close*=1-ease((t-b+.45)/1.1)
 origin=(472-zoom*mx-136*close,414+zoom*my)
 def vec(*v):return zoom*np.dot(right,v),-zoom*np.dot(up,v)
 return right,up,eye,zoom,close,origin,vec

def frame(t,view=None):
 i,q,a,blobs,objects=data(t);op=S[i]['op'];r=S[i]['chapter'];done=t>=end
 right,up,eye,zoom,close,origin,vec=layout(t if view is None else view,a)
 finish=ease((t-end)/1.55);base=(1-finish)*np.array([.87,.91,.963])+finish*np.array(L['color'])
 info=overlay.editstate(op,q)
 edit=info is not None
 selected=0 if done or edit else len(a)
 im=gpu.render(a,right,up,eye,origin,zoom,base,finish,selected,1,blobs)
 if edit:overlay.paint(im,info,op,q,origin,vec)
 if op in ('LOOP','BEVEL','CLEAR'):
  target=np.array([.468,-.874,1.97])
  off=np.array(vec(*target));scale=6
  detail=gpu.render(a,right,up,eye,np.array([480,405])-scale*off,zoom*scale,base,0,0,0,[])
  mode,pts,edges,faces,sel=info
  gpu.overlay(detail,pts,edges,faces,sel,mode)
  d=ImageDraw.Draw(im);x,y=np.array(origin)+off
  d.ellipse((x-17,y-17,x+17,y+17),outline='#ffb54e',width=2)
  d.line((x+17,y,626,383),'#ffb54e',2)
  im.paste(detail.crop((330,270,630,540)),(626,248))
  d.rectangle((625,247,926,518),outline='#ffb54e',width=2)
  d.text((626,219),'外沿细节     × 6',font=font(19),fill='#ffd193',anchor='lm')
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
 rect(0,0,1440,53,'#181a1f');txt(23,26,'Blender',22);txt(148,26,('编辑模式' if edit else '物体模式')+'',17,'#ced3dc',b=False)
 txt(1410,26,'建模基础     /     '+L['title'],18,muted,'rm')
 d.polygon([(226,24),(236,24),(231,30)],muted)
 #txt(24,83,'用户正交视图',16,white,b=False);txt(24,110,(f'({len(a)})  '+objects[-1] if a else '空场景'),16,muted,b=False)
 if edit:overlay.hud(d,txt,rect,info,close)
 for k in [1,0,2]:
  x,y=vec(*[int(z==k) for z in range(3)]);x=883+x/zoom*50;y=129+y/zoom*50
  d.line((883,129,x,y),rgb[k],3);d.ellipse((x-12,y-12,x+12,y+12),rgb[k]);txt(x,y,'XYZ'[k],15,'#18202a','mm')
 return canvas
