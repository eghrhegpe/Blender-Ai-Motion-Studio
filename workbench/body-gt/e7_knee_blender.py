"""E7 knee deformation lab: original Anny vs E6 stylized, LBS / native DQS /
Corrective Smooth / knee helper bone, all at the same skeleton and FK poses.

Usage:
  blender -b --python workbench/body-gt/e7_knee_blender.py -- workbench/body-gt/out/e7
Reads ../out/e6/e6_blender_data.npz + e6_blender_meta.json.
Writes eval npz, renders e7_<variant>_<deg>.png, and e7_knee_lab.blend.
"""
import json, math, os, sys, time
import bpy
import numpy as np
from mathutils import Matrix, Vector

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
e6dir = os.path.dirname(out.rstrip("/")) + "/e6"
data = np.load(os.path.join(e6dir, "e6_blender_data.npz"))
meta = json.load(open(os.path.join(e6dir, "e6_blender_meta.json"), encoding="utf-8"))
v0 = data["v0"].astype(np.float64)
vb = data["v_best"].astype(np.float64)
quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64)
Q = data["Q"].astype(np.float64)
names = meta["names"]
parents = meta["parents"]
KNEE = names.index("lowerleg01.L")
knee_h = Q[KNEE, :3, 3].copy()
# Anatomical sign: anterior is the direction from ankle to toes; knee flexion moves
# the ankle POSTERIORLY. In this Anny source frame anterior is -Y, so world Rx(+deg).
FT = names.index("foot.L")
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ANTERIOR_SIGN = float(np.sign(TOE_Y - Q[FT, 1, 3]))
FLEX_SIGN = -ANTERIOR_SIGN
assert ANTERIOR_SIGN != 0.0
print("anatomy audit: anterior_sign", ANTERIOR_SIGN, "flex_world_x_sign", FLEX_SIGN, flush=True)
UP = [names.index("upperleg01.L"), names.index("upperleg02.L")]
LO = [i for i, n in enumerate(names) if n.endswith(".L") and (
    n.startswith("lowerleg") or n == "foot.L" or n.startswith("toe"))]
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- armature (Anny bones + knee_helper.L)
arm = bpy.data.armatures.new("Arm")
arm_obj = bpy.data.objects.new("Armature", arm)
scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = arm.edit_bones.new(nm)
    head = Vector(Q[i, :3, 3])
    ydir = Vector(Q[i, :3, 1])
    eb.head = head
    eb.tail = head + (ydir.normalized() if ydir.length > 1e-6 else Vector((0, 1, 0))) * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in arm.edit_bones:
        arm.edit_bones[nm].parent = arm.edit_bones[names[pi]]
hlp = arm.edit_bones.new("knee_helper.L")
hlp.head = Vector(knee_h)
hlp.tail = Vector(knee_h) + Vector((0, 0, 0.06))
hlp.parent = arm.edit_bones["upperleg01.L"]
bpy.ops.object.mode_set(mode="OBJECT")
H_REST = np.array(arm.bones["knee_helper.L"].matrix_local)

# --- materials
def mat(name, col, rough=0.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    return m
mat_grey = mat("Grey", (0.62, 0.64, 0.68), 0.65)

def helper_weights(Win, alpha=0.8):
    wu = Win[:, UP].sum(1); wl = Win[:, LO].sum(1); st = wu + wl
    mfac = np.where(st > 1e-8, 4 * wu * wl / np.maximum(st, 1e-12) ** 2, 0.0)
    mh = np.clip(alpha * mfac, 0, 1)
    Wh = np.column_stack([Win.copy(), np.zeros(len(Win))])
    Wh[:, UP] *= (1 - mh)[:, None]
    Wh[:, LO] *= (1 - mh)[:, None]
    Wh[:, -1] = mh * st
    Wh /= np.maximum(Wh.sum(1, keepdims=True), 1e-12)
    return Wh

def make_obj(name, verts, weights, col_name, preserve=False, cs=False, helper=False):
    col = bpy.data.collections.get(col_name)
    if col is None:
        col = bpy.data.collections.new(col_name); scene.collection.children.link(col)
    me = bpy.data.meshes.new(name + "Mesh")
    me.from_pydata(verts.tolist(), [], quads.tolist()); me.update()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat_grey)
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    wn = names + (["knee_helper.L"] if helper else [])
    for b, nm in enumerate(wn):
        idx = np.where(weights[:, b] > 1e-4)[0]
        if len(idx) == 0: continue
        vg = ob.vertex_groups.new(name=nm)
        for i in idx: vg.add([int(i)], float(weights[i, b]), "REPLACE")
    ob.parent = arm_obj
    ma = ob.modifiers.new("Armature", "ARMATURE"); ma.object = arm_obj
    ma.use_deform_preserve_volume = bool(preserve)
    if cs:
        mc = ob.modifiers.new("CorrectiveSmooth", "CORRECTIVE_SMOOTH")
        mc.factor = 0.5; mc.iterations = 15; mc.scale = 1.0
        mc.rest_source = "ORCO"; mc.smooth_type = "SIMPLE"; mc.use_only_smooth = False
    ms = ob.modifiers.new("Subdivision", "SUBSURF"); ms.levels = 1; ms.render_levels = 1
    return ob

