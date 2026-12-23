"""Bed 04: bedroom assembly — bed (with the winning soft lanes) + the shipped nightstand + desk lamp.

Reuses the real course outputs instead of re-modelling them:
  build/nightstand/output/nightstand/model.blend   (course `nightstand`, 0.48 x 0.44, top 0.54)
  build/lamp/output/dual-axis-lamp/model.blend     (course `dual-axis-lamp`, 0.30 x 0.35)
Assembly rules (gap / contact) are measured and written to out/bedroom_scene.json.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import bed_common as C  # noqa: E402

OUT = Path(sys.argv[-1] if sys.argv[-1] != "--" else "out")
OUT.mkdir(parents=True, exist_ok=True)
NIGHTSTAND = ROOT / "build/nightstand/output/nightstand/model.blend"
LAMP = ROOT / "build/lamp/output/dual-axis-lamp/model.blend"

C.new_scene(res=1200, samples=48, bg=0.45, floor=True)
oak = C.mat("Oak", (0.46, 0.29, 0.15), 0.42)
oak_d = C.mat("OakDark", (0.32, 0.19, 0.10), 0.46)
linen = C.mat("Linen", (0.88, 0.86, 0.81), 0.88)
duvet_mat = C.mat("Duvet", (0.74, 0.77, 0.82), 0.94)

MT_TOP, RAIL_TOP, LEG, FW, FL, W, L = 0.505, 0.30, 0.06, 1.60, 2.10, 1.50, 2.00

# ---- back wall ----
wall = C.box("wall", (4.6, 0.10, 2.6), (0, FL / 2 + 0.30, 1.3), C.mat("Wall", (0.72, 0.71, 0.69), 0.9))

# ---- bed ----
parts = {}
for sx in (-1, 1):
    for sy in (-1, 1):
        parts[f"leg_{sx}_{sy}"] = C.box(f"leg_{sx}_{sy}", (LEG, LEG, RAIL_TOP),
                                        (sx * (FW / 2 - LEG - 0.01), sy * (FL / 2 - LEG - 0.01), RAIL_TOP / 2), oak, bevel=0.004)
for sx in (-1, 1):
    parts[f"rail_{sx}"] = C.box(f"rail_{sx}", (0.05, FL - 2 * LEG, RAIL_TOP - 0.13),
                                (sx * (FW / 2 - 0.025), 0, (RAIL_TOP + 0.13) / 2), oak, bevel=0.003)
for sy in (-1, 1):
    parts[f"end_{sy}"] = C.box(f"end_{sy}", (FW - 2 * LEG, 0.05, RAIL_TOP - 0.13),
                               (0, sy * (FL / 2 - 0.025), (RAIL_TOP + 0.13) / 2), oak, bevel=0.003)
for i, y in enumerate(np.linspace(-0.88, 0.88, 16)):
    parts[f"slat_{i:02d}"] = C.box(f"slat_{i:02d}", (W - 0.04, 0.065, 0.02), (0, float(y), 0.272), oak_d, bevel=0.002)

HB_Y = FL / 2 + 0.025
parts["headboard"] = C.box("headboard", (FW, 0.05, 0.95), (0, HB_Y, 0.475), oak, bevel=0.006, segments=3)
parts["head_cap"] = C.box("head_cap", (FW + 0.02, 0.10, 0.04), (0, HB_Y + 0.02, 0.95), oak_d, bevel=0.006, segments=3)

# mattress (hand-shaped top, same numbers as bed_build.py)
me = bpy.data.meshes.new("mattress"); bm = __import__("bmesh").new()
__import__("bmesh").ops.create_cube(bm, size=1.0)
__import__("bmesh").ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
for v in bm.verts:
    v.co.x *= W; v.co.y *= L; v.co.z *= 0.22
bm.to_mesh(me); bm.free()
matt = bpy.data.objects.new("mattress", me); bpy.context.scene.collection.objects.link(matt)
matt.location = (0, 0, MT_TOP - 0.11)
for v in matt.data.vertices:
    u = abs(v.co.x) / (W / 2); w = abs(v.co.y) / (L / 2)
    if v.co.z > 0: v.co.z += 0.012 * (1 - u ** 2) * (1 - w ** 2)
b = matt.modifiers.new("Bevel", "BEVEL"); b.width = 0.05; b.segments = 4; b.limit_method = "ANGLE"
sm = matt.modifiers.new("Subsurf", "SUBSURF"); sm.levels = 1; sm.render_levels = 2
me.materials.append(linen)
parts["mattress"] = matt

# pillows: parametric lane (winner) at the head
def pillow(name, size, loc):
    pw, pl, ph = size
    nu, nv = 40, 26
    verts, faces = [], []
    for side in (1, -1):
        base = len(verts)
        for j in range(nv + 1):
            for i in range(nu + 1):
                u = i / nu * 2 - 1; w = j / nv * 2 - 1
                h = (ph / 2) * (1 - abs(u) ** 5) ** 0.40 * (1 - abs(w) ** 5) ** 0.40
                verts.append((np.sign(u) * abs(u) ** 0.60 * pw / 2,
                              np.sign(w) * abs(w) ** 0.60 * pl / 2, side * max(h, 0.0)))
        for j in range(nv):
            for i in range(nu):
                a = base + j * (nu + 1) + i
                q = (a, a + 1, a + nu + 2, a + nu + 1)
                faces.append(q if side > 0 else tuple(reversed(q)))
    m2 = bpy.data.meshes.new(name); m2.from_pydata(verts, [], faces); m2.update()
    ob = bpy.data.objects.new(name, m2); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    s2 = ob.modifiers.new("Subsurf", "SUBSURF"); s2.levels = 1; s2.render_levels = 2
    for p in m2.polygons: p.use_smooth = True
    m2.materials.append(linen)
    return ob


for i, x in enumerate((-0.34, 0.34)):
    parts[f"pillow_{i}"] = pillow(f"pillow_{i}", (0.65, 0.40, 0.176), (x, 0.70, MT_TOP + 0.088))

# duvet: cloth lane result baked into a mesh (drape re-simulated here so the scene is self-contained)
nx, ny = 44, 50
dme = bpy.data.meshes.new("duvet")
dbm = __import__("bmesh").new()
__import__("bmesh").ops.create_grid(dbm, x_segments=nx, y_segments=ny, size=1.0)
dbm.to_mesh(dme); dbm.free()
duv = bpy.data.objects.new("duvet", dme); bpy.context.scene.collection.objects.link(duv)
for v in dme.vertices:
    v.co.x *= 1.0; v.co.y *= 1.15
duv.location = (0, -0.05, MT_TOP + 0.30)
dme.materials.append(duvet_mat)
cl = duv.modifiers.new("Cloth", "CLOTH")
cl.settings.quality = 10; cl.settings.mass = 0.35
cl.settings.tension_stiffness = 15; cl.settings.bending_stiffness = 0.8
cl.settings.air_damping = 2.0
cl.point_cache.frame_end = 90
for name in ("mattress",):
    cm = bpy.data.objects[name].modifiers.new("Collision", "COLLISION")
    cm.settings.cloth_friction = 60
scn = bpy.context.scene
scn.frame_start, scn.frame_end = 1, 90
scn.frame_set(1)
for f in range(2, 91):
    scn.frame_set(f)
bpy.context.view_layer.update()
sol = duv.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.012
parts["duvet"] = duv

# ---- append shipped nightstand + desk lamp ----
def append(blend, prefix):
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
        dst.objects = [n for n in src.objects]
    added = [o for o in bpy.data.objects if o not in before]
    for o in added:
        if o.name not in bpy.context.scene.collection.objects:
            bpy.context.scene.collection.objects.link(o)
    return added


ns = append(NIGHTSTAND, "nightstand")
lam = append(LAMP, "lamp")
for o in ns + lam:
    if o.type == "MESH" and not o.data.materials:
        o.data.materials.append(oak)
# place: nightstand right of the bed head, lamp on its top
NS_X, NS_Y = FW / 2 + 0.10 + 0.24, 0.55
for o in ns:
    o.location = (o.location.x + NS_X, o.location.y + NS_Y, o.location.z)
for o in lam:
    o.location = (o.location.x + NS_X, o.location.y + NS_Y + 0.02, o.location.z + 0.54)

bpy.context.view_layer.update()

# ---- assembly contract: gap between nightstand and bed frame, lamp contact ----
def world_bbox(objs):
    lo = np.array([1e9] * 3); hi = np.array([-1e9] * 3)
    for ob in objs:
        if ob.type != "MESH": continue
        m = C.eval_mesh(ob)
        for v in m.vertices:
            p = np.array(ob.matrix_world @ v.co)
            lo = np.minimum(lo, p); hi = np.maximum(hi, p)
        bpy.data.meshes.remove(m)
    return lo, hi


bed_objs = [o for n, o in parts.items() if n != "duvet"]
bed_lo, bed_hi = world_bbox(bed_objs)
duv_lo, duv_hi = world_bbox([parts["duvet"]])
ns_lo, ns_hi = world_bbox([o for o in ns if o.type == "MESH"])
lam_lo, lam_hi = world_bbox([o for o in lam if o.type == "MESH"])
report = {
    "bed_frame": {"min": [round(float(v), 3) for v in bed_lo], "max": [round(float(v), 3) for v in bed_hi]},
    "duvet": {"min": [round(float(v), 3) for v in duv_lo], "max": [round(float(v), 3) for v in duv_hi]},
    "nightstand": {"min": [round(float(v), 3) for v in ns_lo], "max": [round(float(v), 3) for v in ns_hi]},
    "lamp": {"min": [round(float(v), 3) for v in lam_lo], "max": [round(float(v), 3) for v in lam_hi]},
    "gap_frame_to_nightstand_m": round(float(ns_lo[0] - bed_hi[0]), 4),
    "gap_duvet_to_nightstand_m": round(float(ns_lo[0] - duv_hi[0]), 4),
    "lamp_base_minus_nightstand_top_m": round(float(lam_lo[2] - ns_hi[2]), 4),
    "nightstand_top_vs_mattress_top_m": round(float(ns_hi[2] - MT_TOP), 4),
}
report["pass"] = {
    "nightstand_clears_frame": report["gap_frame_to_nightstand_m"] >= 0.05,
    "nightstand_clears_duvet": report["gap_duvet_to_nightstand_m"] >= 0.0,
    "lamp_sits_on_nightstand": abs(report["lamp_base_minus_nightstand_top_m"]) <= 0.005,
    "nightstand_near_mattress_height": abs(report["nightstand_top_vs_mattress_top_m"]) <= 0.10,
}

cam = C.add_cam(); C.add_lights((0, 0, 0.7))
C.shoot(cam, (0.35, 0.25, 0.55), (-1.0, -1.25, 0.55), 3.4, OUT / "bedroom_34.png", res=(1400, 900))
C.shoot(cam, (0.45, 0.55, 0.55), (-0.05, 1.0, 0.30), 3.2, OUT / "bedroom_head.png", res=(1400, 900))
(OUT / "bedroom_scene.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bedroom.blend"))
print(json.dumps(report, ensure_ascii=False))