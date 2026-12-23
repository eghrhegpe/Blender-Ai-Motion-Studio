"""E7 anatomical pose audit in Blender: full-body side views at +90/-90,
with hip/knee/ankle/toe bone landmarks + patella/popliteal surface landmarks,
and a native-Anny local-bone independent comparison.
Usage: blender -b --python workbench/body-gt/e7_pose_audit_blender.py
"""
import json, math, os, sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
E6 = HERE / "out" / "e6"
OUT = HERE / "out" / "e7"
nat = np.load(OUT / "e7_native_pose.npz")
data = np.load(E6 / "e6_blender_data.npz")
meta = json.load(open(E6 / "e6_blender_meta.json", encoding="utf-8"))
v0 = data["v0"].astype(np.float64); quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64); Q = data["Q"].astype(np.float64)
names = meta["names"]; parents = meta["parents"]
KN = names.index("lowerleg01.L"); FT = names.index("foot.L"); TOE = names.index("toe1-1.L")
knee_h = Q[KN, :3, 3].copy()
anterior_sign = float(np.sign(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]) - Q[FT, 1, 3]))
FLEX_SIGN = -anterior_sign  # +1 for this source frame (-Y anterior)
assert abs(FLEX_SIGN - 1.0) < 1e-9

cand = np.where((np.abs(v0[:, 2] - knee_h[2]) < 0.03) & (np.abs(v0[:, 0] - knee_h[0]) < 0.06))[0]
IDX_PATELLA = int(cand[np.argmin(v0[cand, 1])])   # anterior surface (-Y)
IDX_POPLITEAL = int(cand[np.argmax(v0[cand, 1])])  # posterior surface (+Y)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
arm = bpy.data.armatures.new("AuditArm"); arm_obj = bpy.data.objects.new("AuditArmature", arm)
scene.collection.objects.link(arm_obj); bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = arm.edit_bones.new(nm); head = Vector(Q[i, :3, 3]); ydir = Vector(Q[i, :3, 1])
    eb.head = head; eb.tail = head + (ydir.normalized() if ydir.length > 1e-6 else Vector((0, 1, 0))) * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in arm.edit_bones:
        arm.edit_bones[nm].parent = arm.edit_bones[names[pi]]
bpy.ops.object.mode_set(mode="OBJECT")

def mat(name, col, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = 0.6
    if emit > 0:
        b.inputs["Emission Color"].default_value = (*col, 1); b.inputs["Emission Strength"].default_value = emit
    return m
m_skin = mat("SkinGrey", (0.62, 0.64, 0.68), 0.0)
M_HIP = mat("HipBlue", (0.10, 0.35, 1.0), 1.5); M_KNEE = mat("KneeRed", (1.0, 0.08, 0.08), 1.5)
M_ANK = mat("AnkleGreen", (0.10, 0.90, 0.20), 1.5); M_TOE = mat("ToeYellow", (1.0, 0.85, 0.05), 1.5)
M_PAT = mat("PatellaMagenta", (1.0, 0.10, 0.80), 1.5); M_POP = mat("PoplitealCyan", (0.10, 0.90, 1.0), 1.5)

def add_mesh_obj(name, verts):
    me = bpy.data.meshes.new(name + "Mesh"); me.from_pydata(verts.tolist(), [], quads.tolist()); me.update()
    for p in me.polygons: p.use_smooth = True
    me.materials.append(m_skin)
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    return ob

body = add_mesh_obj("BlenderBody", v0); body.parent = arm_obj
for b, nm in enumerate(names):
    idx = np.where(W[:, b] > 1e-4)[0]
    if len(idx) == 0: continue
    vg = body.vertex_groups.new(name=nm)
    for i in idx: vg.add([int(i)], float(W[i, b]), "REPLACE")
ma = body.modifiers.new("Armature", "ARMATURE"); ma.object = arm_obj

nat_meshes = {}
for key in ("rest", "ext90", "flex90"):
    ob = add_mesh_obj("Native_" + key, nat[key].astype(np.float64)); nat_meshes[key] = ob

def clear_pose():
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)

def set_world_x(deg):
    clear_pose(); nm = "lowerleg01.L"
    R = Matrix.Rotation(math.radians(deg), 3, "X"); M = arm.bones[nm].matrix_local.to_3x3()
    pb = arm_obj.pose.bones[nm]; pb.rotation_quaternion = (M.inverted() @ R @ M).to_quaternion()
    bpy.context.view_layer.update()

def eval_verts(ob):
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    return co.reshape(-1, 3)