Wh = helper_weights(W, 0.8)
variants = {}
variants["orig_lbs"] = make_obj("Orig_LBS", v0, W, "Orig")
variants["orig_dqs"] = make_obj("Orig_DQS", v0, W, "Orig", preserve=True)
variants["e6_lbs"] = make_obj("E6_LBS", vb, W, "E6")
variants["e6_dqs"] = make_obj("E6_DQS", vb, W, "E6", preserve=True)
variants["e6_cs"] = make_obj("E6_LBS_CS", vb, W, "E6", cs=True)
variants["e6_helper"] = make_obj("E6_Helper", vb, Wh, "E6", helper=True)
for ob in variants.values():
    for col in list(ob.users_collection):
        pass

# --- camera / lights / render
scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 16
scene.cycles.use_denoising = False
scene.render.resolution_x = 760; scene.render.resolution_y = 600; scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
world = bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.09, 0.095, 0.105, 1); bg.inputs[1].default_value = 0.45
def add_light(name, loc, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); scene.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector((0.1, 0.0, -0.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
add_light("Key", (1.2, -1.8, 1.2), 140, 2.5, (1.0, 0.96, 0.92))
add_light("Fill", (-1.4, -1.0, 0.3), 55, 2.5, (0.85, 0.92, 1.0))
add_light("Rim", (0.3, 1.6, 0.8), 85, 2.0, (0.95, 0.97, 1.0))
cam_data = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
cam_data.lens = 52
cam.location = (1.35, -0.45, -0.42)
cam.rotation_euler = (Vector((0.14, 0.02, -0.45)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

def clear_pose():
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0); pb.scale = (1, 1, 1)

def apply_pose(angle):
    clear_pose()
    nm = "lowerleg01.L"
    R = Matrix.Rotation(math.radians(FLEX_SIGN * float(angle)), 3, "X")
    M = arm.bones[nm].matrix_local.to_3x3()
    Rloc = M.inverted() @ R @ M
    pb = arm_obj.pose.bones[nm]; pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Rloc.to_quaternion()
    # helper bone: C_half about knee head in armature space (upperleg stays rest in these probes)
    C = Matrix.Translation(Vector(knee_h)) @ Matrix.Rotation(math.radians(FLEX_SIGN * float(angle) / 2.0), 4, "X") @ Matrix.Translation(-Vector(knee_h))
    ph = arm_obj.pose.bones["knee_helper.L"]
    ph.matrix = C @ arm.bones["knee_helper.L"].matrix_local
    bpy.context.view_layer.update()

def eval_verts(ob, with_sub=False):
    for p in ob.modifiers:
        if p.type == "SUBSURF": p.show_viewport = with_sub
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64); me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(-1, 3)

angles = [0, 30, 60, 90, 120]
evals = {}
for ang in angles:
    apply_pose(ang)
    for vn, ob in variants.items():
        evals[f"{vn}__{ang}"] = eval_verts(ob, with_sub=False).astype(np.float32)
        if ang in (0, 60, 90, 120):
            print("eval", vn, ang, flush=True)
np.savez_compressed(os.path.join(out, "e7_eval.npz"), **evals)

# renders: only active variant visible
def set_visible(active):
    for vn, ob in variants.items():
        vis = (vn == active)
        ob.hide_render = not vis
        ob.hide_viewport = not vis

render_angles = [0, 30, 60, 90, 120]
for vn in variants:
    set_visible(vn)
    for ang in render_angles:
        apply_pose(ang)
        scene.render.filepath = os.path.join(out, f"e7_{vn}_{ang}.png")
        bpy.ops.render.render(write_still=True)
        print("render", vn, ang, flush=True)

# save blend at 90 deg with all objects visible in separate collections
set_visible("e6_helper")
apply_pose(90)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "e7_knee_lab.blend"))
print("saved blend", round(time.time() - t0, 1), flush=True)
