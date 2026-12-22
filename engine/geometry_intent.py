"""Generic cross-course structural recognition (L2, Blender-free).

No course names, dimensions, or lesson commands appear here.  Callers pass
evaluated mesh arrays (and optionally pre-shell arrays with SOLIDIFY disabled)
and receive the same structural vocabulary for furniture, apparel and vessels:
closedness, connected components, genus, boundary openings (count/edges),
mirror symmetry, bounding box, and thin-shell wall statistics.
"""
import math

from engine import geometry_math as gm
from engine import geometry_structure as gs


def _round_key(p, tol):
    return (round(p[0] / tol), round(p[1] / tol), round(p[2] / tol))


def symmetry_axis(vertices, axis="x", tol=0.002):
    """True when reflecting every vertex across the named world axis is a bijection."""
    if not vertices:
        return True
    cell = max(1e-5, tol)
    buckets = {}
    for v in vertices:
        buckets.setdefault(_round_key(v, cell), []).append(v)
    k = "xyz".index(axis)
    for v in vertices:
        m = [v[0], v[1], v[2]]
        m[k] = -m[k]
        key = _round_key(m, cell)
        found = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for q in buckets.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                        if (q[0] - m[0]) ** 2 + (q[1] - m[1]) ** 2 + (q[2] - m[2]) ** 2 <= tol * tol:
                            found = True
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        if not found:
            return False
    return True


def boundary_opening_summary(vertices, faces):
    """Boundary loops with closed-cycle status, edge counts and world extents."""
    loops = gs.boundary_loops(len(vertices), faces)
    rows = []
    for q in loops:
        pts = [vertices[i] for i in q["vertex_list"]]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        rows.append({
            "edges": q["edges"], "vertices": q["vertices"], "closed": q["closed"],
            "deg_ok": q["deg_ok"],
            "center": [round((lo[k] + hi[k]) * 0.5, 4) for k in range(3)],
            "size": [round(hi[k] - lo[k], 4) for k in range(3)],
        })
    rows.sort(key=lambda r: (-r["edges"], r["center"][2]))
    return rows


