"""KAZE • Blender 4.3 product and rolling study, metres, +X travel."""
from pathlib import Path
from math import pi, tau, sin, cos, atan2, acos, hypot
from time import perf_counter
import sys
import bpy
from mathutils import Vector

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent/'modeling-knowledge')]
import mk_lib as mk
import chassis, wheels, basket

bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.frame_end = 193
s.render.fps = 24
s.unit_settings.system = 'METRIC'
start = perf_counter()
bike = mk.ensure_collection('KAZE')
mat = {name: mk.make_material('Kaze '+name, color, metal, rough, coat) for name,color,metal,rough,coat in [
    ('pine', (.023,.18,.146), .35,.26,.42),
    ('cream', (.89,.76,.52), .06,.38,.2),
    ('brass', (.77,.426,.13), .84,.28,.1),
    ('steel', (.55,.61,.63), .86,.26,.12),
    ('leather', (.29,.079,.029), .02,.44,.14),
    ('rubber', (.018,.022,.026), .02,.62,0),
    ('red', (.84,.045,.015), .21,.24,.4)]}
rear, front = wheels.build(mk.ensure_collection('Wheelsets',bike),mat)
moving, cable, lower, upper = chassis.build(mk.ensure_collection('Chassis',bike),mat)
carrier=mk.ensure_collection('Market basket',bike)
basket.build(carrier,mat)
moving.update(carrier.objects)
moving.add(front)
drive = mk.ensure_collection('Belt and cranks',bike)
trim = mk.ensure_collection('Guards and lamps',bike)


def pivot(name, pos, parent=None):
    ob = bpy.data.objects.new(name,None)
    drive.objects.link(ob)
    ob.empty_display_size=.045
    ob.location=pos
    ob.parent=parent
    return ob


def rod(name, a, b, radius, finish, parent=None, coll=drive):
    a,b=Vector(a),Vector(b)
    ob=mk.cylinder_between(name,(a+b)/2,b-a,radius,(b-a).length,coll,mat[finish],
                           n=80 if radius>.025 else 24)
    mk.add_bevel(ob,min(.001,radius*.18),3,apply=False)
    ob.parent=parent
    return ob


def rail(name, path, radius, finish, coll, closed=False):
    data=bpy.data.curves.new(name,'CURVE')
    data.dimensions='3D'
    data.bevel_depth=radius
    data.bevel_resolution=3
    spline=data.splines.new('POLY')
    spline.points.add(len(path)-1)
    for pt,v in zip(spline.points,path):
        pt.co=(*v,1)
    spline.use_cyclic_u=closed
    obj=bpy.data.objects.new(name,data)
    coll.objects.link(obj)
    data.materials.append(mat[finish])
    return obj


# The belt pitch line follows both external tangents. Each pulley has
# two rims and a contrasting face so its rotation is visible.
crank=pivot('Crank spindle',(-.095,0,.285))
rod('Spindle',(0,-.094,0),(0,.094,0),.014,'steel',crank)
for parent,r in [(rear,.045),(crank,.09)]:
    rod('Pulley',(0,-.08,0),(0,-.066,0),r-.002,'pine',parent)
    rod('Trim',(0,-.082,0),(0,-.08,0),r-.006,'brass',parent)
    rod('Face',(0,-.084,0),(0,-.082,0),r-.01,'pine',parent)
    for i in range(5):
        a=tau*i/5
        x,z=.67*r*cos(a),.67*r*sin(a)
        rod('Fastener',(x,-.086,z),(x,-.084,z),.004,'steel',parent)
angle=atan2(-.05,.445)
half=acos(-.045/hypot(.445,.05))
path=[]
for x,z,r,a,b in [(-.095,.285,.09,-half,half),(-.54,.335,.045,half,tau-half)]:
    for i in range(81):
        t=angle+a+(b-a)*i/80
        path.append((x+r*cos(t),-.073,z+r*sin(t)))
for j in range(-2,3):
    rail('Belt rib',[(x,y+j*.00225,z) for x,y,z in path],.002,'rubber',drive,True)

pedals=[]
for sign in (-1,1):
    y=.095*sign
    rod('Crank',(0,y,0),(.162*sign,y,0),.011,'steel',crank)
    rod('Bearing',(.162*sign,y,0),(.162*sign,.165*sign,0),.006,'brass',crank)
    pedal=pivot('Pedal '+str(sign),(.162*sign,.15*sign,0),crank)
    pedals.append(pedal)
    for x in (-.027,.027):
        rod('Tread',(x,-.044,0),(x,.044,0),.009,'rubber',pedal)
    for edge in (-.04,.04):
        rod('Bridge',(-.028,edge,0),(.028,edge,0),.007,'steel',pedal)
    rod('Reflector',(-.021,.045*sign,0),(.021,.045*sign,0),.004,'brass',pedal)

for x,begin,end in [(-.54,.79,3.27),(.54,.39,2.55)]:
    before=set(trim.objects)
    # Curved channel across each mudguard.
    verts=[]
    faces=[]
    for i in range(81):
        a=begin+(end-begin)*i/80
        for j in range(13):
            t=j*pi/12
            r=.348+.012*sin(t)
            verts.append((x+r*cos(a),.026*cos(t),.335+r*sin(a)))
            k=i*13+j
            if i and j:
                faces.append((k-14,k-1,k,k-13))
    guard=mk.mesh_object("Mudguard",verts,faces,trim,mat["pine"])
    for p in guard.data.polygons:
        p.use_smooth=True
    guard.modifiers.new("Rolled sheet","SOLIDIFY").thickness=.0015
    for j in (0,12):
        rail("Piping",verts[j::13],.0016,'brass',trim)
        y=-.04 if j else .04
        rod('Stay',(x,y,.335),verts[(72 if x<0 else 9)*13+j],.0025,'steel',coll=trim)
    if x>0:
        moving.update(set(trim.objects)-before)
