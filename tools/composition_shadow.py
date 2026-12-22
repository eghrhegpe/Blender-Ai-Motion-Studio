"""Shadow experiment: teaching-region visibility in current master-crop shares vs semantic framing.

Read-only over a built course directory (lesson.ir.json, mesh.json, topology.json,
lesson.meta.json). It never edits production share/video code. For every step it reconstructs
the terminal snapshot's world-space points, takes the selected teaching points from
topology.json when the step edits geometry (otherwise the whole object), projects them with the
same orthographic view as the main film, and reports whether they are clipped or too small in
each current share stage. A hypothetical semantic camera re-centers the same teaching region
with a fixed 62% fill of the stage short side for comparison only.
"""
import argparse
import json
import math
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SEMANTIC_FILL = 0.62
TOO_SMALL_RATIO = 0.12
CLIP_TOLERANCE = 0.02
MAIN_W, MAIN_H = 960, 810
MAIN_CX, MAIN_CY = 472.0, 414.0
MAIN_FIT_W, MAIN_FIT_H = 790.0, 505.0
MAIN_ZOOM_CAP = 227.0

# Current share stages: (width, height, visible crop in master pixels)
STAGES = {
    "compact": (480, 405, (0.0, 0.0, 960.0, 810.0)),
    "vertical": (1080, round(810 * 1080 / 960), (0.0, 0.0, 960.0, 810.0)),
    "square": (1080, 880, (0.0, 14.0, 960.0, 782.0)),
}


def _rotation(rot):
    x, y, z = rot
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    return rz @ ry @ rx


def _snapshot_points(meshes, row):
    pts = []
    for key, loc, rot, scale, _name in row:
        base = meshes[key][:, :3]
        pts.append(base * np.asarray(scale) @ _rotation(rot).T + np.asarray(loc))
    return np.vstack(pts) if pts else np.zeros((0, 3))


def _basis(view):
    az, el = math.radians(view[0]), math.radians(view[1])
    c, s, g, t = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
    right = np.array([c, s, 0.0])
    up = np.array([-s * t, c * t, g])
    return right, up


def _project(points, right, up):
    return np.column_stack([points @ right, points @ up])


def _fit_master(points, right, up):
    q = _project(points, right, up)
    lo, hi = q.min(axis=0), q.max(axis=0)
    size = hi - lo
    if max(size) < 1e-6:
        return 210.0, 0.0, 0.0
    zoom = min(MAIN_FIT_W / max(size[0], 1e-6), MAIN_FIT_H / max(size[1], 1e-6))
    if max(size) >= 1:
        zoom = min(zoom, MAIN_ZOOM_CAP)
    return zoom, float((lo[0] + hi[0]) / 2), float((lo[1] + hi[1]) / 2)


def _stage_metrics(points, focus_center, zoom, mx, my, right, up, stage):
    w, h, (cx0, cy0, cw, ch) = stage
    k = w / cw
    # Film maps world (right, up) to main pixels; share maps a crop to the stage.
    pts_r = points @ right
    pts_u = points @ up
    xs = (MAIN_CX + zoom * (pts_r - mx) - cx0) * k
    ys = (MAIN_CY - zoom * (pts_u - my) - cy0) * k
    inside = (xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)
    visible = float(inside.mean()) if len(xs) else 0.0
    if len(xs):
        bw, bh = float(xs.max() - xs.min()), float(ys.max() - ys.min())
    else:
        bw = bh = 0.0
    short = float(min(w, h))
    size_ratio = max(bw, bh) / short
    # Focus sphere center (for reporting recentering distance), mapped to stage.
    c = np.asarray(focus_center, float)
    fcx = (MAIN_CX + zoom * (float(c @ right) - mx) - cx0) * k
    fcy = (MAIN_CY - zoom * (float(c @ up) - my) - cy0) * k
    center_inside = 0 <= fcx <= w - 1 and 0 <= fcy <= h - 1
    return {
        "visible_ratio": round(visible, 4),
        "bbox_w": round(bw, 1),
        "bbox_h": round(bh, 1),
        "size_ratio": round(size_ratio, 4),
        "focus_center_stage": [round(fcx, 1), round(fcy, 1)],
        "center_inside": bool(center_inside),
        "clipped": bool(visible < 1.0 - CLIP_TOLERANCE),
        "too_small": bool(size_ratio < TOO_SMALL_RATIO),
    }


