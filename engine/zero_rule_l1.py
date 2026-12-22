"""Shadow-mode L1 geometry health and shape-role proposals (Blender-free, name-free).

Input is a list of parts in world coordinates, each with ``vertices`` and
``triangles``, plus an optional unit ``up`` direction (default world Z).
Measures are scale/rotation invariant around ``up``: height along ``up``,
horizontal projected span, mean thickness ``2V/S`` and maximal radial span.
Nothing here reads course ids, object names, lesson JSON or contract files.
"""
import math

PLATE_ASPECT_MAX = 0.15
THIN_ASPECT_MIN = 0.02
HORIZONTAL_PLATE_MAX = 0.15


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


def _suggestion(code, ok, confidence, uncertainty, evidence, parts=""):
    return {
        "code": code, "mode": "shadow", "blocking": False,
        "ok": bool(ok), "confidence": round(float(confidence), 2),
        "uncertainty": list(uncertainty), "evidence": evidence,
        "parts": parts,
    }


def part_metrics(part, index, up=(0.0, 0.0, 1.0)):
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
    volume = None
    surface_area = None
    if tris:
        twice = 0.0
        area2 = 0.0
        for tri in tris:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(vv) for i in tri):
                volume = surface_area = None
                break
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
    return {
        "label": label, "vertices": len(vv), "finite": True,
        "lo": [round(x, 6) for x in lo], "hi": [round(x, 6) for x in hi],
        "size": [round(x, 6) for x in size], "max_dim": max_span, "min_dim": None,
        "aspect": thickness_ratio, "volume": volume, "surface_area": surface_area,
        "mean_thickness": mean_thickness, "oriented_extents": [round(x, 6) for x in obox],
        "horizontal_plate": horizontal,
        "height_lo": round(height_lo, 6), "height_hi": round(height_hi, 6),
        "up_extent": round(up_extent, 6), "horizontal_span": round(horizontal_span, 6),
        "horizontal_area": horizontal_span * horizontal_span, "max_span": max_span,
    }


def analyze_l1(parts, up=(0.0, 0.0, 1.0)):
    up = _normalize_up(up)
    metrics = [part_metrics(p, i, up) for i, p in enumerate(parts)]
    suggestions = []

    bad = [m["label"] for m in metrics
           if not m["finite"] or m["max_dim"] is None or m["max_dim"] <= 0
           or (m["volume"] is not None and m["volume"] <= 1e-12)]
    suggestions.append(_suggestion(
        "base_geometry_health", not bad,
        0.95, ["finite/degenerate checks only; does not prove manifoldness"],
        {"parts": len(metrics), "bad_parts": bad, "up": list(up)},
        ",".join(bad),
    ))

    plate_like = [m for m in metrics if m["finite"] and m["aspect"] is not None
                  and m["aspect"] <= PLATE_ASPECT_MAX]
    violations = [m for m in plate_like if m["aspect"] < THIN_ASPECT_MIN]
    thinnest = min(plate_like, key=lambda m: m["aspect"]) if plate_like else None
    min_aspect = None if thinnest is None else thinnest["aspect"]
    margin_ratio = None if min_aspect is None else round(min_aspect / THIN_ASPECT_MIN, 5)
    risk_score = None if margin_ratio is None else round(max(0.0, 1.0 - margin_ratio), 5)
    suggestions.append(_suggestion(
        "local_thickness", not violations,
        0.78 if plate_like else 0.4,
        ["PCA oriented-box extent ratio; hollow plates and non-convex local spikes are approximate"],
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
    ))

    horizontal = [m for m in metrics if m["finite"] and m["horizontal_plate"]]
    horizontal.sort(key=lambda m: (m["horizontal_area"], m["height_hi"]), reverse=True)
    bearing = horizontal[0] if horizontal else None
    suggestions.append(_suggestion(
        "bearing_surface", bearing is not None,
        0.88 if len(horizontal) == 1 else (0.6 if horizontal else 0.3),
        ["horizontal plate heuristic (thin along up vs horizontal radial span); multi-plate scenes need ranking"],
        {
            "candidates": [{"part": m["label"], "area": round(m["horizontal_area"], 4),
                            "thickness": m["up_extent"], "top_z": m["height_hi"]} for m in horizontal],
            "selected": None if bearing is None else bearing["label"],
            "selected_thickness": None if bearing is None else bearing["up_extent"],
        },
        "" if bearing is None else bearing["label"],
    ))

    return {"metrics": metrics, "suggestions": suggestions}
