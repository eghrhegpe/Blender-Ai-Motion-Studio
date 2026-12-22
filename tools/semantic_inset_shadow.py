"""Shadow experiment: Semantic Detail Inset for tiny local teaching targets (read-only).

No production renderer, layout or share encoder is changed. For every step of a real built
course it reconstructs the terminal camera projection (same orthographic basis/fit as the
main film, including its LOOK close-pan), takes ``topology.sel`` plus every 1-ring neighbour,
decides whether the selected operation target is too small to read, and (when triggered)
plans a detail inset for compact / vertical / square share frames.

Each inset reuses the *same* master-pixel crop for all three surfaces, searches a 5x5 grid
of positions inside the stage region, avoids the baked Blender top bar / axis gizmo and any
built-in film detail callout already drawn on that step, and is rejected if it collides with
any ResolvedPlan HUD region, the teaching ROI, or leaves the stage. Steps that already have a
built-in callout are tagged ``replace_builtin_detail`` (shadow preview keeps the old callout
for comparison only); other triggers are ``add_inset``.

Metrics include display magnification relative to each output surface, key element pixels
before/after, teaching ROI visibility, occlusion/context retention, inset area, adjacency
visibility, baked-annotation overlap and cross-surface consistency. ``--images-dir`` renders
real-frame previews by reusing the production frame functions (offline evidence only, never
written into build/share).
"""
import argparse
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import composition_shadow as cs  # noqa: E402
import render_plan  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402

LOCAL_LABELS = ("操作区域", "目标轮廓", "倒角细节")
MAIN_SHORT = 810.0
TRIGGER_RATIO = 0.12          # selected target major side < 12% of master short side
THIN_MINOR_RATIO = 0.04       # <=2 selected points with minor side < 4% are also too thin
CROP_PAD = 1.25               # crop shows the full 1-ring neighbourhood plus 25% breathing room
MIN_CROP_PX = 48
MAX_CROP_PX = 405
PANEL_FRACTION = 0.30         # inset side as fraction of the stage short side
PANEL_FALLBACKS = (0.30, 0.25, 0.20, 0.16)
ROI_PAD = 6.0
# Baked film chrome zones in master viewport pixels (soft-avoid, not layout HUD):
# Blender's 53px top bar, the top-right orientation gizmo and the keyboard-driven
# operator card.  The operator-card rect and visibility come from the same
# render_plan contract consumed by op_hud.draw(), not a second hard-coded copy.
CHROME_ZONES_MASTER = ((0.0, 0.0, 960.0, 53.0), (835.0, 55.0, 125.0, 115.0))
OP_HUD_ZONE_MASTER = tuple(float(v) for v in
                           render_plan.master_shell_plan().region("op_hud").rect)


def _op_hud_zones(step_meta):
    """Actual operator-card rect when op_hud_layout() says the card is drawn, else ()."""
    import types
    keys = (step_meta.get("keys") or "").split(" → ")
    if not keys or not keys[0]:
        return ()
    layout_step = {
        "keys": step_meta.get("keys") or "",
        "hints": step_meta.get("hints") or [],
        "title": step_meta.get("title") or "",
    }
    cue = types.SimpleNamespace(row=len(keys) - 1, text=keys[-1])
    layout = render_plan.op_hud_layout(
        layout_step, cue, lambda text, size, bold=True: share.font(size, bold).getlength(text),
        plan=render_plan.master_shell_plan())
    if layout is None:
        return ()
    return (tuple(float(v) for v in layout.rect),)
# film.py's built-in detail aids, avoided only on the steps that actually draw them:
#   overlay.paint_inset: 184px circular callout for VERT/EDGE; film magnifier box for
#   LOOP/BOUNDARY/BEVEL/CLEAR (rect 626..926 x 248..518 plus its caption at y=219).
CIRCLE_INSET_OPS = ("VERT", "EDGE")
BOX_MAGNIFIER_OPS = ("LOOP", "BOUNDARY", "BEVEL", "CLEAR")

SURFACES = {
    "compact": {"canvas": (480, 537), "crop": (0.0, 0.0, 960.0, 810.0)},
    "vertical": {"canvas": (1080, 1920), "crop": (0.0, 0.0, 960.0, 810.0)},
    "square": {"canvas": (1080, 1080), "crop": (0.0, 14.0, 960.0, 782.0)},
}


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def close_factor(steps, step_index, local):
    """Replicate film.py's LOOK close-pan factor at the terminal frame of a step."""
    t = (steps[step_index]["start"] + local) / 30.0
    close = 0.0
    for step in steps:
        op = (step.get("operation") or {}).get("op")
        b = step["start"] / 30.0
        if op in ("BOUNDARY", "LOOP"):
            close = max(close, _ease((t - b + 0.5) / 1.2))
        if op == "EXIT":
            close *= 1.0 - _ease((t - b + 0.45) / 1.1)
    return close


