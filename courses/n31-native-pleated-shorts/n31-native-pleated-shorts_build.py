#!/usr/bin/env python3
"""N31 SEABREEZE · original high-waisted double-pleat shorts.
One continuous native shell from open trunk loft + real bridge of front/rear
boundary arcs + native edge extrusion. No imported geometry/replaceTriangles,
no two intersecting tubes, no avatar. Y-up metres/front -Z.
"""
from __future__ import annotations
from pathlib import Path
import argparse,hashlib,inspect,json,math,subprocess
from native_studio import Studio,dump,unpack,mesh_info
SEG=32
PALETTE={'navy':('Midnight blue sailor cloth','#1F3852'),'mint':('Sea-glass braid','#B0DFCE'),'ivory':('Soft ivory detail','#EDE2CA'),'gold':('Brushed warm gold','#C6A16B')}
PROFILE=[
 (.130,.180,.100),(.160,.183,.105),(.200,.178,.106),
 (.239,.166,.098),(.268,.159,.090),(.285,.156,.084),
 (.296,.155,.081),(.303,.156,.082),(.325,.153,.079),(.332,.152,.078)]
LEG_LEVELS=(.075,.015,.008,0.)
FIRST_OUT=.012

class ShortsStudio(Studio):
 def op(self,label,request):
  sources=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.function}
   for f in inspect.stack(context=0)[1:] if Path(f.filename).name=='create_shorts.py']
  r=super().op(label,request)
  self.steps[-1].update({'sourceFile':sources[0]['file'],'sourceLine':sources[0]['line'],'sourceCallStack':sources})
  dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb',
       'initialSha256':hashlib.sha256(self.checkpoint_initial.read_bytes()).hexdigest(),'steps':self.steps})
  return r

