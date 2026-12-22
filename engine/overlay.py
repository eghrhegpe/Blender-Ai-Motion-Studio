from scene import *
import numpy as np
from PIL import ImageDraw
topo=json.loads((out/'topology.json').read_text())
def editstate(i,q):
 op=S[i]['op']
 if op in ('PICK','WIRE','SPLIT','LINKMAT','SUBLEVEL'):return
 if op=='TAB' and q<.15 or op=='EXIT' and q>.15:return
 threshold={'VERT':.55,'EDGE':.55,'FACE':.55,'PRE':.55,'CUT':1.12,'BOUNDARY':.55,
            'LOOP':.55,'CLEAR':.25,'EXIT':2,'BEVEL':.48,'I':.48,'E':.48,'S':.48,
'PS':.48,'TS':.48,'PG':.48,'CREASE':.48,'RING':.55,'FLOOP':.55,'FADD':.55,'DUPE':.1,'SEP':0,'VMODE':.1,'ALL':.1,'CHECKER':1.5,'BEVMOD':.48,'SUB':.48,'SOLID':.48,'FILL':.48,'DELETE_FACE':.48}.get(op,0)
 rec=topo[i-1] if q<threshold else topo[i]
 if not rec or rec['mode']=='WIRE':return
 points=np.array(rec['v'])
 if rec is topo[i] and 'origins' in rec:
  u=ease((q-.47)/1.15)
  points=u*points+(1-u)*np.array(rec['origins'])
 mode=rec['mode'];sel=rec['sel']
 if op in ('VERT','EDGE','FACE','PRE') and .05<=q<.55:
  mode='EDGE' if op=='PRE' else op
  if op!='PRE':sel=[[],[],[]]
 if mode=='EDGE':sel=[sel[0],sel[1],[]]
 return mode,points,np.array(rec['e']),rec['f'],sel
def render_args(info):
 mode,pts,edges,faces,sel=info
 return pts,edges,faces,sel,mode

def main_render_args(i,q,info,done):
 """The only depth-consuming overlay of the primary viewport, if any."""
 op=S[i]['op']
 if info is not None:
  if op=='CUT' and .09<q<1.12:
   h=topo[i]
   return np.array(h['v']),np.array(h['e']),h['f'],h['sel'],'PREVIEW'
  return render_args(info)
 rec=topo[i]
 if not rec:return None
 if op!='TAB' and (rec.get('mode')!='WIRE' or op=='CIRC' and q<.85):return None
 # TAB shows the full object selection; finished wire inspection does not.
 edges=np.array(rec['e'])
 return np.array(rec['v']),edges,rec['f'],[[],list(range(len(edges))) if op=='TAB' or not done else [],[]],'EDGE'

def paint_inset(im,i,q,origin,vec):
 op=S[i]['op']
 if op in ('VERT','EDGE') and q>.5:
  from PIL import Image
  center=np.array(origin)+vec(*topo[i]['target'])
  x,y=map(round,center)
  piece=im.crop((x-32,y-32,x+32,y+32)).resize((184,184),Image.Resampling.LANCZOS)
  mask=Image.new('L',piece.size);ImageDraw.Draw(mask).ellipse((0,0,183,183),255)
  d=ImageDraw.Draw(im);d.line((x+24,y+13,749,546),'#ffad50',2)
  im.paste(piece,(735,454),mask)
  d.ellipse((735,454,918,637),outline='#ffa649',width=3)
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
