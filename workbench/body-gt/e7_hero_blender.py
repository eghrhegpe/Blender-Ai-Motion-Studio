"""E7 hero scene: E6 body with PSD dual knee shape keys + sock driven by
Blender Surface Deform (follows corrected body), plus continuous flexion action.

Usage:
  blender -b --python workbench/body-gt/e7_hero_blender.py -- workbench/body-gt/out/e7
Outputs e7_hero.blend, e7_hero_eval.npz, stills e7_hero_*.png, anim frames.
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
keys = np.load(os.path.join(out, "e7_psd_keys.npz"))
vb = data["v_best"].astype(np.float64); quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64); Q = data["Q"].astype(np.float64)
names = meta["names"]; parents = meta["parents"]
D1 = keys["D1"].astype(np.float64); D2 = keys["D2"].astype(np.float64)
sock_npz = np.load(os.path.join(e6dir, "e6_sock_lbs_target6.0_render_data.npz"))
sock_v = sock_npz["sock_v0"].astype(np.float64); sock_q = sock_npz["sock_quads"].astype(np.int64)
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 24

# armature
arm = bpy.data.armatures.new("Arm"); arm_obj = bpy.data.objects.new("Armature", arm)
scene.collection.objects.link(arm_obj); bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = arm.edit_bones.new(nm); head = Vector(Q[i, :3, 3]); yd = Vector(Q[i, :3, 1])
    eb.head = head; eb.tail = head + (yd.normalized() if yd.length > 1e-6 else Vector((0, 1, 0))) * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in arm.edit_bones:
        arm.edit_bones[nm].parent = arm.edit_bones[names[pi]]
bpy.ops.object.mode_set(mode="OBJECT")


def mat(name, col, rough=0.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    return m
m_grey = mat("BodyGrey", (0.62, 0.64, 0.68), 0.65); m_orange = mat("SockOrange", (0.92, 0.30, 0.04), 0.5)

# body with shape keys
bm = bpy.data.meshes.new("BodyMesh"); bm.from_pydata(vb.tolist(), [], quads.tolist()); bm.update()
for p in bm.polygons: p.use_smooth = True
bm.materials.append(m_grey)
body = bpy.data.objects.new("Body_PSD", bm); scene.collection.objects.link(body)
for b, nm in enumerate(names):
    idx = np.where(W[:, b] > 1e-4)[0]
    if len(idx) == 0: continue
    vg = body.vertex_groups.new(name=nm)
    for i in idx: vg.add([int(i)], float(W[i, b]), "REPLACE")
body.parent = arm_obj
ma = body.modifiers.new("Armature", "ARMATURE"); ma.object = arm_obj
body.shape_key_add(name="Basis")
sk1 = body.shape_key_add(name="PSD_D1_90"); sk2 = body.shape_key_add(name="PSD_D2_120")
for i in range(len(vb)):
    sk1.data[i].co = Vector(vb[i] + D1[i]); sk2.data[i].co = Vector(vb[i] + D2[i])
sk1.value = 0.0; sk2.value = 0.0

# sock + Surface Deform bound to body at rest
sm = bpy.data.meshes.new("SockMesh"); sm.from_pydata(sock_v.tolist(), [], sock_q.tolist()); sm.update()
for p in sm.polygons: p.use_smooth = True
sm.materials.append(m_orange)
sock = bpy.data.objects.new("Sock_SurfaceDeform", sm); scene.collection.objects.link(sock)
sd = sock.modifiers.new("SurfaceDeform", "SURFACE_DEFORM"); sd.target = body
bpy.ops.object.select_all(action="DESELECT")
sock.select_set(True); bpy.context.view_layer.objects.active = sock
try:
    bpy.ops.object.surfacedeform_bind(modifier=sd.name)
    print("surfacedeform bound", sd.is_bound, flush=True)
except Exception as ex:
    print("surfacedeform bind error", repr(ex), flush=True)
for ob in (body, sock):
    sub = ob.modifiers.new("Subdivision", "SUBSURF"); sub.levels = 1; sub.render_levels = 1

# lights/camera
scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 16; scene.cycles.use_denoising = False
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
cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd); scene.collection.objects.link(cam); scene.camera = cam

KN = "lowerleg01.L"; Rloc3 = arm.bones[KN].matrix_local.to_3x3()
FT = names.index("foot.L")
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ANTERIOR_SIGN = float(np.sign(TOE_Y - Q[FT, 1, 3])); FLEX_SIGN = -ANTERIOR_SIGN

def set_pose(ang):
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    R = Matrix.Rotation(math.radians(FLEX_SIGN * float(ang)), 3, "X"); Rloc = Rloc3.inverted() @ R @ Rloc3
    arm_obj.pose.bones[KN].rotation_quaternion = Rloc.to_quaternion()
    if ang <= 90:
        x = ang / 90.0; w1 = x * x * (3 - 2 * x); w2 = 0.0
    else:
        x = min(1.0, (ang - 90) / 30.0); w2 = x * x * (3 - 2 * x); w1 = 1.0 - w2
    sk1.value = w1; sk2.value = w2
    bpy.context.view_layer.update()

def eval_ob(ob, with_sub=False):
    for m in ob.modifiers:
        if m.type == "SUBSURF": m.show_viewport = with_sub
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    return co.reshape(-1, 3)

# eval angles for clearance analysis
evals = {}
for ang in [0, 30, 60, 90, 120]:
    set_pose(ang)
    evals[f"body__{ang}"] = eval_ob(body, False).astype(np.float32)
    evals[f"sock__{ang}"] = eval_ob(sock, False).astype(np.float32)
    print("eval", ang, flush=True)
np.savez_compressed(os.path.join(out, "e7_hero_eval.npz"), **evals)

# still renders: side closeup + inner 3/4, bare & sock
def set_cam(view):
    if view == "side":
        cd.lens = 52; cam.location = (1.35, -0.45, -0.40); tgt = (0.14, 0.02, -0.45)
    else:
        cd.lens = 52; cam.location = (0.45, -0.95, -0.36); tgt = (0.12, -0.08, -0.44)
    cam.rotation_euler = (Vector(tgt) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

for ang in [0, 30, 60, 90, 120]:
    set_pose(ang); set_cam("side")
    sock.hide_render = False
    scene.render.filepath = os.path.join(out, f"e7_hero_sock_side_{ang}.png")
    if not os.path.exists(scene.render.filepath): bpy.ops.render.render(write_still=True)
    sock.hide_render = True
    scene.render.filepath = os.path.join(out, f"e7_hero_body_side_{ang}.png")
    if not os.path.exists(scene.render.filepath): bpy.ops.render.render(write_still=True)
    sock.hide_render = False
for ang in [60, 90, 120]:
    set_pose(ang); set_cam("inner")
    scene.render.filepath = os.path.join(out, f"e7_hero_sock_inner_{ang}.png")
    if not os.path.exists(scene.render.filepath): bpy.ops.render.render(write_still=True)
    sock.hide_render = True
    scene.render.filepath = os.path.join(out, f"e7_hero_body_inner_{ang}.png")
    if not os.path.exists(scene.render.filepath): bpy.ops.render.render(write_still=True)
    sock.hide_render = False

# animation: 0->120->0 over frames 1..49 (24fps), keyframe bone and shape keys
scene.frame_start = 1; scene.frame_end = 49
for f in range(1, 50):
    t = (f - 1) / 48.0
    ang = 120.0 * (0.5 - 0.5 * math.cos(2 * math.pi * t))
    set_pose(ang)
    arm_obj.pose.bones[KN].keyframe_insert("rotation_quaternion", frame=f)
    sk1.keyframe_insert("value", frame=f); sk2.keyframe_insert("value", frame=f)
# render 25-frame loop for gif (frames 1..49 step 2)
scene.cycles.samples = 10; scene.render.resolution_x = 640; scene.render.resolution_y = 520
set_cam("side"); sock.hide_render = False
for idx, f in enumerate(range(1, 50, 2)):
    scene.frame_set(f)
    scene.render.filepath = os.path.join(out, f"e7_anim_{idx:02d}.png")
    bpy.ops.render.render(write_still=True)
# save blend with frame 1
scene.cycles.samples = 16; scene.render.resolution_x = 760; scene.render.resolution_y = 600
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "e7_hero.blend"))
print("hero done", round(time.time() - t0, 1), flush=True)
