"""S1: study corner — desk + the indoor study chair + shelf + lamp + cable clip in one room.

Reuses the shipped course outputs verbatim (no re-modelling, no engine changes):
  build/scene-lab/build/output/desk/model.blend           1.60 x 0.76, top 0.76
  build/study-chair/build/output/study-chair/model.blend  0.46 x 0.47, seat 0.44 / cushion 0.48
  build/scene-lab/build/output/shelf/model.blend          0.80 x 0.30 x 1.20
  build/scene-lab/build/output/dual-axis-lamp/model.blend 0.35 x 0.36 x 0.378
  build/scene-lab/build/output/cable-tray/model.blend     0.18 clip
Assembly rules are measured (gap / contact) and written to out/study_scene.json.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "bedroom"))
import bed_common as C  # noqa: E402

OUT = Path(sys.argv[-1] if sys.argv[-1] != "--" else "out")
OUT.mkdir(parents=True, exist_ok=True)
LAB = ROOT / "build/scene-lab/build/output"
CHAIR = ROOT / "build/study-chair/build/output/study-chair/model.blend"

DESK = LAB / "desk/model.blend"
SHELF = LAB / "shelf/model.blend"
LAMP = LAB / "dual-axis-lamp/model.blend"
CLIP = LAB / "cable-tray/model.blend"

WALL_Y = 1.00           # wall inner face; furniture backs sit 0.15 short of it
DESK_X, DESK_Y = -0.30, 0.47
CHAIR_X, CHAIR_Y = -0.62, -0.16
SHELF_X, SHELF_Y = 1.02, 0.75
LAMP_X, LAMP_Y = -0.92, 0.60
CLIP_X, CLIP_Y, CLIP_Z = -0.45, 0.80, 0.704

C.new_scene(res=1000, samples=32, bg=0.55, floor=True)
wall = C.box("wall", (4.2, 0.10, 2.60), (0, WALL_Y + 0.05, 1.30), C.mat("Wall", (0.78, 0.76, 0.73), 0.9))
floor_mat = C.mat("FloorWood", (0.55, 0.45, 0.35), 0.62)
for ob in bpy.context.scene.objects:
    if ob.name == "Floor":
        ob.data.materials.clear(); ob.data.materials.append(floor_mat)
white = C.mat("White", (0.90, 0.90, 0.89), 0.55)
mint = C.mat("Mint", (0.62, 0.76, 0.66), 0.50)
oak = C.mat("Oak", (0.60, 0.42, 0.27), 0.55)
metal = C.mat("Metal", (0.22, 0.23, 0.25), 0.35, metal=0.9)


def append(blend):
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
        dst.objects = [n for n in src.objects]
    added = [o for o in bpy.data.objects if o not in before]
    for o in added:
        if o.name not in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.link(o)
    return [o for o in added if o.type == "MESH"]


def place(objs, dx, dy, dz=0.0, rot_z=0.0, material=None):
    for o in objs:
        o.location = (o.location.x + dx, o.location.y + dy, o.location.z + dz)
        if rot_z:
            o.rotation_euler = (o.rotation_euler.x, o.rotation_euler.y, o.rotation_euler.z + rot_z)
        if material and not o.data.materials:
            o.data.materials.append(material)
    bpy.context.view_layer.update()


desk = append(DESK);      place(desk, DESK_X, DESK_Y, 0, 0, white)
chair = append(CHAIR);    place(chair, CHAIR_X, CHAIR_Y, 0, 0, mint)
shelf = append(SHELF);    place(shelf, SHELF_X, SHELF_Y, 0, 0, oak)
lamp = append(LAMP);      place(lamp, LAMP_X, LAMP_Y, 0.76, 0, metal)
clip = append(CLIP);      place(clip, CLIP_X, CLIP_Y, CLIP_Z, 1.5707963, metal)


def world_bbox(objs):
    lo = np.array([1e9] * 3); hi = np.array([-1e9] * 3)
    for ob in objs:
        m = C.eval_mesh(ob)
        for v in m.vertices:
            p = np.array(ob.matrix_world @ v.co)
            lo = np.minimum(lo, p); hi = np.maximum(hi, p)
        bpy.data.meshes.remove(m)
    return lo, hi


def named(objs, key):
    hits = [o for o in objs if key in o.name]
    assert hits, f"missing {key}"
    return hits


def plate(objs, key):
    """Bbox of one semantic part, not of the whole file (a desk's bbox includes an open drawer)."""
    return world_bbox(named(objs, key))


d_lo, d_hi = world_bbox(desk)
c_lo, c_hi = world_bbox(chair)
top_lo, top_hi = plate(desk, "桌面")          # 1.60 x 0.76 plate, 0.72-0.76
s_lo, s_hi = world_bbox(shelf)
l_lo, l_hi = world_bbox(lamp)
k_lo, k_hi = world_bbox(clip)
seat_lo, seat_hi = plate(chair, "座垫")
back_lo, back_hi = world_bbox(named(chair, "靠背下横档") + named(chair, "靠背竖档") + named(chair, "中央竖档"))
drawer_lo, drawer_hi = plate(desk, "上层抽屉")


def overlaps(a, b):
    return all(a[0][i] < b[1][i] - 1e-6 and b[0][i] < a[1][i] - 1e-6 for i in range(3))


chair_box = (c_lo, c_hi)
clashes = [o.name for o in desk if overlaps(chair_box, world_bbox([o]))]

report = {
    "desk": {"min": [round(float(v), 3) for v in d_lo], "max": [round(float(v), 3) for v in d_hi]},
    "desk_plate": {"min": [round(float(v), 3) for v in top_lo], "max": [round(float(v), 3) for v in top_hi]},
    "chair": {"min": [round(float(v), 3) for v in c_lo], "max": [round(float(v), 3) for v in c_hi]},
    "shelf": {"min": [round(float(v), 3) for v in s_lo], "max": [round(float(v), 3) for v in s_hi]},
    "lamp": {"min": [round(float(v), 3) for v in l_lo], "max": [round(float(v), 3) for v in l_hi]},
    "clip": {"min": [round(float(v), 3) for v in k_lo], "max": [round(float(v), 3) for v in k_hi]},
    "seat_top_m": round(float(seat_hi[2]), 3),
    "desk_top_m": round(float(top_hi[2]), 3),
    "desk_underside_m": round(float(top_lo[2]), 3),
    "knee_clearance_m": round(float(top_lo[2] - seat_hi[2]), 3),
    "knee_depth_m": round(float(top_lo[1] - seat_lo[1]), 3),
    "backrest_to_desk_edge_m": round(float(top_lo[1] - back_hi[1]), 3),
    "chair_desk_clashes": clashes,
    "open_drawer_protrusion_m": round(float(top_lo[1] - drawer_lo[1]), 3),
    "drawer_height_m": [round(float(drawer_lo[2]), 3), round(float(drawer_hi[2]), 3)],
    "gap_shelf_to_desk_m": round(float(s_lo[0] - d_hi[0]), 3),
    "lamp_base_minus_desk_m": round(float(l_lo[2] - top_hi[2]), 3),
    "clip_under_desk_m": round(float(top_lo[2] - k_hi[2]), 3),
    "wall_gap_desk_m": round(float(WALL_Y - d_hi[1]), 3),
    "wall_gap_shelf_m": round(float(WALL_Y - s_hi[1]), 3),
}
report["pass"] = {
    "knee_clearance_ge_020": report["knee_clearance_m"] >= 0.20,
    "knee_depth_ge_045": report["knee_depth_m"] >= 0.45,
    "backrest_clears_desk_edge": report["backrest_to_desk_edge_m"] >= 0.015,
    "chair_outside_desk": not report["chair_desk_clashes"],
    "lamp_on_desk": abs(report["lamp_base_minus_desk_m"]) <= 0.003,
    "clip_under_desk": 0.0 <= report["clip_under_desk_m"] <= 0.02,
    "shelf_clears_desk": report["gap_shelf_to_desk_m"] >= 0.10,
    "furniture_near_wall": report["wall_gap_desk_m"] <= 0.16 and report["wall_gap_shelf_m"] <= 0.16,
}

cam = C.add_cam(); C.add_lights((0, 0, 0.8))
C.shoot(cam, (-0.10, 0.40, 0.52), (-1.05, -1.30, 0.62), 3.0, OUT / "V1_corner34.png", res=(1180, 900))
C.shoot(cam, (-0.15, 0.25, 0.46), (0.0, -1.0, 0.03), 2.30, OUT / "V2_front.png", res=(1180, 900))
C.shoot(cam, (0.06, 0.33, 0.50), (0.0, 0.0, 1.0), 3.45, OUT / "V3_plan.png", res=(1240, 940))
C.shoot(cam, (-0.60, 0.02, 0.55), (-0.55, -1.0, 0.35), 1.05, OUT / "V4_knee.png", res=(1000, 900))
(OUT / "study_scene.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "study_corner.blend"))
print(json.dumps(report, ensure_ascii=False))
print("PASS", all(report["pass"].values()), [k for k, v in report["pass"].items() if not v])
