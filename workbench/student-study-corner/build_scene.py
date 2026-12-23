"""After-school Japanese student desk corner, using the existing bag + glasses.

Run from the repository root with:
  blender -b --factory-startup --python workbench/student-study-corner/build_scene.py
"""
from pathlib import Path
import math
import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'workbench'/'student-study-corner'
RENDERS=OUT/'renders'; RENDERS.mkdir(parents=True,exist_ok=True)
BLEND=OUT/'student-study-corner.blend'

# Start clean; append the already-built props from their editable source files.
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
for c in list(bpy.data.collections):
    if c.name!='Collection': bpy.data.collections.remove(c)
scene=bpy.context.scene
for c in list(scene.collection.children): scene.collection.children.unlink(c)

def add_collection(name):
    c=bpy.data.collections.new(name); scene.collection.children.link(c); return c
ROOM=add_collection('01 · Room shell and window')
FURN=add_collection('02 · Desk and chair')
STUDY=add_collection('03 · Books, lamp, and desk details')
LIGHTS=add_collection('04 · Lighting and cameras')

def mat(name,color,rough=.5,metal=0,emission=None):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=rough; p.inputs['Metallic'].default_value=metal
    if emission and 'Emission Color' in p.inputs:
        p.inputs['Emission Color'].default_value=(*emission,1); p.inputs['Emission Strength'].default_value=.35
    return m

OAK=mat('Room · pale oak',(.43,.25,.12),.55)
OAK_LIGHT=mat('Furniture · honey oak',(.61,.39,.20),.4)
OAK_EDGE=mat('Furniture · darker edge',(.31,.17,.075),.48)
WALL=mat('Wall · warm ivory',(.73,.68,.56),.85)
WALL_ACCENT=mat('Wall · muted sage',(.32,.40,.34),.82)
GLASS=mat('Window · late afternoon blue',(.22,.47,.58),.25,.1)
FRAME=mat('Window · cream paint',(.88,.83,.70),.38)
PAPER=mat('Paper · warm white',(.88,.83,.71),.76)
INK=mat('Notebook · muted blue lines',(.16,.31,.43),.7)
NAVY=mat('Book cover · midnight blue',(.07,.14,.22),.5)
RUST=mat('Book cover · muted vermilion',(.48,.17,.095),.5)
FABRIC=mat('Chair cushion · dusty green',(.23,.31,.26),.83)
METAL=mat('Lamp · dark bronze',(.18,.19,.17),.29,.72)
LAMP_SHADE=mat('Lamp shade · warm enamel',(.78,.59,.30),.32,.2)
WARM=mat('Lamp bulb · warm glow',(1,.71,.35),.28,0,(1,.55,.23))
PENCIL=mat('Pencils · ochre',(.76,.40,.095),.32)
MUG=mat('Cup · celadon',(.33,.49,.40),.28)
CASE=mat('Spectacle case · muted blue leather',(.14,.25,.34),.38)
CASE_LINING=mat('Spectacle case · soft lining',(.37,.42,.40),.85)

def cube(name,loc,dims,material,coll,bevel=0,seg=3):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.name=name
    o.dimensions=dims; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    for c in list(o.users_collection): c.objects.unlink(o)
    coll.objects.link(o); o.data.materials.append(material)
    if bevel:
        b=o.modifiers.new('Soft furniture edges','BEVEL'); b.width=bevel; b.segments=seg
        o.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
    return o

def cylinder(name,a,b,r,material,coll,verts=24,r2=None):
    a,b=Vector(a),Vector(b); d=b-a
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts,radius=r,depth=d.length,location=(a+b)/2)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts,radius1=r,radius2=r2,depth=d.length,location=(a+b)/2)
    o=bpy.context.object; o.name=name; o.rotation_mode='QUATERNION'; o.rotation_quaternion=d.to_track_quat('Z','Y')
    for c in list(o.users_collection):c.objects.unlink(o)
    coll.objects.link(o); o.data.materials.append(material)
    if r<.025:
        be=o.modifiers.new('Edge glints','BEVEL'); be.width=min(r*.18,.0015); be.segments=2
        o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o

def sphere(name,loc,dims,material,coll):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=1,location=loc)
    o=bpy.context.object; o.name=name; o.dimensions=dims; bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    for c in list(o.users_collection):c.objects.unlink(o)
    coll.objects.link(o); o.data.materials.append(material)
    for p in o.data.polygons:p.use_smooth=True
    return o

def curve(name,pts,r,material,coll,cyclic=False):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.resolution_u=12; cu.bevel_depth=r; cu.bevel_resolution=2
    sp=cu.splines.new('POLY'); sp.points.add(len(pts)-1)
    for p,co in zip(sp.points,pts):p.co=(*co,1)
    sp.use_cyclic_u=cyclic; o=bpy.data.objects.new(name,cu); coll.objects.link(o); cu.materials.append(material); return o

