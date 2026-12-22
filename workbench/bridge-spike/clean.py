"""BRIDGE spike 干净验证：平壁（方形筒）下桥接后的面绕序与 recalc_face_normals 行为。

圆筒版手臂与弯曲杯壁有 6 处自相交，会污染 recalc_face_normals 的判断；
这里改用 4 段方形筒 + 沿面法向挤出，得到 0 自相交的干净基线。
"""
import json
import math
import sys
from pathlib import Path

import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spike  # noqa: E402
from spike import stats, boundary_loops, step  # noqa: E402

spike.SEGMENTS = 4          # 方形筒：侧壁是平面
spike.RINGS = 6
spike.RADIUS = 1.6
spike.HEIGHT = 2.0
spike.RING_DZ = spike.HEIGHT / spike.RINGS

log = {}
rows = []


def build_clean(bridge=True, twist=0):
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
    before = stats(bm, "pre-bridge")
    out = dict(before=before)
    if bridge:
        res = bmesh.ops.bridge_loops(bm, edges=tip_edges + hole_edges, twist_offset=twist)
        bm.normal_update()
        out["new_faces"] = len(res.get("faces", []))
        out["after"] = stats(bm, "bridged")
    return bm, out


step("E clean square tube")
bm, out = build_clean()
rows += [out["before"], out["after"]]
log["E"] = dict(new_faces=out["new_faces"],
                before_selfint=out["before"]["self_intersections"],
                after_selfint=out["after"]["self_intersections"],
                after_inconsistent=out["after"]["inconsistent_normals"],
                after_euler=out["after"]["euler"],
                after_genus=out["after"]["genus"],
                after_boundaries=out["after"]["boundaries"],
                after_nonmanifold=out["after"]["nonmanifold_edges"])

step("E2 recalc on clean mesh")
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bm.normal_update()
recalced = stats(bm, "recalced")
rows.append(recalced)
log["E2"] = dict(inconsistent_after_recalc=recalced["inconsistent_normals"],
                 self_int_after_recalc=recalced["self_intersections"],
                 euler=recalced["euler"], genus=recalced["genus"])
bm.free()

step("E3 flip only the new faces")
bm2, out2 = build_clean()
new_faces = [f for f in bm2.faces if len(f.verts) == 4]
# 找出桥接新增的 4 个面：它们不与原网格共边 -> 用面中心离杯壁距离判断
cand = [f for f in bm2.faces if abs(f.normal.z) < 0.9 and f.calc_area() > 0]
log["E3_candidates"] = len(cand)
bmesh.ops.reverse_faces(bm2, faces=cand)
bm2.normal_update()
flipped = stats(bm2, "flipped-all")
rows.append(flipped)
log["E3"] = dict(inconsistent=flipped["inconsistent_normals"])
bm2.free()

print("\n=== CLEAN RESULTS ===")
keys = ["label", "verts", "faces", "components", "boundaries", "nonmanifold_edges",
        "euler", "genus", "degenerate_faces", "self_intersections",
        "inconsistent_normals", "face_sizes"]
print(" | ".join(k[:11].rjust(11) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:11].rjust(11) for k in keys))
print("\n=== CLEAN LOG ===")
print(json.dumps(log, ensure_ascii=False, indent=2, default=str))
