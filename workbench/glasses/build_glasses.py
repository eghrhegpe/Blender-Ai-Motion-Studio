"""Editable glasses study asset, Blender 4.3+.

Run: blender -b --factory-startup --python workbench/glasses/build_glasses.py
The frame is built as separate native Blender objects for quick fit edits.
"""
from pathlib import Path
import math
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "workbench" / "glasses"
RENDERS = OUT / "renders"
RENDERS.mkdir(parents=True, exist_ok=True)
BLEND = OUT / "glasses-study.blend"

bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
for c in list(bpy.data.collections):
    if c.name != 'Collection': bpy.data.collections.remove(c)
scene = bpy.context.scene
for c in list(scene.collection.children): scene.collection.children.unlink(c)

def collection(name):
    c=bpy.data.collections.new(name); scene.collection.children.link(c); return c
FRAME=collection('01 · Eyewear · editable parts')
HEAD=collection('02 · Neutral fit proxy')
STUDIO=collection('03 · Studio')

def link(o,c):
    for old in list(o.users_collection): old.objects.unlink(o)
    c.objects.link(o); return o

def material(name,color,rough=.35,metal=0,trans=0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=rough; p.inputs['Metallic'].default_value=metal
    if 'Transmission Weight' in p.inputs: p.inputs['Transmission Weight'].default_value=trans
    return m

GOLD=material('Frame · warm champagne titanium',(.48,.30,.12),.24,.82)
GOLD_DARK=material('Hinges · brushed brass',(.25,.15,.065),.28,.78)
LENS=material('Lenses · clear subtle blue tint',(.48,.72,.78),.18,.05,.72)
SKIN=material('Fit proxy · warm matte ceramic',(.58,.39,.30),.58)
HAIR=material('Fit proxy · dark hair',(.025,.035,.052),.4)
FLOOR=material('Studio · soft warm grey',(.19,.205,.21),.8)

def tube(name,pts,r,mat,coll,cyclic=False,res=3):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.resolution_u=16
    cu.bevel_depth=r; cu.bevel_resolution=res
    s=cu.splines.new('POLY'); s.points.add(len(pts)-1)
    for p,co in zip(s.points,pts):p.co=(*co,1)
    s.use_cyclic_u=cyclic
    o=bpy.data.objects.new(name,cu); coll.objects.link(o); cu.materials.append(mat); return o

def ellipsoid(name,loc,dims,mat,coll):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=20,radius=1,location=loc)
    o=bpy.context.object; o.name=name; o.dimensions=dims; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    link(o,coll); o.data.materials.append(mat)
    for p in o.data.polygons:p.use_smooth=True
    return o

def cylinder_between(name,a,b,r,mat,coll,verts=24):
    a,b=Vector(a),Vector(b); d=b-a
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts,radius=r,depth=d.length,location=(a+b)/2)
    o=bpy.context.object; o.name=name; o.rotation_mode='QUATERNION'; o.rotation_quaternion=d.to_track_quat('Z','Y')
    link(o,coll); o.data.materials.append(mat)
    bevel=o.modifiers.new('Soft metal edges','BEVEL'); bevel.width=min(r*.32,.0008); bevel.segments=3
    o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o

# Millimetres relative to the bridge plane. Front faces -Y.
ORIGIN = Vector((0, -.112, 1.455))
def pt(x,y,z):
    return ORIGIN + Vector((x,y,z))*.001

def oval(name,p,d,m,coll=FRAME):
    return ellipsoid(name,pt(*p),Vector(d)*.001,m,coll)

def wire(name,points,r,m,coll=FRAME):
    c=bpy.data.curves.new(name,'CURVE')
    c.dimensions='3D'
    c.resolution_u=12
    c.bevel_resolution=4
    c.bevel_depth=r*.001
    c.use_fill_caps=True
    sp=c.splines.new('BEZIER')
    sp.bezier_points.add(len(points)-1)
    for v,p in zip(sp.bezier_points,points):
        v.co=pt(*p)
        v.handle_left_type=v.handle_right_type='AUTO'
    o=bpy.data.objects.new(name,c)
    coll.objects.link(o)
    c.materials.append(m)
    return o

