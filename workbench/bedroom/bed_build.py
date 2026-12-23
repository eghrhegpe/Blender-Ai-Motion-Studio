"""Bed 01: real-scale platform bed (hard structure + mattress + pillows), editable .blend + evidence.

Run:
  blender -b --factory-startup --python-exit-code 1 -t 4 --python workbench/bedroom/bed_build.py -- out/

Spec (metres, matches the existing nightstand 0.48x0.44/top 0.54 and desk 1.60x0.76/top 0.76):
  mattress 1.50 x 2.00 x 0.22, top 0.505      frame outer 1.60 x 2.10, rail top 0.30
  headboard 1.60 x 0.05, top 0.95             legs 0.06 sq, slats 16 x 0.065
"""
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bed_common as C  # noqa: E402

OUT = Path(sys.argv[-1] if sys.argv[-1] != "--" else "out")
OUT.mkdir(parents=True, exist_ok=True)

W, L = 1.50, 2.00          # mattress
FW, FL = 1.60, 2.10        # frame outer
MT_TOP = 0.505
MT_H = 0.22
RAIL_TOP = 0.30
LEG = 0.06

C.new_scene(res=900, samples=32)
oak = C.mat("Oak", (0.46, 0.29, 0.15), 0.42)
oak_d = C.mat("OakDark", (0.32, 0.19, 0.10), 0.46)
linen = C.mat("Linen", (0.88, 0.86, 0.81), 0.88)
cotton = C.mat("Cotton", (0.80, 0.82, 0.85), 0.92)

parts = {}

# ---------------- legs ----------------
for sx in (-1, 1):
    for sy in (-1, 1):
        x = sx * (FW / 2 - LEG - 0.01)
        y = sy * (FL / 2 - LEG - 0.01)
        parts[f"leg_{'R' if sx > 0 else 'L'}{'F' if sy < 0 else 'B'}"] = C.box(
            f"leg_{sx}_{sy}", (LEG, LEG, RAIL_TOP), (x, y, RAIL_TOP / 2), oak, bevel=0.004)

# ---------------- rails ----------------
for sx in (-1, 1):
    parts[f"side_rail_{'R' if sx > 0 else 'L'}"] = C.box(
        f"side_rail_{sx}", (0.05, FL - 2 * LEG, RAIL_TOP - 0.13),
        (sx * (FW / 2 - 0.025), 0, (RAIL_TOP + 0.13) / 2), oak, bevel=0.003)
for sy in (-1, 1):
    parts[f"end_rail_{'B' if sy > 0 else 'F'}"] = C.box(
        f"end_rail_{sy}", (FW - 2 * LEG, 0.05, RAIL_TOP - 0.13),
        (0, sy * (FL / 2 - 0.025), (RAIL_TOP + 0.13) / 2), oak, bevel=0.003)

# ---------------- slats (16 across, load path mattress -> slats -> rails -> legs) ----------------
N_SLAT = 16
slat_y = np.linspace(-0.88, 0.88, N_SLAT)
for i, y in enumerate(slat_y):
    parts[f"slat_{i:02d}"] = C.box(f"slat_{i:02d}", (W - 0.04, 0.065, 0.02),
                                   (0, float(y), 0.272), oak_d, bevel=0.002)

# ---------------- headboard (panel + two stills + cap) ----------------
HB_Y = FL / 2 + 0.025
parts["headboard"] = C.box("headboard", (FW, 0.05, 0.95), (0, HB_Y, 0.475), oak, bevel=0.006, segments=3)
for sx in (-1, 1):
    parts[f"head_still_{sx}"] = C.box(f"head_still_{sx}", (0.05, 0.07, 0.95),
                                      (sx * (FW / 2 - 0.025), HB_Y + 0.03, 0.475), oak_d, bevel=0.004)
parts["head_cap"] = C.box("head_cap", (FW + 0.02, 0.10, 0.04), (0, HB_Y + 0.02, 0.95), oak_d, bevel=0.006, segments=3)

# ---------------- mattress: subdivided box, hand-shaped top, bevel + subsurf ----------------
me = bpy.data.meshes.new("mattress")
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
for v in bm.verts:
    v.co.x *= W; v.co.y *= L; v.co.z *= MT_H
bm.to_mesh(me); bm.free()
matt = bpy.data.objects.new("mattress", me); C.bpy.context.scene.collection.objects.link(matt)
matt.location = (0, 0, MT_TOP - MT_H / 2)
# pillow-top: gentle bulge peaking at the centre, zero at the perimeter (hand proportional-edit shape)
for v in matt.data.vertices:
    u = abs(v.co.x) / (W / 2); w = abs(v.co.y) / (L / 2)
    if v.co.z > 0:
        v.co.z += 0.012 * (1 - u ** 2) * (1 - w ** 2)
