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

# Design scale: 140 mm overall front width, 52 mm lenses, 18 mm bridge,
# 68 mm optical centre spacing. The front lies near Y=-91 mm.
front_y=-.140; zc=1.455; half=0.034; lens_w=.052; lens_h=.041
corner=.012; wire=.00135
def rounded_lens(cx):
    pts=[]
    # Rounded Boston/panto contour: slightly broader at top, tapered lower half.
    for i in range(72):
        t=2*math.pi*i/72
        x=math.cos(t); z=math.sin(t)
        xx=(lens_w/2)*x*(1-.10*z)
        zz=(lens_h/2)*z
        pts.append((cx+xx,front_y,zc+zz))
    return pts

for side,cx in [('Left',-half),('Right',half)]:
    pts=rounded_lens(cx)
    rim=tube(f'{side} · panto rim · 52 × 41 mm',pts,wire,GOLD,FRAME,True,4)
    rim['part']='front rim'; rim['lens_size_mm']=[52,41]
    # Thin transparent lens disks, slightly behind the metal rims.
    bpy.ops.mesh.primitive_circle_add(vertices=72,radius=1,fill_type='NGON',location=(cx,front_y+.0012,zc))
    lens=bpy.context.object; lens.name=f'{side} · clear lens insert'; lens.scale=(lens_w*.485,lens_h*.485,1)
    lens.rotation_euler[0]=math.pi/2; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    link(lens,FRAME); lens.data.materials.append(LENS)
    sol=lens.modifiers.new('Lens thickness · 1.2 mm','SOLIDIFY'); sol.thickness=.0012
    bevel=lens.modifiers.new('Lens edge glint','BEVEL'); bevel.width=.00035; bevel.segments=2

# Bridge and two small saddle nose pads.
tube('Bridge · shallow saddle', [(-.009,front_y,zc+.003),(-.005,front_y-.001,zc+.006),(0,front_y-.0013,zc+.007),(.005,front_y-.001,zc+.006),(.009,front_y,zc+.003)],wire,GOLD,FRAME,False)
for x in (-.0105,.0105):
    tube(('Left' if x<0 else 'Right')+' · nose pad arm',[(x,front_y,zc-.001),(x*.78,front_y-.004,zc-.006),(x*.68,front_y-.007,zc-.008)],.00065,GOLD_DARK,FRAME)
    ellipsoid(('Left' if x<0 else 'Right')+' · silicone nose pad',(x*.68,front_y-.008,zc-.009),(.009,.004,.006),LENS,FRAME)

# Hinges sit just outside the rims; curved temples run backwards to ear tips.
for sign,label in [(-1,'Left'),(1,'Right')]:
    hx=sign*.061
    cylinder_between(label+' · hinge barrel',(hx,front_y-.001,zc+.002),(hx,front_y+.004,zc+.002),.0021,GOLD_DARK,FRAME)
    pts=[(hx,front_y+.003,zc+.002),(sign*.066,-.074,zc+.001),(sign*.068,-.045,zc-.002),
         (sign*.067,-.008,zc-.005),(sign*.064,.030,zc-.008),(sign*.057,.064,zc-.013)]
    temple=tube(label+' · curved temple arm · 135 mm',pts,.00145,GOLD,FRAME,False,4)
    temple['part']='temple arm'; temple['nominal_length_mm']=135
    tip=[(sign*.057,.064,zc-.013),(sign*.056,.077,zc-.016),(sign*.050,.094,zc-.024)]
    tube(label+' · acetate ear tip',tip,.0021,GOLD_DARK,FRAME,False,4)

# Proxy face only used for proportion checks. Approximate adult face width 140 mm.
ellipsoid('Head proxy · face', (0,-.015,1.445),(.142,.174,.190),SKIN,HEAD)
ellipsoid('Head proxy · hair cap',(0,.045,1.525),(.139,.103,.080),HAIR,HEAD)
for s,label in [(-1,'Left'),(1,'Right')]:
    ellipsoid(label+' · ear', (s*.073,-.025,1.438),(.027,.032,.047),SKIN,HEAD)
    # Eye markers behind the lenses to judge alignment, kept deliberately unobtrusive.
    ellipsoid(label+' · eye guide',(s*.033,-.119,1.455),(.013,.004,.006),HAIR,HEAD)
# Simple bridge/nose cue, extending toward camera (negative Y).
ellipsoid('Head proxy · nose bridge',(0,-.104,1.421),(.023,.032,.049),SKIN,HEAD)

# Floor and neutral studio setup.
bpy.ops.mesh.primitive_plane_add(size=4,location=(0,0,1.32)); floor=bpy.context.object; floor.name='Studio floor'; link(floor,STUDIO); floor.data.materials.append(FLOOR)
def aim(o,pt): o.rotation_euler=(Vector(pt)-o.location).to_track_quat('-Z','Y').to_euler()
def camera(name,loc,target,lens=65):
    bpy.ops.object.camera_add(location=loc); o=bpy.context.object; o.name=name; link(o,STUDIO); aim(o,target); o.data.lens=lens; return o
def light(name,loc,power,size,color,target):
    bpy.ops.object.light_add(type='AREA',location=loc); o=bpy.context.object; o.name=name; link(o,STUDIO); o.data.energy=power; o.data.shape='DISK'; o.data.size=size; o.data.color=color; aim(o,target)

light('Key · large softbox',(-.35,-.48,1.86),42,.42,(1.0,.82,.66),(0,-.01,1.44))
light('Fill · cool card',(.32,-.24,1.55),24,.34,(.70,.82,1.0),(0,0,1.44))
light('Rim · hair edge',(.05,.34,1.76),50,.30,(1.0,.77,.53),(0,0,1.48))
cam_front=camera('Camera · fit three-quarter',(.23,-.61,1.56),(0,-.01,1.45),68)
cam_detail=camera('Camera · front elevation',(0,-.57,1.455),(0,-.01,1.455),85)
cam_side=camera('Camera · temple profile',(.46,-.01,1.46),(0,-.005,1.45),75)
scene.render.engine='BLENDER_EEVEE_NEXT'; scene.eevee.taa_render_samples=32
scene.render.resolution_x=1200; scene.render.resolution_y=900; scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'; scene.render.film_transparent=False
scene.world.color=(.22,.22,.22)
scene.view_settings.view_transform='AgX'

# Store helpful camera variants, with fit image as the startup view/render.
for name,cam,path in [
    ('fit',cam_front,RENDERS/'glasses-fit.png'),
    ('front',cam_detail,RENDERS/'glasses-front.png'),
    ('side',cam_side,RENDERS/'glasses-side.png')]:
    scene.camera=cam; scene.render.filepath=str(path); bpy.ops.render.render(write_still=True)

scene.camera=cam_front; scene.render.filepath='//renders/glasses-fit.png'
# Frame dims and editable part group are documented in-file as custom properties.
FRAME['design']='Light champagne panto frame, independent lens/rim/bridge/temple/pad parts'
FRAME['front_width_mm']=122; FRAME['lens_width_mm']=52; FRAME['lens_height_mm']=41; FRAME['bridge_mm']=18
scene['fit_proxy']='Neutral adult head proxy, not a project character asset'
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
print('Saved',BLEND)
