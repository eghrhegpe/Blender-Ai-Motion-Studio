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
    for o in objects:
        if o.parent is None:
            o.parent=empty
            o.matrix_parent_inverse=inv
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
parent_group(bag_objects,'Placement · randoseru wall hook',(0,0,0),(-.91,.555,.432),(0,0,math.pi))

(glasses_coll,)=append_collections(ROOT/'workbench/glasses/glasses-study.blend',
    ['01 · Eyewear · editable parts'])
glasses_coll.name='07 · Existing asset · champagne panto glasses'
parent_group(list(glasses_coll.objects),'Placement · spectacles on books',(0,-.112,1.455),(.28,.16,.8428))

# Append just the millimetre-scale rig and children; keep its animation.

# Children reference their parent, so load them explicitly as well.
with bpy.data.libraries.load(str(ROOT/'workbench/pencil-case/Nagi.blend')) as (src,dst):
    dst.objects=[n for n in src.objects if n not in ('Studio','Camera') and not n.startswith('Area')]
tin=add_collection('08 · NAGI')
for obj in dst.objects:
    tin.objects.link(obj)
    if not obj.parent:
        obj.scale=(.001,)*3
        obj.location=(.262,.005,.7625)
scene.frame_end=262
scene.frame_set(41)

# Room corner: floor, back wall, left return wall, and a broad window.
cube('Room · pale oak floor',(0,-.05,-.065),(2.9,2.0,.13),OAK,ROOM,.008)
cube('Room · back wall',(0,.91,1.25),(2.9,.10,2.5),WALL,ROOM,.008)
cube('Room · left wall',(-1.43,-.03,1.25),(.10,1.88,2.5),WALL,ROOM,.008)
# Window panel in front of the wall, divided by cream-painted mullions.
cube('Window · blue glass',( .44,.848,1.44),(.90,.012,.78),GLASS,ROOM,.005)
for x in (-.025,.905):cube('Window · vertical frame',(x,.831,1.44),(.035,.045,.84),FRAME,ROOM,.004)
for z in (1.02,1.86):cube('Window · horizontal frame',(.44,.831,z),(.96,.045,.035),FRAME,ROOM,.004)
cube('Window · center mullion',(.44,.818,1.44),(.018,.04,.80),FRAME,ROOM,.002)
cube('Window · crossbar',(.44,.817,1.43),(.88,.04,.018),FRAME,ROOM,.002)
cube('Window · sill',(.44,.77,1.00),(1.02,.16,.045),OAK_LIGHT,ROOM,.006)
# Layered dusk panorama behind the mullions.
sky=GLASS.node_tree.nodes['Principled BSDF']
sky.inputs['Emission Color'].default_value=(1,.58,.32,1)
sky.inputs['Emission Strength'].default_value=1.1
sunmat=mat('Evening sun',(1,.65,.26),emission=(1,.36,.11))
sunmat.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value=4
cylinder('Sun',(.685,.837,1.57),(.685,.839,1.57),.093,sunmat,ROOM,64)
for i,h in enumerate([.16,.21,.19,.12,.09,.22,.28,.15,.13,.11,.18,.26]):
    x=.033+i*.074
    cube('Distant roof',(x,.838,1.04+h/2),(.074,.005,h),INK,ROOM)
    for k in range(i%4):
        cube('Warm window',(x-.02+k*.019,.834,1.01+h),(.01,.002,.019),WARM,ROOM)
for i in range(15):
    cube('Floor joint',(0,-.98+i*.125,.0001),(2.89,.0018,.0002),OAK_EDGE,ROOM)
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
    for y in (-.015,.455):cube('Desk · square leg',(x,y,.35),(.055,.055,.70),OAK,FURN,.006)
# Thin oak rails leave room for a sliding tray below the apron.
for x in (.168,.552):
    cube('Desk · runner cheek',(x,.226,.598),(.016,.498,.089),OAK,FURN,.002)
    cube('Desk · runner ledge',(x+(.017 if x<.36 else -.017),.226,.559),(.018,.476,.009),OAK_EDGE,FURN,.001)
