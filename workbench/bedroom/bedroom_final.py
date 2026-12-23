"""Bed 05: bedroom final — baked duvet, fair collision set, procedural wood/linen materials.

Changes over Bed 04 (bedroom_scene.py, kept as the assembly demo):
  * the duvet collides with the mattress *and* both pillows (same condition as the winning lane)
  * the cloth result is baked into a static mesh, so opening the .blend never re-simulates
  * wood grain follows each part's long axis (three Object-space mappings), linen/duvet get
    micro-normal + sheen instead of flat Principled colours
  * the duvet gets a stitched rim (boundary loop -> bevelled curve) instead of a flat cut edge
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import bed_common as C  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(next((a for a in ARGS if not a.startswith("--")), "out"))
OUT.mkdir(parents=True, exist_ok=True)
NIGHTSTAND = ROOT / "build/nightstand/output/nightstand/model.blend"
LAMP = ROOT / "build/lamp/output/dual-axis-lamp/model.blend"

QUICK = "--quick" in sys.argv
C.new_scene(res=880 if QUICK else 1300, samples=28 if QUICK else 72, bg=0.26, floor=True)
MT_TOP, RAIL_TOP, LEG, FW, FL, W, L = 0.505, 0.30, 0.06, 1.60, 2.10, 1.50, 2.00


def wsock(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def wood(name, axis, dark=(0.40, 0.27, 0.15), light=(0.53, 0.38, 0.23)):
    """Oak: broad tonal variation plus fine streaks as bump, both stretched along ``axis``."""
    grain = {"X": (0.06, 55.0, 55.0), "Y": (55.0, 0.06, 55.0), "Z": (55.0, 55.0, 0.06)}[axis]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    wsock(b, "Roughness", 0.46); wsock(b, "Specular IOR Level", 0.38)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = grain
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    tone = nt.nodes.new("ShaderNodeTexNoise")
    tone.inputs["Scale"].default_value = 0.55; tone.inputs["Detail"].default_value = 2.0
    nt.links.new(mp.outputs["Vector"], tone.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.34; ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.68; ramp.color_ramp.elements[1].color = (*light, 1)
    nt.links.new(tone.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])

    streak = nt.nodes.new("ShaderNodeTexNoise")     # thin grain lines: bump only, never colour
    streak.inputs["Scale"].default_value = 7.0; streak.inputs["Detail"].default_value = 5.0
    nt.links.new(mp.outputs["Vector"], streak.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.22
    nt.links.new(streak.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def fabric(name, rgb, rough=0.94, sheen=0.55, bump_scale=260.0, bump_strength=0.14, quilt=0.0, slub=0.0):
    """Linen/cotton: micro-normal + sheen, no texture files needed."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    wsock(b, "Base Color", (*rgb, 1)); wsock(b, "Roughness", rough)
    wsock(b, "Sheen Weight", sheen); wsock(b, "Sheen Roughness", 0.35)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = bump_scale
    nz.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = bump_strength
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if slub:                                   # 2-4 cm slub so linen reads at close range
        sl = nt.nodes.new("ShaderNodeTexNoise"); sl.inputs["Scale"].default_value = 26.0
        sl.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], sl.inputs["Vector"])
        sb = nt.nodes.new("ShaderNodeBump"); sb.inputs["Strength"].default_value = slub
        nt.links.new(sl.outputs["Fac"], sb.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], sb.inputs["Normal"])
        nt.links.new(sb.outputs["Normal"], b.inputs["Normal"])
    if quilt:                                  # baffle-box quilting: soft grid, bump only
        ck = nt.nodes.new("ShaderNodeTexChecker")
        ck.inputs["Scale"].default_value = quilt
        nt.links.new(tc.outputs["Object"], ck.inputs["Vector"])
        qb = nt.nodes.new("ShaderNodeBump"); qb.inputs["Strength"].default_value = 0.5
        if "Distance" in qb.inputs: qb.inputs["Distance"].default_value = 0.02
        nt.links.new(ck.outputs["Fac"], qb.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], qb.inputs["Normal"])
        nt.links.new(qb.outputs["Normal"], b.inputs["Normal"])
    return m


