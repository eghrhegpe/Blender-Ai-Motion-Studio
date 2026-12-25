#!/usr/bin/env python3
"""N28 SEABREEZE · native sailor blouse with cut armholes and open sleeve tubes.

Unbound stylized garment, Y-up metres/front -Z. Real native Arachne operations
only: loft templates, logical vertex patches, deleting actual selected faces,
and native material assignment. No external model import, no custom GLB writer.
"""
from __future__ import annotations
import argparse,inspect,json,math,subprocess,hashlib
from pathlib import Path
from native_studio import Studio,dump,unpack,mesh_info

SEG=40
CUT_BOTTOM,CUT_TOP,CUT_HALF=5,8,4
PALETTE={
 'navy':('Midnight blue sailor cloth','#1F3852'),
 'mint':('Sea-glass braid','#B0DFCE'),
 'ivory':('Soft ivory detail','#EDE2CA'),
 'gold':('Brushed warm gold','#C6A16B'),
}
# y / half-width / front-back radius / front neckline drop
TORSO=[
 (0.000,.161,.071,.0),
 (.009,.164,.073,.0),
 (.045,.164,.073,.0),
 (.120,.153,.073,.0),
 (.230,.159,.083,.0),
 (.310,.179,.092,.002),
 (.350,.188,.096,.011),
 (.400,.191,.087,.028),
 (.445,.180,.076,.057),
 (.475,.123,.065,.079),
 (.490,.074,.055,.088),
]
def lerp(a,b,t):return a+(b-a)*t
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def norm(a):
 n=math.sqrt(sum(x*x for x in a));return tuple(x/n for x in a)
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def smooth(t):t=max(0,min(1,t));return t*t*(3-2*t)
def body(i,theta):
 i=max(0,min(len(TORSO)-1,i))
 k=min(math.floor(i),len(TORSO)-2);t=i-k
 y,rx,rz,dip=(lerp(a,b,t) for a,b in zip(TORSO[k],TORSO[k+1]))
 c,s=math.cos(theta),math.sin(theta)
 # Very slight lower-drape folds and a broad torso section rather than a tube.
 drape=max(0,1-i/4)*.0016*(math.cos(6*theta)+.30*math.cos(10*theta))
 return ((rx+drape)*c,y-dip*max(s,0)**2.5,-(rz+drape)*s*(1+.035*max(s,0)))
def bodynormal(i,theta):
 a=sub(body(i,theta+.0005),body(i,theta-.0005))
 b=sub(body(i+.002,theta),body(i-.002,theta))
 return norm(cross(a,b))
def outer_index(theta):
 s=math.sin(theta);c=abs(math.cos(theta))
 if s>=0:return 5.76+2.70*c**1.28
 # Nearly horizontal lower edge on back plus squared-off shoulder corners.
 return lerp(8.46,5.90,smooth((-s-.40)/.33))
def collar(theta,t,offset=.0042):
 i=lerp(outer_index(theta),9.995,t)
 # The shoulders are where the sleeves meet the torso. Additional 3 mm
 # only near the side outer edge prevents the back flap intersecting a
 # conjoined sleeve silhouette. Dense profile bands track true cloth turns.
 clearance=offset+.0032*(1-t)*math.exp(-(math.sin(theta)/.56)**2)
 return add(body(i,theta),mul(bodynormal(i,theta),clearance))

class SailorStudio(Studio):
 def op(self,label,request):
  sources=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.function}
   for f in inspect.stack(context=0)[1:] if Path(f.filename).name=='create_sailor.py']
  r=super().op(label,request)
  self.steps[-1].update({'sourceFile':sources[0]['file'],'sourceLine':sources[0]['line'],'sourceCallStack':sources})
  dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb',
       'initialSha256':hashlib.sha256(self.checkpoint_initial.read_bytes()).hexdigest(),'steps':self.steps})
  return r