drawer=bpy.data.objects.new('Desk · drawer slide',None)
FURN.objects.link(drawer)
drawer.empty_display_size=.04
drawer.lock_location=(True,False,True)
drawer.lock_rotation=drawer.lock_scale=(True,True,True)
slide_limit=drawer.constraints.new('LIMIT_LOCATION')
slide_limit.owner_space='LOCAL'
slide_limit.use_min_y=slide_limit.use_max_y=True
slide_limit.min_y,slide_limit.max_y=-.321,-.026
drawer.location=(.36,-.026,.564)
def tray_board(label,loc,size,finish):
    o=cube('Drawer · '+label,loc,size,finish,FURN,.002)
    o.parent=drawer
tray_board('floor',(0,.232,.004),(.358,.464,.008),OAK_LIGHT)
for x in (-.173,.173):
    tray_board('side',(x,.232,.037),(.012,.464,.058),OAK)
tray_board('back',(0,.458,.037),(.334,.012,.058),OAK)
tray_board('front',(0,-.009,.034),(.386,.018,.081),OAK_LIGHT)
tray_board('felt',(0,.226,.009),(.331,.449,.002),FABRIC)
for x in (-.074,.074):
    tray_board('divider',(x,.226,.028),(.005,.452,.04),OAK_LIGHT)
brass=mat('Satin brass',(.61,.34,.105),.29,.82)
for x in (-.056,.056):
    cylinder('Pull · post',(x,-.018,.035),(x,-.045,.035),.005,brass,FURN).parent=drawer
cylinder('Pull · bar',(-.065,-.045,.035),(.065,-.045,.035),.006,brass,FURN).parent=drawer
for frame,travel in [(141,0),(165,.295),(190,.295),(214,0)]:
    drawer.location.y=-.026-travel
    drawer.keyframe_insert(data_path='location',index=1,frame=frame)

# Student chair, pulled slightly away from the desk.
def student_chair():
    trim=mat('Chair · flax piping',(.64,.55,.36),.78)
    cube('Chair · oak seat pan',(.03,-.53,.443),(.46,.42,.036),OAK_LIGHT,FURN,.014,5)
    cube('Chair · sage upholstery',(.03,-.52,.482),(.43,.368,.05),FABRIC,FURN,.023,7)
    seam=[]
    for i,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for k in range(13):
            a=(i+k/12)*math.pi/2
            seam.append((.03+sx*.192+.023*math.cos(a),-.52+sy*.161+.023*math.sin(a),.484))
    curve('Chair · corded welt',seam,.002,trim,FURN,True)
    for s in (-1,1):
        x=.03+s*.191
        for t in (-1,1):
            foot=(x+s*.021,-.53+t*.19,.006)
            cylinder('Chair · felt glide',(*foot[:2],0),(*foot[:2],.009),.013,OAK_EDGE,FURN)
            cylinder('Chair · tapered leg',foot,(x,-.53+t*.166,.431),.014,OAK,FURN,verts=32,r2=.021)
        cube('Chair · side rail',(x,-.53,.406),(.026,.332,.04),OAK,FURN,.005)
        cylinder('Chair · stretcher',(x+s*.013,-.71,.17),(x+s*.013,-.35,.17),.012,OAK,FURN)
        cylinder('Chair · back post',(x,-.723,.438),(x,-.741,.817),.018,OAK,FURN,32,.014)
        cylinder('Chair · walnut plug',(x,-.744,.832),(x,-.761,.832),.006,OAK_EDGE,FURN)
    for y in (-.696,-.364):
        cube('Chair · cross rail',(.03,y,.406),(.382,.024,.04),OAK,FURN,.005)
    cylinder('Chair · cross brace',(-.176,-.53,.17),(.236,-.53,.17),.011,OAK,FURN)
    # Bow the laminated back towards the sitter at both ends.
    verts=[]; faces=[(3,2,1,0)]
    for i in range(33):
        u=i/16-1
        y=-.787+.064*u*u
        for dy,z in ((-.013,.784),(.013,.784),(.013,.904),(-.013,.904)):
            verts.append((.03+.221*u,y+dy,z-.015*u*u))
        if i:
            for k in range(4):
                a=4*(i-1)+k; b=4*(i-1)+(k+1)%4
                faces.append((a,b,b+4,a+4))
    faces.append((128,129,130,131))
    mesh=bpy.data.meshes.new('Bent oak laminate')
    mesh.from_pydata(verts,[],faces); mesh.update()
    back=bpy.data.objects.new('Chair · bentwood backrest',mesh)
    FURN.objects.link(back); mesh.materials.append(OAK_LIGHT)
    bevel=back.modifiers.new('Eased perimeter','BEVEL')
    bevel.width=.009; bevel.segments=5; bevel.limit_method='ANGLE'
    back.modifiers.new('Corner normals','WEIGHTED_NORMAL')

