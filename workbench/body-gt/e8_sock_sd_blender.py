"""Evaluate E8 sock configs bound by Blender Surface Deform to the E6 body at
corrected flexion angles 0/30/60/90/120. Exports evaluated sock vertices to
e8_sock_sd_eval.npz for the same clearance/intersection/stretch check口径.
Run: blender -b --python workbench/body-gt/e8_sock_sd_blender.py -- workbench/body-gt/out/e8
"""
import json, math, os, sys, time
import bpy, numpy as np
from mathutils import Matrix, Vector

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "workbench/body-gt/out/e8"
e6dir = os.path.join(os.path.dirname(out.rstrip("/")), "e6")
data = np.load(os.path.join(e6dir, "e6_blender_data.npz")); meta = json.load(open(os.path.join(e6dir, "e6_blender_meta.json"), encoding="utf-8"))
Q = data["Q"].astype(np.float64); names = meta["names"]; parents = meta["parents"]
builds = np.load(os.path.join(out, "e8_sock_builds.npz"))
v0 = builds["body_v0"].astype(np.float64); quads = builds["body_quads"].astype(np.int64)
tags = sorted(k[:-2] for k in builds.files if k.endswith("_V"))
FT = names.index("foot.L"); TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
FLEX = -float(np.sign(TOE_Y - Q[FT, 1, 3]))
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); scene = bpy.context.scene
armd = bpy.data.armatures.new("Arm"); arm_obj = bpy.data.objects.new("Armature", armd); scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj; bpy.ops.object.mode_set(mode="EDIT")
for i, nm in enumerate(names):
    eb = armd.edit_bones.new(nm); head = Vector(Q[i, :3, 3]); yd = Vector(Q[i, :3, 1])
    eb.head = head; eb.tail = head + (yd.normalized() if yd.length > 1e-6 else Vector((0, 1, 0))) * 0.05
for i, nm in enumerate(names):
    pi = parents[i]
    if pi >= 0 and pi != i and names[pi] in armd.edit_bones: armd.edit_bones[nm].parent = armd.edit_bones[names[pi]]
bpy.ops.object.mode_set(mode="OBJECT")

body_me = bpy.data.meshes.new("BodyMesh"); body_me.from_pydata(v0.tolist(), [], quads.tolist()); body_me.update()
body = bpy.data.objects.new("Body", body_me); scene.collection.objects.link(body); body.parent = arm_obj
We6 = data["W"].astype(np.float64)
for b, nm in enumerate(names):
    idx = np.where(We6[:, b] > 1e-4)[0]
    if len(idx) == 0: continue
    vg = body.vertex_groups.new(name=nm)
    for i in idx: vg.add([int(i)], float(We6[i, b]), "REPLACE")
ma = body.modifiers.new("Armature", "ARMATURE"); ma.object = arm_obj

socks = {}
for tag in tags:
    sv = builds[f"{tag}_V"].astype(np.float64); sf = builds[f"{tag}_F"].astype(np.int64)
    sm = bpy.data.meshes.new(f"SockMesh_{tag}"); sm.from_pydata(sv.tolist(), [], sf.tolist()); sm.update()
    so = bpy.data.objects.new(f"Sock_{tag}", sm); scene.collection.objects.link(so)
    sd = so.modifiers.new("SurfaceDeform", "SURFACE_DEFORM"); sd.target = body
    socks[tag] = so
bpy.context.view_layer.update()
for tag, so in socks.items():
    bpy.ops.object.select_all(action="DESELECT"); so.select_set(True); bpy.context.view_layer.objects.active = so
    try:
        bpy.ops.object.surfacedeform_bind(modifier="SurfaceDeform")
        print("bound", tag, so.modifiers["SurfaceDeform"].is_bound, flush=True)
    except Exception as ex:
        print("bind error", tag, repr(ex), flush=True)

KN = "lowerleg01.L"; Rloc3 = armd.bones[KN].matrix_local.to_3x3()
def set_pose(deg):
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    R = Matrix.Rotation(math.radians(FLEX * float(deg)), 3, "X"); Rloc = Rloc3.inverted() @ R @ Rloc3
    arm_obj.pose.bones[KN].rotation_quaternion = Rloc.to_quaternion(); bpy.context.view_layer.update()

def eval_v(ob):
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); ev.to_mesh_clear(); return co.reshape(-1, 3)

res = {}
for deg in (0, 30, 60, 90, 120):
    set_pose(deg)
    for tag, so in socks.items():
        res[f"{tag}__{deg}"] = eval_v(so).astype(np.float32)
    print("evaluated", deg, flush=True)
np.savez_compressed(os.path.join(out, "e8_sock_sd_eval.npz"), **res)
print("done", round(time.time() - t0, 1), flush=True)