b = matt.modifiers.new("Bevel", "BEVEL"); b.width = 0.05; b.segments = 4; b.limit_method = "ANGLE"
s = matt.modifiers.new("Subsurf", "SUBSURF"); s.levels = 1; s.render_levels = 2
me.materials.append(linen)
parts["mattress"] = matt

# ---------------- pillows: parametric puff (lane C baseline, refined in bed_soft_lanes.py) ----------------
def pillow(name, size, loc, yaw=0.0):
    pw, pl, ph = size
    nu, nv = 28, 18
    verts, faces = [], []
    for side in (1, -1):
        base = len(verts)
        for j in range(nv + 1):
            for i in range(nu + 1):
                u = i / nu * 2 - 1; w = j / nv * 2 - 1
                x = u * pw / 2; y = w * pl / 2
                edge = max(abs(u) ** 6, abs(w) ** 6)
                h = (ph / 2) * (1 - edge) ** 0.55
                verts.append((x, y, side * max(h, 0.0)))
        for j in range(nv):
            for i in range(nu):
                a = base + j * (nu + 1) + i
                f = (a, a + 1, a + nu + 2, a + nu + 1)
                faces.append(f if side > 0 else tuple(reversed(f)))
    m2 = bpy.data.meshes.new(name); m2.from_pydata(verts, [], faces); m2.update()
    ob = bpy.data.objects.new(name, m2); C.bpy.context.scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = (0, 0, yaw)
    sm = ob.modifiers.new("Subsurf", "SUBSURF"); sm.levels = 1; sm.render_levels = 2
    for p in m2.polygons: p.use_smooth = True
    m2.materials.append(cotton)
    return ob


for i, x in enumerate((-0.34, 0.34)):
    parts[f"pillow_{i}"] = pillow(f"pillow_{i}", (0.65, 0.40, 0.14), (x, 0.72, MT_TOP + 0.065))

# ---------------- bookkeeping ----------------
bpy.context.view_layer.update()
info = {"parts": {}}
for name, ob in parts.items():
    st = C.stats(ob)
    info["parts"][name] = st
lo, hi = C.bbox(list(parts.values()))
info["bbox"] = {"min": [round(float(v), 4) for v in lo], "max": [round(float(v), 4) for v in hi],
                "size": [round(float(v), 4) for v in (hi - lo)]}
info["mattress_top"] = MT_TOP
info["rail_top"] = RAIL_TOP
info["slat_count"] = N_SLAT
info["totals"] = {
    "verts": sum(p["verts"] for p in info["parts"].values()),
    "faces": sum(p["faces"] for p in info["parts"].values()),
    "boundary_edges": sum(p["boundary_edges"] for p in info["parts"].values()),
    "nonmanifold_edges": sum(p["nonmanifold_edges"] for p in info["parts"].values()),
}
(OUT / "bed_structure.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bed.blend"))

# ---------------- renders ----------------
cam = C.add_cam(); C.add_lights((0, 0, 0.45))
ctr = (0, 0, 0.42)
C.shoot(cam, ctr, (-1.0, -1.25, 0.55), 2.6, OUT / "bed_34.png")
C.shoot(cam, ctr, (-1.0, -0.06, 0.10), 2.6, OUT / "bed_side.png")
C.shoot(cam, ctr, (-1.0, -0.9, 0.12), 2.6, OUT / "bed_front.png")

wires = [C.wire_copy(ob) for ob in parts.values()]
C.hide(list(parts.values()))
C.shoot(cam, ctr, (-1.0, -1.25, 0.55), 2.6, OUT / "bed_wire.png")
C.show(list(parts.values()))
for w in wires: bpy.data.objects.remove(w, do_unlink=True)

sec = C.section_copy(parts["mattress"], "mattress_section", (0, 0, 0), (1, 0, 0), C.mat("SecMat", (0.55, 0.30, 0.26), 0.7))
sec2 = C.section_copy(parts["side_rail_R"], "rail_section", (0, 0, 0), (1, 0, 0))
sec3 = C.section_copy(parts["headboard"], "hb_section", (0, 0, 0), (1, 0, 0))
C.hide(list(parts.values()))
C.shoot(cam, ctr, (-1.0, -0.06, 0.10), 2.6, OUT / "bed_section.png")
print(json.dumps({"status": "ok", "totals": info["totals"], "bbox": info["bbox"]}, ensure_ascii=False))