student_chair()


# Desktop book stack and open notebook.
cube('Study book · bottom',(.28,.23,.7715),(.32,.23,.018),RUST,STUDY,.005)
cube('Study book · middle',(.28,.23,.791),(.30,.22,.021),PAPER,STUDY,.004)
cube('Study book · top',(.28,.23,.81125),(.29,.215,.0195),NAVY,STUDY,.005)
for x,y,z,w,h in [(.28,.115,.7715,.32,.018),(.28,.12,.791,.30,.021),(.28,.1225,.81125,.29,.0195)]:
    cube('Page block',(x,y,z),(w-.018,.002,h-.006),PAPER,STUDY,.0007)
    for offset in (-.003,0,.003):
        cube('Page edges',(x,y-.001,z+offset),(w-.02,.0002,.00025),OAK,STUDY)
cube('Notebook · left page',(-.31,.15,.771),(.28,.34,.012),PAPER,STUDY,.004)
cube('Notebook · right page',(-.02,.15,.771),(.28,.34,.012),PAPER,STUDY,.004)
cube('Notebook · blue cover',(-.165,.15,.757),(.59,.36,.018),NAVY,STUDY,.005)
for y in (.025,.065,.105,.145,.185,.225,.265):
    curve('Notebook · ruled line',[(-.43,y,.779),(-.20,y,.779)],.00065,INK,STUDY)
    curve('Notebook · ruled line',[(-.13,y,.779),(.10,y,.779)],.00065,INK,STUDY)
curve('Notebook · center fold',[(-.165,-.02,.779),(-.165,.32,.779)],.001,PAPER,STUDY)

# Continuous open vessels. Profiles run from underside to rim to inner floor.
def vessel(name, x, y, z, profile, material, sides=64):
    verts=[]
    for radius,height in profile:
        for i in range(sides):
            angle=math.tau*i/sides
            verts.append((radius*math.cos(angle),radius*math.sin(angle),height))
    return shell(name,verts,sides,(x,y,z),material)

def shell(name,verts,n,pos,material):
    faces=[tuple(reversed(range(n)))]
    for a in range(0,len(verts)-n,n):
        for i in range(n):
            j=(i+1)%n
            faces.append((a+i,a+j,a+n+j,a+n+i))
    faces.append(tuple(range(len(verts)-n,len(verts))))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    obj=bpy.data.objects.new(name,mesh)
    obj.location=pos
    STUDY.objects.link(obj)
    mesh.materials.append(material)
    for face in mesh.polygons:
        face.use_smooth=len(face.vertices)==4
    return obj

def band(x,y,z,r,material):
    curve('Glaze line',[(x+r*math.cos(i*math.pi/48),y+r*math.sin(i*math.pi/48),z)
                        for i in range(96)],.0008,material,STUDY,True)

gold=mat('Gilt',(.78,.4,.095),.24,.68)
tea=mat('Roasted tea',(.135,.037,.007),.13)
vessel('Celadon cup',.52,.04,.7625,[(.029,0),(.031,.002),(.031,.005),(.038,.009),
    (.042,.018),(.043,.093),(.042,.095),(.040,.095),(.039,.093),(.038,.02),(.035,.014),(.03,.012)],MUG)