def _bbox(xs, ys):
    return float(xs.min()), float(ys.min()), float(xs.max() - xs.min()), float(ys.max() - ys.min())


def _rect_intersects(a, b, pad=0.0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or ay + ah + pad <= by or by + bh + pad <= ay)


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


def _intersection_area(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    w = min(ax + aw, bx + bw) - max(ax, bx)
    h = min(ay + ah, by + bh) - max(ay, by)
    return max(0.0, w) * max(0.0, h)


def _builtin_detail_zones(op):
    if op in CIRCLE_INSET_OPS:
        return ((735.0, 454.0, 184.0, 184.0),)
    if op in BOX_MAGNIFIER_OPS:
        return ((625.0, 210.0, 302.0, 310.0),)
    return ()


def _master_zones_to_canvas(surface, stage, zones):
    sx, sy, sw, sh = stage
    cx0, cy0, cw, ch = SURFACES[surface]["crop"]
    kx, ky = sw / cw, sh / ch
    out = []
    for mx, my, mw, mh in zones:
        out.append((sx + (mx - cx0) * kx, sy + (my - cy0) * ky, mw * kx, mh * ky))
    return out


def _chrome_canvas_rects(surface, stage, extra_master=()):
    return _master_zones_to_canvas(surface, stage, tuple(CHROME_ZONES_MASTER) + tuple(extra_master))


def _median(values):
    return round(float(np.median(values)), 4) if values else 0.0


def _min(values):
    return round(float(min(values)), 4) if values else 0.0


def _load_course(course_dir):
    course_dir = Path(course_dir).resolve()
    ir = json.loads((course_dir / "lesson.ir.json").read_text(encoding="utf8"))
    meta = json.loads((course_dir / "lesson.meta.json").read_text(encoding="utf8"))
    meshes, snaps = json.loads((course_dir / "mesh.json").read_text(encoding="utf8"))
    meshes = {k: np.asarray(v, float) for k, v in meshes.items()}
    topology = json.loads((course_dir / "topology.json").read_text(encoding="utf8"))
    return course_dir, ir, meta, meshes, snaps, topology


def _terminal_row(ir, step_index):
    step = ir["steps"][step_index]
    start, length = int(step["start"]), int(step["length"])
    row = None
    for candidate in ir["track"]:
        if int(candidate[1]) == step_index and int(candidate[0]) <= start + length - 1:
            row = candidate
    return row


def _camera_state(ir, meshes, snaps, topology, step_index, local):
    """World points + master-pixel projection matching the real terminal main-film frame."""
    step = ir["steps"][step_index]
    row = _terminal_row(ir, step_index)
    if row is None:
        return None
    snap_row = snaps[int(row[2])]
    all_points = cs._snapshot_points(meshes, snap_row)
    if not len(all_points):
        return None
    focus = step.get("focus") or {}
    view = focus.get("view") or [18, 16]
    right, up = cs._basis(view)
    zoom, mx, my = cs._fit_master(all_points, right, up)
    # film.layout(): fit caps and LOOK close-pan shift.
    q = all_points @ right - mx
    u = all_points @ up - my
    max_q = max(float(np.abs(q).max()), 1e-6)
    max_u = max(float(np.abs(u).max()), 1e-6)
    zoom = min(zoom, 422.0 / max_q, 281.0 / max_u)
    close = close_factor(ir["steps"], step_index, local)
    if close:
        zoom = min(zoom, (422.0 - 149.0 * close) / max_q)
    origin_x = 472.0 - zoom * mx - 158.0 * close
    origin_y = 414.0 + zoom * my
    return {
        "all_points": all_points, "right": right, "up": up, "zoom": zoom,
        "origin": (origin_x, origin_y), "close": close, "view": view,
        "focus": focus, "topo": topology[step_index] if step_index < len(topology) else None,
    }


def _project_master(points, cam):
    """World points -> master viewport pixels (960x810, same formula as film.vec)."""
    ox, oy = cam["origin"]
    xs = ox + cam["zoom"] * (points @ cam["right"])
    ys = oy - cam["zoom"] * (points @ cam["up"])
    return xs, ys


def _selection_region(topo, cam):
    """Selected topology indices plus every 1-ring neighbour (preserves adjacency)."""
    if not topo or not topo.get("sel") or not topo["sel"][0]:
        return None, None, None
    v = topo.get("v", [])
    selected = sorted({j for j in topo["sel"][0] if 0 <= j < len(v)})
    if not selected:
        return None, None, None
    sel_set = set(selected)
    region = set(selected)
    for edge in topo.get("e", []):
        if len(edge) != 2:
            continue
        a, b = edge
        if a in sel_set and 0 <= b < len(v):
            region.add(b)
        if b in sel_set and 0 <= a < len(v):
            region.add(a)
    return selected, sorted(region), np.asarray(v, float)


def _candidate_layout(surface, step, local, total, meta):
    if surface == "compact":
        geo = share.compact_geometry(share.GIF_WIDTH)
        return render_plan.compact_layout(
            step, local, total, width=share.GIF_WIDTH, geo=geo,
            measure=share._measure, pixel_size=share._pixel_size)
    if surface == "vertical":
        return render_plan.vertical_layout(
            step, local, total, meta, measure=share._measure, pixel_size=share._pixel_size)
    return render_plan.square_layout(
        step, local, total, meta, measure=share._measure, pixel_size=share._pixel_size)


def _canvas_xy(master_x, master_y, surface, stage):
    _sx, _sy, sw, sh = stage
    cx, cy, cw, ch = SURFACES[surface]["crop"]
    return (master_x - cx) * sw / cw, (master_y - cy) * sh / ch


def _candidate_rects(stage, panel, margin, top_inset=0.0):
    sx, sy, sw, sh = stage
    left, right = sx + margin, sx + sw - margin - panel
    top, bottom = sy + margin + top_inset, sy + sh - margin - panel
    if right < left - 1e-6 or bottom < top - 1e-6:
        return []
    xs = [left + (right - left) * i / 4.0 for i in range(5)]
    ys = [top + (bottom - top) * j / 4.0 for j in range(5)]
    row_names = ("top", "upper", "middle", "lower", "bottom")
    col_names = ("left", "inner-left", "center", "inner-right", "right")
    out = []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            name = ("%s-%s" % (row_names[j], col_names[i]))
            if name == "middle-center":
                name = "center"
            out.append((name, float(x), float(y)))
    return out


def _plan_inset(surface, layout, cam, all_master, sel_major, region_bbox, selected_bbox,
                baked_zones_master=(), frame_chrome_master=()):
    """Choose panel size/position inside stage; hard-fail on HUD/ROI/stage collisions."""
    plan = layout.plan
    sx, sy, sw, sh = plan.region("stage").rect
    stage = (float(sx), float(sy), float(sw), float(sh))
    hud = [r for r in plan.regions if r.name != "stage"]
    # ROI in this surface's canvas coordinates (selected + 1-ring bounding box).
    rx, ry, rw, rh = region_bbox
    cx0, cy0, cw, ch = SURFACES[surface]["crop"]
    kx, ky = sw / cw, sh / ch
    roi = (sx + (rx - cx0) * kx, sy + (ry - cy0) * ky, rw * kx, rh * ky)
    # All object points in canvas coordinates, used only for the occlusion metric.
    ax, ay = _canvas_xy(all_master[0], all_master[1], surface, stage)
    ax, ay = ax + sx, ay + sy
    margin = max(4.0, round(0.02 * min(sw, sh)))
    # Keep the inset out of the baked 53px Blender top bar so it never covers its title/mode text.
    header_h = max(0.0, (53.0 - cy0) * ky)
    chrome_zones = _master_zones_to_canvas(
        surface, stage, tuple(CHROME_ZONES_MASTER) + tuple(frame_chrome_master))
    detail_zones = _master_zones_to_canvas(surface, stage, baked_zones_master)
    candidates = []
    chosen = None
    for fraction in PANEL_FALLBACKS:
        panel = max(48, int(round(min(sw, sh) * fraction)))
        if panel > min(sw, sh) - 2 * margin:
            continue
        roi_center = (roi[0] + roi[2] / 2.0, roi[1] + roi[3] / 2.0)
        for name, x, y in _candidate_rects(stage, panel, margin, top_inset=header_h):
            rect = (x, y, float(panel), float(panel))
            out_of_stage = (x < sx + margin - 0.5 or y < sy + margin - 0.5
                            or x + panel > sx + sw - margin + 0.5
                            or y + panel > sy + sh - margin + 0.5)
            hud_hits = [r.name for r in hud if _rect_intersects(rect, r.rect, pad=2.0)]
            roi_hit = _rect_intersects(rect, roi, pad=ROI_PAD)
            hard = out_of_stage or bool(hud_hits) or roi_hit
            inside = (ax >= x) & (ax <= x + panel) & (ay >= y) & (ay <= y + panel)
            occlusion = float(inside.mean()) if len(inside) else 0.0
            chrome_overlap = sum(_intersection_area(rect, z) for z in chrome_zones) / float(panel * panel)
            builtin_overlap = sum(_intersection_area(rect, z) for z in detail_zones) / float(panel * panel)
            total_baked = min(1.0, chrome_overlap + builtin_overlap)
            center = (x + panel / 2.0, y + panel / 2.0)
            dist = math.hypot(center[0] - roi_center[0], center[1] - roi_center[1]) / max(sw, sh)
            is_corner = (name.endswith("left") or name.endswith("right")) and name.startswith(("top", "bottom"))
            record = {
                "name": name, "x": round(x, 1), "y": round(y, 1), "size": panel,
                "fraction": fraction, "out_of_stage": bool(out_of_stage), "hud_hits": hud_hits,
                "roi_hit": bool(roi_hit), "hard_collision": bool(hard),
                "occlusion": round(occlusion, 5), "retention": round(1.0 - occlusion, 5),
                "frame_chrome_overlap": round(chrome_overlap, 5),
                "builtin_detail_overlap": round(builtin_overlap, 5),
                "distance": dist, "corner": bool(is_corner),
            }
            candidates.append(record)
            if hard:
                continue
            score = (round(1.0 - occlusion, 5), -round(total_baked, 5), 1 if is_corner else 0, -dist)
            if chosen is None or score > chosen[0]:
                chosen = (score, record)
        if chosen is not None:
            break
    if chosen is None:
        # No feasible placement: report the least-bad attempted candidate as a hard failure.
        best = min(candidates, key=lambda r: (len(r["hud_hits"]) + int(r["roi_hit"]) + int(r["out_of_stage"]),
                                              -r["retention"])) if candidates else {
            "name": "none", "x": 0.0, "y": 0.0, "size": 0, "fraction": 0.0,
            "out_of_stage": True, "hud_hits": [], "roi_hit": True, "hard_collision": True,
            "occlusion": 1.0, "retention": 0.0, "frame_chrome_overlap": 1.0,
            "builtin_detail_overlap": 1.0, "distance": 1.0, "corner": False}
        return best, roi, stage, candidates
    record = dict(chosen[1])
    # Collision verification uses the final rectangle, independent of candidate scoring.
    rect = (record["x"], record["y"], float(record["size"]), float(record["size"]))
    record["hud_hits"] = [r.name for r in hud if _rect_intersects(rect, r.rect, pad=2.0)]
    record["roi_hit"] = _rect_intersects(rect, roi, pad=ROI_PAD)
    record["out_of_stage"] = (record["x"] < sx + margin - 0.5 or record["y"] < sy + margin - 0.5
                              or record["x"] + record["size"] > sx + sw - margin + 0.5
                              or record["y"] + record["size"] > sy + sh - margin + 0.5)
    record["hard_collision"] = bool(record["hud_hits"] or record["roi_hit"] or record["out_of_stage"])
    return record, roi, stage, candidates


def analyze_course(course_dir):
    course_dir, ir, meta, meshes, snaps, topology = _load_course(course_dir)
    steps = ir["steps"]
    meta_steps = meta["steps"]
    total = len(steps)
    records = []
    for i, step in enumerate(steps):
        local = int(step["length"]) - 1
        focus = step.get("focus") or {}
        label = focus.get("label", "当前物体")
        op = (step.get("operation") or {}).get("op", "")
        baked_zones = _builtin_detail_zones(op)
        frame_chrome = _op_hud_zones(meta_steps[i]) if i < len(meta_steps) else ()
        record = {
            "index": i, "step": i + 1,
            "title": meta_steps[i]["title"] if i < len(meta_steps) else step.get("title", ""),
            "op": op,
            "focus_label": label, "triggered": False, "trigger_reason": "",
            "builtin_detail": bool(baked_zones),
            "operator_card": bool(frame_chrome),
            "teaching_source": "whole_object", "selected_point_count": 0,
            "region_point_count": 0, "adjacency_added": 0,
            "surfaces": {},
        }
        cam = _camera_state(ir, meshes, snaps, topology, i, local)
        if cam is None:
            record["trigger_reason"] = "missing_snapshot"
            records.append(record)
            continue
        selected, region, v = _selection_region(cam["topo"], cam) if label in LOCAL_LABELS else (None, None, None)
        if label not in LOCAL_LABELS:
            record["trigger_reason"] = "whole_object_step"
        elif not selected:
            record["trigger_reason"] = "no_selection"
        if selected:
            record["teaching_source"] = "selection"
            record["selected_point_count"] = len(selected)
            record["region_point_count"] = len(region)
            record["adjacency_added"] = len(region) - len(selected)
            all_x, all_y = _project_master(cam["all_points"], cam)
            sel_x, sel_y = _project_master(v[selected], cam)
            reg_x, reg_y = _project_master(v[region], cam)
            sel_bbox = _bbox(sel_x, sel_y)
            reg_bbox = _bbox(reg_x, reg_y)
            selected_major = max(sel_bbox[2], sel_bbox[3])
            selected_minor = min(sel_bbox[2], sel_bbox[3])
            region_major = max(reg_bbox[2], reg_bbox[3])
            thin_or_point = len(selected) <= 2 and selected_minor < THIN_MINOR_RATIO * MAIN_SHORT
            record.update({
                "view": cam["view"], "close_pan": round(cam["close"], 4),
                "master_zoom": round(cam["zoom"], 3),
                "master_origin": [round(cam["origin"][0], 2), round(cam["origin"][1], 2)],
                "selected_bbox_master": [round(x, 2) for x in sel_bbox],
                "region_bbox_master": [round(x, 2) for x in reg_bbox],
                "selected_major_px_master": round(selected_major, 2),
                "selected_minor_px_master": round(selected_minor, 2),
                "region_major_px_master": round(region_major, 2),
            })
            if selected_major < TRIGGER_RATIO * MAIN_SHORT or thin_or_point:
                record["triggered"] = True
                record["trigger_reason"] = ("small_selected_target" if selected_major < TRIGGER_RATIO * MAIN_SHORT
                                             else "single_or_thin_point_selection")
                record["recommended_action"] = ("replace_builtin_detail" if baked_zones else "add_inset")
                side = _clamp(region_major * CROP_PAD, MIN_CROP_PX, MAX_CROP_PX)
                # Centre the crop on the whole teaching region (selected + 1-ring), then keep it
                # inside the 960x810 master viewport without changing its size.
                ccx = reg_bbox[0] + reg_bbox[2] / 2.0
                ccy = reg_bbox[1] + reg_bbox[3] / 2.0
                x0 = _clamp(ccx - side / 2.0, 0.0, 960.0 - side)
                y0 = _clamp(ccy - side / 2.0, 0.0, 810.0 - side)
                crop = (x0, y0, side)
                # Verify the crop really contains the whole adjacency context.
                inside = ((reg_x >= x0) & (reg_x <= x0 + side) & (reg_y >= y0) & (reg_y <= y0 + side))
                record["crop_master"] = [round(v, 2) for v in crop]
                record["adjacency_visible_ratio"] = round(float(inside.mean()) if len(inside) else 0.0, 4)
                record["selected_visible_ratio"] = float(
                    ((sel_x >= x0) & (sel_x <= x0 + side) & (sel_y >= y0) & (sel_y <= y0 + side)).mean())
                for surface in SURFACES:
                    layout = _candidate_layout(surface, meta_steps[i], local, total, meta)
                    placement, roi, stage, candidates = _plan_inset(
                        surface, layout, cam, (all_x, all_y), selected_major, reg_bbox, sel_bbox,
                        baked_zones_master=baked_zones,
                        frame_chrome_master=frame_chrome)
                    panel = placement["size"]
                    mag = panel / side if side else 0.0
                    cx_canvas, cy_canvas, cw_canvas, ch_canvas = SURFACES[surface]["crop"]
                    sx, sy, sw, sh = stage
                    kx, ky = sw / cw_canvas, sh / ch_canvas
                    display_mag = panel / (side * kx) if side else 0.0
                    key_main = selected_major * kx if selected_major >= 1.0 else region_major * kx
                    key_inset = (selected_major * mag) if selected_major >= 1.0 else (region_major * mag)
                    record["surfaces"][surface] = {
                        "triggered": True,
                        "source_crop_master": [round(v, 2) for v in crop],
                        "placement": placement,
                        "roi_canvas": [round(v, 1) for v in roi],
                        "stage_canvas": [round(v, 1) for v in stage],
                        "magnification": round(mag, 3),
                        "display_magnification": round(display_mag, 3),
                        "selected_major_px_main": round(selected_major * kx, 2),
                        "selected_major_px_inset": round(selected_major * mag, 2),
                        "region_major_px_main": round(region_major * kx, 2),
                        "region_major_px_inset": round(region_major * mag, 2),
                        "key_element_px_main": round(key_main, 2),
                        "key_element_px_inset": round(key_inset, 2),
                        "key_element_gain": round(key_inset / max(key_main, 1e-6), 3),
                        "teaching_roi_visible_ratio": 1.0 if not placement["roi_hit"] else 0.0,
                        "context_retention_ratio": placement["retention"],
                        "occlusion_ratio": placement["occlusion"],
                        "frame_chrome_overlap_ratio": placement["frame_chrome_overlap"],
                        "builtin_detail_overlap_ratio": placement["builtin_detail_overlap"],
                        "inset_area_stage_ratio": round(panel * panel / (sw * sh), 5),
                        "inset_area_canvas_ratio": round(panel * panel / (layout.plan.width * layout.plan.height), 5),
                        "hud_collisions": placement["hud_hits"],
                        "roi_collision": placement["roi_hit"],
                        "out_of_stage": placement["out_of_stage"],
                        "hard_collision": placement["hard_collision"],
                        "candidate_count": len(candidates),
                    }
            else:
                record["trigger_reason"] = "selected_target_large"
        records.append(record)

    summary = {
        "kind": "semantic_detail_inset_shadow",
        "course": course_dir.name,
        "title": meta.get("title"),
        "steps": len(records),
        "thresholds": {
            "trigger_ratio_of_short_side": TRIGGER_RATIO,
            "thin_minor_ratio": THIN_MINOR_RATIO,
            "crop_pad": CROP_PAD, "panel_fraction": PANEL_FRACTION,
            "roi_pad_px": ROI_PAD, "too_small_ratio": cs.TOO_SMALL_RATIO,
        },
        "trigger_steps": [r["step"] for r in records if r["triggered"]],
        "local_steps": sum(1 for r in records if r["teaching_source"] == "selection"),
        "triggered_steps": sum(1 for r in records if r["triggered"]),
        "builtin_detail_triggered_steps": sum(1 for r in records if r["triggered"] and r["builtin_detail"]),
        "builtin_detail_trigger_steps": [r["step"] for r in records if r["triggered"] and r["builtin_detail"]],
        "new_inset_triggered_steps": sum(1 for r in records if r["triggered"] and not r["builtin_detail"]),
        "surfaces": {}, "cross_surface": {}, "steps_detail": records,
    }
    triggered = [r for r in records if r["triggered"]]
    for surface in SURFACES:
        rows = [r["surfaces"][surface] for r in triggered if surface in r["surfaces"]]
        summary["surfaces"][surface] = {
            "triggered_steps": len(rows),
            "hard_collisions": sum(1 for r in rows if r["hard_collision"]),
            "hud_collisions": sum(len(r["hud_collisions"]) for r in rows),
            "roi_collisions": sum(1 for r in rows if r["roi_collision"]),
            "out_of_stage": sum(1 for r in rows if r["out_of_stage"]),
            "min_teaching_roi_visible_ratio": _min([r["teaching_roi_visible_ratio"] for r in rows]),
            "median_context_retention_ratio": _median([r["context_retention_ratio"] for r in rows]),
            "min_context_retention_ratio": _min([r["context_retention_ratio"] for r in rows]),
            "median_occlusion_ratio": _median([r["occlusion_ratio"] for r in rows]),
            "max_occlusion_ratio": round(float(max([r["occlusion_ratio"] for r in rows], default=0.0)), 4),
            "median_magnification": _median([r["magnification"] for r in rows]),
            "min_magnification": _min([r["magnification"] for r in rows]),
            "median_display_magnification": _median([r["display_magnification"] for r in rows]),
            "min_display_magnification": _min([r["display_magnification"] for r in rows]),
            "median_frame_chrome_overlap_ratio": _median([r["frame_chrome_overlap_ratio"] for r in rows]),
            "max_frame_chrome_overlap_ratio": round(float(max(
                [r["frame_chrome_overlap_ratio"] for r in rows], default=0.0)), 4),
            "median_builtin_detail_overlap_ratio": _median([r["builtin_detail_overlap_ratio"] for r in rows]),
            "max_builtin_detail_overlap_ratio": round(float(max(
                [r["builtin_detail_overlap_ratio"] for r in rows], default=0.0)), 4),
            "median_key_element_px_main": _median([r["key_element_px_main"] for r in rows]),
            "median_key_element_px_inset": _median([r["key_element_px_inset"] for r in rows]),
            "median_key_element_gain": _median([r["key_element_gain"] for r in rows]),
            "min_key_element_px_inset": _min([r["key_element_px_inset"] for r in rows]),
            "median_inset_area_stage_ratio": _median([r["inset_area_stage_ratio"] for r in rows]),
            "median_inset_area_canvas_ratio": _median([r["inset_area_canvas_ratio"] for r in rows]),
            "median_adjacency_visible_ratio": _median(
                [r.get("adjacency_visible_ratio", 0.0) for r in triggered]),
        }
    # Cross-surface consistency: same semantic decision/crop for every triggered step.
    surface_keys = list(SURFACES)
    trigger_sets = {s: [r["step"] for r in records
                        if s in r["surfaces"] and r["surfaces"][s]["triggered"]] for s in surface_keys}
    same_trigger = all(trigger_sets[s] == trigger_sets[surface_keys[0]] for s in surface_keys)
    same_crop = True
    different_placements = 0
    panel_fractions = []
    for r in triggered:
        names = [r["surfaces"][s]["placement"]["name"] for s in surface_keys]
        if len(set(names)) > 1:
            different_placements += 1
        crops_for_step = {tuple(r["surfaces"][s]["source_crop_master"]) for s in surface_keys}
        if len(crops_for_step) != 1:
            same_crop = False
        for s in surface_keys:
            sw = r["surfaces"][s]["stage_canvas"][2]
            sh = r["surfaces"][s]["stage_canvas"][3]
            panel_fractions.append(r["surfaces"][s]["placement"]["size"] / min(sw, sh))
    summary["cross_surface"] = {
        "same_trigger_set": bool(same_trigger),
        "same_master_crop": bool(same_crop),
        "trigger_sets": trigger_sets,
        "steps_with_different_placement": different_placements,
        "panel_fraction_min": round(float(min(panel_fractions)), 5) if panel_fractions else 0.0,
        "panel_fraction_max": round(float(max(panel_fractions)), 5) if panel_fractions else 0.0,
        "panel_fraction_range": round(float(max(panel_fractions) - min(panel_fractions)), 5) if panel_fractions else 0.0,
    }
    return summary


def _stage_from_master(master_img, surface):
    """Match share.py's stage crop/resize at target resolution."""
    _cx, _cy, _cw, _ch = SURFACES[surface]["crop"]
    if surface == "compact":
        crop = master_img.crop((0, 0, 960, 810))
        return crop.resize((480, 405), Image.LANCZOS)
    if surface == "vertical":
        crop = master_img.crop((0, 0, 960, 810))
        return crop.resize((1080, round(810 * 1080 / 960)), Image.LANCZOS)
    crop = master_img.crop((0, 14, 960, 796))
    return crop.resize((1080, share.SQUARE_STAGE_H), Image.LANCZOS)


def compose_share_frame(surface, stage_img, step, local, total, meta):
    """Draw the production share frame for one surface (same functions as share.py)."""
    if surface == "compact":
        return share.compact_frame(stage_img, step, local, total, meta, share.compact_geometry(share.GIF_WIDTH))
    if surface == "vertical":
        return share.vertical_frame(stage_img, step, local, total, meta)
    return share.square_frame(stage_img, step, local, total, meta)


def apply_inset(img, master_img, surface_record, course_step):
    """Paste the master-pixel ROI crop into a copied share frame and draw a border/label."""
    out = img.copy()
    crop = course_step["crop_master"]
    placement = surface_record["placement"]
    size = placement["size"]
    side = int(round(crop[2]))
    x0, y0 = int(round(crop[0])), int(round(crop[1]))
    detail = master_img.crop((x0, y0, x0 + side, y0 + side)).resize((size, size), Image.LANCZOS)
    px, py = int(round(placement["x"])), int(round(placement["y"]))
    out.paste(detail, (px, py))
    draw = ImageDraw.Draw(out)
    draw.rectangle((px, py, px + size - 1, py + size - 1), outline=share.AQUA, width=3)
    label = "局部放大 ×%.1f" % surface_record["display_magnification"]
    label_size = max(12, int(round(size * 0.075)))
    font = share.font(label_size, True)
    tw = draw.textlength(label, font=font)
    pad = max(4, int(round(size * 0.035)))
    lx, ly = px + 4, py + 4
    draw.rounded_rectangle((lx, ly, lx + tw + 2 * pad, ly + label_size + 2 * pad),
                           radius=max(4, label_size // 3), fill=share.INK)
    draw.text((lx + pad, ly + pad + label_size / 2), label, font=font, fill=share.PAPER, anchor="lm")
    return out


def extract_master_frame(video, frame):
    """Exact frame number -> cropped 960x810 master stage image (ffmpeg required)."""
    import subprocess
    command = ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
               "select=eq(n\\,%d),crop=960:810:0:0" % int(frame),
               "-frames:v", "1", "-an", "-f", "image2pipe", "-vcodec", "png", "-"]
    raw = subprocess.check_output(command)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def _fit_height(img, height):
    width = max(1, int(round(img.width * height / img.height)))
    return img.resize((width, height), Image.LANCZOS)


def render_previews(course_dir, report, images_dir, steps=None):
    """Render original vs inset frames for selected triggered steps (real master pixels)."""
    course_dir = Path(course_dir).resolve()
    images_dir = Path(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)
    _course_dir, ir, meta, meshes, snaps, topology = _load_course(course_dir)
    total = len(ir["steps"])
    cid = report["course"]
    requested = list(steps) if steps else ([report["trigger_steps"][0]] if report["trigger_steps"] else [])
    info = []
    for step_number in requested:
        i = step_number - 1
        record = next(r for r in report["steps_detail"] if r["index"] == i)
        if not record["triggered"]:
            continue
        step = meta["steps"][i]
        local = int(step["length"]) - 1
        frame = int(step["start"]) + local
        master = extract_master_frame(course_dir / "lesson.mp4", frame)
        frames = {}
        for surface in SURFACES:
            stage_img = _stage_from_master(master, surface)
            frames[surface] = compose_share_frame(surface, stage_img, step, local, total, meta)
        inset_frames = {surface: apply_inset(frames[surface], master, record["surfaces"][surface], record)
                        for surface in SURFACES}
        # Full-resolution side-by-side for the square format (best detail review).
        sq_orig, sq_inset = frames["square"], inset_frames["square"]
        bar = 42
        compare = Image.new("RGB", (sq_orig.width * 2 + 12, sq_orig.height + bar), share.INK)
        draw = ImageDraw.Draw(compare)
        font = share.font(20, True)
        draw.text((16, bar / 2), "%s · 步骤 %02d %s · 原始方形帧" % (report["title"], step_number, record["title"]),
                  font=font, fill=share.DIM, anchor="lm")
        if record.get("recommended_action") == "replace_builtin_detail":
            caption = "替换原片内置标注（本对照保留原标注，真实主视频局部像素 ×%.1f）"
        else:
            caption = "叠加 Semantic Detail Inset（真实主视频局部像素 ×%.1f）"
        draw.text((sq_orig.width + 28, bar / 2), caption
                  % record["surfaces"]["square"]["display_magnification"], font=font, fill=share.AQUA, anchor="lm")
        compare.paste(sq_orig, (0, bar))
        compare.paste(sq_inset, (sq_orig.width + 12, bar))
        square_path = images_dir / ("semantic-inset-%s-step%02d-square.webp" % (cid, step_number))
        compare.save(square_path, quality=90, method=6)
        # 2x3 contact sheet: original vs inset for compact / vertical / square.
        cell_h = 300
        cells = {s: _fit_height(frames[s], cell_h) for s in ("compact", "vertical", "square")}
        inset_cells = {s: _fit_height(inset_frames[s], cell_h) for s in ("compact", "vertical", "square")}
        gap = 18
        width = sum(cells[s].width for s in ("compact", "vertical", "square")) + gap * 4
        cap_h = 26
        sheet = Image.new("RGB", (width, cell_h * 2 + cap_h * 2 + gap * 3),
                          share.INK)
        draw = ImageDraw.Draw(sheet)
        small = share.font(15, True)
        x = gap
        for s in ("compact", "vertical", "square"):
            cell = cells[s]
            draw.text((x, gap), "%s  (%dx%d)" % (s, frames[s].width, frames[s].height),
                      font=small, fill=share.PAPER, anchor="lt")
            sheet.paste(cell, (x, gap + cap_h))
            x += cell.width + gap
        y2 = gap * 2 + cap_h + cell_h
        x = gap
        for s in ("compact", "vertical", "square"):
            cell = inset_cells[s]
            draw.text((x, y2), "inset · %s" % s, font=small, fill=share.AQUA, anchor="lt")
            sheet.paste(cell, (x, y2 + cap_h))
            x += cell.width + gap
        sheet_path = images_dir / ("semantic-inset-%s-step%02d.webp" % (cid, step_number))
        sheet.save(sheet_path, quality=88, method=6)
        info.append({
            "step": step_number, "index": i, "title": record["title"], "frame": frame,
            "square_compare": str(square_path), "contact_sheet": str(sheet_path),
            "surfaces": {s: record["surfaces"][s] for s in SURFACES},
        })
    return {"previews": info}


def _print_report(report):
    print("semantic inset shadow: %s (%s) — %d steps, %d local selections, %d triggered %s" % (
        report["title"], report["course"], report["steps"], report["local_steps"],
        report["triggered_steps"], report["trigger_steps"]))
    print("  action: %d add_inset + %d replace_builtin_detail (builtin steps %s)" % (
        report["new_inset_triggered_steps"], report["builtin_detail_triggered_steps"],
        report["builtin_detail_trigger_steps"]))
    for surface, s in report["surfaces"].items():
        print("  %-8s triggered=%d hard=%d hud=%d roi=%d out=%d zoom_med=%.2f retention_med=%.3f "
              "key_px %.1f->%.1f (x%.2f) area_canvas=%.3f adjacency=%.2f chrome/builtin=%.2f/%.2f" % (
                  surface, s["triggered_steps"], s["hard_collisions"], s["hud_collisions"],
                  s["roi_collisions"], s["out_of_stage"], s["median_display_magnification"],
                  s["median_context_retention_ratio"], s["median_key_element_px_main"],
                  s["median_key_element_px_inset"], s["median_key_element_gain"],
                  s["median_inset_area_canvas_ratio"], s["median_adjacency_visible_ratio"],
                  s["median_frame_chrome_overlap_ratio"], s["median_builtin_detail_overlap_ratio"]))
    c = report["cross_surface"]
    print("  cross: same_trigger=%s same_crop=%s differing_placements=%d panel_fraction=%.3f..%.3f" % (
        c["same_trigger_set"], c["same_master_crop"], c["steps_with_different_placement"],
        c["panel_fraction_min"], c["panel_fraction_max"]))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--course-dir", required=True, help="built course output dir (lesson.ir/mesh/topology/meta/mp4)")
    cli.add_argument("--json", help="write shadow report JSON")
    cli.add_argument("--images-dir", help="render real-frame preview images into this directory")
    cli.add_argument("--preview-step", action="append", type=int, help="1-based triggered step to render (repeatable)")
    cli.add_argument("--preview-all", action="store_true", help="render every triggered step")
    args = cli.parse_args(argv)
    share.set_theme(theme.load("studio"))
    report = analyze_course(args.course_dir)
    if args.images_dir:
        steps = report["trigger_steps"] if args.preview_all else args.preview_step
        report["render"] = render_previews(args.course_dir, report, args.images_dir, steps)
    _print_report(report)
    if args.json:
        path = Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")
    return 0 if all(s["hard_collisions"] == 0 for s in report["surfaces"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())