def parent_group(objects,name,pivot,target,rotation=(0,0,0)):
    empty=bpy.data.objects.new(name,None); ROOM.objects.link(empty); empty.location=pivot
    bpy.context.view_layer.update(); inv=empty.matrix_world.inverted()
    for o in objects:o.parent=empty; o.matrix_parent_inverse=inv
    empty.rotation_euler=rotation; empty.location=target; bpy.context.view_layer.update(); return empty

def append_collections(path,names):
    wanted=list(names)
    with bpy.data.libraries.load(str(path),link=False) as (src,dst): dst.collections=wanted
    out=[]
    for c in dst.collections:
        if c:
            scene.collection.children.link(c); out.append(c)
    return out

# Append source assets and place the bag on a wall hook, front facing the camera.
bag_coll,bag_flap=append_collections(ROOT/'workbench'/'randoseru'/'randoseru-study.blend',[
    '01 · Bag shell and permanent parts','02 · Closed flap and lock'])
bag_coll.name='05 · Existing asset · randoseru body'; bag_flap.name='06 · Existing asset · randoseru flap'
bag_objects=list(bag_coll.objects)+list(bag_flap.objects)
parent_group(bag_objects,'Placement · randoseru wall hook',(0,0,0),(-.91,.53,.42),(0,0,math.pi))

# Append the actual editable eyewear collection. It sits upright in a small stand.
(glasses_coll,)=append_collections(ROOT/'workbench'/'glasses'/'glasses-study.blend',[
    '01 · Eyewear · editable parts'])
glasses_coll.name='07 · Existing asset · champagne panto glasses'
parent_group(list(glasses_coll.objects),'Placement · spectacles on desk stand',(0,0,1.455),(.26,.15,.89))

# Room corner: floor, back wall, left return wall, and a broad window.
cube('Room · pale oak floor',(0,-.05,-.065),(2.9,2.0,.13),OAK,ROOM,.008)
cube('Room · back wall',(0,.91,1.05),(2.9,.10,2.1),WALL,ROOM,.008)
cube('Room · left wall',(-1.43,-.03,1.05),(.10,1.88,2.1),WALL,ROOM,.008)
# Window panel in front of the wall, divided by cream-painted mullions.
cube('Window · blue glass',( .44,.848,1.44),(.90,.012,.78),GLASS,ROOM,.005)
for x in (-.025,.905):cube('Window · vertical frame',(x,.831,1.44),(.035,.045,.84),FRAME,ROOM,.004)
for z in (1.02,1.86):cube('Window · horizontal frame',(.44,.831,z),(.96,.045,.035),FRAME,ROOM,.004)
cube('Window · center mullion',(.44,.818,1.44),(.018,.04,.80),FRAME,ROOM,.002)
cube('Window · crossbar',(.44,.817,1.43),(.88,.04,.018),FRAME,ROOM,.002)
cube('Window · sill',(.44,.77,1.00),(1.02,.16,.045),OAK_LIGHT,ROOM,.006)
# A quiet sage panel gives the wall behind the hook a little contrast.
cube('Wall · sage pinboard',(-.89,.842,1.18),(.54,.025,.70),WALL_ACCENT,ROOM,.01)
cube('Wall · pinboard rail',(-.89,.816,.815),(.58,.045,.025),OAK_LIGHT,ROOM,.004)

# Wall hook and round wooden peg carry the existing school bag.
cylinder('Bag hook · stem',(-.91,.79,.82),(-.91,.62,.82),.012,METAL,ROOM)
sphere('Bag hook · peg',(-.91,.605,.82),(.045,.035,.045),OAK_LIGHT,ROOM)
cylinder('Bag hook · stop',(-.91,.59,.82),(-.91,.58,.82),.018,METAL,ROOM)

# Modular oak desk and chair.
cube('Desk · top',(0.03,.22,.735),(1.36,.62,.055),OAK_LIGHT,FURN,.018,4)
cube('Desk · apron',(0.03,.22,.675),(1.23,.49,.065),OAK,FURN,.009)
for x in (-.57,.63):
    for y in (-.015,.455):cube('Desk · square leg',(x,y,.365),(.055,.055,.62),OAK,FURN,.006)
cube('Desk · side drawer',(.36,.25,.637),(.38,.47,.065),OAK_EDGE,FURN,.009)
cube('Desk · drawer face',(.36,-.001,.636),(.35,.018,.055),OAK_LIGHT,FURN,.004)
cylinder('Desk · brass drawer pull',(.36,-.022,.636),(.36,-.035,.636),.009,METAL,FURN)

