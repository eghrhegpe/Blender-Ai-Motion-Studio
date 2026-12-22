# -*- coding: utf-8 -*-
"""Route C probe: derive a sock from an existing leg surface (duplicate region + normal offset).

Runs OUTSIDE the replay engine on purpose: the engine has no mesh import, no rectangular
region selection, no Alt+S-style local normal offset and no vertex weights. This probe
measures what Route C would buy us if those existed, using the same leg/foot baseline
(courses/sock-loop/baseline.json) as Route A (courses/sock-loop) and Route B (courses/boot-sole).

Usage:
  blender -b <worktree>/build/sock-loop/preview/output/sock-loop/model.blend \
      --python build/probe/route_c.py -- <worktree>/build/probe
Outputs:
  <out>/route_c_report.json     metrics consumed by tools/compare_routes.py
  <out>/route_c.blend           Leg_R + Sock_C for optional form shots
"""
import bpy, bmesh, json, math, sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(argv[0]) if argv else Path("build/probe")
OUT.mkdir(parents=True, exist_ok=True)

EASE = 0.0015          # garment ease: sock outer surface sits 1.5 mm outside the skin
ANKLE_Z = 0.078
PIVOT = Vector((0.085, 0.022, ANKLE_Z))
SOCK_TOP_Z = 0.400

sock_obj = bpy.data.objects["Sock_R"]

# ---- 0. Route A evaluated sock (MIRROR + SUBSURF + SOLIDIFY applied via depsgraph)
deps = bpy.context.evaluated_depsgraph_get()
me_ev = bpy.data.meshes.new_from_object(sock_obj.evaluated_get(deps))
bm_eval = bmesh.new()
bm_eval.from_mesh(me_ev)
bmesh.ops.delete(bm_eval, geom=[v for v in bm_eval.verts if v.co.x < 0.0], context='VERTS')


def bm_stats(bm_):
    nonmanifold = sum(1 for e in bm_.edges if not e.is_manifold and not e.is_boundary)
    boundary = sum(1 for e in bm_.edges if e.is_boundary)
    tris = sum(1 for f in bm_.faces if len(f.verts) == 3)
    quads = sum(1 for f in bm_.faces if len(f.verts) == 4)
    ngons = sum(1 for f in bm_.faces if len(f.verts) > 4)
    return dict(verts=len(bm_.verts), faces=len(bm_.faces), tris=tris, quads=quads, ngons=ngons,
                nonmanifold_edges=nonmanifold, boundary_edges=boundary)


# ---- 1. "Human" leg surface: Route A base loft shrunk inward by EASE, cuff closed & extended.
bm = bmesh.new()
bm.from_mesh(sock_obj.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
route_a_base = bm_stats(bm)
leg = bm.copy()
leg.normal_update()
for v in leg.verts:
    v.co -= v.normal * EASE


def boundary_loops(bm_):
    seen, loops = set(), []
    for e in bm_.edges:
        if not e.is_boundary or e in seen:
            continue
        loop, stack = [], [e]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            loop.append(cur)
            for v in cur.verts:
                for nxt in v.link_edges:
                    if nxt.is_boundary and nxt not in seen:
                        stack.append(nxt)
        loops.append(loop)
    return loops


def ring_sorted(lp, cx, cy):
    vs = []
    for e in lp:
        for v in e.verts:
            if v not in vs:
                vs.append(v)
    vs.sort(key=lambda v: math.atan2(v.co.y - cy, v.co.x - cx))
    return vs


loops = boundary_loops(leg)
assert len(loops) == 1, f"expected 1 open loop on shrunk sock shell, got {len(loops)}"
prev = ring_sorted(loops[0], PIVOT.x, PIVOT.y)
leg.normal_update()
for dz, grow in ((0.02, 1.04), (0.04, 1.06), (0.06, 1.04)):
    ret = bmesh.ops.extrude_edge_only(leg, edges=[e for e in leg.edges if e.verts[0] in prev and e.verts[1] in prev])
    new_verts = [ele for ele in ret["geom"] if isinstance(ele, bmesh.types.BMVert)]
    for v in new_verts:
        v.co.z += dz
        v.co.x = PIVOT.x + (v.co.x - PIVOT.x) * grow
        v.co.y = PIVOT.y + (v.co.y - PIVOT.y) * grow
    prev = new_verts
leg.faces.new(prev)          # close the top of the leg (knee end)
leg.normal_update()
bmesh.ops.recalc_face_normals(leg, faces=leg.faces)

# smooth the leg exactly like the sock is smoothed: one Catmull-Clark level (SUBSURF 1)
me_leg = bpy.data.meshes.new("Leg_coarse")
leg.to_mesh(me_leg)
leg_coarse_obj = bpy.data.objects.new("Leg_coarse", me_leg)
bpy.context.scene.collection.objects.link(leg_coarse_obj)
mod = leg_coarse_obj.modifiers.new("Subsurf", 'SUBSURF')
mod.levels = 1
bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
me_leg_s = bpy.data.meshes.new_from_object(leg_coarse_obj.evaluated_get(deps))
leg_s = bmesh.new()
leg_s.from_mesh(me_leg_s)
leg_s.normal_update()
bmesh.ops.recalc_face_normals(leg_s, faces=leg_s.faces)

# ---- 2. Route C: duplicate leg faces from sole to sock top, then Alt+S style normal offset.
leg_s.faces.ensure_lookup_table()
region = [f for f in leg_s.faces if 0.005 < f.calc_center_median().z <= SOCK_TOP_Z + 1e-6]
sock_c = bmesh.new()
vmap = {}
for f in region:
    vs = []
    for v in f.verts:
        nv = vmap.get(v)
        if nv is None:
            nv = sock_c.verts.new(v.co.copy())
            vmap[v] = nv
        vs.append(nv)
    sock_c.faces.new(vs)
sock_c.normal_update()
tree_leg_rest = BVHTree.FromBMesh(leg_s)


def signed_dist(tree, p):
    loc, nor, idx, dist = tree.find_nearest(p)
    if loc is None:
        return None
    sign = 1.0 if (p - loc).dot(nor) >= 0 else -1.0
    return sign * dist


fit_vals = []
for v in sock_c.verts:
    v.co += v.normal * EASE
    fit_vals.append(signed_dist(tree_leg_rest, v.co))
sock_c.normal_update()

# ---- 3. Fresh scene with Leg_R + Sock_C
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)


