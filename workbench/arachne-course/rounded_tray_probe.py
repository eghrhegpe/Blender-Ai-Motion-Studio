#!/usr/bin/env python3
import argparse
from pathlib import Path
from native_rounded_profile import NamedNativeStudio,rounded_plane,mesh_info
parser=argparse.ArgumentParser(description='Native rounded tray geometry probe; no imported mesh')
parser.add_argument('--out',required=True,type=Path)
parser.add_argument('--runtime',required=True,type=Path)
args=parser.parse_args()
s=NamedNativeStudio(args.out.resolve(),args.runtime.resolve(),'海雾 · 圆角收纳托盘')
try:
 axes=rounded_plane(s,.18,.12,12,6,.2,('创建平面','设置180×120毫米平面',lambda j:f'第{j+1}角：12毫米六段圆角'))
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
