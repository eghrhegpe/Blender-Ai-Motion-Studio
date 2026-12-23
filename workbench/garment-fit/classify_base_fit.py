# -*- coding: utf-8 -*-
"""Classify the base JK's garment-vs-body intersections before calling them defects.

`probe_base_fit.py` counted 335 `Tops` x `Body` pairs at REST, but a count alone cannot
tell a defect from a garment opening: the arm legally passes through the sleeve opening,
and the legs pass through the hem.  Only a body surface poking through the *closed*
part of a garment is a defect.

So every intersecting pair is labelled by distance from the body triangle's centroid to
the garment's nearest boundary edge:

  opening_crossing      <= OPENING_MM from a boundary edge (limb exiting an opening)
  interior_intersection >  OPENING_MM (surface passes through the fabric surface)

Labels stay purely geometric, per the project rule: no claim about design intent is
inferred from connectivity.

Run:
  /home/user/bin/blender -b -P workbench/garment-fit/classify_base_fit.py -- \
      --blend .../jk-girl-unified.blend --out .../base_fit_classified.json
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
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/garment-fit/base_fit_classified.json"
OPENING_MM = 12.0
GARMENTS = ("Tops", "Skirt")


def boundary_segments(coords, tris):
    """Edges used by exactly one triangle -> the garment's open boundaries."""
    count = {}
    for t in tris:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            k = (min(a, b), max(a, b))
            count[k] = count.get(k, 0) + 1
    segs = [k for k, n in count.items() if n == 1]
    if not segs:
        return np.zeros((0, 2, 3))
    return np.asarray([[coords[a], coords[b]] for a, b in segs], dtype=float)


def point_segment_distance(p, segs, chunk=512):
    """Min distance from one point to a list of segments, chunked to bound memory."""
    best = float("inf")
    for i in range(0, len(segs), chunk):
        s = segs[i:i + chunk]
        a, b = s[:, 0, :], s[:, 1, :]
        ab = b - a
        ap = p[None, :] - a
        denom = np.einsum("ij,ij->i", ab, ab)
        t = np.where(denom > 1e-18, np.einsum("ij,ij->i", ap, ab) / np.maximum(denom, 1e-18), 0.0)
        t = np.clip(t, 0.0, 1.0)
        proj = a + ab * t[:, None]
        d = np.linalg.norm(p[None, :] - proj, axis=1)
        best = min(best, float(d.min()))
    return best


def classify(garment, body, opening_mm, limit=5000):
    # use the mesh exactly as it renders (no welding): welding this vest closes its
    # piece borders and would erase the boundaries we need to measure against
    gco, gtri = mk.evaluated_geometry(garment)
    bco, btri = mk.evaluated_geometry(body)

    gb = mk.bvh_from(gco, gtri)
    bb = mk.bvh_from(bco, btri)
    pairs = gb.overlap(bb)

    segs = boundary_segments(gco, gtri)
    rows = []
    for gi, bi in pairs:
        if not mk.triangles_intersect(gco[gtri[gi]], bco[btri[bi]]):
            continue
        c = bco[btri[bi]].mean(0)
        d = point_segment_distance(c, segs) if len(segs) else float("inf")
        # facing test: an inner garment layer has its normal pointing *into* the body,
        # so its normal opposes the body surface normal at the contact
        gn = np.cross(gco[gtri[gi]][1] - gco[gtri[gi]][0], gco[gtri[gi]][2] - gco[gtri[gi]][0])
        bn = np.cross(bco[btri[bi]][1] - bco[btri[bi]][0], bco[btri[bi]][2] - bco[btri[bi]][0])
        denom = (np.linalg.norm(gn) * np.linalg.norm(bn)) or 1.0
        cos = float(np.dot(gn, bn) / denom)
        rows.append({"g": int(gi), "b": int(bi),
                     "dist_mm": round(d * 1000.0, 3),
                     "cls": "opening_crossing" if d * 1000.0 <= opening_mm
                            else "interior_intersection",
                     "facing": "inner_layer" if cos < 0.0 else "outer_surface",
                     "cos": round(cos, 3),
                     "at": [round(float(x), 3) for x in c]})
        if len(rows) >= limit:
            break

    opening = [r for r in rows if r["cls"] == "opening_crossing"]
    interior = [r for r in rows if r["cls"] == "interior_intersection"]
    inner = [r for r in interior if r["facing"] == "inner_layer"]
    outer = [r for r in interior if r["facing"] == "outer_surface"]

    # cluster the interior ones on a 3 cm grid so the report points somewhere concrete
    clusters = {}
    for r in interior:
        key = tuple(round(v / 0.03) * 0.03 for v in r["at"])
        clusters[key] = clusters.get(key, 0) + 1
    top = sorted(clusters.items(), key=lambda kv: -kv[1])[:8]

    return {
        "pairs_total": len(rows),
        "truncated": len(rows) >= limit,
        "opening_crossing": len(opening),
        "interior_intersection": len(interior),
        "interior_inner_layer": len(inner),
        "interior_outer_surface": len(outer),
        "opening_threshold_mm": opening_mm,
        "boundary_segments": int(len(segs)),
        "interior_clusters": [{"at": [round(float(v), 3) for v in k], "pairs": n}
                              for k, n in top],
        "dist_p05_mm": round(float(np.percentile([r["dist_mm"] for r in rows], 5)), 3) if rows else None,
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=CHAR)
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--opening-mm", type=float, default=OPENING_MM)
    a = ap.parse_args(argv)

    bpy.ops.wm.open_mainfile(filepath=a.blend)
    rig = bpy.data.objects.get("Armature")
    if rig is not None:
        rig.data.pose_position = "REST"
        if rig.animation_data and rig.animation_data.action:
            rig.animation_data.action = None
    bpy.context.view_layer.update()

    body = bpy.data.objects["Body"]
    doc = {"schema": "jk-base-fit-classified/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "character": os.path.basename(a.blend), "pose": "REST",
           "method": "exact triangle intersection + distance from body tri centroid to "
                     "nearest garment boundary edge",
           "garments": {}}
    for name in GARMENTS:
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        doc["garments"][name] = classify(ob, body, a.opening_mm)
        print("[classify]", name, json.dumps(doc["garments"][name]), flush=True)

    tot_i = sum(g["interior_intersection"] for g in doc["garments"].values())
    tot_o = sum(g["interior_outer_surface"] for g in doc["garments"].values())
    tot_in = sum(g["interior_inner_layer"] for g in doc["garments"].values())
    doc["verdict"] = (f"{tot_i} interior intersections: {tot_in} on inner-facing layers "
                      f"(normal opposes the body normal), {tot_o} on outer-facing surface")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_BASE_CLASSIFY_OK", a.out, doc["verdict"], flush=True)


if __name__ == "__main__":
    main()