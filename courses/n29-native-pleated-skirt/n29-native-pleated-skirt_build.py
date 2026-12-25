#!/usr/bin/env python3
"""N29 SEABREEZE · standalone knife-pleated sailor skirt.
Native Arachne loft, vertexPatch and actual face groups; no imported mesh.
Y-up metres, front -Z. A continuous thin cloth sheet, not a simulated garment.
"""
from __future__ import annotations
import argparse, hashlib, inspect, json, math, subprocess
from pathlib import Path
from native_studio import Studio,dump,unpack,mesh_info

PLEATS=16
SEG=4*PLEATS
PALETTE={
 'navy':('Midnight blue sailor cloth','#1F3852'),
 'mint':('Sea-glass braid','#B0DFCE'),
 'ivory':('Soft ivory detail','#EDE2CA'),
 'gold':('Brushed warm gold','#C6A16B'),
}
# y, ellipse radius x, ellipse radius z, crease strength, fold depth metres.
# The y rows include woven hem stripes; the folded top slips behind a separate waistband.
PROFILE=[
 (.000,.250,.177,1,.024),
 (.006,.249,.176,1,.024),
 (.013,.247,.175,1,.024),
 (.019,.245,.174,1,.024),
 (.025,.244,.173,1,.024),
 (.061,.232,.164,1,.023),
 (.133,.212,.142,1,.021),
 (.229,.183,.114,1,.016),
 (.296,.163,.091,1,.011),
 (.328,.159,.082,1,.007),
 (.345,.158,.080,1,.006),
]
# One pleat advances almost a cell, turns back behind its face, then returns
# forward on the underlay. Merely oscillating a radius cannot produce this.
def ring(i, crease):
 y,rx,rz,strength,depth=PROFILE[i]
 k=strength*crease;dep=depth*crease
 result=[]
 for a in range(PLEATS):
  for j,(u,d) in enumerate(zip((0,.84,.40,.88),(0,0,1,1))):
   fraction=j/4+(u-j/4)*k
   t=2*math.pi*(a+fraction)/PLEATS
   result.append(((rx-dep*d)*math.cos(t),y,-(rz-dep*d)*math.sin(t)))
 return result

class SkirtStudio(Studio):
 def op(self,label,request):
  sources=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.function}
   for f in inspect.stack(context=0)[1:] if Path(f.filename).name=='create_skirt.py']
  r=super().op(label,request)
  self.steps[-1].update({'sourceFile':sources[0]['file'],'sourceLine':sources[0]['line'],'sourceCallStack':sources})
  dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb',
       'initialSha256':hashlib.sha256(self.checkpoint_initial.read_bytes()).hexdigest(),'steps':self.steps})
  return r

def node_count(s):return len(unpack(s.current)[0].get('nodes',[]))
def native_rows(s,node):
 return json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('native_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),str(node)],env=s.env,text=True))
def paint(s,node,mat,label,selected=None):
 name,color=PALETTE[mat];mode='new' if name not in s.materials else 'existing'
 op={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':name}
 if mode=='new':op['color']=color
 if selected is not None:op['parts']=[{'primitive':0,'selected':selected}]
 s.op(label,op);s.materials.add(name)

def patch_profile(s,node,old_rings,new_rings,label):
 """Resolve logical render IDs using actual positions; every source row is verified."""
 native=native_rows(s,node);assert len(native['selected'])==len(PROFILE)*SEG,len(native['selected'])
 lookup={}
 def key(p):return tuple(round(f,5) for f in p)
 for i,rr in enumerate(old_rings):
  for j,p in enumerate(rr):
   k=key(p);assert k not in lookup;lookup[k]=(i,j)
 moves=[];seen=set()
 for idx,p in native['selected']:
  i,j=lookup[key(p)]
  assert (i,j) not in seen;seen.add((i,j))
  moves.append([idx,[round(float(v),9) for v in new_rings[i][j]]])
 dump(s.auth/f'native-logical-rows-{len(s.steps)+1:03}.json',native)
 s.op(label,{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})

def paint_band(s,node,i,rings,mat,label):
 """Choose real face groups whose corners match the specified profile band."""
 def key(rr):return tuple(sorted(tuple(round(x,5) for x in p) for p in rr))
 expected_vertices={tuple(round(x,5) for x in v) for v in rings[i]+rings[i+1]}
 actual=json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('face_rows.mjs')),str(s.c),str(s.cp/f'{len(s.steps):03}.glb'),str(node)],env=s.env,text=True))
 picked=[f for f in actual if all(tuple(round(x,5) for x in p) in expected_vertices for p in f['points'])]
 assert len(picked)==SEG,(label,len(picked))
 selected=sorted(t for f in picked for t in f['triangles']);assert len(selected)==2*SEG
 dump(s.auth/f'band-{i}-faces.json',picked)
 paint(s,node,mat,label,selected)