TEAL=material('Deep lagoon acetate',(.006,.068,.067),.22,.18)
PAD=material('Clear pads',(.84,.76,.62),.24,0,.55)
# Low-reflection plano inserts. Both sides share the same curvature.
p=LENS.node_tree.nodes['Principled BSDF']
p.inputs['Base Color'].default_value=(.92,.985,1,1)
p.inputs['Metallic'].default_value=0
p.inputs['Roughness'].default_value=.04
p.inputs['Transmission Weight'].default_value=1
p.inputs['IOR'].default_value=1.25
LENS.diffuse_color=(.75,.94,.98,.16)
wire('Bridge', [(-9,0,6),(-5,-1,8.5),(0,-1.6,9.2),(5,-1,8.5),(9,0,6)],1,GOLD)
for side,label in [(-1,'L '),(1,'R ')]:
    def path(points):
        return [(side*x,y,z) for x,y,z in points]
    count=128
    def contour(i,f=1):
        a=math.tau*i/count
        u,v=math.cos(a),math.sin(a)
        return pt(side*35+26*f*u*(1+.095*v),1.6*(f*f-1),21*f*v)
    rim=tube(label+'Gilt rim',[contour(i) for i in range(count)],.0008,GOLD,FRAME,True,5)
    tube(label+'Lagoon brow',[contour(i)+Vector((0,-.00052,0)) for i in range(4,61)],.00058,TEAL,FRAME)
    verts=[contour(0,0)]
    faces=[]
    for j in range(1,13):
        verts.extend(contour(i,.985*j/12) for i in range(count))
        for i in range(count):
            a=1+(j-1)*count+i
            b=1+(j-1)*count+(i+1)%count
            faces.append((0,a,b) if j==1 else (a-count,a,b,b-count))
    mesh=bpy.data.meshes.new(label+'Plano')
    mesh.from_pydata(verts,[],faces)
    for face in mesh.polygons: face.use_smooth=True
    lens=bpy.data.objects.new(label+'Lens',mesh)
    FRAME.objects.link(lens)
    mesh.materials.append(LENS)
    mod=lens.modifiers.new('1 mm insert','SOLIDIFY')
    mod.offset=0
    mod.thickness=.001
    wire(label+'Pad arm',path([(9,0,-1),(10,3,-4),(8.4,7,-6)]),.49,GOLD)
    pad=oval(label+'Nose pad',(side*8.4,7,-6),(3.4,7,12),PAD)
    pad.rotation_euler.y=-side*.24
    oval(label+'Pad rivet',(side*8.6,6,-6),(1.9,2,3.5),GOLD)
    wire(label+'Endpiece',path([(60.6,0,6),(66,0,6.6),(70,0.3,6.6),(71,.7,6.6)]),1.5,GOLD)
    for x in (64,67):
        oval(label+'Rivet',(side*x,-1.43,6.57),(1.18,.65,1.18),TEAL)
    # Local Z is the hinge axis. The second pivot has an 8 degree
    # cant so the second arm clears the first as it swings across.
    pivot=pt(side*71,5,6.6)
    cant=math.radians(8 if side==1 else 0)
    axis=Vector((0,math.sin(cant),math.cos(cant)))
    hinge=bpy.data.objects.new(label+'Pivot',None)
    hinge.empty_display_size=.006
    hinge.empty_display_type='ARROWS'
    FRAME.objects.link(hinge)
    hinge.location=pivot
    hinge.rotation_mode='ZYX'
    hinge.rotation_euler.x=-cant
    # Use a fixed rest frame and animate a single local rotation channel.
    bpy.context.view_layer.update()
    rest_inv=hinge.matrix_world.inverted()
    for k in range(3):
        v=[]
        faces=[]
        for h,r in [(-.96,1.95),(.96,1.95),(.96,1.06),(-.96,1.06)]:
            for n in range(48):
                t=math.tau*n/48
                v.append(Vector((r*math.cos(t),r*math.sin(t),h))*.001)
        for k0 in range(4):
            for n in range(48):
                a=k0*48
                b=(k0+1)%4*48
                j=(n+1)%48
                faces.append((a+n,a+j,b+j,b+n))
        me=bpy.data.meshes.new(label+'Annulus')
        me.from_pydata(v,[],faces)
        barrel=bpy.data.objects.new(label+'Knuckle',me)
        FRAME.objects.link(barrel)
        barrel.location=pivot+axis*((k-1)*.002)
        barrel.rotation_euler.x=-cant
        me.materials.append(GOLD_DARK if k==1 else GOLD)
        bevel=barrel.modifiers.new('Polished lips','BEVEL')
        bevel.width=.000095
        bevel.segments=3
        if k==1:
            barrel.parent=hinge
            barrel.matrix_parent_inverse=rest_inv
    cylinder_between(label+'Pin',pivot-axis*.00325,pivot+axis*.00325,.001,GOLD_DARK,FRAME)
    for k in (-1,1):
        start=pt(side*70.4,.45,6.6)
        end=pivot+axis*(.002*k)+Vector((0,-.00158,0))
        wire(label+'Fork',[(start-ORIGIN)*1000,(side*71,1.6,6.6+2*k),(end-ORIGIN)*1000],.68,GOLD)
    fixed=set(FRAME.objects)
    wire(label+'Link',path([(71,6.55,6.6-1.55*math.tan(cant)),(71.2,8.9,6.5)]),.67,GOLD)
    wire(label+'Temple',path([(71.2,8.6,6.5),(72,18,6.5),(73,55,6),(73,93,5),(73,103,4)]),1.07,GOLD)
    for y in (15,18,21,24):
        cylinder_between(label+'Band',pt(side*72,y,6.5),pt(side*72,y+.95,6.5),.00125,TEAL,FRAME)
    wire(label+'Acetate sleeve',path([(73,97,4.7),(73,107,3),(72,119,-4),(69,132,-15),(66,138,-19.5)]),2,TEAL)
    oval(label+'Ear tip',(side*66,138,-19.5),(4.4,4.6,4.6),TEAL)
    cylinder_between(label+'Cuff',pt(side*73,96,4.8),pt(side*73,99,4.5),.00214,GOLD_DARK,FRAME)
    for o in set(FRAME.objects)-fixed:
        o.parent=hinge
        o.matrix_parent_inverse=rest_inv
    start=91 if side==-1 else 117
    angle=-85 if side==-1 else 76
    for frame,deg in [(start,0),(start+24,angle)]:
        hinge.rotation_euler.z=math.radians(deg)
        hinge.keyframe_insert(data_path='rotation_euler',index=2,frame=frame)
    oval(label+'Auricle' ,(side*76,100,-14),(15,23,34),SKIN,HEAD)
    oval(label+'Eye',(side*34,20,0),(12,5,7),HAIR,HEAD)
    wire(label+'Brow',path([(19,15,14),(30,18,17),(43,26,15)]),1.1,HAIR,HEAD)
