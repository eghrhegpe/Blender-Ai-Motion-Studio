#!/usr/bin/env python3
"""Re-execute the verified buckle's embedded recipe, then model a relaxed webbing path.
This is a fixture-specific static threading demonstration, not a lock or cloth simulation.
The sole buckle input is the editable archive; all mutations use native Arachne.
"""
import math,json,subprocess,zipfile
from pathlib import Path
from argparse import ArgumentParser
from native_rounded_profile import NamedNativeStudio,dump
from native_studio import sha

P=ArgumentParser(description=__doc__)
for k in ('buckle','runtime','out'):P.add_argument('--'+k,type=Path,required=True)
a=P.parse_args()
source_archive,runtime,out=(x.resolve() for x in (a.buckle,a.runtime,a.out))
assert source_archive.is_file() and not out.exists()
source_sha=sha(source_archive.read_bytes())
with zipfile.ZipFile(source_archive) as z:
 assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
 raw=z.read('registration/model.glb')
# Geometry is designed around this exact 44 x 32 x 4 mm, two-slot fixture.
assert sha(raw)=='e3987bde6b0c50e17d895ff699c55ecd6d16f61e39668a70efd8d045a72d7622','unsupported buckle geometry'
s=NamedNativeStudio(out,runtime,'青灰织带 · 双槽调节扣穿带总成')
try:
 source_glb=out/'buckle-source.glb';source_glb.write_bytes(raw)
 replay=out/'buckle-replay.json'
 with replay.open('xb') as f:
  subprocess.run([str(s.node),str(Path(__file__).with_name('replay.mjs')),str(runtime),str(source_glb),str(out/'buckle-prefixes')],stdout=f,check=True)
 receipt=json.loads(replay.read_bytes())
 assert receipt['finalByteExact'] and receipt['recipeOperations']==12 and receipt['storedMatrixFrames']==0
 for old in receipt['rows']:
  op=dict(old['operation'])
  name=op.pop('nodeName')
  if op['type']=='addPrimitive' and op.get('editObject') is not True:op.pop('node')
  s.op('复用原扣 · '+name+' · '+op['type'],op)
  assert s.current==(out/'buckle-prefixes'/old['file']).read_bytes(),f'buckle state {old["index"]} differed'
 assert s.current==raw and source_sha==sha(source_archive.read_bytes())
 # Native GLB x=width, y=height, z=longitudinal. Native loft section schema x,-z,y.
 points=[(-42.,-3.5),(-27.,-3.5),(-15.,-3.5)]
 def arc(z,y,a,b):
  return [(z+2.5*math.cos(math.radians(a+(b-a)*j/4)),y+2.5*math.sin(math.radians(a+(b-a)*j/4))) for j in range(5)]
 points+=arc(-10.1,-1.,-90.,0.)
 points+=[(-7.6,1.3),(-7.6,3.4)]
 points+=arc(-5.1,5.5,180.,90.)
 inner=points[3:]
 points += [(0.,8.)]+[(-z,y)for z,y in reversed(inner)]+[(15.,-3.5),(30.,-3.5),(50.,-3.5),(68.,-3.5)]
 sections=[[0.,-z,y,14.,.7]for z,y in points]
 request={'type':'loft','sections':sections,'segments':16,'count':2,'twist':0,'cap':True,'position':[0,0,0]}
 dump(out/'route.json',{'basis':'two true slot crossings and over-center-bar relaxed routing; not claimed tension or friction', 'buckleArchiveSha256':source_sha,'buckleGlbSha256':sha(s.current),'controlPointsZYMm':points,'widthMm':28,'thicknessMm':1.4,'nativeCoordinateSystem':'X lateral, Y height, Z longitudinal'})
 s.op('穿过两个槽的连续织带放样',request)
 # Reprofile every native generated ring to a rounded rectangle (native vertexPatch).
 rect=json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('strap_profile.mjs')),str(s.c),str(s.cp/'013.glb'),str(s.auth/'op-013.json'),'1'],env=s.env,text=True));dump(out/'section-mapping.json',rect)
 print('RECTANGULAR PROFILE',rect['referenceVertices'],rect['maxErrorM'],flush=True)
 s.op('圆角矩形截面 · 28×1.4毫米',{'type':'vertexPatch','node':1,'primitive':0,'moves':rect['moves']})
 # Assign textile material; buckle continues to use original slots.
 s.op('青灰织带 · 亚麻灰绿',{'type':'assignMaterial','node':1,'nodes':[1],'mode':'new','name':'Slate Woven Webbing','color':'#496E70'})
 s.finish()
 assert source_sha==sha(source_archive.read_bytes())
finally:s.stop()
