"""BRIDGE spike 终局验证：对照实验 + 手工重建桥接带。

要回答三件事：
  1. 我的可定向性 BFS 是否可信（对照：手工环面应为 True；翻转一个面应为 False）
  2. bmesh.ops.bridge_loops 的配对是否导致不可定向（克莱因瓶）
  3. 手工构造桥接带时，哪种配对/绕序能得到可定向且无自相交的环面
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


# ---------------- 对照实验
def manual_torus(nu=12, nv=8, R=1.0, r=0.4):
    bm = bmesh.new()
    grid = [[bm.verts.new(((R + r * __import__("math").cos(2 * __import__("math").pi * j / nv))
                           * __import__("math").cos(2 * __import__("math").pi * i / nu),
                           (R + r * __import__("math").cos(2 * __import__("math").pi * j / nv))
                           * __import__("math").sin(2 * __import__("math").pi * i / nu),
                           r * __import__("math").sin(2 * __import__("math").pi * j / nv)))
             for j in range(nv)] for i in range(nu)]
    for i in range(nu):
        for j in range(nv):
            bm.faces.new((grid[i][j], grid[(i + 1) % nu][j],
                          grid[(i + 1) % nu][(j + 1) % nv], grid[i][(j + 1) % nv]))
    bm.normal_update()
    return bm


step("对照实验")
t = manual_torus()
ctl_torus = orientable(t)
t_stats = stats(t, "manual torus")
t.free()

bm0 = spike.new_tube()
bm0.faces.ensure_lookup_table()
bm0.normal_update()
ctl_tube = orientable(bm0)
bmesh.ops.reverse_faces(bm0, faces=[bm0.faces[0]])
bm0.normal_update()
ctl_flipped = orientable(bm0)
bm0.free()

print("control manual torus orientable:", ctl_torus,
      "| euler", t_stats["euler"], "genus", t_stats["genus"], flush=True)
print("control plain tube orientable:", ctl_tube, flush=True)
print("control tube with 1 flipped face orientable:", ctl_flipped, flush=True)


# ---------------- 桥接带构造
def build_base():
    bm = spike.new_tube()
    up = spike.side_face(bm, ring=4, seg=0)
    n = up.normal.copy()
    tip = spike.extrude_out(bm, up, n * 0.50)
    tip = spike.extrude_out(bm, tip, n * 0.30 + Vector((0, 0, -0.50)))
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()
    low = spike.side_face(bm, ring=1, seg=0)
    bmesh.ops.delete(bm, geom=[low], context="FACES_ONLY")
    bm.normal_update()
    bm.verts.index_update()
    return bm


def ordered_loops(bm):
    """把边界环整理成有序顶点环。"""
    loops = []
    edges = [e for e in bm.edges if e.is_boundary]
    used = set()
    for e in edges:
        if e in used:
            continue
        ring = []
        cur = e
        start_v = e.verts[0]
        v = start_v
        while True:
            ring.append(v)
            used.add(cur)
            nxt = cur.other_vert(v)
            v = nxt
            cand = [x for x in v.link_edges if x.is_boundary and x not in used]
            if not cand:
                break
            cur = cand[0]
        loops.append(ring)
    return loops


def try_band(label, pair="cyclic", wind="fwd"):
    bm = build_base()
    loops = ordered_loops(bm)
    if len(loops) != 2:
        bm.free()
        return dict(label=label, error=f"expected 2 loops, got {len(loops)}")
    # 手臂末端环：离杯壁更远的那条
    def dist(ring):
        return max(v.co.length for v in ring)
    loops.sort(key=dist)
    hole, tip = loops[0], loops[1]
    n = len(tip)
    made = []
    for i in range(n):
        t0, t1 = tip[i], tip[(i + 1) % n]
        if pair == "cyclic":
            h0, h1 = hole[i], hole[(i + 1) % n]
        else:  # reversed
            h0, h1 = hole[(-i) % n], hole[(-i - 1) % n]
        verts = [t0, t1, h1, h0] if wind == "fwd" else [t0, h0, h1, t1]
        try:
            made.append(bm.faces.new(verts))
        except ValueError as exc:
            bm.free()
            return dict(label=label, error=f"face exists: {exc}")
    bm.normal_update()
    ok, c = orientable(bm)
    s = stats(bm, label)
    out = dict(label=label, new_faces=len(made), orientable=ok, orient_conflicts=c,
               boundaries=s["boundaries"], nonmanifold=s["nonmanifold_edges"],
               euler=s["euler"], genus=s["genus"],
               self_intersections=s["self_intersections"],
               degenerate=s["degenerate_faces"])
    bm.free()
    return out


step("手工桥接带")
rows = []
for pair in ("cyclic", "reversed"):
    for wind in ("fwd", "rev"):
        rows.append(try_band(f"manual {pair}/{wind}", pair, wind))

step("bmesh 对照")
bm = build_base()
loops = ordered_loops(bm)
tip_edges = [e for e in bm.edges if e.is_boundary and e.verts[0] in loops[1] and e.verts[1] in loops[1]]
hole_edges = [e for e in bm.edges if e.is_boundary and e.verts[0] in loops[0] and e.verts[1] in loops[0]]
bmesh.ops.bridge_loops(bm, edges=tip_edges + hole_edges)
bm.normal_update()
ok, c = orientable(bm)
s = stats(bm, "bmesh bridge")
rows.append(dict(label="bmesh bridge", new_faces=4, orientable=ok, orient_conflicts=c,
                 boundaries=s["boundaries"], nonmanifold=s["nonmanifold_edges"],
                 euler=s["euler"], genus=s["genus"],
                 self_intersections=s["self_intersections"],
                 degenerate=s["degenerate_faces"]))
bm.free()

print("\n=== VERDICT ===")
keys = ["label", "new_faces", "orientable", "orient_conflicts", "boundaries",
        "nonmanifold", "euler", "genus", "self_intersections", "degenerate"]
print(" | ".join(k[:13].rjust(13) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:13].rjust(13) for k in keys))
