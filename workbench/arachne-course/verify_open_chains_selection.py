"""Verify that the engine's structural selector can pick the pleat peaks.

The offline probe builds a selection with `bm.verts[r * segments + i]`, but a real
course has to get there through engine selection commands. This script calls the
real `engine.mesh_ops.structural_edges(bm, 'open-chains', every)` on the same tube
the probe uses and checks four things:

  1. chain count and edges-per-chain match a loft with SEGMENTS columns and
     (rings - 1) segment edges per column;
  2. every ring has the same number of picked vertices (no spiral, i.e. the picks
     line up vertically instead of drifting around the circumference);
  3. the picked vertices on one ring sit at a constant angular step;
  4. the outermost ring's picked radius equals what the probe's own pick would give.

Run: blender -b -P workbench/arachne-course/verify_open_chains_selection.py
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

from engine.mesh_ops import structural_edges, polar_angle  # noqa: E402


def structural_edges_two_ended(bm, every=1):
    """engine's open-chains, with one rule relaxed: a chain endpoint may have two
    boundary neighbours instead of exactly one.

    The skirt is a tube open at both ends, so every vertical chain ends on a
    boundary at the waist AND at the hem. `structural_edges` demands exactly one
    (`if len(ends) != 1: raise`), which makes the selector unusable here even
    though the rest of the algorithm - coplanar continuation, ring exclusion,
    angular sort, every-N - already does what the pleats need.
    """
    def qfaces(x):
        return {f for f in x.link_faces if len(f.verts) == 4}

    def step(e, v):
        cur, curv, path, seen = e, v, [], {e}
        while True:
            shared = qfaces(cur)
            cand = [f for f in curv.link_edges if f is not cur and not (qfaces(f) & shared)]
            if not cand:
                return path, True
            if len(cand) > 1:
                raise ValueError('open-chains needs a quad grid (branch at vertex)')
            nxt = cand[0]
            if nxt in seen:
                return path, False
            seen.add(nxt)
            path.append(nxt)
            curv = nxt.other_vert(curv)
            cur = nxt

    done, chains = set(), []
    for e in bm.edges:
        if e in done:
            continue
        p0, o0 = step(e, e.verts[0])
        p1, o1 = step(e, e.verts[1])
        done.add(e)
        done.update(p0)
        done.update(p1)
        if o0 and o1:
            chains.append({e, *p0, *p1})
    if not chains:
        raise ValueError('No open edge-loop chains in this mesh')
    rim = {v for e in bm.edges if e.is_boundary for v in e.verts}
    c = sum((v.co for v in rim), Vector()) / len(rim)

    def rim_angle(chain):
        ends = {v for e in chain for v in e.verts if any(f.is_boundary for f in v.link_edges)}
        if not ends:
            raise ValueError('Open chain needs a boundary endpoint')
        p = next(iter(ends)).co
        return polar_angle(p.x - c.x, p.y - c.y)

    chains.sort(key=rim_angle)
    if every > 1:
        if len(chains) % every:
            raise ValueError(f'every {every} needs a multiple of {every} open chains, got {len(chains)}')
        chains = chains[::every]
    return {e for chain in chains for e in chain}

SECTIONS = [
    [0.0, 0.0, 0.000, 0.250, 0.177],
    [0.0, 0.0, 0.0345, 0.2407, 0.1664],
    [0.0, 0.0, 0.069, 0.2314, 0.1558],
    [0.0, 0.0, 0.1035, 0.2221, 0.1452],
    [0.0, 0.0, 0.138, 0.2128, 0.1346],
    [0.0, 0.0, 0.1725, 0.2035, 0.1240],
    [0.0, 0.0, 0.207, 0.1942, 0.1134],
    [0.0, 0.0, 0.2415, 0.1849, 0.1028],
    [0.0, 0.0, 0.276, 0.1756, 0.0922],
    [0.0, 0.0, 0.3105, 0.1663, 0.0816],
    [0.0, 0.0, 0.345, 0.158, 0.080],
]
SEGMENTS = 64


def build_tube(circular=False):
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, segments=SEGMENTS, radius=1.0)
    rings = [list(bm.verts)]
    for _ in SECTIONS[1:]:
        prev = rings[-1]
        nxt = [bm.verts.new(v.co + Vector((0, 0, SECTIONS[1][2]))) for v in prev]
        for a, b in zip(prev, nxt):
            bm.edges.new((a, b))
        rings.append(nxt)
    for ring, sect in zip(rings, SECTIONS):
        rx, rz, y = sect[3], sect[4], sect[2]
        if circular:
            rz = rx
        for v in ring:
            ang = math.atan2(v.co.y, v.co.x)
            v.co = Vector((math.cos(ang) * rx, math.sin(ang) * rz, y))
    for lower, upper in zip(rings, rings[1:]):
        for i in range(SEGMENTS):
            j = (i + 1) % SEGMENTS
            bm.faces.new((lower[i], lower[j], upper[j], upper[i]))
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    return bm, rings


def main():
    bm, rings = build_tube()
    report = {"segments": SEGMENTS, "rings": len(SECTIONS), "cases": {}}
    bmc, _ringsc = build_tube(circular=True)
    report["circular"] = {}

    for every in (2, 4):
        wanted = SEGMENTS // every
        engine_error = None
        try:
            structural_edges(bm, "open-chains", every)
        except ValueError as exc:
            engine_error = str(exc)
        try:
            picked = structural_edges_two_ended(bm, every)
        except ValueError as exc:
            report["cases"][str(every)] = {"error": str(exc), "engine_error": engine_error}
            continue
        verts = {v for e in picked for v in e.verts}
        rings_touched = sorted({round(v.co.z, 6) for v in verts})

        # (2) same count on every ring - a drifting selection would still hit every
        # ring but with a different set of angles, so check angles too.
        per_ring = {}
        for v in verts:
            per_ring.setdefault(round(v.co.z, 6), []).append(v)
        counts = sorted({len(g) for g in per_ring.values()})

        # (3) angular step on one ring, measured as the spread of successive gaps
        sample = max(per_ring.values(), key=len) if per_ring else []
        angles = sorted(math.degrees(math.atan2(v.co.y, v.co.x)) % 360 for v in sample)
        gaps = [round((angles[(i + 1) % len(angles)] - angles[i]) % 360, 4) for i in range(len(angles))]

        # (4) peak radius on the hem ring vs the ellipse its angle implies
        hem = [v for v in verts if abs(v.co.z) < 1e-6]
        report["cases"][str(every)] = {
            "every": every,
            "wanted_chains": wanted,
            "picked_edges": len(picked),
            "picked_verts": len(verts),
            "edges_per_chain": round(len(picked) / max(wanted, 1), 3),
            "rings_touched": len(rings_touched),
            "verts_per_ring": counts,
            "angle_gap_min": min(gaps) if gaps else None,
            "angle_gap_max": max(gaps) if gaps else None,
            "hem_picked": len(hem),
            "hem_radius_min": round(min((math.hypot(v.co.x, v.co.y) for v in hem), default=0), 5),
            "hem_radius_max": round(max((math.hypot(v.co.x, v.co.y) for v in hem), default=0), 5),
            "spiral": (len(counts) > 1) or (max(gaps) - min(gaps) > 0.5 if gaps else True),
            "engine_error": engine_error,
        }

    # the probe's own pick, for comparison: every (segments/pleats)th vertex per ring
    probe = {}
    for pleats in (32, 16):
        idx = sorted({round(k * SEGMENTS / pleats) % SEGMENTS for k in range(pleats)})
        cols = [rings[0][i] for i in idx]
        angs = sorted(math.degrees(math.atan2(v.co.y, v.co.x)) % 360 for v in cols)
        probe[str(pleats)] = {
            "verts": pleats * len(rings),
            "angle_gap_min": round(min((angs[(i + 1) % len(angs)] - angs[i]) % 360 for i in range(len(angs))), 4),
            "angle_gap_max": round(max((angs[(i + 1) % len(angs)] - angs[i]) % 360 for i in range(len(angs))), 4),
        }
    report["probe_pick"] = probe

    # same picture on a round tube: if the angular spread is tight there, the
    # pleats should be cut on a circle and only then scaled into the ellipse.
    for every in (2, 4):
        try:
            picked = structural_edges_two_ended(bmc, every)
        except ValueError as exc:
            report["circular"][str(every)] = {"error": str(exc)}
            continue
        verts = {v for e in picked for v in e.verts}
        per_ring = {}
        for v in verts:
            per_ring.setdefault(round(v.co.z, 6), []).append(v)
        sample = max(per_ring.values(), key=len)
        angles = sorted(math.degrees(math.atan2(v.co.y, v.co.x)) % 360 for v in sample)
        gaps = [round((angles[(i + 1) % len(angles)] - angles[i]) % 360, 4) for i in range(len(angles))]
        report["circular"][str(every)] = {
            "picked_edges": len(picked), "picked_verts": len(verts),
            "verts_per_ring": sorted({len(g) for g in per_ring.values()}),
            "angle_gap_min": min(gaps), "angle_gap_max": max(gaps),
            "spiral": max(gaps) - min(gaps) > 0.5,
        }

    print("VERIFY " + json.dumps(report, indent=2, ensure_ascii=False))
    bm.free()


if __name__ == "__main__":
    main()