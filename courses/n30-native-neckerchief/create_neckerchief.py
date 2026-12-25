#!/usr/bin/env python3
"""N30 SEABREEZE · native draped sailor neckerchief.
The cloth is geometry, not a simulated garment or tied physics. Each independent
editable ribbon is a native loft plus native vertex patches; material trim comes
from native selected faces. All coordinates Y-up, front -Z, metres.
"""
from __future__ import annotations
import argparse,hashlib,inspect,json,math,subprocess
from pathlib import Path
from native_studio import Studio,dump,unpack,mesh_info

SEG=16
PALETTE={'navy':('Midnight blue sailor cloth','#1F3852'),'mint':('Sea-glass braid','#B0DFCE'),'ivory':('Soft ivory detail','#EDE2CA'),'gold':('Brushed warm gold','#C6A16B')}
# Ordered continuous centerline goes from left front through the rear neck to
# the right front. Profile includes full width and twist in degrees.
NECK=[
 ((-.008,.096,-.100),.012,7),
 ((-.012,.111,-.102),.016,12),
 ((-.036,.132,-.084),.030,30),
 ((-.069,.150,-.067),.040,22),
 ((-.092,.182,-.037),.052,8),
 ((-.104,.201,.002),.070,-6),
 ((-.097,.213,.040),.087,-12),
 ((-.070,.216,.071),.104,-7),
 ((-.038,.214,.084),.119,-3),
 ((0,.210,.088),.130,0),
 ((.038,.214,.084),.119,3),
 ((.070,.216,.071),.104,7),
 ((.097,.213,.040),.087,12),
 ((.104,.201,.002),.070,6),
 ((.092,.178,-.037),.052,-8),
 ((.069,.147,-.069),.040,-18),
 ((.036,.132,-.096),.030,-28),
 ((.012,.111,-.122),.016,-12),
 ((.008,.096,-.122),.012,-7)]
# Tails intentionally cross in front projection at the gathered origin; one
# remains in front of the other. They diverge beneath the binding.
TAIL_L=[
 ((.006,.102,-.110),.018,-20),
 ((-.007,.078,-.109),.027,-14),
 ((-.020,.044,-.110),.042,-8),
 ((-.035,.009,-.113),.053,-14),
 ((-.049,-.033,-.121),.055,-26),
 ((-.060,-.070,-.119),.042,-32),
 ((-.066,-.102,-.110),.005,-17)]
TAIL_R=[
 ((-.006,.103,-.134),.018,14),
 ((.008,.078,-.138),.029,22),
 ((.024,.047,-.140),.043,10),
 ((.036,.013,-.136),.056,-8),
 ((.041,-.024,-.127),.056,-22),
 ((.047,-.058,-.121),.036,-30),
 ((.048,-.079,-.113),.005,-12)]

def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(v):
 n=math.sqrt(dot(v,v));assert n>1e-9;return mul(v,1/n)
def basis(profile,i,kind,twist):
 p=profile[i][0];tan=unit(sub(profile[min(i+1,len(profile)-1)][0],profile[max(0,i-1)][0]))
 # Neck ribbon drapes outward and downward. Tail ribbon lies across X,
 # turning its face as its centerline gently leans.
 target=(p[0]*5,-.84,p[2]*5) if kind=='neck' else (1,0,0)
 if kind=='neck' and min(i,len(profile)-1-i)<2:target=(-1,0,0) if i<2 else (1,0,0)
 x=unit(sub(target,mul(tan,dot(target,tan))))
 y=unit(cross(tan,x))
 a=math.radians(profile[i][2])*twist
 return add(mul(x,math.cos(a)),mul(y,math.sin(a))),add(mul(x,-math.sin(a)),mul(y,math.cos(a)))