band(.52,.04,.854,.043,gold)
band(.52,.04,.784,.042,NAVY)
cylinder('Tea',(.52,.04,.841),(.52,.04,.842),.03895,tea,STUDY,64)
curve('Loop handle',[(.56+.033*math.sin(i*math.pi/32),.04,.812+.028*math.cos(i*math.pi/32))
                     for i in range(33)],.006,MUG,STUDY)
vessel('Fluted pen pot',.54,.36,.7625,[(.037,0),(.04,.004),(.04,.116),(.039,.118),
    (.036,.118),(.035,.116),(.035,.007),(.033,.005)],NAVY)
for i in range(32):
    a=math.tau*i/32
    x,y=.54+.04*math.cos(a),.36+.04*math.sin(a)
    cylinder('Flute',(x,y,.77),(x,y,.874),.0014,NAVY,STUDY,10)
band(.54,.36,.878,.04,gold)
for i,material in enumerate([RUST,PENCIL,MUG,FRAME,NAVY]):
    a=i*math.tau/5
    def tip(r,h):
        return (.54+r*math.cos(a),.36+r*math.sin(a),.7675+h)
    h=.158+.012*(i%3)
    cylinder('Pencil',tip(.013,0),tip(.033,h),.004,material,STUDY,6)
    cylinder('Wood',tip(.033,h),tip(.0345,h+.012),.004,OAK_LIGHT,STUDY,6,r2=.001)
    cylinder('Lead',tip(.0345,h+.012),tip(.035,h+.016),.001,METAL,STUDY,8,r2=.0001)

# Two recessed trays, the lid slightly past vertical.
def tray(name,depth):
    verts=[]
    for inset,height in [(3,0),(1,1),(0,4),(0,depth-1),(1,depth),(3,depth),(4,depth-1),(4,6),(6,4)]:
        for j,(cx,cy) in enumerate([(74,25),(-74,25),(-74,-25),(74,-25)]):
            for k in range(10):
                a=(j+k/9)*math.pi/2
                verts.append(((cx+(15-inset)*math.cos(a))*.001,
                              (cy+(15-inset)*math.sin(a))*.001,height*.001))
    obj=shell(name,verts,40,(.54,.19,.7625),CASE)
    obj.data.materials.append(CASE_LINING)
    for face in obj.data.polygons:
        if face.index>200:
            face.material_index=1
    return obj
tray('Spectacle well',26)
lid=tray('Case lid',13)
lid.rotation_euler.x=math.radians(105)
lid.location=(.54,.256,.830)
cylinder('Case hinge',(.47,.232,.789),(.61,.232,.789),.003,gold,STUDY)
cube('Case clasp',(.54,.149,.784),(.024,.004,.008),gold,STUDY,.002)

for obj in STUDY.objects:
    if obj.name.startswith('Notebook'):
        obj.location.z+=.006

# Sun motif repeated in the homework sketch.
for i in range(4):
    y=.20+i*.009
    curve('Study · waves',[(-.40+j*.002,y+.005*math.sin(j*.18+i*.36),.7858)
                          for j in range(81)],.0007,INK,STUDY)
curve('Study · setting sun',[(-.32+.036*math.cos(i*math.pi/40),
    .23+.036*math.sin(i*math.pi/40),.7858) for i in range(41)],.001,RUST,STUDY)
# Windowsill peperomia, two tones of waxy leaves.
leaf=mat('Jade',(.055,.24,.116),.45)
vessel('Stoneware pot',.075,.756,1.0225,[(.04,0),(.044,.005),(.056,.092),(.054,.095),
       (.05,.095),(.049,.092),(.038,.009)],RUST)
