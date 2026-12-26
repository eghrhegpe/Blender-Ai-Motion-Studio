"""Original cloche study. Run with Blender 4.3 in a fresh background process."""
from pathlib import Path
from math import cos, sin, tau
from mathutils import Vector
import random
import sys
import bpy

out = Path(__file__).resolve().parent
wb = out.parents[1]
sys.path[:0] = [str(wb), str(wb / "modeling-knowledge")]
import materials
import mk_lib as mk

bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.name = "04 · Propagation"
s.render.engine = "CYCLES"
s.cycles.samples = 24
s.cycles.use_denoising = False
s.cycles.transmission_bounces = 10
s.cycles.max_bounces = 12
s.cycles.sample_clamp_indirect = 3
s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 704, 396, 100
s.view_settings.view_transform = 'AgX'
s.view_settings.look = 'AgX - Medium High Contrast'
s.world = bpy.data.worlds.new("Lilac sky")
s.world.color = (.34, .39, .55)
bench = mk.ensure_collection('Propagation bench')
garden = mk.ensure_collection('Garden')
m = mk.make_material
wood = materials.wood('Oiled oak', 'X', dark=(.16,.052,.019), light=(.42,.19,.07))
iron = m('Iron', (.035,.084,.083), .62,.35)
brass = m('Brass', (.8,.45,.12), .94,.23)
earth = m('Soil', (.052,.022,.012), bump_scale=160, bump_strength=.5, bump_distance=.002)
seed = m('Perlite', (.57,.38,.19))
paper = m('Kraft', (.64,.38,.16))
leaves = [m('Sage', (.107,.31,.029)), m('Lime', (.34,.56,.043))]
clay = m('Clay',(.62,.61,.58))
glass = m('Bell glass', (.99,1,.998), roughness=.048)
bsdf = glass.node_tree.nodes.get('Principled BSDF')
bsdf.inputs['Transmission Weight'].default_value = 1
bsdf.inputs['IOR'].default_value = 1.46
random.seed(312)


def box(name, pos, size, mat):
    x,y,z = size
    p = mk.rounded_rect_profile(x,y,min(.004,x/5,y/5))
    obj = mk.prism_from_profile(name,p,z,bench,mat,z0=-z/2)
    obj.location = pos
    mk.add_bevel(obj,.00065,3,apply=False)
    return obj


# One editable ellipsoid mesh per finish keeps hundreds of soil particles light.
sphere_meshes = {}
def oval(name, pos, dims, mat, coll=bench):
    if mat not in sphere_meshes:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12)
        template = bpy.context.object
        sphere_meshes[mat] = template.data
        template.data.materials.append(mat)
        for poly in template.data.polygons:
            poly.use_smooth = True
        bpy.data.objects.remove(template, do_unlink=True)
    obj = bpy.data.objects.new(name, sphere_meshes[mat])
    coll.objects.link(obj)
    obj.location = pos
    obj.scale = tuple(x/2 for x in dims)
    return obj


# Rim to crown. Model a single outside skin, then thicken inward.
profile=[(.090,0),(.090,.004),(.089,.006),(.085,.009),(.083,.024),(.081,.165)]
for i in range(1,25):
    a=i*tau/100
    profile.append((.081*cos(a),.165+.091*sin(a)))
n=128
vertices=[(r*cos(tau*i/n),r*sin(tau*i/n),z) for r,z in profile for i in range(n)]
quads=[(i+j,i+(j+1)%n,i+(j+1)%n+n,i+j+n) for i in range(0,len(vertices)-n,n) for j in range(n)]
bell=mk.mesh_object('Cloche',vertices,quads+[tuple(range(len(vertices)-n,len(vertices)))],bench,glass,True)
wall=bell.modifiers.new('Glass wall','SOLIDIFY')
wall.thickness, wall.offset=.0018,-1
bell.visible_shadow=False
oval('Knob',(0,0,.277),(.042,.042,.046),glass).visible_shadow=False
mk.cylinder_between('Collar',(0,0,.256),(0,0,1),.016,.009,bench,brass,n=64)
box('Plank',(0,0,-.054),(2.1,1.2,.06),wood)
box('Tray',(0,0,-.016),(.6,.39,.016),wood)
for side in (-1,1):
    box('Side',(side*.294,0,.004),(.012,.39,.035),wood)
    box('Lip',(0,side*.189,.004),(.58,.012,.035),wood)
