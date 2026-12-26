#!/usr/bin/env python3
from pathlib import Path
from argparse import ArgumentParser
from native_rounded_profile import NamedNativeStudio,rounded_plane,mesh_info
P=ArgumentParser();P.add_argument('--out',type=Path,required=True);P.add_argument('--runtime',type=Path,required=True);a=P.parse_args()
s=NamedNativeStudio(a.out.resolve(),a.runtime.resolve(),'MOSS · 圆角双槽调节扣')
try:
 rounded_plane(s,.044,.032,6,6,.022,('添加平面','调整44×32毫米外框',lambda j:f'第{j+1}角：6毫米六段倒角'))
 r=s.op('内插4毫米框边',{'type':'inset','node':0,'primitive':0,'triangles':[0],'mm':4})
 sel=r['meshSelection']['triangles'];assert sel
 s.op('只删除中央面，保留开放框边',{'type':'deleteElements','node':0,'mode':'face','parts':[{'primitive':0,'selected':sel}]})
 # Read the actual boundary edges. Rows are GLB render indices; coordinates
 # and one-sided triangle incidence are taken from the committed checkpoint.
 from collections import Counter
 def side_edges(central=False):
  p,f,_,_=mesh_info(s.current,0); E=Counter(tuple(sorted((q[i],q[(i+1)%3]))) for q in f for i in range(3))
  cand=[]
  for (i,j),n in E.items():
   if n!=1:continue
   u,v=p[i],p[j]
   if abs(u[0]-v[0])<1e-7 and abs(abs(u[0])-.018)<1e-6:
    if not central or min(u[2],v[2])<0<max(u[2],v[2]):cand.append((i,j))
  assert len(cand)==2,cand
  return [i for e in cand for i in e]
 rows=side_edges()
 s.op('内侧两条直边各细分两刀',{'type':'subdivideEdges','node':0,'count':2,'parts':[{'primitive':0,'selected':rows}]})
 rows=side_edges(central=True)
 print('BRIDGE ROWS',rows,flush=True)
 s.op('桥接中央两条边，形成双通孔横梁',{'type':'bridgeEdges','node':0,'segments':1,'parts':[{'primitive':0,'selected':rows}]})
 p,f,_,_=mesh_info(s.current,0)
 s.op('环形整片区域挤出4毫米',{'type':'extrude','node':0,'primitive':0,'triangles':list(range(len(f))),'mm':4})
 # Keep the real underside bound to the original paint material, while
 # assigning visible upper and side faces from the actual extruded geometry.
 # This is a true native face assignment, not a GLB post-process.
 p,f,b,n=mesh_info(s.current,0)
 bottom=b[1][0]; selected=[i for i,t in enumerate(f) if not all(abs(p[v][1]-bottom)<1e-7 for v in t)]
 assert selected and len(selected)<len(f)
 s.op('上表面和侧壁赋暖铜色，底面保留原涂装',{'type':'assignMaterial','node':0,'nodes':[0],'mode':'new','name':'Warm Brass Tone','color':'#C6A16B','parts':[{'primitive':0,'selected':selected}]})
 s.finish()
finally:s.stop()