def obj_from_bm(name, bm_, color):
    bm_.normal_update()
    me = bpy.data.meshes.new(name)
    bm_.to_mesh(me)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    mat = bpy.data.materials.new("M_" + name)
    mat.diffuse_color = (*color, 1.0)
    me.materials.append(mat)
    return ob


leg_obj = obj_from_bm("Leg_R", leg_s, (0.85, 0.62, 0.52))
sock_c_obj = obj_from_bm("Sock_C", sock_c, (0.92, 0.90, 0.86))


# ---- 4. Bend test: rotate everything below the ankle by theta about the ankle pivot.
def bend_bm(bm_, theta):
    c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
    for v in bm_.verts:
        if v.co.z < PIVOT.z:
            p = v.co - PIVOT
            v.co = Vector((v.co.x, PIVOT.y + p.y * c - p.z * s, PIVOT.z + p.y * s + p.z * c))


def bend_row(label, bm_sock_src, theta):
    leg_t = leg_s.copy()
    bend_bm(leg_t, theta)
    leg_t.normal_update()
    bmesh.ops.recalc_face_normals(leg_t, faces=leg_t.faces)
    tree = BVHTree.FromBMesh(leg_t)
    src = bm_sock_src.copy()
    bend_bm(src, theta)
    ds = [d for d in (signed_dist(tree, v.co) for v in src.verts) if d is not None]
    row = dict(route=label, angle=theta, verts=len(ds),
               inside=sum(1 for d in ds if d < 0),
               min_signed=round(min(ds), 5), max_signed=round(max(ds), 5),
               mean_signed=round(sum(ds) / len(ds), 5))
    leg_t.free()
    src.free()
    return row


bend = []
for theta in (0, 15, -15, 30, -30):
    bend.append(bend_row("A", bm_eval, theta))
    bend.append(bend_row("C", sock_c, theta))

report = {
    "name": "Route C 人体衍生探针（引擎外 Blender 探针，非课程重放）",
    "ease_m": EASE,
    "leg_source": "Route A 袜筒放样面沿法线内缩 1.5 mm、封口并向上延伸 + SUBSURF 1 级（本仓库资产库无人体腿脚基础网格）",
    "route_a_base": route_a_base,
    "route_a_evaluated": bm_stats(bm_eval),
    "route_c_shell": bm_stats(sock_c),
    "leg_mesh": bm_stats(leg_s),
    "fit_route_c": dict(verts=len(fit_vals), min_signed=round(min(fit_vals), 5),
                        max_signed=round(max(fit_vals), 5),
                        mean_signed=round(sum(fit_vals) / len(fit_vals), 5)),
    "bend": bend,
    "engine_gaps": [
        "无外部网格/人体导入：课程首步必须是 ADD/CYL/TOR/CIRC",
        "FACE/EDGE/VERT 选择只有法线方向 + near 单点/多点，没有区域框选（无法一次选走脚部 208 面）",
        "无 Alt+S 沿局部法线偏移（只有 PROPORTIONAL PG/PS/SOFT、TS 球形化、SOLIDIFY）",
        "无顶点权重/骨架/绑定：权重继承与蒙皮变形无法在课程内验证",
    ],
}
(OUT / "route_c_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "route_c.blend"))
print("ROUTE_C_OK", json.dumps({k: report[k] for k in ("route_a_base", "route_a_evaluated", "route_c_shell", "leg_mesh", "fit_route_c")}, ensure_ascii=False))
for r in bend:
    print("BEND", json.dumps(r))