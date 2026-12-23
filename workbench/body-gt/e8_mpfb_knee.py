"""E8 mature-ecosystem probe: MPFB 2.x standard rig knee flexion (correct +X
flexion vs old -X hyperextension), plus MPFB native Corrective Smooth modifier.
Run: blender -b --python workbench/body-gt/e8_mpfb_knee.py
"""
import json, math, os, sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector

OUT = Path(__file__).resolve().parent / "out" / "e8"; OUT.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_homefile(use_empty=True)
assert "FINISHED" in bpy.ops.mpfb.create_human()
human = bpy.data.objects["Human"]
bpy.context.view_layer.objects.active = human; human.select_set(True)
assert "FINISHED" in bpy.ops.mpfb.add_standard_rig()
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
names = [b.name for b in arm.data.bones]
KN = names.index("lowerleg01.L"); FT = names.index("foot.L")
def bhead(n): return np.array(arm.data.bones[n].head_local)
knee = bhead("lowerleg01.L"); ankle = bhead("foot.L")
toe_y = np.mean([bhead(n)[1] for n in names if n.startswith("toe") and n.endswith(".L")])
anterior = float(np.sign(toe_y - ankle[1])); FLEX = -anterior
# vertex group 'body' indices
vg = human.vertex_groups.get("body")
body_idx = np.arange(len(human.data.vertices))
if vg is not None:
    gi = vg.index
    body_idx = np.array([v.index for v in human.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)])
print("MPFB", len(human.data.vertices), "body_idx", len(body_idx), "bones", len(names), "anterior", anterior, "flex", FLEX, flush=True)

# single grey material for shape comparison
m = bpy.data.materials.new("Grey"); m.use_nodes = True
b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.62, 0.64, 0.68, 1); b.inputs["Roughness"].default_value = 0.65
for slot in human.material_slots: slot.material = m

# MPFB native Corrective Smooth variant (duplicate first)
human_cs = human.copy(); human_cs.data = human.data.copy(); human_cs.name = "Human_MPFB_CS"; bpy.context.scene.collection.objects.link(human_cs)
bpy.context.view_layer.objects.active = human_cs; human_cs.select_set(True); human.select_set(False)
try:
    r = bpy.ops.mpfb.add_corrective_smooth(); print("mpfb_add_cs", r, [(md.type, md.name) for md in human_cs.modifiers], flush=True)
except Exception as ex:
    print("mpfb_add_cs failed", repr(ex), flush=True)
for md in human_cs.modifiers:
    if md.type == "CORRECTIVE_SMOOTH":
        md.factor = 0.5; md.iterations = 5; md.scale = 1.0; md.rest_source = "ORCO"; md.smooth_type = "SIMPLE"; md.use_only_smooth = False

# scene/render
scene = bpy.context.scene; scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 16; scene.cycles.use_denoising = False
scene.render.resolution_x = 720; scene.render.resolution_y = 600; scene.render.image_settings.file_format = "PNG"
world = bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.05, 0.055, 0.065, 1); bg.inputs[1].default_value = 0.5
def light(nm, loc, en, sz, col):
    ld = bpy.data.lights.new(nm, "AREA"); ld.energy = en; ld.size = sz; ld.color = col
    lo = bpy.data.objects.new(nm, ld); scene.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector((0.1, 0.0, -0.45)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
light("Key", (1.2, -1.8, 1.2), 120, 2.5, (1, .96, .92)); light("Fill", (-1.4, -1.0, 0.3), 50, 2.5, (.85, .92, 1)); light("Rim", (0.3, 1.6, 0.8), 70, 2, (.95, .97, 1))
cd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd); scene.collection.objects.link(cam); scene.camera = cam
# knee closeup from lateral side
cd.lens = 58; cam.location = (1.25, -0.45, -0.42)
cam.rotation_euler = (Vector((knee[0], knee[1], knee[2]-0.02)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

def clear_pose(ob):
    for pb in ob.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
def set_pose(ob, deg):
    clear_pose(arm); pb = arm.pose.bones["lowerleg01.L"]; M = arm.data.bones["lowerleg01.L"].matrix_local.to_3x3()
    R = Matrix.Rotation(math.radians(deg), 3, "X"); pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (M.inverted() @ R @ M).to_quaternion(); bpy.context.view_layer.update()
def eval_v(ob):
    # disable MASK temporarily to keep vertex indexing, helpers don't affect knee band
    mods = [md for md in ob.modifiers if md.type == "MASK"]; prev = [md.show_viewport for md in mods]
    for md in mods: md.show_viewport = False
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices)*3); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    for md, p in zip(mods, prev): md.show_viewport = p
    return co.reshape(-1, 3)

rows = [("mpfb_rest", human, 0), ("mpfb_old_-90", human, -90), ("mpfb_flex_+90", human, 90), ("mpfb_flex_+120", human, 120), ("mpfb_cs_flex_+90", human_cs, 90), ("mpfb_cs_flex_+120", human_cs, 120)]
report = {"mpfb": {"verts": len(human.data.vertices), "body_verts": int(len(body_idx)), "bones": len(names), "anterior_sign": anterior, "flex_world_x_sign": FLEX,
                   "corrective_smooth_operator": "mpfb.add_corrective_smooth"},
          "rows": {}}
for rid, ob, deg in rows:
    for o in (human, human_cs): o.hide_render = (o is not ob)
    set_pose(ob, deg)
    co = eval_v(ob); a = float(co[FT, 1] + 0) if False else None
    # bone pose ankle y
    ay = float(arm.pose.bones["foot.L"].matrix.translation.y)
    report["rows"][rid] = {"deg": deg, "ankle_y_m": round(ay, 4), "ankle_moves_posterior": bool((ay - ankle[1]) * anterior < 0)}
    scene.render.filepath = str(OUT / f"e8_{rid}.png"); bpy.ops.render.render(write_still=True)
    print("rendered", rid, flush=True)
# save blend at 120 correct pose with MPFB_CS visible
set_pose(human_cs, 120); human.hide_render = True; human_cs.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "e8_mpfb_knee_lab.blend"))
(OUT / "e8_mpfb_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
