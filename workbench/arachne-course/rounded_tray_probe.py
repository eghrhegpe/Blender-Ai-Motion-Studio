#!/usr/bin/env python3
import argparse,sys,json,subprocess,math
from pathlib import Path
HELPER=Path(__file__).resolve().parents[2]/'courses/n31-native-pleated-shorts'
sys.path.insert(0,str(HELPER))
from native_studio import Studio,mesh_info,dump
class Tray(Studio):
 def api(self,method,path,data=None):
  if method=='POST' and path=='/api/projects': data={**data,'name':'海雾 · 圆角收纳托盘'}
  return super().api(method,path,data)
 def logical(self):
  result=json.loads(subprocess.check_output([str(self.node),str(HELPER/'native_rows.mjs'),str(self.c),str(self.cp/f'{len(self.steps):03}.glb'),'0'],env=self.env,text=True))
  dump(self.auth/f'rows-{len(self.steps):03}.json',result)
  return result['selected']
parser=argparse.ArgumentParser(description='Native rounded tray geometry probe; no imported mesh')
parser.add_argument('--out',required=True,type=Path)
parser.add_argument('--runtime',required=True,type=Path)
args=parser.parse_args()
s=Tray(args.out.resolve(),args.runtime.resolve())
try:
 s.op('创建平面',{'type':'addPrimitive','shape':'plane','position':[0,0,0],'scale':.2,'segments':32})
 p,f,b,n=mesh_info(s.current,0);print('BASE',b,n,flush=True)
 spans=[hi-lo for lo,hi in b]; axes=[i for i,x in enumerate(spans) if x>1e-8]; assert len(axes)==2
 sizes=[.18,.12]; moves=[]
 for i,q in s.logical():
  r=q[:]
  for a,w in zip(axes,sizes):r[a]=(q[a]-sum(b[a])/2)*w/spans[a]
  moves.append([i,r])
 s.op('设置180×120毫米平面',{'type':'vertexPatch','node':0,'primitive':0,'moves':moves})
 corners=[]
 for a in [-1,1]:
  for c in [-1,1]:
   target=[0.,0.,0.];target[axes[0]]=a*.09;target[axes[1]]=c*.06;corners.append(target)
 for j,target in enumerate(corners):
  i,xyz=min(s.logical(),key=lambda v:math.dist(v[1],target));assert math.dist(xyz,target)<1e-5,(xyz,target)
  r=s.op(f'第{j+1}角：12毫米六段圆角',{'type':'vertexBevel','node':0,'primitive':0,'vertices':[i],'mm':12,'segments':6,'roundCorners':True})
  print('SELECTION',r.get('meshSelection'),flush=True)
 p,f,b,n=mesh_info(s.current,0);print('ROUNDED',b,len(p),len(f),flush=True)
 # Select a face from the actual planar native polygon, operation expands to logical face.
 r=s.op('挤出托盘坯体 12 毫米',{'type':'extrude','node':0,'primitive':0,'triangles':[0],'mm':12})
 print('EXTRUDED',mesh_info(s.current,0)[2],r.get('meshSelection'),flush=True)
 p,f,b,n=mesh_info(s.current,0);axis=next(i for i in range(3) if i not in axes)
 # Actual raised cap is farthest from original plane. Select all its triangles.
 top=max((a for a in b[axis]),key=abs)
 tris=[i for i,t in enumerate(f) if all(abs(p[v][axis]-top)<1e-6 for v in t)]
 assert tris
 r=s.op('内插托盘边缘 5 毫米',{'type':'inset','node':0,'primitive':0,'triangles':tris,'mm':5})
 print('INSET',r.get('meshSelection'),flush=True)
 sel=r.get('meshSelection') or {}; print('INSET KEYS',sel,flush=True)
 # Native selection returns triangles for the inset face, use those, not arbitrary face guessing.
 tris=sel.get('triangles')
 assert tris,sel
 s.op('下挤内腔 8 毫米',{'type':'extrude','node':0,'primitive':0,'triangles':tris,'mm':-8})
 s.finish()
finally:s.stop()