oakY = wood("OakY", "Y"); oakX = wood("OakX", "X"); oakZ = wood("OakZ", "Z")
linen = fabric("Linen", (0.94, 0.94, 0.92), 0.95, 0.45, slub=0.3)
cotton = fabric("Cotton", (0.93, 0.93, 0.91), 0.94, 0.6, slub=0.25)
duvet_mat = fabric("Duvet", (0.58, 0.52, 0.44), 0.97, 0.7, quilt=2.6, slub=0.3)

C.box("wall", (4.6, 0.10, 2.6), (0, FL / 2 + 0.30, 1.3),
      fabric("Wall", (0.70, 0.69, 0.67), 0.95, 0.2, 120, 0.05))
C.plane(bpy.data.meshes.new("Rug"), 3.4, (0.3, -0.4, 0.001),
        fabric("Rug", (0.55, 0.53, 0.50), 0.98, 0.7, 90, 0.25))

parts = {}
for sx in (-1, 1):
    for sy in (-1, 1):
        parts[f"leg_{sx}_{sy}"] = C.box(f"leg_{sx}_{sy}", (LEG, LEG, RAIL_TOP),
                                        (sx * (FW / 2 - LEG - 0.01), sy * (FL / 2 - LEG - 0.01),
                                         RAIL_TOP / 2), oakZ, bevel=0.004)
for sx in (-1, 1):
    parts[f"rail_{sx}"] = C.box(f"rail_{sx}", (0.05, FL - 2 * LEG, RAIL_TOP - 0.13),
                                (sx * (FW / 2 - 0.025), 0, (RAIL_TOP + 0.13) / 2), oakY, bevel=0.003)
for sy in (-1, 1):
    parts[f"end_{sy}"] = C.box(f"end_{sy}", (FW - 2 * LEG, 0.05, RAIL_TOP - 0.13),
                               (0, sy * (FL / 2 - 0.025), (RAIL_TOP + 0.13) / 2), oakX, bevel=0.003)
for i, y in enumerate(np.linspace(-0.88, 0.88, 16)):
    parts[f"slat_{i:02d}"] = C.box(f"slat_{i:02d}", (W - 0.04, 0.065, 0.02),
                                   (0, float(y), 0.272), oakX, bevel=0.002)

HB_Y = FL / 2 + 0.025
parts["headboard"] = C.box("headboard", (FW, 0.05, 0.95), (0, HB_Y, 0.475), oakX, bevel=0.006, segments=3)
parts["head_cap"] = C.box("head_cap", (FW + 0.02, 0.10, 0.04), (0, HB_Y + 0.02, 0.95), oakX, bevel=0.006, segments=3)

me = bpy.data.meshes.new("mattress")
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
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
    bwm = bmesh.new(); bwm.from_mesh(m2)          # weld the shared rim -> closed shell
    bmesh.ops.remove_doubles(bwm, verts=bwm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bwm, faces=bwm.faces[:])
    bwm.to_mesh(m2); bwm.free(); m2.update()
    ob = bpy.data.objects.new(name, m2); bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    tex = bpy.data.textures.new(f"{name}_wrinkle", "CLOUDS")
    tex.noise_scale = 0.085; tex.noise_depth = 2
    dp = ob.modifiers.new("Wrinkle", "DISPLACE"); dp.texture = tex
    dp.strength = 0.012; dp.mid_level = 0.5; dp.direction = "NORMAL"
    s2 = ob.modifiers.new("Subsurf", "SUBSURF"); s2.levels = 1; s2.render_levels = 2
    for p in m2.polygons: p.use_smooth = True
    m2.materials.append(cotton)
    rim = [v.co.copy() for v in m2.vertices if abs(v.co.z) < 1e-4]
    rim.sort(key=lambda c: math.atan2(c.y, c.x))     # sewn edge: a piping ring around the rim
    if len(rim) > 8:
        cu = bpy.data.curves.new(f"{name}_seam", "CURVE"); cu.dimensions = "3D"
        cu.bevel_depth = 0.0055; cu.bevel_resolution = 3
        sp = cu.splines.new("POLY"); sp.points.add(len(rim))
        for i, c in enumerate(rim + [rim[0]]):
            sp.points[i].co = (c.x, c.y, c.z, 1.0)
        cu.use_fill_caps = True
        so = bpy.data.objects.new(f"{name}_seam", cu)
        bpy.context.scene.collection.objects.link(so)
        so.location = loc
        cu.materials.append(fabric(f"{name}_piping", (0.90, 0.90, 0.88), 0.9, 0.5, slub=0.2))
    return ob


