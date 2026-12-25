import sys,bpy,math,json,bmesh
from pathlib import Path
from mathutils import Color, Matrix, Vector
sys.path.insert(0,str(Path(__file__).parent))
from scene import *
from mesh_ops import edit
from snapshot_rows import render_rows
bpy.ops.wm.read_factory_settings(use_empty=True)
if 'cursor' in L:bpy.context.scene.cursor.location=tuple(float(v) for v in L['cursor'])
bpy.context.preferences.filepaths.save_version=0
ops=bpy.ops
topology=[None]*len(S)
obs=[];snaps=[];meshes={};wire={};keys={};stacks=[]
def snap(churn=(),shared=False):
 # Snapshots use the evaluated mesh so SUB (subdivision), SOLID (solidify) and SMOOTH show up here.
 # Each object keeps its previous mesh key unless it was edited this step (churn) or is new.
 # shared=True: editing one user of a multi-user mesh also re-keys every alias that references it.
 churn=set(churn)
 if shared and churn:
  ids={id(o.data) for o in churn}
  churn|={o for o in obs if id(o.data) in ids}
 dg=bpy.context.evaluated_depsgraph_get()
 a=[];shared_keys={}
 for ob in obs:
  ev=ob.evaluated_get(dg);m=ev.to_mesh();m.calc_loop_triangles()
  did=id(ob.data)
  if ob in churn or ob not in keys:
   if shared and did in shared_keys:
    key=shared_keys[did];keys[ob]=key
    ev.to_mesh_clear();a.append([key,list(ob.location),list(ob.rotation_euler),list(ob.scale),ob.name]);continue
   base=ob.data.name+'-'+str(len(snaps))
   key=base
   if key in meshes:key=base+'-'+ob.name
   if key in meshes:key=base+'-'+str(len(meshes))
   if shared:shared_keys[did]=key
  else:key=keys[ob]
  keys[ob]=key
  if key not in meshes:
   wire[key]=[[list(v.co) for v in m.vertices],[list(e.vertices) for e in m.edges],[[*t.vertices,t.polygon_index] for t in m.loop_triangles]]
   meshes[key]=render_rows(m, wire[key][0])
  ev.to_mesh_clear()
  a.append([key,list(ob.location),list(ob.rotation_euler),list(ob.scale),ob.name])
 snaps.append(a)
# Course palette is authored as display/sRGB (the same values used by the
# lesson renderer and hex picker); Blender material inputs use scene-linear RGB.
def palette_rgba(m):
 return tuple(Color(m['color']).from_srgb_to_scene_linear())+(1.0,)
palette=[]
for m in L.get('materials',[]):
 mat=bpy.data.materials.new(m['name']);mat.diffuse_color=palette_rgba(m);palette.append(mat)
def add_slots(ob,n):
 while len(ob.data.materials)<=n:
  k=len(ob.data.materials)
  ob.data.materials.append(palette[k] if k<len(palette) else bpy.data.materials.new('材质'))
def wire_record(ob):
 me=ob.data
 return dict(mode='WIRE',target=None,v=[list(ob.matrix_world@v.co) for v in me.vertices],
             e=[[*e.vertices] for e in me.edges],f=[],sel=[[],[],[]])
def obj_record(ob):
 me=ob.data;world=ob.matrix_world
 return dict(mode='VERT',target=None,v=[list(world@v.co) for v in me.vertices],
             e=[[*e.vertices] for e in me.edges],f=[[*p.vertices] for p in me.polygons],sel=[[],[],[]])
