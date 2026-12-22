"""BRIDGE spike 终局：把手臂末端转回面对杯壁（真正 U 形杯把），验证桥接是否干净。

配对矩阵已证明：两个环朝向相同时，bmesh 选的循环配对必然得到不可定向曲面（克莱因瓶），
反向配对虽可定向但几何自相交。假设：让手臂末端环与杯壁洞口「面对面」，
自然配对即可同时满足可定向 + 零自相交。
"""
import math
import sys
from collections import deque
from pathlib import Path

import bmesh
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spike  # noqa: E402
from spike import stats, step  # noqa: E402

spike.SEGMENTS = 4
spike.RINGS = 6
spike.RADIUS = 1.6
spike.HEIGHT = 2.0
spike.RING_DZ = spike.HEIGHT / spike.RINGS


def orientable(bm):
    bm.faces.ensure_lookup_table()
    bm.verts.index_update()
    flip = {}
    conflicts = 0
    for start in bm.faces:
        if start.index in flip:
            continue
        flip[start.index] = False
        queue = deque([start])
        while queue:
            f = queue.popleft()
            vs = [v.index for v in f.verts]
            for i in range(len(vs)):
                a, b = vs[i], vs[(i + 1) % len(vs)]
                for g in f.loops[i].edge.link_faces:
                    if g is f:
                        continue
                    gvs = [v.index for v in g.verts]
                    gdir = 0
                    for j in range(len(gvs)):
                        x, y = gvs[j], gvs[(j + 1) % len(gvs)]
                        if (x, y) == (a, b):
                            gdir = 1
                            break
                        if (y, x) == (a, b):
                            gdir = -1
                            break
                    need = (gdir == 1) != flip[f.index]
                    if g.index in flip:
                        if flip[g.index] != need:
                            conflicts += 1
                    else:
                        flip[g.index] = need
                        queue.append(g)
    return conflicts == 0, conflicts


def extrude_turn(bm, face, dist, axis=None, angle=0.0):
    """沿面法向挤出 dist，再绕「旧环质心 + axis」旋转 angle（做出干净拐角）。"""
    n = face.normal.copy()
    pivot = face.calc_center_median()
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts, vec=n * dist)
    if axis is not None and abs(angle) > 1e-9:
        rot = Matrix.Rotation(angle, 3, axis)
        for v in verts:
            v.co = pivot + rot @ (v.co - pivot)
    bmesh.ops.delete(bm, geom=[face], context="FACES_ONLY")
    bm.normal_update()
    tip = None
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMFace) and all(v in verts for v in g.verts):
            tip = g
    if tip is None:
        raise RuntimeError("no tip")
    return tip


def build_u_handle():
    bm = spike.new_tube()
    up = spike.side_face(bm, ring=4, seg=0)
    n = up.normal.copy()
    t = Vector((-n.y, n.x, 0)).normalized()      # 切向轴，绕它转 90° 可让 +n -> -z -> -n
    tip = extrude_turn(bm, up, 0.50)                        # 向外
    tip = extrude_turn(bm, tip, 1.00, axis=t, angle=math.pi / 2)   # 向下
    tip = extrude_turn(bm, tip, 0.35, axis=t, angle=math.pi / 2)   # 折回朝墙
    tip_edges = list(tip.edges)
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()
    low = spike.side_face(bm, ring=1, seg=0)
    hole_edges = list(low.edges)
    bmesh.ops.delete(bm, geom=[low], context="FACES_ONLY")
    bm.normal_update()
    bm.verts.index_update()
    return bm, tip_edges, hole_edges


rows = []
step("U 形杯把：bmesh 桥接")
bm, te, he = build_u_handle()
pre_ok, _ = orientable(bm)
pre = stats(bm, "U pre-bridge")
res = bmesh.ops.bridge_loops(bm, edges=te + he)
bm.normal_update()
ok, c = orientable(bm)
post = stats(bm, "U bridged")
rows.append(dict(label="U bmesh bridge", new_faces=len(res.get("faces", [])),
                 pre_orientable=pre_ok, orientable=ok, conflicts=c,
                 boundaries=post["boundaries"], nonmanifold=post["nonmanifold_edges"],
                 euler=post["euler"], genus=post["genus"],
                 pre_selfint=pre["self_intersections"],
                 self_intersections=post["self_intersections"],
                 degenerate=post["degenerate_faces"]))
bm.free()

step("U 形杯把：twist 扫描")
for tw in (0, 1, 2, 3):
    bm2, te2, he2 = build_u_handle()
    res2 = bmesh.ops.bridge_loops(bm2, edges=te2 + he2, twist_offset=tw)
    bm2.normal_update()
    ok2, c2 = orientable(bm2)
    s2 = stats(bm2, f"U twist={tw}")
    rows.append(dict(label=f"U twist={tw}", new_faces=len(res2.get("faces", [])),
                     pre_orientable=True, orientable=ok2, conflicts=c2,
                     boundaries=s2["boundaries"], nonmanifold=s2["nonmanifold_edges"],
                     euler=s2["euler"], genus=s2["genus"], pre_selfint=0,
                     self_intersections=s2["self_intersections"],
                     degenerate=s2["degenerate_faces"]))
    bm2.free()

print("\n=== U-HANDLE VERDICT ===")
keys = ["label", "new_faces", "pre_orientable", "orientable", "conflicts",
        "boundaries", "nonmanifold", "euler", "genus", "pre_selfint",
        "self_intersections", "degenerate"]
print(" | ".join(k[:13].rjust(13) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:13].rjust(13) for k in keys))
