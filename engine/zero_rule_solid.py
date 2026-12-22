"""Deterministic solid spatial-relation analysis for zero-rule shadow semantics.

Distinguishes touching contact, shallow surface penetration, deep embedding and
surface gaps using exact triangle geometry + BVH queries.  It never trusts object
names or course ids, and never claims intent: a far gap may be decorative or a
defect, so the caller gets both geometry and explicit uncertainty.
"""
import math

from engine import geometry_math as gm

RAY_DIR = (0.3729, 0.6151, 0.6947)
DEFAULT_EPS = 1e-9


def geom_eps_for(scene_span):
    """Scale-relative geometric epsilon (never an absolute millimetre floor)."""
    return max(1e-10, 1e-5 * max(float(scene_span or 0.0), 0.0))


def penetration_tolerance(scene_span):
    """Scale-relative shallow/deep threshold used by every caller."""
    return max(1e-9, 0.005 * max(float(scene_span or 0.0), 0.0))


def part_tris(part):
    verts = part.get("vertices") or []
    out = []
    for tri in part.get("triangles") or []:
        if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
            out.append((tuple(float(x) for x in verts[tri[0]]),
                        tuple(float(x) for x in verts[tri[1]]),
                        tuple(float(x) for x in verts[tri[2]])))
    return out


def _bbox_overlap(a, b, eps=DEFAULT_EPS):
    return not (a.hi[0] < b.lo[0] - eps or b.hi[0] < a.lo[0] - eps or
                a.hi[1] < b.lo[1] - eps or b.hi[1] < a.lo[1] - eps or
                a.hi[2] < b.lo[2] - eps or b.hi[2] < a.lo[2] - eps)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _tri_proper_cross(t1, t2, eps=1e-9):
    """True only for a non-coplanar crossing (shared faces/edges are contact)."""
    a, b, c = t2
    n = _cross(_sub(b, a), _sub(c, a))
    ln = math.sqrt(_dot(n, n))
    if ln <= 1e-14:
        return False
    d = [_dot(_sub(p, a), n) / ln for p in t1]
    if not ((any(x > eps for x in d) and any(x < -eps for x in d))):
        return False
    for i in range(3):
        p, q = t1[i], t1[(i + 1) % 3]
        if (d[i] > eps and d[(i + 1) % 3] < -eps) or (d[i] < -eps and d[(i + 1) % 3] > eps):
            if gm.segment_triangle_intersection(p, q, *t2, eps=1e-10):
                return True
    return False


def any_proper_crossing(bvh_a, bvh_b, eps=1e-9):
    """BVH-pruned check for any crossing triangle pair (contact alone is false)."""
    if not bvh_a.tris or not bvh_b.tris:
        return False, 0
    stack = [(bvh_a.root, bvh_b.root)]
    tested = 0
    while stack:
        na, nb = stack.pop()
        if not _bbox_overlap(na, nb, eps):
            continue
        if na.items is not None and nb.items is not None:
            for i in na.items:
                for j in nb.items:
                    tested += 1
                    if _tri_proper_cross(bvh_a.tris[i], bvh_b.tris[j], eps):
                        return True, tested
            continue
        if na.items is not None:
            stack.append((na, nb.left)); stack.append((na, nb.right))
        elif nb.items is not None:
            stack.append((na.left, nb)); stack.append((na.right, nb))
        else:
            stack.append((na.left, nb.left)); stack.append((na.left, nb.right))
            stack.append((na.right, nb.left)); stack.append((na.right, nb.right))
    return False, tested


def point_inside(point, bvh, eps=1e-8):
    """Return 1 inside, 0 on boundary, -1 outside (ray parity + boundary check)."""
    if not bvh.tris:
        return -1
    root = bvh.root
    if any(point[k] < root.lo[k] - eps or point[k] > root.hi[k] + eps for k in range(3)):
        return -1
    nearest = bvh.nearest_point(point)
    if nearest is None:
        return -1
    if nearest[0] <= eps:
        return 0
    dx, dy, dz = RAY_DIR
    dl = math.sqrt(dx * dx + dy * dy + dz * dz)
    d = (dx / dl, dy / dl, dz / dl)
    origin = tuple(point)
    hits = 0
    travelled = 0.0
    for _ in range(128):
        res = bvh.ray_cast(origin, d, max_dist=1e9)
        if res is None:
            break
        t, hit, _idx = res
        hits += 1
        travelled += t + 1e-7
        origin = (hit[0] + d[0] * 1e-7, hit[1] + d[1] * 1e-7, hit[2] + d[2] * 1e-7)
        if travelled > 1e7:
            break
    return 1 if hits % 2 == 1 else -1