snap()
stacks.append([[ob.name,[m.type for m in ob.modifiers]] for ob in obs])
in_edit=False
for i,st in enumerate(S):
 op=st['op'];args=st['args'];prior=None
 if op=='ADD':ops.mesh.primitive_cube_add()
 elif op=='PLANE':ops.mesh.primitive_plane_add()
 elif op=='CIRC':ops.mesh.primitive_circle_add(vertices=st['segments'],radius=1,fill_type='NOTHING')
 elif op=='CRAD':
  prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_circle_add(vertices=st['segments'],radius=float(args[0]),fill_type='NOTHING')
 elif op in ('CYL','SEG'):
  if op=='SEG':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_cylinder_add(vertices=st['segments'] if op=='CYL' else 96)
 elif op in ('TOR','RAD'):
  if op=='RAD':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_torus_add(major_radius=1,minor_radius=(float(args[0]) if args else .2) if op=='RAD' else .25)
  for p in bpy.context.object.data.polygons:p.use_smooth=True

 elif op=='EXIT':ops.object.mode_set(mode='OBJECT')
 elif op in ('TOP','FRONT'):pass
 elif op=='APPLY':
  if obs[-1].data.users>1:raise ValueError('APPLY is not available on a shared mesh; sharing only propagates mesh edits')
  ops.object.transform_apply(location=False,rotation=False,scale=True)
 elif op=='PIVOT':
  bpy.context.scene.tool_settings.transform_pivot_point='CURSOR' if args[0]=='CURSOR' else 'MEDIAN_POINT'
 elif op=='BEND':
  m=obs[-1].modifiers.new('简易变形','SIMPLE_DEFORM');m.deform_method='BEND';m.deform_axis=args[0];m.angle=math.radians(float(args[1]))
 elif op=='MODAPPLY':
  if not obs[-1].modifiers:raise ValueError('MODAPPLY needs a modifier')
  if obs[-1].data.users>1:raise ValueError('MODAPPLY is not available on a shared mesh; sharing only propagates mesh edits')
  bpy.context.view_layer.objects.active=obs[-1]
  for m in list(obs[-1].modifiers):
   ops.object.modifier_apply(modifier=m.name)
 elif op=='SUB':
  mod=obs[-1].modifiers.new('细分曲面','SUBSURF');mod.levels=int(args[0]);mod.render_levels=int(args[0])
 elif op=='SUBLEVEL':
  mods=[m for m in obs[-1].modifiers if m.type=='SUBSURF']
  if not mods:raise ValueError('SUBLEVEL needs an existing subdivision modifier')
  mods[-1].levels=int(args[0]);mods[-1].render_levels=int(args[0])
 elif op=='SOLID':
  mod=obs[-1].modifiers.new('实体化','SOLIDIFY');mod.thickness=float(args[0]);mod.offset=float(args[1] if len(args)>1 else -1)
  mod.use_even_offset=False;mod.use_rim=True
 elif op=='BEVMOD':
  mod=obs[-1].modifiers.new('倒角','BEVEL');mod.width=float(args[0]);mod.segments=int(args[1])
  mod.limit_method='ANGLE';mod.angle_limit=math.radians(float(args[2]))
 elif op=='SMOOTH':
  for p in obs[-1].data.polygons:p.use_smooth=True
 elif op=='MIRROR':
  m=obs[-1].modifiers.new('镜像','MIRROR');m.use_axis=tuple(axis in args[0] for axis in 'XYZ')
  m.use_mirror_merge=len(args)>1;m.merge_threshold=float(args[1]) if len(args)>1 else 0.001
 elif op=='ARRAY' and args[0] in ('RADIAL','SPIRAL'):
  # Object Offset array: an Empty placed at the 3D cursor carries one repeat transform
  # (rotation about the cursor; spiral adds a rise along the same axis).
  axis=args[1];count=int(args[2]);angle=float(args[3]);rise=float(args[4]) if args[0]=='SPIRAL' else 0.
  cur=bpy.context.scene.cursor.location.copy()
  A=Matrix.Translation(cur)@Matrix.Rotation(math.radians(angle),4,axis)@Matrix.Translation(-cur)
  if rise:A=Matrix.Translation(Vector([rise if k==axis else 0. for k in 'XYZ']))@A
  target=obs[-1]
  ops.object.empty_add(type='PLAIN_AXES',location=(0,0,0))
  pivot=bpy.context.object;pivot.name='螺旋轴心' if rise else '阵列轴心';pivot.empty_display_size=0.2
  pivot.matrix_world=A@target.matrix_world
  for o in obs:o.select_set(False)
  target.select_set(True);bpy.context.view_layer.objects.active=target
  bpy.context.view_layer.update()
  m=target.modifiers.new('阵列','ARRAY')
  m.fit_type='FIXED_COUNT';m.count=count
  m.use_relative_offset=False;m.use_constant_offset=False
  m.use_object_offset=True;m.offset_object=pivot
  m.use_merge_vertices=False
 elif op=='ARRAY':
  m=obs[-1].modifiers.new('阵列','ARRAY')
  m.fit_type='FIXED_COUNT';m.count=int(args[1])
  m.use_relative_offset=False;m.use_constant_offset=True;m.use_object_offset=False
  pitch=float(args[2])
  m.constant_offset_displace=tuple(pitch if axis==args[0] else 0. for axis in 'XYZ')
  # Blender's RNA float can silently clamp or underflow a Python decimal.
  stored=m.constant_offset_displace['XYZ'.index(args[0])]
  if not math.isclose(stored,pitch,rel_tol=1e-6,abs_tol=0.) or abs(stored)*(m.count-1)>3.402823466e38:
   raise ValueError('ARRAY offset not representable by Blender: '+args[2])
  m.use_merge_vertices=False
 elif op=='SOLIDIFY':
  m=obs[-1].modifiers.new('实体化','SOLIDIFY');m.thickness=float(args[0]);m.offset=0;m.use_even_offset=False;m.use_rim=True
 elif op=='ROUND':
  m=obs[-1].modifiers.new('倒角','BEVEL');m.width=float(args[0]);m.segments=int(args[1]);m.limit_method='ANGLE';m.angle_limit=math.radians(30)
 elif op=='MODUP':
  k=len(obs[-1].modifiers);obs[-1].modifiers.move(k-1,k-2)
 elif op=='LINKMAT' and not in_edit:
  slot=int(args[0]) if args else 1;add_slots(obs[-1],slot)
  for p in obs[-1].data.polygons:p.material_index=slot
 elif op=='SPLIT':
  before=set(bpy.data.objects)
  rec=edit(obs[-1],st,topology[i-1]);topology[i]=rec
  new=next(o for o in bpy.data.objects if o not in before)
  new.name=st['name'] or '裙头';new.data.name=new.name
  if new.mode=='EDIT':
   bpy.context.view_layer.objects.active=new;ops.object.mode_set(mode='OBJECT')
  bpy.context.view_layer.objects.active=obs[-1]
  for o in bpy.data.objects:o.select_set(o is obs[-1])
  obs.insert(len(obs)-1,new)
  print(i,op,new.name,[len(new.data.vertices),len(new.data.polygons)],list(map(len,rec['sel'])))
 elif op=='PICK':
  target=[o for o in obs if o.name==args[0]]
  if len(target)!=1:raise ValueError('PICK unknown object '+args[0])
  for o in obs:o.select_set(False)
  obs.remove(target[0]);obs.append(target[0]);target[0].select_set(True)
  bpy.context.view_layer.objects.active=target[0]
 elif op=='WIRE':topology[i]=obj_record(obs[-1])
 elif op in ('MATNEW','MATCOLOR','MATPROP'):
  k=int(args[0]);add_slots(obs[-1],k)
  if op in ('MATCOLOR','MATPROP'):
   mat=obs[-1].data.materials[k];mat.use_nodes=True
   bsdf=mat.node_tree.nodes.get('Principled BSDF')
   if op=='MATCOLOR':
    rgba=palette_rgba(materials[k]);mat.diffuse_color=rgba
    if bsdf:bsdf.inputs['Base Color'].default_value=rgba
   elif bsdf:
    bsdf.inputs['Roughness'].default_value=float(materials[k]['roughness'])
    bsdf.inputs['Metallic'].default_value=float(materials[k]['metallic'])
  if in_edit:topology[i]=edit(obs[-1],st,topology[i-1])
 elif op=='MAT' and not in_edit:
  slot=int(args[0]);add_slots(obs[-1],slot)
  for p in obs[-1].data.polygons:p.material_index=slot
 elif op in edit_ops or (in_edit and op in ('G','S','R','MAT')):
  if op=='MAT':add_slots(obs[-1],int(args[0]))
  before=set(bpy.data.objects) if op=='SEP' else None
  rec=edit(obs[-1],st,topology[i-1])
  topology[i]=rec
  if op=='SEP':
   new=next(o for o in bpy.data.objects if o not in before)
   new.name=st['name'] or '裙腰';new.data.name=new.name
   if new.mode!='OBJECT':bpy.context.view_layer.objects.active=new;ops.object.mode_set(mode='OBJECT')
   bpy.context.view_layer.objects.active=obs[-1]
   for o in bpy.data.objects:o.select_set(o is obs[-1])
   obs.insert(len(obs)-1,new)
   print(i,op,new.name,[len(new.data.vertices),len(new.data.edges),len(new.data.polygons)])
  else:print(i,op,[len(rec[k]) for k in 'vef'],list(map(len,rec['sel'])))
 elif op in ('D','G','R','S'):
  if op=='D':ops.object.duplicate(linked=bool(st.get('linked')))
  val=float(args[-1]);axis=args[0] if len(args)>1 else None
  pivot=bpy.context.scene.cursor.location.copy() if bpy.context.scene.tool_settings.transform_pivot_point=='CURSOR' else None
  over=dict(center_override=pivot) if pivot is not None else {}
  if op=='S':ops.transform.resize(value=[val if (axis is None or k in axis) else 1 for k in 'XYZ'],**over)
  # Explicit axis constraint keeps signed global rotation deterministic in background Blender.
  elif op=='R':ops.transform.rotate(value=math.radians(val),orient_axis=axis,orient_type='GLOBAL',constraint_axis=tuple(k==axis for k in 'XYZ'),**over)
  else:ops.transform.translate(value=[val if axis==k else 0 for k in 'XYZ'])
 else:raise ValueError(f'Unsupported Blender operation at step {i+1}: {op}')
 if op=='TAB':in_edit=True
 if op in ('EXIT','SPLIT'):in_edit=False
 if op in ('ADD','CIRC','CRAD','CYL','TOR','RAD','D','SEG','PLANE'):
  ob=bpy.context.object;ob.name=st['name'] or (prior if op in ('RAD','SEG','CRAD') else ob.name);obs.append(ob)
 shared_touched = op in ('E','SPIN','I','BEVEL','SUBDIVIDE','TS','CREASE','ECREASE','VCREASE','PG','PGF','PS','SOFT','DUPE','DEL','FILL','DELETE_FACE','BRIDGE','SPLIT','SEP','SMOOTH','MAT','LINKMAT','MATNEW','MATCOLOR','MATPROP','APPLY','MODAPPLY','TAB','EXIT') or (in_edit and op in ('G','S','R','MAT'))
 bpy.context.view_layer.update();snap({obs[-1]} if obs else (),shared=shared_touched or bool(obs and obs[-1].data.users>1))
 stacks.append([[ob.name,[m.type for m in ob.modifiers]] for ob in obs])
 if topology[i] is None:
  if op in ('TOP','FRONT','PIVOT') and topology[i-1] is not None:
   # 纯视角步骤沿用上一步的显示记录，但不带 origins，避免重播一次上一步的 morph
   topology[i]={k:v for k,v in topology[i-1].items() if k not in ('origins','triangles')}
  elif not st['in_edit'] and op in ('CIRC','CRAD'):topology[i]=wire_record(obs[-1])
  elif (not in_edit and op in ('S','G','R','APPLY') and obs
        and not obs[-1].data.polygons and not obs[-1].modifiers):
   # Face-less object transforms still need edge topology for video. The
   # evaluated renderer rows carry their animated vertex positions.
   topology[i]=wire_record(obs[-1])
 if op=='R':print('rotation',list(obs[-1].rotation_euler))
# 材质槽：第 7 列写入面材质索引，GPU 单独一趟读取（最多 8 个槽，见 scene.py 校验）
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
(out/'stacks.json').write_text(json.dumps(stacks),encoding='utf8')
ops.wm.save_as_mainfile(filepath=str(out/'model.blend'))
