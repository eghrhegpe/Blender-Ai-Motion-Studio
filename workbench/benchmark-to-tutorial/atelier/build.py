"""A tabletop armillary study. Blender 4.3, metres, Z up."""
from pathlib import Path
import json
import math
import random
import sys

import bpy
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
WB = HERE.parents[1]
sys.path.insert(0, str(WB/'modeling-knowledge'))
import mk_lib as mk

random.seed(23)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.frame_end=97
scene.render.fps=24
scene.frame_set(1)
events=[]


def record(stage, **data):
    bpy.context.view_layer.update()
    events.append(dict(stage=stage, objects=len(scene.objects), **data))


# Append the desk and its original contents. Its existing controller for the glasses
# lives outside the imported collections, so explicitly link that dependency.
source=WB/'student-study-corner/student-study-corner.blend'
with bpy.data.libraries.load(str(source),link=False) as (src,dst):
    dst.collections=[c for c in src.collections if c[:2] in ('02','03','07')]
assert len(dst.collections)==3
for collection in dst.collections:
    scene.collection.children.link(collection)
for obj in list(scene.objects):
    if obj.parent and obj.parent.name not in scene.objects:
        obj.users_collection[0].objects.link(obj.parent)
    if obj.name.startswith('Chair ·'):
        bpy.data.objects.remove(obj,do_unlink=True)
record('append',source=str(source.relative_to(WB)),collections=[c.name for c in dst.collections])
study=mk.ensure_collection('Observatory')
room=mk.ensure_collection('Joinery')
garden=mk.ensure_collection('Beyond the window')
tau=math.tau
wood=mk.make_material('Cedar',(.165,.058,.037))
ivory=mk.make_material('Cloud',(.98,.80,.48))
brass=mk.make_material('Orrery gold',(.92,.46,.095))
navy=mk.make_material('Prussian blue',(.014,.042,.107))
red=mk.make_material('Vermilion',(.78,.095,.023))
gold=mk.make_material('Ginkgo',(.99,.52,.035))
sky=mk.make_material('Afternoon',(.5,.83,1.0))
blue=mk.make_material('Cold core',(.026,.55,1.0))
silver=mk.make_material('Starlight',(.62,.93,1.0))


def box(name,loc,size,mat,group=room):
    w,d,h=size
    ob=mk.prism_from_profile(name,[(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)],h,group,mat)
    ob.location=loc
    return ob


def rod(name,a,b,r,mat,group=study):
    a,b=Vector(a),Vector(b)
    return mk.cylinder_between(name,(a+b)/2,b-a,r,(b-a).length,group,mat,n=48)


def ball(name,loc,r,mat,group=study):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=r,location=loc)
    ob=bpy.context.object
    ob.name=name
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    group.objects.link(ob)
    ob.data.materials.append(mat)
    for face in ob.data.polygons:
        face.use_smooth=True
    return ob


def ring(name,centre,r,width,mat,rotation):
    bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=width,
        major_segments=96,minor_segments=10,location=centre,rotation=rotation)
    obj=bpy.context.object
    obj.name=name
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    study.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


# Open window on the right, dark wall behind the glowing core.
box('Floor',(0,0,-.05),(5,6,.05),wood)
box('Ink wall',(-.89,.83,0),(2.12,.045,2.6),navy)
box('Apron',(1,.83,0),(1.7,.045,.89),wood)
box('Shelf',(1,.75,.88),(1.7,.25,.025),wood)
for x in (.196,.63,1.23):
    box('Mullion',(x,.81,.875),(.047,.08,1.3),wood)
for z in (.93,1.4,1.86):
    box('Transom',(.91,.81,z),(1.42,.05,.024),wood)
box('Afternoon sky',(0,3.5,-1),(10,.1,6),sky,garden)
box('Garden',(0,1.94,.38),(6,2.2,.05),gold,garden)
for i in range(4):
    x=.08+i*.45
    rod('Trunk',(x,1.65,.36),(x-.11,1.65,1.7),.036,wood,garden)
    for j in range(15):
        q=ball('Autumn canopy',(x+random.uniform(-.4,.4),random.uniform(1.28,1.75),
              random.uniform(1,1.86)),random.uniform(.11,.29),red if i%2 else gold,garden)
        q.scale.z=.66
# A constellation chart. Keep most details behind the lamp, not behind the rings.
box('Scroll',(-.55,.792,.94),(.45,.015,.64),ivory)
box('Map',(-.55,.78,.96),(.42,.012,.60),navy)
for z in (.94,1.58):
    rod('End rod',(-.8,.773,z),(-.3,.773,z),.014,wood)
chart=[(-.69,1.31),(-.61,1.4),(-.56,1.28),(-.49,1.34),(-.417,1.225)]
for (x,z),(u,v) in zip(chart,chart[1:]):
    rod('Line',(x,.767,z),(u,.767,v),.0018,brass)
for x,z in chart:
    ball('Chart star',(x,.767,z),.009,ivory)
for i in range(58):
    ball('Pinpoint',(random.uniform(-.87,.15),.754,random.uniform(.91,1.62)),
         random.uniform(.0008,.0037),ivory)
record('stage',window='positive X',background='navy')

centre=Vector((-.058,.424,1.004))
def on_axis(z):
    return (centre.x,centre.y,z)
for z1,z2,r,m in [(.7625,.777,.085,navy),(.777,.783,.08,brass),
                  (.783,.801,.067,wood),(.801,.85,.025,brass)]:
    rod('Foot',on_axis(z1),on_axis(z2),r,m)
