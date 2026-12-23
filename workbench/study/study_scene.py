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
import math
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


def place_rigid(objs, pivot, angle):
    """Rotate a multi-object asset about a shared pivot (each part keeps its own origin)."""
    px, py = pivot
    c, sn = math.cos(angle), math.sin(angle)
    for o in objs:
        dx, dy = o.location.x - px, o.location.y - py
        o.location = (px + dx * c - dy * sn, py + dx * sn + dy * c, o.location.z)
        o.rotation_euler = (o.rotation_euler.x, o.rotation_euler.y, o.rotation_euler.z + angle)
    bpy.context.view_layer.update()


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
place_rigid(chair, (CHAIR_X, CHAIR_Y), math.pi)   # 靠背朝外，人面朝桌子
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


# ---------------------------------------------------------------- orientation
back_c = float((back_lo[1] + back_hi[1]) / 2)
seat_c = float((seat_lo[1] + seat_hi[1]) / 2)
report["backrest_center_y_m"] = round(back_c, 3)
report["seat_center_y_m"] = round(seat_c, 3)
report["pass"]["chair_faces_desk"] = back_c < seat_c - 0.05     # 靠背在远离桌子的一侧

# ---------------------------------------------------------------- anthropometry
# 50th-percentile adult reference at 1.70 m, scaled linearly by stature (Pheasant/Drillis ratios).
BASE = dict(popliteal=0.420, buttock_popliteal=0.470, hip_breadth=0.345, elbow_rest=0.245,
            shoulder_sit=0.605, eye_sit=0.745, thigh_clear=0.145, foot=0.255)


def body(H):
    k = H / 1.70
    return {key: v * k for key, v in BASE.items()}


def ergonomics(H, seat_top, covered=True):
    b = body(H)
    top, under = float(top_hi[2]), float(top_lo[2])
    hip_z, knee_z = seat_top + 0.06, b["popliteal"] + 0.02
    thigh = b["buttock_popliteal"] - 0.08
    dz = hip_z - knee_z
    if abs(dz) >= thigh:
        dz = math.copysign(thigh * 0.999, dz)
    tilt = math.degrees(math.asin(dz / thigh))
    lumbar = (seat_top + 0.15, seat_top + 0.25)
    rails = [(0.44, 0.50), (0.66, 0.72), (0.80, 0.86)]   # measured backrest rails (m)
    lumbar_hit = [r for r in rails if r[0] < lumbar[1] and lumbar[0] < r[1]]
    seat_depth = 0.44
    return {
        "stature_m": H,
        "seat_top_m": round(seat_top, 3),
        "thigh_tilt_deg": round(tilt, 1),
        "feet_to_floor_m": round(seat_top - b["popliteal"], 3),
        "thigh_clearance_m": round(under - (seat_top + b["thigh_clear"]), 3),
        "knee_clearance_under_desk_m": round(under - (knee_z + 0.05), 3),
        "seat_vs_buttock_popliteal_m": round(seat_depth - b["buttock_popliteal"], 3),
        "elbow_above_seat_m": round(b["elbow_rest"], 3),
        "desk_minus_elbow_m": round(top - (seat_top + b["elbow_rest"]), 3),
        "eye_height_sitting_m": round(seat_top + b["eye_sit"], 3),
        "lumbar_zone_m": [round(v, 3) for v in lumbar],
        "lumbar_rail_hits": len(lumbar_hit),
        "verdict": {
            "thigh_within_10deg": abs(tilt) <= 10.0,
            "feet_reach_floor": abs(seat_top - b["popliteal"]) <= 0.02,
            "thigh_clearance_ge_002": under - (seat_top + b["thigh_clear"]) >= 0.02,
            "knee_clears_desk": under - (knee_z + 0.05) >= 0.02,
            "seat_shorter_than_thigh": -0.08 <= (seat_depth - b["buttock_popliteal"]) <= -0.01,
            "elbow_matches_desk": -0.02 <= (top - (seat_top + b["elbow_rest"])) <= 0.06,
            "lumbar_supported": bool(lumbar_hit),
        },
    }


CUSHION_TOP, FRAME_TOP = 0.48, 0.44
report["ergonomics"] = {
    "with_cushion": {f"{h:.2f}": ergonomics(h, CUSHION_TOP) for h in (1.60, 1.70, 1.82)},
    "cushion_removed": {f"{h:.2f}": ergonomics(h, FRAME_TOP) for h in (1.60, 1.70, 1.82)},
}
for name, group in report["ergonomics"].items():
    for h, row in group.items():
        report["pass"][f"{name}:{h}:all"] = False  # 人体适配是分层结论，不并入场景门禁

# ---------------------------------------------------------------- mannequin (proxy body)
MANNEQUIN = []


