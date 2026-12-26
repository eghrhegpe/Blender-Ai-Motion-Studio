"""blender -b --factory-startup -P build.py"""
import bpy as b, bmesh, math, json
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from pathlib import Path
out = Path(__file__).parent
b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.unit_settings.system='METRIC'
s.unit_settings.scale_length=.001
s.unit_settings.length_unit='MILLIMETERS'
events=[]
def mat(name, color, metal=0):
    m=b.data.materials.new(name)
    m.use_nodes=True
    p=m.node_tree.nodes['Principled BSDF']
    m.diffuse_color=p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Metallic'].default_value=metal
    p.inputs['Roughness'].default_value=.32
    return m
sea=mat('Petrol enamel',(.018,.136,.16),.35)
gold=mat('Honey brass',(.84,.47,.15),.68)
cream=mat('Porcelain',(.91,.78,.55))
felt=mat('Lagoon felt',(.035,.23,.23))
red=mat('Persimmon',(.83,.125,.05))
ink=mat('Indigo',(.017,.032,.066))
wood=mat('Cedar',(.76,.45,.21))
paper=mat('Sand',(.51,.44,.36))
def empty(name,loc):
    o=b.data.objects.new(name,None)
    s.collection.objects.link(o)
    o.location=loc
    o.empty_display_size=6
    return o
root=empty('NAGI | move case',(0,0,0))
lid=empty('Lid | X axis',(0,40,16))
lid.parent=root
def finish(o,name,m,parent,bevel=0):
    o.name=name
    o.data.materials.append(m)
    if parent:
        o.parent=parent
        if parent==lid: o.location-=lid.location
    if bevel:
        mod=o.modifiers.new('Edge radius','BEVEL')
        mod.width=bevel
        mod.segments=4
        o.modifiers.new('Normals','WEIGHTED_NORMAL')
    events.append([name,o.type,parent.name if parent else None,list(o.location),bevel])
    return o
def box(name,loc,dims,m,bevel=.3,parent=root):
    b.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=b.context.object
    o.dimensions=dims
    b.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return finish(o,name,m,parent,bevel)
def rod(name,loc,length,r,m,r2=None,n=48,parent=root):
    b.ops.mesh.primitive_cone_add(vertices=n,radius1=r,radius2=r if r2 is None else r2,depth=length,location=loc,rotation=(0,math.pi/2,0))
    return finish(b.context.object,name,m,parent,.08)
def outline(inset,z):
    for j,(x,y) in enumerate([(87,27),(-87,27),(-87,-27),(87,-27)]):
        for k in range(13):
            a=(j+k/12)*math.pi/2
            yield (x+(10-inset)*math.cos(a),y+(10-inset)*math.sin(a),z)
def loft(name,rings,m,parent,bevel,closed=False):
    n=len(rings[0])
    count=len(rings)
    faces=[]
    for j in range(count if closed else count-1):
        a=j*n
        d=((j+1)%count)*n
        for i in range(n):
            k=(i+1)%n
            faces.append((a+i,a+k,d+k,d+i))
    if not closed:
        faces.extend([tuple(range(n)),tuple(range(d,d+n))])
    me=b.data.meshes.new(name)
    me.from_pydata(sum(rings,[]),[],faces)
    bm=bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    events.append([name,'loft',n,count,len(bm.faces),sum(not e.is_manifold for e in bm.edges)])
    bm.to_mesh(me)
    bm.free()
    o=b.data.objects.new(name,me)
    s.collection.objects.link(o)
    return finish(o,name,m,parent,bevel)
def shell(name,levels,m,parent,r):
    return loft(name,[list(outline(i,z)) for i,z in levels],m,parent,r)
shell('Tray',[(0,0),(0,15.8),(1.2,15.8),(1.2,1.2)],sea,root,.38)
shell('Canopy',[(0,23),(0,16.2),(1.2,16.2),(1.2,21.8)],sea,lid,.38)
shell('Liner',[(1.6,1.2),(1.6,2.2)],felt,root,.2)
for z,parent in [(15.25,root),(16.75,lid)]:
    loft('Gilt seam',[list(outline(i,h)) for i,h in [(-.07,z-.15),(-.07,z+.15),(0,z+.15),(0,z-.15)]],gold,parent,0,True)