def _edge_inside_samples(p, q, other_bvh, p_inside, q_inside, per_interval=3):
    """Return sample points lying strictly inside the other mesh on p-q."""
    d = _sub(q, p)
    if _dot(d, d) <= 1e-24:
        return []
    hits = []
    origin = p
    base_t = 0.0
    remaining = 1.0
    for _ in range(32):
        res = other_bvh.ray_cast(origin, d, max_dist=remaining)
        if res is None:
            break
        t, hit, _idx = res
        if t <= 1e-9:
            step = 1e-6
            origin = (hit[0] + d[0] * step, hit[1] + d[1] * step, hit[2] + d[2] * step)
            base_t += step
            remaining = 1.0 - base_t
            if remaining <= 1e-9:
                break
            continue
        hits.append(base_t + t)
        step = t + 1e-6
        base_t += step
        remaining = 1.0 - base_t
        if remaining <= 1e-9:
            break
        origin = (origin[0] + d[0] * step, origin[1] + d[1] * step, origin[2] + d[2] * step)
    hits.sort()
    intervals = []
    state = bool(p_inside)
    last = 0.0
    for h in hits:
        if h < last - 1e-9:
            continue
        if state and h > last + 1e-9:
            intervals.append((last, min(h, 1.0)))
        last = h
        state = not state
    if state and last < 1.0 - 1e-9:
        intervals.append((last, 1.0))
    if q_inside and not intervals and not hits:
        intervals.append((0.0, 1.0))
    samples = []
    for a, b in intervals:
        if b - a <= 1e-9:
            continue
        for j in range(per_interval):
            t = a + (b - a) * ((j + 0.5) / per_interval)
            samples.append((p[0] + d[0] * t, p[1] + d[1] * t, p[2] + d[2] * t))
    return samples


def _edge_bbox_overlaps(p, q, bvh, eps):
    root = bvh.root
    for k in range(3):
        lo = p[k] if p[k] < q[k] else q[k]
        hi = q[k] if p[k] < q[k] else p[k]
        if hi < root.lo[k] - eps or lo > root.hi[k] + eps:
            return False
    return True


def penetration_info(part_a, bvh_a, part_b, bvh_b, eps=1e-9, max_edges=600):
    """Inside-vertex depth plus edge-inside interval depth for crossing parts.

    Point-in-mesh status is cached per vertex and edges whose bbox is outside
    the other mesh are skipped, so large real meshes stay deterministic and
    bounded without weakening the internal depth proxy.
    """
    va = part_a.get("vertices") or []
    vb = part_b.get("vertices") or []
    inside_a, inside_b = [], []
    depth = 0.0

    def inside_flags(verts, other_bvh):
        cache = []
        for v in verts:
            pt = tuple(v)
            flag = point_inside(pt, other_bvh, eps)
            cache.append(flag)
            if flag == 1:
                n = other_bvh.nearest_point(pt)
                if n:
                    nonlocal depth
                    if n[0] > depth:
                        depth = n[0]
        return cache

    flags_a = inside_flags(va, bvh_b)
    flags_b = inside_flags(vb, bvh_a)
    inside_a = [v for v, f in zip(va, flags_a) if f == 1]
    inside_b = [v for v, f in zip(vb, flags_b) if f == 1]

    def unique_edges(part):
        edges, seen = [], set()
        for tri in part.get("triangles") or []:
            for i in range(3):
                e = tuple(sorted((tri[i], tri[(i + 1) % 3])))
                if e not in seen:
                    seen.add(e); edges.append(e)
        return edges

    edges_checked = 0
    for pts, flags, edges, other_bvh in (
            (va, flags_a, unique_edges(part_a), bvh_b),
            (vb, flags_b, unique_edges(part_b), bvh_a)):
        for i, j in edges:
            if edges_checked >= max_edges:
                break
            p, q = tuple(pts[i]), tuple(pts[j])
            if not _edge_bbox_overlaps(p, q, other_bvh, eps):
                continue
            edges_checked += 1
            for sample in _edge_inside_samples(p, q, other_bvh,
                                               flags[i] == 1, flags[j] == 1):
                n = other_bvh.nearest_point(sample)
                if n and n[0] > depth:
                    depth = n[0]
        if edges_checked >= max_edges:
            break
    return {
        "inside_vertices_a": len(inside_a), "inside_vertices_b": len(inside_b),
        "inside_vertex_total": len(va) + len(vb),
        "penetration_depth_m": depth, "edges_checked": edges_checked,
        "point_in_mesh_tests": len(va) + len(vb),
    }


