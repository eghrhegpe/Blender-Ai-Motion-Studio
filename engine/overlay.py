from scene import *
import numpy as np,gpu
from PIL import ImageDraw
topo=json.loads((out/'topology.json').read_text())
def editstate(op,q):
 order=list(topo)+['EXIT']
 if op not in order or op=='TAB' and q<.15 or op=='EXIT' and q>.15:return
 stage=op
 if op in ['VERT','EDGE','FACE'] and q<.55 or op in ['I','E'] and q<.48 or op=='EXIT':stage=order[order.index(op)-1]
 if op=='CUT' and q<1.12:stage='PRE'
 if op=='LOOP' and q<.55:stage='CUT'
 if op=='BEVEL' and q<.48:stage='LOOP'
 if op=='CLEAR' and q<.25:stage='BEVEL'
 rec=topo[stage];points=np.array(rec['v']);sel=rec['sel'];edges=np.array(rec['e']);faces=rec['f']
 if stage==op and op in ('I','E'):
  u=ease((q-.47)/1.15)
  if op=='I':
   rad=np.linalg.norm(points[:,:2],axis=1);mask=rad<.98
   points[mask,:2]*=u+(1-u)/rad[mask,None]
  else:points[sel[0],2]=2-1.8*u
 mode=stage if stage in ('TAB','VERT','EDGE') else 'FACE'
 if op in ('VERT','EDGE','FACE') and q<.55:
  mode=op
  if op!='VERT':sel=[[],[],[]]
 if op=='PRE' and q<.55:sel=topo['E']['sel']
 if stage in ('PRE','CUT','LOOP','BEVEL','CLEAR'):mode='EDGE'
 if stage=='BEVEL' and op=='BEVEL':
  u=ease((q-.47)/1.15)
  ids=sel[0];p=points[ids].copy();p[:,:2]/=np.linalg.norm(p[:,:2],axis=1)[:,None];p[:,2]=2
  points[ids]=u*points[ids]+(1-u)*p
 return mode,points,edges,faces,sel
def paint(im,info,op,q,origin,vec):
 mode,pts,edges,faces,sel=info
 if op=='CUT' and .09<q<1.12:
  h=topo['CUT'];gpu.overlay(im,np.array(h['v']),np.array(h['e']),h['f'],h['sel'],'PREVIEW')
 else:gpu.overlay(im,pts,edges,faces,sel,mode)
 if op in ('CUT','LOOP') and .1<q<1.32:
  v=[.38268,-.92388,1.12] if op=='CUT' else [.46,-.903,2]
  x,y=np.array(origin)+vec(*v)
  d=ImageDraw.Draw(im,'RGBA')
  d.ellipse((x-17,y-17,x+17,y+17),outline='#ffae52',width=2)
  d.polygon([(x,y),(x+3,y+26),(x+9,y+21),(x+15,y+31),(x+20,y+28),(x+14,y+18),(x+22,y+17)],fill='white',outline='#14161b',width=2)
 if op in ('VERT','EDGE') and q>.5:
  from PIL import Image
  center=np.array(origin)+vec(*np.array(topo[op]['v'])[topo[op]['sel'][0]].mean(0))
  x,y=map(round,center)
  piece=im.crop((x-32,y-32,x+32,y+32)).resize((184,184),Image.Resampling.LANCZOS)
  mask=Image.new('L',piece.size);ImageDraw.Draw(mask).ellipse((0,0,183,183),255)
  d=ImageDraw.Draw(im);d.line((x+24,y+13,749,546),'#ffad50',2)
  im.paste(piece,(735,454),mask)
  d.ellipse((735,454,918,637),outline='#ffa649',width=3)
 if op in ('VERT','EDGE','FACE') and .18<q<1.32:
  item=topo[op];v=np.array(item['v'])[item['sel'][0]].mean(0)
  x,y=np.array(origin)+vec(*v)
  d=ImageDraw.Draw(im,'RGBA')
  radius=11+10*ease((q-.55)/.5)
  if q<1.12:d.ellipse((x-radius,y-radius,x+radius,y+radius),outline=(255,180,70,210),width=2)
  d.polygon([(x,y),(x+3,y+26),(x+9,y+21),(x+15,y+31),(x+20,y+28),(x+14,y+18),(x+22,y+17)],fill='white',outline='#14161b',width=2)
def hud(d,txt,rect,info,close):
 mode,pts,edges,faces,sel=info
 rect(245,3,670,45,'#181a1f')
 active={'TAB':0,'VERT':0,'EDGE':1,'FACE':2}[mode]
 for k in range(3):
  x=257+42*k;rect(x,9,37,34,'#467fc1' if k==active else '#373a41',5)
  d.rectangle((x+9,17,x+27,35),outline='#dddfe3',width=1)
  if k==0:
   for i in [9,27]:
    for j in [17,35]:d.ellipse((x+i-3,j-3,x+i+3,j+3),'white')
  if k==1:d.line((x+9,17,x+27,17),'white',4)
  if k==2:d.rectangle((x+12,20,x+24,32),'white')
