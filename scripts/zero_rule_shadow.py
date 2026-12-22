#!/usr/bin/env python3
"""Emit shadow-mode zero-rule semantic proposals for an exported course.

    python3 scripts/zero_rule_shadow.py --output-dir courses/chair/output/chair

Reads wire.json + mesh.json (world-space evaluated meshes), strips object
names before analysis, and prints L1/L2 suggestions with evidence, confidence
and uncertainty.  Always non-blocking: ``mode=shadow``, ``blocking=false``.
With ``--structure-up X Y Z`` the output is a dual-frame report: gravity-frame
load support and intrinsic body-frame structural roles are reported separately.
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


FRAME_STRUCTURAL_CODES = ("bearing_surface", "support_structure",
                          "grounding", "part_connection")


def analyze_output_dir(output_dir, up=(0.0, 0.0, 1.0)):
    """Single-frame analysis (gravity/world-up semantics) for one export dir."""
    return analyze_parts(load_output_parts(output_dir), up=up)


def _unit_vector(values):
    vec = [float(x) for x in values]
    if len(vec) != 3 or not all(math.isfinite(x) for x in vec):
        raise ValueError(f"up direction must be three finite numbers, got {values!r}")
    length = math.sqrt(sum(x * x for x in vec))
    if length <= 1e-12:
        raise ValueError("up direction must be non-zero")
    return [x / length for x in vec]


def _structural_states(result):
    return {s["code"]: s["status"] for s in result["suggestions"]
            if s["code"] in FRAME_STRUCTURAL_CODES}


def _structural_role_summary(result):
    """Label-based structural role summary for frame comparison."""
    by = {s["code"]: s for s in result["suggestions"]}
    ss = by["support_structure"]["evidence"]
    conn = by["part_connection"]["evidence"]
    return {
        "states": _structural_states(result),
        "bearing": by["bearing_surface"]["evidence"].get("selected"),
        "bearing_group": sorted(ss.get("bearing_group", [])),
        "supports": sorted(tuple(sorted(row.get("members") or [row.get("part")]))
                           for row in ss.get("supports", [])),
        "auxiliary": sorted(ss.get("auxiliary_parts", [])),
        "relations": sorted((g.get("relation"), round(float(g.get("gap_ratio", 0.0)), 2))
                            for g in conn.get("gaps", [])),
    }


def analyze_frames(parts, gravity_up=(0.0, 0.0, 1.0), structure_up=None):
    """Evaluate gravity-relative load support and intrinsic structure separately.

    ``gravity_up`` is the physical gravity/up direction used for load-bearing
    and grounding checks.  ``structure_up`` is an optional body/structure up
    direction used to evaluate intrinsic geometric roles without conflating
    them with world gravity.  When ``structure_up`` is omitted, the intrinsic
    structure frame is not guessed: ``frames.intrinsic`` is None and the result
    explicitly marks that the split was not evaluated.
    """
    g_up = _unit_vector(gravity_up)
    s_up = None if structure_up is None else _unit_vector(structure_up)
    gravity = analyze_parts(parts, up=tuple(g_up))
    intrinsic = analyze_parts(parts, up=tuple(s_up)) if s_up is not None else None
    split = bool(s_up is not None and max(abs(a - b) for a, b in zip(g_up, s_up)) > 1e-6)
    g_states = _structural_states(gravity)
    i_states = _structural_states(intrinsic) if intrinsic is not None else None
    g_roles = _structural_role_summary(gravity)
    i_roles = _structural_role_summary(intrinsic) if intrinsic is not None else None
    divergent = ([] if i_states is None else
                 [c for c in FRAME_STRUCTURAL_CODES if i_states.get(c) != g_states.get(c)])
    divergent_role_keys = ([] if i_roles is None else
                           [k for k in sorted(set(i_roles) | set(g_roles))
                            if i_roles.get(k) != g_roles.get(k)])
    comparison = {
        "gravity_structural": g_states,
        "intrinsic_structural": i_states,
        "gravity_roles": g_roles,
        "intrinsic_roles": i_roles,
        "structure_frame_supplied": s_up is not None,
        "frame_split": split,
        "divergent_codes": divergent,
        "divergent_role_keys": divergent_role_keys,
        "structural_roles_equal": None if i_roles is None else (i_roles == g_roles),
    }
    return {
        "schema": 1, "mode": "shadow", "blocking": False,
        "frames": {
            "gravity_up": g_up,
            "structure_up": s_up,
            "structure_frame_supplied": s_up is not None,
            "frame_split": split,
            "semantics": (
                "gravity frame evaluates support/grounding along gravity; "
                "structure frame evaluates intrinsic geometric roles along a "
                "supplied structure up; the two verdicts are reported separately "
                "and neither is inferred from the other"
            ),
            "gravity": gravity,
            "intrinsic": intrinsic,
            "comparison": comparison,
        },
    }


def analyze_output_dir_frames(output_dir, gravity_up=(0.0, 0.0, 1.0), structure_up=None):
    return analyze_frames(load_output_parts(output_dir),
                          gravity_up=gravity_up, structure_up=structure_up)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", action="append", required=True)
    ap.add_argument("--json", help="optional output path for the full result")
    ap.add_argument("--up", nargs=3, type=float, default=(0.0, 0.0, 1.0),
                    help="world gravity/up direction (default 0 0 1)")
    ap.add_argument("--structure-up", nargs=3, type=float, default=None,
                    help="optional body/structure up direction; when supplied, "
                         "gravity and intrinsic structure are evaluated and reported separately")
    args = ap.parse_args()
    if args.structure_up is not None:
        results = [analyze_output_dir_frames(d, gravity_up=tuple(args.up),
                                             structure_up=tuple(args.structure_up))
                   for d in args.output_dir]
    else:
        results = [analyze_output_dir(d, tuple(args.up)) for d in args.output_dir]
    payload = results[0] if len(results) == 1 else results
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
