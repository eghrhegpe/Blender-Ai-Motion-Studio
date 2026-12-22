"""BRIDGE spike：枚举 4-环对 4-环的全部 8 种配对（4 偏移 × 2 方向），
逐个报告可定向性与自相交数，确定哪种配对能同时满足「可定向 + 无自相交」。
"""
import math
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
    loops = []
    used = set()
    for e in [x for x in bm.edges if x.is_boundary]:
        if e in used:
            continue
        ring = []
        cur = e
        v = e.verts[0]
        while True:
            ring.append(v)
            used.add(cur)
            v = cur.other_vert(v)
            cand = [x for x in v.link_edges if x.is_boundary and x not in used]
            if not cand:
                break
            cur = cand[0]
        loops.append(ring)
    return loops


def build_band(offset, direction, wind):
    bm = build_base()
    loops = ordered_loops(bm)
    loops.sort(key=lambda r: max(v.co.length for v in r))
    hole, tip = loops[0], loops[1]
    n = len(tip)
    made = []
    for i in range(n):
        t0, t1 = tip[i], tip[(i + 1) % n]
        j = (i + offset) % n
        k = (i + 1 + offset) % n
        if direction == "rev":
            j, k = (-(i + offset)) % n, (-(i + 1 + offset)) % n
        h0, h1 = hole[j], hole[k]
        verts = [t0, t1, h1, h0] if wind == "fwd" else [t0, h0, h1, t1]
        try:
            made.append(bm.faces.new(verts))
        except ValueError:
            bm.free()
            return None
    bm.normal_update()
    ok, c = orientable(bm)
    s = stats(bm, f"off{offset} {direction} {wind}")
    out = dict(label=f"off={offset} dir={direction} wind={wind}",
               orientable=ok, conflicts=c,
               boundaries=s["boundaries"], nonmanifold=s["nonmanifold_edges"],
               euler=s["euler"], self_intersections=s["self_intersections"],
               degenerate=s["degenerate_faces"])
    bm.free()
    return out


step("枚举配对")
rows = []
for direction in ("fwd", "rev"):
    for offset in range(4):
        for wind in ("fwd", "rev"):
            r = build_band(offset, direction, wind)
            if r:
                rows.append(r)

print("\n=== PAIRING MATRIX ===")
keys = ["label", "orientable", "conflicts", "boundaries", "nonmanifold",
        "euler", "self_intersections", "degenerate"]
print(" | ".join(k[:14].rjust(14) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:14].rjust(14) for k in keys))

good = [r for r in rows if r["orientable"] and r["self_intersections"] == 0
        and r["boundaries"] == 0 and r["nonmanifold"] == 0]
print(f"\n可用配对数: {len(good)} / {len(rows)}")
for r in good:
    print("  OK ->", r["label"], "euler", r["euler"])
