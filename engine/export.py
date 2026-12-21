import sys,bpy,math,json,bmesh
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from scene import *
bpy.ops.wm.read_factory_settings(use_empty=True)
ops=bpy.ops
topology={}
obs=[];snaps=[];meshes={}
def snap():
 a=[]
 for ob in obs:
  m=ob.data;m.calc_loop_triangles()
  key=m.name+str(len(m.vertices))
  if key not in meshes:
   meshes[key]=[[*m.vertices[k].co,*(m.vertices[k].normal if t.use_smooth else t.normal)] for t in m.loop_triangles for k in t.vertices]
  a.append([key,list(ob.location),list(ob.rotation_euler),list(ob.scale),ob.name])
 snaps.append(a)
if S[0]['op'] not in ['CYL','ADD','TOR']:
 ops.mesh.primitive_cube_add();obs.append(bpy.context.object);obs[0].name=L['initial']
snap()
for i,st in enumerate(S):
 op=st['op'];args=st['args']
 if op=='ADD':ops.mesh.primitive_cube_add()
 elif op in ('CYL','SEG'):
  if op=='SEG':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_cylinder_add(vertices=32 if op=='CYL' else 96)
 elif op in ('TOR','RAD'):
  if op=='RAD':
   prev=obs.pop();prior=prev.name;bpy.data.objects.remove(prev,do_unlink=True)
  ops.mesh.primitive_torus_add(major_radius=1,minor_radius=.2 if op=='RAD' else .25)
  for p in bpy.context.object.data.polygons:p.use_smooth=True

 elif op=='EXIT':ops.object.mode_set(mode='OBJECT')
 elif op in ('TAB','VERT','EDGE','FACE','I','E','PRE','CUT','LOOP','BEVEL','CLEAR'):
  ob=obs[-1]
  if op=='TAB':
   ops.object.mode_set(mode='EDIT');ops.mesh.select_mode(type='VERT');ops.mesh.select_all(action='SELECT')
  if op in ('VERT','EDGE','FACE'):
   ops.mesh.select_mode(type=op);ops.mesh.select_all(action='DESELECT')
   bm=bmesh.from_edit_mesh(ob.data)
   top=max(bm.faces,key=lambda f:f.calc_center_median().z)
   item=top
   if op=='VERT':item=min(top.verts,key=lambda v:(v.co.x-.38)**2+(v.co.y+.92)**2)
   if op=='EDGE':item=min(top.edges,key=lambda e:((e.verts[0].co+e.verts[1].co)*.5-__import__('mathutils').Vector((.47,-.88,1))).length)
   item.select_set(True);bm.select_history.add(item)
   if op=='FACE':bm.faces.active=item
   bmesh.update_edit_mesh(ob.data)
  if op in ('PRE','CLEAR','CUT','LOOP'):
   ops.mesh.select_mode(type='EDGE');ops.mesh.select_all(action='DESELECT')
   bm=bmesh.from_edit_mesh(ob.data)
   if op=='CUT':
    vertical=[e for e in bm.edges if abs(e.verts[0].co.z-e.verts[1].co.z)>1.99]
    assert len(vertical)==32
    bmesh.ops.subdivide_edges(bm,edges=vertical,cuts=1,use_grid_fill=True)
   if op in ('CUT','LOOP'):
    z=0 if op=='CUT' else 1
    ring=[e for e in bm.edges if all(abs(v.co.z-z)<1e-5 and math.hypot(v.co.x,v.co.y)>.99 for v in e.verts)]
    assert len(ring)==32
    for e in ring:e.select_set(True)
    bm.select_history.add(ring[0])
   bm.normal_update();bmesh.update_edit_mesh(ob.data)
  if op=='BEVEL':ops.mesh.bevel(offset=.06,segments=3,profile=.5,affect='EDGES')
  if op=='I':ops.mesh.inset(thickness=.1,depth=0,use_even_offset=True)
  if op=='E':ops.mesh.extrude_region_move(TRANSFORM_OT_translate={'value':(0,0,-1.8)})
  bm=bmesh.from_edit_mesh(ob.data)
  for seq in [bm.verts,bm.edges,bm.faces]:seq.index_update()
  ob.update_from_editmode()
  rec=dict(v=[list(ob.matrix_world@v.co) for v in bm.verts],e=[[v.index for v in e.verts] for e in bm.edges],f=[[v.index for v in f.verts] for f in bm.faces],sel=[[x.index for x in seq if x.select] for seq in [bm.verts,bm.edges,bm.faces]])
  topology[op]=rec
  print(op,[len(rec[k]) for k in 'vef'],list(map(len,rec['sel'])))
  if op in ('VERT','EDGE','FACE','I','E','PRE','CUT','LOOP','BEVEL','CLEAR'):
   for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
     rv=area.spaces.active.region_3d;rv.view_distance=5;rv.view_location=(0,0,1);rv.view_rotation=__import__('mathutils').Euler((.6,0,.31)).to_quaternion();rv.view_perspective='ORTHO'
   ops.wm.save_as_mainfile(filepath=str(out/(op+'.blend')),copy=True)
 else:
  if op=='D':ops.object.duplicate()
  val=float(args[-1]);axis=args[0] if len(args)>1 else None
  if op=='S':ops.transform.resize(value=[val if axis in (None,k) else 1 for k in 'XYZ'])
  elif op=='R':ops.transform.rotate(value=math.radians(val),orient_axis=axis,orient_type='GLOBAL')
  else:ops.transform.translate(value=[val if axis==k else 0 for k in 'XYZ'])
 if op in ('ADD','CYL','TOR','RAD','D','SEG'):
  ob=bpy.context.object;ob.name=st['name'] or prior;obs.append(ob)
 bpy.context.view_layer.update();snap()
 if op=='R':print('rotation',list(obs[-1].rotation_euler))
for ob in obs:
 bm=bmesh.new();bm.from_mesh(ob.data)
 print(ob.name,len(bm.verts),bm.calc_volume(),len([e for e in bm.edges if not e.is_manifold]))
 assert all(e.is_manifold for e in bm.edges)
 bm.free()
(out/'topology.json').write_text(json.dumps(topology))
(out/'mesh.json').write_text(json.dumps([meshes,snaps]),encoding='utf8')
ops.wm.save_as_mainfile(filepath=str(out/'model.blend'))

