"""Course-independent exact triangle geometry (L1).

Pure Python so the same code runs in system Python tests and inside Blender.
All triangle inputs are sequences of three 3D points ``(x, y, z)``.

Key entry points:
  closest_point_triangle(p, a, b, c) -> (point, squared_distance)
  segment_segment_closest(p1, q1, p2, q2) -> (p, q, squared_distance)
  segment_triangle_intersection(p, q, a, b, c) -> None | (hit, t)
  triangle_triangle_distance(t1, t2) -> dict(distance, point_a, point_b, kind)
  closest_triangle_pair(tris_a, tris_b, ...) -> BVH-pruned exact minimum
  brute_min_distance(tris_a, tris_b) -> exhaustive reference

Robustness contract:
  * edge-through-face and coplanar overlap return distance 0;
  * degenerate triangles degrade to their longest edge or a point;
  * near-parallel thin triangles never divide by zero;
  * BVH pruning uses AABB lower bounds and can be cross-checked against brute force.
"""
import math

EPS = 1e-12
AREA_EPS = 1e-14


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _len2(a):
    return _dot(a, a)


def _len(a):
    return math.sqrt(max(0.0, _len2(a)))


def _dist2(a, b):
    return _len2(_sub(a, b))


def _dist(a, b):
    return _len(_sub(a, b))


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def _area2(tri):
    a, b, c = tri
    return _len(_cross(_sub(b, a), _sub(c, a)))


def _is_degenerate(tri, eps=1e-12):
    a, b, c = tri
    ab, ac = _sub(b, a), _sub(c, a)
    return _len(_cross(ab, ac)) <= AREA_EPS or max(_len2(ab), _len2(ac)) <= eps


def closest_point_triangle(p, a, b, c):
    """Closest point on triangle abc to p, with squared distance (Ericson)."""
    ab, ac, ap = _sub(b, a), _sub(c, a), _sub(p, a)
    d1, d2 = _dot(ab, ap), _dot(ac, ap)
    if d1 <= 0.0 and d2 <= 0.0:
        return a, _dist2(p, a)
    bp = _sub(p, b)
    d3, d4 = _dot(ab, bp), _dot(ac, bp)
    if d3 >= 0.0 and d4 <= d3:
        return b, _dist2(p, b)
    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        denom = d1 - d3
        q = _lerp(a, b, d1 / denom) if abs(denom) > EPS else a
        return q, _dist2(p, q)
    cp = _sub(p, c)
    d5, d6 = _dot(ab, cp), _dot(ac, cp)
    if d6 >= 0.0 and d5 <= d6:
        return c, _dist2(p, c)
    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        denom = d2 - d6
        q = _lerp(a, c, d2 / denom) if abs(denom) > EPS else a
        return q, _dist2(p, q)
    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        denom = (d4 - d3) + (d5 - d6)
        q = _lerp(b, c, (d4 - d3) / denom) if abs(denom) > EPS else b
        return q, _dist2(p, q)
    denom = va + vb + vc
    if abs(denom) < 1e-30:
        # Numerically collinear fallback: closest point among the three edges.
        best = (a, _dist2(p, a))
        for x, y in ((a, b), (b, c), (c, a)):
            q, d2 = _point_segment(p, x, y)
            if d2 < best[1]:
                best = (q, d2)
        return best
    inv = 1.0 / denom
    v, w = vb * inv, vc * inv
    q = (a[0] + ab[0] * v + ac[0] * w,
         a[1] + ab[1] * v + ac[1] * w,
         a[2] + ab[2] * v + ac[2] * w)
    return q, _dist2(p, q)


def _point_segment(p, a, b):
    ab = _sub(b, a)
    denom = _len2(ab)
    if denom <= EPS:
        return a, _dist2(p, a)
    t = max(0.0, min(1.0, _dot(_sub(p, a), ab) / denom))
    q = _lerp(a, b, t)
    return q, _dist2(p, q)