oval('Ceramic head',(0,97,-7),(140,176,201),SKIN,HEAD)
oval('Nose',(0,8,-14),(17,19,36),SKIN,HEAD)
oval('Neck',(0,100,-114),(82,84,93),SKIN,HEAD)
bpy.ops.mesh.primitive_plane_add(size=4,location=pt(0,0,-21.8))
floor=link(bpy.context.object,STUDIO)
floor.data.materials.append(FLOOR)
FLOOR.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.56,.45,.34,1)
scene.world.use_nodes=True
scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.52,.58,.65,1)
def aim(o,target):
    o.rotation_euler=(target-o.location).to_track_quat('-Z','Y').to_euler()
for pos,power,size,color in [((-.12,-.36,1.77),3,.24,(1,.84,.67)),((.25,.16,1.65),5,.19,(.85,.93,1)),((-.21,.18,1.59),3,.13,(1,.9,.72))]:
    bpy.ops.object.light_add(type='AREA',location=pos)
    lamp=link(bpy.context.object,STUDIO)
    lamp.data.energy=power
    lamp.data.size=size
    lamp.data.color=color
    aim(lamp,ORIGIN)
cameras={}
for name,pos,target,scale in [('folded',(-137,340,305),(0,14,2),186),('front',(175,-370,168),(0,57,1),211),('side',(415,-65,70),(0,67,0),202),('fit',(180,-410,76),(0,58,0),243)]:
    bpy.ops.object.camera_add(location=pt(*pos))
    cam=link(bpy.context.object,STUDIO)
    cam.name=name
    cam.data.type='ORTHO'
    cam.data.ortho_scale=scale*.001
    cam.data.clip_start=.001
    aim(cam,pt(*target))
    cameras[name]=cam
scene.frame_end=151
for f,title in [(1,'Open'),(91,'Fold left'),(117,'Fold right'),(141,'Folded')]:
    scene.timeline_markers.new(title,frame=f)
scene.frame_set(1)
scene.render.engine='CYCLES'
scene.cycles.samples=10
scene.cycles.caustics_refractive=False
scene.cycles.caustics_reflective=False
scene.cycles.use_denoising=False
scene.render.resolution_x=840
scene.render.resolution_y=600
scene.render.resolution_percentage=100
scene.camera=cameras['front']
HEAD.hide_render=True
HEAD.hide_viewport=True
for a in bpy.context.screen.areas:
    if a.type=='VIEW_3D':
        a.spaces.active.region_3d.view_perspective='CAMERA'
        a.spaces.active.overlay.show_overlays=False
scene.render.filepath='//renders/glasses-front.png'
bpy.context.view_layer.update()
print('Parts',len(FRAME.objects),'min Z',min((o.matrix_world@Vector(p)).z for o in FRAME.objects for p in o.bound_box))
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
for name,cam in cameras.items():
    scene.frame_set(141 if name=='folded' else 1)
    HEAD.hide_render=HEAD.hide_viewport=name!='fit'
    floor.hide_render=name=='fit'
    scene.camera=cam
    scene.render.filepath=str(RENDERS/f'glasses-{name}.png')
    bpy.ops.render.render(write_still=True)
