"""Render neutral clay views of a built course model for form review.

Run with Blender in background mode:

  blender -b --factory-startup --python scripts/form_shots.py -- <out_dir> <model.blend>

The five fixed views (side ortho, front ortho, three-quarter, back three-quarter,
top) are meant to be reviewed together with `expect.form` metrics in the course
JSON: metrics catch skewed/creased geometry, these images catch everything a
metric does not describe.
"""
import bpy
import os
import sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out_dir = os.path.abspath(argv[0])
model_path = os.path.abspath(argv[1])
os.makedirs(out_dir, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=model_path)

scene = bpy.context.scene
try:
    scene.render.engine = 'BLENDER_EEVEE'
except TypeError:  # Blender 4.x Eevee Next
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 900
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass

world = bpy.data.worlds.new("FormWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.16, 0.17, 0.19, 1)
bg.inputs[1].default_value = 0.6

clay = bpy.data.materials.new("Clay")
clay.use_nodes = True
bsdf = clay.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.72, 0.70, 0.67, 1)
bsdf.inputs["Roughness"].default_value = 0.52
for ob in list(scene.objects):
    if ob.type == 'MESH':
        ob.data.materials.clear()
        ob.data.materials.append(clay)
        for p in ob.data.polygons:
            p.use_smooth = True

bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.002))
floor = bpy.context.object
fm = bpy.data.materials.new("FormFloor")
fm.use_nodes = True
fb = fm.node_tree.nodes.get("Principled BSDF")
fb.inputs["Base Color"].default_value = (0.10, 0.105, 0.115, 1)
fb.inputs["Roughness"].default_value = 0.7
floor.data.materials.append(fm)


def area(name, loc, energy, size, target):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy
    data.size = size
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob


area("Key", (3.5, -4.5, 5.0), 900, 4.0, (0.3, 0, 1.0))
area("Fill", (-4.0, -3.0, 2.5), 260, 5.0, (0.3, 0, 1.0))
area("Rim", (1.0, 4.5, 3.5), 420, 3.0, (0.3, 0, 1.1))

cam_data = bpy.data.cameras.new("FormCam")
cam = bpy.data.objects.new("FormCam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

# Focus is derived from the evaluated bounds so the script works for any course model.
deps = bpy.context.evaluated_depsgraph_get()
pts = []
for ob in scene.objects:
    if ob.type != 'MESH' or ob is floor:
        continue
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    pts.extend([ob.matrix_world @ v.co for v in me.vertices])
    ev.to_mesh_clear()
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (lo + hi) / 2
span = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
print("FORM bounds", [round(v, 4) for v in lo], [round(v, 4) for v in hi], flush=True)


def shoot(name, loc, target, ortho=None, lens=72):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if ortho:
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = ortho
    else:
        cam_data.type = 'PERSP'
        cam_data.lens = lens
    scene.render.filepath = os.path.join(out_dir, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("FORM rendered", scene.render.filepath, flush=True)


cx, cy, cz = center.x, center.y, center.z
shoot("side_ortho", (cx, cy - 8.0, cz), (cx, cy, cz), ortho=span * 1.16)
shoot("front_ortho", (cx + 8.0, cy, cz), (cx, cy, cz), ortho=span * 1.16)
shoot("threequarter", (cx + span * 1.25, cy - span * 1.3, cz + span * 0.5), (cx, cy, cz))
shoot("back_threequarter", (cx - span * 1.15, cy - span * 1.25, cz + span * 0.42), (cx, cy, cz))
shoot("top", (cx + span * 0.5, cy - span * 0.55, cz + span * 1.45), (cx, cy, cz))