def _teaching_region(idxs, topo):
    """Single-vertex selections have zero bbox; measure their 1-ring neighborhood patch."""
    if len(idxs) != 1:
        return idxs, False
    n = len(topo.get("v", []))
    seed = idxs[0]
    ring = set()
    for edge in topo.get("e", []):
        if len(edge) != 2:
            continue
        a, b = edge
        if a == seed:
            ring.add(b)
        elif b == seed:
            ring.add(a)
    ring = {j for j in ring if 0 <= j < n}
    if not ring:
        return idxs, False
    return sorted({seed} | ring), True


def analyze_course(course_dir):
    course_dir = Path(course_dir).resolve()
    ir = json.loads((course_dir / "lesson.ir.json").read_text(encoding="utf8"))
    meta = json.loads((course_dir / "lesson.meta.json").read_text(encoding="utf8"))
    meshes, snaps = json.loads((course_dir / "mesh.json").read_text(encoding="utf8"))
    meshes = {k: np.asarray(v, float) for k, v in meshes.items()}
    topology = json.loads((course_dir / "topology.json").read_text(encoding="utf8"))
    steps = ir["steps"]
    meta_steps = meta["steps"]
    # For each step, find its terminal track row (last pose changed within the step range).
    track = ir["track"]
    step_rows = {}
    for row in track:
        frame, idx = int(row[0]), int(row[1])
        if 0 <= idx < len(steps):
            step_rows[idx] = row

    records = []
    for i, step in enumerate(steps):
        start, length = int(step["start"]), int(step["length"])
        row = None
        for candidate in track:
            if int(candidate[1]) == i and int(candidate[0]) <= start + length - 1:
                row = candidate
        if row is None:
            continue
        snap = int(row[2])
        snap_row = snaps[snap] if snap < len(snaps) else snaps[-1]
        if not snap_row:
            continue
        all_points = _snapshot_points(meshes, snap_row)
        topo = topology[i] if i < len(topology) else None
        focus = step.get("focus") or {}
        source = "whole_object"
        points = all_points
        selected_count = 0
        expanded_ring = False
        local_label = focus.get("label") in ("操作区域", "目标轮廓", "倒角细节")
        if local_label and topo and topo.get("sel") and topo["sel"][0]:
            idxs = [j for j in topo["sel"][0] if 0 <= j < len(topo.get("v", []))]
            if idxs:
                selected_count = len(idxs)
                idxs, expanded_ring = _teaching_region(idxs, topo)
                points = np.asarray(topo["v"], float)[idxs]
                source = "selection"
        view = focus.get("view") or [18, 16]
        right, up = _basis(view)
        zoom, mx, my = _fit_master(all_points, right, up)
        focus_center = focus.get("center") or points.mean(axis=0).tolist()
        entry = {
            "index": i,
            "title": meta_steps[i]["title"] if i < len(meta_steps) else step.get("title", ""),
            "op": (step.get("operation") or {}).get("op", ""),
            "focus_label": focus.get("label", "当前物体"),
            "teaching_source": source,
            "teaching_point_count": int(len(points)),
            "teaching_selected_points": selected_count,
            "teaching_expanded_to_neighbor_ring": expanded_ring,
            "view": view,
            "master_zoom": round(zoom, 3),
            "master_fit_center": [round(mx, 3), round(my, 3)],
            "stages": {},
        }
        for name, stage in STAGES.items():
            metrics = _stage_metrics(points, focus_center, zoom, mx, my, right, up, stage)
            w, h, _ = stage
            metrics["semantic_target"] = {
                "fill_ratio": SEMANTIC_FILL,
                "size_ratio": SEMANTIC_FILL,
                "visible_ratio": 1.0,
                "clipped": False,
                "too_small": False,
                "scale_change_needed": round(SEMANTIC_FILL * min(w, h) / max(1.0, max(metrics["bbox_w"], metrics["bbox_h"])), 3),
            }
            entry["stages"][name] = metrics
        records.append(entry)

    summary = {"course": course_dir.name, "title": meta.get("title"), "steps": len(records),
               "thresholds": {"too_small_ratio": TOO_SMALL_RATIO, "clip_tolerance": CLIP_TOLERANCE,
                              "semantic_fill": SEMANTIC_FILL},
               "surfaces": {}, "steps_detail": records}
    for name in STAGES:
        rows = [r["stages"][name] for r in records]
        sizes = sorted(r["size_ratio"] for r in rows)
        visibles = [r["visible_ratio"] for r in rows]
        clipped = [r for r in rows if r["clipped"]]
        too_small = [r for r in rows if r["too_small"]]
        local_rows = [r["stages"][name] for r in records if r["teaching_source"] == "selection"]
        cand_idx = [j for j, r in enumerate(rows) if r["clipped"] or r["too_small"]]
        cand = [rows[j] for j in cand_idx]
        cand_sizes = sorted(r["size_ratio"] for r in cand)
        cand_scale = sorted(r["semantic_target"]["scale_change_needed"] for r in cand)
        summary["surfaces"][name] = {
            "steps": len(rows),
            "current": {
                "mean_visible_ratio": round(float(np.mean(visibles)), 4) if visibles else 0.0,
                "min_visible_ratio": round(float(min(visibles)), 4) if visibles else 0.0,
                "clipped_steps": len(clipped),
                "too_small_steps": len(too_small),
                "median_size_ratio": round(float(np.median(sizes)), 4) if sizes else 0.0,
                "p10_size_ratio": round(float(sizes[max(0, int(len(sizes) * .1) - 1)]), 4) if sizes else 0.0,
            },
            "selection_only_current": {
                "steps": len(local_rows),
                "median_size_ratio": round(float(np.median([r["size_ratio"] for r in local_rows])), 4) if local_rows else 0.0,
                "too_small_steps": sum(1 for r in local_rows if r["too_small"]),
                "clipped_steps": sum(1 for r in local_rows if r["clipped"]),
            },
            "semantic_shadow": {
                "applied_to": "flagged_candidates_only",
                "mean_visible_ratio_for_candidates": 1.0,
                "clipped_steps_for_candidates": 0,
                "too_small_steps_for_candidates": 0,
                "target_fill_ratio": SEMANTIC_FILL,
                "candidate_steps_improved": len(cand),
                "candidate_indices": [records[j]["index"] for j in cand_idx],
                "candidate_before_median_size_ratio": round(float(np.median(cand_sizes)), 4) if cand_sizes else 0.0,
                "candidate_scale_needed_median": round(float(np.median(cand_scale)), 2) if cand_scale else 1.0,
                "candidate_scale_needed_max": round(float(max(cand_scale)), 2) if cand_scale else 1.0,
            },
            "delta": {
                "visible_ratio_gain_for_candidates": round(
                    (1.0 - float(np.mean([r["visible_ratio"] for r in cand]))) if cand else 0.0, 4),
                "clipped_reduction": len(clipped),
                "too_small_reduction": len(too_small),
                "candidate_median_size_ratio_gain": round(
                    SEMANTIC_FILL - (float(np.median(cand_sizes)) if cand_sizes else 0.0), 4),
            },
        }
    return summary


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--course-dir", default=str(ROOT / "build/goblet/output/goblet"))
    cli.add_argument("--json", help="write full per-step report")
    args = cli.parse_args(argv)
    report = analyze_course(args.course_dir)
    print(f"composition shadow: {report['title']} ({report['course']}) — {report['steps']} steps")
    for name, s in report["surfaces"].items():
        c, loc, sem = s["current"], s["selection_only_current"], s["semantic_shadow"]
        print(f"  {name:8s} visible mean/min {c['mean_visible_ratio']:.3f}/{c['min_visible_ratio']:.3f} "
              f"clipped {c['clipped_steps']} too_small {c['too_small_steps']} "
              f"median_size {c['median_size_ratio']:.3f} (selection: {loc['steps']} steps, "
              f"median {loc['median_size_ratio']:.3f}, small {loc['too_small_steps']}); "
              f"semantic candidates {sem['candidate_steps_improved']} "
              f"(before median {sem['candidate_before_median_size_ratio']:.3f}, "
              f"scale x{sem['candidate_scale_needed_median']:.2f})")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    return report


if __name__ == "__main__":
    main()
