"""Run PGF through the real engine entry and check the four acceptance points.

Not a fixture of the math - this calls engine.mesh_ops.edit() exactly the way a
course replay does, with the object in edit mode and the selection set by the
engine's structural selector, so the record it produces is the one film.py would
interpolate.

Checks:
  1. picked peaks move the most, everything outside the falloff radius moves zero;
  2. every ring keeps the same number of picked vertices (no spiral);
  3. the record carries `origins` of the same length as `v` (film needs both);
  4. the result matches the offline probe's geometry within 0.1 mm.

Run: blender -b -P workbench/arachne-course/verify_pgf_engine.py
"""

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import mesh_ops  # noqa: E402

SEGMENTS = 64
RADIUS = 0.25
HEIGHT = 0.345
DEPTH = 0.020
FALLOFF = 0.012


RINGS = 11


def build_tube():
    """A 64-column, 11-ring round tube - the loft's topology without the ellipse."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bm = bmesh.new()
    rings = []
    for r in range(RINGS):
        z = HEIGHT * r / (RINGS - 1)
        ring = [bm.verts.new((math.cos(2 * math.pi * i / SEGMENTS) * RADIUS,
                              math.sin(2 * math.pi * i / SEGMENTS) * RADIUS, z))
                for i in range(SEGMENTS)]
        rings.append(ring)
    for lower, upper in zip(rings, rings[1:]):
        for i in range(SEGMENTS):
            j = (i + 1) % SEGMENTS
            bm.faces.new((lower[i], lower[j], upper[j], upper[i]))
    me = bpy.data.meshes.new("tube")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("tube", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def run(ob, step, previous):
    return mesh_ops.edit(ob, step, previous)


def main():
    ob = build_tube()
    log = {}

    prev = run(ob, {"op": "TAB", "args": []}, None)
    bpy.ops.mesh.select_all(action='DESELECT')
    # structural pick: every 2nd open chain -> 32 columns, the pleat peaks
    bpy.ops.mesh.select_all(action='DESELECT')
    prev = run(ob, {"op": "LOOP", "args": [], "where": "open-chains", "every": 2}, prev)
    picked_before = sorted(set(prev["sel"][0]))

    before = {i: Vector(v) for i, v in enumerate(prev["v"])}
    rec = run(ob, {"op": "PGF", "args": [str(DEPTH), str(FALLOFF)]}, prev)

    after = {i: Vector(v) for i, v in enumerate(rec["v"])}

    # (1) displacement per vertex
    disp = {i: (after[i] - before[i]).length for i in before}
    picked_set = set(picked_before)
    picked_disp = [disp[i] for i in picked_set]
    other_disp = [disp[i] for i in disp if i not in picked_set]
    moved = [i for i in disp if disp[i] > 1e-9]

    # vertices whose nearest picked vertex is farther than the falloff must be exactly still
    far_still = True
    worst_far = 0.0
    for i in disp:
        if i in picked_set:
            continue
        nearest = min((before[i] - before[j]).length for j in picked_set)
        if nearest >= FALLOFF:
            worst_far = max(worst_far, disp[i])
            if disp[i] > 1e-9:
                far_still = False

    # (2) per-ring picked counts and angular step consistency
    rings = {}
    for i in picked_set:
        key = round(before[i].z, 6)
        rings.setdefault(key, []).append(i)
    counts = sorted({len(v) for v in rings.values()})
    sample = max(rings.values(), key=len)
    angs = sorted(math.degrees(math.atan2(before[i].y, before[i].x)) % 360 for i in sample)
    gaps = [round((angs[(k + 1) % len(angs)] - angs[k]) % 360, 4) for k in range(len(angs))]

    # (3) origins
    origins_ok = ("origins" in rec and len(rec["origins"]) == len(rec["v"])
                  and max((Vector(a) - Vector(b)).length for a, b in zip(rec["origins"], prev["v"])) < 1e-9)

    # (4) offline reference: same falloff, radial direction on a round tube. Because a
    # cylinder's vertex normals point straight out in XY, PGF here must equal a radial
    # push of the same magnitude - so recompute it independently and compare.
    ref = {}
    pts = [before[i] for i in picked_set]
    for i, p in before.items():
        best = min((p - q).length for q in pts)
        w = 1.0 if best < 1e-9 else (0.0 if best >= FALLOFF else (1 - 3 * (best / FALLOFF) ** 2
                                                                  + 2 * (best / FALLOFF) ** 3))
        if w <= 0:
            continue
        rad = Vector((p.x, p.y, 0))
        if rad.length < 1e-9:
            continue
        ref[i] = p + rad.normalized() * DEPTH * w
    worst_ref = max(((after[i] - ref[i]).length for i in ref), default=0.0)

    log["picked_verts"] = len(picked_set)
    log["moved_verts"] = len(moved)
    log["picked_disp_min_max"] = [round(min(picked_disp), 6), round(max(picked_disp), 6)]
    log["unpicked_disp_max"] = round(max(other_disp), 6) if other_disp else 0.0
    log["outside_falloff_worst_mm"] = round(worst_far * 1000, 6)
    log["outside_falloff_all_still"] = far_still
    log["rings_touched"] = len(rings)
    log["verts_per_ring"] = counts
    log["angle_gap_min_max"] = [min(gaps), max(gaps)]
    log["spiral"] = (len(counts) > 1) or (max(gaps) - min(gaps) > 0.5)
    log["origins_present"] = "origins" in rec
    log["origins_match_previous"] = origins_ok
    log["reference_verts_compared"] = len(ref)
    log["reference_worst_mm"] = round(worst_ref * 1000, 4)

    ok = (log["picked_disp_min_max"][0] > DEPTH * 0.99
          and far_still and not log["spiral"] and origins_ok and worst_ref < 1e-4)
    log["pass"] = ok
    print("PGF " + json.dumps(log, indent=2, ensure_ascii=False))
    bpy.ops.object.mode_set(mode='OBJECT')


if __name__ == "__main__":
    main()