"""Bed 03: duvet lane comparison (cloth sim vs parametric drape) over the same mattress + pillows.

Two renders over identical furniture: out/duvet_cloth.png and out/duvet_param.png.
Numbers -> out/duvet_lanes.json.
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
W, L, H = 1.50, 2.00, 0.22
TOP = 0.505
DU_W, DU_L = 2.00, 2.30          # finished duvet footprint (hangs 0.25 down each side)

report = {"spec": {"duvet_m": [DU_W, DU_L], "mattress_top": TOP}}


def furniture():
    linen = C.mat("Linen", (0.90, 0.89, 0.85), 0.9)
    cotton = C.mat("Cotton", (0.86, 0.87, 0.89), 0.92)
    C.box("mattress", (W, L, H), (0, 0, TOP - H / 2), linen, bevel=0.05, segments=4, subsurf=1)
    for i, x in enumerate((-0.34, 0.34)):
        C.box(f"pillow_{i}", (0.65, 0.40, 0.16), (x, 0.72, TOP + 0.08), cotton, bevel=0.07, segments=6, subsurf=2)


def duvet_cloth():
    t0 = time.perf_counter()
    nx, ny = 44, 50
    me = bpy.data.meshes.new("duvet_cloth")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=nx, y_segments=ny, size=1.0)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("duvet_cloth", me); bpy.context.scene.collection.objects.link(ob)
    for v in me.vertices:                      # 2.0 x 2.3 sheet
        v.co.x *= DU_W / 2; v.co.y *= DU_L / 2
    ob.location = (0, -0.05, TOP + 0.30)
    me.materials.append(C.mat("Duvet", (0.78, 0.80, 0.84), 0.94))
    cl = ob.modifiers.new("Cloth", "CLOTH")
    cl.settings.quality = 10
    cl.settings.mass = 0.35
    cl.settings.tension_stiffness = 15
    cl.settings.bending_stiffness = 0.8
    cl.settings.air_damping = 2.0
    cl.point_cache.frame_end = 90
    for name in ("mattress", "pillow_0", "pillow_1"):
        cm = bpy.data.objects[name].modifiers.new("Collision", "COLLISION")
        cm.settings.cloth_friction = 60
    scn = bpy.context.scene
    scn.frame_start, scn.frame_end = 1, 90
    scn.frame_set(1)
    for f in range(2, 91):
        scn.frame_set(f)
    bpy.context.view_layer.update()
    sol = ob.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.012
    t = time.perf_counter() - t0
    return ob, t


def duvet_param():
    """Analytic drape: flat over the mattress, rounded roll at the rim, hang with a fold field."""
    t0 = time.perf_counter()
    nx, ny = 60, 68
    half_w, half_l = DU_W / 2, DU_L / 2
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = (i / nx * 2 - 1) * half_w
            y = (j / ny * 2 - 1) * half_l - 0.05
            dx = max(0.0, abs(x) - W / 2) / 0.34
            dy = max(0.0, abs(y) - L / 2) / 0.34
            r = min(1.0, max(dx, dy))
            e = r * r * (3 - 2 * r)                    # smoothstep: flat on top, soft roll at the rim
            z = TOP + 0.02 - 0.30 * e
            # two fold bands, strongest on the hanging skirt, faded on the flat top
            fold = (0.020 * np.sin(x * 9.5 + 0.5) * np.sin(y * 4.4)
                    + 0.008 * np.sin(x * 21.0 + 1.7) * np.sin(y * 12.0))
            z += fold * (0.30 + 0.9 * e)
            verts.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new("duvet_param"); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new("duvet_param", me); bpy.context.scene.collection.objects.link(ob)
    me.materials.append(C.mat("Duvet", (0.78, 0.80, 0.84), 0.94))
    sol = ob.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.012
    sm = ob.modifiers.new("Subsurf", "SUBSURF"); sm.levels = 1; sm.render_levels = 2
    for p in me.polygons: p.use_smooth = True
    t = time.perf_counter() - t0
    return ob, t


def shot(path):
    cam = C.add_cam(); C.add_lights((0, 0, 0.5))
    C.shoot(cam, (0, 0, 0.44), (-0.9, -1.15, 0.55), 2.75, path, res=(1000, 800))


# lane 1
C.new_scene(res=1000, samples=36, bg=0.5)
furniture()
ob1, t1 = duvet_cloth()
st1 = C.stats(ob1); lo, hi = C.bbox([ob1])
report["cloth"] = {**st1, "seconds": round(t1, 1),
                   "size_m": [round(float(v), 3) for v in (hi - lo)],
                   "drop_below_top": round(float(TOP - lo[2]), 3)}
shot(OUT / "duvet_cloth.png")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "duvet_cloth.blend"))

# lane 2
C.new_scene(res=1000, samples=36, bg=0.5)
furniture()
ob2, t2 = duvet_param()
st2 = C.stats(ob2); lo2, hi2 = C.bbox([ob2])
report["param"] = {**st2, "seconds": round(t2, 2),
                   "size_m": [round(float(v), 3) for v in (hi2 - lo2)],
                   "drop_below_top": round(float(TOP - lo2[2]), 3)}
shot(OUT / "duvet_param.png")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "duvet_param.blend"))

(OUT / "duvet_lanes.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False))