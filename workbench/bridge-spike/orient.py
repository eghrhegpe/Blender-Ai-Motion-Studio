"""决定性验证：桥接结果是否可定向（环面 vs 克莱因瓶），以及哪种参数能救回来。

方法：对面做 BFS 定向传播；遇到矛盾即判定不可定向。
同时统计：欧拉数、亏格（可定向时）、自相交数。
"""
import sys
from collections import deque
from pathlib import Path

import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spike  # noqa: E402
from spike import stats, step  # noqa: E402

spike.SEGMENTS = 4
spike.RINGS = 6
spike.RADIUS = 1.6
spike.HEIGHT = 2.0
spike.RING_DZ = spike.HEIGHT / spike.RINGS


def orientable(bm):
    """BFS 传播面朝向；返回 (是否可定向, 矛盾边数, 需要翻转的面数)。"""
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
                for g in f.loops[i].edge.link_faces:   # loops[i].edge 才是 a->b 那条边
                    if g is f:
                        continue
                    gvs = [v.index for v in g.verts]
                    # g 中该边的遍历方向
                    gdir = 0
                    for j in range(len(gvs)):
                        x, y = gvs[j], gvs[(j + 1) % len(gvs)]
                        if (x, y) == (a, b):
                            gdir = 1
                            break
                        if (y, x) == (a, b):
                            gdir = -1
                            break
                    # 一致定向要求 g 与 f 反向遍历该边；f 自身被翻转时要求相反
                    need = (gdir == 1) != flip[f.index]
                    if g.index in flip:
                        if flip[g.index] != need:
                            conflicts += 1
                    else:
                        flip[g.index] = need
                        queue.append(g)
    return conflicts == 0, conflicts, sum(1 for v in flip.values() if v)


def build(tip_down=-0.50, tip_out=0.30):
    bm = spike.new_tube()
    up = spike.side_face(bm, ring=4, seg=0)
    n = up.normal.copy()
    tip = spike.extrude_out(bm, up, n * 0.50)
    tip = spike.extrude_out(bm, tip, n * tip_out + Vector((0, 0, tip_down)))
    tip_edges = list(tip.edges)
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()
    low = spike.side_face(bm, ring=1, seg=0)
    hole_edges = list(low.edges)
    bmesh.ops.delete(bm, geom=[low], context="FACES_ONLY")
    bm.normal_update()
    bm.verts.index_update()
    return bm, tip_edges, hole_edges


def trial(label, **kw):
    bm, te, he = build()
    pre_ok, pre_c, _ = orientable(bm)
    pre = stats(bm, label + " pre")
    args = {k: v for k, v in kw.items() if k in ("twist_offset", "use_pairs", "use_merge",
                                                 "merge_factor", "use_cyclic")}
    edges = te + he
    if kw.get("reverse_hole"):
        edges = te + list(reversed(he))
    if kw.get("reverse_tip"):
        edges = list(reversed(te)) + he
    if kw.get("swap"):
        edges = he + te
    try:
        res = bmesh.ops.bridge_loops(bm, edges=edges, **args)
    except Exception as exc:  # noqa: BLE001
        bm.free()
        return dict(label=label, error=f"{type(exc).__name__}: {exc}")
    bm.normal_update()
    new = res.get("faces", [])
    ok, c, nflip = orientable(bm)
    s = stats(bm, label)
    out = dict(label=label, new_faces=len(new),
               pre_orientable=pre_ok, pre_selfint=pre["self_intersections"],
               orientable=ok, orient_conflicts=c, faces_to_flip=nflip,
               boundaries=s["boundaries"], nonmanifold=s["nonmanifold_edges"],
               euler=s["euler"], genus=s["genus"],
               self_intersections=s["self_intersections"])
    bm.free()
    return out


rows = []
step("G 基线与参数扫描")
rows.append(trial("twist=0"))
for tw in (1, 2, 3):
    rows.append(trial(f"twist={tw}", twist_offset=tw))
rows.append(trial("reverse_hole", reverse_hole=True))
rows.append(trial("reverse_tip", reverse_tip=True))
rows.append(trial("swap", swap=True))
rows.append(trial("use_merge", use_merge=True))
rows.append(trial("use_pairs", use_pairs=True))

print("\n=== ORIENTABILITY ===")
keys = ["label", "new_faces", "pre_orientable", "orientable", "orient_conflicts",
        "faces_to_flip", "boundaries", "nonmanifold", "euler", "genus",
        "pre_selfint", "self_intersections"]
print(" | ".join(k[:12].rjust(12) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:12].rjust(12) for k in keys))
