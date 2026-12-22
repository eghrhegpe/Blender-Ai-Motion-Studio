"""BRIDGE spike：真正无自相交的桥接几何，验证面绕序与修复方式。

几何：方形筒平壁 -> 手臂纯向外挤出再下移（不折返）-> 末端与下圈洞口桥接。
预期 pre-bridge 自相交为 0。
"""
import sys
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


def conflicts(bm):
    bm.verts.index_update()
    out = []
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        f0, f1 = e.link_faces

        def d(f):
            vs = [v.index for v in f.verts]
            for i, v in enumerate(vs):
                nxt = vs[(i + 1) % len(vs)]
                if (v, nxt) == (e.verts[0].index, e.verts[1].index):
                    return 1
                if (nxt, v) == (e.verts[0].index, e.verts[1].index):
                    return -1
            return 0

        if d(f0) == d(f1):
            out.append((e, f0, f1))
    return out


def build():
    bm = spike.new_tube()
    up = spike.side_face(bm, ring=4, seg=0)
    n = up.normal.copy()
    tip = spike.extrude_out(bm, up, n * 0.50)
    tip = spike.extrude_out(bm, tip, n * 0.30 + Vector((0, 0, -0.50)))
    tip_edges = list(tip.edges)
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()
    low = spike.side_face(bm, ring=1, seg=0)
    hole_edges = list(low.edges)
    bmesh.ops.delete(bm, geom=[low], context="FACES_ONLY")
    bm.normal_update()
    bm.verts.index_update()
    return bm, tip_edges, hole_edges


step("F clean no-fold")
bm, te, he = build()
pre = stats(bm, "F pre-bridge")
res = bmesh.ops.bridge_loops(bm, edges=te + he)
new = res.get("faces", [])
bm.normal_update()
post = stats(bm, "F bridged")
print("pre  self_int:", pre["self_intersections"], "conflicts:", len(conflicts(bm)), flush=True)
print("new faces:", [[v.index for v in f.verts] for f in new], flush=True)
print("new normals:", [[round(c, 2) for c in f.normal] for f in new], flush=True)
print("post self_int:", post["self_intersections"],
      "boundaries:", post["boundaries"], "nonmanifold:", post["nonmanifold_edges"],
      "euler:", post["euler"], "genus:", post["genus"],
      "conflicts:", len(conflicts(bm)), flush=True)
c = conflicts(bm)
for e, f0, f1 in c:
    print("   conflict edge", [v.index for v in e.verts],
          "f0", [v.index for v in f0.verts], [round(x, 2) for x in f0.normal],
          "f1", [v.index for v in f1.verts], [round(x, 2) for x in f1.normal], flush=True)

step("F2 整体翻转新增面")
new_ids = {id(f) for f in new}
bm2, te2, he2 = build()
res2 = bmesh.ops.bridge_loops(bm2, edges=te2 + he2)
new2 = res2.get("faces", [])
bm2.normal_update()
before = len(conflicts(bm2))
bmesh.ops.reverse_faces(bm2, faces=new2)
bm2.normal_update()
after = len(conflicts(bm2))
s2 = stats(bm2, "F2 flipped-new")
print(f"conflicts before flip {before} -> after flip {after}", flush=True)
print("stats:", {k: s2[k] for k in ("boundaries", "nonmanifold_edges", "euler", "genus",
                                    "self_intersections", "inconsistent_normals")}, flush=True)
bm2.free()

step("F3 recalc_face_normals")
bm3, te3, he3 = build()
bmesh.ops.bridge_loops(bm3, edges=te3 + he3)
bm3.normal_update()
b0 = len(conflicts(bm3))
bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces[:])
bm3.normal_update()
b1 = len(conflicts(bm3))
s3 = stats(bm3, "F3 recalced")
print(f"conflicts before recalc {b0} -> after {b1}", flush=True)
print("stats:", {k: s3[k] for k in ("boundaries", "nonmanifold_edges", "euler", "genus",
                                    "self_intersections", "inconsistent_normals")}, flush=True)
bm3.free()
bm.free()
