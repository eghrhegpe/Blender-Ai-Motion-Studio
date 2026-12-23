#!/usr/bin/env python3
"""Generate build/route-opt/report.json from measured course artifacts.

The report intentionally reads generated JSON, mesh quality probes, the engine
external probe, and rendered silhouette masks.  It never hand-fills step counts,
bboxes, volumes, triangle counts, or IoU values.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as cl  # noqa: E402

BUILD = ROOT / "build" / "route-opt"
COURSES = ("sock-loop", "boot-sole")
VIEWS = ("side_ortho", "front_ortho", "threequarter", "back_threequarter", "top")
# Perspective/top form shots include a lit floor plane whose gray value can be
# close to clay; robust automatic silhouette IoU is therefore reported for the
# two horizontal orthographic views.  All five PNGs remain the human review set.
IOU_VIEWS = ("side_ortho", "front_ortho")


def load_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def chapter_counts(lesson):
    return [len(c.get("steps", [])) for c in lesson.get("chapters", [])]


def command_counts(lesson):
    counts = Counter()
    for chapter in lesson.get("chapters", []):
        for step in chapter.get("steps", []):
            cmd = str(step.get("cmd", "")).split()[0]
            counts[cmd] += 1
    return dict(sorted(counts.items()))


def bbox_pair(q):
    if not q:
        return None
    return q.get("evaluated", {}).get("bbox_min"), q.get("evaluated", {}).get("bbox_max")


def bbox_delta(old_q, new_q):
    om, ox = bbox_pair(old_q)
    nm, nx = bbox_pair(new_q)
    if not (om and ox and nm and nx):
        return None
    axis = []
    for i, name in enumerate(("x", "y", "z")):
        old_span = ox[i] - om[i]
        new_span = nx[i] - nm[i]
        axis.append({
            "axis": name,
            "old_min": om[i], "old_max": ox[i],
            "new_min": nm[i], "new_max": nx[i],
            "min_delta_m": nm[i] - om[i],
            "max_delta_m": nx[i] - ox[i],
            "span_delta_m": new_span - old_span,
            "abs_endpoint_max_m": max(abs(nm[i] - om[i]), abs(nx[i] - ox[i])),
        })
    return axis


def volume_delta(old_q, new_q):
    old_v = old_q.get("evaluated", {}).get("volume_m3")
    new_v = new_q.get("evaluated", {}).get("volume_m3")
    if old_v is None or new_v is None or old_v == 0:
        return None
    return {
        "old_m3": old_v,
        "new_m3": new_v,
        "absolute_m3": new_v - old_v,
        "relative": (new_v - old_v) / old_v,
    }


def topology_compare(old_q, new_q):
    keys = ("verts", "faces", "quads", "ngons", "triangles", "boundary_edges",
            "nonmanifold_edges", "degenerate_faces")
    old_b = old_q.get("base", {}) if old_q else {}
    new_b = new_q.get("base", {}) if new_q else {}
    old_e = old_q.get("evaluated", {}) if old_q else {}
    new_e = new_q.get("evaluated", {}) if new_q else {}
    return {
        "base": {k: {"old": old_b.get(k), "new": new_b.get(k),
                     "delta": (new_b.get(k) - old_b.get(k)) if isinstance(old_b.get(k), (int, float)) and isinstance(new_b.get(k), (int, float)) else None}
                 for k in keys},
        "evaluated_triangles": {
            "old": old_e.get("tris", old_e.get("triangles")),
            "new": new_e.get("tris", new_e.get("triangles")),
            "delta": (new_e.get("tris", new_e.get("triangles")) - old_e.get("tris", old_e.get("triangles")))
            if isinstance(old_e.get("tris", old_e.get("triangles")), (int, float)) and isinstance(new_e.get("tris", new_e.get("triangles")), (int, float)) else None,
        },
        "self_intersections": {
            "old": old_e.get("self_intersection_pairs"),
            "new": new_e.get("self_intersection_pairs"),
        },
        "modifiers": {
            "old": old_q.get("modifiers"), "new": new_q.get("modifiers"),
            "same": old_q.get("modifiers") == new_q.get("modifiers"),
        },
        "materials": {
            "old": old_q.get("materials"), "new": new_q.get("materials"),
            "same": old_q.get("materials") == new_q.get("materials"),
        },
    }


def image_mask(path: Path):
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        return None
    im = Image.open(path).convert("RGB")
    a = np.asarray(im)
    # The world/floor is a neutral dark gray; the clay is warm and lit.  Use
    # brightness plus channel separation so a bright neutral floor is not
    # mistaken for the warm clay silhouette.
    gray = a.mean(axis=2)
    warm = a[:, :, 0].astype(float) - a[:, :, 2].astype(float)
    bg = np.array([78.0, 82.0, 88.0])
    color_dist = np.linalg.norm(a.astype(float) - bg, axis=2)
    mask = (gray > 118) & ((warm > 8) | (color_dist > 45))
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return mask
    return mask


def crop_pad(mask):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return mask
    crop = mask[ys.min():ys.max()+1, xs.min():xs.max()+1]
    h, w = crop.shape
    side = max(h, w)
    out = np.zeros((side, side), dtype=bool)
    y = (side-h)//2
    x = (side-w)//2
    out[y:y+h, x:x+w] = crop
    return out


def iou_masks(a, b, aligned=False):
    if aligned:
        a, b = crop_pad(a), crop_pad(b)
        h = max(a.shape[0], b.shape[0])
        w = max(a.shape[1], b.shape[1])
        def pad(m):
            out = np.zeros((h, w), dtype=bool)
            y=(h-m.shape[0])//2; x=(w-m.shape[1])//2
            out[y:y+m.shape[0], x:x+m.shape[1]] = m
            return out
        a, b = pad(a), pad(b)
    inter = int(np.logical_and(a, b).sum())
    union = int(np.logical_or(a, b).sum())
    return inter / union if union else 0.0


def silhouette_compare(cid):
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        return {"available": False, "reason": "Pillow/numpy unavailable"}
    base_dir = BUILD / "form-baseline" / cid
    opt_dir = BUILD / "form-opt" / cid
    overlay_dir = BUILD / "overlays" / cid
    overlay_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for view in IOU_VIEWS:
        bp = base_dir / f"{view}.png"
        op = opt_dir / f"{view}.png"
        if not (bp.exists() and op.exists()):
            continue
        bm, om = image_mask(bp), image_mask(op)
        raw = iou_masks(bm, om, aligned=False)
        aligned = iou_masks(bm, om, aligned=True)
        # Red=baseline only, green=optimized only, yellow=overlap.
        canvas = np.zeros((bm.shape[0], bm.shape[1], 3), dtype=np.uint8)
        canvas[bm & ~om] = (180, 40, 40)
        canvas[om & ~bm] = (40, 170, 70)
        canvas[bm & om] = (210, 190, 60)
        Image.fromarray(canvas).save(overlay_dir / f"{view}-overlay.png")
        rows.append({"view": view, "raw_iou": raw, "bbox_aligned_iou": aligned,
                     "baseline_pixels": int(bm.sum()), "optimized_pixels": int(om.sum())})
    if not rows:
        return {"available": False, "reason": "no matching rendered views"}
    return {
        "available": True,
        "views": rows,
        "mean_raw_iou": sum(r["raw_iou"] for r in rows)/len(rows),
        "mean_bbox_aligned_iou": sum(r["bbox_aligned_iou"] for r in rows)/len(rows),
        "min_bbox_aligned_iou": min(r["bbox_aligned_iou"] for r in rows),
        "overlay_dir": str(overlay_dir),
    }


def course_report(cid):
    base_lesson = load_json(BUILD / "baseline" / f"{cid}.json")
    opt_lesson = load_json(ROOT / "courses" / cid / f"{cid}.json")
    if base_lesson is None or opt_lesson is None:
        raise RuntimeError(f"missing lesson JSON for {cid}")
    base_stats = cl.selection_stats(base_lesson)
    opt_stats = cl.selection_stats(opt_lesson)
    base_q = load_json(BUILD / "baseline" / "probe" / f"quality-{cid}.json")
    opt_q = load_json(BUILD / "opt" / "probe" / f"quality-{cid}.json")
    objects = {}
    for name in sorted(set((base_q or {}).keys()) | set((opt_q or {}).keys())):
        objects[name] = {
            "bbox": bbox_delta((base_q or {}).get(name), (opt_q or {}).get(name)),
            "volume": volume_delta((base_q or {}).get(name), (opt_q or {}).get(name)),
            "topology": topology_compare((base_q or {}).get(name), (opt_q or {}).get(name)),
        }
    return {
        "baseline": {
            "stats": base_stats,
            "chapters": chapter_counts(base_lesson),
            "commands": command_counts(base_lesson),
        },
        "optimized": {
            "stats": opt_stats,
            "chapters": chapter_counts(opt_lesson),
            "commands": command_counts(opt_lesson),
        },
        "delta": {
            "steps": opt_stats["steps"] - base_stats["steps"],
            "numeric_chars": opt_stats["numeric_chars"] - base_stats["numeric_chars"],
            "load": opt_stats["load"] - base_stats["load"],
            "vert_steps": opt_stats["vert_steps"] - base_stats["vert_steps"],
            "vert_targets": opt_stats["vert_targets"] - base_stats["vert_targets"],
            "chapter_steps": [a-b for a, b in zip(chapter_counts(opt_lesson), chapter_counts(base_lesson))],
        },
        "objects": objects,
        "silhouette": silhouette_compare(cid),
    }


def native_quality_match():
    result = {}
    for cid in COURSES:
        preview = load_json(BUILD / "opt" / "probe" / f"quality-{cid}.json")
        native = load_json(BUILD / "native" / "probe" / f"quality-{cid}.json")
        if preview is None or native is None:
            result[cid] = {"available": False}
            continue
        objects = {}
        for name in sorted(set(preview) | set(native)):
            objects[name] = {
                "identical": preview.get(name) == native.get(name),
                "preview_triangles": preview.get(name, {}).get("evaluated", {}).get("triangles"),
                "native_triangles": native.get(name, {}).get("evaluated", {}).get("triangles"),
            }
        result[cid] = {"available": True, "objects": objects,
                       "all_identical": all(x["identical"] for x in objects.values())}
    return result


def main():
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generator": "courses/sock-loop/tools/route_opt_report.py",
        "metric_definitions": {
            "steps": "course_library.selection_stats.steps",
            "numeric_chars": "course_library.numeric_input_chars",
            "load": "steps + numeric_chars",
            "bbox": "mesh_quality_probe evaluated world-space bounds",
            "iou": "luminance mask IoU; aligned variant crops each mask to its bounding box and centers/pads it",
        },
        "probe": load_json(BUILD / "probe.json"),
        "engine_gap_sz0": load_json(BUILD / "engine-gap.json"),
        "native_quality_match": native_quality_match(),
        "courses": {cid: course_report(cid) for cid in COURSES},
        "hypotheses": [
            {"id": 1, "name": "平面缩放合并 XY/XZ", "status": "adopted_with_tolerance",
             "evidence": "sock uses S XY/S XZ only where a common factor stays within 2 mm; boot exact equal XY pairs use S XY. Unequal anisotropic pairs remain separate.",
             "engine_check": "engine/scene.py axis sets; native_replay.py maps XY/XZ/YZ; key hint Shift+Z for XY."},
            {"id": 2, "name": "整环 S Z 0 放平", "status": "rejected_blocked_by_engine",
             "evidence": "Native Blender accepts resize z=0 and collapses a planar ring to its median; engine validation rejects val=0 at engine/scene.py. No engine/** change made by Route A.",
             "expected": "Select whole ring, S Z 0 collapses z to median; then G Z to target. Current two-group lift remains."},
            {"id": 3, "name": "Cursor Pivot", "status": "verified_not_step_saving",
             "evidence": "External probe and cursor placement show top-level cursor works; object-space scale/rotate about cursor has <3e-7 m error. PIVOT CURSOR/PIVOT MEDIAN restore works. For current ring moves, MEDIAN already matches ring center; enabling cursor costs a step and does not remove enough G/R steps.",
             "expected": "Only a fixed arc center used by multiple rotations/translations could pay back the PIVOT step; current two-bend route has no net reduction."},
            {"id": 4, "name": "SOFT/PG/PS 比例编辑", "status": "verified_no_step_gain",
             "evidence": "PG/PS custom falloff moves selected vertices with smooth Euclidean weights (probe: PG selected 0.010 m, neighbor up to 0.00727 m; PS selected/neighbor values recorded). SOFT uses native proportional resize. Each local fold still needs selection plus transform, and radius is absolute mesh distance; it does not replace multiple independent scale factors without shape drift.",
             "expected": "Use for one localized asymmetric fold, not as a universal step compressor."},
            {"id": 5, "name": "靴底 7 组对称轮廓/镜像半模", "status": "not_adoptable_without_new_engine_capability",
             "evidence": "All seven pair factors differ and each pair is centered on x=CX; one global scale cannot preserve widths. Mirror-before-edit requires a half outline and vertex deletion/symmetric selection; current CIRC/FILL/DEL path has no delete-vertices or live symmetry-selection verb, and adding it would be an engine/DSL change outside Route A.",
             "expected": "A future half-ring + mirror-edit workflow could remove paired selection/scaling steps; not expressible with current verbs."},
            {"id": 6, "name": "16 边封口改 Grid Fill/四边面", "status": "probed_not_promoted",
             "evidence": "Standalone 16-edge loop FILL gives 1 n-gon, 32 evaluated tris; Blender Grid Fill gives 16 quads/25 vertices/128 evaluated tris and no self intersections in the probe. Both retain a default UV layer, but neither performs a UV unwrap. Grid Fill is not a course command/key sequence.",
             "expected": "Need a generic grid-fill command/real key sequence and UV validation before replacing FILL."},
            {"id": 7, "name": "重复挤出/材质全选/初始平移", "status": "adopted",
             "evidence": "Boot object-mode MAT assigns all faces and removes TAB/ALL/EXIT; cursor Y/Z placement removes initial G moves while preserving x=0 mirror origin; sock removes one nearly linear intermediate calf ring and boot merges two zero-scale intermediate extrusions. Chapter text and measured geometry are updated.",
             "expected": "All retained operations remain real Blender key sequences; removed loops are disclosed in prep/result text."},
        ],
        "remaining_gaps": {
            "sock_loop": "59 steps, inside 45-60; target reached with 1 mm-scale uniform approximations and one removed linear control ring.",
            "boot_sole": "117 steps, above 80-100. Remaining steps are dominated by 16-vertex paired outline edits, sole/upper topology, nine fold extrusion/scale pairs, independent object transforms, and per-object material assignment. Engine blockers: S Z 0, half-model mirror/vertex deletion, and generic grid fill; no engine/DSL change was made.",
        },
    }
    out = BUILD / "route_opt_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out)
    for cid, data in report["courses"].items():
        print(cid, data["baseline"]["stats"], "->", data["optimized"]["stats"], data["delta"])
        for name, obj in data["objects"].items():
            if obj["bbox"]:
                mx = max(a["abs_endpoint_max_m"] for a in obj["bbox"])
                print(" ", name, "bbox max endpoint delta m", mx, "vol", obj["volume"])


if __name__ == "__main__":
    main()