def _bbox_inside(inner, outer, eps):
    return all(inner.lo[k] >= outer.lo[k] - eps and inner.hi[k] <= outer.hi[k] + eps
               for k in range(3))


def containment_info(part_a, bvh_a, part_b, bvh_b, eps=1e-9):
    """Detect full solid containment using root-AABB prefilter + vertex parity.

    Checks only directions whose inner bbox is nested in the outer bbox.  A
    body is reported contained when every vertex is strictly inside the other
    mesh and the surfaces do not cross.  Open outer meshes remain uncertain
    and are flagged by the caller.
    """
    def check(inner_part, outer_bvh):
        verts = inner_part.get("vertices") or []
        if not verts:
            return {"contained": False, "inside": 0, "total": 0,
                    "fraction": 0.0, "depth_m": 0.0}
        inside = 0
        depth = 0.0
        for v in verts:
            pt = tuple(v)
            if point_inside(pt, outer_bvh, eps) == 1:
                inside += 1
                n = outer_bvh.nearest_point(pt)
                if n and n[0] > depth:
                    depth = n[0]
        return {"contained": inside == len(verts), "inside": inside,
                "total": len(verts), "fraction": round(inside / len(verts), 4),
                "depth_m": depth}

    nested_a = _bbox_inside(bvh_a.root, bvh_b.root, eps)
    nested_b = _bbox_inside(bvh_b.root, bvh_a.root, eps)
    a_in_b = check(part_a, bvh_b) if nested_a else None
    b_in_a = check(part_b, bvh_a) if nested_b else None
    point_tests = (len(part_a.get("vertices") or []) if nested_a else 0) + (
        len(part_b.get("vertices") or []) if nested_b else 0)
    if a_in_b and a_in_b["contained"] or b_in_a and b_in_a["contained"]:
        if a_in_b and a_in_b["contained"] and b_in_a and b_in_a["contained"]:
            direction = "coincident_nested"
        elif a_in_b and a_in_b["contained"]:
            direction = "a_inside_b"
        else:
            direction = "b_inside_a"
        info = (a_in_b if direction in ("a_inside_b", "coincident_nested")
                else b_in_a)
        return {"contained": True, "direction": direction,
                "a_inside_b": bool(a_in_b and a_in_b["contained"]),
                "b_inside_a": bool(b_in_a and b_in_a["contained"]),
                "inside_fraction": info["fraction"], "depth_m": info["depth_m"],
                "inside_vertices_a": (a_in_b or {}).get("inside", 0),
                "inside_vertices_b": (b_in_a or {}).get("inside", 0),
                "point_in_mesh_tests": point_tests}
    return {"contained": False, "direction": None, "a_inside_b": False,
            "b_inside_a": False, "inside_fraction": 0.0, "depth_m": 0.0,
            "inside_vertices_a": (a_in_b or {}).get("inside", 0),
            "inside_vertices_b": (b_in_a or {}).get("inside", 0),
            "point_in_mesh_tests": point_tests}