def build_body(H, seat_top):
    """Blocky anthropometric mannequin: thighs tilt from the seat, shins reach the floor."""
    b = body(H)
    back_rear = float(back_lo[1])
    body_rear = back_rear + 0.02
    hip_z, knee_z = seat_top + 0.06, b["popliteal"] + 0.02
    thigh = b["buttock_popliteal"] - 0.08
    dz = max(min(hip_z - knee_z, thigh * 0.999), -thigh * 0.999)
    dy = math.sqrt(max(thigh ** 2 - dz ** 2, 1e-6))
    tilt = math.asin(dz / thigh)
    hip_y = body_rear + 0.10
    knee_y = hip_y + dy          # 椅子已转身：人面朝桌子（+y）
    grey = C.mat("Body", (0.58, 0.58, 0.60), 0.75)
    objs = [C.box("body_torso", (0.345 * H / 1.70, 0.20, b["shoulder_sit"] + 0.06),
                  (CHAIR_X, body_rear + 0.10, seat_top + (b["shoulder_sit"] + 0.06) / 2), grey, bevel=0.03, segments=3)]
    for sx in (-1, 1):
        cx = CHAIR_X + sx * 0.345 * H / 1.70 / 4
        objs.append(C.box("body_thigh", (0.13, thigh, 0.145), (cx, (hip_y + knee_y) / 2, (hip_z + knee_z) / 2), grey, bevel=0.03, segments=3))
        axis = Vector((0.0, knee_y - hip_y, knee_z - hip_z)).normalized()
        objs[-1].rotation_euler = axis.to_track_quat("Y", "Z").to_euler()
        objs.append(C.box("body_shin", (0.105, 0.105, knee_z - 0.06), (cx, knee_y, (knee_z + 0.06) / 2), grey, bevel=0.02, segments=2))
        objs.append(C.box("body_foot", (0.095, 0.255 * H / 1.70, 0.06), (cx, knee_y + 0.07, 0.03), grey, bevel=0.015, segments=2))
    head = C.box("body_head", (0.15, 0.185, 0.22), (CHAIR_X, body_rear + 0.095, hip_z + b["eye_sit"] - 0.02), grey, bevel=0.05, segments=4)
    objs.append(head)
    bpy.context.view_layer.update()
    MANNEQUIN.extend(objs)
    return objs


def clear_body():
    for o in MANNEQUIN:
        bpy.data.objects.remove(o, do_unlink=True)
    MANNEQUIN.clear()


cam = C.add_cam(); C.add_lights((0, 0, 0.8))
C.shoot(cam, (-0.10, 0.40, 0.52), (-1.05, -1.30, 0.62), 3.0, OUT / "V1_corner34.png", res=(1180, 900))
C.shoot(cam, (-0.15, 0.25, 0.46), (0.0, -1.0, 0.03), 2.30, OUT / "V2_front.png", res=(1180, 900))
C.shoot(cam, (0.06, 0.33, 0.50), (0.0, 0.0, 1.0), 3.45, OUT / "V3_plan.png", res=(1240, 940))
C.shoot(cam, (-0.60, 0.02, 0.55), (-0.55, -1.0, 0.35), 1.05, OUT / "V4_knee.png", res=(1000, 900))
build_body(1.70, CUSHION_TOP)
C.shoot(cam, (-0.35, 0.05, 0.60), (-0.85, -1.15, 0.42), 2.20, OUT / "V5_body170_34.png", res=(1120, 940))
clear_body()
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "study_corner.blend"))
(OUT / "study_scene.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

# ---------------------------------------------------------------- profile diagram
# 清场重开：只留椅、人与一块桌板，得到一个不被桌腿/侧柜遮挡的剖面图
bpy.ops.wm.read_factory_settings(use_empty=True)
C.new_scene(res=1180, samples=32, bg=0.62, floor=True)
dmint = C.mat("Mint2", (0.62, 0.76, 0.66), 0.50)
dwhite = C.mat("White2", (0.90, 0.90, 0.89), 0.55)
diag_chair = append(CHAIR); place(diag_chair, CHAIR_X, CHAIR_Y, 0, 0, dmint)
place_rigid(diag_chair, (CHAIR_X, CHAIR_Y), math.pi)
C.box("desk_plate", (1.60, 0.76, 0.04), (DESK_X, DESK_Y, 0.74), dwhite)
C.box("desk_edge_leg", (0.06, 0.06, 0.72), (DESK_X - 0.77, DESK_Y - 0.35, 0.36), dwhite)
build_body(1.70, CUSHION_TOP)
dcam = C.add_cam(); C.add_lights((0, 0, 0.7))
C.shoot(dcam, (-0.42, 0.06, 0.62), (-1.0, 0.0, 0.04), 2.05, OUT / "V6_profile170.png", res=(1180, 900))
print(json.dumps(report, ensure_ascii=False))
print("PASS", all(v for k, v in report["pass"].items() if not k.count(":")))
print("FAIL", [k for k, v in report["pass"].items() if not v])
