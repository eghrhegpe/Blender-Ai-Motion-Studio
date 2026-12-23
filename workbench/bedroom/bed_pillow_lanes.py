"""Bed 02: pillow soft-body lane competition (A hand-shaped / B cloth+pressure / C parametric).

Same footprint (0.65 x 0.40) and same material; the only variable is the modelling
method. Each pillow sits on its own 0.80 x 0.60 stand so the three can be compared
side by side at the same height. Timings/topology -> out/pillow_lanes.json.
"""
import json
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bed_common as C  # noqa: E402

OUT = Path(sys.argv[-1] if sys.argv[-1] != "--" else "out")
OUT.mkdir(parents=True, exist_ok=True)
PW, PL = 0.65, 0.40
TOP = 0.505
C.new_scene(res=1400, samples=40, bg=0.5)
cotton = C.mat("Cotton", (0.87, 0.88, 0.90), 0.92)
stand = C.mat("Stand", (0.80, 0.79, 0.76), 0.85)

for i, x in enumerate((-0.85, 0.0, 0.85)):
    C.box(f"stand_{i}", (0.80, 0.60, 0.06), (x, 0, TOP - 0.03), stand, bevel=0.012, segments=3)
report = {}

# ---------------- A: hand-shaped lens (proportional edit) + Subsurf ----------------
t0 = time.perf_counter()
me = bpy.data.meshes.new("pillow_A")
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=8, use_grid_fill=True)
for v in bm.verts:
    v.co.x *= PW; v.co.y *= PL; v.co.z *= 0.07
bm.to_mesh(me); bm.free()
A = bpy.data.objects.new("pillow_A", me); bpy.context.scene.collection.objects.link(A)
A.location = (-0.85, 0, TOP + 0.035)
for v in A.data.vertices:
    u = abs(v.co.x) / (PW / 2); w = abs(v.co.y) / (PL / 2)
    fall = (1 - u ** 2.2) * (1 - w ** 2.2)
    if v.co.z > 0: v.co.z += 0.050 * fall
    else: v.co.z -= 0.022 * fall
    v.co.x *= 1 - 0.18 * max(0.0, w - 0.35) ** 1.4
    v.co.y *= 1 - 0.18 * max(0.0, u - 0.35) ** 1.4
bv = A.modifiers.new("Bevel", "BEVEL"); bv.width = 0.045; bv.segments = 4; bv.limit_method = "ANGLE"
s = A.modifiers.new("Subsurf", "SUBSURF"); s.levels = 2; s.render_levels = 2
for p in me.polygons: p.use_smooth = True
me.materials.append(cotton)
bpy.context.view_layer.update()
tA = time.perf_counter() - t0

# ---------------- B: cloth + pressure + collision ----------------
t0 = time.perf_counter()
me = bpy.data.meshes.new("pillow_B")
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=8, use_grid_fill=True)
for v in bm.verts:
    v.co.x *= PW; v.co.y *= PL; v.co.z *= 0.035
bm.to_mesh(me); bm.free()
B = bpy.data.objects.new("pillow_B", me); bpy.context.scene.collection.objects.link(B)
B.location = (0, 0, TOP + 0.10)
me.materials.append(cotton)
cl = B.modifiers.new("Cloth", "CLOTH")
cl.settings.quality = 8
cl.settings.mass = 0.25
cl.settings.tension_stiffness = 8
cl.settings.compression_stiffness = 8
cl.settings.shear_stiffness = 5
cl.settings.bending_stiffness = 2.0
cl.settings.use_pressure = True
cl.settings.uniform_pressure_force = 18.0
cl.settings.use_pressure_volume = False
cl.point_cache.frame_end = 110
for ob in (B, bpy.data.objects["stand_1"]):
    cm = ob.modifiers.new("Collision", "COLLISION")
    cm.settings.cloth_friction = 40
scn = bpy.context.scene
scn.frame_start, scn.frame_end = 1, 110
scn.frame_set(1)
for f in range(2, 111):
    scn.frame_set(f)
bpy.context.view_layer.update()
tB = time.perf_counter() - t0

# ---------------- C: parametric lens (u,v -> thickness field, superellipse plan) ----------------
t0 = time.perf_counter()
nu, nv = 56, 36
verts, faces = [], []
for side in (1, -1):
    base = len(verts)
    for j in range(nv + 1):
        for i in range(nu + 1):
            u = i / nu * 2 - 1; w = j / nv * 2 - 1
            h = 0.088 * (1 - abs(u) ** 5) ** 0.40 * (1 - abs(w) ** 5) ** 0.40
            px = np.sign(u) * abs(u) ** 0.60 * PW / 2
            py = np.sign(w) * abs(w) ** 0.60 * PL / 2
            verts.append((px, py, side * max(h, 0.0)))
    for j in range(nv):
        for i in range(nu):
            a = base + j * (nu + 1) + i
            quad = (a, a + 1, a + nu + 2, a + nu + 1)
            faces.append(quad if side > 0 else tuple(reversed(quad)))
meC = bpy.data.meshes.new("pillow_C"); meC.from_pydata(verts, [], faces); meC.update()
# the two shells are generated separately: their rim rings coincide exactly (h=0 on the boundary),
# so welding them is the whole fix - no new pillow algorithm needed
bwm = bmesh.new(); bwm.from_mesh(meC)
bmesh.ops.remove_doubles(bwm, verts=bwm.verts[:], dist=1e-5)
bmesh.ops.recalc_face_normals(bwm, faces=bwm.faces[:])
bwm.to_mesh(meC); bwm.free(); meC.update()
Cm = bpy.data.objects.new("pillow_C", meC); bpy.context.scene.collection.objects.link(Cm)
Cm.location = (0.85, 0, TOP + 0.088)
sm = Cm.modifiers.new("Subsurf", "SUBSURF"); sm.levels = 1; sm.render_levels = 2
for p in meC.polygons: p.use_smooth = True
meC.materials.append(cotton)
bpy.context.view_layer.update()
tC = time.perf_counter() - t0

for ob, t, label in ((A, tA, "A_hand_subdiv"), (B, tB, "B_cloth_pressure"), (Cm, tC, "C_parametric")):
    st = C.stats(ob)
    lo, hi = C.bbox([ob])
    st.update({"lane": label, "seconds": round(t, 2),
               "size_m": [round(float(v), 4) for v in (hi - lo)],
               "height_above_top": round(float(hi[2] - TOP), 4)})
    report[label] = st
(OUT / "pillow_lanes.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

cam = C.add_cam(); C.add_lights((0, 0, 0.55))
ctr = (0, 0, TOP + 0.02)
C.shoot(cam, ctr, (-0.55, -1.0, 0.50), 2.45, OUT / "pillow_lanes.png", res=(1400, 700))

# profile evidence: cut every pillow on the x=0 plane so the shoulder shape is comparable
seccol = C.mat("Sec", (0.45, 0.27, 0.25), 0.75)
for ob in (A, B, Cm):
    C.section_copy(ob, ob.name + "_sec", (0, 0, 0), (1, 0, 0), seccol)
    ob.hide_render = True
C.shoot(cam, ctr, (-0.02, -1.0, 0.12), 2.45, OUT / "pillow_sections.png", res=(1400, 700))
print(json.dumps(report, ensure_ascii=False))