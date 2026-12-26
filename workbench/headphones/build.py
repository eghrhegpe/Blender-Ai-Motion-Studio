"""NAGI product studio, Blender 4.3."""
from pathlib import Path
import sys
from time import perf_counter

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent/'modeling-knowledge')]
import materials
import mk_lib as mk
import model

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.fps = 24
scene.frame_end = 97
start = perf_counter()
asset = model.build()
scene.frame_set(1)
print(f"Headphones {perf_counter()-start:.3f}s, {len(asset.all_objects)} objects", flush=True)

# Locate the underside of the evaluated band, so the support meets the padding.
hit, pos, _, _, obj, _ = scene.ray_cast(
    bpy.context.evaluated_depsgraph_get(), (0,0,.14), (0,0,1), distance=.13)
assert hit, 'Missing crown at X=Y=0'
print("Crown", obj.name, pos.z, flush=True)
stand = mk.ensure_collection("Oak stand")
oak = materials.wood("Honey oak", axis="Y")
metal = mk.make_material("Brushed champagne", (.72,.43,.19), metallic=.84, roughness=.29)
felt = materials.fabric("Charcoal", (.047,.039,.03))
floor = -.055
height = pos.z - .016
for name, z, radius, length, axis, mat, edge in [
    ("Felt pad", floor+.001, .061, .002, (0,0,1), felt, .0006),
    ("Plinth", floor+.011, .068, .018, (0,0,1), oak, .004),
    ("Inlaid band", floor+.007, .0681, .001, (0,0,1), metal, .0002),
    ("Ferrule", floor+.023, .013, .006, (0,0,1), metal, .001),
    ("Stem", (floor+.026+height)/2, .006, height-floor-.026, (0,0,1), metal, .0005),
    ("Saddle", height, .016, .076, (0,1,0), oak, .003),
    ("End cap", height, .008, .0008, (0,1,0), metal, .00025),
]:
    part = mk.cylinder_between(name, center=(0,-.038 if name=="End cap" else 0,z),
        axis=axis, radius=radius, length=length, collection=stand, material=mat, n=80)
    mk.add_bevel(part, width=edge, segments=4, apply=False)
    part.modifiers.new('Edge normals','WEIGHTED_NORMAL')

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
focus = Vector((0,0,.09))
# A continuous matte sweep keeps the floor shadow without a horizon line.
profile = [(-1, 0), (.11, 0), (.15, .008), (.186, .03), (.208, .06), (.22, .11), (.22, 1)]
mesh = bpy.data.meshes.new('Sweep')
mesh.from_pydata([(x,y,z+floor) for y,z in profile for x in (-1,1)], [],
                 [(i,i+1,i+3,i+2) for i in range(0,len(profile)*2-2,2)])
studio.objects.link(bpy.data.objects.new('Oat paper', mesh))
for poly in mesh.polygons:
    poly.use_smooth = True
paper = bpy.data.materials.new('Oat')
paper.diffuse_color = (.42,.32,.235,1)
mesh.materials.append(paper)
for name, pos, energy, size, color in [
    ('Window',(-.24,-.17,.34),4.6,.24,(1,.86,.66)),
    ('Bounce',(.26,-.25,.14),1.3,.23,(.7,.86,1)),
    ('Rim',(.14,.14,.28),3,.12,(1,.83,.54))]:
    light = bpy.data.lights.new(name, 'AREA')
    light.energy, light.size, light.color = energy, size, color
    aim(name, light, pos)

cam = bpy.data.cameras.new('Portrait')
scene.camera = aim('Portrait', cam, (.56,-.66,.34))
cam.lens = 79
cam.clip_start = .005
scene.render.engine = 'CYCLES'
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.resolution_x = 960
scene.render.resolution_y = 840
scene.render.resolution_percentage = 100
scene.render.filepath = '//headphones.png'
for area in bpy.context.screen.areas:
    if area.type == 'VIEW_3D':
        area.spaces.active.region_3d.view_perspective = 'CAMERA'
        area.spaces.active.overlay.show_overlays = False
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'headphones.blend'))
bpy.ops.render.render(write_still=True)
