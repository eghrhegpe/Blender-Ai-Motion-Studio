"""BRIDGE spike 补测：去重后的不等顶点数、桥接后法线重算、use_merge 行为。

主 spike 里 S9 的洞用了两个相邻面，边被重复传入导致 ValueError；
本脚本先按边去重，再测 4 vs 6 的真实行为。
"""
import json
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spike import build_mug_like, stats, boundary_loops, step  # noqa: E402

log = {}
rows = []


def dedupe(edges):
    seen = set()
    out = []
    for e in edges:
        key = tuple(sorted((e.verts[0].index, e.verts[1].index)))
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


# ---- A 4 vs 6（去重后）
step("A mismatch deduped")
bm, te, he, _ = build_mug_like(mismatch=True)
bm.verts.index_update()
te, he = dedupe(te), dedupe(he)
log["A_counts"] = dict(tip=len(te), hole=len(he),
                       loops=[len(l) for l in boundary_loops(bm)])
try:
    res = bmesh.ops.bridge_loops(bm, edges=te + he)
    log["A_bmesh"] = dict(ok=True, new_faces=len(res.get("faces", [])))
    bm.normal_update()
    rows.append(stats(bm, "A bmesh 4v6"))
except Exception as exc:  # noqa: BLE001
    log["A_bmesh"] = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
    rows.append(dict(label="A bmesh 4v6", error=log["A_bmesh"]["error"]))
bm.free()

# ---- B 桥接后 recalc_face_normals 能否消除绕序不一致
step("B recalc normals")
bm2, te2, he2, _ = build_mug_like()
bm2.verts.index_update()
te2, he2 = dedupe(te2), dedupe(he2)
bmesh.ops.bridge_loops(bm2, edges=te2 + he2)
bm2.normal_update()
before = stats(bm2, "B before recalc")
bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
bm2.normal_update()
after = stats(bm2, "B after recalc")
rows += [before, after]
log["B"] = dict(before_inconsistent=before["inconsistent_normals"],
                after_inconsistent=after["inconsistent_normals"],
                before_selfint=before["self_intersections"],
                after_selfint=after["self_intersections"],
                euler_after=after["euler"], genus_after=after["genus"])
bm2.free()

# ---- C use_merge / merge_factor 是否影响结果
step("C use_merge")
for kw in ({}, {"use_merge": True}, {"use_merge": True, "merge_factor": 0.5}):
    bm3, te3, he3, _ = build_mug_like()
    bm3.verts.index_update()
    te3, he3 = dedupe(te3), dedupe(he3)
    try:
        res = bmesh.ops.bridge_loops(bm3, edges=te3 + he3, **kw)
        bm3.normal_update()
        s = stats(bm3, f"C {kw or 'default'}")
        s["new_faces"] = len(res.get("faces", []))
        rows.append(s)
    except Exception as exc:  # noqa: BLE001
        rows.append(dict(label=f"C {kw}", error=f"{type(exc).__name__}: {exc}"))
    bm3.free()

# ---- D 桥接顺序（先 tip 后 hole vs 反过来）是否改变几何
step("D order")
def bridge(order):
    bm4, te4, he4, _ = build_mug_like()
    bm4.verts.index_update()
    te4, he4 = dedupe(te4), dedupe(he4)
    edges = te4 + he4 if order == "tip-first" else he4 + te4
    res = bmesh.ops.bridge_loops(bm4, edges=edges)
    bm4.normal_update()
    s = stats(bm4, f"D {order}")
    s["new_faces"] = len(res.get("faces", []))
    bm4.free()
    return s


rows.append(bridge("tip-first"))
rows.append(bridge("hole-first"))

print("\n=== ADDENDUM RESULTS ===")
keys = ["label", "verts", "faces", "components", "boundaries", "nonmanifold_edges",
        "euler", "genus", "self_intersections", "inconsistent_normals", "face_sizes"]
print(" | ".join(k[:11].rjust(11) for k in keys))
for r in rows:
    print(" | ".join(str(r.get(k, "-"))[:11].rjust(11) for k in keys))
print("\n=== ADDENDUM LOG ===")
print(json.dumps(log, ensure_ascii=False, indent=2, default=str))
