"""调试：干净平壁桥接后，逐条打印绕序冲突的边与两侧面的顶点序/法线。"""
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spike  # noqa: E402
from spike import step  # noqa: E402

spike.SEGMENTS = 4
spike.RINGS = 6
spike.RADIUS = 1.6
spike.HEIGHT = 2.0
spike.RING_DZ = spike.HEIGHT / spike.RINGS

from mathutils import Vector  # noqa: E402


def build(bridge=True):
    bm = spike.new_tube()
    up = spike.side_face(bm, ring=4, seg=0)
    n = up.normal.copy()
    tip = spike.extrude_out(bm, up, n * 0.45)
    tip = spike.extrude_out(bm, tip, n * 0.20 + Vector((0, 0, -0.50)))
    tip = spike.extrude_out(bm, tip, n * -0.35 + Vector((0, 0, -0.50)))
    tip_edges = list(tip.edges)
    bmesh.ops.delete(bm, geom=[tip], context="FACES_ONLY")
    bm.normal_update()
    low = spike.side_face(bm, ring=1, seg=0)
    hole_edges = list(low.edges)
    bmesh.ops.delete(bm, geom=[low], context="FACES_ONLY")
    bm.normal_update()
    bm.verts.index_update()
    new = []
    if bridge:
        res = bmesh.ops.bridge_loops(bm, edges=tip_edges + hole_edges)
        new = res.get("faces", [])
        bm.normal_update()
    return bm, new


def conflicts(bm):
    out = []
    bm.verts.index_update()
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
            out.append((e, f0, f1, d(f0), d(f1)))
    return out


step("build bridged")
bm, new = build()
print("new faces:", [[v.index for v in f.verts] for f in new], flush=True)
print("new normals:", [[round(c, 3) for c in f.normal] for f in new], flush=True)
c = conflicts(bm)
print(f"conflicts before recalc: {len(c)}", flush=True)
for e, f0, f1, d0, d1 in c:
    print("  edge", [v.index for v in e.verts], "d", d0, d1,
          "f0", [v.index for v in f0.verts], [round(x, 2) for x in f0.normal],
          "f1", [v.index for v in f1.verts], [round(x, 2) for x in f1.normal], flush=True)

step("recalc")
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bm.normal_update()
c2 = conflicts(bm)
print(f"conflicts after recalc: {len(c2)}", flush=True)
for e, f0, f1, d0, d1 in c2:
    print("  edge", [v.index for v in e.verts], "d", d0, d1,
          "f0", [v.index for v in f0.verts], [round(x, 2) for x in f0.normal],
          "f1", [v.index for v in f1.verts], [round(x, 2) for x in f1.normal], flush=True)

step("manual flip of new faces")
bm2, new2 = build()
c3 = conflicts(bm2)
bad = {id(f) for _, f0, f1, _, _ in c3 for f in (f0, f1)}
# 逐个翻转冲突面直到无冲突
for _ in range(6):
    cc = conflicts(bm2)
    if not cc:
        break
    e, f0, f1, d0, d1 = cc[0]
    bmesh.ops.reverse_faces(bm2, faces=[f1])
    bm2.normal_update()
print("conflicts after manual fix:", len(conflicts(bm2)), flush=True)
bm2.free()
bm.free()