def classify_solid_relation(part_a, bvh_a, part_b, bvh_b, gap_m, contact_tol,
                            scene_span, near_gap_factor=5.0):
    """Classify one solid/part pair; callers must supply BVHs built once.

    Relations: touching, shallow_penetration, deep_embedding, contained,
    near_gap, far_gap.  Containment is checked even when surface distance is
    large, because a fully enclosed body has no crossing surface and a
    positive surface gap.  All thresholds scale with scene_span.
    """
    gap = max(0.0, float(gap_m))
    crossing = False
    crossing_tested = 0
    depth = 0.0
    inside = {"inside_vertices_a": 0, "inside_vertices_b": 0,
              "inside_vertex_total": len(part_a.get("vertices") or []) + len(part_b.get("vertices") or []),
              "edges_checked": 0}
    containment = {"contained": False, "direction": None, "a_inside_b": False,
                   "b_inside_a": False, "inside_fraction": 0.0, "depth_m": 0.0}
    geom_eps = geom_eps_for(scene_span)
    pen_tol = penetration_tolerance(scene_span)
    nested = (_bbox_inside(bvh_a.root, bvh_b.root, geom_eps)
              or _bbox_inside(bvh_b.root, bvh_a.root, geom_eps))
    point_tests = 0
    containment_checks = 0

    if gap > contact_tol and not nested:
        relation = "near_gap" if gap <= near_gap_factor * contact_tol else "far_gap"
        uncertainty = ["geometric gap only; decorative vs accidental intent cannot be inferred"]
    else:
        crossing, crossing_tested = any_proper_crossing(bvh_a, bvh_b, eps=geom_eps)
        if not crossing:
            if gap > contact_tol and nested:
                containment_checks = 1
                containment = containment_info(part_a, bvh_a, part_b, bvh_b, eps=geom_eps)
                point_tests += containment.get("point_in_mesh_tests", 0)
                if containment["contained"]:
                    relation = "contained"
                    depth = containment["depth_m"]
                    inside["inside_vertices_a"] = containment.get("inside_vertices_a", 0)
                    inside["inside_vertices_b"] = containment.get("inside_vertices_b", 0)
                    uncertainty = [
                        "full containment inferred from vertex point-in-mesh parity; depends on closed outer mesh",
                        "contained bodies share no surface contact; design intent is not inferred",
                    ]
                else:
                    relation = "near_gap" if gap <= near_gap_factor * contact_tol else "far_gap"
                    uncertainty = ["geometric gap only; decorative vs accidental intent cannot be inferred"]
            else:
                relation = "touching"
                uncertainty = ["coplanar/surface-distance contact; does not verify load-bearing area"]
        else:
            inside = penetration_info(part_a, bvh_a, part_b, bvh_b, eps=geom_eps)
            point_tests += inside.get("point_in_mesh_tests", 0)
            depth = inside["penetration_depth_m"]
            relation = "shallow_penetration" if depth <= pen_tol else "deep_embedding"
            uncertainty = ["penetration depth is an edge/vertex proxy, not exact boolean solid depth"]
    out = {
        "relation": relation, "gap_m": round(gap, 9),
        "penetration_depth_m": round(depth, 9),
        "penetration_ratio": round(depth / pen_tol, 4) if pen_tol else None,
        "penetration_tolerance_m": round(pen_tol, 6),
        "crossing": bool(crossing), "crossing_pairs_tested": crossing_tested,
        "nested_bbox": bool(nested), "containment_checks": containment_checks,
        "point_in_mesh_tests": point_tests,
        "inside_vertices_a": inside.get("inside_vertices_a", 0),
        "inside_vertices_b": inside.get("inside_vertices_b", 0),
        "edges_checked": inside.get("edges_checked", 0),
        "containment": {
            "contained": bool(containment.get("contained")),
            "direction": containment.get("direction"),
            "a_inside_b": bool(containment.get("a_inside_b")),
            "b_inside_a": bool(containment.get("b_inside_a")),
            "inside_fraction": containment.get("inside_fraction", 0.0),
        },
        "connected": relation in ("touching", "shallow_penetration", "deep_embedding", "contained"),
        "valid_contact": relation in ("touching", "shallow_penetration"),
        "uncertainty": uncertainty,
    }
    return out
