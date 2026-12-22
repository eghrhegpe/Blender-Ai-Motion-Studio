"""BRIDGE 可行性 spike：在 Blender 5.2 无头模式下实测桥接循环边（第二轮，干净基线）。

第一轮发现两个建模陷阱，本轮已修正：
  * bmesh.ops.extrude_face_region 不会删除原始面 -> 必须手动 FACES_ONLY 删掉，否则 4 条非流形边
  * 沿面所在平面挤出（如 +X 朝向的面沿 -Z 移动）会产生零面积侧面 -> 每次挤出必须带法向分量

统计口径对齐 engine/check.py::topology_stats，自相交复用 engine/topology_math.py。
用法：blender -b --factory-startup --python workbench/bridge-spike/spike.py
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from topology_math import self_intersections  # noqa: E402

SEGMENTS = 16
RINGS = 6
RADIUS = 1.0
HEIGHT = 2.0
RING_DZ = HEIGHT / RINGS


def step(msg):
    print(f"[spike] {msg}", flush=True)


# ---------------------------------------------------------------- 统计
def stats(bm, label):
    """对齐 engine/check.py::topology_stats 的口径，另加法线一致性与亏格。"""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.verts.index_update()

    used = set()
    incidence = {}
    for f in bm.faces:
        vs = [v.index for v in f.verts]
        used.update(vs)
        for a, b in zip(vs, vs[1:] + vs[:1]):
            e = (a, b) if a < b else (b, a)
            incidence[e] = incidence.get(e, 0) + 1
    tris = [[t[0].vert.index, t[1].vert.index, t[2].vert.index]
            for t in bm.calc_loop_triangles()]

    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for t in tris:
        for v in t:
            find(v)
        for a, b in ((t[0], t[1]), (t[1], t[2])):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
    components = len({find(x) for x in used}) if used else 0

    boundary = [e for e, c in incidence.items() if c == 1]
    nonmanifold = sum(1 for c in incidence.values() if c > 2)

    bp = {}

    def bfind(x):
        bp.setdefault(x, x)
        while bp[x] != x:
            bp[x] = bp[bp[x]]
            x = bp[x]
        return x

    degree = {}
    for a, b in boundary:
        bfind(a)
        bfind(b)
        ra, rb = bfind(a), bfind(b)
        if ra != rb:
            bp[rb] = ra
        degree[a] = degree.get(a, 0) + 1
        degree[b] = degree.get(b, 0) + 1
    boundary_not_loops = any(d != 2 for d in degree.values())
    boundaries = len({bfind(x) for x in bp})

    euler = len(used) - len(incidence) + len(bm.faces)

    pts = np.array([list(v.co) for v in bm.verts], float)
    tri = np.array(tris, int) if tris else np.zeros((0, 3), int)
    if len(tri):
        a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
        areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        degenerate = int(np.count_nonzero(areas <= 1e-12))
    else:
        degenerate = 0

    flipped = 0
    for e in bm.edges:
        if len(e.link_faces) == 2:
            f0, f1 = e.link_faces

            def dir_of(f):
                vs = [v.index for v in f.verts]
                for i, v in enumerate(vs):
                    nxt = vs[(i + 1) % len(vs)]
                    if (v, nxt) == (e.verts[0].index, e.verts[1].index):
                        return 1
                    if (nxt, v) == (e.verts[0].index, e.verts[1].index):
                        return -1
                return 0

            if dir_of(f0) == dir_of(f1):
                flipped += 1

    kinds = {}
    for f in bm.faces:
        kinds[len(f.verts)] = kinds.get(len(f.verts), 0) + 1

    genus = None
    if boundaries == 0 and nonmanifold == 0 and components == 1:
        genus = (2 - euler) // 2

    return dict(label=label, verts=len(used), edges=len(incidence), faces=len(bm.faces),
                components=components, boundaries=boundaries,
                boundary_not_loops=boundary_not_loops,
                nonmanifold_edges=nonmanifold, euler=euler, genus=genus,
                degenerate_faces=degenerate,
                self_intersections=self_intersections(pts, tri),
                inconsistent_normals=flipped, face_sizes=kinds)


# ---------------------------------------------------------------- 建模
def new_tube():
    """带上下封盖的竖直圆筒：亏格 0 闭曲面，euler = 2。"""
    bm = bmesh.new()
    rings = []
    for r in range(RINGS + 1):
        z = -HEIGHT / 2 + RING_DZ * r
        rings.append([bm.verts.new((RADIUS * math.cos(2 * math.pi * s / SEGMENTS),
                                    RADIUS * math.sin(2 * math.pi * s / SEGMENTS), z))
                      for s in range(SEGMENTS)])
    for r in range(RINGS):
        for s in range(SEGMENTS):
            bm.faces.new((rings[r][s], rings[r][(s + 1) % SEGMENTS],
                          rings[r + 1][(s + 1) % SEGMENTS], rings[r + 1][s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bm.normal_update()
    return bm


def side_face(bm, ring, seg=0):
    target_z = -HEIGHT / 2 + RING_DZ * (ring + 0.5)
    target_ang = 2 * math.pi * (seg + 0.5) / SEGMENTS
    for f in bm.faces:
        if len(f.verts) != 4:
            continue
        c = f.calc_center_median()
        if abs(c.z - target_z) > 1e-4:
            continue
        ang = math.atan2(c.y, c.x) % (2 * math.pi)
        if abs(ang - target_ang) < 1e-4:
            return f
    raise RuntimeError(f"side face not found ring={ring} seg={seg}")


def extrude_out(bm, face, vec):
    """挤出一个面并删除原始面，保持流形；返回新的末端面。"""
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts, vec=Vector(vec))
    bmesh.ops.delete(bm, geom=[face], context="FACES_ONLY")   # 关键：删掉原始面
    bm.normal_update()
    tip = None
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMFace) and all(v in verts for v in g.verts):
            tip = g
    if tip is None:
        raise RuntimeError("extrude produced no tip face")
    return tip


def boundary_loops(bm):
    """返回边界环（每环是 BMEdge 列表）。"""
    bp = {}

    def find(x):
        bp.setdefault(x, x)
        while bp[x] != x:
            bp[x] = bp[bp[x]]
            x = bp[x]
        return x

    edges = [e for e in bm.edges if e.is_boundary]
    for e in edges:
        a, b = find(e.verts[0].index), find(e.verts[1].index)
        if a != b:
            bp[b] = a
    groups = {}
    for e in edges:
        groups.setdefault(find(e.verts[0].index), []).append(e)
    return list(groups.values())


def build_mug_like(mismatch=False, extra_hole=False):
    """杯把场景：上圈挤出手臂 -> 删末端 -> 下圈开洞 -> 留下两条边界环待桥接。"""
    bm = new_tube()
    tip = extrude_out(bm, side_face(bm, ring=4, seg=0), (0.35, 0, 0))
    tip = extrude_out(bm, tip, (0.10, 0, -0.50))
    tip = extrude_out(bm, tip, (-0.30, 0, -0.50))
    tip_edges = list(tip.edges)
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()

    hole_faces = [side_face(bm, ring=1, seg=0)]
    if mismatch:
        hole_faces.append(side_face(bm, ring=1, seg=1))
    hole_edges = [e for f in hole_faces for e in f.edges]
    bmesh.ops.delete(bm, geom=hole_faces, context="FACES_ONLY")
    bm.normal_update()

    extra = []
    if extra_hole:
        f = side_face(bm, ring=3, seg=8)
        extra = list(f.edges)
        bmesh.ops.delete(bm, geom=[f], context="FACES_ONLY")
        bm.normal_update()
    return bm, tip_edges, hole_edges, extra


def report(rows):
    keys = ["label", "verts", "faces", "components", "boundaries", "nonmanifold_edges",
            "euler", "genus", "degenerate_faces", "self_intersections",
            "inconsistent_normals", "face_sizes"]
    print("\n=== SPIKE RESULTS ===")
    print(" | ".join(k[:11].rjust(11) for k in keys))
    for r in rows:
        print(" | ".join(str(r.get(k, "-"))[:11].rjust(11) for k in keys))


rows = []
log = {}

# ---- S1 基线闭圆筒
step("S1 closed tube")
bm = new_tube()
rows.append(stats(bm, "S1 tube"))

# ---- S2..S4 挤出手臂（应保持闭曲面、euler=2、非流形 0）
step("S2 arm")
tip = extrude_out(bm, side_face(bm, ring=4, seg=0), (0.35, 0, 0))
rows.append(stats(bm, "S2 arm1"))
tip = extrude_out(bm, tip, (0.10, 0, -0.50))
rows.append(stats(bm, "S3 arm2"))
tip = extrude_out(bm, tip, (-0.30, 0, -0.50))
rows.append(stats(bm, "S4 arm3"))

# ---- S5..S6 删末端 + 开洞 -> 两条边界环
step("S5 holes")
tip_edges = list(tip.edges)
bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
bm.normal_update()
rows.append(stats(bm, "S5 -tip"))
lower = side_face(bm, ring=1, seg=0)
hole_edges = list(lower.edges)
bmesh.ops.delete(bm, geom=[lower], context="FACES_ONLY")
bm.normal_update()
rows.append(stats(bm, "S6 -wall"))
log["loops_before_bridge"] = [len(l) for l in boundary_loops(bm)]

# ---- S7 bmesh.ops.bridge_loops
step("S7 bmesh bridge")
log["bridge_loops_doc"] = bmesh.ops.bridge_loops.__doc__
before = len(bm.faces)
try:
    res = bmesh.ops.bridge_loops(bm, edges=tip_edges + hole_edges)
    log["S7"] = dict(new_faces=len(res.get("faces", [])),
                     new_edges=len(res.get("edges", [])),
                     face_delta=len(bm.faces) - before)
    bm.normal_update()
    rows.append(stats(bm, "S7 bridged"))
except Exception as exc:  # noqa: BLE001
    log["S7"] = dict(error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="S7 bridged", error=log["S7"]["error"]))
bm.free()


# ---- S8 bpy.ops.mesh.bridge_edge_loops（编辑模式）对照
def run_operator(mismatch=False, twist=0):
    bm2, te, he, _ = build_mug_like(mismatch=mismatch)
    bm2.verts.index_update()
    want = {tuple(sorted((e.verts[0].index, e.verts[1].index))) for e in te + he}
    me = bpy.data.meshes.new("spike")
    bm2.to_mesh(me)
    bm2.free()
    ob = bpy.data.objects.new("spike", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="EDGE")
    bm3 = bmesh.from_edit_mesh(me)
    bm3.edges.ensure_lookup_table()
    bm3.verts.index_update()
    for e in bm3.edges:
        e.select_set(tuple(sorted((e.verts[0].index, e.verts[1].index))) in want)
    bm3.select_flush_mode()
    bmesh.update_edit_mesh(me)
    out = {}
    try:
        kw = {"twist_offset": twist} if twist else {}
        bpy.ops.mesh.bridge_edge_loops(**kw)
        out["ok"] = True
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    bpy.ops.object.mode_set(mode="OBJECT")
    bm4 = bmesh.new()
    bm4.from_mesh(me)
    bm4.normal_update()
    out["stats"] = stats(bm4, f"op mm={int(mismatch)} tw={twist}")
    bm4.free()
    bpy.data.objects.remove(ob)
    return out


step("S8 operator")
log["S8_operator"] = run_operator()
rows.append(log["S8_operator"]["stats"])

# ---- S9 顶点数不等（4 vs 6）
step("S9 mismatch 4v6")
bm5, te5, he5, _ = build_mug_like(mismatch=True)
log["S9_counts"] = dict(tip=len(te5), hole=len(he5))
try:
    res = bmesh.ops.bridge_loops(bm5, edges=te5 + he5)
    log["S9_bmesh"] = dict(ok=True, new_faces=len(res.get("faces", [])))
    bm5.normal_update()
    rows.append(stats(bm5, "S9 bmesh 4v6"))
except Exception as exc:  # noqa: BLE001
    log["S9_bmesh"] = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="S9 bmesh 4v6", error=log["S9_bmesh"]["error"]))
bm5.free()
log["S9_operator"] = run_operator(mismatch=True)
rows.append(log["S9_operator"]["stats"])


# ---- S10 twist_offset
step("S10 twist")
def run_twist(twist):
    bm6, te6, he6, _ = build_mug_like()
    try:
        res = bmesh.ops.bridge_loops(bm6, edges=te6 + he6, twist_offset=twist)
        bm6.normal_update()
        s = stats(bm6, f"twist={twist}")
        s["new_faces"] = len(res.get("faces", []))
        bm6.free()
        return s
    except Exception as exc:  # noqa: BLE001
        bm6.free()
        return dict(label=f"twist={twist}", error=f"{type(exc).__name__}: {exc}")


for tw in (0, 1, 2):
    rows.append(run_twist(tw))

# ---- S11 三条环（多于两组）时的行为
step("S11 three loops")
bm7, te7, he7, ex7 = build_mug_like(extra_hole=True)
log["S11_loops"] = [len(l) for l in boundary_loops(bm7)]
try:
    res = bmesh.ops.bridge_loops(bm7, edges=te7 + he7 + ex7)
    log["S11"] = dict(ok=True, new_faces=len(res.get("faces", [])))
    bm7.normal_update()
    rows.append(stats(bm7, "S11 3loops"))
except Exception as exc:  # noqa: BLE001
    log["S11"] = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="S11 3loops", error=log["S11"]["error"]))
bm7.free()

# ---- S12 非边界环
step("S12 non-boundary")
bm8 = new_tube()
inner = [e for e in bm8.edges if not e.is_boundary][:8]
try:
    res = bmesh.ops.bridge_loops(bm8, edges=inner)
    log["S12"] = dict(ok=True, new_faces=len(res.get("faces", [])))
    bm8.normal_update()
    rows.append(stats(bm8, "S12 nonbnd"))
except Exception as exc:  # noqa: BLE001
    log["S12"] = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="S12 nonbnd", error=log["S12"]["error"]))
bm8.free()

# ---- S13 单条环（只有一组）时的行为
step("S13 single loop")
bm9, te9, he9, _ = build_mug_like()
try:
    res = bmesh.ops.bridge_loops(bm9, edges=te9)
    log["S13"] = dict(ok=True, new_faces=len(res.get("faces", [])))
    bm9.normal_update()
    rows.append(stats(bm9, "S13 1loop"))
except Exception as exc:  # noqa: BLE001
    log["S13"] = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="S13 1loop", error=log["S13"]["error"]))
bm9.free()

report(rows)
print("\n=== LOG ===")
print(json.dumps(log, ensure_ascii=False, indent=2, default=str))