# Student chair, pulled slightly away from the desk.
cube('Chair · seat frame',(.03,-.53,.455),(.47,.43,.055),OAK,FURN,.015,4)
cube('Chair · cushion',(.03,-.53,.49),(.43,.39,.045),FABRIC,FURN,.024,5)
for x in (-.17,.23):
    for y in (-.68,-.38):cube('Chair · leg',(x,y,.235),(.035,.035,.44),OAK_EDGE,FURN,.005)
for x in (-.17,.23):cube('Chair · back upright',(x,-.73,.73),(.035,.04,.50),OAK,FURN,.006)
cube('Chair · backrest',(.03,-.73,.84),(.44,.055,.20),OAK_LIGHT,FURN,.018,4)
cube('Chair · backrest inset',(.03,-.763,.84),(.32,.014,.105),FABRIC,FURN,.014,4)

# Desktop book stack and open notebook.
cube('Study book · bottom',(.28,.23,.772),(.32,.23,.018),RUST,STUDY,.005)
cube('Study book · middle',(.28,.23,.792),(.30,.22,.018),PAPER,STUDY,.004)
cube('Study book · top',(.28,.23,.812),(.29,.215,.018),NAVY,STUDY,.005)
cube('Notebook · left page',(-.31,.15,.771),(.28,.34,.012),PAPER,STUDY,.004)
cube('Notebook · right page',(-.02,.15,.771),(.28,.34,.012),PAPER,STUDY,.004)
cube('Notebook · blue cover',(-.165,.15,.757),(.59,.36,.018),NAVY,STUDY,.005)
for y in (.025,.065,.105,.145,.185,.225,.265):
    curve('Notebook · ruled line',[(-.43,y,.779),(-.20,y,.779)],.00065,INK,STUDY)
    curve('Notebook · ruled line',[(-.13,y,.779),(.10,y,.779)],.00065,INK,STUDY)
curve('Notebook · center fold',[(-.165,-.02,.779),(-.165,.32,.779)],.001,PAPER,STUDY)

# Pencils in a simple cup, plus a ceramic mug.
cylinder('Pencil cup · body',(.54,.36,.805),(.54,.36,.90),.048,MUG,STUDY,32,r2=.041)
cylinder('Pencil cup · dark opening',(.54,.36,.897),(.54,.36,.901),.037,OAK_EDGE,STUDY,32)
for i,(x,y) in enumerate(((.515,.35),(.54,.37),(.565,.35),(.535,.39))):
    cylinder(f'Pencil {i+1}',(x,y,.89),(x+.012,y+.005,1.02-(i%2)*.025),.0045,PENCIL,STUDY,12,r2=.0025)
    cylinder(f'Pencil {i+1} · graphite',(x+.012,y+.005,1.02-(i%2)*.025),(x+.013,y+.005,1.026-(i%2)*.025),.0025,METAL,STUDY,8,r2=.0003)
cylinder('Tea mug · celadon body',(.52,-.10,.76),(.52,-.10,.865),.047,MUG,STUDY,32,r2=.041)
cylinder('Tea mug · tea surface',(.52,-.10,.864),(.52,-.10,.866),.035,OAK_EDGE,STUDY,32)
curve('Tea mug · handle',[(.56,-.10,.845),(.61,-.10,.845),(.622,-.10,.81),(.61,-.10,.78),(.56,-.10,.78)],.008,MUG,STUDY)

# Open spectacle case, beside a small stand that keeps the open glasses visible.
cube('Spectacle case · lower shell',(.25,-.13,.779),(.18,.09,.032),CASE,STUDY,.012,4)
cube('Spectacle case · velvet well',(.25,-.13,.797),(.15,.064,.009),CASE_LINING,STUDY,.015,4)
cube('Spectacle case · open lid',(.25,-.075,.835),(.18,.014,.092),CASE,STUDY,.010,4)
cube('Spectacle case · lid lining',(.25,-.084,.835),(.153,.006,.068),CASE_LINING,STUDY,.012,4)
for x in (.19,.25,.31):
    cylinder('Spectacle case · hinge',(x,-.071,.792),(x+.022,-.071,.792),.0045,METAL,STUDY,16)
# Discreet spectacle stand: low wood base and two brass cradle arms.
cube('Spectacle stand · wood base',(.26,.15,.779),(.19,.09,.035),OAK_LIGHT,STUDY,.012,4)
for x in (.22,.30):
    cylinder('Spectacle stand · upright',(x,.15,.795),(x,.15,.865),.0045,METAL,STUDY)
    curve('Spectacle stand · cradle',[(x-.018,.15,.865),(x-.012,.145,.876),(x,.142,.88),(x+.012,.145,.876),(x+.018,.15,.865)],.003,METAL,STUDY)

