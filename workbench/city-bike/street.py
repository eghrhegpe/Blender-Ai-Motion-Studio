"""Assemble the evening lane on the saved rider take. Blender 4.3."""
import bpy
import random
from math import atan2, cos, sin, pi
from pathlib import Path
from mathutils import Vector, Matrix

here=Path(__file__).resolve().parent
s=bpy.context.scene
s.frame_set(1)
rng=random.Random(82)
root=s.objects['Travel']
s.frame_set(145)
heading=atan2(root.location.y,root.location.x)
rot=Matrix.Rotation(heading,3,'Z')
s.frame_set(1)
for obj in list(s.collection.objects):
    if obj.type=='MESH' and obj.active_material and obj.active_material.name=='Warm white':
        bpy.data.objects.remove(obj,do_unlink=True)
for obj in list(bpy.data.collections['Studio'].objects):
    if obj.type!='CAMERA':
        bpy.data.objects.remove(obj,do_unlink=True)


def collection(name):
    c=bpy.data.collections.new(name)
    s.collection.children.link(c)
    return c


road=collection('01 • Lane')
homes=collection('02 • Houses')
garden=collection('03 • Garden')
details=collection('04 • Utilities')
palette={}
for name,code in dict(asphalt='594f54',paint='ffe7b9',curb='b4a69c',paver='bf9378',
        plaster='f8cd99',peach='df8865',sage='94b2a1',cream='fff0ce',roof='39455a',
        timber='864536',beam='532f30',glass='466277',lit='ffb353',blind='efc58a',
        stone='a99d91',shadow='67505a',iron='354055',pole='80726d',red='ce4230',
        leaf='46766a',lime='9eae55',gold='f2a038',maple='c9552e',rose='ee7e63',
        horizon='998e9c',grate='453f46').items():
    m=bpy.data.materials.new(name)
    m.diffuse_color=tuple((int(code[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1,)
    palette[name]=m

# Share primitive geometry, using per-object material slots.
def shape(name,verts,faces):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.materials.append(palette['cream'])
    return mesh


cube=shape('Block',[(x,y,z) for z in (-.5,.5) for y in (-.5,.5) for x in (-.5,.5)],
    [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)])
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.5)
crown=bpy.context.object.data
crown.materials.append(palette['lime'])
bpy.data.objects.remove(bpy.context.object,do_unlink=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=12,radius=.5,depth=1)
roundbar=bpy.context.object.data
roundbar.materials.append(palette['iron'])
bpy.data.objects.remove(bpy.context.object,do_unlink=True)


def put(group,name,loc,size,color,mesh=cube,tilt=0):
    ob=bpy.data.objects.new(name,mesh)
    group.objects.link(ob)
    ob.location=rot @ Vector(loc)
    ob.scale=size
    ob.rotation_euler=(tilt,0,heading)
    ob.material_slots[0].link='OBJECT'
    ob.material_slots[0].material=palette[color]
    return ob


def bar(group,name,a,b,d,color):
    a,b=Vector(a),Vector(b)
    ob=put(group,name,(a+b)/2,(d,d,(b-a).length),color,roundbar)
    ob.rotation_euler=(rot @ (b-a)).to_track_quat('Z','Y').to_euler()
    return ob


put(road,'Asphalt',(7,0,-.06),(80,60,.12),'asphalt')
for side in (-1,1):
    put(road,'Edge stripe',(7,side*2.48,.002),(60,.09,.003),'paint')
    put(road,'Footway',(7,side*3.72,.047),(60,1.86,.094),'paver')
    for i in range(-12,33):
        put(road,'Kerb',(i,side*2.76,.055),(.993,.18,.11),'curb')
        if i%4==0:
            put(road,'Drain',(i,side*2.608,.004),(.41,.11,.004),'grate')
            for j in range(7):
                put(road,'Slots',(i-.18+j*.06,side*2.608,.008),(.014,.105,.006),'pole')
for j in range(-4,5):
    put(road,'Crosswalk',(7.25,j*.55,.003),(2.24,.305,.004),'paint')
for x,y in [(1.8,1.5),(12.2,-1.95)]:
    put(road,'Manhole',(x,y,.002),(.56,.56,.005),'iron',roundbar)
    put(road,'Cover',(x,y,.005),(.50,.50,.004),'pole',roundbar)

for i in range(-4,8):
    x=i*5.6
    wall=['plaster','sage','cream','peach'][i%4]
    y=5.3+rng.uniform(0,.75)
    put(homes,'Facade',(x,y+2.1,2.96),(5,4.2,5.8),wall)
    put(homes,'Plinth',(x,y-.026,.38),(5.02,.08,.59),'stone')
    for h in (2.95,5.86):
        put(homes,'Eaves',(x,y-.14,h),(5.32,.65,.13),'roof')
        put(homes,'Fascia',(x,y-.44,h-.07),(5.36,.07,.06),'beam')
    for side in (-1,1):
        put(homes,'Tile roof',(x,y+2.1+side*1.26,6.39),(5.45,2.86,.14),'roof',tilt=-side*.42)
        bar(homes,'Downpipe',(x+side*2.41,y-.08,.15),(x+side*2.41,y-.08,5.8),.07,'timber')
    for u,z in [(-1.28,1.61),(-1.28,4.42),(1.15,4.42)]:
        put(homes,'Window frame',(x+u,y-.056,z),(1.85,.09,1.65),'beam')
        for side in (-1,1):
            put(homes,'Pane',(x+u+.44*side,y-.113,z),(.842,.035,1.49),
                rng.choice(['lit','blind','glass','glass']))
        put(homes,'Lintel',(x+u,y-.18,z+.86),(2.02,.37,.09),'roof')
        put(homes,'Mullion',(x+u,y-.145,z+.28),(1.8,.03,.05),'timber')
        if z>3:
            put(homes,'Balcony',(x+u,y-.31,3.5),(2.06,.68,.13),'cream')
            put(homes,'Balcony rail',(x+u,y-.64,4.19),(2.04,.05,.06),'iron')
            for k in range(12):
                put(homes,'Baluster',(x+u-.97+k*.176,y-.64,3.85),(.025,.03,.68),'iron')
    put(homes,'Entry',(x+1.18,y-.085,1.31),(1.35,.14,2.45),'beam')
    for k in range(10):
        put(homes,'Cedar slat',(x+.61+k*.124,y-.171,1.31),(.078,.06,2.28),'timber')
    put(homes,'Door pull',(x+1.62,y-.22,1.18),(.04,.05,.42),'cream')
    for u,w in [(-1.11,3.22),(2.28,.88)]:
        put(homes,'Garden wall',(x+u,4.39,.53),(w,.19,.89),'stone')
        put(homes,'Cap',(x+u,4.39,1),(w+.04,.25,.08),'roof')
        for z in (.31,.54,.77):
            put(homes,'Course',(x+u,4.29,z),(w,.008,.012),'pole')
        for j in range(int(w/.45)):
            put(garden,'Clipped hedge',(x+u-w/2+.24+j*.45,4.73,1.14),
                (.84,.79,rng.uniform(.75,1.19)),rng.choice(['leaf','lime']),crown)
    put(homes,'Postbox',(x+.24,4.245,.775),(.37,.13,.34),'red')
    put(homes,'Mail slot',(x+.24,4.175,.84),(.26,.02,.047),'beam')

for i,x in enumerate((-8,-3.25,1.55,5.04,9.2,13.32,18.8,24)):
    y=3.88
    bar(garden,'Trunk',(x,y,.08),(x+.09,y,2.68),.156,'beam')
    for k in range(9):
        a=k*2.4
        tip=(x+.83*cos(a),y+.48*sin(a),2.31+k*.163)
        bar(garden,'Bough',(x,y,1.34+k*.104),tip,.066,'timber')
        leaf=rng.choice([('maple','gold','rose'),('leaf','lime','lime')][i%2])
        put(garden,'Foliage',tip,(1.48,1.32,1.25),leaf,crown,a)
    for k in range(28):
        put(garden,'Fallen leaf',(x+rng.uniform(-1.8,1.8),rng.uniform(1.85,3.9),.115),
            (.081,.044,.012),rng.choice(['gold','maple']),crown)
for ob in garden.objects:
    if ob.name.startswith('Fallen leaf'):
        ob.location.z=.008 if (rot.transposed() @ ob.location).y<2.67 else .101

for x in (-9,-1,7,15,23):
    y=3.18
    bar(details,'Utility pole',(x,y,.08),(x,y,7),.155,'pole')
    for z in (.46,.68,.9,1.12):
        bar(details,'Caution stripe',(x,y,z),(x,y,z+.11),.16,'gold')
    for z in (5.45,6.68):
        put(details,'Crossarm',(x,y,z),(.09,1.5,.12),'iron')
        for j in (-1,1):
            bar(details,'Insulator',(x,y+j*.54,z),(x,y+j*.54,z+.23),.096,'cream')
            for k in range(10):
                def wire(t):
                    return (x+8*t,y+j*.54,z+.23-1.62*t*(1-t))
                bar(details,'Wire',wire(k/10),wire((k+1)/10),.023,'iron')
    bar(details,'Lamp arm',(x,y,3.27),(x,2.42,3.61),.054,'iron')
    put(details,'Lantern',(x,2.35,3.59),(.26,.56,.128),'roof')
    put(details,'Diffuser',(x,2.35,3.52),(.224,.5,.04),'lit')

# Daylight for Cycles, directional studio light and shadows for the fast preview.
sun=bpy.data.lights.new('Sunset','SUN')
sun.energy=4
sun.color=(1,.61,.32)
sun.angle=.12
light=bpy.data.objects.new('Sunset',sun)
details.objects.link(light)
light.rotation_euler=(rot @ Vector((1,1,-.72))).to_track_quat('-Z','Y').to_euler()
s.world.color=(.5,.43,.54)
cam=s.camera
cam.animation_data_clear()
cam.data.lens=40
for f in range(1,146):
    s.frame_set(f)
    pos=root.location.copy()
    phase=(f-1)/144
    cam.location=pos+rot @ Vector((1.85-3.4*phase,-4.78,1.25+.52*sin(pi*phase)))
    target=pos+rot @ Vector((.13,0,.92))
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    for key in ('location','rotation_euler'):
        cam.keyframe_insert(data_path=key,frame=f)
s.frame_set(1)
s.render.engine='BLENDER_WORKBENCH'
sh=s.display.shading
sh.light='STUDIO'
sh.studio_light='paint.sl'
sh.color_type='MATERIAL'
sh.show_shadows=True
sh.shadow_intensity=.32
s.view_settings.exposure=.55
s.display.light_direction=rot @ Vector((.82,.39,-.46)).normalized()
s.display.render_aa='FXAA'
s.render.resolution_x=960
s.render.resolution_y=540
s.render.resolution_percentage=100
s.render.filepath='//street.png'
bpy.ops.wm.save_as_mainfile(filepath=str(here/'street.blend'))
