"""Shadow-mode L2 part-relationship proposals (Blender-free, name-free).

Relations are derived from height along ``up``, bounding boxes and, when part
triangles are supplied, exact triangle-to-triangle surface distance via
``engine.geometry_math``.  No course id, object name or lesson contract is
consulted; all outputs are advisory.
"""
import math

from engine import geometry_math as gm

GROUND_FRAC = 0.02
CONTACT_FRAC = 0.01


def _suggestion(code, ok, confidence, uncertainty, evidence, parts=""):
    return {
        "code": code, "mode": "shadow", "blocking": False,
        "ok": bool(ok), "confidence": round(float(confidence), 2),
        "uncertainty": list(uncertainty), "evidence": evidence,
        "parts": parts,
    }


def _selected_bearing(metrics):
    horizontal = [m for m in metrics if m.get("finite") and m.get("horizontal_plate")]
    horizontal.sort(key=lambda m: (m.get("horizontal_area", 0.0), m.get("height_hi", 0.0)), reverse=True)
    return horizontal[0] if horizontal else None


def _fallback_box_gap(a, b):
    total = 0.0
    for k in range(3):
        d = max(0.0, a["lo"][k] - b["hi"][k], b["lo"][k] - a["hi"][k])
        total += d * d
    return math.sqrt(total)


def _part_tris(part):
    verts = part.get("vertices") or []
    out = []
    for tri in part.get("triangles") or []:
        if len(tri) == 3 and all(isinstance(i, int) and 0 <= i < len(verts) for i in tri):
            out.append((tuple(verts[tri[0]]), tuple(verts[tri[1]]), tuple(verts[tri[2]])))
    return out


def _surface_gap(part_a, part_b):
    ta, tb = _part_tris(part_a), _part_tris(part_b)
    if ta and tb:
        res = gm.closest_triangle_pair(ta, tb)
        if res is not None:
            return float(res["distance"]), "triangle_bvh"
    return _fallback_box_gap(part_a["metrics"], part_b["metrics"]), "aabb"


def analyze_l2(metrics, parts=None):
    suggestions = []
    bearing = _selected_bearing(metrics)
    good = [m for m in metrics if m.get("finite") and m.get("height_lo") is not None]
    if not good:
        empty = {"parts": 0}
        return {"suggestions": [
            _suggestion("support_structure", False, 0.1, ["no valid parts"], empty),
            _suggestion("part_connection", False, 0.1, ["no valid parts"], empty),
            _suggestion("grounding", False, 0.1, ["no valid parts"], empty),
        ], "support_parts": [], "bearing_label": None}
    ground_height = min(m["height_lo"] for m in good)
    top_height = max(m["height_hi"] for m in good)
    scene_height = max(top_height - ground_height, 1e-9)
    scene_span = max(m.get("max_span", 0.0) for m in good)
    ground_tol = max(1e-5, GROUND_FRAC * scene_height)
    contact_tol = max(1e-4, CONTACT_FRAC * scene_span)

    bearing_label = None if bearing is None else bearing["label"]
    # Touching horizontal plate fragments (e.g. a seam split into two parts)
    # form one composite bearing surface, so support/contact verdicts do not
    # depend on part granularity.
    bearing_group = []
    if bearing is not None:
        bearing_group = [bearing]
        remaining = [m for m in metrics if m.get("finite") and m.get("horizontal_plate")
                     and m["label"] != bearing_label]
        changed = True
        while changed:
            changed = False
            for m in list(remaining):
                if any(_fallback_box_gap(m, b) <= contact_tol for b in bearing_group):
                    bearing_group.append(m)
                    remaining.remove(m)
                    changed = True
    bearing_labels = {m["label"] for m in bearing_group}
    supports = [m for m in metrics
                if m.get("finite") and m["label"] not in bearing_labels
                and abs(m["height_lo"] - ground_height) <= ground_tol]
    support_rows = [{"part": m["label"], "bottom_z": m["height_lo"], "top_z": m["height_hi"]}
                    for m in supports]

    suggestions.append(_suggestion(
        "support_structure",
        bool(supports) and bearing is not None,
        0.84 if supports and bearing is not None else 0.35,
        ["ground contact along up + non-bearing heuristic; hidden internal supports may be missed"],
        {"bearing": bearing_label, "bearing_group": sorted(bearing_labels),
         "ground_z": round(ground_height, 6),
         "ground_tolerance": round(ground_tol, 6), "supports": support_rows},
        ",".join(m["label"] for m in supports),
    ))

    grounding_ok = bool(supports) and all(
        abs(row["bottom_z"] - ground_height) <= ground_tol for row in support_rows)
    suggestions.append(_suggestion(
        "grounding", grounding_ok,
        0.86 if supports else 0.35,
        ["checks support height extents only; does not inspect local foot faces"],
        {"ground_z": round(ground_height, 6), "tolerance": round(ground_tol, 6),
         "max_bottom_deviation": round(max((abs(r["bottom_z"] - ground_height) for r in support_rows),
                                           default=0.0), 6),
         "supports": [r["part"] for r in support_rows]},
        ",".join(r["part"] for r in support_rows if abs(r["bottom_z"] - ground_height) > ground_tol),
    ))

    parts_by_label = {}
    if parts is not None:
        for i, p in enumerate(parts):
            parts_by_label[f"part_{i + 1}"] = p
    gaps = []
    if bearing_group:
        for m in supports:
            options = []
            for b in bearing_group:
                if parts is not None and parts_by_label.get(m["label"]) is not None and parts_by_label.get(b["label"]):
                    pa = dict(parts_by_label[m["label"]], metrics=m)
                    pb = dict(parts_by_label[b["label"]], metrics=b)
                    gap, method = _surface_gap(pa, pb)
                else:
                    gap, method = _fallback_box_gap(m, b), "aabb"
                options.append((gap, method, b["label"]))
            gap, method, nearest = min(options, key=lambda x: (x[0], x[2]))
            ratio = gap / contact_tol
            gaps.append({"support": m["label"], "gap_m": round(gap, 6),
                         "method": method, "nearest_bearing": nearest,
                         "gap_ratio": round(ratio, 4),
                         "risk_score": round(gap / (gap + contact_tol), 4),
                         "touches": gap <= contact_tol})
    issues = [row["support"] for row in gaps if not row["touches"]]
    connection_ok = bool(bearing is not None and supports and not issues)
    suggestions.append(_suggestion(
        "part_connection", connection_ok,
        0.84 if bearing is not None and supports else 0.3,
        ["exact triangle surface distance when parts are supplied; uncertainty remains for intentional decorative gaps"],
        {"bearing": bearing_label, "bearing_group": sorted(bearing_labels),
         "contact_tolerance": round(contact_tol, 6),
         "gaps": gaps, "disconnected_supports": issues,
         "max_gap_ratio": round(max((g["gap_ratio"] for g in gaps), default=0.0), 4)},
        ",".join(issues),
    ))
    return {"suggestions": suggestions, "support_parts": [m["label"] for m in supports],
            "bearing_label": bearing_label}