class Garment:
 def __init__(self,s):self.s=s;self.parts=[];self.partsByNode={}
 def count(self):return len(unpack(self.s.current)[0].get('nodes',[]))
 def record(self,label,node,shape,mat,**more):
  row={'label':label,'node':node,'shape':shape,'material':mat,'bounds':mesh_info(self.s.current,node)[2],**more}
  self.parts.append(row);self.partsByNode[node]=row;self.s.parts[label]=node
  dump(self.s.out/'design-parts.json',self.parts);return node
 def color(self,name,n,mat):
  if mat is not None:
   label,col=PALETTE[mat]; mode='new' if label not in self.s.materials else 'existing'
   request={'type':'assignMaterial','node':n,'nodes':[n],'mode':mode,'name':label}
   if mode=='new':request['color']=col
   self.s.op('材质 · '+name,request);self.s.materials.add(label)
 def ring_mesh(self,name,rings,mat=None,cap=False):
  n=self.count(); segments=len(rings[0]);assert all(len(r)==segments for r in rings)
  sections=[[0,0,12*i,45,45] for i in range(len(rings))]
  self.s.op('原生截面放样 · '+name,{'type':'loft','sections':sections,'segments':segments,
      'count':1,'twist':0,'cap':cap,'position':[0,0,0]})
  assert self.count()==n+1
  rows=json.loads(subprocess.check_output([str(self.s.node),str(Path(__file__).with_name('native_rows.mjs')),
              str(self.s.c),str(self.s.cp/f'{len(self.s.steps):03}.glb'),str(n)],env=self.s.env,text=True))
  assert len(rows['selected'])==len(rings)*segments,(name,len(rows['selected']))
  used=set();moves=[]
  for idx,p in rows['selected']:
   i=round(p[1]/.012)
   assert 0<=i<len(rings) and abs(p[1]-.012*i)<1e-5,p
   theta=math.atan2(-p[2],p[0]);j=round(theta/(2*math.pi)*segments)%segments
   assert (i,j) not in used;used.add((i,j))
   moves.append([idx,[round(float(v),9) for v in rings[i][j]]])
  dump(self.s.auth/f'native-logical-rows-{len(self.s.steps)+1:03}.json',rows)
  self.s.op('逐环塑形 · '+name,{'type':'vertexPatch','node':n,'primitive':0,'moves':moves})
  self.color(name,n,mat)
  return self.record(name,n,'native loft + sculpt',mat,ringCount=len(rings),segments=segments,cap=cap)
 def cut_armholes(self,torso):
  # Select actual current face groups by their four sculpted corner points.
  # Native deleteElements expects triangle-row IDs, not guessed polygon IDs.
  data=json.loads(subprocess.check_output([str(self.s.node),str(Path(__file__).with_name('face_rows.mjs')),
              str(self.s.c),str(self.s.cp/f'{len(self.s.steps):03}.glb'),str(torso)],env=self.s.env,text=True))
  def key(points):return tuple(sorted(tuple(round(x,5) for x in p) for p in points))
  expected=set()
  for j0 in (0,SEG//2):
   for i in range(CUT_BOTTOM,CUT_TOP):
    for j in range(j0-CUT_HALF,j0+CUT_HALF):
     expected.add(key([body(i,2*math.pi*j/SEG),body(i,2*math.pi*(j+1)/SEG),
                        body(i+1,2*math.pi*(j+1)/SEG),body(i+1,2*math.pi*j/SEG)]))
  picked=[f for f in data if key(f['points']) in expected]
  assert len(picked)==len(expected)==48,(len(picked),len(expected))
  selected=sorted(t for f in picked for t in f['triangles'])
  assert len(selected)==96 and len(set(selected))==96
  before=len(mesh_info(self.s.current,torso)[1])
  dump(self.s.auth/'armhole-selected-native-faces.json',picked)
  self.s.op('删除两侧袖窿 · 48 个真实面组',{'type':'deleteElements','node':torso,'mode':'face',
                    'parts':[{'primitive':0,'selected':selected}]})
  after=len(mesh_info(self.s.current,torso)[1]);assert before-after==96,(before,after)
  self.partsByNode[torso]['removedFaceGroups']=48;self.partsByNode[torso]['removedTriangles']=96
  dump(self.s.out/'design-parts.json',self.parts)
 def collar_band(self,node,rings,band,mat):
  # Material bands belong to the actual accepted collar face mesh. Assign
  # actual selected triangle rows, rather than constructing a too-narrow
  # separate overlay that the native triangulator previously rejected.
  def key(points):return tuple(sorted(tuple(round(x,5) for x in p) for p in points))
  expect={key([rings[band][j],rings[band][(j+1)%SEG],rings[band+1][(j+1)%SEG],rings[band+1][j]]) for j in range(SEG)}
  data=json.loads(subprocess.check_output([str(self.s.node),str(Path(__file__).with_name('face_rows.mjs')),
       str(self.s.c),str(self.s.cp/f'{len(self.s.steps):03}.glb'),str(node)],env=self.s.env,text=True))
  picked=[f for f in data if key(f['points']) in expect];assert len(picked)==SEG,(len(picked),SEG)
  selected=sorted(t for f in picked for t in f['triangles']);assert len(selected)==SEG*2
  label,col=PALETTE[mat];mode='new' if label not in self.s.materials else 'existing'
  request={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':label,
           'parts':[{'primitive':0,'selected':selected}]}
  if mode=='new':request['color']=col
  dump(self.s.auth/'collar-band-native-faces.json',picked)
  self.s.op('领片实际边缘面组赋薄荷色',request);self.s.materials.add(label)
  self.partsByNode[node]['accentFaceGroups']=len(picked)
  dump(self.s.out/'design-parts.json',self.parts)
 def tube(self,name,points,radii,mat,segments=16,count=3):
  n=self.count()
  sections=[[p[0]*1000,-p[2]*1000,p[1]*1000,r[0]*1000,r[1]*1000] for p,r in zip(points,radii)]
  self.s.op('曲线放样 · '+name,{'type':'loft','sections':sections,'segments':segments,'count':count,
                    'cap':True,'twist':0,'position':[0,0,0]})
  self.color(name,n,mat)
  return self.record(name,n,'native swept closed loft',mat,sections=sections,segments=segments,count=count)

def root_boundary(side):
 j0=0 if side==1 else SEG//2;lo,hi=CUT_BOTTOM,CUT_TOP;h=CUT_HALF
 rows=([(hi,j0-k) for k in range(h+1)]+[(i,j0-h) for i in range(hi-1,lo-1,-1)]
      +[(lo,j) for j in range(j0-h+1,j0+h+1)]+[(i,j0+h) for i in range(lo+1,hi+1)]
      +[(hi,j0+k) for k in range(h-1,0,-1)])
 assert len(rows)==2*(2*h+hi-lo)==22,len(rows)
 return [body(i,2*math.pi*j/SEG) for i,j in rows]

def sleeve_end(side,theta,t=1.0,offset=0):
 # Arm axis leans 22 degrees downward. An open oval ring at both ends.
 angle=math.radians(22);axis=(side*math.cos(angle),-math.sin(angle),0)
 u=(side*math.sin(angle),math.cos(angle),0);v=(0,0,side)
 center=(side*.281,.341,0)
 center=add(center,mul(axis,(t-1)*.105))
 return add(center,add(mul(u,(.054+offset)*math.cos(theta)),mul(v,(.0545+offset)*math.sin(theta))))
def sleeve_ring(side,t,offset=0):
 root=root_boundary(side); cy=(TORSO[CUT_BOTTOM][0]+TORSO[CUT_TOP][0])/2
 angles=[math.atan2(side*p[2],p[1]-cy) for p in root]
 if t>=1:return [sleeve_end(side,a,t,offset) for a in angles]
 out=[]
 for r,a in zip(root,angles):
  q=sleeve_end(side,a,1,offset)
  p=tuple(lerp(x,y,t) for x,y in zip(r,q));out.append(p)
 return out

def make(s):
 a=Garment(s)
 theta=[2*math.pi*j/SEG for j in range(SEG)]
 torso=a.ring_mesh('奶白短袖衣身 · 下摆、V领真实开口',[[body(i,t) for t in theta] for i in range(len(TORSO))])
 a.cut_armholes(torso)
 for side in [-1,1]:
  name='左袖' if side<0 else '右袖'
  # Distinct mesh, exact coincident sleeve-root boundary with removed side panel.
  # The two terminal cuff openings remain uncapped; no welded seam claim.
  a.ring_mesh(name+' · 真正开口', [sleeve_ring(side,t) for t in (0,.30,.60,.84,1)])
  # Each cuff band is an actual curved overlay with a visible turned-under lip.
  a.ring_mesh(name+' · 深蓝卷边袖口', [sleeve_ring(side,t,.0018) for t in (.82,.91,1,1.016)],'navy')
  a.ring_mesh(name+' · 薄荷袖口织带', [sleeve_ring(side,t,.0030) for t in (.905,.94)],'mint')
 # A broad continuous navy sailor collar drapes across the neck, shoulders,
 # V-front and rectangular-back flap. The strip's two boundaries remain open.
 rings=[[collar(t,u) for t in theta] for u in (0,.12,.24,.36,.48,.60,.72,.84,1)]
 neck=a.ring_mesh('海军蓝水手领 · 前V与后方领片',rings,'navy')
 # Assign actual collar edge face groups, rather than a separate overlay.
 a.collar_band(neck,rings,0,'mint')
 # Sculpted tied bow. Horizontal guide gives thin front-back thickness and
 # wide oval fabric wings. Separate solid tails hang over the unbound shirt.
 for side in [-1,1]:
  pts=[(side*x,y,z) for x,y,z in [(0.004,.321,-.105),(.023,.331,-.109),(.045,.341,-.110),(.064,.341,-.108),(.069,.337,-.106)]]
  a.tube('薄荷蝴蝶结 · '+('左翼' if side<0 else '右翼'),pts,
           [(.0030,.007),(.0045,.014),(.0040,.018),(.0030,.012),(.0020,.005)],'mint',20,2)
  pts=[(side*x,y,z) for x,y,z in [(0.004,.318,-.107),(.010,.302,-.105),(.020,.276,-.103),(.031,.248,-.099)]]
  a.tube('蝴蝶结飘带 · '+('左' if side<0 else '右'),pts,
           [(.006,.0019),(.011,.0020),(.013,.0018),(.012,.0016)],'mint',16,3)
 a.tube('蝴蝶结背面系结固定带',[(0,.321,-.092),(0,.321,-.110)],[(.0055,.0055)]*2,'mint',20,1)
 a.tube('蝴蝶结黄铜色扣心',[(0,.310,-.112),(0,.329,-.112)],[(.007,.0045),(.007,.0045)],'gold',24,1)
 # A pair of small warm gold shirt buttons below the bow: restrained accent.
 for y,z in [(.186,-.079),(.125,-.076)]:
  a.tube('衣襟金色小扣',[(0,y,z+.002),(0,y,z-.003)],[(.0045,.0045)]*2,'gold',24,1)
  # label aliases would collapse report.parts; distinct geometry still native.
  name='衣襟金色小扣 '+str(round(y*1000))+'mm'
  idx=a.parts[-1]['node'];a.parts[-1]['label']=name
  s.parts.pop('衣襟金色小扣');s.parts[name]=idx
  dump(s.out/'design-parts.json',a.parts)
 dump(s.out/'design.json',{'title':'N28 SEABREEZE 海风水手衫','coordinates':'native glTF Y up / front -Z / metres',
   'palette':PALETTE,'parts':a.parts,'torsoProfile':TORSO,'cut':{'rows':[CUT_BOTTOM,CUT_TOP],'halfSegments':CUT_HALF},
   'sleeveRoots':{str(side):root_boundary(side) for side in (-1,1)},
   'designLimits':['One thin-shell torso; real hem, neckline and both armholes. Independent sleeve tubes with coincident root edges (not welded).',
   'Sailor collar and cuff overlays are modeled cloth surfaces; the mint collar edge is native face-group material assignment; no thickness or cloth simulation claim.',
   'Unbound static garment, no human fit, rig, skinning, cloth physics or avatar claim.',
   'Original native RGB/default PBR; no texture/scan or external model imports.']})
 s.finish()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--runtime',type=Path,required=True)
 args=p.parse_args();s=SailorStudio(args.out.resolve(),args.runtime.resolve())
 try:make(s)
 finally:s.stop()
