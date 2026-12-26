#!/usr/bin/env python3
"""Second static endpoint pose: exchange exactly 10mm of the straight run tails.
Not a simulated slider or cloth solve; tail vertex positions are reparameterized.
Central crossing and anchor remain static; material-point sliding is not simulated."""
import sys,json,subprocess,zipfile
from argparse import ArgumentParser
from pathlib import Path
P=ArgumentParser(description=__doc__)
for k in ('source','runtime','out'):P.add_argument('--'+k,type=Path,required=True)
P.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2])
a=P.parse_args()
src,runtime,out,repo=(x.resolve() for x in (a.source,a.runtime,a.out,a.repo))
source_dir=repo/'workbench/arachne-course';sys.path.insert(0,str(source_dir))
from native_rounded_profile import NamedNativeStudio,dump
from native_studio import sha,mesh_info
source_sha=sha(src.read_bytes())
with zipfile.ZipFile(src) as z:
 assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()));raw=z.read('registration/model.glb')
assert sha(raw)=='2ce13a75c738085f176d99a16e73e4dd92a8af2abaea81ad335fd54ba9614717','unsupported folded slider geometry'
s=NamedNativeStudio(out,runtime,'双槽扣 · 第二静态穿带位置')
try:
 input_glb=out/'source-assembly.glb';input_glb.write_bytes(raw)
 with (out/'source-replay.json').open('xb') as f:
  subprocess.run([str(s.node),str(source_dir/'replay.mjs'),str(runtime),str(input_glb),str(out/'source-prefixes')],stdout=f,check=True)
 replay=json.loads((out/'source-replay.json').read_bytes());assert replay['finalByteExact'] and replay['recipeOperations']==18 and replay['storedMatrixFrames']==0
 for step in replay['rows']:
  op=dict(step['operation']);name=op.pop('nodeName')
  if op['type']=='addPrimitive' and op.get('editObject') is not True:op.pop('node')
  s.op('复用第一静态位置 · '+name+' · '+op['type'],op)
  assert s.current==(out/'source-prefixes'/step['file']).read_bytes(),f'source state {step["index"]} differed'
 assert raw==s.current and sha(src.read_bytes())==source_sha
 pts=s.logical(node=1);oldz=[q[2] for _,q in pts];l,r=min(oldz),max(oldz);assert abs(l+.042)<1e-7 and abs(r-.068)<1e-7
 z0,z1=-.020,.020;change=.010
 f0=(z0-l-change)/(z0-l);f1=(r-z1+change)/(r-z1)
 moves=[]
 for i,q in pts:
  z=q[2]
  if z<z0:q=[q[0],q[1],z0+(z-z0)*f0]
  elif z>z1:q=[q[0],q[1],z1+(z-z1)*f1]
  else:continue
  moves.append([i,q])
 assert moves
 dump(out/'tail-adjustment.json',{'scope':'second static endpoint redistribution; no continuous motion or load validation','sourceArchiveSha256':source_sha,'beforeTailEndpointsM':[l,r],'deltaM':change,'unchangedCentralRangeM':[z0,z1],'leftScale':f0,'rightScale':f1,'targetTailEndpointsM':[l+change,r+change],'movedVertexRows':len(moves)})
 s.op('第二静态位置 · 左侧缩短10mm、右侧伸长10mm',{'type':'vertexPatch','node':1,'primitive':0,'moves':moves})
 s.finish()
 assert sha(src.read_bytes())==source_sha
finally:s.stop()
