import bpy, json, collections, os, time, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from collections import Counter
p=str(Path(sys.argv[sys.argv.index('--')+1]).resolve()); source=bpy.data.filepath; src=[]
for o in bpy.context.scene.objects:
 if o.type=='MESH' and not o.hide_render:src.append(o)
def mesh(o):
 dg=bpy.context.evaluated_depsgraph_get(); e=o.evaluated_get(dg);m=e.to_mesh();v=[o.matrix_world@a.co for a in m.vertices];f=[tuple(x.vertices) for x in m.polygons];e.to_mesh_clear();return v,f
base={o.name:mesh(o) for o in src};
def info(v,f):
 edges=Counter(tuple(sorted([face[i],face[(i+1)%len(face)]])) for face in f for i in range(len(face)));return {'vertices':len(v),'faces':dict(Counter(map(len,f))),'boundary_edges':sum(n==1 for n in edges.values()),'nonmanifold_edges':sum(n>2 for n in edges.values()),'dimensions_mm':[(max(a[i] for a in v)-min(a[i] for a in v))*1000 for i in range(3)]}
def compare(a,b):
 va,fa=a;vb,fb=b
 A=BVHTree.FromPolygons(va,fa);B=BVHTree.FromPolygons(vb,fb)
 return {'a_to_b_mm':max(B.find_nearest(q)[3] for q in va)*1000,'b_to_a_mm':max(A.find_nearest(q)[3] for q in vb)*1000}
print('SCENE', [(o.name,o.type) for o in bpy.context.scene.objects]); print('CAM',bpy.context.scene.camera)
out={'native':{n:info(*d) for n,d in base.items()},'imports':{}}
for name in ['original','uv','arachne-quad']:
 bpy.ops.wm.open_mainfile(filepath=source)
 orig=set(bpy.context.scene.objects);bpy.ops.import_scene.gltf(filepath=p+'/'+name+'.glb');imported=[o for o in bpy.context.scene.objects if o not in orig and o.type=='MESH']; rows=[]
 for o in imported:
  n=next((n for n in base if o.name.startswith(n)),None)
  if not n and '四边面' in o.name:n='Independent locating lid'
  d=mesh(o);row={'name':o.name,**info(*d),'materials':[m.name if m else None for m in o.data.materials]}
  if n:row['nearest_vertex_surface_error']=compare(base[n],d)
  rows.append(row)
 out['imports'][name]=rows
 if name=='arachne-quad':
  for o in orig:
   if o.type=='MESH':o.hide_render=True;o.hide_set(True)
  generated=next(o for o in imported if '四边面' in o.name)
  baseline=next(o for o in imported if 'Independent locating lid' in o.name)
  # Arachne deliberately places the duplicate alongside the original.
  delta=1.15 * (max(v.x for v in base['Independent locating lid'][0])-min(v.x for v in base['Independent locating lid'][0]))
  generated.location.x -= delta
  bpy.context.view_layer.update()
  out['aligned_lid_vertex_surface_error_mm']=compare(base['Independent locating lid'],mesh(generated))
  baseline.hide_render=True;baseline.hide_set(True)
  generated.data.materials.clear();generated.data.materials.append(baseline.data.materials[0])
  bpy.ops.wm.save_as_mainfile(filepath=p+'/roundtrip-aligned-repro.blend')
json.dump(out,open(p+'/roundtrip.json','w'),indent=2);print(json.dumps(out,ensure_ascii=False))