cylinder('Soil',(.075,.756,1.103),(.075,.756,1.104),.048,OAK_EDGE,STUDY,48)
for i in range(14):
    a=math.tau*i*.382
    length=.054+.02*math.cos(i)
    dx,dy=length*math.cos(a),length*math.sin(a)
    top=1.146+.009*i
    curve('Stem',[(.075,.756,1.1),(.075+dx*.4,.756+dy*.4,top-.018),
                  (.075+dx,.756+dy,top)],.0016,leaf,STUDY)
    blade=sphere('Leaf',(.075+dx,.756+dy,top),(.078,.045,.009),leaf if i%3 else FABRIC,STUDY)
    blade.rotation_euler=(.23*math.cos(i),-.3,a)
# Desk lamp · articulated task light, brass hardware and spun enamel reflector.
def task_lamp():
    brass=mat('Lamp · satin brass',(.74,.42,.13),.27,.82)
    enamel=mat('Lamp · pine enamel',(.045,.17,.15),.23,.28)
    vessel('Lamp · stepped foot',-.52,.37,.7625,[
        (.078,0),(.081,.003),(.081,.006),(.079,.008),(.079,.012),
        (.076,.016),(.055,.023),(.027,.026),(.022,.029),(.022,.035)],enamel)
    cylinder('Lamp · foot trim',(-.52,.37,.769),(-.52,.37,.772),.081,brass,STUDY,64)
    cylinder('Lamp · stem',(-.52,.37,.795),(-.52,.37,.837),.013,METAL,STUDY)
    cylinder('Lamp · button',(-.49,.33,.782),(-.49,.33,.793),.009,brass,STUDY)
    base=Vector((-.52,.37,.837))
    elbow=Vector((-.562,.405,1.109))
    head=Vector((-.33,.21,1.248))
    axle=Vector((.195,.232,0)).normalized()
    # All three pins are parallel. Express each offset in the fixed foot frame.
    mount=bpy.data.objects.new('Lamp · fixed axle frame',None)
    STUDY.objects.link(mount)
    mount.location=base
    mount.rotation_mode='QUATERNION'
    mount.rotation_quaternion=axle.to_track_quat('Z','Y')
    mount.empty_display_size=.02
    axes=mount.rotation_quaternion.inverted()
    parent=mount
    joints=[]
    for label,offset,limit in [('base',base-base,15),('elbow',elbow-base,20),('head',head-elbow,30)]:
        joint=bpy.data.objects.new('Lamp · hinge '+label,None)
        STUDY.objects.link(joint)
        joint.parent=parent
        joint.location=axes @ offset
        joint.empty_display_type='CIRCLE'
        joint.empty_display_size=.034
        joint.lock_location=joint.lock_scale=(True,True,True)
        joint.lock_rotation=(True,True,False)
        stop=joint.constraints.new('LIMIT_ROTATION')
        stop.owner_space='LOCAL'
        stop.use_limit_x=stop.use_limit_y=stop.use_limit_z=True
        stop.min_z=-math.radians(limit)
        stop.max_z=math.radians(limit)
        joints.append(joint)
        parent=joint
    bpy.context.view_layer.update()

    def attach_new(before,joint):
        for part in set(STUDY.objects)-before:
            part.parent=joint
            part.matrix_parent_inverse=joint.matrix_world.inverted()

    for center,joint in zip((base,elbow,head),joints):
        before=set(STUDY.objects)
        cylinder('Lamp · pivot drum',center-axle*.022,center+axle*.022,.016,enamel,STUDY,48)
        for sign in (-1,1):
            v=axle*sign
            cylinder('Lamp · washer',center+v*.022,center+v*.025,.012,brass,STUDY,40)
            cylinder('Lamp · hex bolt',center+v*.025,center+v*.029,.007,METAL,STUDY,6)
        attach_new(before,joint)
    for a,b,joint in ((base,elbow,joints[0]),(elbow,head,joints[1])):
        before=set(STUDY.objects)
        d=b-a
        radial=d.cross(axle).normalized()
        for sign in (-1,1):
            offset=sign*.014*axle
            cylinder('Lamp · arm rail',a+offset,b+offset,.0055,METAL,STUDY)
        for t in (.065,.45):
            cylinder('Lamp · anchor',a+t*d-.015*axle,a+t*d+.015*axle,.003,brass,STUDY)
        turns=[]
        for i in range(321):
            phase=math.tau*i/16
            turns.append(a+(.065+.385*i/320)*d+.006*(math.cos(phase)*axle+math.sin(phase)*radial))
        curve('Lamp · tension spring',turns,.00125,brass,STUDY)
        attach_new(before,joint)
    before=set(STUDY.objects)
    axis=Vector((.45,-.25,-1)).normalized()
    def along(t):
        return head+t*axis
    cylinder('Lamp · socket',along(.01),along(.095),.019,METAL,STUDY,40)
    cylinder('Lamp · collar',along(.032),along(.043),.022,brass,STUDY,48)
    # Start at the crown, curl around the rolled lip, return along the ivory interior.
    shade=vessel('Lamp · bell',*head,[
        (.021,.041),(.03,.043),(.043,.048),(.055,.057),(.065,.069),
        (.072,.084),(.078,.104),(.085,.125),(.092,.133),
        (.094,.134),(.095,.136),(.094,.138),(.091,.139),(.089,.137),
        (.082,.126),(.075,.105),(.069,.085),(.062,.071),(.053,.059),
        (.042,.051),(.029,.046),(.021,.044)],enamel,96)
    shade.rotation_mode='QUATERNION'
    shade.rotation_quaternion=axis.to_track_quat('Z','Y')
    shade.data.materials.append(brass)
    shade.data.materials.append(FRAME)
    for face in shade.data.polygons[1:]:
        ring=(face.index-1)//96
        face.material_index=2 if ring>=13 else int(ring>=8)
    sphere('Lamp · opal bulb',along(.11),(.053,)*3,WARM,STUDY)
    attach_new(before,joints[2])
    for joint,degrees in zip(joints,(12,6,-14)):
        for frame,value in [(214,0),(238,degrees),(262,0)]:
            joint.rotation_euler.z=math.radians(value)
            joint.keyframe_insert(data_path='rotation_euler',index=2,frame=frame)
    scene.frame_set(41)
    return along(.153),joints[2]