rod('Axle',(0,40,16),166,.95,gold)
for side in [-1,1]:
    cx=side*62
    for offset in [-14,0,14]:
        x=cx+offset
        parent=lid if offset==0 else root
        rings=[[(x+w,40+r*math.cos(i*math.pi/24),16+r*math.sin(i*math.pi/24)) for i in range(48)] for w,r in [(-6.8,2.4),(6.8,2.4),(6.8,1.1),(-6.8,1.1)]]
        loft('Knuckle',rings,gold,parent,.1,True)
        box('Hinge leaf',(x,38,18.05 if parent==lid else 13.95),(12,3.6,1.2),gold,.22,parent)
for i,m in enumerate([red,cream,sea,wood,ink]):
    y=(i-2)*12
    rod('Lacquer',(-6,y,6.2),155,4.6,m,n=6)
    rod('Ferrule',(-86.5,y,6.2),6,4.0,gold)
    rod('Rubber',(-91.5,y,6.2),4,3.95,cream)
    rod('Sharpened',(79,y,6.2),15,4.6,wood,.95,6)
    rod('Graphite',(88,y,6.2),3,.95,ink,.04)
# Inlaid sunset and water lines on the exterior, maker's mark inside.
for z,flip,m in [(23.04,False,cream),(21.76,True,gold)]:
    b.ops.mesh.primitive_cylinder_add(vertices=64,radius=9,depth=.07,location=(-48,0,z))
    finish(b.context.object,'Sun',red,lid)
    for j in range(4):
        box('Tide',(-48,(-1 if not flip else 1)*(2+2*j),z+(-.07 if flip else .07)),(36-j*4,.72,.06),m,0,lid)
    b.ops.object.text_add(location=(17,0,z),rotation=(math.pi if flip else 0,0,0))
    t=b.context.object
    t.data.body='N A G I'
    t.data.size=16
    t.data.align_x=t.data.align_y='CENTER'
    finish(t,'Foil',m,lid)
box('Thumb pull',(0,-38,18.5),(28,4,2.4),gold,1,lid)
for frame,angle in [(1,0),(25,65),(41,105),(51,105),(91,0)]:
    lid.rotation_euler.x=-math.radians(angle)
    lid.keyframe_insert(data_path='rotation_euler',frame=frame)
    s.timeline_markers.new(str(angle)+' deg',frame=frame)
s.frame_end=91
s.frame_set(1)
def tree(o):
    ev=o.evaluated_get(b.context.evaluated_depsgraph_get())
    me=ev.to_mesh()
    result=BVHTree.FromPolygons([ev.matrix_world@v.co for v in me.vertices],[p.vertices[:] for p in me.polygons])
    ev.to_mesh_clear()
    return result
fixed={o:tree(o) for o in root.children if o.type=='MESH'}
hits=[]
for frame in range(1,92):
    s.frame_set(frame)
    for o in lid.children:
        moving=tree(o)
        for other,bvh in fixed.items():
            if moving.overlap(bvh): hits.append([frame,o.name,other.name])
print('Intersections',len(hits),hits[:5])
(out/'record.json').write_text(json.dumps(dict(events=events,intersections=hits),indent=1))
box('Studio',(0,0,-4),(1800,1800,8),paper,0,None)
def aim(o):
    o.rotation_euler=(Vector((0,5,20))-o.location).to_track_quat('-Z','Y').to_euler()
for loc,power,size,col in [((-110,-130,220),850000,180,(1,.83,.65)),((125,90,155),650000,145,(.7,.88,1)),((0,-180,70),180000,100,(1,.94,.85))]:
    b.ops.object.light_add(type='AREA',location=loc)
    l=b.context.object
    l.data.energy=power
    l.data.size=size
    l.data.color=col
    aim(l)
b.ops.object.camera_add(location=(145,-355,300))
s.camera=b.context.object
aim(s.camera)
s.camera.data.type='ORTHO'
s.camera.data.ortho_scale=276
for f,shift in [(1,0),(25,.08),(41,.106),(51,.106),(91,0)]:
    s.camera.data.shift_y=shift
    s.camera.data.keyframe_insert(data_path="shift_y",frame=f)
s.render.engine='CYCLES'
s.cycles.samples=20
s.cycles.use_denoising=False
s.render.resolution_x=1000
s.render.resolution_y=680
s.render.resolution_percentage=100
s.frame_set(41)
for area in b.context.screen.areas:
    if area.type=='VIEW_3D':
        area.spaces.active.region_3d.view_perspective='CAMERA'
        area.spaces.active.overlay.show_overlays=False
s.render.filepath='//nagi-'
b.ops.wm.save_as_mainfile(filepath=str(out/'Nagi.blend'))
for frame in [41,1,25]:
    s.frame_set(frame)
    s.render.filepath=str(out/f'{frame}.png')
    b.ops.render.render(write_still=True)
