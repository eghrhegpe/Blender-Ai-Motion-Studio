"""Blender 原生验证：读取 e6_fullbody_stylized.py 导出的网格/权重/骨架，在 Blender 中
创建 Armature + 顶点组 + Armature modifier(LBS) + Subdivision modifier，摆 knee90 / combo，
导出 evaluated 顶点与 Python LBS 对比，并渲染原生蒙皮+细分图（极值四边面标红）。

用法（由主脚本调用）：
  blender -b --python workbench/body-gt/e6_blender_native.py -- workbench/body-gt/out/e6
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

out = sys.argv[sys.argv.index("--") + 1]
data = np.load(os.path.join(out, "e6_blender_data.npz"))
meta = json.load(open(os.path.join(out, "e6_blender_meta.json"), encoding="utf-8"))
v0 = data["v0"].astype(np.float64)
v_best = data["v_best"].astype(np.float64)
quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64)
Q = data["Q"].astype(np.float64)
py_knee = data["py_knee"].astype(np.float64)
py_combo = data["py_combo"].astype(np.float64)
names = meta["names"]
parents = meta["parents"]
extreme = set(meta["extreme_indices"])
t0 = time.time()

# --- clean scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- mesh (rest = E6 best stylized full body)
mesh = bpy.data.meshes.new("BodyMesh")
mesh.from_pydata(v_best.tolist(), [], quads.tolist())
mesh.update()
body = bpy.data.objects.new("Body", mesh)
scene.collection.objects.link(body)
for p in mesh.polygons:
    p.use_smooth = True

mat_grey = bpy.data.materials.new("Grey"); mat_grey.use_nodes = True
mat_grey.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.64, 0.68, 1)
mat_grey.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.65
mat_red = bpy.data.materials.new("ExtremeRed"); mat_red.use_nodes = True
mat_red.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.85, 0.04, 0.03, 1)
mat_red.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.5
mesh.materials.append(mat_grey); mesh.materials.append(mat_red)
for i, p in enumerate(mesh.polygons):
    p.material_index = 1 if i in extreme else 0

# vertex groups from dense weights
B = W.shape[1]
for b in range(B):
    idx = np.where(W[:, b] > 1e-4)[0]
    if len(idx) == 0:
        continue
    vg = body.vertex_groups.new(name=names[b])
    for i in idx:
        vg.add([int(i)], float(W[i, b]), "REPLACE")

# armature from Anny Q bone matrices (Y = bone direction)
arm = bpy.data.armatures.new("Arm")
arm_obj = bpy.data.objects.new("Armature", arm)
scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = arm.edit_bones.new(nm)
    head = Vector(Q[i, :3, 3])
    ydir = Vector(Q[i, :3, 1])
    if ydir.length < 1e-6:
        ydir = Vector((0, 1, 0))
    eb.head = head
    eb.tail = head + ydir.normalized() * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in arm.edit_bones:
        arm.edit_bones[nm].parent = arm.edit_bones[names[pi]]
bpy.ops.object.mode_set(mode="OBJECT")

body.parent = arm_obj
mod_arm = body.modifiers.new("Armature", "ARMATURE")
mod_arm.object = arm_obj
mod_sub = body.modifiers.new("Subdivision", "SUBSURF")
mod_sub.levels = 1
mod_sub.render_levels = 1

# --- pose helpers
def clear_pose():
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)

def apply_moves(moves):
    clear_pose()
    for nm, axis, deg in moves:
        R = Matrix.Rotation(math.radians(deg), 3, axis.upper())
        M = arm.bones[nm].matrix_local.to_3x3()
        Rloc = M.inverted() @ R @ M
        pb = arm_obj.pose.bones[nm]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Rloc.to_quaternion()
    bpy.context.view_layer.update()

def eval_verts(with_sub=False):
    mod_sub.show_viewport = with_sub
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(-1, 3)

# --- numeric native LBS check
apply_moves(meta["moves_knee"])
eval_knee = eval_verts(False)
apply_moves(meta["moves_combo"])
eval_combo = eval_verts(False)
diff_knee = float(np.linalg.norm(eval_knee - py_knee, axis=1).max() * 1000.0) if len(eval_knee) == len(py_knee) else None
diff_combo = float(np.linalg.norm(eval_combo - py_combo, axis=1).max() * 1000.0) if len(eval_combo) == len(py_combo) else None
print("native LBS diff knee/combo mm:", diff_knee, diff_combo)

# --- render setup
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 20
scene.cycles.use_denoising = False
scene.render.resolution_x = 900
scene.render.resolution_y = 700
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
world = bpy.data.worlds.new("World"); scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.09, 0.095, 0.105, 1)
bg.inputs[1].default_value = 0.45

def add_light(name, loc, energy, size=2.0, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); scene.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector((0.1, 0.0, -0.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo
add_light("Key", (1.2, -1.8, 1.2), 140, 2.5, (1.0, 0.96, 0.92))
add_light("Fill", (-1.4, -1.0, 0.3), 55, 2.5, (0.85, 0.92, 1.0))
add_light("Rim", (0.3, 1.6, 0.8), 85, 2.0, (0.95, 0.97, 1.0))

cam_data = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam_data.lens = 55

def render(name, loc, target, lens=55, sub=True):
    cam_data.lens = lens
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    mod_sub.show_viewport = sub
    scene.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)

# 1) full body rest, smooth-ish with subdiv, extreme quads red
apply_moves([])
render("e6_native_fullbody", (0.0, -3.3, 0.05), (0.0, 0.0, 0.0), lens=50, sub=True)
# 2) foot rest close-up extreme (whole foot) + toe extreme closeup
render("e6_native_foot_extreme", (0.62, -0.55, -0.62), (0.17, -0.07, -0.83), lens=50, sub=True)
render("e6_native_toe_extreme", (0.34, -0.42, -0.74), (0.20, -0.15, -0.848), lens=75, sub=True)
# 3) foot rest close-up without red (diagnostic)
for p in mesh.polygons: p.material_index = 0
render("e6_native_foot_plain", (0.62, -0.55, -0.62), (0.17, -0.07, -0.83), lens=50, sub=True)
# 4) knee90 full-leg side view: red extreme quads + subdiv
for i, p in enumerate(mesh.polygons): p.material_index = 1 if i in extreme else 0
apply_moves(meta["moves_knee"])
render("e6_native_knee90_extreme", (1.65, -1.25, -0.46), (0.15, -0.20, -0.52), lens=50, sub=True)
# 5) knee90 plain (no red), subdiv
for p in mesh.polygons: p.material_index = 0
render("e6_native_knee90_plain", (1.65, -1.25, -0.46), (0.15, -0.20, -0.52), lens=50, sub=True)
# 6) combo
apply_moves(meta["moves_combo"])
render("e6_native_combo_plain", (1.55, -1.40, -0.46), (0.15, -0.28, -0.50), lens=50, sub=True)

# check subdivided mesh vertex/poly counts for report
apply_moves(meta["moves_knee"])
mod_sub.show_viewport = True
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
ev = body.evaluated_get(dg); me = ev.to_mesh()
sub_counts = {"verts": len(me.vertices), "polys": len(me.polygons)}
ev.to_mesh_clear()

rep = {
    "engine": "CYCLES_CPU", "subdivision_level": 1, "native_lbs": True,
    "py_vs_blender_knee_max_mm": round(diff_knee, 4) if diff_knee is not None else None,
    "py_vs_blender_combo_max_mm": round(diff_combo, 4) if diff_combo is not None else None,
    "subdivided_counts": sub_counts,
    "renders": ["e6_native_fullbody.png", "e6_native_foot_extreme.png", "e6_native_toe_extreme.png", "e6_native_foot_plain.png",
                "e6_native_knee90_extreme.png", "e6_native_knee90_plain.png", "e6_native_combo_plain.png"],
    "seconds": round(time.time() - t0, 1),
}
json.dump(rep, open(os.path.join(out, "e6_blender_report.json"), "w"), indent=2)
print(json.dumps(rep, indent=1))