lamp_light_position,head_joint=task_lamp()


# Small wall shelf, a few books and a pinned note; they frame the window without crowding it.
cube('Wall shelf · oak',(.78,.76,1.92),(.78,.20,.045),OAK_LIGHT,ROOM,.008)
for x,h,ma in ((.49,.23,NAVY),(.55,.19,RUST),(.62,.27,WALL_ACCENT),(.70,.21,PAPER)):
    cube('Wall shelf · book',(x,.72,1.9425+h/2),(.045,.13,h),ma,ROOM,.002)
cube('Wall note · paper',(-.91,.805,1.27),(.20,.016,.22),PAPER,ROOM,.004)
curve('Wall note · line 1',[(-.98,.793,1.31),(-.85,.793,1.31)],.001,INK,ROOM)
curve('Wall note · line 2',[(-.98,.793,1.27),(-.85,.793,1.27)],.001,INK,ROOM)
curve('Wall note · line 3',[(-.98,.793,1.23),(-.88,.793,1.23)],.001,INK,ROOM)

# Lighting and composition cameras.
def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def area(name,loc,target,power,size,color):
    bpy.ops.object.light_add(type='AREA',location=loc); o=bpy.context.object; o.name=name
    for c in list(o.users_collection):c.objects.unlink(o)
    LIGHTS.objects.link(o); o.data.energy=power; o.data.shape='DISK'; o.data.size=size; o.data.color=color; aim(o,target); return o
