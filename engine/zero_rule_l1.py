"""Shadow-mode L1 geometry health and shape-role proposals (Blender-free, name-free).

Input is a list of parts in world coordinates, each with ``vertices`` and
``triangles``, plus an optional unit ``up`` direction (default world Z).
Measures are scale/rotation invariant around ``up``: height along ``up``,
horizontal projected span, mean thickness ``2V/S`` and maximal radial span.
Nothing here reads course ids, object names, lesson JSON or contract files.
"""
import math
import time

from engine import geometry_math as gm

PLATE_ASPECT_MAX = 0.15
THIN_ASPECT_MIN = 0.02
HORIZONTAL_PLATE_MAX = 0.15
THIN_WALL_RATIO_MIN = 0.015
WALL_MAX_SAMPLES = 12
COMPOSITE_CONTACT_FRAC = 0.01


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _normalize_up(up):
    vals = tuple(float(x) for x in up) if up is not None else (0.0, 0.0, 1.0)
    if len(vals) != 3 or not all(_finite(x) for x in vals):
        raise ValueError(f"up direction must be three finite numbers, got {up!r}")
    length = math.sqrt(sum(x * x for x in vals))
    if length <= 1e-12:
        raise ValueError("up direction must be non-zero")
    return tuple(x / length for x in vals)




