"""E8 target-shape study: use Blender-native Corrective Smooth restricted to an
anterior/outer knee vertex group to sculpt a 120-deg corrective target without
collapsing the popliteal crease. Saves rest-space deltas (inverse LBS) for PSD
evaluation and renders base vs T1/T2/T3 at 120 deg.
Run: blender -b --python workbench/body-gt/e8_target_sculpt.py
"""
import json, math, os, sys
from pathlib import Path
import bpy, numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
E6 = HERE / "out" / "e6"; OUT = HERE / "out" / "e8"; OUT.mkdir(parents=True, exist_ok=True)
data = np.load(E6 / "e6_blender_data.npz"); meta = json.load(open(E6 / "e6_blender_meta.json"))
vb = data["v_best"].astype(np.float64); quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64); W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
Q = data["Q"].astype(np.float64); names = meta["names"]; parents = meta["parents"]
KN = names.index("lowerleg01.L"); FT = names.index("foot.L"); kz = float(Q[KN, 2, 3]); kx = float(Q[KN, 0, 3]); ky = float(Q[KN, 1, 3])
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ANTERIOR = float(np.sign(TOE_Y - Q[FT, 1, 3])); FLEX = -ANTERIOR

def smoothstep(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
# anterior/outer knee weights in rest space; anterior = -Y here, outer = +X on left leg
zf = np.clip(1.0 - np.abs(vb[:, 2] - kz) / 0.10, 0, 1); zf = smoothstep(zf)
yf = smoothstep((ky + 0.025 - vb[:, 1]) / 0.045)       # front half only, popliteal (y>ky+0.025) = 0
xf = smoothstep((vb[:, 0] - (kx - 0.055)) / 0.045)      # lateral/outer side; medial edge tapers
w_t1 = zf * yf * xf
# T2: slightly wider anterior mask, including more of patella centre
yf2 = smoothstep((ky + 0.040 - vb[:, 1]) / 0.055)
w_t2 = smoothstep(np.clip(1.0 - np.abs(vb[:, 2] - kz) / 0.115, 0, 1)) * yf2 * smoothstep((vb[:, 0] - (kx - 0.07)) / 0.05)
print("groups nonzero", int((w_t1 > 1e-3).sum()), int((w_t2 > 1e-3).sum()), flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
arm = bpy.data.armatures.new("Arm"); arm_obj = bpy.data.objects.new("Armature", arm); scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj; bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = arm.edit_bones.new(nm); h = Vector(Q[i, :3, 3]); yd = Vector(Q[i, :3, 1]); eb.head = h; eb.tail = h + (yd.normalized() if yd.length > 1e-6 else Vector((0, 1, 0))) * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in arm.edit_bones: arm.edit_bones[nm].parent = arm.edit_bones[names[pi]]
bpy.ops.object.mode_set(mode="OBJECT")

def mat(name, col, rough=0.6):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; return m
m_grey = mat("Grey", (0.62, 0.64, 0.68))

def make_body(name, wgroup=None):
    me = bpy.data.meshes.new(name + "Mesh"); me.from_pydata(vb.tolist(), [], quads.tolist()); me.update()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(m_grey); ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); ob.parent = arm_obj
    for b, nm in enumerate(names):
        idx = np.where(W[:, b] > 1e-4)[0]
        if len(idx) == 0: continue
        vg = ob.vertex_groups.new(name=nm)
        for i in idx: vg.add([int(i)], float(W[i, b]), "REPLACE")
    ma = ob.modifiers.new("Armature", "ARMATURE"); ma.object = arm_obj
    if wgroup is not None:
        vgw = ob.vertex_groups.new(name="knee_sculpt")
        for i in np.where(wgroup > 1e-3)[0]: vgw.add([int(i)], float(wgroup[i]), "REPLACE")
    return ob

def add_cs(ob, factor, iters, scale=1.0):
    mc = ob.modifiers.new("CorrectiveSmooth", "CORRECTIVE_SMOOTH")
    mc.factor = factor; mc.iterations = iters; mc.scale = scale; mc.rest_source = "ORCO"; mc.smooth_type = "SIMPLE"
    mc.use_only_smooth = False; mc.vertex_group = "knee_sculpt"; mc.invert_vertex_group = False
    return mc

base = make_body("Base_LBS")
t1 = make_body("T1_CS_f06_i6", w_t1); add_cs(t1, 0.6, 6)
t2 = make_body("T2_CS_f09_i10", w_t2); add_cs(t2, 0.9, 10)
t3 = make_body("T3_CS_f04_i4_p3", w_t2); add_cs(t3, 0.4, 4, scale=3.0)
variants = {"base": base, "T1": t1, "T2": t2, "T3": t3}

def set_pose(deg):
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    R = Matrix.Rotation(math.radians(FLEX * deg), 3, "X"); M = arm.bones["lowerleg01.L"].matrix_local.to_3x3()
    arm_obj.pose.bones["lowerleg01.L"].rotation_quaternion = (M.inverted() @ R @ M).to_quaternion(); bpy.context.view_layer.update()

def eval_v(ob):
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); ev.to_mesh_clear(); return co.reshape(-1, 3)

