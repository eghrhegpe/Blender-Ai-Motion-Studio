"""Shadow-mode L1 geometry health and shape-role proposals (Blender-free, name-free).

Input is a list of parts in world coordinates, each with ``vertices`` and
``triangles``.  Nothing here reads course ids, object names, lesson JSON or
contract files: every proposal is derived from geometry and carries evidence,
confidence and uncertainty notes.  Proposals are advisory on purpose.
"""
import math

PLATE_ASPECT_MAX = 0.15
THIN_ASPECT_MIN = 0.02
HORIZONTAL_PLATE_MAX = 0.15


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _suggestion(code, ok, confidence, uncertainty, evidence, parts=""):
    return {
        "code": code, "mode": "shadow", "blocking": False,
        "ok": bool(ok), "confidence": round(float(confidence), 2),
        "uncertainty": list(uncertainty), "evidence": evidence,
        "parts": parts,
    }


def part_metrics(part, index):
    verts = part.get("vertices") or []
    label = f"part_{index + 1}"
    if not verts or any(len(v) != 3 or not all(_finite(c) for c in v) for v in verts):
        return {
            "label": label, "vertices": len(verts), "finite": False,
            "lo": None, "hi": None, "size": None, "max_dim": None, "min_dim": None,
            "aspect": None, "volume": None, "horizontal_plate": False,
        }
    lo = [min(float(v[k]) for v in verts) for k in range(3)]
    hi = [max(float(v[k]) for v in verts) for k in range(3)]
    size = [hi[k] - lo[k] for k in range(3)]
    max_dim = max(size)
    min_dim = min(size)
    aspect = min_dim / max_dim if max_dim > 0 else 0.0
    tris = part.get("triangles") or []
    volume = None
    if tris:
        twice = 0.0
        for tri in tris:
            if len(tri) != 3 or any(not isinstance(i, int) or i < 0 or i >= len(verts) for i in tri):
                volume = None
                break
            a, b, c = (verts[i] for i in tri)
            twice += (a[0] * (b[1] * c[2] - b[2] * c[1])
                      - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
        else:
            volume = abs(twice) / 6.0
    horizontal = (size[0] > 0 and size[1] > 0
                  and size[2] <= HORIZONTAL_PLATE_MAX * max(size[0], size[1])
                  and size[2] < min(size[0], size[1]))
    return {
        "label": label, "vertices": len(verts), "finite": True,
        "lo": [round(x, 6) for x in lo], "hi": [round(x, 6) for x in hi],
        "size": [round(x, 6) for x in size], "max_dim": max_dim, "min_dim": min_dim,
        "aspect": aspect, "volume": volume, "horizontal_plate": horizontal,
        "horizontal_area": size[0] * size[1],
    }


def analyze_l1(parts):
    metrics = [part_metrics(p, i) for i, p in enumerate(parts)]
    suggestions = []

    bad = [m["label"] for m in metrics
           if not m["finite"] or m["max_dim"] is None or m["max_dim"] <= 0
           or (m["volume"] is not None and m["volume"] <= 1e-12)]
    suggestions.append(_suggestion(
        "base_geometry_health", not bad,
        0.95, ["finite/degenerate checks only; does not prove manifoldness"],
        {"parts": len(metrics), "bad_parts": bad},
        ",".join(bad),
    ))

    plate_like = [m for m in metrics if m["finite"] and m["aspect"] is not None
                  and m["aspect"] <= PLATE_ASPECT_MAX]
    violations = [m for m in plate_like if m["aspect"] < THIN_ASPECT_MIN]
    thinnest = min(plate_like, key=lambda m: m["aspect"]) if plate_like else None
    suggestions.append(_suggestion(
        "local_thickness", not violations,
        0.78 if plate_like else 0.4,
        ["uses bbox aspect as a scale-free thickness proxy; local bevels not measured"],
        {
            "thin_parts": [m["label"] for m in violations],
            "min_aspect": None if thinnest is None else round(thinnest["aspect"], 5),
            "min_aspect_part": None if thinnest is None else thinnest["label"],
            "threshold": THIN_ASPECT_MIN,
            "parts": [{"part": m["label"], "aspect": round(m["aspect"], 5),
                       "size": m["size"]} for m in plate_like],
        },
        ",".join(m["label"] for m in violations),
    ))

    horizontal = [m for m in metrics if m["finite"] and m["horizontal_plate"]]
    horizontal.sort(key=lambda m: (m["horizontal_area"], m["hi"][2]), reverse=True)
    bearing = horizontal[0] if horizontal else None
    suggestions.append(_suggestion(
        "bearing_surface", bearing is not None,
        0.88 if len(horizontal) == 1 else (0.6 if horizontal else 0.3),
        ["horizontal plate heuristic (thin Z vs largest XY); multi-plate scenes need ranking"],
        {
            "candidates": [{"part": m["label"], "area": round(m["horizontal_area"], 4),
                            "thickness": m["size"][2], "top_z": m["hi"][2]} for m in horizontal],
            "selected": None if bearing is None else bearing["label"],
            "selected_thickness": None if bearing is None else bearing["size"][2],
        },
        "" if bearing is None else bearing["label"],
    ))

    return {"metrics": metrics, "suggestions": suggestions}
