#!/usr/bin/env python3
"""Static separate anchor strip around middle bar with overlapping ends; native-only."""
import math,json,subprocess,zipfile,sys
from argparse import ArgumentParser
from pathlib import Path
P=ArgumentParser(description=__doc__)
for k in ('source','runtime','out'):P.add_argument('--'+k,type=Path,required=True)
P.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2])
a=P.parse_args()
src,runtime,out,repo=(x.resolve() for x in (a.source,a.runtime,a.out,a.repo))
source_dir=repo/'workbench/arachne-course'
sys.path.insert(0,str(source_dir))
from native_rounded_profile import NamedNativeStudio,dump
from native_studio import sha
source_sha=sha(src.read_bytes())
with zipfile.ZipFile(src) as z:
 assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
 raw=z.read('registration/model.glb')
assert sha(raw)=='66d393edbc78cd6a340b2f8fa378ceae5a1777cfbf8ad3283c2b98215a24b700'
s=NamedNativeStudio(out,runtime,'双槽扣 · 锚定带与运行带静态示范')
try:
 input_glb=out/'source-assembly.glb';input_glb.write_bytes(raw)
 with (out/'source-replay.json').open('xb') as f:
  subprocess.run([str(s.node),str(source_dir/'replay.mjs'),str(runtime),str(input_glb),str(out/'source-prefixes')],stdout=f,check=True)
 replay=json.loads((out/'source-replay.json').read_bytes())
 assert replay['finalByteExact'] and replay['recipeOperations']==15 and replay['storedMatrixFrames']==0
 for step in replay['rows']:
  op=dict(step['operation']);name=op.pop('nodeName')
  if op['type']=='addPrimitive' and op.get('editObject') is not True:op.pop('node')
  s.op('复用原总成 · '+name+' · '+op['type'],op)
  assert s.current==(out/'source-prefixes'/step['file']).read_bytes(),f'source state {step["index"]} differed'
 assert raw==s.current and sha(src.read_bytes())==source_sha
 # Separate narrow anchor loops nearer the central bar, below running band
 # top bridge. Its ends are routed underneath the running band's lower tail.
 # Coordinates Z (longitudinal), Y (height), millimetres in native GLB.
 def arc(z,y,r,a,b):
  return [(z+r*math.cos(math.radians(a+(b-a)*j/4)),y+r*math.sin(math.radians(a+(b-a)*j/4)))for j in range(5)]
 pts=[(-65.,-7.3),(-52.,-7.3),(-40.,-7.3),(-27.,-7.3),(-15.,-7.3),(-11.,-7.3),(-8.,-7.2),(-5.7,-6.8),(-3.7,-5.7),(-2.,-3.8),(.2,-2.0)]
 pts+=arc(2.5,1.1,2.5,-90.,0.)
 pts += [(5.,2.25)]
 pts+=arc(2.6,3.4,2.4,0.,90.)
 pts += [(0.,5.8)]
 pts += arc(-2.6,3.4,2.4,90.,180.)
 pts += [(-5.,2.),(-5.,0.),(-5.,-1.4),(-5.3,-2.9),(-6.2,-4.3),(-7.7,-5.6),(-10.1,-5.9),(-13.,-5.9),(-20.,-5.9),(-34.,-5.9),(-44.,-5.9),(-52.,-5.9)]
 sections=[[0.,-z,y,12.,.45]for z,y in pts]
 route={'basis':'separate anchor strip returns around middle bar beneath existing run strip; two overlapping free tails not sewn; static only','controlPointsZYMm':pts,'widthMm':24,'thicknessMm':.9,'nativeCoordinateSystem':'X lateral, Y height, Z longitudinal','sourceArchiveSha256':source_sha,'sourceGLBSha256':sha(raw),'nominalTailCenterYmm':[-7.3,-5.9],'nominalOverlapZmm':[-52,-13]}
 dump(out/'anchor-route.json',route)
 op={'type':'loft','sections':sections,'segments':16,'count':2,'twist':0,'cap':True,'position':[0,0,0]}
 s.op('独立锚定带 · 绕中梁回到双层带尾',op)
 rect=json.loads(subprocess.check_output([str(s.node),str(source_dir/'strap_profile.mjs'),str(s.c),str(s.cp/'016.glb'),str(s.auth/'op-016.json'),'2'],env=s.env,text=True));dump(out/'anchor-section-mapping.json',rect)
 s.op('锚定带圆角矩形截面 · 24×0.9毫米',{'type':'vertexPatch','node':2,'primitive':0,'moves':rect['moves']})
 s.op('区分锚定带 · 暖陶土红',{'type':'assignMaterial','node':2,'nodes':[2],'mode':'new','name':'Terracotta Anchor Webbing','color':'#B45C4B'})
 s.finish()
 assert sha(src.read_bytes())==source_sha
finally:s.stop()
