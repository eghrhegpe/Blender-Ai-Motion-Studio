"""Editable randoseru concept and scale-fit proxy. Blender 4.3.2.

Standalone production artifact: no BAMS DSL and no course/test scaffolding.
Run: blender -b --factory-startup --python workbench/randoseru/build_randoseru.py
"""
from pathlib import Path
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "workbench" / "randoseru"
RENDERS = OUT / "renders"
BLEND = OUT / "randoseru-study.blend"

# Factory startup includes a 2 m cube that would occlude this small asset.
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for child in list(bpy.context.scene.collection.children):
    bpy.context.scene.collection.children.unlink(child)
    if child.users == 0: bpy.data.collections.remove(child)

# ---------- scene helpers ----------
def mat(name, color, rough=.45, metal=0):
    m = bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=rough; p.inputs['Metallic'].default_value=metal
    return m

LEATHER=mat('Leather · oxblood',(.105,.009,.018),.34)
LEATHER2=mat('Leather · edge and gusset',(.062,.006,.012),.40)
LINING=mat('Lining · warm canvas',(.66,.48,.31),.78)
THREAD=mat('Thread · warm ivory',(.84,.68,.43),.78)
BRASS=mat('Hardware · satin brass',(.58,.34,.10),.24,.72)
DARK=mat('Hardware · dark nickel',(.035,.044,.050),.26,.65)
PAD=mat('Back pad · charcoal teal',(.055,.095,.090),.88)
HAIR=mat('Fitting proxy · dark hair',(.028,.035,.045),.42)
MANNEQUIN=mat('Fitting proxy · warm ceramic',(.68,.52,.42),.62)
UNIFORM=mat('Fitting proxy · deep navy',(.045,.105,.17),.68)
BOOK=mat('Notebook · muted teal',(.22,.39,.35),.58)
PAPER=mat('Paper · warm white',(.86,.82,.68),.88)
FLOOR=mat('Studio floor · warm neutral',(.20,.22,.22),.82)

COLLECTIONS={}
def new_collection(name):
    c=bpy.data.collections.new(name); COLLECTIONS[name]=c; return c
CORE=new_collection('01 · Bag shell and permanent parts')
CLOSED=new_collection('02 · Closed flap and lock')
OPEN=new_collection('03 · Open flap and contents')
FIT=new_collection('04 · Fitting proxy and shoulder straps')

def link_obj(o, coll):
    for c in list(o.users_collection): c.objects.unlink(o)
    coll.objects.link(o); return o

