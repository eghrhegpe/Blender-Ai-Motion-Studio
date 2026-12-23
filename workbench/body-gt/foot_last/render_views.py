"""Render four review views of a saved foot-last assembly blend.

Usage:
  blender -b --python render_views.py -- <blend> <out_dir>

The saved blend is an engine-external experiment artifact.  This script only
changes the camera/lighting/render settings and writes PNGs under build/.
"""
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
blend_path = Path(argv[0]).resolve()
out_dir = Path(argv[1]).resolve()
out_dir.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=str(blend_path))
scene = bpy.context.scene
try:
    scene.render.engine = "BLENDER_EEVEE"
except TypeError:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 1000
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

world = bpy.data.worlds.new("FootLastWorld")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.12, 0.13, 0.15, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.65

# Review images focus on the final boot/sole.  The anatomical/sock/last
# objects remain in the saved blend and can be unhidden for stage review.
for ob in scene.objects:
    if ob.type == "MESH" and any(token in ob.name for token in ("Anny_", "Sock_", "Last_")):
        ob.hide_render = True
        ob.hide_viewport = True

bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, -0.004))
floor = bpy.context.object
floor.name = "ReviewFloor"
floor_mat = bpy.data.materials.new("ReviewFloorMat")
floor_mat.diffuse_color = (0.08, 0.085, 0.095, 1)
floor_mat.use_nodes = True
floor.data.materials.append(floor_mat)


def area(name, location, energy, size, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.size = size
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = location
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


area("Key", (0.45, -0.55, 0.75), 70, 0.55, (0, 0.06, 0.10))
area("Fill", (-0.45, -0.20, 0.38), 28, 0.50, (0, 0.06, 0.10))
area("Rim", (0.10, 0.55, 0.55), 45, 0.40, (0, 0.08, 0.12))
scene.view_settings.exposure = -0.7

camera_data = bpy.data.cameras.new("FootLastCamera")
camera = bpy.data.objects.new("FootLastCamera", camera_data)
scene.collection.objects.link(camera)
scene.camera = camera

deps = bpy.context.evaluated_depsgraph_get()
points = []
for ob in scene.objects:
    if ob.type != "MESH" or ob == floor or ob.hide_render:
        continue
    evaluated = ob.evaluated_get(deps)
    mesh = evaluated.to_mesh()
    points.extend(ob.matrix_world @ v.co for v in mesh.vertices)
    evaluated.to_mesh_clear()

lo = Vector(tuple(min(p[i] for p in points) for i in range(3)))
hi = Vector(tuple(max(p[i] for p in points) for i in range(3)))
center = (lo + hi) * 0.5
span = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
target = Vector((center.x, center.y, max(0.05, center.z)))
camera_data.type = "ORTHO"
camera_data.ortho_scale = span * 1.28


def shoot(name, location):
    camera.location = Vector(location)
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    path = out_dir / f"{name}.png"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print("FOOT_LAST_VIEW", path, flush=True)


cx, cy, cz = target
shoot("01_side_outer", (cx + 0.75, cy - 0.02, cz + 0.05))
shoot("02_front_toe", (cx + 0.02, cy - 0.78, cz + 0.10))
shoot("03_three_quarter", (cx + 0.52, cy - 0.58, cz + 0.38))
shoot("04_back_heel", (cx - 0.10, cy + 0.72, cz + 0.16))
print("FOOT_LAST_VIEWS_DONE", out_dir)