def _jacobi_eigen_3x3(matrix, sweeps=8):
    """Deterministic Jacobi eigendecomposition for a symmetric 3x3 matrix."""
    a = [list(map(float, row)) for row in matrix]
    vec = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(sweeps):
        for p, q in ((0, 1), (0, 2), (1, 2)):
            if abs(a[p][q]) <= 1e-15:
                continue
            theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
            t = (1.0 if theta >= 0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
            c = 1.0 / math.sqrt(t * t + 1.0)
            sn = t * c
            app, aqq, apq = a[p][p], a[q][q], a[p][q]
            a[p][p] = c * c * app - 2.0 * sn * c * apq + sn * sn * aqq
            a[q][q] = sn * sn * app + 2.0 * sn * c * apq + c * c * aqq
            a[p][q] = a[q][p] = 0.0
            for r in range(3):
                if r not in (p, q):
                    arp, arq = a[r][p], a[r][q]
                    a[r][p] = a[p][r] = c * arp - sn * arq
                    a[r][q] = a[q][r] = sn * arp + c * arq
            for r in range(3):
                vrp, vrq = vec[r][p], vec[r][q]
                vec[r][p] = c * vrp - sn * vrq
                vec[r][q] = sn * vrp + c * vrq
    values = [a[0][0], a[1][1], a[2][2]]
    axes = [(vec[0][j], vec[1][j], vec[2][j]) for j in range(3)]
    return values, axes


def _oriented_extents(points, mean):
    cov = [[0.0] * 3 for _ in range(3)]
    for v in points:
        d = (v[0] - mean[0], v[1] - mean[1], v[2] - mean[2])
        for i in range(3):
            for j in range(3):
                cov[i][j] += d[i] * d[j]
    _values, axes = _jacobi_eigen_3x3(cov)
    extents = []
    for axis in axes:
        proj = [p[0] * axis[0] + p[1] * axis[1] + p[2] * axis[2] for p in points]
        extents.append(max(proj) - min(proj))
    extents.sort()
    return extents


def _suggestion(code, ok, confidence, uncertainty, evidence, parts="", status=None):
    if status is None:
        status = "pass" if ok else "fail"
    return {
        "code": code, "mode": "shadow", "blocking": False,
        "ok": bool(ok), "status": status,
        "confidence": round(float(confidence), 2),
        "uncertainty": list(uncertainty), "evidence": evidence,
        "parts": parts,
    }



def _edge_topology(tri_idx):
    """Boundary/non-manifold edge counts from indexed triangles."""
    counts = {}
    for a, b, c in tri_idx:
        for u, v in ((a, b), (b, c), (c, a)):
            e = (u, v) if u < v else (v, u)
            counts[e] = counts.get(e, 0) + 1
    boundary = sum(1 for n in counts.values() if n == 1)
    nonmanifold = sum(1 for n in counts.values() if n > 2)
    return {
        "boundary_edges": boundary,
        "non_manifold_edges": nonmanifold,
        "closed": boundary == 0 and nonmanifold == 0,
        "edges": len(counts),
    }

def _wall_thickness_stats(part, max_span, bvh_cache=None, label=None):
    """Deterministic ray wall-thickness proxy, evaluated per connected island.

    Probes a bounded sample of triangle centroids along +/- face normal inside
    each connected component's own BVH, so disconnected parts merged into one
    object cannot create spurious cross-island hits.  Returns None when rays do
    not close (open sheets).
    """
    verts = part.get("vertices") or []
    tri_idx = []
    for tri in part.get("triangles") or []:
        if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
            tri_idx.append((tri[0], tri[1], tri[2]))
    topo = _edge_topology(tri_idx)
    if len(tri_idx) < 4:
        return {"measured": False, "status": "unmeasured", "reliable": False,
                "reason": "too_few_triangles", "components": 0, "samples": 0,
                **topo}
    # connected components by shared vertex indices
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
    for a, b, c in tri_idx:
        union(a, b); union(b, c)
    comps = {}
    for tri in tri_idx:
        comps.setdefault(find(tri[0]), []).append(tri)
    ncomp = len(comps)
    per_comp = max(4, min(WALL_MAX_SAMPLES, WALL_MAX_SAMPLES // ncomp)) if ncomp else WALL_MAX_SAMPLES
    # if there is one component reuse/share the full-part BVH cache entry
    full_bvh = None
    if ncomp == 1 and bvh_cache is not None and label in bvh_cache and bvh_cache[label] is not None:
        full_bvh = bvh_cache[label]
    all_vals = []
    best_ratio = None
    best_comp_p10 = None
    eps = max(1e-10, 1e-5 * max(max_span or 0.0, 1e-9))
    for comp_tris in comps.values():
        pts = [tuple(float(x) for x in verts[i]) for tri in comp_tris for i in tri]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        comp_diag = math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3)))
        if comp_diag <= 0:
            continue
        tris = [(tuple(float(x) for x in verts[a]), tuple(float(x) for x in verts[b]),
                 tuple(float(x) for x in verts[c])) for a, b, c in comp_tris]
        if ncomp == 1:
            if full_bvh is not None:
                bvh = full_bvh
            else:
                bvh = gm.TriangleBVH(tris)
                if bvh_cache is not None and label is not None:
                    bvh_cache[label] = bvh
        else:
            bvh = gm.TriangleBVH(tris)
        def _area(t):
            a, b, c = t
            u = (b[0]-a[0], b[1]-a[1], b[2]-a[2])
            v = (c[0]-a[0], c[1]-a[1], c[2]-a[2])
            cx = u[1]*v[2]-u[2]*v[1]; cy = u[2]*v[0]-u[0]*v[2]; cz = u[0]*v[1]-u[1]*v[0]
            return 0.5*math.sqrt(cx*cx+cy*cy+cz*cz)
        n = len(tris)
        order = sorted(range(n), key=lambda i: (-_area(tris[i]), i))
        chosen = order[:max(1, per_comp // 2)]
        step = max(1, n // max(1, per_comp - len(chosen)))
        for idx in range(0, n, step):
            if idx not in chosen:
                chosen.append(idx)
            if len(chosen) >= per_comp:
                break
        vals = []
        for idx in chosen:
            a, b, c = tris[idx]
            ux, uy, uz = b[0]-a[0], b[1]-a[1], b[2]-a[2]
            vx, vy, vz = c[0]-a[0], c[1]-a[1], c[2]-a[2]
            nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
            nl = math.sqrt(nx*nx+ny*ny+nz*nz)
            if nl <= 1e-14:
                continue
            nx, ny, nz = nx/nl, ny/nl, nz/nl
            cen = ((a[0]+b[0]+c[0])/3.0, (a[1]+b[1]+c[1])/3.0, (a[2]+b[2]+c[2])/3.0)
            best = None
            for sign in (1.0, -1.0):
                d = (nx*sign, ny*sign, nz*sign)
                origin = (cen[0]+d[0]*eps, cen[1]+d[1]*eps, cen[2]+d[2]*eps)
                res = bvh.ray_cast(origin, d, max_dist=1e30)
                if res is not None and res[0] > eps:
                    val = res[0] + eps
                    if best is None or val < best:
                        best = val
            if best is not None and math.isfinite(best):
                vals.append(best)
        if not vals:
            continue
        vals.sort()
        p10 = vals[min(len(vals)-1, int(0.1*len(vals)))]
        ratio = vals[0] / comp_diag
        all_vals.extend(vals)
        if best_ratio is None or ratio < best_ratio:
            best_ratio = ratio
            best_comp_p10 = p10
    if not all_vals or best_ratio is None:
        return {"measured": False, "status": "unmeasured", "reliable": False,
                "reason": "open_no_opposite_hit" if topo["boundary_edges"] else "no_closed_opposite_ray",
                "components": ncomp, "samples": 0, **topo}
    all_vals.sort()
    reliable = topo["closed"]
    return {
        "measured": True,
        "status": "measured" if reliable else "low_confidence",
        "reliable": reliable,
        "reason": None if reliable else ("non_manifold_edges" if topo["non_manifold_edges"]
                                        else "open_boundary"),
        "samples": len(all_vals), "components": ncomp,
        "min_m": round(all_vals[0], 6),
        "p10_m": round(best_comp_p10, 6),
        "median_m": round(all_vals[len(all_vals)//2], 6),
        "ratio": round(best_ratio, 6),
        **topo,
    }


def _metric_box_gap(a, b):
    total = 0.0
    for k in range(3):
        d = max(0.0, a["lo"][k] - b["hi"][k], b["lo"][k] - a["hi"][k])
        total += d * d
    return math.sqrt(total)


def _label_order(label):
    if isinstance(label, str) and label.startswith("part_"):
        try:
            return int(label.split("_", 1)[1])
        except ValueError:
            pass
    return label


def horizontal_plate_clusters(metrics, parts=None, bvh_cache=None):
    """Group touching horizontal plates by exact surface contact, then rank.

    A bearing surface may be split into tiles smaller than an unrelated beam.
    The structural bearing is therefore the connected horizontal-surface
    cluster with the largest summed horizontal area, not the largest single
    plate.  Returns (clusters, contact_tolerance); each cluster carries its
    selected primary label.
    """
    horizontal = [m for m in metrics
                  if m.get("finite") and m.get("horizontal_plate")
                  and m.get("height_lo") is not None]
    if not horizontal:
        return [], 0.0
    scene_span = max((m.get("max_span") or 0.0) for m in metrics
                     if m.get("finite") and m.get("height_lo") is not None)
    contact_tol = max(1e-9, COMPOSITE_CONTACT_FRAC * scene_span)
    bvh_cache = {} if bvh_cache is None else bvh_cache
    parts_by_label = {}
    if parts is not None:
        for i, part in enumerate(parts):
            parts_by_label[f"part_{i + 1}"] = part

    def get_bvh(label):
        if label in bvh_cache:
            return bvh_cache[label]
        part = parts_by_label.get(label)
        tris = []
        if part is not None:
            verts = part.get("vertices") or []
            for tri in part.get("triangles") or []:
                if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
                    tris.append(tuple(tuple(float(x) for x in verts[i]) for i in tri))
        bvh_cache[label] = gm.TriangleBVH(tris) if tris else None
        return bvh_cache[label]

    def touching(a, b):
        if _metric_box_gap(a, b) > contact_tol:
            return False
        if parts is None:
            return True
        ba, bb = get_bvh(a["label"]), get_bvh(b["label"])
        if ba is None or bb is None:
            return False
        return ba.any_within(bb, contact_tol)

    parent = {m["label"]: m["label"] for m in horizontal}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, ma in enumerate(horizontal):
        for mb in horizontal[i + 1:]:
            if touching(ma, mb):
                ra, rb = find(ma["label"]), find(mb["label"])
                if ra != rb:
                    parent[rb] = ra
    groups = {}
    for m in horizontal:
        groups.setdefault(find(m["label"]), []).append(m)
    clusters = []
    for members in groups.values():
        ordered = sorted(members, key=lambda m: (
            -float(m.get("horizontal_area") or 0.0),
            -float(m.get("height_hi") or 0.0), _label_order(m["label"])))
        clusters.append({
            "members": [m["label"] for m in ordered],
            "selected": ordered[0]["label"],
            "total_horizontal_area": round(sum(float(m.get("horizontal_area") or 0.0)
                                               for m in ordered), 4),
            "top_z": round(max(float(m.get("height_hi") or 0.0) for m in ordered), 6),
            "part_count": len(ordered),
        })
    clusters.sort(key=lambda c: (-c["total_horizontal_area"], -c["top_z"],
                                 _label_order(c["members"][0])))
    return clusters, contact_tol


def select_bearing(metrics, parts=None, bvh_cache=None):
    """Return (primary_metric, cluster_list, contact_tolerance)."""
    clusters, tol = horizontal_plate_clusters(metrics, parts=parts, bvh_cache=bvh_cache)
    if not clusters:
        return None, [], tol
    by_label = {m["label"]: m for m in metrics if m.get("finite")}
    primary = by_label.get(clusters[0]["selected"])
    return primary, clusters, tol


def part_metrics(part, index, up=(0.0, 0.0, 1.0), bvh_cache=None):
    verts = part.get("vertices") or []
    up = _normalize_up(up)
    label = f"part_{index + 1}"
    if not verts or any(len(v) != 3 or not all(_finite(c) for c in v) for v in verts):
        return {
            "label": label, "vertices": len(verts), "finite": False,
            "lo": None, "hi": None, "size": None, "max_dim": None, "min_dim": None,
            "aspect": None, "volume": None, "surface_area": None, "horizontal_plate": False,
            "height_lo": None, "height_hi": None, "up_extent": None,
            "horizontal_span": None, "horizontal_area": None, "max_span": None,
            "mesh_topology": None,
        }
    vv = [(float(v[0]), float(v[1]), float(v[2])) for v in verts]
    lo = [min(v[k] for v in vv) for k in range(3)]
    hi = [max(v[k] for v in vv) for k in range(3)]
    size = [hi[k] - lo[k] for k in range(3)]
    heights = [v[0] * up[0] + v[1] * up[1] + v[2] * up[2] for v in vv]
    height_lo, height_hi = min(heights), max(heights)
    up_extent = height_hi - height_lo
    mean = [sum(v[k] for v in vv) / len(vv) for k in range(3)]
    max_span = 2.0 * max(math.dist(v, mean) for v in vv)
    # Project onto the plane perpendicular to up, then use radial span from the
    # projected centroid (invariant to yaw around up and to translation).
    proj = []
    for v in vv:
        h = v[0] * up[0] + v[1] * up[1] + v[2] * up[2]
        proj.append((v[0] - up[0] * h, v[1] - up[1] * h, v[2] - up[2] * h))
    pmean = [sum(p[k] for p in proj) / len(proj) for k in range(3)]
    horizontal_span = 2.0 * max(math.dist(p, pmean) for p in proj)

    tris = part.get("triangles") or []
    valid_tri_idx = []
    volume = None
    surface_area = None
    if tris:
        twice = 0.0
        area2 = 0.0
        for tri in tris:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(vv) for i in tri):
                volume = surface_area = None
                break
            valid_tri_idx.append((tri[0], tri[1], tri[2]))
            a, b, c = (vv[i] for i in tri)
            ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            cross = (ab[1] * ac[2] - ab[2] * ac[1],
                     ab[2] * ac[0] - ab[0] * ac[2],
                     ab[0] * ac[1] - ab[1] * ac[0])
            twice += (a[0] * (b[1] * c[2] - b[2] * c[1])
                      - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
            area2 += math.sqrt(cross[0] ** 2 + cross[1] ** 2 + cross[2] ** 2)
        else:
            volume = abs(twice) / 6.0
            surface_area = area2 / 2.0

    obox = _oriented_extents(vv, mean) if vv else [0.0, 0.0, 0.0]
    max_box = obox[-1] if obox else 0.0
    thickness_ratio = (obox[0] / max_box) if max_box > 0 else None
    mean_thickness = (2.0 * volume / surface_area
                      if volume is not None and surface_area and surface_area > 0 else None)
    horizontal = (horizontal_span > 0
                  and up_extent <= HORIZONTAL_PLATE_MAX * horizontal_span
                  and up_extent < 0.5 * horizontal_span)
    wall = _wall_thickness_stats(part, max_span, bvh_cache=bvh_cache, label=f"part_{index + 1}")
    wall_ratio = wall["ratio"] if wall and wall.get("measured") else None
    topology = _edge_topology(valid_tri_idx) if valid_tri_idx else {
        "boundary_edges": 0, "non_manifold_edges": 0, "closed": False, "edges": 0}
    return {
        "label": label, "vertices": len(vv), "finite": True,
        "lo": [round(x, 6) for x in lo], "hi": [round(x, 6) for x in hi],
        "size": [round(x, 6) for x in size], "max_dim": max_span, "min_dim": None,
        "aspect": thickness_ratio, "volume": volume, "surface_area": surface_area,
        "mean_thickness": mean_thickness, "oriented_extents": [round(x, 6) for x in obox],
        "horizontal_plate": horizontal,
        "wall_thickness": wall, "wall_thickness_ratio": wall_ratio,
        "mesh_topology": topology,
        "height_lo": round(height_lo, 6), "height_hi": round(height_hi, 6),
        "up_extent": round(up_extent, 6), "horizontal_span": round(horizontal_span, 6),
        "horizontal_area": horizontal_span * horizontal_span, "max_span": max_span,
    }


def analyze_l1(parts, up=(0.0, 0.0, 1.0), bvh_cache=None):
    up = _normalize_up(up)
    metrics = []
    part_timings_ms = []
    for i, part in enumerate(parts):
        t0 = time.perf_counter()
        metric = part_metrics(part, i, up, bvh_cache=bvh_cache)
        metrics.append(metric)
        part_timings_ms.append({"label": metric["label"],
                                "ms": round((time.perf_counter() - t0) * 1000.0, 4)})
    suggestions = []

    bad = [m["label"] for m in metrics
           if not m["finite"] or m["max_dim"] is None or m["max_dim"] <= 0
           or (m["volume"] is not None and m["volume"] <= 1e-12)]
    open_parts = [m["label"] for m in metrics if m.get("mesh_topology")
                  and m["mesh_topology"]["boundary_edges"] > 0]
    nonmanifold_parts = [m["label"] for m in metrics if m.get("mesh_topology")
                         and m["mesh_topology"]["non_manifold_edges"] > 0]
    suggestions.append(_suggestion(
        "base_geometry_health", not bad,
        0.95, ["finite/degenerate checks; manifoldness is reported via edge incidence, not auto-failed"],
        {"parts": len(metrics), "bad_parts": bad, "up": list(up),
         "open_boundary_parts": open_parts, "non_manifold_parts": nonmanifold_parts,
         "topology": [{"part": m["label"], "mesh_topology": m.get("mesh_topology")}
                      for m in metrics if m.get("mesh_topology")]},
        ",".join(bad),
    ))

    plate_like = [m for m in metrics if m["finite"] and m["aspect"] is not None
                  and m["aspect"] <= PLATE_ASPECT_MAX]
    violations = [m for m in plate_like if m["aspect"] < THIN_ASPECT_MIN]
    thinnest = min(plate_like, key=lambda m: m["aspect"]) if plate_like else None
    min_aspect = None if thinnest is None else thinnest["aspect"]
    margin_ratio = None if min_aspect is None else round(min_aspect / THIN_ASPECT_MIN, 5)
    risk_score = None if margin_ratio is None else round(max(0.0, 1.0 - margin_ratio), 5)
    thickness_status = ("not_applicable" if not plate_like
                        else ("fail" if violations else "pass"))
    suggestions.append(_suggestion(
        "local_thickness", bool(plate_like) and not violations,
        0.78 if plate_like else 0.2,
        ["PCA oriented-box extent ratio; hollow plates and non-convex local spikes are approximate"]
        + ([] if plate_like else ["no plate-like candidate parts; thickness rule not applicable"]),
        {
            "thin_parts": [m["label"] for m in violations],
            "min_aspect": None if thinnest is None else round(min_aspect, 5),
            "min_aspect_part": None if thinnest is None else thinnest["label"],
            "threshold": THIN_ASPECT_MIN, "margin_ratio": margin_ratio,
            "risk_score": risk_score,
            "parts": [{"part": m["label"], "aspect": round(m["aspect"], 5),
                       "size": m["size"]} for m in plate_like],
        },
        ",".join(m["label"] for m in violations),
        status=thickness_status,
    ))

    wall_thin = [m for m in metrics if m["finite"] and m.get("wall_thickness_ratio") is not None
                 and m["wall_thickness_ratio"] < THIN_WALL_RATIO_MIN]
    measured_wall = [m for m in metrics if m["finite"] and m.get("wall_thickness_ratio") is not None]
    reliable_wall = [m for m in measured_wall if m["wall_thickness"].get("reliable")]
    low_conf_wall = [m for m in measured_wall if not m["wall_thickness"].get("reliable")]
    unmeasured_wall = [m for m in metrics if m.get("finite")
                       and not (m.get("wall_thickness") or {}).get("measured")]
    wall_ratios = [(m, m["wall_thickness_ratio"]) for m in measured_wall]
    min_wall = min(wall_ratios, key=lambda x: x[1]) if wall_ratios else None
    wall_margin = None if min_wall is None else round(min_wall[1] / THIN_WALL_RATIO_MIN, 5)
    wall_risk = None if wall_margin is None else round(max(0.0, 1.0 - wall_margin), 5)
    total_parts = len([m for m in metrics if m["finite"]])
    reliable_count = len(reliable_wall)
    coverage_rate = round(reliable_count / total_parts, 4) if total_parts else 0.0
    if not measured_wall:
        wall_status, wall_conf = "unmeasured", 0.25
    elif reliable_count == total_parts:
        wall_status, wall_conf = "measured", 0.72
    else:
        wall_status, wall_conf = "partial", 0.5
    wall_unc = ["ray wall-thickness proxy on sampled triangle centroids; thin-walled drawers/shells may be intentional"]
    if unmeasured_wall:
        wall_unc.append("unmeasured parts are not treated as normal: "
                        + ",".join(m["label"] for m in unmeasured_wall))
    if low_conf_wall:
        wall_unc.append("low-confidence parts have open or non-manifold topology: "
                        + ",".join(m["label"] for m in low_conf_wall))
    if wall_thin:
        wall_result_status = ("fail" if any(
            m["wall_thickness"].get("reliable") for m in wall_thin) else "uncertain")
    elif wall_status == "measured":
        wall_result_status = "pass"
    else:
        wall_result_status = "uncertain"
    suggestions.append(_suggestion(
        "local_wall_thickness", not wall_thin,
        wall_conf, wall_unc,
        {
            "thin_parts": [m["label"] for m in wall_thin],
            "min_ratio": None if min_wall is None else round(min_wall[1], 5),
            "min_part": None if min_wall is None else min_wall[0]["label"],
            "threshold": THIN_WALL_RATIO_MIN, "margin_ratio": wall_margin,
            "risk_score": wall_risk,
            "measurement_status": wall_status,
            "measurement_coverage": {
                "total": total_parts, "reliable": reliable_count,
                "measured": len(measured_wall), "unmeasured": len(unmeasured_wall),
                "low_confidence": len(low_conf_wall), "reliable_rate": coverage_rate,
            },
            "unmeasured_parts": [m["label"] for m in unmeasured_wall],
            "low_confidence_parts": [m["label"] for m in low_conf_wall],
            "parts": [{"part": m["label"], "wall_ratio": round(m["wall_thickness_ratio"], 5),
                       "wall_p10_m": m["wall_thickness"]["p10_m"],
                       "samples": m["wall_thickness"]["samples"],
                       "status": m["wall_thickness"].get("status"),
                       "reliable": m["wall_thickness"].get("reliable"),
                       "reason": m["wall_thickness"].get("reason")}
                      for m in measured_wall],
        },
        ",".join(m["label"] for m in wall_thin),
        status=wall_result_status,
    ))

    horizontal = [m for m in metrics if m["finite"] and m["horizontal_plate"]]
    horizontal.sort(key=lambda m: (_label_order(m["label"]),
                                   -float(m.get("horizontal_area") or 0.0),
                                   -float(m.get("height_hi") or 0.0)))
    bearing, bearing_clusters, cluster_tol = select_bearing(metrics, parts=parts, bvh_cache=bvh_cache)
    suggestions.append(_suggestion(
        "bearing_surface", bearing is not None,
        0.88 if len(bearing_clusters) == 1 else (0.6 if bearing_clusters else 0.2),
        ["horizontal plate heuristic (thin along up vs horizontal radial span); touching horizontal plates are grouped by exact surface contact and ranked by summed horizontal area",
         "cluster selection is limited to horizontal candidates; vertical or sloped bearing surfaces are not considered"]
        + ([] if bearing is not None else ["no horizontal plate candidate; bearing-surface check is not applicable"]),
        {
            "candidates": [{"part": m["label"], "area": round(m["horizontal_area"], 4),
                            "thickness": m["up_extent"], "top_z": m["height_hi"]} for m in horizontal],
            "clusters": bearing_clusters,
            "selection_basis": "largest connected horizontal cluster by summed horizontal_area, then top_z, then label order",
            "cluster_contact_tolerance": round(cluster_tol, 6),
            "selected": None if bearing is None else bearing["label"],
            "selected_thickness": None if bearing is None else bearing["up_extent"],
        },
        "" if bearing is None else bearing["label"],
        status="not_applicable" if bearing is None else "pass",
    ))

    return {"metrics": metrics, "suggestions": suggestions,
            "part_timings_ms": part_timings_ms}