for i, x in enumerate((-0.34, 0.34)):
    parts[f"pillow_{i}"] = pillow(f"pillow_{i}", (0.65, 0.40, 0.176), (x, 0.70, MT_TOP + 0.088))
    # a closed zero-thickness shell pinched the cloth, so the colliders are solid boxes ~5 mm proud
    col = C.box(f"pillow_col_{i}", (0.66, 0.41, 0.185), (x, 0.70, MT_TOP + 0.0925),
                cotton, bevel=0.02, segments=2)
    col.hide_render = True
    col.modifiers.new("Collision", "COLLISION").settings.cloth_friction = 30

# duvet: cloth over mattress + both pillows, then baked into a static mesh
nx, ny = 44, 50
dme = bpy.data.meshes.new("duvet")
dbm = bmesh.new(); bmesh.ops.create_grid(dbm, x_segments=nx, y_segments=ny, size=1.0)
dbm.to_mesh(dme); dbm.free()
duv = bpy.data.objects.new("duvet", dme); bpy.context.scene.collection.objects.link(duv)
for v in dme.vertices:
    v.co.x *= 1.05; v.co.y *= 0.80       # 2.10 x 1.60 before the ~10% sim shrink
duv.location = (0, -0.50, MT_TOP + 0.26)
dme.materials.append(duvet_mat)
cl = duv.modifiers.new("Cloth", "CLOTH")
cl.settings.quality = 10; cl.settings.mass = 0.35
cl.settings.tension_stiffness = 15; cl.settings.bending_stiffness = 0.8
cl.settings.air_damping = 2.0
cl.point_cache.frame_end = 120
bpy.data.objects["mattress"].modifiers.new("Collision", "COLLISION").settings.cloth_friction = 30
scn = bpy.context.scene
scn.frame_start, scn.frame_end = 1, 120
scn.frame_set(1)
for f in range(2, 121):
    scn.frame_set(f)
bpy.context.view_layer.update()

# boundary loop of the draped sheet -> stitched rim (read before thickness is baked in)
sheet = C.eval_mesh(duv)
wsurf = duv.matrix_world
bwm = bmesh.new(); bwm.from_mesh(sheet)
bound = [e for e in bwm.edges if len(e.link_faces) == 1]
loop = []
if bound:
    adj = {}
    for e in bound:
        a, b2 = e.verts
        adj.setdefault(a.index, []).append(b2.index)
        adj.setdefault(b2.index, []).append(a.index)
    start = min(adj); cur = start; prev = None; pts = [start]
    while len(pts) < 20000:
        nxt = [n for n in adj[cur] if n != prev]
        if not nxt: break
        prev, cur = cur, nxt[0]
        if cur == start: break
        pts.append(cur)
    idx = {v.index: v for v in bwm.verts}
    loop = [tuple(wsurf @ idx[i].co) for i in pts if i in idx]
bwm.free(); bpy.data.meshes.remove(sheet)

# loft: the duvet is thin at the seam and ~5.5 cm thick in the middle (a flat solidify reads as tofu)
if loop:
    loc = duv.location
    ring = np.array([[p[0] - loc.x, p[1] - loc.y] for p in loop] + [[loop[0][0] - loc.x, loop[0][1] - loc.y]])
    a0, a1 = ring[:-1], ring[1:]
    seg = a1 - a0; seg_len2 = (seg ** 2).sum(1)


    def dist_to_rim(vx, vy):
        ap = np.array([vx, vy]) - a0
        t = np.clip((ap * seg).sum(1) / np.maximum(seg_len2, 1e-9), 0.0, 1.0)
        d = ap - seg * t[:, None]
        return float(np.sqrt((d ** 2).sum(1)).min())


    for v in duv.data.vertices:
        d = dist_to_rim(v.co.x, v.co.y)
        t = min(1.0, max(0.0, (d - 0.02) / 0.30))
        bump = t * t * (3 - 2 * t)
        ripple = 0.006 * math.sin(v.co.x / 0.42 * 6.283) * math.sin(v.co.y / 0.60 * 6.283)
        v.co.z += 0.055 * bump + ripple * bump

