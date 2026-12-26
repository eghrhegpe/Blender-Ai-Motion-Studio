"""Build the editable clock and a separate studio in Blender 4.3."""
from pathlib import Path
import sys
from time import perf_counter

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import model

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.frame_end = 241
scene.render.fps = 24
start = perf_counter()
asset = model.build()
scene.frame_set(1)
print(f"Clock build {perf_counter()-start:.3f}s, {len(asset.all_objects)} objects", flush=True)

studio = bpy.data.collections.new("Studio")
scene.collection.children.link(studio)
world = bpy.data.worlds.new("Soft sky")
world.color = (.32, .36, .43)
scene.world = world


def aim(name, data, position):
    obj = bpy.data.objects.new(name, data)
    studio.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (focus - obj.location).to_track_quat('-Z', 'Y').to_euler()
    return obj


deps = bpy.context.evaluated_depsgraph_get()
points = [e.matrix_world @ Vector(v) for obj in asset.all_objects if obj.type != 'EMPTY'
          for e in (obj.evaluated_get(deps),) for v in e.bound_box]
lo, hi = (Vector([fn(p[i] for p in points) for i in range(3)]) for fn in (min, max))
print('Bounds (mm)', lo*1000, hi*1000)
focus = (hi+lo)/2
# A continuous matte sweep keeps the floor shadow without a horizon line.
profile = [(-1, 0), (.11, 0), (.15, .008), (.186, .03), (.208, .06), (.22, .11), (.22, 1)]
mesh = bpy.data.meshes.new('Sweep')
mesh.from_pydata([(x,y,z) for y,z in profile for x in (-1,1)], [],
                 [(i,i+1,i+3,i+2) for i in range(0,len(profile)*2-2,2)])
studio.objects.link(bpy.data.objects.new('Oat paper', mesh))
for poly in mesh.polygons:
    poly.use_smooth = True
paper = bpy.data.materials.new('Oat')
paper.diffuse_color = (.42,.32,.235,1)
mesh.materials.append(paper)
for name, pos, energy, size, color in [
    ('Window',(-.24,-.17,.34),3.6,.18,(1,.86,.66)),
    ('Bounce',(.26,-.25,.14),1.3,.23,(.7,.86,1)),
    ('Rim',(.14,.14,.28),3,.12,(1,.83,.54))]:
    light = bpy.data.lights.new(name, 'AREA')
    light.energy, light.size, light.color = energy, size, color
    aim(name, light, pos)

cam = bpy.data.cameras.new('Portrait')
scene.camera = aim('Portrait', cam, (.195,-.45,.175))
cam.lens = 79
cam.clip_start = .005
scene.render.engine = 'CYCLES'
scene.cycles.samples = 36
scene.cycles.use_denoising = False
scene.render.resolution_x = 960
scene.render.resolution_y = 840
scene.render.resolution_percentage = 100
scene.render.filepath = '//desk-clock.png'
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        area.spaces.active.region_3d.view_perspective = 'CAMERA'
        area.spaces.active.overlay.show_overlays = False
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'desk-clock.blend'))
bpy.ops.render.render(write_still=True)