window_light=area('Window light · late afternoon',(1.10,.20,1.75),(-.3,-.25,.6),48,.42,(1.0,.72,.48))
fill=area('Soft fill · front',(.1,-1.8,1.65),(0,.2,.8),28,1.5,(.74,.82,1.0))
rim=area('Rim · upper left',(-1.1,.15,1.7),(-.2,.15,.8),12,.9,(1.0,.84,.65))
bpy.ops.object.light_add(type='POINT',location=lamp_light_position); bulb=bpy.context.object; bulb.name='Desk lamp · warm practical'
for c in list(bulb.users_collection):c.objects.unlink(bulb)
bulb.parent=head_joint
bulb.matrix_parent_inverse=head_joint.matrix_world.inverted()
LIGHTS.objects.link(bulb); bulb.data.energy=6; bulb.data.color=(1.0,.59,.30); bulb.data.shadow_soft_size=.025

def camera(name,loc,target,ortho=None,lens=52):
    bpy.ops.object.camera_add(location=loc); o=bpy.context.object; o.name=name
    for c in list(o.users_collection):c.objects.unlink(o)
    LIGHTS.objects.link(o); aim(o,target)
    if ortho:o.data.type='ORTHO'; o.data.ortho_scale=ortho
    else:o.data.lens=lens
    return o
maincam=camera('Camera · whole student corner',(1.21,-3.35,2.59),(-.10,.11,1.02),3.57)
detailcam=camera('Camera · desktop detail',(.62,-.86,1.55),(.338,.14,.801),.74)

scene.render.engine='CYCLES'
scene.cycles.samples=20
scene.cycles.use_denoising=False
scene.render.resolution_x=960; scene.render.resolution_y=740; scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'; scene.view_settings.view_transform='AgX'
scene.world.color=(.18,.18,.18)
# Dusk to lamplight on the same timeline as the props.
nightcam=camera('Camera · lamplight',(1.20,-2.7,1.94),(.02,.18,1.02),2.44)
def dusk(block,key,day,night):
    for f,value in [(141,day),(165,night)]:
        setattr(block,key,value)
        block.keyframe_insert(data_path=key,frame=f)
dusk(scene.world,'color',(.18,)*3,(.018,.027,.075))
for lamp,power,color in [
        (window_light,9,(.26,.44,1)),(fill,6,(.43,.57,1)),(rim,3,(.4,.5,1)),
        (bulb,12,(1,.53,.24))]:
    dusk(lamp.data,'energy',lamp.data.energy,power)
    dusk(lamp.data,'color',tuple(lamp.data.color),color)
dusk(sky.inputs['Emission Color'],'default_value',(1,.58,.32,1),(.035,.09,.34,1))
moon=sunmat.node_tree.nodes['Principled BSDF']
for key in ('Base Color','Emission Color'):
    dusk(moon.inputs[key],'default_value',tuple(moon.inputs[key].default_value),(.55,.76,1,1))
dusk(WARM.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'],'default_value',.35,3)
for f,label in [(41,'Tin open'),(141,'Temples folded'),(165,'Drawer open · night'),(214,'Drawer closed'),(238,'Lamp · reach'),(262,'Lamp · rest')]:
    scene.timeline_markers.new(label,frame=f)
scene.frame_set(41)

for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        area.spaces.active.region_3d.view_perspective='CAMERA'
        area.spaces.active.overlay.show_overlays=False
lampcam=camera('Camera · spring arm',(-1.24,-.62,1.39),(-.39,.25,1.01),lens=48)
for cam,frame,path in ((lampcam,238,RENDERS/'lamp-reach.png'),(nightcam,165,RENDERS/"after-school-night.png"),(maincam,41,RENDERS/'after-school-corner.png'),(detailcam,41,RENDERS/'after-school-detail.png')):
    scene.frame_set(frame)
    scene.cycles.samples=80 if cam==nightcam else 40 if cam==lampcam else 20
    scene.camera=cam; scene.render.filepath=str(path); bpy.ops.render.render(write_still=True)
scene.camera=maincam; scene.render.filepath='//renders/after-school-corner.png'
scene['concept']='After school: randoseru on its wall peg; spectacles on books beside an open notebook.'
scene['character']='No character included. Proportions use the existing 260 × 200 × 340 mm randoseru asset and eyewear asset.'
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
print('Saved',BLEND)
