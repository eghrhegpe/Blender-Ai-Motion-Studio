#!/usr/bin/env python3
"""Emit shadow-mode zero-rule semantic proposals for an exported course.

    python3 scripts/zero_rule_shadow.py --output-dir courses/chair/output/chair

Reads wire.json + mesh.json (world-space evaluated meshes), strips object
names before analysis, and prints L1/L2 suggestions with evidence, confidence
and uncertainty.  Always non-blocking: ``mode=shadow``, ``blocking=false``.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
from engine import zero_rule_l1 as zl1  # noqa: E402
from engine import zero_rule_l2 as zl2  # noqa: E402


def _rot(euler):
    x, y, z = euler
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


def load_output_parts(output_dir):
    """World-space parts from an exported course (wire.json + mesh.json)."""
    wire = json.loads((Path(output_dir) / "wire.json").read_text(encoding="utf-8"))
    _meshes, snaps = json.loads((Path(output_dir) / "mesh.json").read_text(encoding="utf-8"))
    parts = []
    for key, loc, rot, scale, name in snaps[-1]:
        verts = (np.array(wire[key][0], float) * np.array(scale, float)[None, :] @ _rot(rot).T
                 + np.array(loc, float)[None, :])
        tris = [[int(t[0]), int(t[1]), int(t[2])] for t in wire[key][2]]
        parts.append({"name": name, "vertices": verts.tolist(), "triangles": tris})
    return parts



def split_parts_by_component(parts):
    """Split each mesh object into connected triangle components deterministically.

    A Blender object with several disconnected islands is not one structural
    part.  Single-component objects are returned unchanged, so existing course
    behavior and labels stay identical; multi-island objects expand into
    virtual parts with a component_map back to the source object index/name.
    """
    virtual = []
    comp_map = []
    for src_idx, part in enumerate(parts):
        verts = part.get("vertices") or []
        tris = part.get("triangles") or []
        valid = [t for t in tris if len(t) == 3 and all(
            isinstance(i, int) and 0 <= i < len(verts) for i in t)]
        if not valid or len(valid) != len(tris):
            comps = [part]
        else:
            parent = {}

            def find(x):
                parent.setdefault(x, x)
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a, b):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            for a, b, c in valid:
                union(a, b)
                union(b, c)
            groups = {}
            for tri in valid:
                groups.setdefault(find(tri[0]), []).append(tri)
            if len(groups) <= 1:
                comps = [part]
            else:
                ordered = sorted(groups.values(), key=lambda g: min(min(t) for t in g))
                comps = []
                for k, ctris in enumerate(ordered):
                    used = sorted({int(i) for t in ctris for i in t})
                    remap = {old: new for new, old in enumerate(used)}
                    comps.append({
                        "name": f"{part.get('name', 'part')}_c{k + 1}",
                        "vertices": [[float(c) for c in verts[i]] for i in used],
                        "triangles": [[remap[int(t[0])], remap[int(t[1])], remap[int(t[2])]]
                                      for t in ctris],
                    })
        for ci, cpart in enumerate(comps):
            label = f"part_{len(virtual) + 1}"
            virtual.append(cpart)
            comp_map.append({
                "label": label, "source_part_index": src_idx,
                "source_name": part.get("name"), "component_index": ci,
                "component_count": len(comps),
            })
    return virtual, comp_map

def analyze_parts(parts, up=(0.0, 0.0, 1.0)):
    """Run the name-free analyzer on parts (object names are not passed through).

    Each input object is decomposed into connected triangle islands before
    analysis so merged/split Blender object organization cannot silently
    change structural roles.  The result exposes component_map for callers
    that need to map virtual part labels back to source objects.
    """
    virtual, comp_map = split_parts_by_component(parts)
    anonymous = [{"vertices": p["vertices"], "triangles": p["triangles"]} for p in virtual]
    bvh_cache = {}
    t0 = time.perf_counter()
    l1 = zl1.analyze_l1(anonymous, up=up, bvh_cache=bvh_cache)
    t1 = time.perf_counter()
    l2 = zl2.analyze_l2(l1["metrics"], parts=anonymous, bvh_cache=bvh_cache)
    t2 = time.perf_counter()
    comp_timings = []
    for row in l1.get("part_timings_ms", []):
        idx = int(row["label"].split("_")[1]) - 1
        m = comp_map[idx] if 0 <= idx < len(comp_map) else {}
        comp_timings.append({"label": row["label"],
                             "source_part_index": m.get("source_part_index"),
                             "source_name": m.get("source_name"),
                             "ms": row["ms"]})
    return {
        "schema": 1, "mode": "shadow", "blocking": False,
        "parts": len(parts), "analyzed_parts": len(anonymous),
        "components_total": len(comp_map),
        "component_map": comp_map,
        "up": list(up),
        "suggestions": l1["suggestions"] + l2["suggestions"],
        "metrics": l1["metrics"],
        "timings_ms": {
            "l1": round((t1 - t0) * 1000.0, 4),
            "l2": round((t2 - t1) * 1000.0, 4),
            "total": round((t2 - t0) * 1000.0, 4),
        },
        "component_timings_ms": comp_timings,
        "contact_stats": dict(l2.get("stats", {}), bvh_cache_parts=sum(1 for v in bvh_cache.values() if v is not None)),
        "elapsed_ms": round((t2 - t0) * 1000.0, 4),
    }


def analyze_output_dir(output_dir, up=(0.0, 0.0, 1.0)):
    return analyze_parts(load_output_parts(output_dir), up=up)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", action="append", required=True)
    ap.add_argument("--json", help="optional output path for the full result")
    ap.add_argument("--up", nargs=3, type=float, default=(0.0, 0.0, 1.0),
                    help="world up/gravity direction (default 0 0 1)")
    args = ap.parse_args()
    results = [analyze_output_dir(d, tuple(args.up)) for d in args.output_dir]
    payload = results[0] if len(results) == 1 else results
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