# scene render setup
scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 24; scene.cycles.use_denoising = False
scene.render.resolution_x = 720; scene.render.resolution_y = 900; scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
world = bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.045, 0.05, 0.06, 1); bg.inputs[1].default_value = 0.5
def add_light(name, loc, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); scene.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector((0, 0, -0.05)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
add_light("Key", (2.2, -1.8, 1.6), 180, 3.0, (1.0, 0.96, 0.92))
add_light("Fill", (1.5, 1.8, 0.2), 70, 3.0, (0.85, 0.92, 1.0))
add_light("Rim", (2.5, 0.2, -1.2), 50, 2.5, (0.95, 0.97, 1.0))
cd = bpy.data.cameras.new("AuditCam"); cam = bpy.data.objects.new("AuditCam", cd); scene.collection.objects.link(cam); scene.camera = cam
cd.type = "ORTHO"; cd.ortho_scale = 1.85
cam.location = (3.0, 0.0, -0.05); cam.rotation_euler = (Vector((0, 0, -0.05)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

marker_objs = []
def sphere(loc, radius, m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=radius, location=loc)
    ob = bpy.context.object; ob.data.materials.append(m); marker_objs.append(ob); return ob
def cyl(p1, p2, r, m):
    p1, p2 = Vector(p1), Vector(p2); d = p2 - p1
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r, depth=d.length, location=(p1 + p2) / 2)
    ob = bpy.context.object; ob.rotation_mode = "QUATERNION"; ob.rotation_quaternion = d.to_track_quat("Z", "Y")
    ob.data.materials.append(m); marker_objs.append(ob); return ob

def clear_markers():
    global marker_objs
    for ob in marker_objs:
        bpy.data.objects.remove(ob, do_unlink=True)
    marker_objs = []

def hide_all():
    body.hide_render = True
    for ob in nat_meshes.values(): ob.hide_render = True

rows = [
    ("native_ext90", "Anny native local-bone X=-90", "native", "ext90", -90.0),
    ("native_flex90", "Anny native local-bone X=+90", "native", "flex90", 90.0),
    ("blender_ext90", "Blender FK world X=-90 (old E7 sign)", "blender", "ext90", -90.0),
    ("blender_flex90", "Blender FK world X=+90 (anatomical flexion)", "blender", "flex90", 90.0),
]
report = {"schema": "e7-pose-anatomy-audit-blender/v1",
          "coordinate_frame": {"anterior_sign_y": anterior_sign, "flex_world_x_deg_sign": FLEX_SIGN,
                               "note": "camera at +X; image left = anterior (-Y), image right = posterior (+Y)"},
          "landmark_vertex_indices": {"patella_anterior": IDX_PATELLA, "popliteal_posterior": IDX_POPLITEAL},
          "rows": {}}
evals = {}
for row_id, label, kind, key, deg in rows:
    hide_all(); clear_markers(); clear_pose()
    if kind == "native":
        ob = nat_meshes[key]; ob.hide_render = False; pose_v = nat[key].astype(np.float64); bp = nat[key + "_bones"].astype(np.float64)
        joint = lambda nm: bp[names.index(nm), :3, 3]
    else:
        set_world_x(deg); body.hide_render = False; pose_v = eval_verts(body)
        joint = lambda nm: np.array(arm_obj.pose.bones[nm].matrix.translation)
        evals[row_id] = pose_v.astype(np.float32)
    hip, knee, ankle, toe = joint("upperleg01.L"), joint("lowerleg01.L"), joint("foot.L"), joint("toe1-1.L")
    pat, pop = pose_v[IDX_PATELLA], pose_v[IDX_POPLITEAL]
    cyl(hip, knee, 0.008, M_HIP); cyl(knee, ankle, 0.008, M_KNEE); cyl(ankle, toe, 0.006, M_ANK)
    sphere(hip, 0.020, M_HIP); sphere(knee, 0.022, M_KNEE); sphere(ankle, 0.018, M_ANK); sphere(toe, 0.016, M_TOE)
    sphere(pat, 0.014, M_PAT); sphere(pop, 0.014, M_POP)
    # direction witness: ankle y relative to knee in anterior direction
    ankle_dy = float(ankle[1] - knee[1])
    ankle_posterior = bool(ankle_dy * anterior_sign < 0)
    report["rows"][row_id] = {"label": label, "ankle_dy_m": round(ankle_dy, 4),
                              "ankle_layer": "posterior" if ankle_posterior else "anterior",
                              "is_anatomical_flexion": ankle_posterior,
                              "knee_posterior_gap_y_m": round(float(pop[1] - pat[1]), 4),
                              "ankle_z_m": round(float(ankle[2]), 4), "knee_z_m": round(float(knee[2]), 4),
                              "patella_pos": pat.round(4).tolist(), "popliteal_pos": pop.round(4).tolist()}
    scene.render.filepath = str(OUT / f"e7_audit_{row_id}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", row_id, flush=True)

# numeric agreement native vs Blender for both signs
for rkey, nkey in (("blender_ext90", "ext90"), ("blender_flex90", "flex90")):
    d = np.linalg.norm(evals[rkey].astype(np.float64) - nat[nkey].astype(np.float64), axis=1) * 1000.0
    report["rows"][rkey]["native_same_angle_max_mm"] = round(float(d.max()), 3)
    report["rows"][rkey]["native_same_angle_mean_mm"] = round(float(d.mean()), 3)
np.savez_compressed(OUT / "e7_audit_evals.npz", **evals)
(OUT / "e7_pose_audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