def boundary(s):
 return json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('native_boundary.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),'0'],env=s.env,text=True))
def edges(loop):return [v for i,a in enumerate(loop) for v in (a['row'],loop[(i+1)%len(loop)]['row'])]
def checkpoint_boundary(s,label):
 b=boundary(s);dump(s.auth/f'boundary-{len(s.steps):03}.json',{'label':label,**b})
 assert b['nonManifoldEdges']==b['sameDirectionEdges']==0
 assert b['vertices']-b['edges']+b['faces']==2-len(b['loops']),b
 return b
def ringpoint(i,j):
 y,rx,rz=PROFILE[i];t=2*math.pi*j/SEG
 return (rx*math.cos(t),y,-rz*math.sin(t))
def paint(s,node,mat,label,selected=None):
 name,col=PALETTE[mat];mode='new' if name not in s.materials else 'existing'
 req={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':name}
 if mode=='new':req['color']=col
 if selected is not None:req['parts']=[{'primitive':0,'selected':selected}]
 s.op(label,req);s.materials.add(name)
def native_rows(s):
 return json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('native_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),'0'],env=s.env,text=True))
def patch(s,label,fn):
 native=native_rows(s);moves=[];matched=0
 for idx,p in native['selected']:
  q=fn(p)
  if q is None:continue
  if math.dist(p,q)<1e-9:continue
  matched+=1;moves.append([idx,[round(float(x),9) for x in q]])
 assert matched
 dump(s.auth/f'native-logical-rows-{len(s.steps)+1:03}.json',native)
 s.op(label,{'type':'vertexPatch','node':0,'primitive':0,'moves':moves})
 return matched
def mix(a,b,t):return a+(b-a)*t
def compress_x(u):
 # Narrow at the inner saddle; preserve outer hip profile.
 a=.180*math.cos(7*2*math.pi/32)
 if u<=a:return u*.015/a
 if u<.080:return mix(.015,.080,(u-a)/(.080-a))
 return u
def saddle_y(x,z):
 return .130-.022*max(0,1-abs(x)/.090)*max(0,1-(z/.1)**2)
def sculpt_base(p):
 x,y,z=p
 if y>.130001:return None
 if abs(y-.130)<1e-6:return (math.copysign(compress_x(abs(x)),x),saddle_y(x,z),z)
 j=min(range(len(LEG_LEVELS)),key=lambda k:abs(y-LEG_LEVELS[k]))
 assert abs(y-LEG_LEVELS[j])<1e-6,p
 side=1 if x>0 else -1;u=abs(x)-FIRST_OUT
 # Map the root D-shaped leg ring to a natural oval in the same angular order.
 t=math.atan2(z/.10,(u-.107)/.073)
 cx=.106;rx=.079 if j==0 else .082
 rz=.094 if j==0 else .093
 x1=cx+rx*math.cos(t);z1=rz*math.sin(t)
 alpha=.64 if j==0 else 1.
 x2=mix(compress_x(u),x1,alpha);z2=mix(z,z1,alpha)
 y2=LEG_LEVELS[j]-(.009*max(0,1-u/.09)*max(0,1-(z/.1)**2) if j==0 else 0)
 # Turned hem: slight 1mm outward easing on actual final row.
 if j==3:x2=cx+(x2-cx)*1.012;z2*=1.012
 return (side*x2,y2,z2)

# Fold front j5..7 and mirrored j11..9. Reverse x advance at j6→7;
# use real front-to-back depth so this is not a painted line.
FOLD_STRENGTH={.160:.08,.200:.40,.239:.88,.268:.96,.285:.91,.296:.53,.303:.12}
def pleat_target(i,j):
 p=ringpoint(i,j);y,rx,rz=PROFILE[i]
 k=FOLD_STRENGTH.get(y,0)
 if not k or j not in (5,6,7,9,10,11):return p
 jj=j if j<8 else 16-j;sign=1 if j<8 else -1
 targets={5:(.565,-.860),6:(.340,-1.055),7:(.385,-.945)}
 u,v=targets[jj];return (math.copysign(mix(abs(p[0]),u*rx,k),sign),y,mix(p[2],v*rz,k))
def sculpt_pleats(p):
 x,y,z=p
 i=min(range(len(PROFILE)),key=lambda i:abs(y-PROFILE[i][0]))
 if abs(y-PROFILE[i][0])>1e-6 or PROFILE[i][0] not in FOLD_STRENGTH:return None
 j=min(range(SEG),key=lambda j:math.dist(p,ringpoint(i,j)))
 if math.dist(p,ringpoint(i,j))>1e-6:return None
 return pleat_target(i,j)
def select_bands(s):
 faces=json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('face_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),'0'],env=s.env,text=True))
 return faces
def assign_bands(s,lo,hi,expected,mat,label):
 ff=select_bands(s)
 picked=[f for f in ff if all(abs(p[1]-lo)<1e-6 or abs(p[1]-hi)<1e-6 for p in f['points']) and any(abs(p[1]-lo)<1e-6 for p in f['points']) and any(abs(p[1]-hi)<1e-6 for p in f['points'])]
 selected=sorted(t for f in picked for t in f['triangles'])
 assert len(selected)==expected,(label,len(picked),len(selected),expected)
 dump(s.auth/f'native-faces-{len(s.steps)+1:03}.json',picked)
 paint(s,0,mat,label,selected)
def make(s,triangulate=False):
 sections=[[0,0,y*1000,rx*1000,rz*1000] for y,rx,rz in PROFILE]
 s.op('原生腰臀放样 · 保留上下开放环',{'type':'loft','sections':sections,'segments':SEG,'count':1,'twist':0,'cap':False,'position':[0,0,0]})
 b=checkpoint_boundary(s,'two boundary loops');assert sorted(map(len,b['loops']))==[32,32]
 bottom=min(b['loops'],key=lambda L:sum(v['p'][1] for v in L)/len(L))
 def v(j):
  q=min(bottom,key=lambda m:math.dist(m['p'],ringpoint(0,j)));assert math.dist(q['p'],ringpoint(0,j))<1e-6
  return q['row']
 selected=[v(j) for j in (7,8,8,9,23,24,24,25)]
 s.op('桥接前后裆部两段真实边 · 形成双腿开口',{'type':'bridgeEdges','node':0,'nodes':[0],'parts':[{'primitive':0,'selected':selected}],'segments':5})
 b=checkpoint_boundary(s,'three boundary loops after crotch bridge');assert sorted(map(len,b['loops']))==[19,19,32]
 for side in [-1,1]:
  b=boundary(s);legs=[L for L in b['loops'] if min(n['p'][1] for n in L)>.125 and max(n['p'][1] for n in L)<.135]
  low=max(legs,key=lambda L:side*sum(v['p'][0] for v in L)/len(L))
  s.op('原生边挤出 · '+('左' if side<0 else '右')+'裤腿轮廓',{'type':'extrudeEdges','node':0,'nodes':[0],'parts':[{'primitive':0,'selected':edges(low)}],'offset':[side*FIRST_OUT,0,LEG_LEVELS[0]-.130]})
  checkpoint_boundary(s,'leg edge extrusion')
 for i in range(1,len(LEG_LEVELS)):
  b=boundary(s);legs=[L for L in b['loops'] if all(abs(n['p'][1]-LEG_LEVELS[i-1])<1e-6 for n in L)];assert len(legs)==2
  s.op(['','双腿环同步下拉 · 自然裤长','双腿实际裤口窄织带','双腿末端边环 · 留开口'][i],{'type':'extrudeEdges','node':0,'nodes':[0],'parts':[{'primitive':0,'selected':sum(map(edges,legs),[])}],'offset':[0,0,LEG_LEVELS[i]-LEG_LEVELS[i-1]]})
  checkpoint_boundary(s,'both legs edge extrusion')
 patch(s,'逐顶点塑形 · 内收裆桥并圆化双腿口',sculpt_base)
 checkpoint_boundary(s,'shaped crotch and legs')
 if triangulate:
  # Only front faces incident to planned pleat vertices are triangulated
  # while still uncreased. The bridge, legs and rest of the shell keep quads.
  ff=select_bands(s)
  picked=[f for f in ff if any((q:=sculpt_pleats(p)) is not None and math.dist(p,q)>1e-8 for p in f['points'])]
  selection=sorted(t for f in picked for t in f['triangles'])
  assert 0<len(selection)<len(mesh_info(s.current,0)[1])
  dump(s.auth/f'native-faces-{len(s.steps)+1:03}.json',picked)
  s.op('前褶局部三角化 · 保留裆部与腿部原生四边面',{'type':'triangulateFaces','node':0,'nodes':[0],'parts':[{'primitive':0,'selected':selection}]})
  checkpoint_boundary(s,'native local triangulation')
 changed=patch(s,'前腰双褶 · 每侧真实折返与深度',sculpt_pleats)
 checkpoint_boundary(s,'front twin pleats')
 paint(s,0,'navy','整件相连裤身 · 海军蓝面料')
 assign_bands(s,.008,.015,76,'ivory','双裤口同源面组 · 象牙织边')
 assign_bands(s,0,.008,76,'mint','双裤口末端面组 · 薄荷织边')
 # One warm-gold clasp visually anchors the high waist; independent solid.
 s.op('原生小放样 · 腰头暖金扣',{'type':'loft','sections':[[0,81.5,314,2,2],[0,84.3,314,4.5,4.5]],'segments':20,'count':1,'twist':0,'cap':True,'position':[0,0,0]})
 paint(s,1,'gold','腰扣赋色');s.parts={'一体三开口双褶裤身':0,'独立腰头扣':1}
 dump(s.out/'design.json',{'title':'N31 SEABREEZE 海风高腰双褶短裤','coordinates':'native glTF Y up / front -Z / metres','palette':PALETTE,'profile':PROFILE,'legLevels':LEG_LEVELS,'parts':s.parts,'pleatChangedVertices':changed,'pleatRings':[[pleat_target(i,j) for j in range(SEG)] for i in range(len(PROFILE))],'bridgeSegments':5,
  'designLimits':['Single connected thin shell, actual front/back boundary bridge and native leg edge extrusion; waist and both leg exits intentionally open.',
  'Front twin folds sculpted from real native vertices, not painted stripes; no cloth mechanics or body fit claim.',
  'Independent clasp is stylized static hardware, not a sewn fixture.']})
 s.finish()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--runtime',type=Path,required=True);p.add_argument('--triangulate',action='store_true');args=p.parse_args()
 s=ShortsStudio(args.out.resolve(),args.runtime.resolve())
 try:make(s,args.triangulate)
 finally:s.stop()
