from scene import *
import numpy as np
from PIL import ImageDraw
topo=json.loads((out/'topology.json').read_text())
from functools import lru_cache

# Pivot is timeline state; the same value drives mesh and selection animation.
cursor_pivots=[]
_cursor=None
for _step in S:
 cursor_pivots.append(_cursor)
 if _step['op']=='PIVOT':
  _cursor=np.array(L.get('cursor',[0,0,0]),float) if _step['args'][0]=='CURSOR' else None

def axis_turn(axis,angle):
 k='XYZ'.index(axis);a,b=(k+1)%3,(k+2)%3
 turn=np.eye(3)
 c,s=math.cos(angle),math.sin(angle)
 turn[a,a]=turn[b,b]=c;turn[a,b]=-s;turn[b,a]=s
 return turn

@lru_cache(maxsize=1)
def _modifier_stacks():
 path=out/'stacks.json'
 return json.loads(path.read_text(encoding='utf8')) if path.is_file() else None

@lru_cache(maxsize=8)
def edit_rotation_plan(i):
 # A selected-cage index is valid only when the recorded endpoint confirms
 # the same world-axis operation. Unknown correspondence keeps the old path.
 rec=topo[i];pivot=cursor_pivots[i]
 if S[i]['op']!='R' or not S[i]['in_edit'] or pivot is None or not rec or 'origins' not in rec:return None
 stacks=_modifier_stacks()
 # The active object is the last entry in the exported snapshot order.
 # Keep both cage guide and evaluated mesh on the legacy path for modifiers.
 if stacks is None or not stacks[i+1] or stacks[i+1][-1][1]:return None
 start=np.asarray(rec['origins'],float);end=np.asarray(rec['v'],float)
 sel=np.asarray(rec['sel'][0],dtype=int)
 if not len(sel) or start.shape!=end.shape or sel.min()<0 or sel.max()>=len(start):return None
 axis=S[i]['args'][0];angle=math.radians(float(S[i]['args'][1]))
 target=start.copy();target[sel]=pivot+(start[sel]-pivot)@axis_turn(axis,angle).T
 if not np.allclose(target,end,atol=1e-6,rtol=1e-7):return None
 for array in (start,end,sel):array.setflags(write=False)
 return start,end,sel,pivot,axis,angle

def edit_rotation_points(i,u):
 plan=edit_rotation_plan(i)
 if plan is None:return None
 start,end,sel,pivot,axis,angle=plan
 if u>=1:return end
 if u<=0:return start
 points=start.copy()
 points[sel]=pivot+(start[sel]-pivot)@axis_turn(axis,angle*u).T
 return points

def editstate(i,q):
 op=S[i]['op']
 if op in ('PICK','WIRE','SPLIT','LINKMAT','SUBLEVEL'):return
 if op=='TAB' and q<.15 or op=='EXIT' and q>.15:return
 threshold={'VERT':.55,'EDGE':.55,'FACE':.55,'PRE':.55,'CUT':1.12,'BOUNDARY':.55,
            'LOOP':.55,'CLEAR':.25,'EXIT':2,'BEVEL':.48,'I':.48,'E':.48,'S':.48,'G':.48,
'PS':.48,'TS':.48,'PG':.48,'PGF':.48,'CREASE':.48,'RING':.55,'FLOOP':.55,'FADD':.55,'DUPE':.1,'SEP':0,'VMODE':.1,'ALL':.1,'CHECKER':1.5,'BEVMOD':.48,'SUB':.48,'SOLID':.48,'FILL':.48,'DELETE_FACE':.48,'BRIDGE':.48}.get(op,0)
 rec=topo[i-1] if q<threshold else topo[i]
 if not rec or rec['mode']=='WIRE':return
 points=np.array(rec['v'])
 if rec is topo[i] and 'origins' in rec:
  u=ease((q-.47)/1.15)
  arc=edit_rotation_points(i,u) if op=='R' else None
  points=arc if arc is not None else u*points+(1-u)*np.array(rec['origins'])
 mode=rec['mode'];sel=rec['sel']
 if op in ('VERT','EDGE','FACE','PRE') and .05<=q<.55:
  mode='EDGE' if op=='PRE' else op
  if op!='PRE':sel=[[],[],[]]
 if mode=='EDGE':sel=[sel[0],sel[1],[]]
 return mode,points,np.array(rec['e']),rec['f'],sel
def render_args(info):
 mode,pts,edges,faces,sel=info
 return pts,edges,faces,sel,mode

def main_render_args(i,q,info,done,world_rows=None):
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
 points=np.array(rec['v'])
 if op in ('S','G','R','APPLY') and world_rows is not None:
  # render_rows expands a face-less mesh into three copies of each vertex.
  # Use the exact same interpolated world positions as the viewport/camera.
  # Do not substitute static endpoint positions during a transform.
  rows=np.asarray(world_rows)
  if rows.shape[0] != 3*len(points) or rows.ndim != 2 or rows.shape[1]<3:
   raise ValueError('wire overlay does not match evaluated vertex rows')
  points=rows[::3,:3]
 return points,edges,rec['f'],[[],list(range(len(edges))) if op=='TAB' or not done else [],[]],'EDGE'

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