def cube(name, loc, dims, material, coll, bevel=.004, seg=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o=bpy.context.object; o.name=name
    o.dimensions=dims; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    link_obj(o,coll); o.data.materials.append(material)
    if bevel:
        b=o.modifiers.new('Soft leather edges','BEVEL'); b.width=bevel; b.segments=seg
        o.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
    return o

def sphere(name, loc, dims, material, coll, seg=24, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=1, location=loc)
    o=bpy.context.object; o.name=name; o.dimensions=dims; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    link_obj(o,coll); o.data.materials.append(material)
    for p in o.data.polygons:p.use_smooth=True
    return o

def rounded_rect(w,d,r,n=6,cy=0):
    pts=[]
    corners=[(w/2-r,cy+d/2-r,0,90),(-w/2+r,cy+d/2-r,90,180),
             (-w/2+r,cy-d/2+r,180,270),(w/2-r,cy-d/2+r,270,360)]
    for x,y,a,b in corners:
        for k in range(n):
            t=math.radians(a+(b-a)*k/(n-1)); pts.append((x+r*math.cos(t),y+r*math.sin(t)))
    return pts

def make_shell():
    # A closed four-millimetre shell with an actual open mouth and lined cavity.
    w,d,h,t,r=.260,.200,.340,.004,.034
    outer0=rounded_rect(w,d,r); outer1=rounded_rect(w*.995,d*.995,r*.98)
    inner1=rounded_rect(w-2*t,d-2*t,max(.012,r-t)); inner0=rounded_rect(w-2*t,d-2*t,max(.012,r-t))
    n=len(outer0); verts=[]
    rings=[(outer0,0.0),(outer1,h),(inner1,h-.003),(inner0,t)]
    for loop,z in rings: verts.extend((x,y,z) for x,y in loop)
    faces=[]; mats=[]
    # outer walls, rim, inner walls; winding is corrected by mesh normals below
    for i in range(n):
        j=(i+1)%n
        faces.append((i,j,n+j,n+i)); mats.append(0)
        faces.append((n+i,n+j,2*n+j,2*n+i)); mats.append(1)
        faces.append((2*n+j,2*n+i,3*n+i,3*n+j)); mats.append(1)
    # Close the exterior underside and cavity floor independently. Joining both
    # caps through an annulus would give the inner-bottom loop three incident faces.
    faces.append(tuple(reversed(range(n)))); mats.append(0)
    faces.append(tuple(3*n+i for i in range(n))); mats.append(1)
    me=bpy.data.meshes.new('Open rounded rectangular shell · ring loft'); me.from_pydata(verts,[],faces); me.materials.append(LEATHER); me.materials.append(LINING); me.update()
    bm=bmesh.new();bm.from_mesh(me);bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(me);bm.free();me.update()
    o=bpy.data.objects.new('Main body · 260 × 200 × 340 mm · 4 mm shell',me); CORE.objects.link(o)
    for p,mi in zip(me.polygons,mats): p.material_index=mi
    # Simple weighted normals, without closing the mouth.
    for p in me.polygons:p.use_smooth=(len(p.vertices)==4)
    bevel=o.modifiers.new('Edge ease · 1.5 mm','BEVEL'); bevel.width=.0015; bevel.segments=3
    o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    o['outer_size_m']=[.260,.200,.340]; o['wall_thickness_m']=.004; o['cavity_open']=True
    return o

def curve(name, points, bevel, material, coll, cyclic=False):
    cu=bpy.data.curves.new(name,'CURVE'); cu.dimensions='3D'; cu.resolution_u=16; cu.bevel_depth=bevel; cu.bevel_resolution=3
    s=cu.splines.new('POLY'); s.points.add(len(points)-1)
    for p,co in zip(s.points,points):p.co=(*co,1)
    s.use_cyclic_u=cyclic
    o=bpy.data.objects.new(name,cu); coll.objects.link(o); cu.materials.append(material); return o

def torus(name, loc, major, minor, material, coll):
    bpy.ops.mesh.primitive_torus_add(major_radius=major,minor_radius=minor,major_segments=32,minor_segments=8,location=loc)
    o=bpy.context.object;o.name=name;link_obj(o,coll);o.data.materials.append(material)
    for p in o.data.polygons:p.use_smooth=True
    return o

# Fine embossing on both leather colours in object coordinates (metres).
for leather in (LEATHER, LEATHER2):
    nodes=leather.node_tree.nodes
    connect=leather.node_tree.links.new
    coords=nodes.new('ShaderNodeTexCoord')
    grain=nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value=970
    grain.inputs['Detail'].default_value=2
    bump=nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value=.00024
    bump.inputs['Strength'].default_value=.32
    connect(coords.outputs['Object'], grain.inputs[0])
    connect(grain.outputs['Fac'], bump.inputs['Height'])
    connect(bump.outputs['Normal'],nodes['Principled BSDF'].inputs['Normal'])
    nodes['Principled BSDF'].inputs['Coat Weight'].default_value=.17

def seam(name, points, coll):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'
    data.bevel_depth=.00052
    data.bevel_resolution=2
    data.use_fill_caps=True
    for a,b in zip(points,points[1:]):
        start,end=Vector(a),Vector(b)
        count=max(1,round((end-start).length/.006))
        for i in range(count):
            sp=data.splines.new('POLY')
            sp.points.add(1)
            for p,t in zip(sp.points,(.09,.81)):
                p.co=(*start.lerp(end,(i+t)/count),1)
    coll.objects.link(bpy.data.objects.new(name,data))
    data.materials.append(THREAD)

def make_flap(name, coll):
    # Connected L-shaped outer flap: runs across the lid, rolls over, and covers front.
    path=[(-.1,.344,.13),(.094,.344,.13)]
    for i in range(1,13):
        t=math.pi*i/24
        path.append((.094+.014*math.sin(t),.33+.014*math.cos(t),.13))
    for i in range(13):
        t=math.pi*i/24
        path.append((.108,.082-.024*math.sin(t),.106+.024*math.cos(t)))
    verts=[]
    for y,z,half in path: verts.extend([(-half,y,z),(half,y,z)])
    faces=[]
    for i in range(len(path)-1):faces.append((2*i,2*i+1,2*i+3,2*i+2))
    me=bpy.data.meshes.new(name+' · connected flap surface');me.from_pydata(verts,[],faces);me.materials.append(LEATHER);me.update()
    o=bpy.data.objects.new(name,me);coll.objects.link(o)
    solid=o.modifiers.new('Leather thickness · 4 mm','SOLIDIFY');solid.thickness=.004;solid.offset=0
    b=o.modifiers.new('Rounded edge','BEVEL');b.width=.002;b.segments=3
    o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    o['construction']='L path surface, Solidify 4 mm, hinged at rear top edge'
    return o

def strap_segment(name,a,b,width,thick,material,coll):
    a,b=Vector(a),Vector(b); delta=b-a; mid=(a+b)*.5
    o=cube(name,mid,(width,thick,delta.length+.012),material,coll,bevel=min(.004,thick*.32),seg=3)
    o.rotation_mode='QUATERNION';o.rotation_quaternion=delta.to_track_quat('Z','Y');return o

def make_pocket(side):
    # Folded 2 mm leather walls with independent floor and sole caps.
    cx=side*.141
    outer=rounded_rect(.016,.122,.006,n=9)
    inner=rounded_rect(.012,.118,.004,n=9)
    n=len(outer)
    rings=[(outer,.082),(outer,.207),(inner,.207),(inner,.084)]
    vertices=[(cx+x,y,z) for ring,z in rings for x,y in ring]
    faces=[]
    for base in (0,n,2*n):
        for i in range(n):
            a=base+i
            b=base+(i+1)%n
            faces.append((a,b,b+n,a+n))
    faces.extend([tuple(reversed(range(n))),tuple(range(3*n,4*n))])
    mesh=bpy.data.meshes.new('Pocket · continuous wall')
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(f'Open slip pocket · {side:+d}',mesh)
    CORE.objects.link(obj)
    mesh.materials.append(LEATHER)
    mesh.materials.append(LINING)
    for poly in mesh.polygons:
        poly.material_index=int(2*n<=poly.index<3*n or poly.index==3*n+1)
    bevel=obj.modifiers.new('Pressed leather · 0.5 mm','BEVEL')
    bevel.width=.0005
    bevel.segments=3
    obj.modifiers.new('Pocket normals','WEIGHTED_NORMAL')
    rolled=[(cx+x,y,.207) for x,y in rounded_rect(.014,.120,.005,n=9)]
    curve('Turned slip pocket rim',rolled,.00125,LEATHER2,CORE,True)
    seam('Mouth stitching',[(side*.149,-.052,.201),(side*.149,.052,.201)],CORE)


def make_ruler():
    # Keep graduation marks in the ruler mesh, so it can be lifted as one object.
    ruler=cube('Removable ruler · 150 mm scale',(.141,.037,.164),
               (.003,.023,.160),LINING,CORE,.001)
    mesh=ruler.data
    mesh.materials.append(DARK)
    bm=bmesh.new()
    bm.from_mesh(mesh)
    for i in range(151):
        length=.008 if i%10==0 else (.005 if i%5==0 else .003)
        z=.075-.001*i
        face=bm.faces.new([bm.verts.new((.001505,y,h)) for y,h in
            [(-.010,z-.00013),(-.010+length,z-.00013),
             (-.010+length,z+.00013),(-.010,z+.00013)]])
        face.material_index=1
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


# ---------- build editable asset ----------
make_shell()
# Protected lower gusset, front welt, side pockets and grounding feet.
cube('Front welt · base rail',(0,.102,.035),(.250,.010,.020),LEATHER2,CORE,.006)
for side in (-1,1):
    cube(f'Side gusset · {side:+d}',(side*.129,0,.174),(.008,.176,.296),LEATHER2,CORE,.006)
    make_pocket(side)
    # Small brass eyelets on both gussets.
    for z in (.075,.275):
        sphere(f'Gusset rivet · {side:+d} · {z:.3f}',(side*.134,.035,z),(.008,.008,.008),BRASS,CORE,16,8)
make_ruler()
# A slim internal divider and rear sleeve are separate, edit-friendly parts.
cube('Interior divider · canvas',(0,-.010,.174),(.224,.004,.235),LINING,CORE,.003)
cube('Interior sleeve · rear',(0,-.075,.177),(.205,.006,.190),LEATHER2,CORE,.008)
# Carry handle as a smooth leather curve near the rear edge.
curve('Top carry handle · rolled leather',[(-.070,-.045,.338),(-.070,-.060,.385),(-.045,-.073,.405),(0,-.075,.410),(.045,-.073,.405),(.070,-.060,.385),(.070,-.045,.338)],.010,LEATHER,CORE)
for side in (-1,1):
    sx=side*.149
    seam('Pocket saddle stitch',[(sx,-.052,.2),(sx,-.052,.093),(sx,.052,.093),(sx,.052,.2)],CORE)
    cube('D ring keeper',(side*.136,0,.266),(.009,.032,.063),LEATHER,CORE,.004)
    ring=torus('Harness ring',(side*.141,0,.238),.019,.0028,BRASS,CORE)
    ring.rotation_euler.y=math.pi/2
    sphere('Keeper rivet',(side*.141,0,.281),(.005,.009,.009),BRASS,CORE)
    for y in [-.078,.078]:
        curve('Gusset bead',[(side*.133,y,.032),(side*.133,y,.316)],.002,LEATHER,CORE)
        seam('Gusset topstitch',[(side*.133,y*.91,.04),(side*.133,y*.91,.31)],CORE)
    for z in [.055,.298]:
        sphere('Back fastener',(side*.072,-.104,z),(.016,.007,.016),BRASS,CORE)
# Subtle back support pads; they sit against the mannequin in the fitting scene.
for side in (-1,1):
    p=sphere(f'Back pad · {side:+d}',(side*.072,-.103,.176),(.100,.018,.235),PAD,CORE,24,12)
    p['purpose']='independent padded contact surface'
closed_flap=make_flap('Flap · closed state',CLOSED)
for inset in [.003,.01,.015]:
    radius=.024-inset
    pts=[(-.130+inset,.110,.328)]
    for side in [-1,1]:
        for i in range(7):
            t=math.pi*(i if side<0 else 6-i)/12
            pts.append((side*(.106+radius*math.cos(t)),.110,.082-radius*math.sin(t)))
    pts.append((.130-inset,.110,.328))
    if inset==.003:curve('Rolled leather edge',pts,.0021,LEATHER2,CLOSED)
    else:seam('Flap saddle stitch',pts,CLOSED)
cube('Lock base · leather tab',(0,.115,.086),(.064,.010,.092),LEATHER2,CLOSED,.005)
seam('Tongue stitches',[(-.027,.12,.048),(-.027,.12,.126),(.027,.12,.126),(.027,.12,.048)],CLOSED)
cube('Lock base · escutcheon',(0,.122,.087),(.045,.005,.038),BRASS,CLOSED,.002)
cube('Lock base · recess',(0,.125,.087),(.029,.002,.016),DARK,CLOSED,.001)
cube('Twist latch',(0,.129,.087),(.024,.009,.009),BRASS,CLOSED,.004)
for x in [-.016,.016]:
    for z in [.073,.101]:
        sphere('Lock stud',(x,.125,z),(.004,.003,.004),LEATHER2,CLOSED)
    sphere('Tab rivet',(x,.12,.116),(.007,.003,.007),BRASS,CLOSED)
for off in [-.012,0,.012]:
    badge=cube('Three lozenge crest',(off,.111,.277),(.008,.002,.008),BRASS,CLOSED,.0008)
    badge.rotation_euler.y=math.pi/4
hinge=Vector((0,-.100,.340))
turn=Matrix.Rotation(math.radians(102),4,'X')
motion=Matrix.Translation(hinge)@turn@Matrix.Translation(-hinge)
for part in CLOSED.objects:
    copy=part.copy()
    OPEN.objects.link(copy)
    copy.name='Open · '+part.name
    copy.matrix_world=motion@part.matrix_basis
lining=cube('Flap lining · inner panel',(0,.104,.193),(.235,.004,.24),LINING,OPEN,.002)
lining.matrix_world=motion@lining.matrix_basis
# Visible school notebook and folder inside the open cavity.
cube('Notebook · cover',(0,-.048,.218),(.205,.012,.246),BOOK,OPEN,.005)
cube('Notebook · page block',(0,-.036,.218),(.195,.010,.234),PAPER,OPEN,.002)
cube('Folder · pale paper',(0,.025,.248),(.190,.010,.19),PAPER,OPEN,.003)
# Lock keeper remains on front of shell when the flap opens.
cube('Open state · lock keeper',(0,.112,.082),(.036,.012,.012),BRASS,OPEN,.003)

# Minimal scale mannequin proxy: neutral and intentionally not passed off as the project's character.
def mannequin():
    # body proportions: 1.60 m proxy; torso/hair/head are simple solids for silhouette fitting.
    sphere('Proxy · torso',(0,0,.985),(.340,.195,.445),UNIFORM,FIT)
    sphere('Proxy · hips',(0,.005,.735),(.315,.185,.245),UNIFORM,FIT)
    sphere('Proxy · neck',(0,0,1.235),(.105,.105,.115),MANNEQUIN, FIT)
    sphere('Proxy · head',(0,-.004,1.405),(.190,.175,.235),MANNEQUIN,FIT)
    # Low bun and short hair cap keep the head silhouette readable without a face model.
    sphere('Proxy · hair cap',(0,.006,1.475),(.197,.181,.120),HAIR,FIT)
    sphere('Proxy · hair bun',(0,.094,1.397),(.085,.095,.090),HAIR,FIT)
    # Upper arms and forearms use editable rounded segments.
    for side in (-1,1):
        shoulder=(side*.175,0,1.135); elbow=(side*.225,-.005,.955); wrist=(side*.205,-.035,.775)
        for label,a,b,r in [('upper',shoulder,elbow,.060),('fore',elbow,wrist,.047)]:
            v1,v2=Vector(a),Vector(b); d=v2-v1
            o=cube(f'Proxy · arm {side:+d} · {label}',(v1+v2)*.5,(r*1.55,r*1.35,d.length),MANNEQUIN,FIT,.018)
            o.rotation_mode='QUATERNION';o.rotation_quaternion=d.to_track_quat('Z','Y')
        sphere(f'Proxy · hand {side:+d}',wrist,(.075,.055,.090),MANNEQUIN,FIT,20,10)
    # Legs in uniform, tapered-looking with separated lower legs.
    for side in (-1,1):
        sphere(f'Proxy · thigh {side:+d}',(side*.083,0,.505),(.135,.155,.430),UNIFORM,FIT)
        sphere(f'Proxy · lower leg {side:+d}',(side*.083,0,.205),(.105,.125,.330),UNIFORM,FIT)
        cube(f'Proxy · shoe {side:+d}',(side*.083,-.035,.055),(.115,.235,.075),LEATHER2,FIT,.018)
    # Shoulder webbing routes from the pack against the back around each shoulder.
    for side in (-1,1):
        pts=[(side*.105,.105,1.060),(side*.118,.115,1.160),(side*.128,.105,1.285),
             (side*.148,.055,1.345),(side*.155,-.020,1.360),(side*.150,-.090,1.315),
             (side*.122,-.118,1.215)]
        for i,(a,b) in enumerate(zip(pts,pts[1:])):
            strap_segment(f'Shoulder strap {side:+d} · section {i+1}',a,b,.043,.012,LEATHER,FIT)
        # Brass adjuster slide and keeper near the chest.
        cube(f'Strap adjuster {side:+d}',(side*.122,-.130,1.215),(.050,.015,.016),BRASS,FIT,.004)
        cube(f'Strap keeper {side:+d}',(side*.110,-.130,1.185),(.045,.014,.012),LEATHER2,FIT,.004)

mannequin()

# ---------- scenes and cameras ----------
def link_collection(scene,c): scene.collection.children.link(c)
def look_at(o,point): o.rotation_euler=(Vector(point)-o.location).to_track_quat('-Z','Y').to_euler()
def camera(scene,name,loc,target,ortho=1.0,lens=50):
    data=bpy.data.cameras.new(name);o=bpy.data.objects.new(name,data);scene.collection.objects.link(o);o.location=loc;look_at(o,target)
    if ortho:data.type='ORTHO';data.ortho_scale=ortho
    else:data.lens=lens
    return o

def add_stage(scene):
    # Flat studio floor and warm ambient world shared by each presentation state.
    bpy.context.window.scene=scene
    floor=cube('Studio floor',(0,0,-.045),(4,4,.08),FLOOR,scene.collection,.02)
    world=bpy.data.worlds.new(scene.name+' · world') if not scene.world else scene.world
    world.use_nodes=True;world.node_tree.nodes['Background'].inputs['Color'].default_value=(.36,.40,.43,1);world.node_tree.nodes['Background'].inputs['Strength'].default_value=.30;scene.world=world
    for i,(loc,power,size) in enumerate([((1.7,2.6,2.8),480,2.1),((-2.0,1.0,1.6),280,1.6),((.2,-2.0,2.0),180,1.3)]):
        ld=bpy.data.lights.new(scene.name+f' · softbox {i+1}','AREA');lo=bpy.data.objects.new(ld.name,ld);scene.collection.objects.link(lo);lo.location=loc;ld.energy=power*.65;ld.shape='DISK';ld.size=size;look_at(lo,(0,0,.2))
    scene.render.engine='CYCLES';scene.cycles.samples=7;scene.cycles.use_denoising=False
    scene.render.resolution_x=720;scene.render.resolution_y=720;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG';scene.render.film_transparent=False
    scene.view_settings.view_transform='AgX'

def instance(scene,coll,name,loc=(0,0,0),rot=0):
    o=bpy.data.objects.new(name,None);scene.collection.objects.link(o);o.instance_type='COLLECTION';o.instance_collection=coll;o.location=loc;o.rotation_euler.z=rot;return o

# Build clean presentation scenes. Core mesh stays one editable collection; states use different flap collections.
main=bpy.context.scene;main.name='01 · Closed · product views';
link_collection(main,CORE);link_collection(main,CLOSED)
main['product']='Japanese randoseru concept';main['overall_size_m']=[.260,.200,.340];main['wall_thickness_m']=.004
add_stage(main)
main.camera=camera(main,'Camera · front three quarter',(1.25,1.75,.90),(0,0,.195),.57)
main['camera_views']='Front/three-quarter default; side, rear and top details are supplied as render cameras.'
# Create static cameras as camera objects without changing active camera.
cam_side=camera(main,'Camera · side', (1.65,.15,.25),(0,0,.17),.60)
cam_rear=camera(main,'Camera · rear padded side',(.15,-1.8,.25),(0,0,.17),.62)
cam_pocket=camera(main,"Camera · ruler and pocket",(.65,.22,.61),(.141,0,.191),.21)
# Open state shares the core collection and uses only the open flap variant.
open_scene=bpy.data.scenes.new('02 · Open · cavity and contents');link_collection(open_scene,CORE);link_collection(open_scene,OPEN)
open_scene['product_state']='Flap raised to 102 degrees; internal sleeve, divider and contents visible.'
add_stage(open_scene);open_scene.camera=camera(open_scene,'Camera · open cavity',(1.18,1.55,1.05),(0,-.03,.275),.80)
# Fit scene uses a collection instance, leaving product geometry at 1:1 dimensions.
fit_scene=bpy.data.scenes.new('03 · Static fit · proxy mannequin');
instance(fit_scene,CORE,'Randoseru · 1:1 collection instance',(0,.200,1.00))
instance(fit_scene,CLOSED,'Flap and lock · 1:1 collection instance',(0,.200,1.00))
link_collection(fit_scene,FIT);fit_scene['proxy_notice']='Neutral 1.60 m mannequin proxy; original character asset is not present in this workspace.'
add_stage(fit_scene);fit_scene.camera=camera(fit_scene,'Camera · worn rear three-quarter',(1.15,2.45,1.25),(0,0,1.05),2.05)

# Save the whole editable project before rendering. Each render state has its own Scene.
bpy.context.window.scene=main
for sc in [main,open_scene,fit_scene]:
    sc.render.filepath='//renders/'+sc.name[:2]+'-preview.png'
    sc.render.resolution_percentage=100
bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))

# Render named views. Side and rear use the closed scene and its local cameras.
def render(sc,cam,path):
    sc.camera=cam;sc.render.filepath=str(path);bpy.context.window.scene=sc
    bpy.ops.render.render(write_still=True,scene=sc.name)
    print('RENDERED',path)
render(main,main.camera,RENDERS/'01-product-front-34.png')
render(main,cam_pocket,RENDERS/"06-slip-pocket.png")
render(main,cam_side,RENDERS/'02-product-side.png')
render(main,cam_rear,RENDERS/'03-product-back-padding.png')
render(open_scene,open_scene.camera,RENDERS/'04-open-cavity.png')
render(fit_scene,fit_scene.camera,RENDERS/'05-static-fit-proxy.png')