def make(s):
 sections=[[0,0,y*1000,rx*1000,rz*1000] for y,rx,rz,_,_ in PROFILE]
 s.op('原生放样 · 收腰至展开下摆',{'type':'loft','sections':sections,'segments':SEG,'count':1,'twist':0,'cap':False,'position':[0,0,0]})
 node=0;assert node_count(s)==1
 baseline=[ring(i,0) for i in range(len(PROFILE))]
 partial=[ring(i,.65) for i in range(len(PROFILE))]
 final=[ring(i,1) for i in range(len(PROFILE))]
 patch_profile(s,node,baseline,partial,'单向褶皱起形 · 先塑造较浅的折返')
 patch_profile(s,node,partial,final,'加深16个真实折返 · 腰部释放至展开下摆')
 paint(s,node,'navy','全裙实际网格 · 海军蓝面料')
 paint_band(s,node,1,final,'mint','下摆织带：分配64个实际面组')
 # The higher band is in the original navy primitive; after painting the
 # lower band the indices are read again from the *current* native GLB.
 paint_band(s,node,3,final,'ivory','第二道细织带：再次查询实际面组')
 # Smooth waistband: independent sewing overlap, over the tucked folded top.
 belt_profile=[(.322,.165,.087),(.328,.164,.086),(.387,.160,.082),(.394,.158,.080)]
 belt=node_count(s)
 s.op('原生放样 · 独立腰头覆盖折褶上缘',{'type':'loft','sections':[[0,0,y*1000,rx*1000,rz*1000] for y,rx,rz in belt_profile],'segments':SEG,'count':1,'twist':0,'cap':False,'position':[0,0,0]})
 paint(s,belt,'navy','腰头赋海军蓝');s.parts['独立腰头']=belt
 # Small shank and front disk in the same closed native loft, all outside the waistband.
 for i,x in enumerate((-.034,.034),1):
  y=.374; rx=.164+(.160-.164)*(y-.328)/(.387-.328)
  rz=.086+(.082-.086)*(y-.328)/(.387-.328)
  z=-rz*math.sqrt(1-(x/rx)**2)-.00065
  n=node_count(s)
  sec=[[x*1000,-(z-d)*1000,y*1000,r,r] for d,r in [(0,1.3),(.0015,1.3),(.002,5.0),(.005,4.3)]]
  s.op('原生放样 · 腰头带短扣脚黄铜扣 '+str(i),{'type':'loft','sections':sec,'segments':20,'count':1,'twist':0,'cap':True,'position':[0,0,0]})
  paint(s,n,'gold','黄铜扣赋色 '+str(i));s.parts['腰头黄铜扣 '+str(i)]=n
 s.parts['连续百褶裙身']=0
 dump(s.out/'design.json',{'title':'N29 SEABREEZE 海风百褶裙','coordinates':'native glTF Y up / front -Z / metres','palette':PALETTE,'pleats':PLEATS,'verticesPerPleat':4,'profile':PROFILE,'rings':final,'skirtNode':0,'waistbandProfile':belt_profile,'parts':s.parts,
  'designLimits':['Single direction knife pleats use negative angular advance on the foldback segment, not a sinusoidal radial perturbation.',
  'One continuous thin-shell skirt with open top and hem; independent overlapping waistband (not welded). No cloth thickness or simulation claim.',
  'Independent static garment, no human fit, binding or avatar claim.',
  'Two material bands assigned to true current native faces, no detached stripe meshes.']})
 s.finish()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--runtime',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
 s=SkirtStudio(args.out.resolve(),args.runtime.resolve())
 try:make(s)
 finally:s.stop()
