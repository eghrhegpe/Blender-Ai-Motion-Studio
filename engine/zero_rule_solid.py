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


def penetration_info(part_a, bvh_a, part_b, bvh_b, eps=1e-9, max_edges=600):
    """Inside-vertex depth plus edge-inside interval depth for crossing parts."""
    va = part_a.get("vertices") or []
    vb = part_b.get("vertices") or []
    inside_a, inside_b = [], []
    depth = 0.0
    for v in va:
        if point_inside(tuple(v), bvh_b, eps) == 1:
            inside_a.append(v)
            n = bvh_b.nearest_point(tuple(v))
            if n:
                depth = max(depth, n[0])
    for v in vb:
        if point_inside(tuple(v), bvh_a, eps) == 1:
            inside_b.append(v)
            n = bvh_a.nearest_point(tuple(v))
            if n:
                depth = max(depth, n[0])
    # edge crossing interval depth (handles thin plates pierced by a solid)
    edges_a = []
    seen = set()
    for tri in part_a.get("triangles") or []:
        for i in range(3):
            e = tuple(sorted((tri[i], tri[(i + 1) % 3])))
            if e not in seen:
                seen.add(e); edges_a.append(e)
    edges_b = []
    seen_b = set()
    for tri in part_b.get("triangles") or []:
        for i in range(3):
            e = tuple(sorted((tri[i], tri[(i + 1) % 3])))
            if e not in seen_b:
                seen_b.add(e); edges_b.append(e)
    edges_checked = 0
    for edge_list, pts, other_bvh in ((edges_a, va, bvh_b), (edges_b, vb, bvh_a)):
        for i, j in edge_list[:max_edges]:
            edges_checked += 1
            p, q = tuple(pts[i]), tuple(pts[j])
            pi = point_inside(p, other_bvh, eps)
            qi = point_inside(q, other_bvh, eps)
            for sample in _edge_inside_samples(p, q, other_bvh, pi == 1, qi == 1):
                n = other_bvh.nearest_point(sample)
                if n and n[0] > depth:
                    depth = n[0]
            if edges_checked >= max_edges:
                break
        if edges_checked >= max_edges:
            break
    return {
        "inside_vertices_a": len(inside_a), "inside_vertices_b": len(inside_b),
        "inside_vertex_total": len(va) + len(vb),
        "penetration_depth_m": round(depth, 6), "edges_checked": edges_checked,
    }


def classify_solid_relation(part_a, bvh_a, part_b, bvh_b, gap_m, contact_tol,
                            scene_span, near_gap_factor=5.0):
    """Classify one solid/part pair; callers must supply BVHs built once."""
    gap = max(0.0, float(gap_m))
    crossing = False
    crossing_tested = 0
    depth = 0.0
    inside = {"inside_vertices_a": 0, "inside_vertices_b": 0,
              "inside_vertex_total": len(part_a.get("vertices") or []) + len(part_b.get("vertices") or []),
              "edges_checked": 0}
    geom_eps = max(1e-6, 1e-5 * max(1.0, scene_span))
    if gap > contact_tol:
        relation = "near_gap" if gap <= near_gap_factor * contact_tol else "far_gap"
        uncertainty = ["geometric gap only; decorative vs accidental intent cannot be inferred"]
    else:
        crossing, crossing_tested = any_proper_crossing(bvh_a, bvh_b, eps=geom_eps)
        if not crossing:
            relation = "touching"
            uncertainty = ["coplanar/surface-distance contact; does not verify load-bearing area"]
        else:
            inside = penetration_info(part_a, bvh_a, part_b, bvh_b, eps=geom_eps)
            depth = inside["penetration_depth_m"]
            pen_tol = max(1e-4, 0.005 * scene_span)
            relation = "shallow_penetration" if depth <= pen_tol else "deep_embedding"
            uncertainty = ["penetration depth is an edge/vertex proxy, not exact boolean solid depth"]
    pen_tol = max(1e-4, 0.005 * scene_span)
    return {
        "relation": relation, "gap_m": round(gap, 6),
        "penetration_depth_m": round(depth, 6),
        "penetration_ratio": round(depth / pen_tol, 4) if pen_tol else None,
        "penetration_tolerance_m": round(pen_tol, 6),
        "crossing": bool(crossing), "crossing_pairs_tested": crossing_tested,
        "inside_vertices_a": inside.get("inside_vertices_a", 0),
        "inside_vertices_b": inside.get("inside_vertices_b", 0),
        "edges_checked": inside.get("edges_checked", 0),
        "connected": relation in ("touching", "shallow_penetration", "deep_embedding"),
        "valid_contact": relation in ("touching", "shallow_penetration"),
        "uncertainty": uncertainty,
    }
