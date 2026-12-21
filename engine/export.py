import sys,bpy,math,json,bmesh
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from scene import *
from mesh_ops import edit
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
ops=bpy.ops
topology=[None]*len(S)
obs=[];snaps=[];meshes={};wire={}
def snap():
 # Snapshots use the evaluated mesh so SUB (subdivision) and SMOOTH show up here.
 dg=bpy.context.evaluated_depsgraph_get()
 a=[]
 for ob in obs:
  ev=ob.evaluated_get(dg);m=ev.to_mesh();m.calc_loop_triangles()
  key=ob.data.name+'-'+str(len(snaps)) if ob==obs[-1] else snaps[-1][len(a)][0]
  if key not in meshes:
   wire[key]=[[list(v.co) for v in m.vertices],[list(e.vertices) for e in m.edges],[[*t.vertices,t.polygon_index] for t in m.loop_triangles]]
   if len(m.loop_triangles):
    meshes[key]=[[*m.vertices[k].co,*(m.vertices[k].normal if t.use_smooth else t.normal)] for t in m.loop_triangles for k in t.vertices]
   else:
    # 线框网格（如尚未挤出的圆环）：每个顶点重复 3 次的退化三角形，保持取景/阴影统计可用
    meshes[key]=[[*v.co,0.,0.,1.] for v in m.vertices for _ in range(3)]
  ev.to_mesh_clear()
  a.append([key,list(ob.location),list(ob.rotation_euler),list(ob.scale),ob.name])
 snaps.append(a)
def wire_record(ob):
 me=ob.data
 return dict(mode='WIRE',target=None,v=[list(ob.matrix_world@v.co) for v in me.vertices],
             e=[[*e.vertices] for e in me.edges],f=[],sel=[[],[],[]])
snap()
in_edit=False
for i,st in enumerate(S):
 op=st['op'];args=st['args']
 if op=='ADD':ops.mesh.primitive_cube_add()
 elif op=='PLANE':ops.mesh.primitive_plane_add()
 elif op=='CIRC':ops.mesh.primitive_circle_add(vertices=32,radius=1,fill_type='NOTHING')
 elif op=='CRAD':
  prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_circle_add(vertices=32,radius=float(args[0]),fill_type='NOTHING')
 elif op in ('CYL','SEG'):
  if op=='SEG':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_cylinder_add(vertices=st['segments'] if op=='CYL' else 96)
 elif op in ('TOR','RAD'):
  if op=='RAD':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_torus_add(major_radius=1,minor_radius=.2 if op=='RAD' else .25)
  for p in bpy.context.object.data.polygons:p.use_smooth=True

 elif op=='EXIT':ops.object.mode_set(mode='OBJECT')
 elif op in ('TOP','FRONT'):pass
 elif op=='APPLY':ops.object.transform_apply(location=False,rotation=False,scale=True)
 elif op=='SUB':
  mod=obs[-1].modifiers.new('细分曲面','SUBSURF');mod.levels=int(args[0]);mod.render_levels=int(args[0])
 elif op=='SMOOTH':
  for p in obs[-1].data.polygons:p.use_smooth=True
 elif op=='MIRROR':
  m=obs[-1].modifiers.new('镜像','MIRROR');m.use_axis=(True,False,False);m.use_mirror_merge=False
 elif op=='SOLIDIFY':
  m=obs[-1].modifiers.new('实体化','SOLIDIFY');m.thickness=float(args[0]);m.offset=0;m.use_even_offset=False;m.use_rim=True
 elif op=='ROUND':
  m=obs[-1].modifiers.new('倒角','BEVEL');m.width=float(args[0]);m.segments=int(args[1]);m.limit_method='ANGLE';m.angle_limit=math.radians(30)
 elif op=='MODUP':
  k=len(obs[-1].modifiers);obs[-1].modifiers.move(k-1,k-2)
 elif op in edit_ops or (in_edit and op in ('G','S','R')):
  rec=edit(obs[-1],st,topology[i-1])
  topology[i]=rec
  print(i,op,[len(rec[k]) for k in 'vef'],list(map(len,rec['sel'])))
 else:
  if op=='D':ops.object.duplicate()
  val=float(args[-1]);axis=args[0] if len(args)>1 else None
  if op=='S':ops.transform.resize(value=[val if axis in (None,k) else 1 for k in 'XYZ'])
  elif op=='R':ops.transform.rotate(value=math.radians(val),orient_axis=axis,orient_type='GLOBAL')
  else:ops.transform.translate(value=[val if axis==k else 0 for k in 'XYZ'])
 if op=='TAB':in_edit=True
 if op=='EXIT':in_edit=False
 if op in ('ADD','PLANE','CIRC','CRAD','CYL','TOR','RAD','D','SEG'):
  ob=bpy.context.object;ob.name=st['name'] or (prior if op in ('RAD','SEG','CRAD') else ob.name);obs.append(ob)
 bpy.context.view_layer.update();snap()
 if topology[i] is None:
  if op in ('TOP','FRONT') and topology[i-1] is not None:
   # 纯视角步骤沿用上一步的显示记录，但不带 origins，避免重播一次上一步的 morph
   topology[i]={k:v for k,v in topology[i-1].items() if k not in ('origins','triangles')}
  elif not st['in_edit'] and op in ('CIRC','CRAD'):topology[i]=wire_record(obs[-1])
 if op=='R':print('rotation',list(obs[-1].rotation_euler))
for ob in obs:
 bm=bmesh.new();bm.from_mesh(ob.data)
 # 允许边界边（未实体化的开放曲面，如裙身）；只拒绝非流形（>2 面共享）的边
 bad=[e for e in bm.edges if not (e.is_manifold or e.is_boundary)]
 print(ob.name,len(bm.verts),bm.calc_volume(),len(bad))
 assert not bad
 bm.free()
(out/'topology.json').write_text(json.dumps(topology))
(out/'wire.json').write_text(json.dumps(wire),encoding='utf8')
(out/'mesh.json').write_text(json.dumps([meshes,snaps]),encoding='utf8')
ops.wm.save_as_mainfile(filepath=str(out/'model.blend'))