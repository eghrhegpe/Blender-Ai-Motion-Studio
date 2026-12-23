# -*- coding: utf-8 -*-
"""Push the base JK's vest/skirt out of the body where the body pokes through.

`classify_base_fit.py` splits the garment contacts into opening crossings (a limb
leaving through a collar/sleeve/hem opening -- legitimate) and interior intersections
(surface through surface -- a defect).  This script fixes only the second class, and
only where it happens, with a native modifier:

  1. per-vertex: is this garment vertex inside the body?  (nearest point + normal sign)
  2. dilate that set by one ring so the correction has no isolated spike
  3. Shrinkwrap(NEAREST_SURFACEPOINT, offset=3 mm) limited to that vertex group
  4. verify with the same exact-triangle + opening/or-interior classification

Nothing is applied: the vertex group and the modifier stay editable, and the result is
written to a *new* blend so the shared character asset is never mutated in place.

Run:
  /home/user/bin/blender -b -P workbench/garment-fit/fix_base_fit.py -- \
      --blend .../jk-girl-unified.blend \
      --out-blend .../jk-girl-unified-fitfix.blend \
      --out .../base_fit_fix.json
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent / "modeling-knowledge", HERE.parent / "curve-knowledge"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import mk_lib as mk
import curve_lib as cl

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_BLEND = "/home/user/motion-studio-sockboots/build/garment-fit/jk-girl-unified-fitfix.blend"
OUT_JSON = "/home/user/motion-studio-sockboots/build/garment-fit/base_fit_fix.json"
GARMENTS = ("Tops", "Skirt")
CLEARANCE_MM = 3.0
OPENING_MM = 12.0


def body_bvh(body):
    v, t = mk.evaluated_geometry(body)
    return v, t, mk.bvh_from(v, t)


def inside_depth(world_coords, tree):
    """Positive = metres inside the body surface (nearest point + normal sign)."""
    out = np.zeros(len(world_coords))
    for i, p in enumerate(world_coords):
        loc, nrm, idx, dist = tree.find_nearest(Vector(p))
        if loc is None:
            continue
        sign = 1.0 if (Vector(p) - loc).dot(Vector(nrm)) >= 0.0 else -1.0
        out[i] = -sign * float(dist)   # inside -> negative distance -> positive depth
    return out


def garment_vertices(ob):
    mw = ob.matrix_world
    return np.asarray([(mw @ v.co)[:] for v in ob.data.vertices], dtype=float)


def dilate(index_set, mesh_edges, rounds=1):
    cur = set(index_set)
    for _ in range(rounds):
        nxt = set(cur)
        for a, b in mesh_edges:
            if a in cur or b in cur:
                nxt.add(a); nxt.add(b)
        cur = nxt
    return cur


def fix(ob, body, clearance_mm):
    coords = garment_vertices(ob)
    _, _, tree = body_bvh(body)
    depth = inside_depth(coords, tree)
    bad = {int(i) for i in np.where(depth > 0.0)[0]}
    if not bad:
        return {"vertices_inside": 0, "group": None, "max_depth_mm": 0.0}
    edges = [(e.vertices[0], e.vertices[1]) for e in ob.data.edges]
    grown = dilate(bad, edges, rounds=1)
    vg = ob.vertex_groups.get("mk_under_body") or ob.vertex_groups.new(name="mk_under_body")
    vg.add(sorted(grown), 1.0, "REPLACE")

    sw = ob.modifiers.new("MK_PushOut", "SHRINKWRAP")
    sw.target = body
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.offset = clearance_mm * mk.MM
    sw.vertex_group = vg.name
    return {"vertices_inside": len(bad), "vertices_corrected": len(grown),
            "group": vg.name, "max_depth_mm": round(float(depth.max()) * 1000.0, 3),
            "mean_depth_mm": round(float(depth[list(bad)].mean()) * 1000.0, 3)}


def measure(ob, body, opening_mm, limit=5000):
    """Same classification as classify_base_fit.py, for before/after comparison."""
    sys.path.insert(0, str(HERE))
    from classify_base_fit import boundary_segments, point_segment_distance
    gco, gtri = mk.evaluated_geometry(ob)
    bco, btri = mk.evaluated_geometry(body)
    gb, bb = mk.bvh_from(gco, gtri), mk.bvh_from(bco, btri)
    segs = boundary_segments(gco, gtri)
    opening = interior = 0
    interior_at = []
    for gi, bi in gb.overlap(bb):
        if not mk.triangles_intersect(gco[gtri[gi]], bco[btri[bi]]):
            continue
        c = bco[btri[bi]].mean(0)
        d = point_segment_distance(c, segs) if len(segs) else float("inf")
        if d * 1000.0 <= opening_mm:
            opening += 1
        else:
            interior += 1
            if len(interior_at) < 5:
                interior_at.append([round(float(x), 3) for x in c])
        if opening + interior >= limit:
            break
    dist = mk.surface_min_distance(ob, body)
    return {"opening_crossing": opening, "interior_intersection": interior,
            "interior_examples": interior_at,
            "min_mm": round(dist["min_mm"], 3), "p05_mm": round(dist["p05_mm"], 3),
            "self_intersections": cl.mesh_self_intersections(cl.welded_eval_mesh(ob),
                                                             limit=500)["pairs_exact"]}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=CHAR)
    ap.add_argument("--out-blend", default=OUT_BLEND)
    ap.add_argument("--out", default=OUT_JSON)
    ap.add_argument("--clearance-mm", type=float, default=CLEARANCE_MM)
    a = ap.parse_args(argv)

    bpy.ops.wm.open_mainfile(filepath=a.blend)
    rig = bpy.data.objects.get("Armature")
    if rig is not None:
        rig.data.pose_position = "REST"
        if rig.animation_data and rig.animation_data.action:
            rig.animation_data.action = None
    bpy.context.view_layer.update()

    body = bpy.data.objects["Body"]
    doc = {"schema": "jk-base-fit-fix/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source": os.path.basename(a.blend), "pose": "REST",
           "method": "per-vertex inside test -> 1-ring dilate -> Shrinkwrap(NEAREST_SURFACEPOINT, "
                     f"offset={a.clearance_mm} mm) limited to that vertex group",
           "clearance_mm": a.clearance_mm, "garments": {}}

    for name in GARMENTS:
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        before = measure(ob, body, OPENING_MM)
        info = fix(ob, body, a.clearance_mm)
        bpy.context.view_layer.update()
        after = measure(ob, body, OPENING_MM)
        doc["garments"][name] = {"before": before, "fix": info, "after": after}
        print("[fix]", name, "before", before["interior_intersection"], "after",
              after["interior_intersection"], "min", after["min_mm"], flush=True)

    total_after = sum(g["after"]["interior_intersection"] for g in doc["garments"].values())
    doc["verdict"] = (f"interior intersections {sum(g['before']['interior_intersection'] for g in doc['garments'].values())}"
                      f" -> {total_after}")

    os.makedirs(os.path.dirname(a.out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a.out_blend)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_BASE_FIX_OK", a.out_blend, doc["verdict"], flush=True)


if __name__ == "__main__":
    main()