# Desk lamp, hinged arm, conical shade and warm LED.
cylinder('Lamp · weighted base',(-.52,.37,.775),(-.52,.37,.795),.085,METAL,STUDY,32,r2=.073)
cylinder('Lamp · lower arm',(-.52,.37,.79),(-.48,.34,1.03),.012,METAL,STUDY)
sphere('Lamp · joint',(-.48,.34,1.03),(.04,.04,.04),LAMP_SHADE,STUDY)
cylinder('Lamp · upper arm',(-.48,.34,1.03),(-.30,.16,1.18),.010,METAL,STUDY)
cylinder('Lamp · shade',(-.30,.16,1.16),(-.24,.10,1.22),.09,LAMP_SHADE,STUDY,32,r2=.045)
sphere('Lamp · bulb',(-.275,.13,1.16),(.035,.035,.025),WARM,STUDY)

# Small wall shelf, a few books and a pinned note; they frame the window without crowding it.
cube('Wall shelf · oak',(.78,.70,1.92),(.78,.20,.045),OAK_LIGHT,ROOM,.008)
for x,h,ma in ((.49,.23,NAVY),(.55,.19,RUST),(.62,.27,WALL_ACCENT),(.70,.21,PAPER)):
    cube('Wall shelf · book',(x,.685,1.942+h/2),(.045,.13,h),ma,ROOM,.002)
cube('Wall note · paper',(-.91,.805,1.27),(.20,.016,.22),PAPER,ROOM,.004)
curve('Wall note · line 1',[(-.98,.793,1.31),(-.85,.793,1.31)],.001,INK,ROOM)
curve('Wall note · line 2',[(-.98,.793,1.27),(-.85,.793,1.27)],.001,INK,ROOM)
curve('Wall note · line 3',[(-.98,.793,1.23),(-.88,.793,1.23)],.001,INK,ROOM)

# Lighting and two composition cameras.
def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def area(name,loc,target,power,size,color):
    bpy.ops.object.light_add(type='AREA',location=loc); o=bpy.context.object; o.name=name
    for c in list(o.users_collection):c.objects.unlink(o)
    LIGHTS.objects.link(o); o.data.energy=power; o.data.shape='DISK'; o.data.size=size; o.data.color=color; aim(o,target); return o
area('Window light · late afternoon',(1.10,.20,1.75),(-.3,-.25,.6),190,1.15,(1.0,.72,.48))
area('Soft fill · front',(.1,-1.8,1.65),(0,.2,.8),130,1.5,(.74,.82,1.0))
area('Rim · upper left',(-1.1,.15,1.7),(-.2,.15,.8),85,.9,(1.0,.84,.65))
bpy.ops.object.light_add(type='POINT',location=(-.275,.13,1.16)); bulb=bpy.context.object; bulb.name='Desk lamp · warm practical'
for c in list(bulb.users_collection):c.objects.unlink(bulb)
LIGHTS.objects.link(bulb); bulb.data.energy=12; bulb.data.color=(1.0,.59,.30); bulb.data.shadow_soft_size=.08

def camera(name,loc,target,ortho=None,lens=52):
    bpy.ops.object.camera_add(location=loc); o=bpy.context.object; o.name=name
    for c in list(o.users_collection):c.objects.unlink(o)
    LIGHTS.objects.link(o); aim(o,target)
    if ortho:o.data.type='ORTHO'; o.data.ortho_scale=ortho
    else:o.data.lens=lens
    return o
maincam=camera('Camera · whole student corner',(2.05,-3.35,2.00),(-.02,.20,.94),3.25)
detailcam=camera('Camera · bag and spectacles detail',(1.45,-2.20,1.46),(-.36,.29,.78),2.25)

scene.render.engine='BLENDER_EEVEE_NEXT'; scene.eevee.taa_render_samples=32
scene.render.resolution_x=1400; scene.render.resolution_y=1100; scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'; scene.view_settings.view_transform='AgX'
scene.world.color=(.18,.18,.18)
for cam,path in ((maincam,RENDERS/'after-school-corner.png'),(detailcam,RENDERS/'after-school-detail.png')):
    scene.camera=cam; scene.render.filepath=str(path); bpy.ops.render.render(write_still=True)
scene.camera=maincam; scene.render.filepath='//renders/after-school-corner.png'
scene['concept']='After school: randoseru on its wall peg; spectacles on a small desk stand beside an open notebook.'
scene['character']='No character included. Proportions use the existing 260 × 200 × 340 mm randoseru asset and 122 mm eyewear asset.'
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
print('Saved',BLEND)