def ring_profile(profile,kind,twist):
 rings=[]
 for i,(p,w,_) in enumerate(profile):
  x,y=basis(profile,i,kind,twist)
  # Half thickness stays at about 1 mm; broad ribbon's radius is width/2.
  # Elliptical cross section gives folded-over cloth edges, not a solid slab.
  thickness=.0011 if kind=='neck' else (.0008 if i==len(profile)-1 else .00115)
  rings.append([add(p,add(mul(x,w*.5*math.cos(2*math.pi*j/SEG)),mul(y,thickness*math.sin(2*math.pi*j/SEG)))) for j in range(SEG)])
 return rings

class ScarfStudio(Studio):
 def op(self,label,request):
  src=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.function} for f in inspect.stack(context=0)[1:] if Path(f.filename).name=='create_neckerchief.py']
  r=super().op(label,request)
  self.steps[-1].update({'sourceFile':src[0]['file'],'sourceLine':src[0]['line'],'sourceCallStack':src})
  dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb','initialSha256':hashlib.sha256(self.checkpoint_initial.read_bytes()).hexdigest(),'steps':self.steps})
  return r
def count(s):return len(unpack(s.current)[0].get('nodes',[]))
def nodes_rows(s,node):
 return json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('native_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),str(node)],env=s.env,text=True))
def paint(s,node,mat,label,selected=None):
 name,col=PALETTE[mat];mode='new' if name not in s.materials else 'existing'
 req={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':name}
 if mode=='new':req['color']=col
 if selected is not None:req['parts']=[{'primitive':0,'selected':selected}]
 s.op(label,req);s.materials.add(name)
def key(p):return tuple(round(x,6) for x in p)
def patch(s,node,old,new,label):
 rows=nodes_rows(s,node);assert len(rows['selected'])==sum(map(len,old)),(label,len(rows['selected']))
 known=[(q,(i,j)) for i,rr in enumerate(old) for j,q in enumerate(rr)]
 assert len({key(q) for q,_ in known})==sum(map(len,old))
 seen=set();moves=[]
 for idx,p in rows['selected']:
  q,(i,j)=min(known,key=lambda v:math.dist(p,v[0]));assert math.dist(p,q)<1e-6
  assert (i,j) not in seen;seen.add((i,j))
  moves.append([idx,[round(v,9) for v in new[i][j]]])
 dump(s.auth/f'native-logical-rows-{len(s.steps)+1:03}.json',rows)
 s.op(label,{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})
def choose_faces(s,node,rings,face_cells,label):
 expect={tuple(sorted([(i,j),(i,(j+1)%SEG),(i+1,(j+1)%SEG),(i+1,j)])) for i,j in face_cells}
 known=[(q,(i,j)) for i,rr in enumerate(rings) for j,q in enumerate(rr)]
 def ring_id(p):
  q,ij=min(known,key=lambda v:math.dist(p,v[0]))
  assert math.dist(p,q)<1e-6
  return ij
 faces=json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('face_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),str(node)],env=s.env,text=True))
 picked=[f for f in faces if tuple(sorted(ring_id(q) for q in f['points'])) in expect]
 assert len(picked)==len(expect),(label,len(picked),len(expect))
 tris=sorted(t for f in picked for t in f['triangles']);assert len(tris)==2*len(expect)
 dump(s.auth/f'native-faces-{len(s.steps)+1:03}.json',picked)
 return tris

def ribbon(s,label,profile,kind,trim,mat='navy'):
 node=count(s)
 # Build a flat, width-varying straight native strip blank first.
 # It already carries the desired width profile, not a fake finished mesh.
 y=0;sections=[];baseline=[]
 for i,(p,w,_) in enumerate(profile):
  if i:y+=math.dist(p,profile[i-1][0])
  t=.0011 if kind=='neck' else (.0008 if i==len(profile)-1 else .00115)
  sections.append([0,0,y*1000,w*500,t*1000])
  baseline.append([(w*.5*math.cos(2*math.pi*j/SEG),y,-t*math.sin(2*math.pi*j/SEG)) for j in range(SEG)])
 s.op('原生放样 · '+label+' 变宽直坯',{'type':'loft','sections':sections,'segments':SEG,'count':1,'twist':0,'cap':True,'position':[0,0,0]})
 plain=ring_profile(profile,kind,0)
 final=ring_profile(profile,kind,1)
 patch(s,node,baseline,plain,'弯曲路径 · '+label)
 patch(s,node,plain,final,'横截面旋转 · '+label)
 paint(s,node,mat,'主面料 · '+label)
 # The outer edge's four native side face columns wrap around the cloth edge.
 cols=(14,15,0,1)
 picked=choose_faces(s,node,final,[(i,j) for i in range(len(final)-1) for j in cols],label)
 paint(s,node,trim,'真实边缘织带 · '+label,picked)
 s.parts[label]=node
 return {'node':node,'name':label,'profile':profile,'rings':final,'kind':kind,'trim':trim}

def make(s):
 parts=[]
 parts.append(ribbon(s,'颈后宽片与V形两肩',NECK,'neck','mint'))
 parts.append(ribbon(s,'左垂尾 · 较长',TAIL_L,'tail','ivory'))
 parts.append(ribbon(s,'右垂尾 · 前侧叠压',TAIL_R,'tail','mint'))
 # Deliberate central binding sleeve surrounds the gathered ends; open at
 # both ends, following a slightly inclined asymmetrical silhouette.
 n=count(s)
 binding=[(.081,0,-.122,.030,.026),(.086,0,-.122,.027,.0258),(.092,0,-.122,.0245,.0295),(.098,0,-.122,.0255,.0345),(.104,0,-.122,.027,.0335),(.1075,0,-.122,.031,.036)]
 sect=[[x*1000,-z*1000,y*1000,rx*1000,rz*1000] for y,x,z,rx,rz in binding]
 s.op('原生放样 · 独立束结卷套，保留上下开口',{'type':'loft','sections':sect,'segments':32,'count':1,'twist':0,'cap':False,'position':[0,0,0]})
 paint(s,n,'ivory','束结奶白面料');s.parts['中央束结']=n
 # Native face rings of the band are assigned a mint stripe. Use actual face
 # y coordinates (not guessed IDs), because offset loft frames vary.
 ff=json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('face_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),str(n)],env=s.env,text=True))
 # Identify one middle strip by centers and native corners nearest nominal row.
 picks=[v for v in ff if all(abs(q[1]-.086)<1e-6 or abs(q[1]-.092)<1e-6 for q in v['points']) and any(abs(q[1]-.086)<1e-6 for q in v['points']) and any(abs(q[1]-.092)<1e-6 for q in v['points'])]
 assert len(picks)==32,('binding stripe',len(picks))
 sel=sorted(t for f in picks for t in f['triangles']);assert len(sel)==64
 dump(s.auth/f'native-faces-{len(s.steps)+1:03}.json',picks)
 paint(s,n,'mint','束结实际面组 · 薄荷装饰带',sel)
 # A tiny brass clasp sits on the front of the sleeve; separate solid part.
 m=count(s)
 s.op('原生放样 · 正面黄铜小扣',{'type':'loft','sections':[[.0,151,88,2.4,2.4],[.0,153.5,88,4.5,4.5]],'segments':20,'count':1,'twist':0,'cap':True,'position':[0,0,0]})
 paint(s,m,'gold','暖金小扣');s.parts['暖金小扣']=m
 dump(s.out/'design.json',{'title':'N30 SEABREEZE 海风水手领巾','coordinates':'native glTF Y up / front -Z / metres','palette':PALETTE,'ribbons':parts,'bindingProfile':binding,'parts':s.parts,
 'designLimits':['Independent editable thin ribbons using genuine width, turn and twist; two tails cross in front projection.',
 'Central binding is a stylized open sleeve, not a cloth-physics knot; component overlaps are not welded or sewn.',
 'No body fit, rig, skinning, physics, texture or imported model claims.']})
 s.finish()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--runtime',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
 s=ScarfStudio(args.out.resolve(),args.runtime.resolve())
 try:make(s)
 finally:s.stop()
