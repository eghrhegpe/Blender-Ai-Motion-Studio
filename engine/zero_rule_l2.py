"""Shadow-mode L2 part-relationship proposals (Blender-free, name-free).

Relations are derived from world-space part boxes: primary bearing surface,
grounded support parts, support-to-bearing contact, and grounding.  No course
id, object name or lesson contract is consulted; all outputs are advisory.
"""
import math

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
    horizontal.sort(key=lambda m: (m.get("horizontal_area", 0.0), m["hi"][2]), reverse=True)
    return horizontal[0] if horizontal else None


def _scene_bounds(metrics):
    good = [m for m in metrics if m.get("finite") and m.get("lo") is not None]
    if not good:
        return None
    lo = [min(m["lo"][k] for m in good) for k in range(3)]
    hi = [max(m["hi"][k] for m in good) for k in range(3)]
    return lo, hi, [hi[k] - lo[k] for k in range(3)]


def _box_gap(a, b):
    total = 0.0
    for k in range(3):
        d = max(0.0, a["lo"][k] - b["hi"][k], b["lo"][k] - a["hi"][k])
        total += d * d
    return math.sqrt(total)


def analyze_l2(metrics):
    suggestions = []
    bearing = _selected_bearing(metrics)
    bounds = _scene_bounds(metrics)
    if bounds is None:
        empty = {"parts": 0}
        return {"suggestions": [
            _suggestion("support_structure", False, 0.1, ["no valid parts"], empty),
            _suggestion("part_connection", False, 0.1, ["no valid parts"], empty),
            _suggestion("grounding", False, 0.1, ["no valid parts"], empty),
        ], "support_parts": []}
    lo, hi, spans = bounds
    ground_z = lo[2]
    scene_height = max(spans[2], 1e-9)
    scene_span = max(spans)
    ground_tol = max(1e-5, GROUND_FRAC * scene_height)
    contact_tol = max(1e-4, CONTACT_FRAC * scene_span)

    bearing_label = None if bearing is None else bearing["label"]
    supports = [m for m in metrics
                if m.get("finite") and m["label"] != bearing_label
                and abs(m["lo"][2] - ground_z) <= ground_tol]
    support_rows = [{"part": m["label"], "bottom_z": m["lo"][2], "top_z": m["hi"][2]}
                    for m in supports]

    suggestions.append(_suggestion(
        "support_structure",
        bool(supports) and bearing is not None,
        0.84 if supports and bearing is not None else 0.35,
        ["ground contact + non-bearing heuristic; hidden internal supports may be missed"],
        {"bearing": bearing_label, "ground_z": round(ground_z, 6),
         "ground_tolerance": round(ground_tol, 6), "supports": support_rows},
        ",".join(m["label"] for m in supports),
    ))

    grounding_ok = bool(supports) and all(
        abs(row["bottom_z"] - ground_z) <= ground_tol for row in support_rows)
    suggestions.append(_suggestion(
        "grounding", grounding_ok,
        0.86 if supports else 0.35,
        ["checks support box bottoms only; does not inspect local foot faces"],
        {"ground_z": round(ground_z, 6), "tolerance": round(ground_tol, 6),
         "max_bottom_deviation": round(max((abs(r["bottom_z"] - ground_z) for r in support_rows),
                                           default=0.0), 6),
         "supports": [r["part"] for r in support_rows]},
        ",".join(r["part"] for r in support_rows if abs(r["bottom_z"] - ground_z) > ground_tol),
    ))

    gaps = []
    if bearing is not None:
        for m in supports:
            gap = _box_gap(m, bearing)
            gaps.append({"support": m["label"], "gap_m": round(gap, 6),
                         "touches": gap <= contact_tol})
    issues = [row["support"] for row in gaps if not row["touches"]]
    connection_ok = bool(bearing is not None and supports and not issues)
    suggestions.append(_suggestion(
        "part_connection", connection_ok,
        0.80 if bearing is not None and supports else 0.3,
        ["AABB distance only; oblique/curved contact and internal joints are approximated"],
        {"bearing": bearing_label, "contact_tolerance": round(contact_tol, 6),
         "gaps": gaps, "disconnected_supports": issues},
        ",".join(issues),
    ))
    return {"suggestions": suggestions, "support_parts": [m["label"] for m in supports],
            "bearing_label": bearing_label}