# render setup
scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 20; scene.cycles.use_denoising = False
scene.render.resolution_x = 760; scene.render.resolution_y = 600; scene.render.image_settings.file_format = "PNG"
world = bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.05, 0.055, 0.065, 1); bg.inputs[1].default_value = 0.5
def light(nm, loc, en, sz, col):
    ld = bpy.data.lights.new(nm, "AREA"); ld.energy = en; ld.size = sz; ld.color = col
    lo = bpy.data.objects.new(nm, ld); scene.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector((0.14, 0.0, -0.45)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("Key", (1.2, -1.8, 1.2), 130, 2.5, (1, .96, .92)); light("Fill", (-1.4, -1.0, 0.3), 50, 2.5, (.85, .92, 1)); light("Rim", (0.3, 1.6, 0.8), 75, 2, (.95, .97, 1))
cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.lens = 55; cam.location = (1.30, -0.45, -0.42); cam.rotation_euler = (Vector((kx, ky + 0.02, kz - 0.03)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

set_pose(120)
base_v = eval_v(base)
# inverse LBS skin at 120 using Blender pose matrices from armature (matches armature modifier)
# T = pose_matrix @ rest_inverse per bone
T = np.zeros((len(names), 4, 4))
for b, nm in enumerate(names):
    pb = arm_obj.pose.bones[nm]; rest = arm_obj.data.bones[nm].matrix_local
    T[b] = np.array(pb.matrix @ rest.inverted())
def inv_apply(target, basep):
    M = np.einsum("nb,bij->nij", W, T)
    return np.linalg.solve(M, np.concatenate([target - basep, np.zeros((len(W), 1))], 1)[:, :, None])[:, :3, 0]

out = {"v0": vb.astype(np.float32), "quads": quads.astype(np.int32), "W": W.astype(np.float32), "Q": Q.astype(np.float32)}
report = {"flex_world_x_deg_sign": FLEX, "weights_nonzero": [int((w_t1 > 1e-3).sum()), int((w_t2 > 1e-3).sum())], "variants": {}}
for vid, ob in variants.items():
    target = eval_v(ob)
    delta = inv_apply(target, base_v)
    out[f"D_{vid}"] = delta.astype(np.float32)
    disp = np.linalg.norm(target - base_v, axis=1) * 1000
    # popliteal posterior landmark & anterior landmark displacement for sanity
    report["variants"][vid] = {"delta_max_mm": round(float(np.linalg.norm(delta, axis=1).max() * 1000), 2),
                               "posed_move_max_mm": round(float(disp.max()), 2), "posed_move_mean_mm": round(float(disp.mean()), 3)}
    for o in variants.values(): o.hide_render = (o is not ob)
    scene.render.filepath = str(OUT / f"e8_target_{vid}_120.png"); bpy.ops.render.render(write_still=True)
    print("rendered", vid, flush=True)
np.savez_compressed(OUT / "e8_target_keys.npz", **out)
(OUT / "e8_target_sculpt_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