box('Bed',(0,0,-.004),(.575,.365,.008),earth)
for x in (-.192,-.098,.098,.192):
    box('Divider',(x,0,.003),(.004,.366,.008),wood)
for y in (-.103,.103):
    box('Divider',(0,y,.003),(.577,.004,.008),wood)
for i in range(350):
    x,y=random.uniform(-.28,.28),random.uniform(-.18,.18)
    oval('Grit',(x,y,0),(.006,.004,.003),seed if i%5==0 else earth)
for i,(x,y) in enumerate([(0,0),(-.15,.02),(.146,.027),(-.226,-.12),(.14,-.14),(.23,.12)]):
    h=.114 if not i else random.uniform(.042,.075)
    mk.cylinder_between('Stem',(x,y,h/2),(0,0,1),.002,h,bench,leaves[0])
    for j in range(6):
        sign=(-1)**j
        leaf=oval('Leaf',(x+sign*.26*h,y+.009*sin(j*4),h*(.46+j*.128)),
                  (.61*h,.29*h,.048*h),leaves[j//4])
        leaf.rotation_euler=(.32,-sign*(.27+.09*j),.55*cos(j))
for x in (-.38,.38):
    box('Post',(x,.32,.48),(.032,.032,1),iron)
box('Cross bar',(0,.32,.108),(2,.015,.018),iron)
for i in range(38):
    oval('Hedge',(random.uniform(-1,1),random.uniform(.7,1.4),random.uniform(0,.64)),
         (.37,.41,.44),leaves[i%2],garden)
box('Seed envelope',(.223,.05,.083),(.096,.008,.166),paper)
box('Band',(.223,.045,.109),(.091,.002,.015),iron)
for i in range(5):
    a=i*tau/5
    oval('Motif',(.223+.011*cos(a),.045,.137+.011*sin(a)),(.014,.002,.014),brass)


def aim(data,location,target):
    ob=bpy.data.objects.new(data.name,data)
    s.collection.objects.link(ob)
    ob.location=location
    ob.rotation_euler=(Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()
    return ob


cam=aim(bpy.data.cameras.new('Lesson 04'),(.23,-.92,.326),(0,0,.135))
s.camera=cam
cam.data.lens=53
cam.data.dof.use_dof=True
cam.data.dof.focus_distance=(cam.location-Vector((0,0,.115))).length
cam.data.dof.aperture_fstop=7
sun=bpy.data.lights.new('NW sun','SUN')
sun.energy=5
sun.color=(1,.56,.24)
sun.angle=.09
aim(sun,(-1,1,.48),(0,0,0))
strip=bpy.data.lights.new('Window strip','AREA')
strip.shape='RECTANGLE'
strip.size=.095
strip.size_y=.55
strip.energy=6
strip.color=(1,.84,.64)
aim(strip,(-.34,-.23,.35),(0,0,.135))
s.view_layers[0].name='Finish'
white=s.view_layers.new('Clay')
white.material_override=clay
white.use=False
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        area.spaces.active.region_3d.view_perspective='CAMERA'
        area.spaces.active.overlay.show_overlays=False
s.render.filepath='//finish.png'
bpy.ops.wm.save_as_mainfile(filepath=str(out/'cloche.blend'))
for layer in (white,s.view_layers['Finish']):
    for other in s.view_layers:
        other.use=other.name==layer.name
    s.render.filepath=str(out/(layer.name.lower()+'.png'))
    print('RENDER',layer.name,len(s.objects),cam.data.lens,wall.thickness,flush=True)
    bpy.ops.render.render(write_still=True)