def segment_segment_closest(p1, q1, p2, q2):
    """Closest points on two line segments, with squared distance."""
    d1, d2, r = _sub(q1, p1), _sub(q2, p2), _sub(p1, p2)
    a, e, f = _dot(d1, d1), _dot(d2, d2), _dot(d2, r)
    eps = 1e-14
    if a <= eps and e <= eps:
        return p1, p2, _dist2(p1, p2)
    if a <= eps:
        s = 0.0
        t = max(0.0, min(1.0, f / e))
    else:
        c = _dot(d1, r)
        if e <= eps:
            t = 0.0
            s = max(0.0, min(1.0, -c / a))
        else:
            b = _dot(d1, d2)
            denom = a * e - b * b
            s = max(0.0, min(1.0, (b * f - c * e) / denom)) if denom > eps else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0
                s = max(0.0, min(1.0, -c / a))
            elif t > 1.0:
                t = 1.0
                s = max(0.0, min(1.0, (b - c) / a))
    c1, c2 = _lerp(p1, q1, s), _lerp(p2, q2, t)
    return c1, c2, _dist2(c1, c2)


def _project_2d(pt, drop):
    if drop == 0:
        return (pt[1], pt[2])
    if drop == 1:
        return (pt[0], pt[2])
    return (pt[0], pt[1])