ball('Core',centre,.067,blue)
for a in (-.3,.1,.38):
    ring('Latitude',centre+Vector((0,0,.067*math.sin(a))),.067*math.cos(a),.001,
         silver,(0,0,0))
angles=[(1.57,.0,.22),(1.37,.0,-.75),(.39,0,.35),(-.54,0,-.22)]
for i,angle in enumerate(angles):
    ring('Meridian',centre,.155-i*.015,.005 if i<2 else .003,brass,angle)
for i in range(48):
    a=tau*i/48
    v=Matrix.Rotation(.22,3,'Z') @ Vector((math.cos(a),0,math.sin(a)))
    rod('Graduation',centre+.155*v,centre+(.142 if i%4 else .135)*v,.0016,ivory)
orbit=bpy.data.objects.new('Orbit',None)
study.objects.link(orbit)
axis=bpy.data.objects.new('Tilt',None)
study.objects.link(axis)
axis.location=centre
axis.rotation_euler=angles[2]
orbit.parent=axis
for a,r,m in [(0,.014,red),(2,.009,ivory),(4.2,.017,gold)]:
    planet=ball('Satellite',(0,0,0),r,m)
    planet.parent=orbit
    planet.location=(.125*math.cos(a),.125*math.sin(a),0)
for f,a in [(1,0),(97,tau)]:
    orbit.rotation_euler.z=a
    orbit.keyframe_insert(data_path='rotation_euler',index=2,frame=f)
for key in orbit.animation_data.action.fcurves[0].keyframe_points:
    key.interpolation='LINEAR'
scene.frame_set(1)
record('orrery',centre=list(centre),rings=4,keyframes=[1,97])


# Three bands on world-space normals plus a diffuse component for cast shadows.
def cel(mat):
    color=mat.diffuse_color[:3]
    mat.use_nodes=True
    tree=mat.node_tree
    tree.nodes.clear()
    node=tree.nodes.new
    wire=tree.links.new
    geometry=node('ShaderNodeNewGeometry')
    dot=node('ShaderNodeVectorMath')
    dot.operation='DOT_PRODUCT'
    dot.inputs[1].default_value=Vector((.71,-.12,.69)).normalized()
    ramp=node('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation='CONSTANT'
    ramp.color_ramp.elements[1].position=.65
    ramp.color_ramp.elements.new(.13)
    for e,tint in zip(ramp.color_ramp.elements,[(.33,.39,.70),(.78,.79,.88),(1.24,1.08,.85)]):
        e.color=(*(v*t for v,t in zip(color,tint)),1)
    emit=node('ShaderNodeEmission')
    emit.inputs[1].default_value=2.5 if mat in (blue,silver) else .72
    diffuse=node('ShaderNodeBsdfDiffuse')
    diffuse.inputs[0].default_value=(*color,1)
    mix=node('ShaderNodeMixShader')
    mix.inputs[0].default_value=.28
    out=node('ShaderNodeOutputMaterial')
    wire(geometry.outputs['Normal'],dot.inputs[0])
    wire(dot.outputs['Value'],ramp.inputs[0])
    wire(ramp.outputs[0],emit.inputs[0])
    wire(emit.outputs[0],mix.inputs[1])
    wire(diffuse.outputs[0],mix.inputs[2])
    wire(mix.outputs[0],out.inputs[0])
    for n,x,y in [(geometry,-860,0),(dot,-650,0),(ramp,-430,0),(emit,-110,0),
                  (diffuse,-110,-170),(mix,150,0),(out,370,0)]:
        n.location=(x,y)


for mat in {slot.material for ob in scene.objects for slot in ob.material_slots if slot.material}:
    if 'lens' not in mat.name.lower():
        cel(mat)
for name,kind,loc,energy,color in [('Amber','SUN',(1,-.23,1.5),5,(1,.74,.48)),
        ('Bounce','POINT',(-.055,.33,1),1.5,(.18,.67,1))]:
    data=bpy.data.lights.new(name,kind)
    data.color=color
    data.energy=energy
    light=bpy.data.objects.new(name,data)
    study.objects.link(light)
    light.location=loc
    light.rotation_euler=(-Vector(loc)).to_track_quat('-Z','Y').to_euler()
scene.world=bpy.data.worlds.new('Indigo')
scene.world.color=(.08,.10,.22)


def view(name,pos,target,lens):
    cam=bpy.data.objects.new(name,bpy.data.cameras.new(name))
    study.objects.link(cam)
    cam.location=pos
    cam.data.lens=lens
    cam.data.clip_start=.01
    cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    return cam


wide=view('Study',(.29,-1.45,1.53),(0,.34,1.002),49)
close=view('Globe',(.22,-.24,1.19),centre,46)
scene.camera=wide
scene.render.engine='CYCLES'
scene.cycles.samples=8
scene.cycles.max_bounces=2
scene.cycles.use_denoising=False
scene.render.resolution_x=800
scene.render.resolution_y=500
scene.render.resolution_percentage=100
scene.render.filepath='//study.png'
record('shader and cameras',cameras=[wide.name,close.name],samples=scene.cycles.samples)
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        area.spaces.active.region_3d.view_perspective='CAMERA'
        area.spaces.active.overlay.show_overlays=False
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'atelier.blend'),compress=True)
for cam in (wide,close):
    scene.camera=cam
    scene.render.filepath=str(HERE/(cam.name.lower()+'.png'))
    bpy.ops.render.render(write_still=True)
    record('render',camera=cam.name,image=Path(scene.render.filepath).name)
(HERE/'steps.json').write_text(json.dumps(events,ensure_ascii=False,indent=2)+'\n')