before=set(trim.objects)
rod('Lamp stem',(.6905,0,.738),(.72,0,.696),.006,'steel',coll=trim)
rod('Lamp shell',(.696,0,.692),(.763,0,.692),.035,'pine',coll=trim)
rod('Lamp bezel',(.763,0,.692),(.772,0,.692),.036,'brass',coll=trim)
rod('Lens',(.772,0,.692),(.778,0,.692),.031,'cream',coll=trim)
moving.update(set(trim.objects)-before)
rod('Tail reflector',(-.903,0,.367),(-.894,0,.367),.019,'red',coll=trim)

root=pivot('Travel', (0,0,0))
# Pitch about the rear axle as the inclined steering axis changes front tyre height.
pitch=pivot('Ground correction',rear.location,root)
axis=pivot('Headset axis',lower-rear.location,pitch)
axis.rotation_mode='QUATERNION'
axis.rotation_quaternion=(upper-lower).to_track_quat('Z','Y')
steer=pivot('Steering',(0,0,0),axis)
steer.lock_location=steer.lock_scale=(True,True,True)
steer.lock_rotation=(True,True,False)
stop=steer.constraints.new('LIMIT_ROTATION')
stop.owner_space='LOCAL'
stop.use_limit_z=True
stop.min_z,stop.max_z=-pi/6,pi/6
bpy.context.view_layer.update()
for obj in list(bike.all_objects):
    if obj!=root and obj.parent is None:
        obj.parent=steer if obj in moving else pitch
        obj.matrix_parent_inverse=obj.parent.matrix_world.inverted()
# Follow the lever with the first three knots and leave the rear brake anchor fixed.
hook=cable.modifiers.new('Lever end','HOOK')
hook.object=steer
hook.matrix_inverse=steer.matrix_world.inverted()
hook.vertex_indices_set(list(range(9)))
root['steering_deg']=0.0
root.id_properties_ui('steering_deg').update(min=-30.,max=30.)
for frame,angle in [(97,0),(121,30),(169,-30),(193,0)]:
    root['steering_deg']=float(angle)
    root.keyframe_insert(data_path='["steering_deg"]',frame=frame)
# Approximate crown height loss minus fork offset drop over a 1.08 m wheelbase.
for obj,index,expr in [(steer,2,'radians(turn)'),
        (pitch,1,'(0.0153*sin(radians(turn))**2 - 0.0059*(1-cos(radians(turn))))/1.08')]:
    driver=obj.driver_add('rotation_euler',index).driver
    v=driver.variables.new()
    v.name='turn'
    v.type='SINGLE_PROP'
    v.targets[0].id=root
    v.targets[0].data_path='["steering_deg"]'
    driver.expression=expr
for frame,distance in [(1,0),(97,2*tau*.335)]:
    root.location.x=distance
    root.keyframe_insert(data_path='location',index=0,frame=frame)
for key in root.animation_data.action.fcurves.find('location',index=0).keyframe_points:
    key.interpolation='LINEAR'
for ob,ratio in [(rear,1),(front,1),(crank,.5),*((p,-.5) for p in pedals)]:
    driver=ob.driver_add('rotation_euler',1).driver
    var=driver.variables.new()
    var.name='travel'
    var.type='SINGLE_PROP'
    var.targets[0].id=root
    var.targets[0].data_path='location[0]'
    driver.expression=f'travel * {ratio} / 0.335'
s.frame_set(1)
print('BIKE',len(bike.all_objects),perf_counter()-start,flush=True)

studio=mk.ensure_collection('Studio')
s.world=bpy.data.worlds.new('Daylight')
s.world.color=(.44,.51,.61)
paper=mk.make_material('Apricot',(.55,.43,.31))
mk.mesh_object('Floor',[(-50,-50,0),(50,-50,0),(50,50,0),(-50,50,0)],[(0,1,2,3)],studio,paper)
def aim(data,pos,focus=(0,0,.54)):
    ob=bpy.data.objects.new(data.name,data)
    studio.objects.link(ob)
    ob.parent=root
    ob.location=pos
    ob.rotation_euler=(Vector(focus)-ob.location).to_track_quat('-Z','Y').to_euler()
    return ob

for name,pos,power,size,col in [
    ('Window',(-1,-2,3),155,2,(1,.86,.68)),
    ('Fill',(2,-1,1.6),85,1.8,(.78,.89,1)),
    ('Edge',(.5,1.7,2.6),170,1.3,(1,.8,.54))]:
    data=bpy.data.lights.new(name,'AREA')
    data.energy,data.size,data.color=power,size,col
    aim(data,pos)
camera=aim(bpy.data.cameras.new('Kaze'),(1.68,-4.7,1.75))
camera.data.lens=89
s.camera=camera
s.render.engine='CYCLES'
s.cycles.samples=32
s.cycles.use_denoising=False
s.render.resolution_x=1200
s.render.resolution_y=810
s.render.resolution_percentage=100
s.render.filepath='//kaze.png'
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        area.spaces.active.region_3d.view_perspective='CAMERA'
        area.spaces.active.overlay.show_overlays=False
bpy.ops.wm.save_as_mainfile(filepath=str(here/'kaze.blend'))
if '--no-render' not in sys.argv:
    bpy.ops.render.render(write_still=True)