def _edge_2d(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _point_in_tri_2d(p, a, b, c, eps=1e-10):
    d1 = _edge_2d(a, b, p)
    d2 = _edge_2d(b, c, p)
    d3 = _edge_2d(c, a, p)
    neg = d1 < -eps or d2 < -eps or d3 < -eps
    pos = d1 > eps or d2 > eps or d3 > eps
    return not (neg and pos)


def _seg_intersect_2d(p, q, a, b, eps=1e-10):
    def orient(x, y, z):
        return (y[0] - x[0]) * (z[1] - x[1]) - (y[1] - x[1]) * (z[0] - x[0])
    o1, o2 = orient(p, q, a), orient(p, q, b)
    o3, o4 = orient(a, b, p), orient(a, b, q)
    if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and \
            ((o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)):
        return True
    def on_seg(x, y, z):
        return (min(x[0], y[0]) - eps <= z[0] <= max(x[0], y[0]) + eps and
                min(x[1], y[1]) - eps <= z[1] <= max(x[1], y[1]) + eps)
    if abs(o1) <= eps and on_seg(p, q, a):
        return True
    if abs(o2) <= eps and on_seg(p, q, b):
        return True
    if abs(o3) <= eps and on_seg(a, b, p):
        return True
    if abs(o4) <= eps and on_seg(a, b, q):
        return True
    return False


def _coplanar_drop(normal):
    ax = abs(normal[0])
    ay = abs(normal[1])
    az = abs(normal[2])
    if ax >= ay and ax >= az:
        return 0
    if ay >= az:
        return 1
    return 2


def _segment_triangle_coplanar(p, q, tri, drop, eps=1e-10):
    p2, q2 = _project_2d(p, drop), _project_2d(q, drop)
    a2, b2, c2 = (_project_2d(pt, drop) for pt in tri)
    if _point_in_tri_2d(p2, a2, b2, c2, eps) or _point_in_tri_2d(q2, a2, b2, c2, eps):
        return True
    return (_seg_intersect_2d(p2, q2, a2, b2, eps) or
            _seg_intersect_2d(p2, q2, b2, c2, eps) or
            _seg_intersect_2d(p2, q2, c2, a2, eps))


def segment_triangle_intersection(p, q, a, b, c, eps=1e-10):
    """Return ``(hit_point, t)`` if segment p-q intersects triangle abc.

    Handles non-coplanar Möller-Trumbore hits and coplanar segment/triangle overlap.
    Degenerate triangles are rejected here; callers use triangle_triangle_distance
    for their exact segment/point degradation.
    """
    if _len(_cross(_sub(b, a), _sub(c, a))) <= AREA_EPS:
        return None
    d = _sub(q, p)
    e1, e2 = _sub(b, a), _sub(c, a)
    n = _cross(e1, e2)
    nl = _len(n)
    if nl <= EPS:
        return None
    det = _dot(d, n)
    if abs(det) <= eps * nl:
        # Parallel: only coplanar segments matter.
        if abs(_dot(_sub(p, a), n)) > eps * nl:
            return None
        drop = _coplanar_drop(n)
        if _segment_triangle_coplanar(p, q, (a, b, c), drop, eps):
            # Best parameter: closest point of segment to triangle centroid.
            t = max(0.0, min(1.0, _dot(_sub(_centroid_tri((a, b, c)), p), d) / max(_len2(d), EPS)))
            return _lerp(p, q, t), t
        return None
    # Möller-Trumbore.
    h = _cross(d, e2)
    det2 = _dot(e1, h)
    if abs(det2) <= EPS:
        return None
    inv = 1.0 / det2
    s = _sub(p, a)
    u = inv * _dot(s, h)
    if u < -eps or u > 1.0 + eps:
        return None
    qv = _cross(s, e1)
    v = inv * _dot(d, qv)
    if v < -eps or u + v > 1.0 + eps:
        return None
    t = inv * _dot(e2, qv)
    if t < -eps or t > 1.0 + eps:
        return None
    t = max(0.0, min(1.0, t))
    return _lerp(p, q, t), t


def _centroid_tri(tri):
    a, b, c = tri
    return ((a[0] + b[0] + c[0]) / 3.0,
            (a[1] + b[1] + c[1]) / 3.0,
            (a[2] + b[2] + c[2]) / 3.0)


def _triangles_coplanar_overlap(t1, t2, eps=1e-10):
    n = _cross(_sub(t1[1], t1[0]), _sub(t1[2], t1[0]))
    nl = _len(n)
    if nl <= EPS:
        return False
    # Must be coplanar: both t2 vertices on the plane.
    for p in t2:
        if abs(_dot(_sub(p, t1[0]), n)) > eps * nl:
            return False
    drop = _coplanar_drop(n)
    a = [_project_2d(p, drop) for p in t1]
    b = [_project_2d(p, drop) for p in t2]
    # SAT on edge normals of both triangles.
    for poly in (a, b):
        for i in range(3):
            u, v = poly[i], poly[(i + 1) % 3]
            ax = (-(v[1] - u[1]), v[0] - u[0])
            la = math.hypot(*ax)
            if la <= EPS:
                continue
            ax = (ax[0] / la, ax[1] / la)
            pa = [pt[0] * ax[0] + pt[1] * ax[1] for pt in a]
            pb = [pt[0] * ax[0] + pt[1] * ax[1] for pt in b]
            if max(pa) < min(pb) - eps or max(pb) < min(pa) - eps:
                return False
    return True


def triangles_intersect(t1, t2, eps=1e-10):
    """True when two triangles share any point (including coplanar overlap)."""
    if _is_degenerate(t1) or _is_degenerate(t2):
        return _degenerate_triangles_intersect(t1, t2, eps)
    if _triangles_coplanar_overlap(t1, t2, eps):
        return True
    for i in range(3):
        if segment_triangle_intersection(t1[i], t1[(i + 1) % 3], *t2, eps=eps):
            return True
    for i in range(3):
        if segment_triangle_intersection(t2[i], t2[(i + 1) % 3], *t1, eps=eps):
            return True
    return False


def _longest_segment(tri):
    pts = list(tri)
    best = (pts[0], pts[0], -1.0)
    for i in range(3):
        for j in range(i + 1, 3):
            d2 = _dist2(pts[i], pts[j])
            if d2 > best[2]:
                best = (pts[i], pts[j], d2)
    return best[0], best[1]


def _degenerate_triangles_intersect(t1, t2, eps=1e-10):
    a1, b1 = _longest_segment(t1)
    a2, b2 = _longest_segment(t2)
    if _is_degenerate(t2):
        _p, _q, d2 = segment_segment_closest(a1, b1, a2, b2)
        return d2 <= eps * eps
    return bool(segment_triangle_intersection(a1, b1, *t2, eps=eps) or
                segment_triangle_intersection(a2, b2, *t1, eps=eps))


def _seg_seg_candidates(s1, s2):
    p1, q1 = s1
    p2, q2 = s2
    best = (float("inf"), None, None, None)
    for p in (p1, q1):
        for q in (p2, q2):
            # endpoint-to-triangle candidates are handled by caller
            pass
    for i in range(3):
        for j in range(3):
            pass
    c1, c2, d2 = segment_segment_closest(p1, q1, p2, q2)
    if d2 < best[0]:
        best = (d2, c1, c2, "edge_edge")
    return best


def triangle_triangle_distance(t1, t2):
    """Exact minimum distance between two triangles.

    Returns ``{"distance", "point_a", "point_b", "kind"}`` where kind is one of
    ``intersect``, ``coplanar_overlap``, ``vertex_face``, ``edge_edge`` or
    ``degenerate``.
    """
    d1, d2 = _is_degenerate(t1), _is_degenerate(t2)
    if not d1 and not d2:
        if _triangles_coplanar_overlap(t1, t2):
            c = _centroid_tri(t1)
            return {"distance": 0.0, "point_a": c, "point_b": c, "kind": "coplanar_overlap"}
        hit = None
        for i in range(3):
            got = segment_triangle_intersection(t1[i], t1[(i + 1) % 3], *t2)
            if got:
                hit = got[0]
                break
        if hit is None:
            for i in range(3):
                got = segment_triangle_intersection(t2[i], t2[(i + 1) % 3], *t1)
                if got:
                    hit = got[0]
                    break
        if hit is not None:
            return {"distance": 0.0, "point_a": hit, "point_b": hit, "kind": "intersect"}
    if d1 or d2:
        a1, b1 = _longest_segment(t1)
        a2, b2 = _longest_segment(t2)
        # Segment endpoints/triangle faces.
        best = (float("inf"), None, None, "degenerate")
        if d1 and d2:
            c1, c2, d2v = segment_segment_closest(a1, b1, a2, b2)
            return {"distance": math.sqrt(max(0.0, d2v)), "point_a": c1, "point_b": c2,
                    "kind": "degenerate" if d2v > 0 else "intersect"}
        seg, tri = ((a1, b1), t2) if d1 else ((a2, b2), t1)
        for end in seg:
            q, d2v = closest_point_triangle(end, tri[0], tri[1], tri[2])
            p, qq = (end, q) if d1 else (q, end)
            if d2v < best[0]:
                best = (d2v, p, qq, "degenerate")
        for i in range(3):
            e = (tri[i], tri[(i + 1) % 3])
            c1, c2, d2v = segment_segment_closest(seg[0], seg[1], e[0], e[1])
            if d2v < best[0]:
                p, qq = (c1, c2) if d1 else (c2, c1)
                best = (d2v, p, qq, "degenerate")
        return {"distance": math.sqrt(max(0.0, best[0])), "point_a": best[1],
                "point_b": best[2], "kind": best[3]}
    best = (float("inf"), None, None, None)
    for p in t1:
        q, d2v = closest_point_triangle(p, t2[0], t2[1], t2[2])
        if d2v < best[0]:
            best = (d2v, p, q, "vertex_face")
    for p in t2:
        q, d2v = closest_point_triangle(p, t1[0], t1[1], t1[2])
        if d2v < best[0]:
            best = (d2v, q, p, "vertex_face")
    for i in range(3):
        for j in range(3):
            c1, c2, d2v = segment_segment_closest(t1[i], t1[(i + 1) % 3],
                                                  t2[j], t2[(j + 1) % 3])
            if d2v < best[0]:
                best = (d2v, c1, c2, "edge_edge")
    return {"distance": math.sqrt(max(0.0, best[0])), "point_a": best[1],
            "point_b": best[2], "kind": best[3]}


# ------------------------------------------------------------------ AABB BVH

def _bbox(tri):
    xs = (tri[0][0], tri[1][0], tri[2][0])
    ys = (tri[0][1], tri[1][1], tri[2][1])
    zs = (tri[0][2], tri[1][2], tri[2][2])
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _bbox_union(a, b):
    return ((min(a[0][0], b[0][0]), min(a[0][1], b[0][1]), min(a[0][2], b[0][2])),
            (max(a[1][0], b[1][0]), max(a[1][1], b[1][1]), max(a[1][2], b[1][2])))


def _bbox_dist(lo1, hi1, lo2, hi2):
    d2 = 0.0
    for k in range(3):
        gap = 0.0
        if hi1[k] < lo2[k]:
            gap = lo2[k] - hi1[k]
        elif hi2[k] < lo1[k]:
            gap = lo1[k] - hi2[k]
        d2 += gap * gap
    return math.sqrt(d2)


class _Node:
    __slots__ = ("lo", "hi", "left", "right", "items")

    def __init__(self, lo, hi, left=None, right=None, items=None):
        self.lo, self.hi = lo, hi
        self.left, self.right = left, right
        self.items = items


def _build_bvh(items, boxes, centers, leaf_size=6):
    lo = (min(boxes[i][0][0] for i in items),
          min(boxes[i][0][1] for i in items),
          min(boxes[i][0][2] for i in items))
    hi = (max(boxes[i][1][0] for i in items),
          max(boxes[i][1][1] for i in items),
          max(boxes[i][1][2] for i in items))
    if len(items) <= leaf_size:
        return _Node(lo, hi, items=list(items))
    spans = [hi[k] - lo[k] for k in range(3)]
    axis = max(range(3), key=lambda k: spans[k])
    ordered = sorted(items, key=lambda i: centers[i][axis])
    mid = len(ordered) // 2
    return _Node(lo, hi,
                 _build_bvh(ordered[:mid], boxes, centers, leaf_size),
                 _build_bvh(ordered[mid:], boxes, centers, leaf_size))


class TriangleBVH:
    """Static AABB hierarchy over triangles (oriented bounding boxes union)."""

    def __init__(self, tris, leaf_size=6):
        self.tris = list(tris)
        self.boxes = [_bbox(t) for t in self.tris]
        self.centers = [_centroid_tri(t) for t in self.tris]
        self.root = _build_bvh(list(range(len(self.tris))), self.boxes, self.centers, leaf_size)
        self.nodes = 0
        def count(n):
            self.nodes += 1
            if n.left is not None:
                count(n.left); count(n.right)
        if self.tris:
            count(self.root)

    def query(self, other, upper_bound=float("inf")):
        """Exact minimum distance using paired-tree pruning.

        Returns dict(distance, point_a, point_b, kind, candidates, pruned_nodes,
        triangles_a, triangles_b, nodes_a, nodes_b).
        """
        if not self.tris or not other.tris:
            return None
        state = {"best": float("inf"), "pa": None, "pb": None, "kind": None,
                 "candidates": 0, "pruned": 0, "pairs": 0}
        best = min(state["best"], upper_bound)

        def visit(a, b):
            nonlocal best
            state["pairs"] += 1
            if _bbox_dist(a.lo, a.hi, b.lo, b.hi) >= best:
                state["pruned"] += 1
                return
            if a.items is not None and b.items is not None:
                for i in a.items:
                    for j in b.items:
                        state["candidates"] += 1
                        res = triangle_triangle_distance(self.tris[i], other.tris[j])
                        if res["distance"] < best:
                            best = res["distance"]
                            state.update(best=best, pa=res["point_a"], pb=res["point_b"],
                                         kind=res["kind"])
                return
            # Split the larger-volume side when possible.
            if a.items is not None:
                visit(a, b.left); visit(a, b.right)
            elif b.items is not None:
                visit(a.left, b); visit(a.right, b)
            else:
                # Both internal: descend both combinations.
                visit(a.left, b.left); visit(a.left, b.right)
                visit(a.right, b.left); visit(a.right, b.right)

        visit(self.root, other.root)
        if state["pa"] is None:
            return None
        return {"distance": state["best"], "point_a": state["pa"], "point_b": state["pb"],
                "kind": state["kind"], "candidates": state["candidates"],
                "pruned_nodes": state["pruned"], "triangles_a": len(self.tris),
                "triangles_b": len(other.tris), "nodes_a": self.nodes, "nodes_b": other.nodes,
                "raw_tri_pairs": len(self.tris) * len(other.tris),
                "visited_node_pairs": state["pairs"]}



    def any_within(self, other, threshold):
        """True if any triangle pair has exact surface distance <= threshold.

        Boolean contact predicated on an existence witness; unlike query() it
        can stop at the first triangle pair inside the tolerance, which makes
        exact support-adjacency checks cheap for genuinely touching parts.
        """
        if not self.tris or not other.tris or threshold < 0.0:
            return False
        stack = [(self.root, other.root)]
        while stack:
            a, b = stack.pop()
            if _bbox_dist(a.lo, a.hi, b.lo, b.hi) > threshold:
                continue
            if a.items is not None and b.items is not None:
                for i in a.items:
                    for j in b.items:
                        if triangle_triangle_distance(self.tris[i], other.tris[j])["distance"] <= threshold:
                            return True
            elif a.items is not None:
                stack.append((a, b.left))
                stack.append((a, b.right))
            elif b.items is not None:
                stack.append((a.left, b))
                stack.append((a.right, b))
            else:
                stack.append((a.left, b.left))
                stack.append((a.left, b.right))
                stack.append((a.right, b.left))
                stack.append((a.right, b.right))
        return False


    def nearest_point(self, point):
        """Exact nearest point on any triangle; returns (distance, point, tri_index)."""
        if not self.tris:
            return None
        best = [float("inf"), None, None]

        def rec(node):
            if _bbox_dist(node.lo, node.hi, point, point) >= best[0]:
                return
            if node.items is not None:
                for i in node.items:
                    tri = self.tris[i]
                    q, d2 = closest_point_triangle(point, tri[0], tri[1], tri[2])
                    if d2 < best[0]:
                        best[:] = [d2, q, i]
                return
            rec(node.left)
            rec(node.right)

        rec(self.root)
        if best[1] is None:
            return None
        return math.sqrt(max(0.0, best[0])), best[1], best[2]

    def ray_cast(self, origin, direction, max_dist=1e9):
        """First ray hit against any triangle; returns (distance, point, tri_index)."""
        if not self.tris:
            return None
        d = direction
        dl = _len(d)
        if dl <= EPS:
            return None
        invd = (1.0 / d[0] if abs(d[0]) > EPS else 1e30,
                1.0 / d[1] if abs(d[1]) > EPS else 1e30,
                1.0 / d[2] if abs(d[2]) > EPS else 1e30)
        best = [max_dist, None, None]

        def box_hit(lo, hi):
            tmin, tmax = 0.0, best[0]
            for k in range(3):
                if abs(d[k]) <= EPS:
                    if origin[k] < lo[k] - 1e-12 or origin[k] > hi[k] + 1e-12:
                        return False
                else:
                    t1 = (lo[k] - origin[k]) * invd[k]
                    t2 = (hi[k] - origin[k]) * invd[k]
                    if t1 > t2:
                        t1, t2 = t2, t1
                    tmin = max(tmin, t1)
                    tmax = min(tmax, t2)
                    if tmin > tmax:
                        return False
            return True

        def rec(node):
            if not box_hit(node.lo, node.hi):
                return
            if node.items is not None:
                for i in node.items:
                    a, b, c = self.tris[i]
                    e1, e2 = _sub(b, a), _sub(c, a)
                    h = _cross(d, e2)
                    det = _dot(e1, h)
                    if abs(det) <= 1e-14:
                        continue
                    inv = 1.0 / det
                    sv = _sub(origin, a)
                    u = inv * _dot(sv, h)
                    if u < -1e-10 or u > 1.0 + 1e-10:
                        continue
                    qv = _cross(sv, e1)
                    v = inv * _dot(d, qv)
                    if v < -1e-10 or u + v > 1.0 + 1e-10:
                        continue
                    t = inv * _dot(e2, qv)
                    if 1e-9 < t < best[0]:
                        best[:] = [t, _add(origin, _mul(d, t)), i]
                return
            # Visit nearer child first.
            dl1 = _bbox_dist(node.left.lo, node.left.hi, origin, origin)
            dl2 = _bbox_dist(node.right.lo, node.right.hi, origin, origin)
            if dl1 <= dl2:
                rec(node.left); rec(node.right)
            else:
                rec(node.right); rec(node.left)

        rec(self.root)
        if best[1] is None:
            return None
        return best[0], best[1], best[2]


def brute_min_distance(tris_a, tris_b):
    """Exhaustive reference for BVH-pruned triangle-pair minima."""
    best = (float("inf"), None, None, None)
    candidates = 0
    for ta in tris_a:
        for tb in tris_b:
            candidates += 1
            res = triangle_triangle_distance(ta, tb)
            if res["distance"] < best[0]:
                best = (res["distance"], res["point_a"], res["point_b"], res["kind"])
    return {"distance": best[0], "point_a": best[1], "point_b": best[2], "kind": best[3],
            "candidates": candidates, "triangles_a": len(tris_a), "triangles_b": len(tris_b)}


def closest_triangle_pair(tris_a, tris_b, upper_bound=float("inf"), leaf_size=6):
    if not tris_a or not tris_b:
        return None
    other = TriangleBVH(tris_b, leaf_size=leaf_size)
    return TriangleBVH(tris_a, leaf_size=leaf_size).query(other, upper_bound=upper_bound)