if loop:
    cu = bpy.data.curves.new("duvet_hem", "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = 0.007; cu.bevel_resolution = 3; cu.use_fill_caps = True
    sp = cu.splines.new("POLY"); sp.points.add(len(loop) - 1)
    for i, p2 in enumerate(loop[:len(sp.points)]):
        sp.points[i].co = (p2[0], p2[1], p2[2] + 0.030, 1.0)
    hem = bpy.data.objects.new("duvet_hem", cu); bpy.context.scene.collection.objects.link(hem)
    hem.data.materials.append(fabric("Hem", (0.50, 0.45, 0.38), 0.95, 0.6, slub=0.2))

sol = duv.modifiers.new("Solidify", "SOLIDIFY")
sol.thickness = 0.022; sol.offset = 1.0      # fabric thickness on top of the loft
sm2 = duv.modifiers.new("Subsurf", "SUBSURF"); sm2.levels = 1
baked = C.eval_mesh(duv)                 # solidify included: closed, static, no re-simulation
for m in list(duv.modifiers): duv.modifiers.remove(m)
duv.data = baked
baked.materials.clear(); baked.materials.append(duvet_mat)
parts["duvet"] = duv

def append(blend):
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
        dst.objects = [n for n in src.objects]
    return [o for o in bpy.data.objects if o not in before]


ns = append(NIGHTSTAND); lam = append(LAMP)
for o in ns + lam:
    if o.name not in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.link(o)
    if o.type == "MESH":
        o.data.materials.clear(); o.data.materials.append(oakX)
NS_X, NS_Y = FW / 2 + 0.14 + 0.24, 0.55   # +4 cm: the lofted duvet needed the clearance
for o in ns:
    o.location = (o.location.x + NS_X, o.location.y + NS_Y, o.location.z)
for o in lam:
    o.location = (o.location.x + NS_X, o.location.y + NS_Y + 0.02, o.location.z + 0.54)

ld = bpy.data.lights.new("LampHead", "AREA"); ld.energy = 6.0; ld.size = 0.10
ld.color = (1.0, 0.78, 0.55)
lo = bpy.data.objects.new("LampHead", ld); bpy.context.scene.collection.objects.link(lo)
lo.location = (NS_X + 0.05, NS_Y + 0.05, 0.90)

bpy.context.view_layer.update()

mm = {"duvet_baked": True,
      "collision_objects": ["mattress", "pillow_col_0", "pillow_col_1"],
      "cloth_frames": 120,
      "sheet_boundary_points": len(loop),
      "loft_m": 0.055,
      "nightstand_x": NS_X,
      "duvet_stats": C.stats(parts["duvet"])}
dlo, dhi = C.bbox([parts["duvet"]])
mm["duvet_bbox"] = {"min": [round(float(v), 3) for v in dlo],
                    "max": [round(float(v), 3) for v in dhi]}
ns_lo, _ns_hi = C.bbox(ns)
mm["gap_duvet_to_nightstand_m"] = round(float(ns_lo[0] - mm["duvet_bbox"]["max"][0]), 4)
(OUT / "bedroom_final.json").write_text(json.dumps(mm, indent=2), encoding="utf-8")

bpy.context.scene.view_settings.exposure = -0.35
cam = C.add_cam(); C.add_lights((0, 0, 0.7), energy=0.75, sun=2.6)
C.shoot(cam, (0.30, 0.20, 0.50), (-1.05, -1.30, 0.42), 3.1, OUT / ("bedroom_hero_q.png" if QUICK else "bedroom_hero.png"), res=(880, 560) if QUICK else (1500, 950))
C.shoot(cam, (0.10, 0.42, 0.62), (-0.55, -1.0, 0.40), 1.75, OUT / "bedroom_bedding.png", res=(1400, 900))
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "bedroom.blend"))
print(json.dumps(mm, ensure_ascii=False))