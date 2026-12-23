"""Render E6-D2 body + E5-D sock with LBS + smoothed weights (all poses).

Usage:
  blender -b --python workbench/body-gt/e6_sock_lbs_blender.py -- \
      workbench/body-gt/out/e6 e6_sock_lbs_target6.0 e6_sock_lbs60
Reads <out>/<npz_stem>_render_data.npz (b_/s_ keys), writes
<out>/<prefix>_static.png, _knee60.png, _knee90.png, _knee90_close.png, _combo.png.
"""
import os
import sys
import json
import time
import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
out, stem, prefix = args[0], args[1], args[2]
d = np.load(os.path.join(out, stem + "_render_data.npz"))
quads = d["quads"].astype(np.int64)
sq = d["sock_quads"].astype(np.int64)
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

bm = bpy.data.meshes.new("BodyMesh")
bm.from_pydata(d["v_body0"].tolist(), [], quads.tolist())
bm.update()
body = bpy.data.objects.new("Body", bm)
scene.collection.objects.link(body)
sm = bpy.data.meshes.new("SockMesh")
sm.from_pydata(d["sock_v0"].tolist(), [], sq.tolist())
sm.update()
sock = bpy.data.objects.new("Sock", sm)
scene.collection.objects.link(sock)
for ob in (body, sock):
    for p in ob.data.polygons:
        p.use_smooth = True


def mat(name, col, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    return m


bm.materials.append(mat("BodyGrey", (0.62, 0.64, 0.68), 0.65))
sm.materials.append(mat("SockOrange", (0.92, 0.30, 0.04), 0.5))
for ob in (body, sock):
    sub = ob.modifiers.new("Subdivision", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 20
scene.render.resolution_x = 900
scene.render.resolution_y = 700
scene.render.resolution_percentage = 100
scene.world = bpy.data.worlds.new("W")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.09, 0.10, 0.11, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.45


def add_light(name, loc, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector((0.1, 0.0, -0.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


add_light("Key", (1.2, -1.8, 1.2), 140, 2.5, (1.0, 0.96, 0.92))
add_light("Fill", (-1.4, -1.0, 0.3), 55, 2.5, (0.85, 0.92, 1.0))
add_light("Rim", (0.3, 1.6, 0.8), 85, 2.0, (0.95, 0.97, 1.0))
cd = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cd)
scene.collection.objects.link(cam)
scene.camera = cam


def setv(ob, v):
    ob.data.vertices.foreach_set("co", np.asarray(v, dtype=np.float32).ravel())
    ob.data.update()


shots = [
    ("static", "b_static", "s_static", (1.05, -2.05, -0.62), (0.08, -0.05, -0.58), 50),
    ("knee60", "b_knee_60", "s_knee_60", (1.65, -1.25, -0.46), (0.15, -0.20, -0.52), 50),
    ("knee90", "b_knee_90", "s_knee_90", (1.65, -1.25, -0.46), (0.15, -0.20, -0.52), 50),
    ("knee90_close", "b_knee_90", "s_knee_90", (0.95, -0.70, -0.42), (0.20, -0.05, -0.49), 55),
    ("combo", "b_combo_hip30_knee60_ankle20", "s_combo_hip30_knee60_ankle20",
     (1.55, -1.40, -0.46), (0.15, -0.28, -0.50), 50),
]
for name, bk, sk, loc, tgt, lens in shots:
    setv(body, d[bk])
    setv(sock, d[sk])
    cam.location = loc
    cd.lens = lens
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(out, prefix + "_" + name + ".png")
    bpy.ops.render.render(write_still=True)
json.dump({"renders": [prefix + "_" + s[0] + ".png" for s in shots],
           "seconds": round(time.time() - t0, 1)},
          open(os.path.join(out, prefix + "_blender_report.json"), "w"), indent=2)