def thin_shell_stats(vertices, faces, limit=0.08):
    """Inward normal-ray thickness statistics across all faces.

    A hollow shell has both its outer and inner faces pointing into a thin wall:
    casting along -face_normal from each face centre hits the opposite layer at
    roughly the wall thickness.  Solid blocks hit their far side instead, so the
    fraction of hits below ``limit`` separates shells from solids without any
    course-specific face selection.
    """
    if not faces:
        return {"samples": 0, "hits": 0, "fraction": 0.0, "is_thin_shell": False}
    normals, centroids, _areas = gs.face_normals(vertices, faces), gs.face_centroids(vertices, faces), None
    tris, _owner = [], []
    for f in faces:
        if len(f) < 3:
            continue
        p0 = vertices[f[0]]
        for k in range(1, len(f) - 1):
            tris.append((p0, vertices[f[k]], vertices[f[k + 1]]))
    if not tris:
        return {"samples": 0, "hits": 0, "fraction": 0.0, "is_thin_shell": False}
    bvh = gm.TriangleBVH(tris)
    hits, misses = [], 0
    for c, n in zip(centroids, normals):
        ln = math.sqrt(sum(x * x for x in n))
        if ln <= 1e-12:
            misses += 1
            continue
        n = (n[0] / ln, n[1] / ln, n[2] / ln)
        o = (c[0] - n[0] * 1e-5, c[1] - n[1] * 1e-5, c[2] - n[2] * 1e-5)
        res = bvh.ray_cast(o, (-n[0], -n[1], -n[2]), 5.0)
        if res is None:
            misses += 1
        else:
            hits.append(res[0] + 1e-5)
    hits.sort()
    within = [d for d in hits if d <= limit]
    frac = len(within) / len(hits) if hits else 0.0
    median = hits[len(hits) // 2] if hits else None
    p10 = hits[int(0.10 * (len(hits) - 1))] if hits else None
    p90 = hits[int(0.90 * (len(hits) - 1))] if hits else None
    return {
        "samples": len(hits) + misses, "hits": len(hits), "misses": misses,
        "fraction": round(frac, 4),
        "median_m": None if median is None else round(median, 5),
        "p10_m": None if p10 is None else round(p10, 5),
        "p90_m": None if p90 is None else round(p90, 5),
        "min_m": None if not hits else round(hits[0], 5),
        "max_m": None if not hits else round(hits[-1], 5),
        "limit_m": limit,
        "is_thin_shell": bool(hits and frac >= 0.70 and median is not None and median <= limit * 0.75),
    }


def analyze_structure(vertices, faces, shell_limit=0.08, symmetry_tol=0.002):
    """Course-agnostic structure summary for one evaluated mesh object."""
    topo = gs.surface_topology(len(vertices), faces)
    xs = [v[0] for v in vertices]; ys = [v[1] for v in vertices]; zs = [v[2] for v in vertices]
    lo = [min(xs), min(ys), min(zs)]
    hi = [max(xs), max(ys), max(zs)]
    openings = boundary_opening_summary(vertices, faces) if not topo["closed"] else []
    shell = thin_shell_stats(vertices, faces, limit=shell_limit)
    return {
        "topology": topo,
        "boundary_loops": openings,
        "boundary_loop_count": len(openings),
        "bbox": {"lo": [round(x, 5) for x in lo], "hi": [round(x, 5) for x in hi],
                 "size": [round(hi[k] - lo[k], 5) for k in range(3)],
                 "center": [round((hi[k] + lo[k]) * 0.5, 5) for k in range(3)]},
        "symmetric_x": symmetry_axis(vertices, "x", symmetry_tol),
        "symmetric_y": symmetry_axis(vertices, "y", symmetry_tol),
        "shell": shell,
        "structure_tags": [
            "closed" if topo["closed"] else "open_surface",
            "thin_shell" if shell["is_thin_shell"] else "solid_or_thick",
            "one_component" if topo["connected_components"] == 1 else "multi_component",
        ],
    }


def _loop_counts(item, contract, prefix):
    problems = []
    if "boundary_loop_count" in contract:
        got = item.get("boundary_loop_count")
        if got != contract["boundary_loop_count"]:
            problems.append(f"{prefix}boundary_loop_count={got}, expected {contract['boundary_loop_count']}")
    if "boundary_loop_edges" in contract:
        want = sorted(contract["boundary_loop_edges"])
        got = sorted(q["edges"] for q in item.get("boundary_loops", []))
        if got != want:
            problems.append(f"{prefix}boundary_loop_edges={got}, expected {want}")
    return problems


def check_structure(evidence, contract, label="object"):
    """Data-driven structural contract check shared by every course."""
    problems = []
    for key in contract.get("topology", {}):
        want = contract["topology"][key]
        got = evidence["topology"].get(key)
        if got != want:
            problems.append(f"topology.{key}={got!r}, expected {want!r}")
    problems += _loop_counts(evidence, contract, "")
    if contract.get("thin_shell") is True and not evidence["shell"]["is_thin_shell"]:
        problems.append(f"not recognized as thin shell: {evidence['shell']}")
    if "shell_median_m" in contract:
        v = evidence["shell"].get("median_m")
        lo, hi = contract["shell_median_m"]
        if v is None or not (lo <= v <= hi):
            problems.append(f"shell median={v}, expected {lo}..{hi}")
    for axis in ("x", "y"):
        if axis in contract.get("symmetric", []) and not evidence.get(f"symmetric_{axis}"):
            problems.append(f"not symmetric across {axis}")
    if "bbox_size" in contract:
        for k, (lo, hi) in enumerate(contract["bbox_size"]):
            v = evidence["bbox"]["size"][k]
            if v is None or not (lo <= v <= hi):
                problems.append(f"bbox size[{k}]={v}, expected {lo}..{hi}")
    if contract.get("require_closed") and not evidence["topology"]["closed"]:
        problems.append("mesh is not closed")
    if contract.get("require_single_component") and evidence["topology"]["connected_components"] != 1:
        problems.append(f"components={evidence['topology']['connected_components']}")
    return problems

def check_object_entry(entry, contract, label="object"):
    """Check one probed object entry (structure + modifiers + pre-solidify)."""
    problems = [f"{label}: {p}" for p in check_structure(entry["structure"], contract, label)]
    mods = entry.get("modifiers", [])
    if "modifier_types" in contract:
        got = [m["type"] for m in mods]
        if got != list(contract["modifier_types"]):
            problems.append(f"{label}: modifier order={got}, expected {contract['modifier_types']}")
    if "modifier_params" in contract:
        for mtype, expected in contract["modifier_params"].items():
            found = [m for m in mods if m.get("type") == mtype]
            if len(found) != 1:
                problems.append(f"{label}: modifier {mtype} count={len(found)}, "
                                "expected 1 for parameter contract")
                continue
            params = found[0].get("params") or {}
            for key, want in expected.items():
                value = params.get(key)
                if (isinstance(want, (list, tuple)) and len(want) == 2
                        and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in want)):
                    lo, hi = want
                    if (not isinstance(value, (int, float)) or isinstance(value, bool)
                            or not (lo - 1e-9 <= value <= hi + 1e-9)):
                        problems.append(f"{label}: modifier {mtype}.{key}={value!r}, "
                                        f"expected {lo}..{hi}")
                elif value != want:
                    problems.append(f"{label}: modifier {mtype}.{key}={value!r}, expected {want!r}")
    if "self_intersections" in contract:
        got = entry.get("self_intersections")
        if got != contract["self_intersections"]:
            problems.append(f"{label}: self_intersections={got}, expected {contract['self_intersections']}")
    pre = contract.get("pre_solidify")
    if pre is not None:
        item = entry.get("pre_solidify")
        if item is None:
            problems.append(f"{label}: pre_solidify evidence missing")
        else:
            t = item.get("topology", {})
            for key, want in pre.get("topology", {}).items():
                if t.get(key) != want:
                    problems.append(f"{label}: pre_solidify topology.{key}={t.get(key)!r}, expected {want!r}")
            problems += [f"{label}: pre_solidify {p}"
                         for p in _loop_counts(item, pre, "pre_solidify.")]
            if "self_intersections" in pre and item.get("self_intersections") != pre["self_intersections"]:
                problems.append(f"{label}: pre_solidify self_intersections="
                                f"{item.get('self_intersections')}, expected {pre['self_intersections']}")
    return problems